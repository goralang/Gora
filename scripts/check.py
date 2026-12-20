#!/usr/bin/env python3
"""Run the same checks locally and on native Linux, macOS and Windows runners."""

import argparse
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SUFFIX = ".exe" if os.name == "nt" else ""


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--race", action="store_true")
    args = parser.parse_args()
    os.chdir(ROOT)
    unformatted = subprocess.check_output(
        ["gofmt", "-l", "cmd", "internal", *sorted(Path("internal/codegen").glob("*.go.tmpl"))],
        text=True,
    )
    if unformatted:
        raise SystemExit("Run gofmt on:\n" + unformatted)
    run("go", "vet", "./...")
    if args.race:
        run("go", "test", "-race", "./...", env=dict(os.environ, GORA_RACE="1"))
    else:
        run("go", "test", "./...")
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp)
        gorac = dest / ("gorac" + SUFFIX)
        run("go", "build", "-o", gorac, "./cmd/gorac")
        run(gorac, "version")
        examples = sorted(Path("examples").glob("*.gr"))
        run(gorac, "fmt", "--check", *sorted(Path("examples").rglob("*.gr")))
        for example in examples:
            run(gorac, "check", example)
            run(gorac, "build", example, "-o", dest / (example.stem + SUFFIX))
        for name, expected in [("modules", "42\n"), ("words", "中😀 7\nempty 0\n")]:
            actual = subprocess.check_output([dest / (name + SUFFIX)], cwd=dest, encoding="utf-8")
            if actual != expected:
                raise SystemExit(f"{name}.gr produced unexpected output: {actual!r}")
        source = Path("examples/text.gr")
        copy = dest / "copied.txt"
        run(dest / ("copy" + SUFFIX), source, copy)
        if source.read_bytes() != copy.read_bytes():
            raise SystemExit("copy.gr produced different bytes")
        print(f"Verified {len(examples)} examples")


if __name__ == "__main__":
    main()
