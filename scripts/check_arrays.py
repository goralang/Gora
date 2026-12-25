"""Check array contracts in folded routes and native programs."""

import argparse
from pathlib import Path
import tempfile

from check_http import free_port
from check_language import compare, errors
from check_scores import INTERNAL, post
from check_shutdown import exited, service
from diagnostics import marked
from evidence import SUFFIX
from runtime_cases import EMPTY, expect, verify_arch


MODEL = '''pub ints(xs:[int]):[int]=>xs
pub strings(xs:[string]):[string]=>{ret xs}
pub total(xs:[int]):int=>{
    let~ sum=0
    loop n in xs {sum=sum+n}
    ret sum
}
pub words(xs:[string]):string=>join(xs,"/")
pub add(x,ys:[int],z:int):int=>x+total(ys)+z
'''
IMPORT = 'import m "model.gr" '
FUNCTIONS = IMPORT + '''
id(x)=>x
prefix(end)=>m.total([1,"ignore"][..end])
extend(xs:[int]):[int]=>push(xs,4)
edit(xs:[int]):[int]=>{
    let~ out=xs
    out[]=3
    out[0]=5
    ret out
}
snapshot(xs:[int]):int=>{
    let~ out=m.ints(xs)
    let old=out
    let first=out[..1]
    out[0]="changed"
    out[]=9
    ret m.total(old)+m.total(first)
}
rewrite(xs:[int]):[string]=>{
    let~ out=xs
    out[0]="changed"
    ret out
}
repair():[int]=>{
    let~ out=[4,false]
    out[1]=2
    ret out
}
'''

# An empty array satisfies either annotation. Only the selected slice and
# the current value of a mutable binding must satisfy each new contract.
PAIRS = [
    ("m.total([80,90,100])", 270), ("m.total([])", 0), ("m.words([])", ""),
    ('m.words(["中","😀",""])', "中/😀/"),
    ("m.total(m.ints([3,8])[..1])", 3),
    ('m.words(m.strings(split("中😀","")))', "中/😀"),
    ('m.total([11,"x"][..1])', 11), ('m.words([0,"ok"][1..])', "ok"),
    ('m.total([false,3,"x"][1..2])', 3), ('m.words([1][..0])', ""),
    ('m.total(["x",false][1..1])', 0), ("prefix(1)", 1),
    ('m.words(push(["a"],"b")[..])', "a/b"),
    ("m.words(m.ints([]))", ""), ("m.total(m.strings([]))", 0),
    ("m.total(extend([1,2]))", 7), ("m.total(edit([9,1]))", 9),
    ("snapshot([2,3])", 7), ("m.words(rewrite([4]))", "changed"),
    ("m.total(repair())", 6), ("m.total(id([1,2]))", 3),
    ('id([1,"ok",false])[1]', "ok"), ("m.add(1,[2,3],4)", 10),
    ("m.total([m.ints([5,7])][0])", 12), ('m.strings(["a","b"])[1]+"!"', "b!"),
]

