"""Compare gorafmt with gorac fmt in both source and unpacked archive checks."""

import os
from pathlib import Path
import subprocess
import tempfile


def check_gorafmt(gorac, formatter, root, sources):
    env = dict(os.environ, PATH="")
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        path = work / "input.gr"

        def check(args, code, output=b"", error=b""):
            before = path.read_bytes()
            result = subprocess.run([formatter, *args], cwd=work, env=env, capture_output=True, timeout=30)
            if path.read_bytes() != before:
                raise SystemExit(f"gorafmt {args} changed its input")
            if (result.returncode, result.stdout, result.stderr) != (code, output, error):
                raise SystemExit(f"gorafmt {args}: exit {result.returncode}, "
                                 f"stdout {result.stdout[:100]!r}, stderr {result.stderr[:100]!r}, "
                                 f"expected {code}, {output[:100]!r}, {error[:100]!r}")

        def compare(data, label):
            path.write_bytes(data)
            reference = subprocess.run([gorac, "fmt", path], cwd=work, env=env,
                                       capture_output=True, timeout=30)
            if reference.returncode or reference.stderr or path.read_bytes() != data:
                raise SystemExit(f"gorac fmt failed on {label}: {reference.stderr[:200]!r}")
            expected = reference.stdout
            try:
                check([path.name], 0, expected)
                if data != expected:
                    check(["--check", path.name], 1, b"input.gr\n")
                path.write_bytes(expected)
                check([str(path)], 0, expected)
                check(["--check", path.name], 0)
            except SystemExit as exc:
                raise SystemExit(f"{label}: {exc}") from exc

        for source in sources:
            compare((root / source).read_bytes(), source)
        compare('// 中文😀\r\nmain()=>{let~ n= - 2 // 数值\r\nprint("a // b",n+1)}'.encode(), "CRLF")
        for data, error in [
            ('main()=>{print("中😀") @}'.encode(), b"[E001] input.gr:1:22 [26, 27)"),
            (b'main()=>{print("abc)}', b"[E002] input.gr:1:16 [15, 21)"),
            ('main()=>{print("中😀")'.encode(), b"[E003] input.gr:1:21 [25, 25)"),
            (br'main()=>{print("\q")}', b"[E004] input.gr:1:16 [15, 19)"),
            (b"\xff", b"input.gr: invalid UTF-8"),
        ]:
            path.write_bytes(data)
            for flags in ([], ["--check"]):
                check([*flags, path.name], 1, error=error + b"\n")
        for flags in ([], ["--check"]):
            check([*flags, "missing.gr"], 1, error=b"missing.gr: expected a regular file\n")
            for args in ([], [path.name, path.name], ["input.txt"], ["-w", path.name], ["--bad.gr"]):
                check([*flags, *args], 2, error=b"usage: gorafmt [--check] FILE.gr\n")
        print(f"Verified gorafmt output and idempotence on {len(sources)} sources, CRLF and diagnostics")
