"""Use the same Gora expressions for folded routes and native CLI programs."""
import json
import subprocess

from check_limits import diagnose
from runtime_cases import EMPTY, expect


# Exercise propagation across modules, including a nominal error payload.
LIBRARY = '''import n "std/num"
pub type Problem { line: int, message: string }
pub parse(s): result[int,string] => {
    let value = n.parse_int(s)?
    ret ok(value)
}
pub checked(x): result[int,Problem] => {
    if x < 1 { ret err(Problem(7,"invalid port")) }
    ret ok(x)
}
'''
FUNCTIONS = '''import n "std/num"
import lib "lib.gr"
read(s): result[string,string] => {
    let~ value = lib.parse(s)?
    if value == 7 { value = value + 1 }
    ret ok(n.format_int(value))
}
decimal(s) => {
    read(s) ? { ok(value) => ret value err(reason) => ret reason }
}
port(x): result[string,lib.Problem] => {
    loop v in [x] {
        if v != 1 {
            let p = lib.checked(v)?
            ret ok(n.format_int(p))
        }
    }
    ret ok("default")
}
describe(x) => {
    port(x) ? {
        ok(value) => ret value
        err(d) => ret n.format_int(d.line) + " " + d.message
    }
}
id(x) => x
'''
DECIMALS = {
    "0": "0", "-0": "0", "+0009": "9", "7": "8", "-42": "-42",
    "9223372036854775807": "9223372036854775807",
    "-9223372036854775808": "-9223372036854775808",
    "+9223372036854775808": "integer overflow", "-9223372036854775809": "integer overflow",
    "9"*128: "integer overflow", "9"*128+"x": "invalid integer",
    "": "invalid integer", "-": "invalid integer", "+": "invalid integer",
    " 1": "invalid integer", "1\n": "invalid integer", "1_0": "invalid integer",
    "0x1": "invalid integer", "1.0": "invalid integer", "１": "invalid integer",
    "1\x002": "invalid integer",
}
EXPRESSIONS = [
    ("false && 1/0==0", False), ("true || [1][2]==0", True),
    ("true || false && false", True), ("(true || false) && false", False),
    ("!false && 2+3*4==14 || false", True), ("!!true && !true != false", False),
    ("false && id(3)", False), ("true || id(3)", True),
    ("true && (false || true && id(false))", False),
    ("describe(0)", "7 invalid port"), ("describe(1)", "default"), ("describe(42)", "42"),
    *[(f"decimal({json.dumps(s, ensure_ascii=False)})", want) for s, want in DECIMALS.items()],
]
# A separate marker avoids ambiguity with the || operator.
ERRORS = [
    ("E001", "main()=>{print(true #& false)}"),
    ("E001", "main()=>{print(true #| false)}"),
    ("E014", "main()=>{print(false #&& 1)}"),
    ("E014", "main()=>{print(1 #|| true)}"),
    ("E014", "main()=>{print(#!0)}"),
    ("E011", "main()=>{print(true || #missing)}"),
    ("E015", "app 80{GET \"/\"=>{ret 200 {x:true && 1#/0==0}}}"),
    ("E034", "app 80{GET \"/\"=>{ret 200 {x:false || [1]#[2]==1}}}"),
    ("E014", 'import n "std/num" main()=>{print(n.#parse_int(1))}'),
    ("E014", 'import n "std/num" main()=>{print(n.#format_int(true))}'),
    ("E090", "main()=>{let x=ok(1)#?}"),
    ("E090", 'app 80{GET "/"=>{let x=ok(1)#? ret 200 {}}}'),
    ("E026", "f():result[int,string]=>{let n=1#? ret ok(n)} main()=>{}"),
    ("E075", 'import lib "lib.gr" f():result[int,string]=>{let x=lib.checked(0)#? ret ok(x)} main()=>{}'),
    ("E075", 'import n "std/num" type D{x:int} f():result[int,D]=>{let x=n.parse_int("1")#? ret ok(x)} main()=>{}'),
]


def check_flow(exe, work, env):
    work.mkdir()
    (work / "lib.gr").write_bytes(LIBRARY.encode())
    source = work / "main.gr"
    for code, marked in ERRORS:
        left, right = marked.split("#")
        source.write_bytes((left + right).encode())
        diagnose(exe, work, f"[{code}] main.gr:1:{len(left)+1} ".encode(), len(left.encode()))

    fields = ",".join(f"x{i}:{expr}" for i, (expr, _) in enumerate(EXPRESSIONS))
    source.write_bytes((FUNCTIONS + 'app 80{GET "/"=>{ret 200 {' + fields + '}}}').encode())
    ir = json.loads(subprocess.check_output([exe, "ir", source.name], cwd=work, env=EMPTY, timeout=60))
    _, actions, fixed = ir["modules"][-1]["routes"][0]
    expected = {f"x{i}": value for i, (_, value) in enumerate(EXPRESSIONS)}
    if actions or not fixed or json.loads(fixed[2]) != expected:
        raise AssertionError(f"unexpected folded result: {fixed!r}")

    calls = "\n".join(f"print({expr})" for expr, _ in EXPRESSIONS)
    source.write_bytes((FUNCTIONS + '''mark(b)=>{print("called",b) ret b}
stop():result[int,string]=>{let v=lib.parse("x")? print("unreachable") ret ok(v)}
main()=>{
    print(false && mark(true),true || mark(false))
    let a=true && mark(true)
    let b=false || mark(false)
    print(a,b,stop())
''' + calls + "\n}").encode())
    expect(work, exe, "check", "--warn-types", source.name)
    expect(work, exe, "fmt", "-w", source.name)
    expect(work, exe, "fmt", "--check", source.name)
    output = "false true\ncalled true\ncalled false\ntrue false {false invalid integer}\n"
    for _, value in EXPRESSIONS:
        output += (str(value).lower() if isinstance(value, bool) else value) + "\n"
    expect(work, exe, "run", source.name, output=output.encode(), env=env)
    for statement, reason in [
        ("true && id(1)", "expected bool, got int"),
        ("false || id(1)", "expected bool, got int"),
        ("id(1) && false", "expected bool, got int"),
        ("!id(1)", "expected bool, got int"),
    ]:
        source.write_text(f"id(x)=>x\nmain()=>{{print({statement})}}", encoding="ascii")
        column = len("main()=>{print(") + 1 + next(i for i, c in enumerate(statement) if c in "&|!")
        expect(work, exe, "run", source.name, env=env, code=1,
               error=f"[R001] main.gr:2:{column} type error: {reason}\n".encode())
    print(f"Verified {len(EXPRESSIONS)} folded/native expression pairs and {len(ERRORS)} diagnostics", flush=True)
    return [len(EXPRESSIONS), len(ERRORS)]
