"""Compare four receiving CLIs, checking exact output on every invocation."""
import argparse
from hashlib import sha256
from itertools import permutations
import json
from pathlib import Path
import platform
from statistics import median
import subprocess
import tempfile

from bench_26 import measure
from check_receiving import encoded, group, issue, report


SOURCE = Path(__file__).resolve().parents[1] / "examples/receiving"
VARIANTS = ("previous", "control", "pairs", "defaults")
SIZES = (16, 256, 1024)
CASES = ("unique", "repeated", "single", "invalid")


def library(variant):
    text = (SOURCE / "library.gr").read_text(encoding="utf-8")

    def replace(old, new):
        nonlocal text
        if text.count(old) != 1:
            raise ValueError(f"receiving example changed at {old}")
        text = text.replace(old, new)

    if variant != "defaults":
        # Keep the eager construction cost on a hit in all four versions.
        replace("let old = dict.get_or(counts, sku, Count(i, 0, 0))", """let~ old = Count(i, 0, 0)
                if dict.has(counts, sku) {
                    old = counts[sku]
                }""")
    if variant in ("previous", "control"):
        replace("loop key, value in row {", "loop key in dict.keys(row) {")
        replace("loop sku, total in counts {", """let keys = dict.keys(counts)
    loop sku in keys {
        let total = counts[sku]""")
        replace("len(counts)", "len(keys)")
    return text


def data(size, case):
    labels = {"unique": size, "single": 1, "repeated": size // 8, "invalid": size // 8}[case]
    rows, groups, issues = [], {}, []
    for i in range(size):
        sku = f"泵😀-{i % labels}"
        quantity = i % 17
        if case == "invalid" and i % 8 == 2:
            rows.append(dict(sku=sku, quanity=quantity))
            issues.append(issue(i, "quanity", "unexpected field"))
        else:
            rows.append(dict(sku=sku, quantity=quantity))
            entry = groups.setdefault(sku, group(sku, i, 0, 0))
            entry["quantity"] += quantity
            entry["lines"] += 1
    expected = report(size, list(groups.values()), issues)
    return encoded(rows), int(bool(issues)), encoded(expected) + b"\n"


def trial(root, programs, size, case, rounds):
    path = root / "rows.json"
    raw, code, want = data(size, case)
    path.write_bytes(raw)
    timings = {k: [] for k in VARIANTS}
    orders = list(permutations(VARIANTS))
    for i in range(-1, rounds):
        for k in orders[i % len(orders)]:
            elapsed, actual = measure(programs[k], path, code)
            if actual != want:
                raise AssertionError((size, case, k, actual[:200], want[:200]))
            if i >= 0:
                timings[k].append(elapsed)
    return dict(size=size, case=case, input_bytes=len(raw), output_bytes=len(want), exit_code=code,
                input_sha256=sha256(raw).hexdigest(), output_sha256=sha256(want).hexdigest(),
                median_ms={k: round(median(times), 4) for k, times in timings.items()}, samples_ms=timings)


def benchmark(previous, current, rounds):
    tools = {name: dict(version=subprocess.check_output([exe, "version"], text=True).strip(),
                        sha256=sha256(exe.read_bytes()).hexdigest())
             for name, exe in [("previous", previous), ("current", current)]}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        programs, sources = {}, {}
        (root / "main.gr").write_bytes((SOURCE / "main.gr").read_bytes())
        for name in VARIANTS:
            compiler = previous if name == "previous" else current
            src = library(name).encode()
            (root / "library.gr").write_bytes(src)
            sources[name] = sha256(src).hexdigest()
            programs[name] = root / name
            subprocess.run([compiler, "build", "main.gr", "-o", name], cwd=root, check=True, timeout=120)
        cases = [trial(root, programs, size, mode, rounds) for size in SIZES for mode in CASES]
    return dict(platform=platform.platform(), tools=tools, rounds=rounds, library_sha256=sources, cases=cases)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("current", type=Path)
    parser.add_argument("--rounds", type=int, default=24)
    args = parser.parse_args()
    if args.rounds <= 0 or args.rounds % 24:
        parser.error("use a positive multiple of 24 rounds")
    print(json.dumps(benchmark(args.previous.resolve(), args.current.resolve(), args.rounds), indent=2))
