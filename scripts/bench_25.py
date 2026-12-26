"""Paired test-driver measurements. Each timing includes a fresh gorac process."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import tempfile
from time import perf_counter_ns

from bench_workspace import fixture


ROOT = Path(__file__).resolve().parents[1]


def measure(tool, args, cwd, env):
    start = perf_counter_ns()
    proc = subprocess.run([tool, *args], cwd=cwd, env=env, capture_output=True, timeout=300)
    ms = (perf_counter_ns() - start) / 1_000_000
    if proc.returncode:
        raise RuntimeError(f"{args!r} failed: {proc.stderr[:500]!r}")
    return round(ms, 3), proc.stdout, proc.stderr


def batch(tool, cwd, env, phase, count, cases, jobs):
    flags = ["work", "test", "--jobs", str(jobs), "--stats"]
    listing = phase == "list"
    exact = phase == "exact"
    machine = phase in ("json", "list", "exact")
    if listing:
        flags.append("--list")
    if exact:
        flags.extend(["--exact", "test_1"])
    if machine:
        flags.append("--json")
    ms, out, err = measure(tool, flags, cwd, env)
    hits = 0 if phase in ("cold", "list") else count
    misses = count if phase == "cold" else 0
    if json.loads(err) != dict(hits=hits, misses=misses, jobs=jobs):
        raise RuntimeError(f"unexpected {phase} cache stats {err!r}")
    if machine:
        doc = json.loads(out)
        state = "listed" if listing else "passed"
        expected = [(f"unit{i}", f"test_{j}", state) for i in range(count)
                    for j in ([1] if exact else range(cases))]
        if (doc["errors"] or doc["summary"]["total"] != len(expected)
                or [(r["member"], r["name"], r["status"]) for r in doc["tests"]] != expected):
            raise RuntimeError(f"invalid {phase} report")
    elif out.count(b"PASS ") != count * cases:
        raise RuntimeError(f"incomplete {phase} run")
    return ms, sha256(out).hexdigest()


def benchmark(previous, candidate, rounds, members, cases, jobs):
    tools = dict(previous=previous, candidate=candidate)
    versions = {k: dict(version=subprocess.check_output([exe, "version"], text=True).strip(),
                        sha256=sha256(exe.read_bytes()).hexdigest()) for k, exe in tools.items()}
    results = []
    digest = {}
    for i in range(rounds):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder).resolve()
            ws = base / "workspace"
            fixture(ws, members, cases)
            order = list(tools)
            if i % 2:
                order.reverse()
            trial = {}
            for k in order:
                exe = tools[k]
                cache = base / k
                env = dict(os.environ, GORA_CACHE_DIR=str(cache))
                timings = {}
                for name, args in (("emit", ["emit", "examples/gorac.gr"]),
                                   ("legacy", ["test", "examples/strict_scores/library_test.gr",
                                               "--filter", "test_score", "--cover"])):
                    ms, out, err = measure(exe, args, ROOT, env)
                    h = sha256(out).hexdigest()
                    if err or digest.setdefault(name, h) != h:
                        raise RuntimeError(f"{k} {name}: output changed")
                    timings[name] = ms
                for phase in ["cold", "warm"]:
                    ms, h = batch(exe, ws, env, phase, members, cases, jobs)
                    if digest.setdefault("batch", h) != h:
                        raise RuntimeError("default test output changed")
                    timings[phase] = ms
                trial[k] = timings
            # Keep the additional scenarios outside the paired baseline.
            env = dict(os.environ, GORA_CACHE_DIR=str(base / "candidate"))
            for phase in ["list", "json"]:
                trial["candidate"][phase] = batch(candidate, ws, env, phase, members, cases, jobs)[0]
            # A different dispatcher requires its own binary. Prime that selection.
            ms, out, err = measure(candidate, ["work", "test", "--jobs", str(jobs), "--stats", "--exact",
                                               "test_1", "--json"], ws, env)
            if json.loads(err) != dict(jobs=jobs, hits=0, misses=members) or len(json.loads(out)["tests"]) != members:
                raise RuntimeError("invalid cache state after changing selection")
            trial["candidate"]["exact_cold"] = ms
            trial["candidate"]["exact"] = batch(candidate, ws, env, "exact", members, cases, jobs)[0]
            results.append(trial)
    medians = {k: {name: round(statistics.median(row[k][name] for row in results), 3)
                   for name in results[0][k]} for k in tools}
    return dict(platform=platform.platform(), tools=versions, rounds=rounds, members=members,
                cases=cases, jobs=jobs, sha256=digest, median_ms=medians, trials_ms=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--rounds", type=int, default=7)
    parser.add_argument("--members", type=int, default=4)
    parser.add_argument("--cases", type=int, default=32)
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    if (args.rounds < 1 or args.cases < 2 or not 1 <= args.members <= 64
            or not 1 <= args.jobs <= min(args.members, 32)):
        parser.error("require rounds >= 1, cases >= 2, up to 64 members and 1..min(32, members) jobs")
    print(json.dumps(benchmark(args.previous.resolve(), args.candidate.resolve(),
                               args.rounds, args.members, args.cases, args.jobs), indent=2))


if __name__ == "__main__":
    main()
