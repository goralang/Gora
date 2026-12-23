"""Check W001 against explicit call (|) and constraint (^) markers."""

import subprocess

from runtime_cases import expect, EMPTY


# The same library is imported directly, through another library and by
# multiple callers. Its private helper deliberately shares a name with main.
LIB = "lib/计算 模块.gr"
MODULES = {
    LIB: 'pub type Box { n:int }\r\npub inc(x)=>inc_inner(x)\r\ninc_inner(n)=>{\r\n\tlet label="中😀" ret n ^+ 1\r\n}',
    "lib/pass.gr": 'import m "./计算 模块.gr" pub forward(value)=>m.inc(value)',
}
WARNINGS = [
    ('mul(x)=>x ^* 0.5 main()=>{print(|mul(2))}', "mul(x)", "float", "int", "*"),
    ('increment(x) => x ^+ 1\n\nmain() => {\n    print(|increment("3"))\n}', "increment(x)", "int", "string", "+"),
    ('import m "lib/计算 模块.gr" main()=>{print(m.|inc(false))}', "inc(x)", "int", "bool", "+"),
    ('import p "lib/pass.gr" inc_inner(x)=>x main()=>{\r\n\tlet s="😺" print(p.|forward(s))}',
     "forward(value)", "int", "string", "+"),
    ('main()=>{print(|f(2))} f(n)=>{let x=n ret g(x)} g(a)=>"v"^+a', "f(n)", "string", "int", "+"),
    ('add(a,b)=>a^+b main()=>{print(add(1,2),|add(1,"x"))}', "add(b)", "int", "string", "+"),
    ('sub(v)=>v ^- 1 main()=>{print(|sub(true))}', "sub(v)", "int", "bool", "-"),
    ('f(v)=>{if ^v {ret 1} ret 0} main()=>{print(|f(1))}', "f(v)", "bool", "int", "if"),
    ('f(items)=>{^loop x in items {} ret 0} main()=>{print(|f(1))}',
     "f(items)", "array or string or bytes or channel", "int", "loop"),
    ('size(v)=>^len(v) main()=>{print(|size(3))}', "size(v)", "array or string or bytes", "int", "len"),
    ('pick(i)=>[0,1]^[i] main()=>{print(|pick("x"))}', "pick(i)", "int", "string", "[]"),
    ('type T{n:int} f(v)=>^T(v) main()=>{print(|f("s"))}', "f(v)", "int", "string", "T"),
    ('f(v):result[int,string]=>^ok(v) main()=>{print(|f("s"))}', "f(v)", "int", "string", "ok"),
    ('value()=>"abc" main()=>{let n=|value() print(n ^* 2)}', "value()", "int", "string", "*"),
    ('id(x)=>x main()=>{print(|id(1)^+"s")}', "id()", "string", "int", "+"),
    ('twice(v)=>v ^* 2 let x=|twice("s") main()=>{print(x)}', "twice(v)", "int", "string", "*"),
    ('f(n)=>{let~ x=0 ^x=n ret x} main()=>{print(|f("s"))}', "f(n)", "int", "string", "set"),
    ('read(x)=>x.^id main()=>{print(|read(false))}', "read(x)", "record or object or request", "bool", "id"),
    ('import m "lib/计算 模块.gr" type Box{n:int} type Outer{x:Box} f(x)=>^Outer(x) '
     'main()=>{print(|f(m.Box(1)))}', "f(x)", "main.gr.Box", "lib/计算 模块.gr.Box", "Outer"),
    ('f(n)=>n ^+ 1 app 80{GET "/:id"(r)=>{ret 200 {n:|f(r.id)}}}', "f(n)", "int", "string", "+"),
]

QUIET = [
    'sub(x,y)=>x-y main()=>{print(sub(2,1),sub(2.0,1.0))}',
    'increment(x)=>x+1 main()=>{print(increment(3))}',
    'import m "lib/计算 模块.gr" main()=>{print(m.inc(3))}',
    'import p "lib/pass.gr" main()=>{print(p.forward(3))}',
    'add(a,b)=>a+b main()=>{print(add(1,2),add("a","b"))}',
    'same(x)=>x==none main()=>{print(same(false),same([1]),same(none))}',
    'same(x)=>x==1 main()=>{print(same(none))}',
    'f(x)=>{if x==none {ret 0} ret x+1} main()=>{print(f(none))}',
    'f(x)=>{if false {ret x-1} ret x} main()=>{print(f("x"))}',
    'f(x)=>{if true {let x=2 print(x-1)} ret x+"!"} main()=>{print(f("a"))}',
    'import b "std/bytes" f(x)=>len(x) main()=>{print(f("abc"),f([1]),f(b.from_text("abc")))}',
    'f(n)=>n+1 main()=>{print(f(args()[0]))}',
    'f(n)=>n+1 app 80{POST "/"(r)=>{ret 200 {n:f(r.json.n)}}}',
    'f(n)=>n+1 pick(x)=>{if x {ret 1} ret "s"} main()=>{print(f(pick(len(args())==0)))}',
    'import m "lib/计算 模块.gr" type Outer{x:m.Box} f(x)=>Outer(x) main()=>{print(f(m.Box(1)))}',
    'f(x)=>{let~ r=ok(1) r=x ret r} g():result[int,string]=>ok(2) main()=>{print(f(g()))}',
    'f(x)=>g(x) g(x)=>f(x) main()=>{print(f("x"))}',
    'f(n)=>n+1 main()=>{let ignored=write_file("effect","x") print(f(1))}',
]