# The marker locates the diagnostic for check, check --warn-types and emit.
BAD = [
    ("E095", "f(xs:#[bool])=>1 main()=>{}"),
    ("E095", "f():#[float]=>[] main()=>{}"),
    ("E095", "type T{n:int} f(xs:#[T])=>1 main()=>{}"),
    ("E005", "f(xs:[#[int]])=>1 main()=>{}"),
    ("E005", "f():result[#[int],string]=>ok([]) main()=>{}"),
    ("E005", "type T{xs:#[string]} main()=>{}"),
    ("E096", 'f(xs:[int])=>1 main()=>{print(f(#"bad"))}'),
    ("E096", "f(xs:[string])=>1 main()=>{print(f(#1))}"),
    ("E096", 'f(xs:[int])=>1 main()=>{print(f([80,#"90",100]))}'),
    ("E096", IMPORT + 'main()=>{print(m.words(["中😀",#42]))}'),
    ("E096", IMPORT + "main()=>{print(m.total([1,#none]))}"),
    ("E096", IMPORT + "main()=>{print(m.total([#1.0]))}"),
    ("E096", IMPORT + "main()=>{print(m.total([1,#[2]]))}"),
    ("E096", IMPORT + 'main()=>{let items=[1,"s"] print(m.total(#items))}'),
    ("E096", IMPORT + 'f(x)=>m.total([x,1,#"bad",false]) main()=>{}'),
    ("E096", IMPORT + 'main()=>{print(m.total(push([1],#"bad")))}'),
    ("E096", IMPORT + 'main()=>{let a=["ok",1] print(m.words(push(#a,"last")))}'),
    ("E097", 'f(x):[string]=>push(push(x,#3),"ok") main()=>{}'),
    ("E095", IMPORT + "f(x:#[m.Nope])=>1 main()=>{}"),
    ("E014", 'f(xs:[int])=>xs[0]#+"!" main()=>{}'),
    ("E014", 'f(xs:[string])=>{loop x in xs {print(x#-1)} ret 0} main()=>{}'),
    ("E097", 'f():[int]=>#"x" main()=>{}'),
    ("E097", "f():[string]=>[ #false ] main()=>{}"),
    ("E097", 'f():[int]=>{if true{ret [1,#"s"]} ret []} main()=>{}'),
    ("E096", IMPORT + 'id(x)=>x app 80{GET "/"=>{ret 200 {n:m.total(#id([1,"x"]))}}}'),
    ("E097", 'f(x):[int]=>#x app 80{GET "/"=>{ret 200 {v:f([1,false])}}}'),
    ("E096", IMPORT + 'app 80{GET "/"=>{let~ a=m.ints([1]) a[]=false ret 200 {n:m.total(#a)}}}'),
    ("E097", 'f(x):[string]=>x#[1..] app 80{GET "/"=>{ret 200 {v:f([1,2])}}}'),
    ("E034", IMPORT + 'app 80{GET "/"=>{ret 200 {x:m.total([false]#[..2])}}}'),
]

# Check the complete bilingual diagnostic, including byte and character
# positions after non-ASCII text. A qualified call points at its name.
LOCATIONS = [
    ("E096", "[int] != string", 'main()=>{\n    print("中😀",m.add(1,m.#words(["a"]),2))\n}'),
    ("E096", "int != string", 'main()=>{\n    print(m.total([false,"中😀",1,#"bad",false][2..5]))\n}'),
    ("E096", "int != bool", 'f(x)=>\n    m.total([x,1,#false,"outside"][..3])\nmain()=>{}'),
    ("E096", "string != int", 'main()=>{\n    print(m.words(push(["中😀"],#4)[..]))\n}'),
    ("E097", "[int] != string", 'f():[int]=>{\n    ret m.#words(["a"])\n}\nmain()=>{}'),
    ("E097", "string != int", 'f():[string]=>\n    ["中😀",m.#total([1])][1..]\nmain()=>{}'),
    ("E097", "int != string", 'f(x):[int]=>{\n    if x{ret [1,#"bad"][..]}\n    ret []\n}\nmain()=>{}'),
    ("E097", "string != bool", 'f():[string]=>{\n    let a=["ok",false]\n    ret #a[..]\n}\nmain()=>{}'),
]


def check_locations(exe, work):
    messages = {"E096": ("argument type mismatch", "实参类型不匹配"),
                "E097": ("return type mismatch", "返回值类型不匹配")}
    for code, detail, program in LOCATIONS:
        left, right = (IMPORT.rstrip() + "\n" + program).split("#")
        (work / "main.gr").write_bytes((left + right).encode())
        line = left.count("\n") + 1
        column = len(left.rsplit("\n", 1)[-1]) + 1
        position = f"[{code}] main.gr:{line}:{column} [{len(left.encode())}]"
        for lang, message in zip(("en", "zh"), messages[code]):
            error = f'{position} {message} "{detail}"\n'.encode()
            for command in (("check",), ("check", "--warn-types"), ("emit",)):
                expect(work, exe, "--lang=" + lang, *command, "main.gr", code=1, error=error)


