"""Configuration APIs in the installed SDK. Keep all test inputs synthetic."""
import os
from pathlib import Path
import stat

from check_language import errors
from check_limits import diagnose
from runtime_cases import EMPTY, expect

SOURCE = Path(__file__).parent.resolve() / "testdata/llvm/config.gr"
LIMIT = 16 << 20
BAD = [
    ("E014", 'import e "std/env" main()=>{print(e.get(#1))}'),
    ("E014", 'import f "std/fs" main()=>{print(f.read_limit("x",#1.5))}'),
    ("E014", 'import p "std/path" main()=>{print(p.join("x",#false))}'),
    ("E014", 'import j "std/json" main()=>{print(j.at([],#"key"))}'),
    ("E014", 'import j "std/json" main()=>{print(j.get(1,#2))}'),
    ("E022", 'import e "std/env" main()=>{print(e.#has())}'),
    ("E044", 'import e "std/env" app 80{GET "/"=>{let x=e.#get("KEY") ret 200 {}}}'),
    ("E044", 'import p "std/path" app 80{GET "/:id"(r)=>{let x=p.#cwd() ret 200 {}}}'),
    ("E044", 'import f "std/fs" app 80{GET "/"=>{let x=f.#write_text("x","a") ret 200 {}}}'),
    ("E044", 'import j "std/json" app 80{GET "/"=>{let x=j.#decode("{}") ret 200 {}}}'),
]


