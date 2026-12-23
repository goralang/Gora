"""Compare folded routes, CLI execution and live channels on the same SDK."""
from contextlib import closing
from http.client import HTTPConnection
import json
import subprocess

from check_http import free_port
from check_limits import diagnose
from check_shutdown import service, exited
from runtime_cases import EMPTY, expect


LOOPS = '''
sum() => {
    let~ total = 0
    loop i in [1,2,3,4] {
        if i == 2 { continue }
        if i == 4 { break }
        loop j in [0,1,2,3] {
            ok(j) ? {
                ok(x) => {
                    if x == 0 { continue }
                    if x == 2 { break }
                    total = total + i * 10 + x
                }
                err(e) => { break }
            }
        }
        total = total + i
    }
    loop n in [] { break }
    ret total
}
letters() => {
    let~ s = ""
    loop x in "我😀中!文" {
        if x == "😀" { continue }
        if x == "!" { break }
        s = s + x
    }
    ret s
}
break(x) => ok(x)
legacy() => {
    let~ continue = [0]
    continue[0] = 7
    break(continue[0]) ? { ok(x) => ret x err(e) => ret 0 }
}
'''
JUMPS = [
    ("E094", 'main()=>{#break}'),
    ("E094", 'f()=>{#continue} main()=>{loop x in [1]{print(f())}}'),
    ("E094", 'app 80{GET "/"=>{loop x in [1]{go{#break}} ret 200 {}}}'),
    ("E023", 'main()=>{loop n in [1]{continue #print(n)}}'),
    ("E023", 'main()=>{loop n in [1]{if true{break}else{continue} #print(n)}}'),
    ("E020", 'f()=>{loop x in [1]{break}#} main()=>{}'),
]


def errors(exe, work, cases):
    for code, marked in cases:
        left, right = marked.split("#")
        (work / "main.gr").write_bytes((left + right).encode())
        diagnose(exe, work, f"[{code}] main.gr:1:{len(left)+1} ".encode(), len(left.encode()))


def compare(exe, work, env, functions, expressions, expected):
    source = work / "main.gr"
    fields = ",".join(f"x{i}:{expr}" for i, expr in enumerate(expressions))
    source.write_bytes((functions + 'app 80{GET "/"=>{ret 200 {' + fields + '}}}').encode())
    ir = json.loads(subprocess.check_output([exe, "ir", source.name], cwd=work, env=EMPTY, timeout=60))
    _, actions, fixed = ir["modules"][-1]["routes"][0]
    want = {f"x{i}": value for i, value in enumerate(expected)}
    got = json.loads(fixed[2]) if fixed else None
    if actions or got != want or any(type(got[key]) is not type(value) for key, value in want.items()):
        raise AssertionError(f"unexpected folded result: {fixed!r}")
    calls = "\n".join(f"print({expr})" for expr in expressions)
    source.write_bytes((functions + "main()=>{" + calls + "}").encode())
    expect(work, exe, "check", "--warn-types", source.name)
    expect(work, exe, "fmt", "-w", source.name)
    expect(work, exe, "fmt", "--check", source.name)
    output = "".join(f"{v}\n" for v in expected)
    expect(work, exe, "run", source.name, output=output.encode(), env=env)



