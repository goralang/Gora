"""Deterministic checks for the HTTP benchmark, without sockets or wall-clock limits."""

import unittest
from unittest.mock import patch

import bench_http as bench


class TestLoad(unittest.TestCase):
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