def write_sources(work, program):
    positions = {}
    for name, source in {**MODULES, "main.gr": program}.items():
        for marker, other in (("|", "^"), ("^", "|")):
            if marker in source:
                before, _ = source.replace(other, "").split(marker)
                lines = before.split("\n")
                positions[marker] = f"{name}:{len(lines)}:{len(lines[-1])+1} [{len(before.encode())}]"
        (work / name).write_bytes(source.replace("|", "").replace("^", "").encode())
    return positions


def check_type_warnings(exe, work, env):
    (work / "lib").mkdir(parents=True)
    for program, subject, want, got, op in WARNINGS:
        where = write_sources(work, program)
        expect(work, exe, "check", "main.gr")
        prefix = f"[W001] {where['|']} {subject}"
        en = " return value" if subject.endswith("()") else ""
        zh = " 的返回值" if subject.endswith("()") else ""
        for lang, message in (
            ("en", f"{prefix}{en} expects {want}, got {got}\n  type required by {op} at {where['^']}\n"),
            ("zh", f"{prefix}{zh} 需要 {want.replace(' or ', ' 或 ')}，实际为 {got}\n  类型约束来自 {op}，位置 {where['^']}\n"),
        ):
            expect(work, exe, "--lang=" + lang, "check", "--warn-types", "main.gr", error=message.encode())
        if "app 80" not in program:
            # A static warning must agree with the actual failing operation.
            run = subprocess.run([exe, "run", "main.gr"], cwd=work, env=env, capture_output=True, timeout=120)
            location = where["^"].rsplit(" ", 1)[0]
            if run.returncode != 1 or not run.stderr.startswith(f"[R001] {location} ".encode()):
                raise AssertionError(f"{program}: expected R001 at {location}, got {run.stderr!r}")
    for program in QUIET:
        write_sources(work, program)
        expect(work, exe, "check", "main.gr")
        expect(work, exe, "check", "--warn-types", "main.gr")
    if (work / "effect").exists():
        raise AssertionError("type warnings executed user code")
    # A dynamic argument can still fail at run time. Keep the program's
    # original result, and do not let a compiler flag swallow a run argument.
    write_sources(work, 'f(x)=>x+1 main()=>{print(f(args()[0]))}')
    expect(work, exe, "run", "main.gr", "--", "--warn-types", env=env, code=1,
           error=b"[R001] main.gr:1:8 type error: expected string, got int\n")
    write_sources(work, 'f(x)=>x+1 main()=>{print(f("s")) print(f(false))}')
    expect(work, exe, "check", "--warn-types", "main.gr",
           error=b"[W001] main.gr:1:26 [25] f(x) expects int, got string\n  type required by + at main.gr:1:8 [7]\n")
    # The standard error must win even if the earlier function call
    # would produce a warning in an otherwise valid program.
    write_sources(work, 'f(x)=>x+1 main()=>{print(f("s")) print(missing)}')
    for lang in ("--lang=en", "--lang=zh"):
        normal = subprocess.run([exe, lang, "check", "main.gr"], cwd=work, env=EMPTY,
                                capture_output=True, timeout=30)
        if not normal.stderr.startswith(b"[E011]") or b"[W001]" in normal.stderr:
            raise AssertionError(normal)
        expect(work, exe, lang, "check", "--warn-types", "main.gr", code=1, error=normal.stderr)
    for command in ("emit", "ir", "run", "build", "dev"):
        result = subprocess.run([exe, command, "--warn-types", "main.gr"], cwd=work, env=EMPTY,
                                capture_output=True, timeout=10)
        if result.returncode != 2 or result.stdout or not result.stderr.startswith(b"usage:"):
            raise AssertionError(f"unexpected flag handling: {result}")
    print(f"Verified {len(WARNINGS)} bilingual type warnings and {len(QUIET)} quiet cases", flush=True)
    return [len(WARNINGS), len(QUIET)]
