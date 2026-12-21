"""Linux loopback ABBA comparison of a single binary with HTTP statistics off and on."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

from bench_http import ROOT, LEVELS, compile_service, healthy, load, measure, run_service, wait_for
from bench_overload import deadlines
from check_http import service_source
from check_http_stats import expect_totals, snapshots

LIMIT = 12
WARMUP = 256


def trial(binary, port, enabled, levels, requests):
    threads = 1 + int(enabled)
    log = bytearray() if enabled else None
    groups = []
    start = os.times()
    with run_service(binary, LIMIT, stats_log=log) as pid:
        idle = wait_for(pid, threads)
        healthy(port)
        if load(port, 16, WARMUP)["errors"]:
            raise AssertionError("warmup failed")
        base = wait_for(pid, threads, idle["fds"])
        for clients in levels:
            group = measure(pid, lambda: load(port, clients, requests))
            if group["successes"] != requests:
                raise AssertionError(group)
            group["idle"] = wait_for(pid, threads, idle["fds"])
            groups.append(group)
    end = os.times()
    cpu = end.children_user + end.children_system - start.children_user - start.children_system
    count = 1 + WARMUP + len(levels) * requests
    reports = []
    if enabled:
        reports = snapshots(bytes(log), pid, LIMIT, "graceful")
        expect_totals(reports[-1], admitted=count, completed=count, peak=reports[-1]["peak"])
    return dict(enabled=enabled, base=base, groups=groups, cpu_s=round(cpu, 4),
                connections=count, snapshots=len(reports), bytes=len(log) if log else 0)


def check_transfers(compiler, clang, work):
    work.mkdir()
    source, port = service_source(work)
    (work / "public/large.bin").write_bytes(b"x" * (5 << 20))
    binary = compile_service(compiler, clang, source, port)
    log = bytearray()
    with run_service(binary, LIMIT, stats_log=log) as pid:
        times = deadlines(port, pid, wait_for(pid, 2))
    final = snapshots(bytes(log), pid, LIMIT, "graceful")[-1]
    # Two incomplete uploads, a stalled reader, and one health check.
    expect_totals(final, peak=4, admitted=4, completed=4, read_timeouts=2, write_timeouts=1)
    return dict(times=times, final=final)


def benchmark(compiler, work, cycles, requests, transfers):
    clang = os.getenv("CLANG") or "clang"
    source, port = service_source(work)
    binary = compile_service(compiler, clang, source, port)
    rows = []
    for i in range(cycles):
        shift = i % len(LEVELS)
        levels = LEVELS[shift:] + LEVELS[:shift]
        for enabled in (False, True, True, False):
            rows.append(trial(binary, port, enabled, levels, requests))
    result = dict(platform=platform.platform(), cpus=len(os.sched_getaffinity(0)),
                  compiler=subprocess.check_output([compiler, "version"], text=True).strip(),
                  clang=subprocess.check_output([clang, "--version"], text=True).splitlines()[0],
                  python=platform.python_version(), binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                  limit=LIMIT, warmup=WARMUP, trials=rows)
    if transfers:
        result["deadlines"] = check_transfers(compiler, clang, work / "slow")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path, nargs="?", default=ROOT / "dist/sdk/gorac")
    parser.add_argument("--cycles", type=int, default=3)
    parser.add_argument("--requests", type=int, default=4096)
    parser.add_argument("--deadlines", action="store_true", help="also check stalled upload and download counts")
    args = parser.parse_args()
    if sys.platform != "linux" or args.cycles < 1 or args.requests <= 0 or args.requests % 16:
        parser.error("requires Linux procfs, positive cycles and a positive multiple of 16 requests")
    with tempfile.TemporaryDirectory() as tmp:
        result = benchmark(args.compiler.resolve(), Path(tmp), args.cycles, args.requests, args.deadlines)
    print(json.dumps(result, indent=2, sort_keys=True))
