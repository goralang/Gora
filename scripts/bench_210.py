"""Compare the same ranking CLI built with two SDKs and two stable merges."""

import argparse
from hashlib import sha256
from itertools import permutations
import json
from pathlib import Path
import platform
import random
from statistics import median
import subprocess
import tempfile

from bench_26 import measure
from check_ranking import ranked
from check_receiving import encoded, group, report
from evidence import SUFFIX


SOURCE = Path(__file__).resolve().parents[1] / "examples/receiving"
VARIANTS = ("previous", "control", "native")
SIZES = (16, 256, 1024)
CASES = ("equal", "ascending", "ties", "descending")
MANUAL = """indices(keys: [int]): [int] => {
    let~ positions = []
    loop i, key in keys {
        positions[] = i
    }
    ret merge(keys, positions)
}

merge(keys: [int], positions: [int]): [int] => {
    if len(positions) < 2 {
        ret positions
    }
    let mid = len(positions) / 2
    let left = merge(keys, positions[..mid])
    let right = merge(keys, positions[mid..])
    let~ out = []
    let~ a = 0
    let~ b = 0
    loop pos in positions {
        if b == len(right) || a < len(left) && keys[left[a]] >= keys[right[b]] {
            out[] = left[a]
            a = a + 1
        } else {
            out[] = right[b]
            b = b + 1
        }
    }
    ret out
}
"""


def library(variant):
    text = (SOURCE / "ranking.gr").read_text(encoding="utf-8")
    if variant == "native":
        return text
    module = 'import sort "std/sort"\n'
    call = "sort.indices_desc(totals)"
    if text.count(module) != 1 or text.count(call) != 1:
        raise ValueError("ranking example changed")
    return text.replace(module, "").replace(call, "indices(totals)") + "\n" + MANUAL


def data(size, case, limit):
    rng = random.Random(210 + size)
    quantities = {"equal": [1] * size, "ascending": range(1, size + 1),
                  "ties": [rng.randrange(11) for _ in range(size)], "descending": range(size, 0, -1)}[case]
    rows = [dict(sku=f"箱 😀{i}", quantity=q) for i, q in enumerate(quantities)]
    batch = report(size, [group(row["sku"], i, row["quantity"]) for i, row in enumerate(rows)])
    expected = ranked(batch, limit)
    return encoded(dict(rows=rows, limit=limit)), encoded(expected) + b"\n", len(expected["leaders"])


def trial(root, programs, size, case, limit, rounds):
    path = root / "rows.json"
    raw, want, leaders = data(size, case, limit)
    path.write_bytes(raw)
    timings = {k: [] for k in VARIANTS}
    orders = list(permutations(VARIANTS))
    for i in range(-1, rounds):
        for k in orders[i % len(orders)]:
            elapsed, actual = measure(programs[k], path, 0)
            if actual != want:
                raise AssertionError((size, case, limit, k, actual[:200], want[:200]))
            if i >= 0:
                timings[k].append(elapsed)
    return dict(size=size, case=case, limit=limit, leaders=leaders, input_bytes=len(raw), output_bytes=len(want),
                input_sha256=sha256(raw).hexdigest(), output_sha256=sha256(want).hexdigest(),
                median_ms={k: round(median(times), 4) for k, times in timings.items()}, samples_ms=timings)


def benchmark(previous, current, rounds):
    tools = {name: dict(version=subprocess.check_output([exe, "version"], text=True).strip(),
                        sha256=sha256(exe.read_bytes()).hexdigest())
             for name, exe in [("previous", previous), ("current", current)]}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        programs, sources = {}, {}
        for path in ("rank.gr", "library.gr"):
            (root / path).write_bytes((SOURCE / path).read_bytes())
        for name in VARIANTS:
            compiler = previous if name == "previous" else current
            src = library(name).encode()
            (root / "ranking.gr").write_bytes(src)
            sources[name] = sha256(src).hexdigest()
            programs[name] = root / (name + SUFFIX)
            subprocess.run([compiler, "build", "rank.gr", "-o", programs[name]], cwd=root, check=True, timeout=120)
        cases = [trial(root, programs, size, mode, limit, rounds)
                 for size in SIZES for mode in CASES for limit in (size // 4, size)]
    return dict(platform=platform.platform(), tools=tools, rounds=rounds, library_sha256=sources, cases=cases)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("current", type=Path)
    parser.add_argument("--rounds", type=int, default=48)
    args = parser.parse_args()
    if args.rounds <= 0 or args.rounds % 6:
        parser.error("use a positive multiple of six rounds")
    print(json.dumps(benchmark(args.previous.resolve(), args.current.resolve(), args.rounds), indent=2))
