"""Closed-loop HTTP baseline for a local Gora service on Linux."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager, ExitStack
from http.client import HTTPConnection, HTTPException
import json
import math
import os
from pathlib import Path
import platform
from select import select
import subprocess
import sys
import tempfile
from threading import Barrier, Event
from time import perf_counter as now, sleep

ROOT = Path(__file__).resolve().parents[1]
LEVELS = (1, 8, 16)
HOLD = 0.1
INTERVAL = 0.002


def snapshot(pid):
    root = Path("/proc") / str(pid)
    # smaps_rollup counts resident pages even for small, short-lived workloads.
    with (root / "smaps_rollup").open() as stream:
        rss = next(int(line.split()[1]) for line in stream if line.startswith("Rss:"))
    return dict(rss_kib=rss, threads=len(os.listdir(root / "task")), fds=len(os.listdir(root / "fd")))


def wait_for(pid, threads, fds=None, timeout=3):
    end = now() + timeout
    while True:
        sample = snapshot(pid)
        if sample["threads"] == threads and (fds is None or sample["fds"] == fds):
            return sample
        if now() >= end:
            raise AssertionError(f"expected {threads} threads, {fds} descriptors, got {sample}")
        sleep(INTERVAL)


def measure(pid, action):
    stop = Event()

    def sample():
        peak = snapshot(pid)
        count = 1
        while not stop.wait(INTERVAL):
            for key, value in snapshot(pid).items():
                peak[key] = max(peak[key], value)
            count += 1
        return peak, count

    with ThreadPoolExecutor(max_workers=1) as pool:
        monitor = pool.submit(sample)
        try:
            result = action()
        finally:
            stop.set()
        peak, count = monitor.result()
    return dict(result, peak=peak, samples=count)


def connection(port):
    return HTTPConnection("127.0.0.1", port, timeout=8)


def verify(client, expected, status=200):
    response = client.getresponse()
    body = response.read()
    if (response.status, body) != (status, expected):
        raise AssertionError(f"expected {status} {expected!r}, got {response.status} {body[:100]!r}")


def healthy(port):
    with closing(connection(port)) as client:
        client.request("GET", "/")
        verify(client, b'{"home":true}')


def request(port, i, pipe):
    start = now()
    try:
        with closing(connection(port)) as client:
            if pipe:
                client.request("GET", f"/pipe/{i}")
                verify(client, f'{{"id":"{i}"}}'.encode())
            else:
                client.request("POST", f"/sum/{i}", f'{{"group":{{"items":[{i},1]}}}}'.encode())
                verify(client, f'{{"absent":true,"count":2,"id":"{i}","total":{i+1}}}'.encode())
    except (HTTPException, OSError, AssertionError) as error:
        return type(error).__name__, str(error)
    return "ok", (now() - start) * 1000


def summary(results, seconds):
    times = sorted(value for key, value in results if key == "ok")
    errors = Counter(key for key, _ in results if key != "ok")
    n = len(results)
    latency = {f"p{p}": round(times[math.ceil(len(times) * p / 100) - 1], 3)
               for p in (50, 95, 99, 100)} if times else {}
    return dict(attempts=n, successes=len(times), errors=dict(errors),
                first_error=next((s for key, s in results if key != "ok"), None),
                error_rate=(n - len(times)) / n, elapsed_s=round(seconds, 6),
                success_rps=round(len(times) / seconds, 1), latency_ms=latency)


def load(port, clients, total):
    # A worker issues its next request only after the previous connection closes.
    gate = Barrier(clients + 1, timeout=10)

    def worker(lane):
        gate.wait()
        start = now()
        rows = [request(port, i, (lane + step) % 2)
                for step, i in enumerate(range(lane, total, clients))]
        return start, now(), rows

    with ThreadPoolExecutor(max_workers=clients) as pool:
        jobs = [pool.submit(worker, i) for i in range(clients)]
        gate.wait()
        starts, ends, results = zip(*(job.result() for job in jobs))
    return dict(clients=clients, **summary([r for lane in results for r in lane], max(ends) - min(starts)))


def saturation(port, pid, idle, connections):
    # Fill all slots before queuing another eight requests. No reliance on
    # connect() completing as evidence that the server accepted a socket.
    with ExitStack() as stack:
        slow, blocked, queued = [], [], []

        def connect():
            return stack.enter_context(closing(connection(port)))

        for _ in range(2):
            client = connect()
            client.request("POST", "/raw", headers={"Content-Length": "2", "Expect": "100-continue"})
            with client.sock.makefile("rb") as stream:
                ack = b"HTTP/1.1 100 Continue\r\n\r\n"
                if stream.read(len(ack)) != ack:
                    raise AssertionError("slow body not requested")
            slow.append(client)
        for _ in range(connections - 2):
            client = connect()
            client.request("GET", "/timeout")
            blocked.append(client)
        full = wait_for(pid, connections + 1, idle["fds"] + connections)
        start = now()
        for i in range(8):
            client = connect()
            client.request("GET", f"/pipe/{i}")
            queued.append((client, f'{{"id":"{i}"}}'.encode()))

        sockets = [c.sock for c in slow + blocked] + [c.sock for c, _ in queued]
        if select(sockets, [], [], HOLD)[0]:
            raise AssertionError("unexpected reply while all slots were occupied")
        released = now()
        for client in blocked:
            client.close()
        for client in slow:
            client.send(b"{}")
            verify(client, b"{}")
        for client, expected in queued:
            verify(client, expected)
        drained = now()
    after = wait_for(pid, 1, idle["fds"])
    recovered = now()
    if recovered - released >= 4:
        raise AssertionError("abandoned requests not reclaimed before the channel deadline")
    return dict(slow=2, disconnected=len(blocked), queued=8, full=full, idle=after,
                batch_ms=round((drained - start) * 1000, 3), recovery_ms=round((recovered - released) * 1000, 3))


def deadline(port):
    start = now()
    with closing(connection(port)) as client:
        client.request("GET", "/timeout")
        verify(client, b'{"error":"channel timeout"}', 504)
    elapsed = now() - start
    if elapsed < 4:
        raise AssertionError("channel timeout too early")
    return round(elapsed * 1000, 3)


def exercise(port, pid, rounds, requests, *, connections, smoke=False):
    idle = wait_for(pid, 1)
    healthy(port)
    warmup = load(port, 16, 128)
    if warmup["errors"]:
        raise AssertionError(warmup)
    baseline = wait_for(pid, 1, idle["fds"])
    records = []
    for turn in range(rounds):
        groups = []
        # Rotate order to avoid always running the highest load last.
        k = turn % len(LEVELS)
        for level in LEVELS[k:] + LEVELS[:k]:
            stats = measure(pid, lambda: load(port, level, requests))
            stats["idle"] = wait_for(pid, 1, idle["fds"])
            groups.append(stats)
        burst = measure(pid, lambda: saturation(port, pid, idle, connections))
        timeout_ms = None if smoke else deadline(port)
        healthy(port)
        end = wait_for(pid, 1, idle["fds"])
        records.append(dict(groups=groups, burst=burst, deadline_ms=timeout_ms, idle=end))
    return dict(baseline=baseline, rounds=records)


def validate(report):
    for row in report["rounds"]:
        for stats in row["groups"]:
            if stats["successes"] != stats["attempts"]:
                raise AssertionError(stats)
    rss = [row["idle"]["rss_kib"] for row in report["rounds"]]
    if rss[-1] - rss[0] > 4096:
        raise AssertionError(f"idle RSS grew by more than 4 MiB after first round: {rss}")


def compile_service(compiler, clang, source, port):
    work = source.parent
    ir = work / "server.ll"
    binary = work / "server"
    # Use the dev listener without the file watcher. Never bind a public port.
    with ir.open("wb") as out:
        subprocess.run([compiler, "--lang=en", "_emit", source.name, "llvm-dev", ""],
                       cwd=work, stdout=out, timeout=60, check=True)
    if f"call void @serve_dev(i64 {port})".encode() not in ir.read_bytes():
        raise AssertionError("expected loopback entry point")
    subprocess.run([clang, "-Wno-override-module", "-O1", ir, "-o", binary], check=True, timeout=90)
    return binary


@contextmanager
def local_service(compiler, clang, source, port, expected_log=b"", *, connections=None):
    binary = compile_service(compiler, clang, source, port)
    with run_service(binary, connections, expected_log) as pid:
        yield pid


@contextmanager
def run_service(binary, connections, expected_log=b"", stats_log=None):
    work = binary.parent
    ready = work / "ready"
    ready.unlink(missing_ok=True)
    env = os.environ.copy()
    env.pop("GORA_HTTP_CONNECTIONS", None)
    env.pop("GORA_HTTP_STATS", None)
    if stats_log is not None:
        env["GORA_HTTP_STATS"] = "1"
    if connections is not None:
        env["GORA_HTTP_CONNECTIONS"] = str(connections)
    with tempfile.TemporaryFile() as log, subprocess.Popen([binary, ready], cwd=work, env=env, stderr=log) as server:
        try:
            for _ in range(500):
                if server.poll() is not None:
                    raise AssertionError("service exited before readiness")
                if ready.exists() and ready.read_bytes() == b"ready":
                    break
                sleep(.01)
            else:
                raise TimeoutError("service did not start")
            yield server.pid
        finally:
            server.terminate()
            server.wait(timeout=5)
        log.seek(0)
        diagnostics = log.read()
        if server.returncode:
            raise AssertionError(("service exit", server.returncode, diagnostics[:500]))
        if stats_log is not None:
            stats_log.extend(diagnostics)
        elif diagnostics != expected_log:
            raise AssertionError(f"unexpected service diagnostics: {diagnostics[:500]!r}")


def benchmark(compiler, work, rounds, requests, connections):
    from check_http import DEADLINE, service_source
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT):
        revision += ".dirty"
    source, port = service_source(work)
    clang = os.getenv("CLANG") or "clang"
    with local_service(compiler, clang, source, port, DEADLINE * rounds, connections=connections) as pid:
        report = exercise(port, pid, rounds, requests, connections=connections)
    report.update(platform=platform.platform(), python=platform.python_version(), cpus=len(os.sched_getaffinity(0)),
                  compiler=subprocess.check_output([compiler, "version"], text=True).strip(),
                  clang=subprocess.check_output([clang, "--version"], text=True).splitlines()[0],
                  revision=revision, connections=connections,
                  sample_interval_ms=INTERVAL * 1000, hold_ms=HOLD * 1000)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path, nargs="?", default=ROOT / "dist/sdk/gorac")
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--connections", type=int, default=8, choices=range(2, 33),
                        help="active slots (default 8 for historical comparisons)")
    parser.add_argument("--requests", type=int, default=1024, help="per level per round (multiple of 16)")
    args = parser.parse_args()
    if sys.platform != "linux":
        parser.error("requires Linux procfs with smaps_rollup")
    if args.rounds < 2 or args.requests <= 0 or args.requests % 16:
        parser.error("need at least two rounds and a positive multiple of 16 requests")
    with tempfile.TemporaryDirectory() as tmp:
        result = benchmark(args.compiler.resolve(), Path(tmp).resolve(), args.rounds, args.requests, args.connections)
    print(json.dumps(result, indent=2, sort_keys=True))
    validate(result)
