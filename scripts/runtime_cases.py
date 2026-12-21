"""Shared standalone runtime checks. No compiler is called by these probes."""

import os
from pathlib import Path
import platform
import subprocess

ISOLATED = dict(os.environ, PATH="")


SOURCE = Path(__file__).resolve().parent / "testdata/llvm/main.gr"
EMPTY = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "TEMP", "TMP") if k in os.environ}
EMPTY["PATH"] = ""
EXPECTED = b"""[7 14 55] [99] 155 76 3 14
0 4 -2 -1 0
true false true true true
3
5
8
15 8
-9223372036854775808 9223372036854775807
"""


VALUES = SOURCE.with_name("values.gr")
VALUE_OUTPUT = r"""6 true true
0 1 z true
3 9 😀 中😀 😀ß 中😀ß 😀
3 9 true true false
[中 😀 ß] éσ ÉΣ a :文:😀:
true true true 中/😀/ß
-x-- cca true
[[a] [b c]] [[b c] [b c] [a] [b c]] [[b c] [a]] ✓b!c empty
[z a] 42 true false true
[[b c] [b c] [a] [b c]] {"z": 42, "a": null}
x [b c] object result
[[] 9] [[]]
{"self": {}} {"self": {}, "b": ["\u003c\u0026","😀"]}
{Box map[items:[1] label:q]} {true 42} {false bad} none
24576
""".encode()


RUNTIME_ERROR = b"Gora runtime error: invalid value or resource limit exceeded\n"


def expect(work, *args, env=EMPTY, code=0, output=b"", error=b""):
    p = subprocess.run(args, cwd=work, env=env, capture_output=True, timeout=180)
    if (p.returncode, p.stdout, p.stderr) != (code, output, error):
        raise SystemExit(f"{args}: exit {p.returncode}, stdout {p.stdout[:200]!r}, stderr {p.stderr[:500]!r}")


def verify_arch(binary):
    # ARM runners may also execute x86_64 programs under emulation.
    arm = platform.machine().lower() in ("arm64", "aarch64")
    data = binary.read_bytes()
    if os.name == "nt":
        offset = int.from_bytes(data[60:64], "little") + 4
        actual = int.from_bytes(data[offset:offset + 2], "little")
        expected = 0xAA64 if arm else 0x8664
    elif platform.system() == "Darwin":
        actual = int.from_bytes(data[4:8], "little")
        expected = 0x0100000C if arm else 0x01000007
    else:
        actual = int.from_bytes(data[18:20], "little")
        expected = 183 if arm else 62
    if actual != expected:
        raise SystemExit(f"unexpected LLVM target {actual:#x} on {platform.machine()}")


def check_files(compiler, folder, root, flags=()):
    """Reject aliases of private input before producing any source."""
    folder.mkdir()
    source = folder / "main.gr"
    view = folder / "private.html"
    view.write_bytes(b"private")
    public = folder / "assets"
    public.mkdir()

    def reject(code, text):
        source.write_bytes(text.encode())
        result = subprocess.run([compiler, *flags, "emit", source.name, *([root] if root else [])], env=ISOLATED, cwd=folder,
                                capture_output=True, timeout=30)
        if result.returncode != 1 or result.stdout or not result.stderr.startswith(f"[{code}] ".encode()):
            raise SystemExit(f"{text}: expected {code}, got {result}")

    site = 'view x=>file "private.html" app 80{static "/a"=>"assets" GET "/"=>{ret 200 view x}}'
    os.link(view, public / "alias.html")
    reject("E059", site)
    (public / "alias.html").unlink()
    (public / "public.html").write_bytes(b"hidden")
    reject("E059", site.replace("private.html", "assets/public.html"))
    view.write_bytes(b"\xff")
    reject("E057", site)
    if os.name != "nt":
        (public / "file.gr").write_bytes(b"pub identity(x)=>x")
        (folder / "alias").symlink_to(public, target_is_directory=True)
        reject("E056", site.replace("private.html", "alias/public.html"))
        reject("E078", 'import x "alias/file.gr" main()=>{}')
        reject("E049", 'app 80{static "/a"=>"alias"}')


def tools_probe(program, work):
    folder = work / "tools-test"
    (folder / "assets/sub").mkdir(parents=True)
    (folder / "private").write_bytes(b"private")
    (folder / "assets/.secret").write_bytes(b"hidden")
    (folder / "assets/sub/x").write_bytes(b"\xff\0\1")
    (folder / "assets/b").write_bytes(b"A")
    prefix = ('{"empty":null,"rows":["a+b","😀"],"show":true,"title":"\\u003c中\\u0026\\"\'\\u003e",'
              '"url":"javascript:alert(1)"}\n😀\0x\nerror invalid JSON string\n'
              '<a href="#ZgotmplZ" title="&lt;中&amp;&#34;&#39;&gt;">a&#43;b:&lt;中&amp;&#34;&#39;&gt;'
              '😀:&lt;中&amp;&#34;&#39;&gt;</a>\n'
               '<a href="/?q=%3c%e4%b8%ad%26%22%27%3e">&lt;中&amp;&#34;&#39;&gt;</a>\nprivate\nerror expected a regular file\n').encode()
    expect(folder, program, env=ISOLATED, output=prefix + b"[[b QQ== 1] [sub/x /wAB 3]]\n")
    os.link(folder / "private", folder / "assets/leak")
    expect(folder, program, env=ISOLATED, output=prefix + b"error excluded: private\n")


def check_tools(work, program, copy, symbols):
    root = work / "io-test"
    (root / "sub").mkdir(parents=True)
    (root / "private").write_bytes(b"secret")
    (root / "混合.txt").write_bytes(b"a\r\nb\nc\r")
    expected = (r"""empty
<script>let x="\u003c\u0026\"'/+";</script><style>p{color:ZgotmplZ}</style>
[{"a":[true,null],"z":7}]
�X�
error invalid JSON string
error invalid template
error expected a regular file
error expected a regular file
""" + "[a b c\r]\nnone\nerror data too large\n").encode()
    expect(root, program, env=EMPTY, output=expected)
    dest = root / "输出.txt"
    saved = "中\n\n😀\n".encode()
    if dest.read_bytes() != saved:
        raise SystemExit("LLVM line output mismatch")
    for data, tool, error in [(b"\xed\xa0\x80", copy, b"invalid UTF-8"),
                              (b"\n" * 65537, symbols, b"too many lines"),
                              (b"a" * ((16 << 20) + 1), copy, b"file too large")]:
        (root / "invalid").write_bytes(data)
        expect(root, tool, "invalid", dest, env=EMPTY, code=1, output=error + b"\n")
    if os.name != "nt":
        alias = root / "alias"
        alias.symlink_to(dest)
        expect(root, copy, "private", alias, env=EMPTY, code=1, output=b"expected a regular file\n")
        if not alias.is_symlink():
            raise SystemExit("LLVM replaced a symlink")
    if dest.read_bytes() != saved or list(root.glob(".gora-*")):
        raise SystemExit("LLVM failed write damaged the target or left temporary data")
