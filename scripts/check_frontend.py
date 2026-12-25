"""Verify the experimental frontend in a separate directory without tools on PATH."""

import json
import os
from pathlib import Path
import subprocess
import tempfile


def frontend_cases(executable):
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp).resolve()
        path = work / "input.gr"

        def check(flags, data, expected=None, error=b""):
            path.write_bytes(data)
            result = subprocess.run([executable, *flags, path.name], cwd=tmp, env=dict(os.environ, PATH=""),
                                    capture_output=True, timeout=30)
            if (result.returncode != int(bool(error)) or result.stderr != error
                    or path.read_bytes() != data):
                raise SystemExit(f"frontend {flags} failed on {data!r}: {result}")
            if error:
                if result.stdout:
                    raise SystemExit(f"partial frontend output on {data!r}")
            elif not result.stdout.endswith(b"\n") or json.loads(result.stdout) != expected:
                raise SystemExit(f"unexpected frontend output: {result.stdout[:200]!r}")

        check(["--tokens"], "// 中😀\r\nmain()=>{}".encode(),
              [["main", 12], ["(", 16], [")", 17], ["=>", 18], ["{", 20], ["}", 21], ["", 22]])
        check(["--tokens"], "// 中😀\r\n@".encode(), error=b"[E001] input.gr:2:1 [12, 13)\n")
        check(["--ast"], b"main()=>{}",
              {"Functions": [{"Name": "main", "Offset": 0, "Public": False, "Body": {"End": 9}}]})
        check(["--ast"], b'app 80{cors "HTTPS://Example.com:443" GET "/:id"(r)=>{ret 200 {}}}',
              {"Port": {"Text": "80", "Offset": 4, "Qualifier": "", "QualifierOffset": 0, "Slice": False, "Member": ""},
               "Origins": ["https://example.com"],
               "Routes": [{"Method": "GET", "Path": "/:id", "Pattern": "GET /{id}", "Request": "r", "Params": ["id"],
                           "Body": {"End": 64, "Statements": [
                               {"Offset": 54, "Name": "", "Declare": False, "Mutable": False, "Append": False,
                                "Return": {"Status": 200, "Value": {"Text": "{", "Offset": 62, "Qualifier": "",
                                           "QualifierOffset": 0, "Slice": False, "Member": "", "Fields": []}}}]}}]})
        check(["--ast"], b'app 80{GET "/"=>{}GET "/"=>{}}', error=b"[E009] input.gr:1:23 [22, 25)\n")
        check(["--ast", "--library"], b"pub f(x:[int]):[string]=>{}",
              {"Functions": [{"Name": "f", "Offset": 4, "Public": True,
                              "Params": [{"Name": "x", "Offset": 6, "Kind": "[int]", "KindOffset": 8}],
                              "Return": {"Kind": "[string]", "KindOffset": 15}, "Body": {"End": 26}}]})
        check(["--ast", "--library"], b"pub type T{x}",
              {"Types": [{"Name": "T", "Offset": 9, "Public": True,
                          "Fields": [{"Name": "x", "Offset": 11, "Kind": "", "KindOffset": 0}]}]})
        check(["--ast"], b"pub type T{x}", error=b"[E076] input.gr:1:1 [0, 3)\n")
        check(["--ast", "--library"], b"main()=>{}", error=b"[E076] input.gr:1:1 [0, 4)\n")
        check(["--ast"], b"main()=>{let =1 @}", error=b"[E001] input.gr:1:17 [16, 17)\n")
        check(["--ast"], 'main()=>{print("中😀")'.encode(), error=b"[E003] input.gr:1:21 [25, 25)\n")
        check(["--ast"], b"main()=>{let x=01}", error=b"[E004] input.gr:1:16 [15, 17)\n")
        check(["--ast"], b"main()=>{" + b"if true{" * 256 + b"}" * 257,
              error=b"[E018] input.gr:1:2050 [2049, 2051)\n")
