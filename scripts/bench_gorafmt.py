#!/usr/bin/env python3
"""Measure prebuilt formatter tools on Linux with GNU time (outside CI)."""

import os
from pathlib import Path
import subprocess
import tempfile

from bench_tools import inputs, sample

ROOT = Path(__file__).resolve().parents[1]


def measure(gorac, tokens, formatter, work):
    print(subprocess.check_output([gorac, "version"], text=True).strip(), flush=True)
    print("input code_lines bytes | scan+restore ms KiB | format ms KiB")
    path = work / "bench.gr"
    env = dict(os.environ, PATH="", LC_ALL="C")
    for name, lines, data in inputs():
        path.write_bytes(data)
        formatted = subprocess.check_output([gorac, "fmt", path], cwd=work, env=env, timeout=60)
        scan = sample([tokens, "--restore", path], data, work)
        full = sample([formatter, path], formatted, work)
        print(f"{name} {lines} {len(data)} | {scan} | {full}", flush=True)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp).resolve()
        gorac = work / "gorac"
        subprocess.run(["go", "build", "-o", gorac, "./cmd/gorac"], cwd=ROOT, check=True)
        for entry in ("tokens", "main"):
            subprocess.run([gorac, "build", f"examples/gorafmt/{entry}.gr", "-o", work / entry],
                           cwd=ROOT, check=True)
        measure(gorac, work / "tokens", work / "main", work)


if __name__ == "__main__":
    main()
