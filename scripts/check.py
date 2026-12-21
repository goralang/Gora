#!/usr/bin/env python3
"""Run the same checks locally and on native Linux, macOS and Windows runners."""

import argparse
import os
from pathlib import Path
import subprocess
import tempfile

from check_compat import check_compat
from check_frontend import check_frontend
from check_gorafmt import check_gorafmt
from check_native import check_native
from check_llvm import check_llvm
from check_source import check_source
from check_symbols import check_symbols
from example_files import example_files

ROOT = Path(__file__).resolve().parents[1]
SUFFIX = ".exe" if os.name == "nt" else ""


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--race", action="store_true")
    parser.add_argument("--native-backend", choices=("smoke", "full"),
                        help="test C++17 CLI and HTTP programs (full also tests LLVM via Clang)")
    args = parser.parse_args()
    os.chdir(ROOT)
    unformatted = subprocess.check_output(
        ["gofmt", "-l", "cmd", "internal", "scripts/testdata/bootstrap", *sorted(Path("internal/codegen").glob("*.go.tmpl"))],
        text=True,
    )
    if unformatted:
        raise SystemExit("Run gofmt on:\n" + unformatted)
    # dist/ may contain several generations of the same bootstrap program.
    packages = ["./cmd/...", "./internal/..."]
    run("go", "vet", *packages)
    if args.race:
        run("go", "test", "-race", *packages, env=dict(os.environ, GORA_RACE="1"))
    else:
        run("go", "test", *packages)
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp)
        gorac = dest / ("gorac-go" + SUFFIX)
        run("go", "build", "-o", gorac, "./cmd/gorac")
        run(gorac, "version")
        check_compat(gorac)
        examples, sources = example_files()
        run(gorac, "fmt", "--check", *sources)
        for example in examples:
            run(gorac, "check", example)
            name = "-".join(example.relative_to("examples").with_suffix("").parts)
            run(gorac, "build", example, "-o", dest / (name + SUFFIX))
        for name, expected in [
            ("modules", "42\n"),
            ("words", "中😀 7\nempty 0\n"),
            ("tree", "Token text span\n"),
            ("dict", "2 4 Token,Span\ntrue false true\n"),
        ]:
            actual = subprocess.check_output([dest / (name + SUFFIX)], cwd=dest, encoding="utf-8")
            if actual != expected:
                raise SystemExit(f"{name}.gr produced unexpected output: {actual!r}")
        check_frontend(dest / ("frontend" + SUFFIX), ROOT, examples, sources)
        check_gorafmt(gorac, dest / ("gorafmt-main" + SUFFIX), ROOT, sources)
        check_source(dest / ("source" + SUFFIX))
        check_symbols(dest / ("symbols-main" + SUFFIX), ROOT / "examples/positions/model.gr")
        source = Path("examples/text.gr")
        copy = dest / "copied.txt"
        run(dest / ("copy" + SUFFIX), source, copy)
        if source.read_bytes() != copy.read_bytes():
            raise SystemExit("copy.gr produced different bytes")
        print(f"Verified {len(examples)} examples")
        if args.native_backend:
            check_native(gorac, full=args.native_backend == "full")
            if args.native_backend == "full":
                check_llvm(gorac)


if __name__ == "__main__":
    main()