# Force unknown values past checking. A stale successful check on the old
# array must not hide a later incompatible replacement or append.
FAULTS = [
    ('id(x)=>x f(xs:[int])=>1 main()=>{print(f(|id("x")))}', "[int], got string"),
    ('id(x)=>x main()=>{print(m.total(|id([1,"secret",false])))}', "[int], got string at index 1"),
    ('id(x)=>x main()=>{print(m.words(|id(["s",true])))}', "[string], got bool at index 1"),
    ('f(x):[int]=>|x main()=>{print(f([1,2.0]))}', "[int], got float at index 1"),
    ('f(x):[string]=>{ret |x} main()=>{print(f([1]))}', "[string], got int at index 0"),
    ('main()=>{print(m.total(m.|strings(["s"])))}', "[int], got string at index 0"),
    ('main()=>{let~ a=m.ints([1]) a[]=false print(m.total(|a))}', "[int], got bool at index 1"),
    ('main()=>{let~ a=m.strings(["a","b"]) a[1]=3 print(m.words(|a))}', "[string], got int at index 1"),
]

SERVER = IMPORT + '''
repair()=>{let~ xs=[false,2] xs[0]=0 ret xs}
let shared=repair()
app PORT {
    GET "/" => { ret 200 {ready:true} }
    POST "/scores" (r) => {
        let~ local=shared
        let data=m.ints(r.json.|scores)
        let answers=chan()
        go { answers <- m.total(data) }
        let sum=<-answers
        local[1]=sum
        ret 200 {sum:m.total(local),seed:m.total(shared)}
    }
}
'''
REQUESTS = [
    (b'{"scores":[80,90,100]}', 200, {"seed": 2, "sum": 270}),
    (b'{"scores":[1,"secret",3]}', 500, INTERNAL),
    (b'{"scores":[]}', 200, {"seed": 2, "sum": 0}),
]


def check_requests(exe, work, env):
    # A contract failure is a program error. Keep its location and index in
    # the server log only. The next request still sees the startup snapshot.
    port = free_port()
    source = work / "server.gr"
    text, error = marked(source.name, SERVER.replace("PORT", str(port)),
                         ("R001", "type error: expected [int], got string at index 1"))
    source.write_bytes(text.encode())
    binary = work / ("server" + SUFFIX)
    expect(work, exe, "check", "--warn-types", source.name)
    expect(work, exe, "build", source.name, "-o", binary, env=env)
    verify_arch(binary)
    with service([binary], port, EMPTY) as (proc, stop):
        for raw, status, body in REQUESTS:
            post(port, raw, status, body, "array contract")
        stop()
        exited(proc, error=error)


def check_arrays(exe, work, env):
    work.mkdir()
    model = work / "model.gr"
    model.write_bytes(MODEL.encode())
    expect(work, exe, "fmt", "-w", model.name)
    expect(work, exe, "fmt", "--check", model.name)
    formatted = model.read_bytes()
    for signature in (b"ints(xs: [int]): [int]", b"strings(xs: [string]): [string]"):
        if signature not in formatted:
            raise AssertionError(f"array signature changed: {formatted!r}")
    compare(exe, work, env, FUNCTIONS, *zip(*PAIRS))
    errors(exe, work, BAD)
    check_locations(exe, work)
    source = work / "main.gr"
    # Passing an array to an unannotated scalar operation still produces
    # an optional warning at the call, independent of the explicit contract.
    source.write_bytes((IMPORT + "increment(x)=>x+1 main()=>{print(increment(m.ints([1])))}").encode())
    expect(work, exe, "check", source.name)
    expect(work, exe, "--lang=en", "check", "--warn-types", source.name,
           error=b"[W001] main.gr:1:54 [53] increment(x) expects int, got array\n"
                 b"  type required by + at main.gr:1:36 [35]\n")
    for program, detail in FAULTS:
        text, error = marked(source.name, IMPORT + program, ("R001", "type error: expected " + detail))
        source.write_bytes(text.encode())
        expect(work, exe, "check", source.name)
        expect(work, exe, "run", source.name, env=env, code=1, error=error)
    check_requests(exe, work, env)
    print("Verified array contracts across modules, mutations, folded routes, CLI and HTTP", flush=True)
    return [len(PAIRS), len(BAD) + len(LOCATIONS), len(FAULTS), len(REQUESTS)]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        check_arrays(args.compiler.resolve(), Path(tmp).resolve() / "arrays", None)