def check_settings(exe, work, config, build):
    work.mkdir()
    errors(exe, work, BAD)
    (work / "main.gr").write_bytes(b'import m "lib.gr" app 80{GET "/"=>{let x=m.load() ret 200 {}}}')
    prefix = b'import env "std/env" pub load()=>env.'
    (work / "lib.gr").write_bytes(prefix + b'get("KEY")')
    diagnose(exe, work, f"[E044] lib.gr:1:{len(prefix)+1} ".encode(), len(prefix))
    if (work / "x").exists():
        raise AssertionError("checking a service wrote a file")
    expect(work, exe, "check", "--warn-types", SOURCE)
    binary = build(("settings-api", SOURCE))

    def run(*args, output, env=EMPTY):
        expect(work, binary, *args, env=env, output=output.encode())

    def ok(*values):
        return "".join("{true " + str(v) + "}\n" for v in values)

    def err(*values):
        return "".join("{false " + v + "}\n" for v in values)

    name = "GORA_TEST_VALUE"
    run("env", name, output=ok("false") + err("environment variable not found"))
    for value in ("", " 中😀=a "):
        run("env", name, env={**EMPTY, name: value}, output=ok("true", value))
    for key in ("", "a=b"):
        run("env", key, output=err("invalid environment name")*2)
    run("env", "k"*1024, output=ok("false") + err("environment variable not found"))
    run("env", "k"*1025, output=err("environment name too long")*2)
    run("env-size", env={**EMPTY, name: "x"*16384}, output=ok(16384))
    run("env-size", env={**EMPTY, name: "中"*5462}, output=err("environment value too large"))
    if os.name != "nt":
        run("env", name, env={**EMPTY, name: b"\xff"}, output=err("invalid UTF-8")*2)
    run("invalid", output=err("invalid environment name") + err("invalid path")*3 + err("invalid byte count")*2)
    if (work / "x").exists():
        raise AssertionError("NUL path truncated during write")

    run("path", "dir//./foo/../文.tar.gz", output=ok("dir/文.tar.gz", "dir", "文.tar.gz", ".gz", "false"))
    run("path", "../../.env", output=ok("../../.env", "../..", ".env", "", "false"))
    run("join", "dir/x", "../y", output=ok("dir/y"))
    run("join", ".", "", output=err("empty path"))
    here = work.resolve().as_posix()
    run("cwd", output=ok(here, here + "/config.json"))
    if os.name == "nt":
        run("path", r"C:\dir\..\..\a.txt", output=ok("C:/a.txt", "C:/", "a.txt", ".txt", "true"))
        run("path", r"\\host\share\..\x", output=ok("//host/share/x", "//host/share", "x", "", "true"))
        for raw in ("C:rel", r"\root", r"\\?\C:\file", r"dir\NUL.txt", "a:b"):
            run("path", raw, output=err("invalid path")*5)
        run("join", ".", "C:/x", output=err("expected a relative path"))
    else:
        run("path", r"a\b", output=ok(r"a\b", ".", r"a\b", "", "false"))
        run("path", "/../../", output=ok("/", "/", "", "", "true"))
        run("join", ".", "/x", output=err("expected a relative path"))
    (work / "length").write_bytes(b"a"*32768)
    run("length", output=ok(32768) + err("path too long", "environment name too long"))
    (work / "length").write_bytes(b"a"*32769)
    run("length", output=err("path too long", "path too long", "environment name too long"))

    item = work / "文 件.txt"
    run("file", item.name, output=ok("false") + err("file not found")*3)
    run("file", ".", output=ok("true", "directory") + err("expected a regular file")*2)
    run("write", "missing/file", output=err("file not found"))
    run("write", ".", output=err("expected a regular file"))
    item.write_bytes(b"")
    run("limit", item.name, output=ok(0, 0, 0))
    run("write", item.name, output=ok("none"))
    run("file", item.name, output=ok("true", "file", 7, "中😀"))
    run("limit", item.name, output=err("file too large")*2 + ok(7))
    if os.name == "nt" or os.geteuid() != 0:
        try:
            if os.name == "nt":
                item.chmod(stat.S_IREAD)
                run("write", item.name, output=err("permission denied"))
            else:
                item.chmod(0)
                run("read", item.name, output=err("permission denied"))
        finally:
            item.chmod(stat.S_IREAD | stat.S_IWRITE)
        if item.read_bytes() != "中😀".encode() or list(work.glob(".gora-*")):
            raise AssertionError("permission error changed the target or left a temporary file")
    item.write_bytes(b"\xff")
    run("read", item.name, output=err("invalid UTF-8"))
    item.write_bytes(b"a"*LIMIT)
    run("read", item.name, output=ok(LIMIT))
    with item.open("ab") as f:
        f.write(b"x")
    run("read", item.name, output=err("file too large"))

    run("access", '{"empty":null,"items":[false,"ok"]}',
        output=ok("none") + err("missing JSON field", "expected JSON object") + ok("false")
        + err("invalid JSON index", "invalid JSON index", "expected JSON array") + ok("false", "ok")
        + err("expected JSON integer", "expected JSON string", "expected JSON boolean"))
    run("json", "1.50E+02", output="number\n" + ok("1.50E+02") + err("expected JSON integer") + ok("150.0"))
    run("json", "9007199254740993", output="int\n" + ok(9007199254740993, 9007199254740993) + err("inexact integer"))
    run("json", "9223372036854775809", output="number\n" + ok(9223372036854775809) + err("integer overflow")*2)
    run("json", r'"\ud83d\ude00"', output="string\n" + ok('"😀"') + err("expected JSON integer", "expected JSON number"))
    run("json", "1e309", output="number\n" + ok("1e309") + err("expected JSON integer", "float overflow"))
    for raw in ("", "01", "[]x", r'"\ud800"', r'"\udc00"', "[1,]", '{"x":}'):
        run("json", raw, output="err invalid JSON\n")
    duplicate = r'{"x":1,"\u0078":2}'
    run("json", duplicate, output="err duplicate JSON key\n")
    run("legacy", duplicate, output=ok('{"x":2}'))
    run("legacy", r'"\ud800"', output=ok('"�"'))
    for depth in (64, 65):
        (work / "doc").write_bytes(b"["*depth + b"null" + b"]"*depth)
        run("budget", output="ok array\n" if depth == 64 else "err JSON too deep\n")
    for extra in (0, 1):
        (work / "doc").write_bytes(b'["' + b"a"*(LIMIT-16+extra) + b'"]')
        run("budget", output="err data too large\n" if extra else "ok array\n")
        (work / "doc").write_bytes(b"a"*(LIMIT-2+extra))
        run("output", output=err("data too large") if extra else ok(LIMIT))

    def configured(directory, expected, code=1):
        env = EMPTY if directory is None else {**EMPTY, "GORA_CONFIG_DIR": directory}
        line = "--json: " + expected if code else expected
        expect(work, config, "--json", code=code, env=env, output=(line + "\n").encode())

    configured(None, "environment variable not found")
    configured("", "empty path")
    private = "synthetic-私密"
    (work / private).mkdir()
    configured(private, "file not found")
    cases = [
        (b"", "invalid JSON"), (b"\xff", "invalid UTF-8"), (b"[]", "expected JSON object"),
        (b'{"password":"do-not-print"}', "missing JSON field"), (b'{"port":null}', "expected JSON integer"),
        (b'{"port":"80"}', "expected JSON integer"), (b'{"port":1.0}', "expected JSON integer"),
        (b'{"port":9223372036854775808}', "integer overflow"), (b'{"port":0}', "port must be in 1..65535"),
        (b'{"port":1,"port":2}', "duplicate JSON key"), (b" "*65537, "file too large"),
    ]
    for raw, message in cases:
        (work / private / "settings.json").write_bytes(raw)
        configured(private, message)
    (work / private / "settings.json").write_bytes(b'{"port":65535}'.ljust(65536))
    configured(private, "port=65535", 0)
    print("Verified CLI environment, native paths, file and strict JSON boundaries", flush=True)
    return [len(BAD)+1, len(cases)]
