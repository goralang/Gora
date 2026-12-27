"""Check process-local HTTP snapshots against independent client observations."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
import json
import os
import subprocess
import sys
import time

from check_http import busy_response, free_port
from check_shutdown import SHUTDOWN_DEADLINE, SHUTDOWN_SETTING, finish_upload, listening, service, upload
from diagnostics import marked
from runtime_cases import EMPTY

SETTING = "GORA_HTTP_STATS"
COUNTERS = ("admitted", "completed", "peak", "overload_rejected", "start_failures", "shutdown_rejected",
            "read_timeouts", "write_timeouts", "request_timeouts", "drain_active", "drain_ms", "uptime_ms")
STATES = ("running", "draining", "graceful", "timeout")


def snapshots(log, pid, limit, state, diagnostics=b""):
    rows = []
    other = []
    for line in log.splitlines(keepends=True):
        if not line.startswith(b"{"):
            other.append(line)
            continue
        row = json.loads(line)
        # Check every field, its type and its serialized bytes, including
        # duplicate keys or trailing data that a JSON parser might ignore.
        if (set(row) != {"event", "state", "pid", "limit", "active", *COUNTERS}
                or row["event"] != "gora.http" or row["state"] not in STATES
                or row["pid"] != pid or row["limit"] != limit
                or line != (json.dumps(row, separators=(",", ":")) + "\n").encode()):
            raise AssertionError("unexpected HTTP stats format or metadata")
        if any(type(row[k]) is not int or row[k] < 0 for k in (*COUNTERS, "active", "pid", "limit")):
            raise AssertionError("invalid HTTP stats number")
        if (not row["active"] <= row["peak"] <= limit
                or row["admitted"] != row["active"] + row["completed"] + row["start_failures"]
                or row["drain_active"] > row["peak"]):
            raise AssertionError(row)
        if rows and (rows[-1]["state"] in STATES[2:]
                     or STATES.index(row["state"]) < STATES.index(rows[-1]["state"])
                     or any(row[k] < rows[-1][k] for k in COUNTERS)):
            raise AssertionError("nonmonotonic counters or multiple final snapshots")
        rows.append(row)
    if b"".join(other) != diagnostics or not rows or rows[-1]["state"] != state:
        raise AssertionError(("unexpected diagnostics or final state", other, len(rows)))
    return rows


def expect_totals(row, **expected):
    for k in ("active", "drain_active", "peak", "admitted", "completed", "overload_rejected", "start_failures",
              "shutdown_rejected", "read_timeouts", "write_timeouts", "request_timeouts"):
        if row[k] != expected.get(k, 0):
            raise AssertionError((k, row[k], expected.get(k, 0)))


def blocked_log(binary, port, request):
    # Fill a real pipe without draining it. A blocked writer must not own
    # the admission gate or stall process exit waiting for a final report.
    read_fd, write_fd = os.pipe()
    try:
        os.set_blocking(write_fd, False)
        try:
            while True:
                os.write(write_fd, b"x" * 4096)
        except BlockingIOError:
            pass
        os.set_blocking(write_fd, True)
        with subprocess.Popen([binary], env={**EMPTY, SETTING: "1"}, stderr=write_fd) as proc:
            try:
                for _ in range(200):
                    if listening(port):
                        break
                    time.sleep(.02)
                time.sleep(1.2)
                request("/", 200)
                proc.terminate()
                if proc.wait(timeout=2):
                    raise AssertionError("blocked stats changed the exit status")
            finally:
                if proc.poll() is None:
                    proc.kill()
    finally:
        os.close(write_fd)
        os.close(read_fd)


def check_stats(work, build):
    src = work / "stats.gr"
    port = free_port()
    code, deadline = marked(src.name, '''app PORT {
    GET "/" => { ret 200 {ready:true} }
    POST "/work" (r) => { ret 200 r.json }
    POST "/private/:id" (r) => { ret 200 r.json }
    GET "/wait" => { let ch = chan() ret 200 {n:|<-ch} }
    GET "/408" => { ret 408 {} }
    GET "/503" => { ret 503 {} }
    GET "/504" => { ret 504 {} }
}'''.replace("PORT", str(port)), ("R004", "resource limit exceeded: request deadline"))
    src.write_text(code, encoding="ascii")
    binary = build(("stats", src))
    for value in ("2", "01", "true", "1 ", "private-value"):
        p = subprocess.run([binary], env={**EMPTY, SETTING: value}, capture_output=True, timeout=5)
        if (p.returncode, p.stdout, p.stderr) != (1, b"", b"[R005] GORA_HTTP_STATS must be 0 or 1\n"):
            raise AssertionError("invalid stats setting was accepted or echoed")

    def request(path, status, body=None):
        headers = {"Authorization": "Bearer private-auth", "Cookie": "id=private-cookie"}
        with closing(HTTPConnection("127.0.0.1", port, timeout=12)) as client:
            client.request("POST" if body else "GET", path, body, headers)
            response = client.getresponse()
            data = response.read()
            if response.status != status or (body and data != body):
                raise AssertionError((path, response.status))
            return busy_response(response, data)

    for config in ({}, {SETTING: "0"}):
        with service([binary], port, {**EMPTY, **config}) as (proc, stop):
            stop()
            if proc.wait(timeout=4) or proc.stderr.read():
                raise AssertionError("unexpected output with stats disabled")

    env = {**EMPTY, SETTING: "1"}
    with ThreadPoolExecutor(1) as reader, service([binary], port, env) as (proc, stop):
        log = reader.submit(proc.stderr.read)
        # service() makes one health request. None of these application
        # responses may increment a runtime timeout or rejection counter.
        for status in (408, 503, 504):
            if request(f"/{status}", status):
                raise AssertionError("application response replaced by busy reply")
        request("/private/private-path?token=private-query", 200, b'{"value":"private-body"}')
        request("/metrics", 404)
        concurrent = 96
        with ThreadPoolExecutor(6) as pool:
            list(pool.map(lambda _: request("/", 200), range(concurrent)))
        with upload(port) as slow:
            slow.sock.settimeout(18)
            request("/wait", 504)
            reply = slow.getresponse()
            if reply.status != 408 or reply.read() != b"Request Timeout":
                raise AssertionError("expected an upload timeout")
        with upload(port) as first, upload(port) as second:
            for i in range(4):
                if not request(f"/rejected-{i}", 503):
                    raise AssertionError("missing overload response")
            time.sleep(1.2)
            stop()
            time.sleep(1.3)
            finish_upload(first, b"{}")
            finish_upload(second, b"{}")
        if proc.wait(timeout=5):
            raise AssertionError("graceful shutdown failed")
        rows = snapshots(log.result(), proc.pid, 2, "graceful", deadline)
        # Health, three application errors, private POST, absent metrics
        # route, concurrent requests, and the two real deadlines.
        done = 1 + 3 + 1 + 1 + concurrent + 2
        for state in ("running", "draining"):
            if not any(r["state"] == state and r["active"] == 2 and r["overload_rejected"] == 4
                       and r["completed"] == done for r in rows):
                raise AssertionError((state, rows[-3:]))
        expect_totals(rows[-1], peak=2, admitted=done + 2, completed=done + 2, drain_active=2,
                      overload_rejected=4, read_timeouts=1, request_timeouts=1)

    with ThreadPoolExecutor(1) as reader, service(
            [binary], port, {**env, SHUTDOWN_SETTING: "400"}) as (proc, stop):
        with upload(port):
            # Reading the health reply can precede the worker releasing
            # its slot. Observe the single pending upload before draining.
            prefix = b""
            for _ in range(4):
                prefix += reader.submit(proc.stderr.readline).result(timeout=5)
                current = snapshots(prefix, proc.pid, 2, "running")[-1]
                if current["completed"] == 1 and current["active"] == 1:
                    break
            else:
                raise AssertionError(current)
            stop()
            if proc.wait(timeout=4) != 1:
                raise AssertionError("expected shutdown deadline")
        final = snapshots(prefix + proc.stderr.read(), proc.pid, 2, "timeout", SHUTDOWN_DEADLINE)[-1]
        expect_totals(final, admitted=2, completed=1, peak=final["peak"], active=1, drain_active=1)
        if not 400 <= final["drain_ms"] < 2000:
            raise AssertionError(final)
    if sys.platform == "linux":
        blocked_log(binary, port, request)
    print("Verified HTTP stats, real vs application timeouts, privacy, reset and shutdown", flush=True)
