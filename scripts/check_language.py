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
    if actions or not fixed or json.loads(fixed[2]) != {f"x{i}": v for i, v in enumerate(expected)}:
        raise AssertionError(f"unexpected folded result: {fixed!r}")
    calls = "\n".join(f"print({expr})" for expr in expressions)
    source.write_bytes((functions + "main()=>{" + calls + "}").encode())
    expect(work, exe, "check", "--warn-types", source.name)
    expect(work, exe, "fmt", "-w", source.name)
    expect(work, exe, "fmt", "--check", source.name)
    output = "".join(f"{v}\n" for v in expected)
    expect(work, exe, "run", source.name, output=output.encode(), env=env)


def check_language(exe, work, env, build):
    work.mkdir()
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