MODEL = '''pub type Box { value:int }
pub wrap(n:int):Box=>Box(n)
pub read(b:Box):int=>b.value
pub add(x:int,y,z:int):int=>x+y+z
pub valid(x:int):result[int,string]=>ok(x)
'''
TYPED = '''import m "model.gr"
id(x)=>x
pick(a:m.Box,b:m.Box,take:bool):m.Box=>{if take {ret a} ret b}
first(n:int):int=>{if n==0 {ret 1} ret n*first(n-1)}
unpack(x:int):int=>{m.valid(x)?{ok(v)=>ret v err(e)=>ret 0}}
'''
BAD_TYPES = [
    ("E095", 'f(x:#Missing)=>x main()=>{}'),
    ("E095", 'f():#Missing=>1 main()=>{}'),
    ("E096", 'f(x:int)=>1 main()=>{print(f(#"a"))}'),
    ("E096", 'import m "model.gr" main()=>{print(m.add(1,2,#true))}'),
    ("E096", 'import m "model.gr" type Box{value:int} main()=>{print(m.read(#Box(1)))}'),
    ("E096", 'import m "model.gr" main()=>{print(m.wrap(m.#wrap(1)))}'),
    ("E097", 'import m "model.gr" type Box{value:int} f():m.Box=>#Box(1) main()=>{}'),
    ("E097", 'f(x:int):string=>{if true{ret #x} ret ""} main()=>{}'),
    ("E097", 'f():int=>#ok(1) main()=>{}'),
    ("E014", 'f(x:int)=>x#+true main()=>{}'),
    ("E090", 'f():int=>{let x=ok(1)#? ret x} main()=>{}'),
    ("E020", 'main():int=>{#}'),
    ("E096", 'f(x:int)=>1 id(x)=>x app 80{GET "/"=>{ret 200 {x:f(#id(false))}}}'),
    ("E097", 'f(x):int=>#x app 80{GET "/"=>{ret 200 {x:f(false)}}}'),
]


def contracts(exe, work, env):
    (work / "model.gr").write_bytes(MODEL.encode())
    errors(exe, work, BAD_TYPES)
    source = work / "main.gr"
    source.write_bytes(b'import m "private.gr" main()=>{}')
    for decl in ("pub f(x:#Secret)=>1", "pub f():#Secret=>Secret(0)"):
        left, right = ("type Secret { n:int } " + decl).split("#")
        (work / "private.gr").write_bytes((left + right).encode())
        diagnose(exe, work, f"[E086] private.gr:1:{len(left)+1} ".encode(), len(left))
    compare(exe, work, env, TYPED, [
        "m.read(pick(m.wrap(2),m.wrap(3),false))", "m.add(1,2,4)", "first(5)",
        "m.read(id(m.wrap(9)))", "unpack(7)", 'id("ok")', "id(0)"], [3, 7, 120, 9, 7, "ok", 0])
    for marked in ['id(x)=>x f(x:int)=>1 main()=>{print(f(#id("a")))}',
                   'f(x):int=>#x main()=>{print(f("a"))}']:
        left, right = marked.split("#")
        source.write_bytes((left + right).encode())
        expect(work, exe, "check", source.name)
        expect(work, exe, "run", source.name, env=env, code=1,
               error=f"[R001] main.gr:1:{len(left)+1} type error: expected int, got string\n".encode())
    print("Verified optional parameter and return types across modules", flush=True)


def check_language(exe, work, env, build):
    work.mkdir()
    contracts(exe, work, env)
    # Exact int64 arithmetic must survive the addition of a floating type.
    compare(exe, work, env, "type float { n:int }\ntype Box { value:float }\nid(x)=>x\n", [
        "9007199254740992 + id(1)", "Box(id(float(9007199254740993))).value.n",
        "id(-7) / 3", "id(-7) % 3", "-9223372036854775808 % id(-1)",
    ], [9007199254740993, 9007199254740993, -2, -1, 0])
    errors(exe, work, JUMPS)
    compare(exe, work, env, LOOPS, ["sum()", "letters()", "legacy()"], [46, "我中", 7])
    port = free_port()
    src = work / "main.gr"
    src.write_text('app ' + str(port) + ''' {
    GET "/" => { ret 200 {ready:true} }
    GET "/stream" => {
        let ch = chan()
        go {
            loop x in [0,1,2,3,4] {
                if x == 0 { continue }
                if x == 4 { break }
                ch <- x
            }
            close(ch)
        }
        let~ total = 0
        loop x in ch {
            if x == 1 { continue }
            if x == 3 { break }
            total = total + x
        }
        ret 200 {total:total}
    }
}''', encoding="ascii")
    binary = build(("loop-channel", src))
    with service([binary], port, EMPTY) as (proc, notify):
        with closing(HTTPConnection("127.0.0.1", port, timeout=5)) as client:
            client.request("GET", "/stream")
            reply = client.getresponse()
            if reply.status != 200 or json.loads(reply.read()) != {"total": 2}:
                raise AssertionError("wrong channel iteration result")
        notify()
        exited(proc)
    print("Verified loop control in folded, native and concurrent routes", flush=True)
