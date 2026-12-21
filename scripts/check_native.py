#!/usr/bin/env python3
"""Build Gora CLI tools and an HTTP server with a C++ toolchain and no Go driver on PATH."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from check_compat import CORE, ERRORS, check_program, prepare_error
from check_frontend import check_frontend
from check_gorafmt import check_gorafmt
from check_http import SERVICES, check_service, example_responses, service_entry, service_source
from check_source import check_source
from check_symbols import check_symbols
from example_files import example_files

ROOT = Path(__file__).resolve().parents[1]
FLAG = "--backend=native"
EMPTY = {"PATH": ""}
RUNTIME_ERROR = b"Gora runtime error: invalid value or resource limit exceeded\n"


def expect(work, *args, env=EMPTY, code=0, output=b"", error=b""):
    p = subprocess.run(args, cwd=work, env=env, capture_output=True, timeout=180)
    if (p.returncode, p.stdout, p.stderr) != (code, output, error):
        raise SystemExit(f"{args}: exit {p.returncode}, stdout {p.stdout[:200]!r}, stderr {p.stderr[:500]!r}")


def toolchain(work):
    if os.name == "nt":
        driver = shutil.which(os.environ.get("CXX") or "cl")
        if not driver:
            raise SystemExit("Use a Visual Studio developer shell with cl.exe")
        env = dict(os.environ, CXX=driver)
        env["PATH"] = os.pathsep.join(p for p in env["PATH"].split(os.pathsep)
                                     if not (Path(p) / "go.exe").exists())
        return env
    tools = work / "tools"
    tools.mkdir()
    driver = shutil.which(os.environ.get("CXX") or "c++")
    if not driver:
        raise SystemExit("Set CXX to a C++17 compiler")
    for name in ("as", "ld", "xcrun"):
        path = shutil.which(name)
        if path:
            (tools / name).symlink_to(path)
    return {"CXX": os.path.abspath(driver), "PATH": str(tools), "TMPDIR": str(work)}


def check_diagnostics(gorac, work):
    for i, case in enumerate(ERRORS):
        folder = work / str(i)
        folder.mkdir()
        expected, _ = prepare_error(folder, *case)
        for lang in ("en", "zh"):
            args = [gorac, "--lang=" + lang, "check", "main.gr"]
            reference = subprocess.run(args, cwd=folder, env=EMPTY, capture_output=True, timeout=15)
            if reference.returncode != 1 or not reference.stderr.startswith(expected):
                raise SystemExit(f"bad reference diagnostic: {reference}")
            expect(folder, *args, FLAG, code=1, error=reference.stderr)


def check_index(exe, work):
    check_symbols(exe, ROOT / "examples/positions/model.gr")
    source, dest = work / "input.gr", work / "out"
    dest.write_bytes(b"previous")
    for data, message in [
        ("// 中\r\n  type A { 中: int }".encode(), b"expected field name 2 12"),
        (b"type A{x:int,x:int}", b"duplicate field x 1 14"),
        (b"\xf0\x80\x80\x80", b"invalid UTF-8"),
        (b"\xed\xa0\x80", b"invalid UTF-8"),
        (b"\n"*65537, b"too many lines"),
    ]:
        source.write_bytes(data)
        expect(work, exe, source, dest, code=1, output=message + b"\n")
    source.write_bytes(b"type X{x:int}")
    link = work / "link"
    link.symlink_to(dest)
    expect(work, exe, source, link, code=1, output=b"expected a regular file\n")
    if dest.read_bytes() != b"previous" or not link.is_symlink() or list(work.glob(".gora-*")):
        raise SystemExit("failed write changed a file or left temporary output")


def check_native(gorac, full=False):
    if sys.platform not in ("linux", "darwin"):
        raise SystemExit("Native builds currently require Linux or macOS")
    gorac = gorac.resolve()
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp).resolve()
        env = toolchain(work)
        check_diagnostics(gorac, work)
        entries = {
            "core": CORE / "main.gr",
            "edge": ROOT / "scripts/testdata/native.gr",
            "symbols": ROOT / "examples/symbols/main.gr",
            "source": ROOT / "examples/source.gr",
        }
        simple = {
            "dict": "2 4 Token,Span\ntrue false true\n",
            "diagnostics": "abc 11 14\nempty 缺少单词 11 11\n",
            "fields": "你好 2 false\nGora 4 false\n",
            "modules": "42\n",
            "tree": "Token text span\n",
            "words": "中😀 7\nempty 0\n",
        }
        if full:
            for name in [*simple, "frontend", "gorafmt/main", "gorafmt/tokens",
                         "copy", "positions", "positions/main"]:
                entries[name.replace("/", "-")] = ROOT / f"examples/{name}.gr"

        def build(item):
            name, path = item
            dest = work / name
            expect(work, gorac, FLAG, "build", path, "-o", dest, env=env)
            binary = dest.read_bytes()
            if b"\xff Go buildinf:" in binary or b"runtime.morestack" in binary:
                raise SystemExit(f"{name} contains Go build metadata or runtime symbols")

        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(build, entries.items()))
        source, port = service_source(work)
        build(("http", source))
        check_service(work / "http", port, EMPTY)
        if full:
            reference = work / "http-go"
            subprocess.run([gorac, "--backend=go", "build", source, "-o", reference], check=True, timeout=180)
            check_service(reference, port, EMPTY, native=False)
            shutil.copytree(ROOT / "examples", work / "examples")
            for name in SERVICES:
                entry, assigned = service_entry(work, name)
                build((name, entry))
                subprocess.run([gorac, "build", entry, "-o", reference], check=True, timeout=180)
                want = example_responses(name, reference, assigned, EMPTY)
                if example_responses(name, work / name, assigned, EMPTY) != want:
                    raise SystemExit(f"{name}: Go and native HTTP responses differ")
            print(f"Compared {sum(map(len, SERVICES.values()))} responses from {len(SERVICES)} services against Go")
        check_program(work / "core", work, EMPTY)
        check_index(work / "symbols", work)
        check_source(work / "source")
        expect(work, gorac, FLAG, "run", entries["edge"], "--", "--backend=go", env=env, code=23, output=(
            "中\x007 --backend=go 0 -2 -1\nABÉΣ iç true true 😀\n.中.😀. xx\n2\n1\n3\n4\n"
            "1 2 7\n0\n9\n[9 8 [9 1]] [0 1] [9 1 [9 1]] x,self\n6 0\n").encode())
        for case in ("overflow", "divide", "zero", "boundary", "deep", "nested"):
            expect(work, work / "edge", case, code=1, error=RUNTIME_ERROR)
        print(f"Native core, {len(ERRORS)} bilingual diagnostics, resource limits, symbols and source passed")
        if full:
            for name, expected in simple.items():
                expect(work, work / name, output=expected.encode())
            path = work / "demo.gr"
            path.write_bytes("// 中😀\r\n\tmain()=>{}".encode())
            expect(work, work / "gorafmt-tokens", "--restore", path, output=path.read_bytes())
            expect(work, work / "copy", path, "copy.txt",
                   output=f"copied {len(path.read_bytes().decode())} code points\n".encode())
            if (work / "copy.txt").read_bytes() != path.read_bytes():
                raise SystemExit("native copy changed the input bytes")
            for name in ("positions", "positions-main"):
                expect(work, work / name, path, output=b"word main 13 17 2 2\n")
            examples, sources = example_files()
            check_gorafmt(gorac, work / "gorafmt-main", ROOT, sources)
            # Only the independent reference verifier needs the Go toolchain.
            check_frontend(work / "frontend", ROOT, examples, sources)
            print(f"Verified {len(entries)-2} native CLI examples")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gorac", type=Path)
    parser.add_argument("--full", action="store_true", help="also compare the frontend with a Go verifier")
    args = parser.parse_args()
    check_native(args.gorac, args.full)
