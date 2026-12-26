"""Nominal array contracts and strict JSON fields in the packaged SDK."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from check_http import free_port
from check_language import compare, errors
from check_limits import diagnose
from check_scores import INTERNAL, post
from check_shutdown import exited, service
from diagnostics import marked
from evidence import SUFFIX
from runtime_cases import EMPTY, expect, verify_arch


MODEL = '''pub type Batch{rows:[Row]}
pub type Row{n:int}
type Private{n:int}
pub type float{values:[float]}
pub type Issue{message:string}
pub keep(xs:[Row]):[Row]=>xs
pub read(xs):result[[Row],Issue]=>{
    if len(xs)==0 {ret err(Issue("empty"))}
    ret ok(xs)
}
pub sum(xs:[Row]):int=>{
    let~ total=0
    loop row in xs {total=total+row.n}
    ret total
}
'''
RELAY = '''import inner "model.gr"
pub via(xs:[inner.Row]):[inner.Row]=>inner.keep(xs)
pub read(xs):result[[inner.Row],inner.Issue]=>inner.read(xs)
'''
TRANSITIVE = [
    ("E029", 'import r "relay.gr" f()=>r.via([])[0].#absent main()=>{}'),
    ("E014", 'import r "relay.gr" f()=>r.via([])[0].n#+"!" main()=>{}'),
    ("E029", 'import r "relay.gr" f()=>{r.read([])?{ok(xs)=>ret xs[0].#absent err(e)=>ret 0}} main()=>{}'),
    ("E083", 'import r "relay.gr" main()=>{let row=r.#Row(1)}'),
]
IMPORT = 'import a "model.gr" import b "other.gr" import r "relay.gr" '
FUNCTIONS = IMPORT + '''import odd "some[2].gr"
import j "std/json"
import d "std/dict"
type Row{n:int}
type Report{batch:a.Batch,local:[Row]}
type Legacy{items}
one(xs:[Row]):Row=>xs[0]
take(xs:[a.Row]):[a.Row]=>{ret xs[1..]}
load(xs):result[int,a.Issue]=>{let rows=r.read(xs)? ret ok(rows[0].n)}
unwrap(xs)=>{load(xs)?{ok(v)=>ret v err(e)=>ret e.message}}
via(xs)=>{r.read(xs)?{ok(rows)=>ret rows[0].n err(e)=>ret e.message}}
saved(xs:[a.Row])=>{
    let~ local=xs
    let old=a.Batch(local)
    let first=local[..1]
    local[0]=b.Row(77)
    local[]=b.Row(90)
    ret a.sum(xs)+a.sum(first)+a.sum(old.rows)
}
repaired():[a.Row]=>{
    let~ xs=[b.Row(2),a.Row(3)]
    xs[0]=a.Row(7)
    ret xs
}
rewrite(xs:[a.Row]):[b.Row]=>{
    let~ copy=xs
    copy[0]=b.Row(9)
    ret copy
}
asObject(v)=>{
    let~ obj=d.new()
    obj["中😀"]=v
    ret obj
}
value(r)=>{r?{ok(x)=>ret x err(e)=>ret e}}
flag(r)=>{r?{ok(x)=>{if x {ret 1} ret 0} err(e)=>ret e}}
field(v):result[int,string]=>j.get_int(asObject(v),"中😀")
number(v):result[float,string]=>j.get_float(asObject(v),"中😀")
status(v):result[bool,string]=>j.get_bool(asObject(v),"中😀")
label(v):result[string,string]=>j.get_string(asObject(v),"中😀")
'''
PAIRS = [
    ("one([Row(1)]).n", 1), ("a.sum([a.Row(1),a.Row(2)])", 3),
    ("a.sum(a.keep([]))", 0), ("a.sum(b.keep([]))", 0),
    ("a.sum(b.keep([b.Row(2)])[..0])", 0), ("len(r.via([]))", 0),
    ("a.sum([b.Row(6),a.Row(7)][1..])", 7),
    ("a.sum(push([a.Row(2)],a.Row(3)))", 5),
    ("a.sum(take([a.Row(1),a.Row(9)]))", 9),
    ("a.sum(r.via([a.Row(12)]))", 12),
    ("a.Batch{rows:[a.Row{n:5}]}.rows[0].n", 5),
    ("Report(a.Batch([a.Row(8)]),[Row(3)]).batch.rows[0].n", 8),
    ("Report(a.Batch([]),[Row(4)]).local[0].n", 4),
    ("unwrap([a.Row(17)])", 17), ("unwrap([])", "empty"),
    ("via([a.Row(18)])", 18), ("via([])", "empty"),
    ("saved([a.Row(2),a.Row(5)])", 16), ("a.sum(repaired())", 10),
    ("b.sum(rewrite([a.Row(8)]))", 9),
    ("odd.sum([odd.Row(11)])", 11), ("a.float([1.5]).values[0]", 1.5),
    ("[a.Row(7),b.Row(8),false][0].n", 7),
    ('len(Legacy([1,"label",none,false,2.0]).items)', 5),
    ("value(field(-12))", -12), ("value(number(2))", 2.0),
    ("value(number(-0.5))", -0.5), ("flag(status(true))", 1),
    ("flag(status(false))", 0), ('value(label("中😀"))', "中😀"),
    ('value(label(""))', ""), ('value(field("2"))', "expected JSON integer"),
    ("value(field(2.0))", "expected JSON integer"),
    ("value(field(none))", "expected JSON integer"),
    ("value(field(a.Row(1)))", "expected JSON integer"),
    ("value(label([1]))", "expected JSON string"),
    ('flag(status("true"))', "expected JSON boolean"),
    ("value(number(9007199254740993))", "inexact integer"),
    ('value(j.get_bool(d.new(),"active"))', "missing JSON field"),
    ('value(j.get_int(Row(1),"n"))', "expected JSON object"),
    ('value(j.get_string({n:"ok"},"n"))', "expected JSON object"),
    ('value(j.get_float([1],"n"))', "expected JSON object"),
    ('value(j.get_int(asObject(1),asObject(false)["中😀"]))', "expected JSON key"),
]

PRIVATE = [
    ("E086", "type R{n:int} pub f(xs:#[R])=>0"),
    ("E086", "type R{n:int} pub f():#[R]=>[]"),
    ("E086", "type R{n:int} pub type B{xs:#[R]}"),
    ("E086", "type R{n:int} pub f():result[#[R],string]=>ok([])"),
]
BAD = [
    ("E095", "f(xs:#[a.Private])=>1 main()=>{}"),
    ("E095", "f(xs:#[a.sum])=>1 main()=>{}"),
    ("E095", "f(xs:#[absent.Row])=>1 main()=>{}"),
    ("E070", "type B{xs:#[a.Private]} main()=>{}"),
    ("E073", "f():result[#[a.sum],string]=>ok([]) main()=>{}"),
    ("E072", "type A{n:[B]} type B{x:#[A]} main()=>{}"),
    ("E072", "type A{n:[B]} type B{x:#A} main()=>{}"),
    ("E005", "f(xs:[#[a.Row]])=>0 main()=>{}"),
    ("E005", "f():result[int,#[a.Row]]=>ok(1) main()=>{}"),
    ("E096", "main()=>{print(a.sum([a.Row(8),b.#Row(1)]))}"),
    ("E096", "main()=>{print(a.sum([a.Row(8),#none]))}"),
    ("E096", "main()=>{print(a.sum([a.Row(2).#n]))}"),
    ("E096", 'main()=>{print("中😀",a.sum(push([a.Row(2)],b.#Row(3))))}'),
    ("E096", "main()=>{let v=[b.Row(1)] print(a.sum(#v))}"),
    ("E096", "main()=>{print(a.sum([0,a.Row(1),b.#Row(2)][1..]))}"),
    ("E097", "f():[a.Row]=>[b.#Row(1)] main()=>{}"),
    ("E097", "f():[a.Row]=>{ret [a.Row(1),#false]} main()=>{}"),
    ("E071", "main()=>{let batch=a.Batch{rows:[b.#Row(1)]}}"),
    ("E071", "main()=>{let batch=a.Batch([a.Row(2),#1])}"),
    ("E075", "f():result[[a.Row],string]=>ok([b.#Row(1)]) main()=>{}"),
    ("E075", "f():result[[b.Row],a.Issue]=>r.#read([]) main()=>{}"),
    ("E029", "f(xs:[a.Row])=>xs[0].#absent main()=>{}"),
    ("E029", "f(xs:[a.Row])=>{loop x in xs {print(x.#absent)} ret 0} main()=>{}"),
    ("E029", "f(x:a.Batch)=>x.rows[0].#absent main()=>{}"),
    ("E014", 'f(x:a.Batch)=>x.rows[0].n#+"!" main()=>{}'),
    ("E014", 'f(xs):result[int,a.Issue]=>{let rows=a.read(xs)? ret ok(rows[0].n#+"!")} main()=>{}'),
    ("E096", 'id(v)=>v app 80{GET "/"=>{ret 200 {n:a.sum(#id([b.Row(1)]))}}}'),
    ("E097", 'f(v):[a.Row]=>#v app 80{GET "/"=>{ret 200 {v:f([b.Row(1)])}}}'),
    ("E071", 'f(v)=>a.Batch(#v) app 80{GET "/"=>{ret 200 f([b.Row(1)])}}'),
    ("E071", 'type Box{xs} app 80{GET "/"=>{ret 200 Box(#[a.Row(1)])}}'),
    ("E071", 'type Box{xs} app 80{GET "/"=>{ret 200 Box(#[1,[2]])}}'),
    ("E071", 'app 80{GET "/"=>{ret 200 {row:a.#Row(1)}}}'),
    ("E028", 'app 80{GET "/"=>{ret 200 #{rows:a.read([a.Row(1)])}}}'),
    ("E028", 'id(x)=>x app 80{GET "/"=>{ret 200 #{items:[id(err("bad"))]}}}'),
    ("E028", 'import j "std/json" app 80{GET "/"=>{ret 200 #{n:j.get_int(none,"id")}}}'),
    ("E075", 'f(v):result[[a.Row],string]=>#ok(v) app 80{GET "/"=>{let x=f([1]) ret 200 {}}}'),
    ("E014", 'import j "std/json" main()=>{print(j.get_int(none,#1))}'),
    ("E075", 'import j "std/json" f(x):result[string,string]=>j.#get_bool(x,"v") main()=>{}'),
    ("E014", 'import j "std/json" f(x):result[int,string]=>{let v=j.get_int(x,"n")? ret ok(v#+"!")} main()=>{}'),
]

# Replace the first item too. This catches a stale proof that blindly uses
# the new first element as the witness for the rest of the array.
OTHER = "[model.gr.Row], got other.gr.Row at index "
FAULTS = [
    ('id(x)=>x main()=>{print(a.sum(|id([a.Row(1),b.Row(2)])))}', OTHER + "1"),
    ('main()=>{let~ xs=a.keep([a.Row(1)]) xs[]=b.Row(2) print(a.sum(|xs))}', OTHER + "1"),
    ('main()=>{let~ xs=a.keep([a.Row(1),a.Row(2)]) xs[1]=b.Row(3) print(a.sum(|xs))}', OTHER + "1"),
    ('main()=>{let~ xs=b.keep([b.Row(1),b.Row(2)]) xs[0]=a.Row(3) print(a.sum(|xs))}', OTHER + "1"),
    ('main()=>{let~ xs=b.keep([b.Row(1)]) xs[]=a.Row(3) print(a.sum(|xs))}', OTHER + "0"),
    ('main()=>{let~ xs=a.keep([a.Row(1)]) xs[]="secret" print(a.sum(|xs))}',
     "[model.gr.Row], got string at index 1"),
    ('main()=>{print(a.sum(b.|keep([b.Row(4)])))}', OTHER + "0"),
    ('f(x)=>a.|Batch(x) main()=>{print(f([b.Row(1)]))}', OTHER + "0"),
    ('f(x):[a.Row]=>|x main()=>{print(f([b.Row(1)]))}', OTHER + "0"),
    ('f(x):result[[a.Row],string]=>|ok(x) main()=>{print(f([b.Row(1)]))}', OTHER + "0"),
    ('type Row{n:int} f(v):[Row]=>|v main()=>{print(f([a.Row(1)]))}',
     "[Row], got model.gr.Row at index 0"),
    ('type Row{n:int} f(v):[a.Row]=>|v main()=>{print(f([Row(1)]))}', "[model.gr.Row], got Row at index 0"),
    ('f(v):[a.Row]=>|v main()=>{print(f([none]))}', "[model.gr.Row], got none at index 0"),
    ('f(v):[a.Row]=>|v main()=>{print(f([[]]))}', "[model.gr.Row], got array at index 0"),
]

# Both globals are written before the server publishes immutable snapshots.
# A mixed array still has RECORD tags throughout, but no single declaration.
SERVER = IMPORT + '''
repair()=>{let~ xs=[a.Row(1),b.Row(2)] xs[1]=a.Row(3) ret xs}
mix()=>{let~ xs=[a.Row(1),a.Row(2)] xs[1]=b.Row(0) ret xs}
let shared=repair()
let mixed=mix()
app PORT {
    GET "/" => { ret 200 {ready:true} }
    POST "/scores" (req) => {
        let~ rows=a.keep(shared)
        let value=req.json.n
        if value==0 {rows[1]=b.Row(0)}
        else if value==-2 {rows=mixed}
        else {rows[]=a.Row(value)}
        let snapshot=a.keep(|rows)
        let answers=chan()
        go {answers <- a.sum(snapshot)}
        let total=<-answers
        ret 200 {original:a.sum(shared),rows:a.Batch(snapshot).rows,sum:total}
    }
}
'''
REQUESTS = [
    (b'{"n":5}', 200, {"original": 4, "rows": [{"n": 1}, {"n": 3}, {"n": 5}], "sum": 9}),
    (b'{"n":0}', 500, INTERNAL),
    (b'{"n":-2}', 500, INTERNAL),
    (b'{"n":-1}', 200, {"original": 4, "rows": [{"n": 1}, {"n": 3}, {"n": -1}], "sum": 3}),
]


def check_records(exe, work, env):
    work.mkdir()
    for name in ("model.gr", "other.gr", "some[2].gr", "relay.gr"):
        path = work / name
        path.write_bytes((RELAY if name == "relay.gr" else MODEL).encode())
        expect(work, exe, "fmt", "-w", name)
        expect(work, exe, "fmt", "--check", name)
    if b"via(xs: [inner.Row]): [inner.Row]" not in (work / "relay.gr").read_bytes():
        raise AssertionError("lost qualified array spelling")
    compare(exe, work, env, FUNCTIONS, *zip(*PAIRS))
    errors(exe, work, TRANSITIVE)
    errors(exe, work, [(code, IMPORT + case) for code, case in BAD])
    source = work / "main.gr"
    source.write_bytes((IMPORT + "main()=>{print(a.sum([b.Row(1)]))}").encode())
    for lang, label in [("en", "argument type mismatch"), ("zh", "实参类型不匹配")]:
        check = subprocess.run([exe, "--lang=" + lang, "check", "--json", source.name],
                               cwd=work, env=EMPTY, timeout=30, capture_output=True)
        issue = json.loads(check.stdout)["diagnostics"][0]
        if (check.returncode != 1 or check.stderr or issue["code"] != "E096"
                or issue["message"] != label + ' "model.gr.Row != other.gr.Row"'):
            raise AssertionError((check.returncode, issue))
    # Folding must account for the tagged records before erasing type
    # names. User fields called tag or value cannot act as metadata.
    source.write_bytes(b'type R{tag:string,value:int} type Page{items:[R]} '
                       b'app 80{GET "/"=>{ret 200 Page([R("ok",4),R("err",5)])}}')
    ir = json.loads(subprocess.check_output([exe, "ir", source.name], cwd=work, env=EMPTY, timeout=60))
    _, actions, fixed = ir["modules"][-1]["routes"][0]
    if actions or not fixed or fixed[2] != '{"items":[{"tag":"ok","value":4},{"tag":"err","value":5}]}':
        raise AssertionError(f"wrong folded record response: {fixed!r}")
    source.write_bytes(b'import p "private.gr" main()=>{}')
    for code, program in PRIVATE:
        left, right = program.split("#")
        (work / "private.gr").write_bytes((left + right).encode())
        diagnose(exe, work, f"[{code}] private.gr:1:{len(left)+1} ".encode(), len(left.encode()))
    for program, detail in FAULTS:
        text, error = marked(source.name, IMPORT + program, ("R001", "type error: expected " + detail))
        source.write_bytes(text.encode())
        expect(work, exe, "check", source.name)
        expect(work, exe, "run", source.name, env=env, code=1, error=error)
    port = free_port()
    text, error = marked(source.name, SERVER.replace("PORT", str(port)), ("R001", "type error: expected " + OTHER + "1"))
    source.write_bytes(text.encode())
    binary = work / ("server" + SUFFIX)
    expect(work, exe, "check", "--warn-types", source.name)
    expect(work, exe, "build", source.name, "-o", binary, env=env)
    verify_arch(binary)
    with service([binary], port, EMPTY) as (proc, stop):
        for raw, status, body in REQUESTS:
            post(port, raw, status, body, "record array")
        stop()
        exited(proc, error=error * 2)
    print("Verified record arrays, snapshot identities, strict fields and HTTP recovery", flush=True)
    return [len(PAIRS), len(BAD) + len(PRIVATE) + len(TRANSITIVE), len(FAULTS), len(REQUESTS)]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        print(check_records(args.compiler.resolve(), Path(tmp).resolve() / "records", None))
