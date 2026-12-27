"""Indexed iteration and strict defaults, from folding through native services."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from check_http import free_port
from check_language import compare, errors
from check_scores import post
from check_shutdown import exited, service
from evidence import SUFFIX
from runtime_cases import EMPTY, expect, verify_arch


FUNCTIONS = '''import j "std/json"
import d "std/dict"
import n "std/num"
type Row{value:int}
indexed(xs)=>{
    let~ out=""
    loop i,x in xs {
        out=out+n.format_int(i)+x
    }
    ret out
}
skip(xs)=>{
    let~ total=0
    loop i,x in xs{
        if x<0{continue}
        if x==0{break}
        total=total+(i+1)*x
    }
    ret total
}
shadow(xs:[Row]):int=>{
    let i=8
    let~ sum=0
    loop i,xs in xs {
        sum=sum+i+xs.value
        loop i,xs in [xs.value] {sum=sum+i+xs}
        sum=sum+i+xs.value
    }
    ret sum+i+len(xs)
}
snapshot()=>{
    let~ xs=[1,2,3]
    let~ sum=0
    loop i,x in xs{
        xs[2]=42
        xs[]=0
        sum=sum+(i+1)*x
    }
    ret sum+len(xs)
}
maybe(x):result[int,string]=>{if x<0{ret err("skip")} ret ok(x)}
matched(xs)=>{
    let~ out=0
    loop i,x in xs{
        maybe(x)?{
            ok(num)=>{if num==0{break} out=out+i}
            err(e)=>{continue}
        }
    }
    ret out
}
nested(xs)=>{
    let~ out=0
    loop i,row in xs {
        loop k,x in row {
            if k==0{continue}
            if k==2{break}
            out=out+(i+1)*x
        }
    }
    ret out
}
value(r)=>{r?{ok(x)=>ret x err(e)=>ret e}}
flag(r)=>{r?{ok(x)=>{if x{ret 1}ret 0} err(e)=>ret e}}
identity(x)=>x
obj(v)=>{let~ x=d.new() x["a"]=v ret x}
defaulted(x):result[int,string]=>{
    let v=j.get_int_or(x,"a",21)?
    ret ok(v*2)
}
first(xs):result[int,string]=>{
    loop i,x in xs {
        let v=j.get_int_or(x,"id",i)?
        if v>0{ret ok(v)}
    }
    ret ok(-1)
}
'''
PAIRS = [
    ('indexed("")', ""), ('indexed([])', ""), ('indexed(["a","b","c"])', "0a1b2c"),
    ('indexed("ab中😀é")', "0a1b2中3😀4e5́"), ('indexed("中😀abc"[1..3])', "0😀1a"),
    ('indexed(["x","y","z"][1..])', "0y1z"),
    ('skip([1,-1,4,0,9])', 13), ('skip([-1,-1,-1])', 0), ('skip([])', 0),
    ('nested([[1,2,3,4],[],[5,6]])', 20), ('shadow([Row(2),Row(3)])', 27),
    ('snapshot()', 20), ('matched([-1,1,5,-1,2,0,4])', 7),
    ('value(first([d.new(),d.new()]))', 1), ('value(first([none]))', "expected JSON object"),
    ('value(defaulted(d.new()))', 42), ('value(defaulted(obj(0)))', 0),
    ('value(defaulted(obj(none)))', "expected JSON integer"),
    ('value(j.get_string_or(d.new(),"中😀","x😀"))', "x😀"),
    ('value(j.get_string_or(obj(""),"a","x"))', ""),
    ('value(j.get_int_or(obj(-5),"a",4))', -5),
    ('value(j.get_int_or(d.new(),"a",-4))', -4),
    ('value(j.get_float_or(obj(1),"a",0.5))', 1.0),
    ('value(j.get_float_or(d.new(),"",2))', 2.0),
    ('value(j.get_float_or(d.new(),"a",-0.25))', -0.25),
    ('value(j.get_float_or(d.new(),"a",9007199254740993))', "inexact integer"),
    ('value(j.get_float_or(obj(2.5),"a",9007199254740993))', 2.5),
    ('flag(j.get_bool_or(obj(false),"a",true))', 0),
    ('flag(j.get_bool_or(d.new(),"a",true))', 1),
    ('flag(j.get_bool_or(d.new(),"a",false))', 0),
    ('value(j.get_float_or(obj(none),"a",3))', "expected JSON number"),
    ('value(j.get_bool_or(obj(none),"a",true))', "expected JSON boolean"),
    ('value(j.get_string_or(obj(none),"a","x"))', "expected JSON string"),
    ('value(j.get_int_or(obj(1.0),"a",2))', "expected JSON integer"),
    ('value(j.get_bool_or(obj("false"),"a",false))', "expected JSON boolean"),
    ('value(j.get_int_or([1],"a",3))', "expected JSON object"),
    ('value(j.get_bool_or(Row(1),"value",true))', "expected JSON object"),
    ('value(j.get_string_or({a:"ok"},"a","fallback"))', "expected JSON object"),
    ('value(j.get_int_or(obj(2),identity(3),4))', "expected JSON key"),
    ('value(j.get_string_or(d.new(),identity(none),"fallback"))', "expected JSON key"),
    ('value(j.get_int_or(d.new(),"a",identity("x")))', "expected JSON integer"),
    ('value(j.get_int_or(obj(7),"a",identity(none)))', 7),
    ('value(j.get_int_or(obj(none),"a",identity(7)))', "expected JSON integer"),
]
BAD = [
    ("E012", 'loop i,#i in []{}'), ("E005", 'loop #,x in []{}'),
    ("E005", 'loop i,x#,y in []{}'), ("E005", 'loop i,x #[]{}'),
    ("E013", 'loop i,x in [1]{#i=12}'), ("E013", 'loop i,x in [1]{#x=12}'),
    ("E013", 'loop i,x in []{#i[]=0}'), ("E012", 'loop i,x in []{let #i=1}'),
    ("E012", 'loop i,x in []{let~ #x=1}'), ("E033", 'loop i,n in #1{}'),
    ("E011", 'loop i,x in #i{}'), ("E011", 'loop i,x in #x{}'),
    ("E011", 'loop i,n in []{} print(#i)'), ("E011", 'loop i,n in []{} print(#n)'),
    ("E014", 'loop i,n in []{print(i#+"x")}'), ("E014", 'loop i,n in []{print(i.#n)}'),
    ("E096", 'loop i,n in []{print(text(#i))}'),
    ("E011", 'loop i,x in []{loop k,v in []{} print(#k)}'),
    ("E014", 'print(j.get_int_or(0,"v",#true))'),
    ("E014", 'print(j.get_bool_or(0,"v",#1))'),
    ("E014", 'print(j.get_float_or(0,"v",#"1"))'),
    ("E014", 'print(j.get_string_or(0,"n",#4))'),
    ("E014", 'print(j.get_bool_or(0,#4,true))'),
    ("E022", 'print(j.#get_float_or(0,"v"))'),
    ("E022", 'print(j.#get_int_or(0,"v",1,2))'),
    ("E033", 'loop a,b in j.#get_int_or(0,"v",3){}'),
]
CLI = '''import b "std/bytes"
import j "std/json"
import d "std/dict"
source()=>{print("source") ret [1,2,3]}
obj()=>{print("object") let~ o=d.new() o["a"]=4 ret o}
key()=>{print("key") ret "a"}
fallback()=>{print("fallback") ret 7}
main()=>{
    loop i,v in source(){if i==1{continue} print(i,v)}
    loop i,v in b.from_text("💧"){print(i,v)}
    j.get_int_or(obj(),key(),fallback())?{ok(x)=>{print(x)}err(e)=>{print(e)}}
}
'''
SERVER = '''reqValues()=>[3,9,4,1]
app PORT {
    GET "/" => {ret 200 {ready:true}}
    POST "/scores" (req) => {
        let values=chan()
        go {
            loop i,n in reqValues() {values <- n+i}
            close(values)
        }
        let~ result=[]
        loop i,x in values {
            if i==1 {continue}
            result[]=i*10+x
        }
        let captures=chan()
        loop i,ch in "A中😀" {
            go {captures <- i}
        }
        let~ total=0
        loop tick in [1,2,3] {total=total+<-captures}
        ret 200 {values:result,total:total}
    }
}
'''


def check_indexed(exe, work, env):
    work.mkdir()
    compare(exe, work, env, FUNCTIONS, *zip(*PAIRS))
    prefix = 'import j "std/json" text(s:string)=>s main()=>{'
    errors(exe, work, [(code, prefix + src + '}') for code, src in BAD])
    source = work / "main.gr"
    source.write_bytes(CLI.encode())
    expect(work, exe, "fmt", "-w", source.name)
    expect(work, exe, "fmt", "--check", source.name)
    if "loop i, v in source()" not in source.read_text(encoding="utf-8"):
        raise AssertionError("indexed loop formatting")
    expect(work, exe, "run", source.name, env=env, output=(
        b"source\n0 1\n2 3\n0 240\n1 159\n2 146\n3 167\nobject\nkey\nfallback\n4\n"))
    ir = json.loads(subprocess.check_output([exe, "ir", source.name], cwd=work, env=EMPTY, timeout=60))
    actions = ir["modules"][-1]["functions"][-1][1]
    loops = [(a[2], a[0]["name"]) for a in actions if a[0]["op"] == "loop"]
    if loops != [("i", "v"), ("i", "v")]:
        raise AssertionError(loops)
    port = free_port()
    source.write_bytes(SERVER.replace("PORT", str(port)).encode())
    binary = work / ("stream" + SUFFIX)
    expect(work, exe, "check", "--warn-types", source.name)
    expect(work, exe, "build", source.name, "-o", binary, env=env)
    verify_arch(binary)
    with service([binary], port, EMPTY) as (proc, stop):
        for _ in range(4):
            post(port, b"{}", 200, {"total": 3, "values": [3, 26, 34]}, "indexed channels")
        stop()
        exited(proc)
    print("Verified indexed loops, snapshots, strict defaults, evaluation order and task captures", flush=True)
    return [len(PAIRS), len(BAD), len(loops), 4]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        print(check_indexed(args.compiler.resolve(), Path(tmp).resolve() / "indexed", None))
