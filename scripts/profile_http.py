"""Separate listener handoff, task dispatch and client costs on Linux loopback."""

import argparse
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from contextlib import closing
import json
import multiprocessing
import os
from pathlib import Path
import subprocess
import tempfile
from threading import Barrier
from time import perf_counter, process_time

from bench_http import ROOT, connection, local_service, summary, verify, wait_for
from check_http import slot_handoffs, free_port

# Equal response bodies and equal-length paths. Only /pipe starts a task.
SOURCE = '''app 8080 {
    POST "/raw" (r) => { ret 200 r.json }
    GET "/echo/:id" (r) => { ret 200 { id: r.id } }
    GET "/pipe/:id" (r) => {
        let ch = chan()
        go { ch <- r.id }
        let value = <-ch
        ret 200 { id: value }
    }
}
'''
REQUESTS = 1024


def batch(port, route, clients, processes, index):
    lanes = clients // processes
    ready = Barrier(lanes, timeout=10)

    def run(lane):
        ready.wait()
        start = perf_counter()
        times = []
        for i in range(index * lanes + lane, REQUESTS, clients):
            before = perf_counter()
            with closing(connection(port)) as client:
                client.request("GET", f"/{route}/{i}")
                verify(client, f'{{"id":"{i}"}}'.encode())
            times.append((perf_counter() - before) * 1000)
        return start, perf_counter(), times

    cpu = process_time()
    with ThreadPoolExecutor(max_workers=lanes) as pool:
        starts, ends, rows = zip(*pool.map(run, range(lanes)))
    return min(starts), max(ends), process_time() - cpu, [ms for row in rows for ms in row]


def server_cpu(pid):
    # Process-wide user and system ticks, including finished worker threads.
    fields = (Path("/proc") / str(pid) / "stat").read_text().rsplit(")", 1)[1].split()
    return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")


def compare(port, pid, route, clients, processes, idle):
    ctx = multiprocessing.get_context("spawn")
    jobs = [(port, route, clients, processes, i) for i in range(processes)]
    ready = ctx.Barrier(processes, timeout=15)
    with ProcessPoolExecutor(processes, mp_context=ctx, initializer=ready.wait) as pool:
        cpu = server_cpu(pid)
        results = [pool.submit(batch, *args) for args in jobs]
        starts, ends, costs, rows = zip(*(job.result(timeout=60) for job in results))
        wait_for(pid, 1, idle["fds"])
        service = server_cpu(pid) - cpu
    times = [("ok", ms) for row in rows for ms in row]
    if len(times) != REQUESTS or max(starts) >= min(ends):
        raise AssertionError("incomplete or non-overlapping client batches")
    return dict(route=route, clients=clients, processes=processes,
                server_cpu_ms=round(service * 1000), client_cpu_ms=round(sum(costs) * 1000),
                **summary(times, max(ends) - min(starts)))


def profile(compiler, work):
    port = free_port()
    source = work / "profile.gr"
    source.write_text(SOURCE.replace("8080", str(port)), encoding="ascii")
    clang = os.getenv("CLANG") or "clang"
    tests = [("echo", 1, 1), ("pipe", 1, 1), ("pipe", 16, 1), ("pipe", 16, 4)]
    rounds = []
    with local_service(compiler, clang, source, port, connections=8) as pid:
        idle = wait_for(pid, 1)
        slot_handoffs(port, 16)
        wait_for(pid, 1, idle["fds"])
        for i in range(len(tests)):
            times = slot_handoffs(port, 100)
            wait_for(pid, 1, idle["fds"])
            handoff = summary([("ok", ms) for ms in times], sum(times) / 1000)["latency_ms"]
            groups = [compare(port, pid, *case, idle) for case in tests[i:] + tests[:i]]
            rounds.append(dict(handoff_ms=handoff, groups=groups))
    return dict(compiler=subprocess.check_output([compiler, "version"], text=True).strip(),
                clock_ticks=os.sysconf("SC_CLK_TCK"), rounds=rounds)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path, nargs="?", default=ROOT / "dist/sdk/gorac")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(profile(args.compiler.resolve(), Path(tmp).resolve()), indent=2, sort_keys=True))
