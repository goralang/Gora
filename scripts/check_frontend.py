"""Verify the experimental frontend in a separate directory without tools on PATH."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]


class VerifiedOutput(NamedTuple):
    command: list
    data: bytes
    count: int


def build_verifier(work):
    # This test-only reference runs separately from the standalone tool.
    verifier = work / ("verify.exe" if os.name == "nt" else "verify")
    subprocess.run(["go", "build", "-o", verifier, "./internal/frontendtest/verify"],
                   cwd=ROOT, env=dict(os.environ, GOPROXY="off", GOWORK="off", GOTOOLCHAIN="local"),
                   check=True, timeout=180)
    return verifier


def verify_source(executable, verifier, work, path, library):
    source = path.read_bytes()
    role = "library" if library else "entry"
    flags = ["--ast", "--library"] if library else ["--ast"]
    commands = [[executable, "--tokens", path], [executable, *flags, path]]
    outputs = []
    for command in commands:
        result = subprocess.run(command, cwd=work, env=dict(os.environ, PATH=""), capture_output=True, timeout=60)
        if result.returncode or result.stderr or path.read_bytes() != source:
            raise SystemExit(f"{path} ({role}) {command[1]} failed or modified input: "
                             f"exit {result.returncode}, stderr {result.stderr[:300]!r}")
        outputs.append(result.stdout)
    reference = subprocess.run([verifier, role, path], cwd=work, input=b"".join(outputs),
                               capture_output=True, timeout=60)
    if reference.returncode or reference.stderr:
        raise SystemExit(f"{path} ({role}) disagrees with Go: {reference.stderr.decode(errors='replace')}")
    tokens, nodes = map(int, reference.stdout.split())
    return VerifiedOutput(commands[0], outputs[0], tokens), VerifiedOutput(commands[1], outputs[1], nodes)


def check_frontend(executable, root, entries, sources):
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp).resolve()
        verifier = build_verifier(work)
        tokens = nodes = 0
        for item in sources:
            scan, tree = verify_source(executable, verifier, work, root / item, item not in entries)
            tokens += scan.count
            nodes += tree.count
        frontend_cases(executable)
        print(f"Verified frontend against Go on {len(entries)} entries and {len(sources) - len(entries)} libraries "
              f"({tokens} tokens, {nodes} AST objects), including standalone diagnostics")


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
