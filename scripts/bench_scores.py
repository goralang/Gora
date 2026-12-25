"""Measure the same scores batches through the CLI and a loopback server on Linux."""

import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
from time import perf_counter as now

from bench_http import (INTERVAL, ROOT, compile_service, connection, measure,
                        run_service, summary, verify, wait_for)
from check_http import free_port
from runtime_cases import expect

SIZES = (3, 300, 3000, 30000)


def cli(work, binary, body, expected, code=0):
    path = work / "scores.json"
    path.write_bytes(body)
    # Measure RSS in a separate warm-up so GNU time does not inflate short runs.
    expect(work, "/usr/bin/time", "-q", "-f", "%M", "-o", "rss", binary, path,
           code=code, output=expected + b"\n")
    rss = int((work / "rss").read_text())
    elapsed = []
    for _ in range(9):
        start = now()
        expect(work, binary, path, code=code, output=expected + b"\n")
        elapsed.append(round((now() - start) * 1000, 3))
    return dict(ms=elapsed, peak_kib=rss)


def requests(port, count, body, expected, status=200):
    start = now()
    results = []
    for _ in range(count):
        begin = now()
        with closing(connection(port)) as client:
            client.request("POST", "/scores", body, {"Content-Type": "application/json"})
            verify(client, expected, status)
        results.append(("ok", (now() - begin) * 1000))
    return summary(results, now() - start)


def batch(size, late=False):
    scores = [80, 90, 100] * (size // 3)
    if late:
        # Both 100 and "x" occupy three bytes on the wire.
        scores[-1] = "x"
        expected = {"error": "expected integer", "field": f"scores[{size - 1}]"}
    else:
        expected = {"sum": sum(scores)}
    body = json.dumps({"scores": scores}, separators=(",", ":")).encode()
    return body, json.dumps(expected, separators=(",", ":")).encode()


def trial(compiler, clang, work, sources, sizes, count, *, comparison=False, error_first=False):
    port = free_port()
    for name, source in sources.items():
        if name == "server.gr":
            source = source.replace(b"app 8080", f"app {port}".encode())
        (work / name).write_bytes(source)

    binary = work / "scores"
    result = {}
    if "main.gr" in sources:
        start = now()
        subprocess.run([compiler, "build", "main.gr", "-o", binary], cwd=work, check=True, timeout=90)
        result["cli_build_ms"] = round((now() - start) * 1000, 3)
    start = now()
    server = compile_service(compiler, clang, work / "server.gr", port)
    http_ms = round((now() - start) * 1000, 3)

    groups = []
    cases = [(size, False) for size in sizes]
    if comparison and "main.gr" in sources:
        cases.insert(0 if error_first else len(cases), (max(SIZES), True))
    with run_service(server, None) as pid:
        idle = wait_for(pid, 1)
        for size, late in cases:
            body, expected = batch(size, late)
            status = 400 if late else 200
            row = dict(scores=size, bytes=len(body))
            if comparison:
                row.update(case="late_error" if late else "valid", status=status)
            if not late:
                row["expected_sum"] = size * 90
            if "main.gr" in sources:
                row["cli"] = cli(work, binary, body, expected, int(late))
            requests(port, 16, body, expected, status)
            http = measure(pid, lambda: requests(port, count, body, expected, status))
            if late:
                requests(port, 1, *batch(3))
            http["idle"] = wait_for(pid, 1, idle["fds"])
            row["http"] = http
            groups.append(row)
    return dict(result, http_build_ms=http_ms, idle=idle, groups=groups)


def trial24(compiler, work, strict=False, turn=0, count=256):
    """Single 2.4 comparison round. Alternate order outside this function."""
    clang = os.getenv("CLANG") or "clang"
    root = ROOT / "examples" / ("strict_scores" if strict else "scores")
    sources = {name: (root / name).read_bytes() for name in ("library.gr", "main.gr", "server.gr")}
    k = turn % len(SIZES)
    result = trial(compiler, clang, work, sources, SIZES[k:] + SIZES[:k], count,
                   comparison=True, error_first=bool(turn % 2))
    if strict:
        # Only the known-valid document is used for this control. Feed the
        # same scores array to the original validator after strict decoding.
        folder = work / "bridge"
        folder.mkdir()
        needle = b"scores.validate(document)"
        if sources["server.gr"].count(needle) != 1:
            raise AssertionError("strict scores handler changed")
        bridge = {"server.gr": sources["server.gr"].replace(needle, b'scores.total(document["scores"])'),
                  "library.gr": (ROOT / "examples/scores/library.gr").read_bytes()}
        control = trial(compiler, clang, folder, bridge, (max(SIZES),), count, comparison=True)
        control["sources"] = {name: hashlib.sha256(data).hexdigest() for name, data in bridge.items()}
        result["bridge"] = control
    return result


def benchmark(compiler, rounds, count):
    clang = os.getenv("CLANG") or "clang"
    sources = {name: (ROOT / "examples/scores" / name).read_bytes()
               for name in ("library.gr", "main.gr", "server.gr")}
    rows = []
    for i in range(rounds):
        # Each batch size runs first once in the default four rounds.
        k = i % len(SIZES)
        with tempfile.TemporaryDirectory() as tmp:
            rows.append(trial(compiler, clang, Path(tmp).resolve(), sources, SIZES[k:] + SIZES[:k], count))
    return dict(compiler=subprocess.check_output([compiler, "version"], text=True).strip(),
                clang=subprocess.check_output([clang, "--version"], text=True).splitlines()[0],
                platform=platform.platform(), cpus=len(os.sched_getaffinity(0)), python=platform.python_version(),
                sources={name: hashlib.sha256(data).hexdigest() for name, data in sources.items()},
                sample_interval_ms=INTERVAL * 1000, rounds=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    parser.add_argument("--rounds", type=int, default=len(SIZES))
    parser.add_argument("--requests", type=int, default=256, help="per batch size per round")
    args = parser.parse_args()
    if sys.platform != "linux" or not Path("/usr/bin/time").is_file():
        parser.error("requires Linux procfs and GNU time")
    if args.rounds < 1 or args.requests < 100:
        parser.error("need at least one round and 100 requests per group")
    print(json.dumps(benchmark(args.compiler.resolve(), args.rounds, args.requests), indent=2, sort_keys=True))
