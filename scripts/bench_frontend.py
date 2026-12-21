#!/usr/bin/env python3
"""Verify and measure the Gora frontend on Linux with GNU time (outside CI)."""

import os
from pathlib import Path
import subprocess
import tempfile
from typing import NamedTuple

from bench_tools import inputs, program, sample

ROOT = Path(__file__).resolve().parents[1]


class Output(NamedTuple):
    command: list
    data: bytes
    count: int


def measure_input(frontend, work, path, library):
    import json
    outputs = []
    for flags in (["--tokens"], ["--ast"] + (["--library"] if library else [])):
        command = [frontend, *flags, path]
        raw = subprocess.check_output(command, cwd=work, timeout=60)
        parsed = json.loads(raw)
        count = len(parsed) if flags[0] == "--tokens" else raw.count(b'"Offset":')
        outputs.append(Output(command, raw, count))
    return outputs


def cases():
    yield from inputs()
    yield "sum", 4096, b"main()=>{let x=" + b"1+" * 4095 + b"1}"
    yield "if", 255, b"main()=>{" + b"if true{" * 255 + b"}" * 256


def check_limit(frontend, work, path):
    # Each statement contributes five fragments including its trailing LF.
    # The surrounding function contributes eight more. EOF is free.
    lines = (131072 - 8) // 5
    path.write_bytes(program(lines))
    scan, tree = measure_input(frontend, work, path, False)
    print(f"limit: {lines} lines OK ({scan.count} tokens, {tree.count} nodes)")
    source = program(lines + 1)
    path.write_bytes(source)
    expected = b"[E018] bench.gr:26215:2 [445632, 445633)\n"
    for flag in ("--tokens", "--ast"):
        result = subprocess.run([frontend, flag, path.name], cwd=work, capture_output=True,
                                env=dict(os.environ, PATH=""), timeout=60)
        if (result.returncode != 1 or result.stdout or result.stderr != expected or path.read_bytes() != source):
            raise SystemExit(f"unexpected {flag} limit at {lines + 1} lines: exit {result.returncode}, "
                             f"stdout {result.stdout[:100]!r}, stderr {result.stderr[:200]!r}")
        print(f"limit: {lines + 1} lines {flag} exit 1, {expected.decode().strip()}")


def main():
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp).resolve()
        gorac, frontend, path = ROOT / "dist/sdk/gorac", work / "frontend", work / "bench.gr"
        subprocess.run([gorac, "build", "examples/frontend.gr", "-o", frontend], cwd=ROOT, check=True)
        print(subprocess.check_output([gorac, "version"], text=True).strip())
        print("case scale bytes | tokens bytes ms KiB | AST_offsets bytes ms KiB")
        for name, scale, source in cases():
            path.write_bytes(source)
            print(f"{name} {scale} {len(source)}", end="", flush=True)
            # Comment-only files are empty modules, not executable programs.
            for command, expected, count in measure_input(frontend, work, path, name == "comment"):
                timing = sample(command, expected, work, verified=True)
                print(f" | {count} {len(expected)} {timing}", end="", flush=True)
            print(flush=True)
            if path.read_bytes() != source:
                raise SystemExit(f"modified benchmark input: {name} {scale}")
        check_limit(frontend, work, path)


if __name__ == "__main__":
    main()
