"""Linux loopback endurance test for one HTTP process across repeated overloads."""

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
from time import perf_counter as now, sleep

from bench_http import INTERVAL, ROOT, compile_service, load, measure, run_service, wait_for
from bench_overload import LANES, slow, steady
from check_http import service_source
from check_http_stats import expect_totals, snapshots

LIMIT = 12
RECOVERY = 512


def check_cycle(row):
    normal, full, recovery = row["steady"], row["full"], row["recovery"]
    if not normal["attempts"] or normal["outcomes"] != {"ok": normal["attempts"]}:
        raise AssertionError(("steady", normal))
    if (full["outcomes"] != {"busy": 2 * LANES} or full["stalled"] != LIMIT
            or full["attempts"] != 2 * LANES):
        raise AssertionError(("overload", full))
    if recovery["successes"] != RECOVERY or recovery["attempts"] != RECOVERY:
        raise AssertionError(("recovery", recovery))


def reconcile(cycles, rows, *, warmup=0):
    # The client records one request per connection. Require an independent
    # running snapshot at each idle boundary, even if final totals match.
    running = iter(r for r in rows if r["state"] == "running" and not r["active"])
    admitted, rejected = warmup, 0
    for i, cycle in enumerate(cycles, 1):
        admitted += cycle["steady"]["attempts"] + LIMIT + RECOVERY
        rejected += 2 * LANES
        boundary = next((r for r in running if r["admitted"] >= admitted), None)
        if boundary is None:
            raise AssertionError(f"missing idle snapshot at cycle {i}")
        expect_totals(boundary, admitted=admitted, completed=admitted, peak=LIMIT,
                      overload_rejected=rejected)
        cycle["stats"] = boundary
    expect_totals(rows[-1], admitted=admitted, completed=admitted, peak=LIMIT,
                  overload_rejected=rejected)


def check_idle(baseline, cycles):
    # Allow allocator warmup during the first cycle. Apply the existing
    # 4 MiB idle RSS guard at every subsequent boundary, not just the last.
    first = cycles[0]["idle"]["rss_kib"]
    for i, row in enumerate(cycles, 1):
        idle = row["idle"]
        if (any(idle[k] != baseline[k] for k in ("threads", "fds"))
                or idle["rss_kib"] - first > 4096):
            raise AssertionError(f"cycle {i}: unexpected idle resources: {idle}")


def write_csv(path, cycles):
    with path.open("w", newline="", encoding="utf-8") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["cycle", "elapsed_s", "steady_ok", "steady_rps", "steady_p99_ms",
                         "busy", "busy_p99_ms", "release_ms", "recovery_ok", "recovery_p99_ms",
                         "steady_peak_kib", "steady_peak_threads", "steady_peak_fds",
                         "idle_kib", "idle_threads", "idle_fds", "admitted", "completed", "overload_rejected"])
        for i, row in enumerate(cycles, 1):
            normal, full, recovery = row["steady"], row["full"], row["recovery"]
            peak, idle, stats = normal["peak"], row["idle"], row["stats"]
            writer.writerow([i, row["elapsed_s"], normal["attempts"], normal["success_rps"],
                             normal["latency_ms"]["ok"]["p99"], full["attempts"],
                             full["latency_ms"]["busy"]["p99"], full["recovery_ms"],
                             recovery["successes"], recovery["latency_ms"]["p99"],
                             peak["rss_kib"], peak["threads"], peak["fds"],
                             idle["rss_kib"], idle["threads"], idle["fds"],
                             stats["admitted"], stats["completed"], stats["overload_rejected"]])


def run(compiler, work, count, seconds, *, warmup=0):
    source, port = service_source(work)
    clang = os.getenv("CLANG") or "clang"
    binary = compile_service(compiler, clang, source, port)
    log = bytearray()
    cycles = []
    with run_service(binary, None, stats_log=log) as pid:
        idle = wait_for(pid, 2)
        if warmup:
            initial = load(port, LANES, warmup)
            if initial["successes"] != warmup or initial["attempts"] != warmup:
                raise AssertionError(("warmup", initial))
            wait_for(pid, idle["threads"], idle["fds"])
        start = now()
        for i in range(1, count + 1):
            normal = measure(pid, lambda: steady(port, pid, seconds))
            wait_for(pid, idle["threads"], idle["fds"])
            full = slow(port, pid, idle, LIMIT)
            recovery = load(port, LANES, RECOVERY)
            wait_for(pid, idle["threads"], idle["fds"])
            row = dict(steady=normal, full=full, recovery=recovery)
            check_cycle(row)
            # Leave a quiet interval longer than the one-second stats period.
            sleep(1.2)
            row["idle"] = wait_for(pid, idle["threads"], idle["fds"])
            row["elapsed_s"] = round(now() - start, 3)
            cycles.append(row)
            print(f"{i}/{count} {row['elapsed_s']}s {normal['success_rps']} req/s "
                  f"idle {row['idle']['rss_kib']} KiB", file=sys.stderr, flush=True)
    rows = snapshots(log, pid, LIMIT, "graceful")
    reconcile(cycles, rows, warmup=warmup)
    check_idle(idle, cycles)
    return dict(compiler=subprocess.check_output([compiler, "version"], text=True).strip(),
                clang=subprocess.check_output([clang, "--version"], text=True).splitlines()[0],
                platform=platform.platform(), python=platform.python_version(), baseline=idle,
                seconds=seconds, cycles=cycles, snapshots=len(rows), final=rows[-1])


def trial(compiler, work, *, count=2, seconds=3):
    """One warmed service for a paired compiler comparison on Linux."""
    if count < 1 or seconds < 3:
        raise ValueError("need at least one cycle and three seconds per cycle")
    warmup = 128
    report = run(compiler, work, count, seconds, warmup=warmup)
    template = ROOT / "scripts/testdata/llvm/http.gr"
    return dict(report, source_sha256=hashlib.sha256(template.read_bytes()).hexdigest(),
                warmup=warmup, lanes=LANES, sample_interval_ms=INTERVAL * 1000)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path, nargs="?", default=ROOT / "dist/sdk/gorac")
    parser.add_argument("--cycles", type=int, default=60)
    parser.add_argument("--seconds", type=int, default=9, help="steady seconds per cycle")
    parser.add_argument("--csv", type=Path, help="also save a per-cycle summary")
    args = parser.parse_args()
    if sys.platform != "linux" or args.cycles < 2 or args.seconds < 3:
        parser.error("requires Linux procfs, at least two cycles and three seconds per cycle")
    with tempfile.TemporaryDirectory() as tmp:
        report = run(args.compiler.resolve(), Path(tmp).resolve(), args.cycles, args.seconds)
    print(json.dumps(report, indent=2, sort_keys=True))
    if args.csv:
        write_csv(args.csv, report["cycles"])
