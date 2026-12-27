"""Check insertion-ordered dictionary traversal and missing-key defaults."""
import argparse
from pathlib import Path
import tempfile

from check_http import free_port
from check_language import compare, errors
from check_scores import post
from check_shutdown import exited, service
from evidence import SUFFIX
from runtime_cases import EMPTY, expect, verify_arch


FUNCTIONS = r'''import d "std/dict"
import j "std/json"
import n "std/num"
type Entry{value:int}
id(x)=>x
val(result)=>{result?{ok(x)=>ret x err(e)=>ret e}}
one(x)=>{let~ m=d.new() m["v"]=x ret m}
get(x)=>d.get_or(one(x),"v","absent")
sample()=>{
    let~ m=d.new()
    m["β"]=1
    m[""]=2
    m["a\u0000b"]=3
    m["a"]=4
    m["β"]=9
    m["中😀"]=5
    ret m
}
walk(m)=>{
    let~ out=""
    loop k,v in m{out=out+k+":"+n.format_int(v)+";"}
    ret out
}
snap()=>{
    let~ m=d.new()
    m["b"]=1
    m["a"]=2
    let copy=m
    let~ out=""
    loop key,v in m{
        m["a"]=9
        m["c"]=8
        out=out+key+n.format_int(v)
    }
    ret out+"|"+walk(copy)+"|"+walk(m)
}
shadow()=>{
    let~ m=d.new()
    m["a"]=7
    m["b"]=3
    let v=10
    let~ total=0
    loop m,v in m{
        loop m,v in [v]{total=total+m+v}
        total=total+len(m)+v
    }
    ret total+len(m)+v
}
nested(xs)=>{
    let~ out=""
    loop i,row in xs{
        loop k,x in row{
            if k==""{continue}
            if k=="a"{break}
            out=out+n.format_int(i)+k+n.format_int(x)
        }
    }
    ret out
}
first(m)=>{loop k,x in m{ret k} ret "empty"}
deep()=>{
    let~ m=d.new()
    let steps="123456789012345678901234567890123456789012345678901234567890123"
    loop c in steps{m["v"]=m}
    let~ count=0
    loop c in steps{
        loop k,v in m{
            count=count+len(m)
            m=d.get_or(m,k,none)
        }
    }
    ret count+len(m)
}
privateKeys()=>{
    let~ m=d.new()
    loop k in ["count","tag","keys","value","v",""]{m[k]=k}
    let~ out=""
    loop k,x in m{out=out+k+x}
    ret out+n.format_int(len(m))
}
alias()=>{
    let~ m=d.new()
    m["x"]=[1,2]
    m["self"]=m
    let~ copy=d.get_or(m,"x",m["x"])
    copy[1]=8
    let old=d.get_or(m,"self",m)
    m["x"]=copy
    ret old["x"][1]*10+m["x"][1]
}
groups(xs)=>{
    let~ counts=d.new()
    loop k in xs{counts[k]=d.get_or(counts,k,0)+1}
    let~ out=""
    loop k,v in counts{out=out+k+n.format_int(v)}
    ret out
}
'''
PAIRS = [
    ('walk(d.new())', ''), ('first(d.new())', 'empty'), ('first(sample())', 'β'),
    ('walk(sample())', 'β:9;:2;a\x00b:3;a:4;中😀:5;'), ('len(sample())', 5),
    ('len(d.new())', 0), ('len(d.keys(sample()))', 5), ('d.keys(sample())[2]', 'a\x00b'),
    ('snap()', 'b1a2|b:1;a:2;|b:1;a:9;c:8;'), ('shadow()', 34),
    ('nested([sample(),d.new(),sample()])', '0β90a\x00b32β92a\x00b3'),
    ('privateKeys()', 'countcounttagtagkeyskeysvaluevaluevv6'), ('alias()', 28),
    ('groups(["泵","阀","泵","🙂"])', '泵2阀1🙂1'), ('groups([])', ''),
    ('d.get_or(sample(),"β",none)', 9), ('d.get_or(sample(),"",-1)', 2),
    ('d.get_or(sample(),"absent","other")', 'other'), ('get("")', ''), ('get(0)', 0),
    ('get(-1.5)', -1.5), ('j.kind(get(none))', 'none'), ('j.kind(get(false))', 'bool'),
    ('j.kind(d.get_or(d.new(),"?",none))', 'none'), ('get([1,2])[1]', 2),
    ('d.get_or(d.new(),"?",[Entry(4)])[0].value', 4), ('get(Entry(7)).value', 7),
    ('get(one(8))["v"]', 8), ('val(d.get_or(d.new(),"?",ok(2)))', 2),
    ('deep()', 63), ('walk(get(sample()))', 'β:9;:2;a\x00b:3;a:4;中😀:5;'),
    ('j.kind(val(j.get(one(sample()),"v")))', "dict"),
    ('val(d.get_or(d.new(),"?",err("no")))', 'no'),
    ('val(j.get_int_or(one(none),"v",1))', 'expected JSON integer'),
    ('val(j.get_int_or(d.new(),"v",1))', 1),
]
BAD = [
    ("E033", 'loop k in d.#new(){}'), ("E033", 'let m=d.new() loop v in #m{}'),
    ("E033", 'loop k,v in #{x:1}{}'), ("E033", 'loop k,v in #Entry(0){}'),
    ("E012", 'loop k,#k in d.new(){}'), ("E012", 'loop k,v in d.new(){let #k=2}'),
    ("E013", 'loop k,v in d.new(){#k="x"}'), ("E013", 'loop k,v in d.new(){#v=2}'),
    ("E011", 'loop k,v in #k{}'), ("E011", 'loop k,v in d.new(){} print(#v)'),
    ("E014", 'loop k,v in d.new(){print(k#+1)}'), ("E096", 'loop k,v in d.new(){print(num(#k))}'),
    ("E014", 'print(d.get_or(#[],"a",0))'), ("E014", 'print(d.get_or(d.new(),#false,0))'),
    ("E022", 'print(d.#get_or(d.new(),"a"))'), ("E022", 'print(d.#get_or(d.new(),"a",1,2))'),
    ("E014", 'print(#len({a:2}))'), ("E014", 'print(#len(Entry(2)))'),
]
CLI = r'''import d "std/dict"
import j "std/json"
src()=>{print("source") let~ m=d.new() m["k"]=false ret m}
key(s)=>{print("key",s) ret s}
fallback()=>{print("fallback") ret 42}
main()=>{
    loop k,v in src(){print(k,v)}
    print(d.get_or(src(),key("k"),fallback()))
    print(d.get_or(src(),key("x"),fallback()))
    j.decode("{\"z\":0,\"\\u0061\":false,\"\":null,\"中😀\":[]}")?{
        ok(doc)=>{loop k,v in doc {print(k,j.kind(v))} print(len(doc))}
        err(e)=>{print(e)}
    }
}
'''
FAULTS = [
    ('let~ m=d.new() #m["k"]=id(ok(1))', 'incompatible value'),
    ('#loop k in id(d.new()){}', 'incompatible value'),
    ('#loop k,v in id(true){}', 'incompatible value'),
    ('print(d.#get_or(id(0),"k",1))', 'expected dict, got int'),
    ('print(d.#get_or(d.new(),id(false),1))', 'expected string, got bool'),
]
SERVER = '''import d "std/dict"
app PORT{
    GET "/" => {ret 200 {ready:true}}
    POST "/scores"(req)=>{
        let~ m=d.new()
        m["a"]=2
        m["中😀"]=5
        let ch=chan()
        loop k,v in m{
            go {ch <- len(k)*v}
        }
        m["a"]=7
        let~ total=0
        loop k,v in m{total=total+<-ch}
        ret 200 {count:len(m),total:total,now:d.get_or(m,"a",0)}
    }
}
'''


