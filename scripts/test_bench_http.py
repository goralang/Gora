"""Deterministic checks for the HTTP benchmark, without sockets or wall-clock limits."""

import json
import unittest
from unittest.mock import patch

import bench_http as bench
import bench_overload as overload
import bench_soak as soak
from check_http_stats import COUNTERS, snapshots


class TestSoak(unittest.TestCase):
    def test_overload_and_recovery(self):
        row = dict(steady=dict(attempts=100, outcomes={"ok": 100}),
                   full=dict(stalled=12, attempts=32, outcomes={"busy": 32}),
                   recovery=dict(attempts=512, successes=512))
        soak.check_cycle(row)
        for key, changes in (("steady", dict(outcomes={"ok": 99, "busy": 1})),
                             ("full", dict(outcomes={"busy": 31, "TimeoutError": 1})),
                             ("full", dict(stalled=11)), ("recovery", dict(successes=511))):
            with self.subTest(key=key, changes=changes), self.assertRaises(AssertionError):
                soak.check_cycle({**row, key: {**row[key], **changes}})

    def test_cycle_snapshots(self):
        def idle(count, rejected):
            return dict(dict.fromkeys(COUNTERS, 0), state="running", active=0, peak=12,
                        admitted=count, completed=count, overload_rejected=rejected)

        cycles = [dict(steady=dict(attempts=n)) for n in (100, 200)]
        a, b = idle(624, 32), idle(1348, 64)
        final = dict(b, state="graceful")
        soak.reconcile(cycles, [a, a, b, final])
        self.assertEqual([r["stats"] for r in cycles], [a, b])
        for rows in ([a, final], [b, final], [dict(a, active=1, completed=623), b, final],
                     [idle(624, 31), b, final], [idle(625, 32), b, final],
                     [a, b, dict(final, read_timeouts=1)]):
            with self.assertRaises(AssertionError):
                soak.reconcile(cycles, rows)
        # Warm-up is counted by the server exactly once, before cycle one.
        warm_a, warm_b = idle(752, 32), idle(1476, 64)
        warm_final = dict(warm_b, state="graceful")
        soak.reconcile(cycles, [warm_a, warm_b, warm_final], warmup=128)
        self.assertEqual([r["stats"] for r in cycles], [warm_a, warm_b])
        for rows in ([a, b, final], [warm_a, idle(1604, 64), warm_final], [warm_a, warm_b, final]):
            with self.assertRaises(AssertionError):
                soak.reconcile(cycles, rows, warmup=128)

    def test_idle_boundaries(self):
        idle = dict(threads=2, fds=4, rss_kib=3000)
        sample = dict(idle=idle)
        soak.check_idle(idle, [sample, dict(idle=dict(idle, rss_kib=7096))])
        for changed in (dict(threads=3), dict(fds=5), dict(rss_kib=7097)):
            with self.assertRaises(AssertionError):
                soak.check_idle(idle, [sample, dict(idle={**idle, **changed}), sample])


class TestLoad(unittest.TestCase):
    def test_http_stats_validation(self):
        def line(**changes):
            row = dict.fromkeys(COUNTERS, 0)
            row.update(event="gora.http", state="graceful", pid=7, limit=2, active=0)
            row.update(changes)
            return (json.dumps(row, separators=(",", ":")) + "\n").encode()

        def parse(data):
            return snapshots(data, 7, 2, "graceful")

        running = line(state="running", admitted=1, active=1, peak=1)
        final = line(admitted=1, completed=1, peak=1)
        self.assertEqual(len(parse(running + final)), 2)
        for data in (b"", running, final + final, running + line(), line(admitted=2),
                     line(path="secret"), line(active=False), line(peak=3), line(pid=1),
                     b'{"pid":7,' + final[1:], final + b"private\n"):
            with self.assertRaises(AssertionError):
                parse(data)

    def test_overload_accounting(self):
        rows = [("busy", 200), ("ok", 5), ("TimeoutError", 750), ("ok", 10)]
        sample = overload.stats(rows, 2)
        self.assertEqual(sample["success_rps"], 1)
        self.assertEqual(sample["timeout_rate"], .25)
        self.assertEqual(sample["latency_ms"]["busy"]["p99"], 200)
        self.assertEqual(sample["latency_ms"]["ok"]["p99"], 10)

    def test_fail_closed(self):
        ok = overload.stats([("ok", 1)], 1)
        busy = overload.stats([("busy", 1)], 1)
        late = overload.stats([("TimeoutError", 750)], 1)
        report = dict(connections=12, steady=ok, burst=ok, slow=ok, full=busy)
        overload.validate(report, False)
        for key, value in (("slow", busy), ("full", late), ("burst", busy), ("steady", late)):
            with self.assertRaises(AssertionError):
                overload.validate({**report, key: value}, False)
        overload.validate(dict(report, connections=8, full=late, slow=late), True)

    def test_distribution(self):
        # Successful latency samples only. Failures still cost time and count as attempts.
        rows = [("ok", i) for i in range(100, 0, -1)] + [("TimeoutError", "late")]
        result = bench.summary(rows, 2)
        self.assertEqual(result["latency_ms"], dict(p50=50, p95=95, p99=99, p100=100))
        self.assertEqual(result["success_rps"], 50)
        self.assertEqual(result["error_rate"], 1 / 101)
        self.assertEqual(result["errors"], {"TimeoutError": 1})
        self.assertEqual(result["first_error"], "late")
        with self.assertRaises(AssertionError):
            bench.validate({"rounds": [{"groups": [result]}]})

    def test_no_success(self):
        result = bench.summary([("HTTPException", "truncated")], 0.5)
        self.assertEqual(result["latency_ms"], {})
        self.assertEqual(result["success_rps"], 0)
        self.assertEqual(result["error_rate"], 1)

    def test_wrong_response(self):
        with patch.object(bench, "connection") as connect:
            reply = connect.return_value.getresponse.return_value
            for status, data in [(500, b'{"id":"1"}'), (200, b'{"id":"2"}')]:
                reply.status = status
                reply.read.return_value = data
                self.assertEqual(bench.request(0, 1, True)[0], "AssertionError")

    def test_workload(self):
        for count in bench.LEVELS:
            with patch.object(bench, "request", return_value=("ok", 1)) as request:
                self.assertEqual(bench.load(0, count, 64)["successes"], 64)
                self.assertEqual(sorted(c.args[1] for c in request.call_args_list), list(range(64)))
                self.assertEqual(sum(c.args[2] for c in request.call_args_list), 32)

    def test_resource_checks(self):
        for threads, fds in [(2, 4), (1, 5)]:
            with patch.object(bench, "snapshot", return_value=dict(threads=threads, fds=fds)):
                with self.assertRaises(AssertionError):
                    bench.wait_for(123, 1, 4, timeout=0)
        with self.assertRaises(AssertionError):
            bench.validate({"rounds": [dict(groups=[], idle=dict(rss_kib=n)) for n in (2048, 6145)]})


if __name__ == "__main__":
    unittest.main()
