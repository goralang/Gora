"""Compare four complete inventory validators with identical CLI output."""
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
from check_inventory import encoded, issue, item, report


SOURCE = Path(__file__).resolve().parents[1] / "examples/inventory"
VARIANTS = ("previous", "control", "indexed", "defaults")


def library(indexed, defaults):
    text = (SOURCE / "library.gr").read_text(encoding="utf-8")
    if not indexed:
        text = text.replace("loop i, row in doc {", """let~ position = 0
    loop row in doc {
        let i = position
        position = position + 1""")
    if defaults:
        return text
    # The old SDK can check membership after the example's object guard.
    # On a missing key it need not read the value or construct a result.
    text = 'import dict "std/dict"\n' + text
    for field, kind, fallback in [("label", "string", "sku"), ("quantity", "int", "1"),
                                  ("kg", "float", "0.0"), ("active", "bool", "true")]:
        start = text.index("        let~ " + field + " = ")
        read = text.index(f'        json.get_{kind}_or(row, "{field}", {fallback})', start)
        end = text.index("\n        }\n", read) + len("\n        }")
        body = text[read:end].replace(f'{kind}_or(row, "{field}", {fallback})', f'{kind}(row, "{field}")')
        lines = "\n".join("    " + line for line in body.splitlines())
        text = (text[:start] + f'        let~ {field} = {fallback}\n        if dict.has(row, "{field}") {{\n'
                + lines + "\n        }" + text[end:])
    return text


def data(size, case):
    rows, valid, issues = [], [], []
    for i in range(size):
        sku = f"A{i}"
        if case == "missing":
            rows.append(dict(sku=sku))
            valid.append(item(i, sku))
            continue
        row = dict(sku=sku, label="泵😀", kg=i % 31 + 0.5, quantity=i, active=i % 3 != 0)
        if case == "invalid" and i % 8 == 2:
            row.update(quantity=-1, active=None)
            issues += [issue(i, "quantity", "negative quantity"), issue(i, "active", "expected JSON boolean")]
        else:
            valid.append(item(i, **row))
        rows.append(row)
    return encoded(rows), int(bool(issues)), encoded(report(size, valid, issues)) + b"\n"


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
            src = library(name in ("indexed", "defaults"), name == "defaults").encode()
            (root / "library.gr").write_bytes(src)
            sources[name] = sha256(src).hexdigest()
            programs[name] = root / name
            subprocess.run([compiler, "build", "main.gr", "-o", name], cwd=root, check=True, timeout=120)
        cases = [trial(root, programs, size, mode, rounds)
                 for size in (16, 256, 1024) for mode in ("full", "missing", "invalid")]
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
