"""Recheck cold workspace tests and proportional memory on Linux, in separate passes."""
import argparse
import json
import os
from pathlib import Path
import resource
import shutil
import subprocess
import sys
import tempfile
import time

from bench_24 import inputs, order, sha
from bench_workspace import fixture
from check_deep_workspace import check_deep


def cold(exe, root, cache):
    fixture(root, 32, 8)
    env = dict(os.environ, GORA_CACHE_DIR=str(cache))
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    start = time.perf_counter_ns()
    proc = subprocess.run([exe, "work", "test", "--jobs", "4", "--stats"],
                          cwd=root, env=env, capture_output=True, timeout=180, check=True)
    elapsed = time.perf_counter_ns() - start
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    cpu = after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime
    counters = json.loads(proc.stderr)
    if counters != dict(hits=0, misses=32, jobs=4) or proc.stdout.count(b"PASS ") != 256:
        raise ValueError("cold trial reused work or skipped tests")
    return dict(ms=round(elapsed / 1e6, 2), cpu_ms=round(cpu * 1000, 2),
                output=sha(proc.stdout), **counters)


def sample(pid):
    # smaps_rollup accounts for shared resident pages in proportion to mappings.
    # Read all descendants, including those launched by secondary threads.
    todo, seen = [pid], set()
    totals = dict(Rss=0, Pss=0, Pss_Anon=0, Pss_File=0)
    count = 0
    while todo:
        child = todo.pop()
        if child in seen:
            continue
        seen.add(child)
        proc = Path("/proc") / str(child)
        try:
            for children in (proc / "task").glob("*/children"):
                todo.extend(map(int, children.read_text().split()))
            lines = (proc / "smaps_rollup").read_text().splitlines()
        except (FileNotFoundError, ProcessLookupError):
            continue
        values = {line.split(":")[0]: int(line.split()[1]) for line in lines if line.split(":")[0] in totals}
        if not values:
            continue
        for key in totals:
            totals[key] += values[key]
        count += 1
    return dict(totals, processes=count)


def warm(exe, root):
    env = dict(os.environ, GORA_CACHE_DIR=str(root / "receipts"))
    peak, rss, samples = None, 0, 0
    with subprocess.Popen([exe, "work", "build", "--jobs", "4", "--stats"],
                          cwd=root, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        end = time.monotonic() + 60
        try:
            while proc.poll() is None:
                if time.monotonic() > end:
                    raise TimeoutError("workspace build stalled")
                row = sample(proc.pid)
                samples += 1
                if peak is None or row["Pss"] > peak["Pss"]:
                    peak = row
                rss = max(rss, row["Rss"])
                time.sleep(.001)
            out, err = proc.communicate()
        finally:
            if proc.poll() is None:
                proc.kill()
    if (proc.returncode or out.count(b"member: ") != 10 or json.loads(err) != dict(hits=10, misses=0, jobs=4)
            or not peak or peak["processes"] < 2):
        raise ValueError((proc.returncode, out, err, peak))
    return dict(at_peak_pss_kib=peak, peak_rss_kib=rss, samples=samples, output=sha(out))


def benchmark(compilers):
    clang = shutil.which(os.getenv("CLANG") or "clang")
    if not clang:
        raise RuntimeError("clang not found")
    os.environ["CLANG"] = clang

    def identity():
        return dict(inputs("workspace", compilers, clang), followup_sha256=sha(Path(__file__).read_bytes()))

    before = identity()
    results = dict(inputs=before)
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        for case in ("cold", "warm"):
            if case == "warm":
                for key, exe in compilers.items():
                    check_deep(exe, base / key, os.environ, depth=8, jobs=4)
            rows = []
            for i in range(12):
                trial = {}
                for key in order("workspace", i):
                    exe = compilers[key]
                    if case == "cold":
                        with tempfile.TemporaryDirectory(dir=base) as project:
                            trial[key] = cold(exe, Path(project), base / f"cache-{i}-{key}")
                    else:
                        trial[key] = warm(exe, base / key)
                rows.append(trial)
                print(case, i + 1, file=sys.stderr, flush=True)
            if len({r["output"] for turn in rows for r in turn.values()}) != 1:
                raise ValueError(f"{case} output mismatch")
            results[case] = rows
    if before != identity():
        raise ValueError("inputs changed")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    compilers = {k: getattr(args, k).resolve() for k in ("baseline", "candidate")}
    print(json.dumps(benchmark(compilers), indent=2))
