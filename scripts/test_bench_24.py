"""Offline checks on the recorded paired measurements. No timing thresholds."""

import itertools
import json
from pathlib import Path
import tempfile
import unittest

import bench_24 as bench
import report_24 as report


DATA = bench.ROOT / "docs/benchmarks/phase5-2.4"


class PairedRuns(unittest.TestCase):
    def test_order(self):
        for suite in bench.SUITES:
            turns = [bench.order(suite, i) for i in range(4)]
            for a, b in itertools.combinations(turns[0], 2):
                self.assertEqual(sum(r.index(a) < r.index(b) for r in turns), 2)

    def test_records(self):
        release = report.load(DATA / "published")
        local = report.load(DATA / "local")
        # The two 2.3 compilers start from identical LLVM, but only the
        # matched build must use the same host object as the development SDK.
        for name in ("ir", "body"):
            self.assertEqual(release["compiler"]["baseline"][0][name], local["compiler"]["baseline"][0][name])
        for suite in bench.SUITES:
            previous, current = [json.loads((DATA / folder / f"{suite}.json").read_bytes())["inputs"]
                                 for folder in ("published", "local")]
            sdk = current["sdk"]
            self.assertEqual(sdk["baseline"]["sha256"]["host.o"], sdk["candidate"]["sha256"]["host.o"])
            self.assertEqual(sdk["candidate"], previous["sdk"]["candidate"])
            for k in ("clang_sha256", "cpu", "affinity", "source_sha256", "scripts_sha256"):
                self.assertEqual(current[k], previous[k])
        self.assertEqual(release["http"]["baseline"][0]["source_sha256"],
                         local["http"]["baseline"][0]["source_sha256"])
        self.assertEqual(release["scores"]["strict"][0]["bridge"]["sources"],
                         local["scores"]["strict"][0]["bridge"]["sources"])

    def reject(self, suite, change):
        with tempfile.TemporaryDirectory() as tmp:
            for path in (DATA / "local").glob("*.json"):
                data = json.loads(path.read_bytes())
                if path.stem == suite:
                    change(data)
                (Path(tmp) / path.name).write_text(json.dumps(data))
            with self.assertRaises((ValueError, AssertionError)):
                report.load(Path(tmp))

    def test_missing_round(self):
        self.reject("arrays", lambda d: d["rounds"].pop())

    def test_environment_drift(self):
        self.reject("scores", lambda d: d["inputs"].update(affinity=[99]))

    def test_stale_coverage(self):
        self.reject("workspace", lambda d: d["rounds"][1]["baseline"]["batch"]["rows"]["cover_edit"].update(output="x"))

    def test_dependency_miss(self):
        self.reject("workspace", lambda d: d["rounds"][0]["candidate"]["deep"]["build_leaf"].update(hits=10))

    def test_incomplete_overload(self):
        self.reject("http", lambda d: d["rounds"][1]["candidate"]["final"].update(completed=0))

    def test_missing_batch(self):
        self.reject("scores", lambda d: d["rounds"][0]["strict"]["groups"].pop())

    def test_wrong_total(self):
        self.reject("scores", lambda d: d["rounds"][0]["candidate"]["groups"][0].update(expected_sum=0))

    def test_wrong_batch_order(self):
        self.reject("scores", lambda d: d["rounds"][1]["baseline"]["groups"].reverse())

    def test_wrong_workload(self):
        self.reject("workspace", lambda d: d["rounds"][0]["baseline"]["batch"].update(cases=7))
        self.reject("editor", lambda d: d["rounds"][0]["candidate"]["search"]["warm_ms"].pop())

    def test_long_calls(self):
        short = json.loads((DATA / "local/arrays.json").read_bytes())
        long = json.loads((DATA / "long-arrays.json").read_bytes())
        self.assertEqual(long["calls"], 4194304)
        for key, digest in short["inputs"]["sdk"]["candidate"]["sha256"].items():
            if key != "host.o":
                self.assertEqual(long["sha256"][key], digest)
        self.assertEqual([(c["kind"], c["size"]) for c in long["cases"]],
                         [(kind, size) for kind in ("int", "string") for size in (1024, 131072)])
        for case in long["cases"]:
            self.assertEqual(len(case["rounds"]), 8)
            for i, pair in enumerate(case["rounds"]):
                order = ["plain", case["kind"]]
                self.assertEqual(list(pair), order if i % 2 == 0 else order[::-1])

    def test_workspace_followup(self):
        data = json.loads((DATA / "workspace-repeat.json").read_bytes())
        original = json.loads((DATA / "local/workspace.json").read_bytes())
        self.assertEqual(original["inputs"], {k: v for k, v in data["inputs"].items() if k != "followup_sha256"})
        expected = original["rounds"][0]["baseline"]["batch"]["rows"]["test_cold"]["output"]
        for case in ("cold", "warm"):
            self.assertEqual(len({r["output"] for pair in data[case] for r in pair.values()}), 1)
            self.assertEqual(len(data[case]), 12)
            for i, pair in enumerate(data[case]):
                self.assertEqual(list(pair), bench.order("workspace", i))
                for row in pair.values():
                    if case == "cold":
                        self.assertEqual((row["output"], row["hits"], row["misses"], row["jobs"]), (expected, 0, 32, 4))
                    else:
                        peak = row["at_peak_pss_kib"]
                        self.assertGreater(peak["processes"], 1)
                        self.assertGreater(peak["Pss"], 0)
                        self.assertLessEqual(peak["Pss"], peak["Rss"])
                        self.assertLessEqual(peak["Rss"], row["peak_rss_kib"])


if __name__ == "__main__":
    unittest.main()