def check_dicts(exe, work, env):
    work.mkdir()
    compare(exe, work, env, FUNCTIONS, *zip(*PAIRS))
    prefix = 'import d "std/dict" type Entry{value:int} num(x:int)=>x main()=>{'
    errors(exe, work, [(code, prefix + src + '}') for code, src in BAD])
    for value in ('ok(1)', 'err("x")', '{a:1}'):
        program = ('import d "std/dict" f(x)=>{let~ m=d.new() m[#"k"]=x ret len(m)} '
                   'app 80{GET "/"=>{ret 200 {n:f(' + value + ')}}}')
        errors(exe, work, [("E014", program)])
    source = work / "main.gr"
    source.write_bytes(CLI.encode())
    expect(work, exe, "fmt", "-w", source.name)
    expect(work, exe, "fmt", "--check", source.name)
    expect(work, exe, "run", source.name, env=env, output=(
        "source\nk false\nsource\nkey k\nfallback\nfalse\nsource\nkey x\nfallback\n42\n"
        "z int\na bool\n none\n中😀 array\n4\n").encode())
    for code, reason in FAULTS:
        left, right = ('import d "std/dict" id(x)=>x main()=>{' + code + '}').split("#")
        source.write_bytes((left + right).encode())
        expect(work, exe, "run", source.name, env=env, code=1,
               error=f"[R001] main.gr:1:{len(left)+1} type error: {reason}\n".encode())
    port = free_port()
    source.write_bytes(SERVER.replace("PORT", str(port)).encode())
    binary = work / ("pairs" + SUFFIX)
    expect(work, exe, "check", "--warn-types", source.name)
    expect(work, exe, "build", source.name, "-o", binary, env=env)
    verify_arch(binary)
    with service([binary], port, EMPTY) as (proc, stop):
        for _ in range(4):
            post(port, b"{}", 200, {"count": 2, "total": 12, "now": 7}, "dictionary captures")
        stop()
        exited(proc)
    print("Verified dictionary pairs, snapshots, defaults, failures and task captures", flush=True)
    return [len(PAIRS), len(BAD) + 3, len(FAULTS), 4]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        print(check_dicts(args.compiler.resolve(), Path(tmp).resolve() / "dicts", None))
