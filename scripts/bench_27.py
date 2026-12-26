"""Compare row readers and measure repeated record array calls on Linux."""
import argparse
from hashlib import sha256
from itertools import permutations
import json
from pathlib import Path
import platform
from statistics import median
import subprocess
import tempfile

import bench_26
import bench_arrays


ROW = '''type Reading { id: int, label: string, celsius: float, enabled: bool }
reading(obj): result[Reading, string] => {
    FIELDS
    ret ok(Reading(id, label, celsius, enabled))
}
convert(doc)SIGNATURE => {
    if json.kind(doc) != "array" { ret err("expected JSON array") }
    let~ out = []
    loop obj in doc {
        reading(obj) ? {
            ok(row) => { out[] = row }
            err(reason) => ret err("row " + num.format_int(len(out)) + ": " + reason)
        }
    }
    ret ok(out)
}'''
FIELDS = [("id", "int"), ("label", "string"), ("celsius", "float"), ("enabled", "bool")]


def reader(direct, typed):
    lines = []
    for key, kind in FIELDS:
        if direct:
            lines.append(f'let {key} = json.get_{kind}(obj, "{key}")?')
        else:
            lines.append(f'let raw_{key} = json.get(obj, "{key}")?')
            lines.append(f'let {key} = json.as_{kind}(raw_{key})?')
    signature = ": result[[Reading], string]" if typed else ""
    return ROW.replace("FIELDS", "\n    ".join(lines)).replace("SIGNATURE", signature)


def build(root, tool, label, text):
    source = root / (label + ".gr")
    source.write_bytes(text.encode())
    subprocess.run([tool, "build", source.name, "-o", label], cwd=root, check=True, timeout=120)
    return root / label


def trial(programs, size, bad, rounds):
    path = next(iter(programs.values())).parent / "rows.json"
    items = [dict(id=i, label=f"泵{i}", celsius=i % 100 + 0.25, enabled=i % 2 == 0) for i in range(size)]
    if bad:
        items[-1]["enabled"] = "false"
    data = json.dumps(items, ensure_ascii=False, separators=(",", ":")).encode()
    path.write_bytes(data)
    answer = f"row {size-1}: expected JSON boolean" if bad else str(size)
    line = (answer + "\n").encode()
    full = None
    for exe in programs.values():
        _, output = bench_26.measure(exe, path, int(bad), full=True)
        if (output != line if bad else json.loads(output) != items) or (full is not None and output != full):
            raise AssertionError((exe, output[:100]))
        full = output
        if bench_26.measure(exe, path, int(bad))[1] != line:
            raise AssertionError(exe)
    orders = list(permutations(programs))
    times = {k: [] for k in programs}
    for i in range(rounds):
        for key in orders[i % len(orders)]:
            ms, output = bench_26.measure(programs[key], path, int(bad))
            if output != line:
                raise AssertionError((key, output[:100]))
            times[key].append(ms)
    return dict(size=size, last_error=bad, bytes=len(data), input_sha256=sha256(data).hexdigest(),
                output_sha256=sha256(full).hexdigest(), trials_ms=times,
                median_ms={k: round(median(samples), 3) for k, samples in times.items()})


# Reuse the pipe protocol in bench_arrays. Only the selected endpoints are
# printed. The first check after repairing an element must inspect every row.
CALLS = '''import model "model.gr"
import io "std/io"
measure(items, calls): result[int, string] => {
    let start = io.read_line()?
    let xs = model.keep(items)
    print(len(xs), xs[0].id, xs[len(xs)-1].id)
    let again = io.read_line()?
    let~ total = 0
    loop tick in calls { total = total + len(model.keep(items)) }
    print(total)
    ret ok(0)
}
trial(): result[int, string] => {
    let keys = read_file("keys")?
    let calls = read_file("calls")?
    let~ items = []
    loop key in keys { items[] = model.Row(len(items)) }
    print("ready")
    let first = measure(items, calls)?
    let control = io.read_line()?
    let~ copy = items[..]
    let original = copy[0]
    copy[0] = model.Other(-1)
    copy[0] = original
    print(len(copy), copy[0].id, copy[len(copy)-1].id)
    let second = measure(copy, calls)?
    let done = io.read_line()?
    ret ok(0)
}
main() => { trial() ? { ok(code) => { exit(code) } err(e) => { print(e) exit(1) } } }
'''


def calls(root, current, rounds, count):
    programs = {}
    for name, annotation in [("plain", ""), ("typed", ": [Row]")]:
        model = ("pub type Row { id: int }\npub type Other { id: int }\n"
                 f"opaque(xs)=>xs\npub keep(xs{annotation}){annotation}=>opaque(xs)\n")
        (root / "model.gr").write_bytes(model.encode())
        programs[name] = build(root, current, name, CALLS)
    (root / "calls").write_bytes(b"x" * count)
    for size in (64, 4096, 32768):
        (root / "keys").write_bytes(b"x" * size)
        results = {name: [] for name in programs}
        for i in range(rounds):
            for name in list(programs)[::1 if i % 2 == 0 else -1]:
                results[name].append(bench_arrays.run(programs[name], size, (0, size - 1), count))
        medians = {}
        for name, runs in results.items():
            medians[name] = {k: round(median(r["restored"][k] for r in runs), 1)
                             for k in ("first_us", "repeat_us", "peak_kib")}
        yield dict(size=size, calls=count, medians=medians, trials=results)


def benchmark(previous, current, rounds=24, repeat=20000):
    tools = {k: dict(version=subprocess.check_output([exe, "version"], text=True).strip(),
                     sha256=sha256(exe.read_bytes()).hexdigest()) for k, exe in
             [("previous", previous), ("current", current)]}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        programs = {name: build(root, tool, name, bench_26.PROGRAM.replace("READER", reader(direct, typed)))
                    for name, tool, direct, typed in [("previous", previous, False, False),
                                                     ("control", current, False, False),
                                                     ("fields", current, True, False),
                                                     ("records", current, True, True)]}
        rows = [trial(programs, n, bad, rounds) for n in (16, 512, 4096) for bad in (False, True)]
        loops = list(calls(root, current, rounds, repeat))
    return dict(platform=platform.platform(), tools=tools, rounds=rounds, readers=rows, repeated=loops)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("current", type=Path)
    parser.add_argument("--rounds", type=int, default=24)
    parser.add_argument("--calls", type=int, default=20000)
    args = parser.parse_args()
    if platform.system() != "Linux":
        parser.error("the pipe and peak RSS measurements require Linux")
    if args.rounds <= 0 or args.rounds % 24 or not 0 < args.calls <= (1 << 24):
        parser.error("use a positive multiple of 24 rounds and 1 to 16777216 calls")
    print(json.dumps(benchmark(args.previous.resolve(), args.current.resolve(), args.rounds, args.calls), indent=2))
