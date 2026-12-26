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
pub type Batch{names:[string],values:[float],enabled:[bool],ids:[int]}
pub type Issue{message:string}
pub readings(xs:[float]):result[[float],Issue]=>{
    if len(xs)==0 {ret err(Issue("empty"))}
    ret ok(xs)
}
pub flags(xs:[bool]):[bool]=>xs
pub labels(xs:[string]):result[[string],string]=>ok(xs)
pub type float{n:int}
pub number(xs:[float],x:float)=>x.n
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
batch()=>m.Batch{enabled:[true,false],names:["A","B"],ids:[4,8],values:[1.25,2.5]}
flag(x:bool)=>{if x {ret 1} ret 0}
score(xs):result[float,m.Issue]=>{
    let samples=m.readings(xs)?
    ret ok(samples[0]+0.25)
}
unwrap(x)=>{x ? {ok(v)=>ret v err(e)=>ret e.message}}
labels(xs):result[[string],string]=>m.labels(xs)
names(xs):result[string,string]=>{let labels=labels(xs)? ret ok(join(labels,"/"))}
ids():result[[int],string]=>ok([1,2])
changed():result[[bool],string]=>{
    let~ a=ids()?
    a[0]=true
    a[1]=false
    ret ok(a)
}
saved(b:m.Batch):float=>{
    let~ copy=b.values
    copy[0]=false
    ret b.values[0]
}
selected(b:m.Batch):float=>{
    let~ total=0.0
    let~ i=0
    loop enabled in b.enabled {
        if enabled {total=total+b.values[i]}
        i=i+1
    }
    ret total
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
    ('batch().names[1]', "B"), ("batch().ids[1]", 8),
    ('m.Batch(["x"],[0.5],[true],[1]).values[0]', 0.5),
    ("flag(m.flags(batch().enabled)[0])", 1), ("saved(batch())", 1.25),
    ("selected(batch())", 1.25), ("unwrap(score([1.0]))", 1.25),
    ('unwrap(score([]))', "empty"), ('unwrap(names(["甲","😀"]))', "甲/😀"),
    ("flag(unwrap(changed())[1])", 0), ("len(m.Batch([],[],[],[]).names)", 0),
    ("m.total(m.flags([]))", 0), ("m.number([1.0],m.float(42))", 42),
    ("len(m.flags([1,true,false][1..]))", 2),
    ("flag(m.flags(push([],true))[0])", 1),
    ("len(m.flags(m.ints([1])[..0]))", 0),
    ("len(m.Batch([],m.ints([]),[],[]).values)", 0),
]

# The marker locates the diagnostic for check, check --warn-types and emit.
BAD = [
    ("E095", "f(xs:#[bytes])=>1 main()=>{}"),
    ("E095", "f():#[number]=>[] main()=>{}"),
    ("E095", "type T{n:int} f(xs:#[Missing])=>1 main()=>{}"),
    ("E005", "f(xs:[#[int]])=>1 main()=>{}"),
    ("E005", "f():result[int,#[string]]=>ok(1) main()=>{}"),
    ("E005", "type T{xs:[#[string]]} main()=>{}"),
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
    ("E072", "type T{v:#[T]} main()=>{}"),
    ("E073", "type T{n:int} f():result[#[Missing],string]=>ok([]) main()=>{}"),
    ("E005", "f():result[[#[bool]],string]=>ok([]) main()=>{}"),
    ("E071", IMPORT + 'main()=>{let x=m.Batch(["a"],[2.0,#0],[],[])}'),
    ("E071", IMPORT + 'main()=>{let x=m.Batch{ids:[#none],enabled:[],values:[],names:[]}}'),
    ("E071", IMPORT + 'main()=>{let x=m.Batch([],[],[false,#0],[])}'),
    ("E071", 'type T{v:[string]} main()=>{let x=T([false,"中😀",#1][1..])}'),
    ("E071", 'type T{v:[bool]} main()=>{let a=[true,0] let x=T(#a)}'),
    ("E075", 'f():result[[float],string]=>ok([1.0,#1]) main()=>{}'),
    ("E075", 'f():result[[bool],string]=>{ret ok(push([false],#none))} main()=>{}'),
    ("E075", 'f():result[[int],string]=>ok(#"bad") main()=>{}'),
    ("E075", IMPORT + 'f():result[[int],string]=>m.#labels([]) main()=>{}'),
    ("E014", IMPORT + 'f(b:m.Batch)=>b.values[0]#+1 main()=>{}'),
    ("E014", IMPORT + 'f(b:m.Batch)=>{loop x in b.enabled {print(x#+1)} ret 1} main()=>{}'),
    ("E014", IMPORT + 'f():result[int,m.Issue]=>{let x=m.readings([])? ret ok(x[0]#+1)} main()=>{}'),
    ("E014", IMPORT + 'f()=>{m.labels([])?{ok(x)=>ret x[0]#-1 err(e)=>ret 0}} main()=>{}'),
    ("E096", IMPORT + 'main()=>{print(m.flags([#0]))}'),
    ("E097", 'f():[float]=>[1.0,#true] main()=>{}'),
    ("E071", 'type T{a:[bool]} make(v)=>T{a:#v} app 80{GET "/"=>{ret 200 make([1])}}'),
    ("E075", 'f(x):result[[float],string]=>#ok(x) app 80{GET "/"=>{let v=f([1]) ret 200 {}}}'),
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
    ('f(x)=>m.|Batch([],x,[],[]) main()=>{print(f([1.0,1]))}', "[float], got int at index 1"),
    ('type T{v:[int]} f(x)=>|T{v:x} main()=>{print(f([1,"secret"]))}', "[int], got string at index 1"),
    ('f(x):result[[bool],string]=>|ok(x) main()=>{print(f([true,2]))}', "[bool], got int at index 1"),
    ('id(x)=>ok(x) f(x):result[[int],string]=>|id(x) main()=>{print(f([false]))}', "[int], got bool at index 0"),
    ('main()=>{let~ a=m.flags([true]) a[0]=0 print(m.flags(|a))}', "[bool], got int at index 0"),
    ('f(x):[float]=>|x main()=>{print(f([1.5,false]))}', "[float], got bool at index 1"),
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
    for signature in (b"ints(xs: [int]): [int]", b"strings(xs: [string]): [string]",
                      b"readings(xs: [float]): result[[float], Issue]", b"enabled: [bool], ids: [int]"):
        if signature not in formatted:
            raise AssertionError(f"array signature changed: {formatted!r}")
    compare(exe, work, env, FUNCTIONS, *zip(*PAIRS))
    errors(exe, work, BAD)
    check_locations(exe, work)
    source = work / "main.gr"
    # An existing library function returning an untyped result can be
    # forwarded with a typed array payload. Preserve its error arm too.
    source.write_bytes(b'''import fs "std/fs"
read(file: string): result[[string], string] => fs.read_lines(file)
main() => {
    read(args()[0]) ? {
        ok(lines) => {print(join(lines, "/"))}
        err(reason) => {print(reason) exit(1)}
    }
}
''')
    (work / "lines.txt").write_bytes("A\r\n中😀\n".encode())
    reader = work / ("reader" + SUFFIX)
    expect(work, exe, "build", source.name, "-o", reader, env=env)
    expect(work, reader, "lines.txt", output="A/中😀\n".encode())
    expect(work, reader, "missing.txt", code=1, output=b"expected a regular file\n")
    (work / "bad.txt").write_bytes(b"\xff")
    expect(work, reader, "bad.txt", code=1, output=b"invalid UTF-8\n")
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
