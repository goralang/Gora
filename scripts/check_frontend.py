"""Verify the experimental frontend in a separate directory without tools on PATH."""

import json
import os
from pathlib import Path
import subprocess
import tempfile


def check_frontend(executable):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "input.gr"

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
        check(["--ast", "--library"], b"pub type T{x}",
              {"Types": [{"Name": "T", "Offset": 9, "Public": True,
                          "Fields": [{"Name": "x", "Offset": 11, "Kind": "", "KindOffset": 0}]}]})
        check(["--ast"], b"pub type T{x}", error=b"[E076] input.gr:1:1 [0, 3)\n")
        check(["--ast", "--library"], b"main()=>{}", error=b"[E076] input.gr:1:1 [0, 4)\n")
