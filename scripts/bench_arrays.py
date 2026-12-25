"""Measure first and repeated array contracts against unchanged untyped calls on Linux."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
from select import select
import subprocess
import sys
import tempfile
from time import perf_counter_ns

from runtime_cases import EMPTY

MAIN = '''import model "model.gr"
import io "std/io"
import json "std/json"

measure(items, calls): result[int, string] => {
    let start = io.read_line()?
    let first = model.keep(items)
    print(len(first), first[0], first[len(first)-1])
    let again = io.read_line()?
    let~ total = 0
    loop token in calls {
        total = total + len(model.keep(items))
    }
    print(total)
    ret ok(0)
}

trial(): result[int, string] => {
    let raw = read_file("input.json")?
    let items = json.decode(raw)?
    let calls = read_file("calls")?
    print("ready")
    let initial = measure(items, calls)?
    let control = io.read_line()?
    let~ copy = items[..]
    let original = copy[0]
    copy[0] = false
    copy[0] = original
    print(len(copy), copy[0], copy[len(copy)-1])
    let restored = measure(copy, calls)?
    let done = io.read_line()?
    ret ok(0)
}

main() => {
    trial() ? {
        ok(code) => { exit(code) }
        err(reason) => { exit(1) }
    }
}
'''

# Leave the result of opaque() dynamic to exercise both function boundaries.
MODEL = '''opaque(x) => x
pub keep(items{annotation}){annotation} => opaque(items)
'''
SIZES = (1024, 131072)
VALUES = {"int": (80, 90), "string": ("80", "90")}


def build(compiler, work, kind):
    annotation = "" if kind == "plain" else f": [{kind}]"
    (work / "model.gr").write_text(MODEL.format(annotation=annotation))
    binary = work / kind
    subprocess.run([compiler, "build", "main.gr", "-o", binary], cwd=work, check=True, timeout=90)
    return binary


def peak(pid):
    with Path(f"/proc/{pid}/status").open() as status:
        return next(int(line.split()[1]) for line in status if line.startswith("VmHWM:"))


def run(binary, size, pair, calls):
    def receive(expected):
        if not select([child.stdout], [], [], 60)[0]:
            raise TimeoutError(f"{binary.name} did not report {expected!r}")
        actual = child.stdout.readline()
        if actual != expected:
            raise AssertionError(f"{binary.name}: got {actual!r}, expected {expected!r}")

    def timed(expected):
        start = perf_counter_ns()
        child.stdin.write(b"\n")
        child.stdin.flush()
        receive(expected)
        return round((perf_counter_ns() - start) / 1000, 1)

    def measure():
        first = timed(endpoints)
        after = peak(child.pid)
        repeat = timed(f"{calls * size}\n".encode())
        return dict(first_us=first, repeat_us=repeat, first_kib=after, peak_kib=peak(child.pid))

    with subprocess.Popen([binary], cwd=binary.parent, env=EMPTY, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as child:
        try:
            endpoints = f"{size} {pair[0]} {pair[1]}\n".encode()
            receive(b"ready\n")
            before = peak(child.pid)
            initial = measure()
            # A full slice allocates a new array. Temporarily replacing one
            # element forces a fresh check of its restored contents.
            copied = timed(endpoints)
            copy_peak = peak(child.pid)
            restored = measure()
            output, _ = child.communicate(b"\n", timeout=5)
            if child.returncode or output:
                raise AssertionError((binary.name, child.returncode, output))
        finally:
            if child.poll() is None:
                child.kill()
    return dict(ready_kib=before, initial=initial, slice_us=copied, slice_peak_kib=copy_peak,
                restored=restored)


def benchmark(compiler, rounds, calls):
    lib = compiler.parent / "internal/llvm"
    inputs = [compiler, lib / "runtime.ll", lib / "values.ll", lib / "posix.ll", Path(__file__)]
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp).resolve()
        (work / "main.gr").write_text(MAIN)
        (work / "calls").write_bytes(b"x" * calls)
        binaries = {kind: build(compiler, work, kind) for kind in ("plain", *VALUES)}
        rows = []
        for kind, pair in VALUES.items():
            for size in SIZES:
                raw = json.dumps(pair * (size // 2), separators=(",", ":")).encode()
                (work / "input.json").write_bytes(raw)
                samples = []
                for i in range(rounds):
                    order = ("plain", kind) if i % 2 == 0 else (kind, "plain")
                    samples.append({name: run(binaries[name], size, pair, calls) for name in order})
                rows.append(dict(kind=kind, size=size, bytes=len(raw), rounds=samples))
    if any(hashlib.sha256(p.read_bytes()).hexdigest() != hashes[p.name] for p in inputs):
        raise RuntimeError("SDK or benchmark changed during measurement")
    return dict(compiler=subprocess.check_output([compiler, "version"], text=True).strip(),
                sha256=hashes,
                clang=subprocess.check_output([os.getenv("CLANG") or "clang", "--version"],
                                              text=True).splitlines()[0],
                platform=platform.platform(), cpus=len(os.sched_getaffinity(0)), python=platform.python_version(),
                calls=calls, cases=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    parser.add_argument("--rounds", type=int, default=8)
    parser.add_argument("--calls", type=int, default=65536, help="repeated calls after the initial call")
    args = parser.parse_args()
    if sys.platform != "linux" or not Path("/proc/self/status").is_file():
        parser.error("requires Linux procfs")
    # Both loops consume the CLI's 16 MiB string iteration budget.
    if args.rounds < 1 or not 1 <= args.calls <= 8388608:
        parser.error("need at least one round and 1 to 8388608 calls")
    print(json.dumps(benchmark(args.compiler.resolve(), args.rounds, args.calls), indent=2))
