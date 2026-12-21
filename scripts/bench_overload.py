"""Linux loopback comparison of steady traffic, bursts and stalled uploads."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, ExitStack
from http.client import HTTPConnection, HTTPException
import json
from math import ceil
import os
from pathlib import Path
import platform
import socket
import subprocess
import tempfile
from threading import Barrier
from time import perf_counter as now, sleep

from bench_http import ROOT, healthy, local_service, measure, snapshot, verify, wait_for
from check_http import busy_response, service_source

LANES = 16
WIDTH = 64
WAVES = 12


def percentiles(samples):
    ordered = sorted(samples)
    return {f"p{p}": round(ordered[ceil(len(ordered) * p / 100) - 1], 3)
            for p in (50, 95, 99)} if ordered else {}


def stats(rows, elapsed):
    counts = Counter(k for k, _ in rows)
    return dict(attempts=len(rows), outcomes=dict(counts), elapsed_s=round(elapsed, 4),
                success_rps=round(counts["ok"] / elapsed, 1),
                timeout_rate=counts["TimeoutError"] / len(rows),
                latency_ms={k: percentiles([ms for kind, ms in rows if kind == k])
                            for k in ("ok", "busy") if counts[k]})


def send(port, i, timeout):
    start = now()
    try:
        with closing(HTTPConnection("127.0.0.1", port, timeout=timeout)) as client:
            client.request("GET", f"/pipe/{i}")
            r = client.getresponse()
            body = r.read()
            if r.status == 200 and body == f'{{"id":"{i}"}}'.encode():
                kind = "ok"
            elif busy_response(r, body):
                kind = "busy"
            else:
                raise AssertionError((r.status, r.headers, body[:100]))
    except (OSError, HTTPException) as error:
        kind = type(error).__name__
    return kind, (now() - start) * 1000


def wave(pool, port, n, timeout):
    gate = Barrier(n, timeout=10)

    def worker(i):
        gate.wait()
        start = now()
        outcome = send(port, i, timeout)
        return start, now(), outcome

    starts, ends, rows = zip(*pool.map(worker, range(n)))
    return rows, max(ends) - min(starts)


def steady(port, pid, seconds):
    # Keep the lanes running across three equal windows. Bin by submission
    # time and count late completions, including failures, in the original bin.
    gate = Barrier(LANES + 1, timeout=10)

    def worker(lane):
        gate.wait()
        rows = []
        i = lane
        while (t := now()) < start + seconds:
            rows.append((t, send(port, i, 3)))
            i += LANES
        return rows

    with ThreadPoolExecutor(LANES) as pool:
        jobs = [pool.submit(worker, i) for i in range(LANES)]
        start = now()
        gate.wait()
        samples = []
        for i in (1, 2, 3):
            sleep(max(0, start + seconds * i / 3 - now()))
            samples.append(snapshot(pid)["rss_kib"])
        rows = [row for job in jobs for row in job.result()]
        elapsed = now() - start
    windows = []
    for i in range(3):
        group = [outcome for t, outcome in rows if int((t - start) * 3 / seconds) == i]
        windows.append(dict(stats(group, seconds / 3), rss_kib=samples[i]))
    return dict(stats([outcome for _, outcome in rows], elapsed), windows=windows)


def bursts(port):
    results = []
    batches = []
    with ThreadPoolExecutor(WIDTH) as pool:
        for _ in range(WAVES):
            rows, elapsed = wave(pool, port, WIDTH, 3)
            results.extend(rows)
            batches.append(elapsed)
            sleep(.05)
    return dict(stats(results, sum(batches)), batch_ms=percentiles([t * 1000 for t in batches]))


def slow(port, pid, idle, count):
    # Half with an incomplete header, half with a pending JSON body. Keep
    # all sockets open until both waves finish, including client timeouts.
    with ExitStack() as stack:
        active = []
        for i in range(count):
            c = stack.enter_context(closing(HTTPConnection("127.0.0.1", port, timeout=5)))
            if i % 2:
                c.request("POST", "/raw", headers={"Content-Length": "2", "Expect": "100-continue"})
                with c.sock.makefile("rb") as stream:
                    if stream.read(25) != b"HTTP/1.1 100 Continue\r\n\r\n":
                        raise AssertionError("missing admission acknowledgement")
            else:
                c.connect()
                c.sock.sendall(b"GET / HTTP/1.1\r\nHost: localhost\r\n")
            active.append(c)
        held = wait_for(pid, count + idle["threads"], idle["fds"] + count)
        with ThreadPoolExecutor(LANES) as pool:
            waves = [wave(pool, port, LANES, .75) for _ in range(2)]
        start = now()
        for i, c in enumerate(active):
            if i % 2:
                c.send(b"{}")
                verify(c, b"{}")
            else:
                c.sock.sendall(b"\r\n")
                with c.sock.makefile("rb") as stream:
                    reply = stream.read()
                if not reply.startswith(b"HTTP/1.1 200 ") or not reply.endswith(b'{"home":true}'):
                    raise AssertionError(reply[:100])
                c.close()
    wait_for(pid, idle["threads"], idle["fds"])
    elapsed = sum(t for _, t in waves)
    return dict(stats([r for rows, _ in waves for r in rows], elapsed), stalled=count, held=held,
                wave_ms=[round(t * 1000, 3) for _, t in waves], recovery_ms=round((now() - start) * 1000, 3))


def deadlines(port, pid, idle):
    # Advance each socket after three seconds. A per-call timeout would
    # replenish the entire budget instead of using only the time left.
    with ExitStack() as stack:
        def connect():
            return stack.enter_context(closing(HTTPConnection("127.0.0.1", port, timeout=20)))

        reader, header, body = connect(), connect(), connect()
        reader.connect()
        reader.sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 32768)
        start = now()
        reader.request("GET", "/public/large.bin")
        reply = stack.enter_context(reader.getresponse())
        if reply.status != 200 or reply.length != 5 << 20:
            raise AssertionError("missing large response")
        header.connect()
        header.sock.sendall(b"GET / HTTP/1.1\r\n")
        body.request("POST", "/raw", headers={"Content-Length": "2", "Expect": "100-continue"})
        with body.sock.makefile("rb") as stream:
            if stream.read(25) != b"HTTP/1.1 100 Continue\r\n\r\n":
                raise AssertionError("upload was not admitted")
        sleep(3)
        header.sock.sendall(b"Host: localhost\r\n")
        body.send(b"{")
        if reply.read(1 << 20) != b"x" * (1 << 20):
            raise AssertionError("incorrect partial download")
        healthy(port)
        with header.sock.makefile("rb") as stream:
            if not stream.readline().startswith(b"HTTP/1.1 408 "):
                raise AssertionError("expected a header timeout")
        header.close()
        verify(body, b"Request Timeout", 408)
        uploads = now() - start
        wait_for(pid, idle["threads"], idle["fds"], timeout=12)
        download = now() - start
        if not (9 <= uploads <= 16 and 14 <= download <= 22):
            raise AssertionError((uploads, download))
    return dict(upload_s=round(uploads, 3), download_reclaimed_s=round(download, 3))


def run(compiler, work, limit, seconds, check_deadlines):
    source, port = service_source(work)
    if check_deadlines:
        (work / "public/large.bin").write_bytes(b"x" * (5 << 20))
    clang = os.getenv("CLANG") or "clang"
    report = dict(compiler=subprocess.check_output([compiler, "version"], text=True).strip(),
                  clang=subprocess.check_output([clang, "--version"], text=True).splitlines()[0],
                  platform=platform.platform(), python=platform.python_version(), connections=limit)
    with local_service(compiler, clang, source, port, connections=limit) as pid:
        idle = wait_for(pid, 1)
        healthy(port)
        with ThreadPoolExecutor(LANES) as pool:
            for rows, _ in (wave(pool, port, LANES, 3) for _ in range(8)):
                if any(k != "ok" for k, _ in rows):
                    raise AssertionError(rows)
        report["warm"] = wait_for(pid, idle["threads"], idle["fds"])
        for key, action in (
            ("steady", lambda: steady(port, pid, seconds)),
            ("burst", lambda: bursts(port)),
            ("slow", lambda: slow(port, pid, idle, 8)),
            ("full", lambda: slow(port, pid, idle, limit)),
        ):
            report[key] = measure(pid, action)
            healthy(port)
            report[key]["idle"] = wait_for(pid, idle["threads"], idle["fds"])
        if check_deadlines:
            report["deadlines"] = deadlines(port, pid, idle)
            healthy(port)
            wait_for(pid, idle["threads"], idle["fds"])
    return report


def validate(report, legacy):
    for key in ("steady", "burst", "slow", "full"):
        sample = report[key]
        expect = "ok"
        if key == "full" or (key == "slow" and report["connections"] == 8):
            expect = "TimeoutError" if legacy else "busy"
        if sample["outcomes"] != {expect: sample["attempts"]}:
            raise AssertionError(f"{key}: expected {expect}, got {sample['outcomes']}")
    if "deadlines" in report and not legacy:
        times = report["deadlines"]
        if times["upload_s"] >= 12 or times["download_reclaimed_s"] >= 17:
            raise AssertionError(f"socket deadline extended: {times}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path, nargs="?", default=ROOT / "dist/sdk/gorac")
    parser.add_argument("--connections", type=int, choices=(8, 12, 16, 32), default=8)
    parser.add_argument("--seconds", type=int, default=30)
    parser.add_argument("--legacy", action="store_true", help="expect client timeouts on the old eight-slot SDK")
    parser.add_argument("--deadlines", action="store_true", help="also exercise slow uploads and downloads")
    args = parser.parse_args()
    if args.seconds < 3 or (args.legacy and args.connections != 8):
        parser.error("need at least three seconds and eight slots for legacy runs")
    with tempfile.TemporaryDirectory() as tmp:
        result = run(args.compiler.resolve(), Path(tmp).resolve(), args.connections, args.seconds, args.deadlines)
    print(json.dumps(result, indent=2, sort_keys=True))
    validate(result, args.legacy)
