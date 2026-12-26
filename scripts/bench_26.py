"""Time strict array reads from disk with two SDKs and a same-SDK control."""
import argparse
from hashlib import sha256
from itertools import permutations
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import tempfile
from time import perf_counter_ns


PROGRAM = '''import fs "std/fs"
import json "std/json"
import num "std/num"

READER

read(path) => {
    fs.read_limit(path, 1048576) ? {
        ok(raw) => {
            json.decode(raw) ? {
                ok(doc) => ret convert(doc)
                err(reason) => ret err(reason)
            }
        }
        err(reason) => ret err(reason)
    }
}

main() => {
    let a = args()
    read(a[0]) ? {
        ok(items) => {
            if len(a) == 1 {
                print(len(items))
            } else {
                json.encode(items) ? {
                    ok(s) => { print(s) }
                    err(e) => { print(e) exit(2) }
                }
            }
        }
        err(e) => { print(e) exit(1) }
    }
}
'''

SCALAR = '''convert(doc) => {
    if json.kind(doc) != "array" { ret err("expected JSON array") }
    let~ out = []
    loop item in doc {
        json.as_TYPE(item) ? {
            ok(value) => { out[] = value }
            err(e) => ret err("at index " + num.format_int(len(out)) + ": " + e)
        }
    }
    ret ok(out)
}'''
BULK = 'convert(doc): result[[TYPE], string] => json.as_TYPEs(doc)'


def build(folder, tools, kind):
    programs = {}
    for name, tool in tools.items():
        src = folder / f"{name}-{kind}.gr"
        program = src.with_suffix(".exe" if os.name == "nt" else "")
        reader = BULK if name == "bulk" else SCALAR
        src.write_bytes(PROGRAM.replace("READER", reader.replace("TYPE", kind)).encode())
        subprocess.run([tool, "build", src.name, "-o", program.name], cwd=folder, timeout=120, check=True)
        programs[name] = program
    return programs


def measure(program, path, code, full=False):
    command = [program, path]
    if full:
        command.append("full")
    start = perf_counter_ns()
    proc = subprocess.run(command, cwd=path.parent, capture_output=True, timeout=30)
    ms = round((perf_counter_ns() - start) / 1_000_000, 3)
    if proc.returncode != code or proc.stderr:
        raise RuntimeError(f"{program.name}: {proc.returncode}, {proc.stderr[:500]!r}, {proc.stdout[:200]!r}")
    return ms, proc.stdout


def trial(path, programs, case, size, rounds):
    values = [i % 2048 - 1024 for i in range(size)]
    if case == "mixed_float":
        values[::2] = [v + 0.25 for v in values[::2]]
    code = int(case == "last_error")
    if code:
        values[-1] = None
    data = json.dumps(values, separators=(",", ":")).encode()
    path.write_bytes(data)
    line = f"at index {size - 1}: expected JSON integer" if code else str(size)
    expected = (line + "\n").encode()
    # Before timing, encode the complete result once and verify every value.
    full = None
    for program in programs.values():
        _, out = measure(program, path, code, full=True)
        if code:
            if out != expected:
                raise RuntimeError(out)
        elif json.loads(out) != values:
            raise RuntimeError(f"{program.name}: invalid array")
        if full is not None and out != full:
            raise RuntimeError(f"{program.name}: different results")
        full = out
        if measure(program, path, code)[1] != expected:
            raise RuntimeError(f"{program.name}: bad warm-up")
    orders = list(permutations(programs))
    timings = {name: [] for name in programs}
    for i in range(rounds):
        for name in orders[i % len(orders)]:
            ms, out = measure(programs[name], path, code)
            if out != expected:
                raise RuntimeError(f"{name}: {out[:200]!r}")
            timings[name].append(ms)
    medians = {k: round(statistics.median(v), 3) for k, v in timings.items()}
    return dict(case=case, size=size, bytes=len(data), input_sha256=sha256(data).hexdigest(),
                output_sha256=sha256(full).hexdigest(), median_ms=medians, trials_ms=timings)


def benchmark(previous, current, rounds):
    tools = dict(previous=previous, current=current, bulk=current)
    versions = {k: dict(version=subprocess.check_output([exe, "version"], text=True).strip(),
                        sha256=sha256(exe.read_bytes()).hexdigest()) for k, exe in tools.items() if k != "bulk"}
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp).resolve()
        programs = {kind: build(folder, tools, kind) for kind in ("int", "float")}
        for size in (128, 4096, 32768):
            for case in ("int", "mixed_float", "last_error"):
                kind = "float" if case == "mixed_float" else "int"
                rows.append(trial(folder / "input.json", programs[kind], case, size, rounds))
    return dict(platform=platform.platform(), tools=versions, rounds=rounds, results=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("current", type=Path)
    parser.add_argument("--rounds", type=int, default=12)
    args = parser.parse_args()
    if args.rounds <= 0 or args.rounds % 6:
        parser.error("use a positive multiple of 6 for balanced order")
    print(json.dumps(benchmark(args.previous.resolve(), args.current.resolve(), args.rounds), indent=2))
