"""Verify a complete set of paired Gora 2.4 runs and print comparable medians."""

import argparse
import json
from pathlib import Path
from statistics import median

import bench_24 as bench
from bench_scores import SIZES, batch
from bench_soak import check_cycle, check_idle, reconcile


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def workspace(row):
    for case, members in (("apps", 2), ("batch", 32), ("deep", 10)):
        commands = ["build", "check"]
        hits = dict(cold=0, warm=members)
        if case == "deep":
            hits.update(leaf=1, repeat=10, middle=5, clean=0)
            records = row[case]
        else:
            hits.update(edit=members - 1)
            meta = row[case]
            require((meta["members"], meta["cases"], meta["jobs"]) == (members, 8 if case == "batch" else 2, 4),
                    f"different workspace workload: {case}")
            records = row[case]["rows"]
            if case == "batch":
                commands.extend(["test", "cover"])
        for cmd in commands:
            for phase, expected in hits.items():
                rec = records[cmd + "_" + phase]
                require((rec["hits"], rec["misses"], rec["jobs"]) == (expected, members - expected, min(members, 4)),
                        f"wrong cache counters: {case} {cmd} {phase}")


def scores(groups, control=False):
    out = {}
    for g in groups:
        size = g["scores"]
        late = g["case"] == "late_error"
        label = "late_error" if late else str(size)
        http = g["http"]
        require(label not in out and g["case"] in ("valid", "late_error") and size in SIZES
                and (not late or size == max(SIZES)) and g["bytes"] == len(batch(size, late)[0])
                and (late or g.get("expected_sum") == size * 90)
                and g["status"] == (400 if late else 200) and http["successes"] == http["attempts"] == 256
                and not http["errors"] and http["idle"]["threads"] == 1
                and (control or len(g["cli"]["ms"]) == 9), f"invalid batch {label}")
        out[label] = g
    require(set(out) == ({str(max(SIZES))} if control else {*map(str, SIZES), "late_error"}), "missing batch")
    return out


def load(folder):
    series = {}
    common = None
    bridge = None
    template = None
    for suite in bench.SUITES:
        data = json.loads((folder / f"{suite}.json").read_bytes())
        rounds = data["rounds"]
        require(data["suite"] == suite and rounds and len(rounds) % 4 == 0, f"incomplete {suite}")
        bench.validate(suite, rounds)
        identity = (len(rounds), {k: v for k, v in data["inputs"].items() if k != "scripts_sha256"})
        if common is None:
            common = identity
        require(common == identity, f"input or environment drift in {suite}")
        series[suite] = {v: [r[v] for r in rounds] for v in rounds[0]}
        for turn, group in enumerate(rounds):
            for variant, r in group.items():
                if suite == "compiler":
                    require(r["body"] == data["inputs"]["body"], "compiler seed mismatch")
                elif suite == "workspace":
                    workspace(r)
                elif suite == "scores":
                    groups = scores(r["groups"])
                    start = turn % len(SIZES)
                    order = list(map(str, SIZES[start:] + SIZES[:start]))
                    order.insert(0 if turn % 2 else len(order), "late_error")
                    require(list(groups) == order, "score batches ran in the wrong order")
                    require(all(g["http"]["idle"]["fds"] == r["idle"]["fds"] for g in groups.values()),
                            "scores server did not return to idle")
                    if variant == "strict":
                        control = scores(r["bridge"]["groups"], True)[str(max(SIZES))]
                        require(control["http"]["idle"]["fds"] == r["bridge"]["idle"]["fds"],
                                "decoder control did not return to idle")
                        sources = r["bridge"]["sources"]
                        if bridge is None:
                            bridge = sources
                        require(sources == bridge, "different decoder control sources")
                elif suite == "http":
                    if template is None:
                        template = r["source_sha256"]
                    require(r["source_sha256"] == template and len(r["cycles"]) == 2
                            and r["seconds"] == 3 and r["warmup"] == 128 and r["lanes"] == 16
                            and r["final"]["state"] == "graceful", "different server or load")
                    for cycle in r["cycles"]:
                        check_cycle(cycle)
                    check_idle(r["baseline"], r["cycles"])
                    reconcile(r["cycles"], [c["stats"] for c in r["cycles"]] + [r["final"]], warmup=r["warmup"])
                elif suite == "editor":
                    require(r["search"]["files"] == 320 and len(r["search"]["warm_ms"]) == 20,
                            "different search workload")
                    require(r["edits"]["publications"] == r["edits"]["edits"] == 1000, "missing edits")
                elif suite == "arrays":
                    cases = {f"{kind}_{n}" for kind in ("int", "string") for n in (1024, 131072)}
                    require(r["calls"] == 65536 and set(r["cases"]) == cases, "different array workload")
    return series


def line(key, rows, get, reduce=median):
    values = {v: reduce(get(r) for r in runs) for v, runs in rows.items()}
    change = 100 * (values["candidate"] / values["baseline"] - 1)
    columns = "  ".join(f"{v}={number:.3f}" for v, number in values.items())
    print(f"{key:36} {columns}  old_path={change:+.2f}%")


def report(series):
    for cmd in ("check", "warn", "emit", "build", "replay"):
        line(f"compiler.{cmd}.ms", series["compiler"], lambda r: r[cmd]["ms"])
        line(f"compiler.{cmd}.max_kib", series["compiler"], lambda r: r[cmd]["peak_kib"], max)
    for case in ("apps", "batch", "deep"):
        rows = {v: [r[case] if case == "deep" else r[case]["rows"] for r in runs]
                for v, runs in series["workspace"].items()}
        for key in rows["baseline"][0]:
            line(f"{case}.{key}.ms", rows, lambda r: r[key]["ms"])
            if case == "deep":
                line(f"{case}.{key}.max_kib", rows, lambda r: r[key]["peak_kib"], max)
    editor = series["editor"]
    for key in ("first_after_cancel_ms", "warm_median_ms", "warm_p95_ms", "cancel_ms", "peak_kib"):
        line("examples." + key, editor, lambda r: r["search"]["examples"][key], max if key == "peak_kib" else median)
    for key in ("median_ms", "p95_ms"):
        line("edits." + key, editor, lambda r: r["edits"][key])
    for case in series["arrays"]["baseline"][0]["cases"]:
        for state in ("initial", "restored"):
            rows = {v: [r["cases"][case][state] for r in runs] for v, runs in series["arrays"].items()}
            for key in ("first_us", "repeat_us", "peak_kib"):
                line(f"{case}.{state}.{key}", rows, lambda r: r[key], max if key == "peak_kib" else median)
    for label in (*map(str, SIZES), "late_error"):
        rows = {v: [scores(r["groups"])[label] for r in runs] for v, runs in series["scores"].items()}
        line(f"{label}.cli.ms", rows, lambda g: median(g["cli"]["ms"]))
        line(f"{label}.cli.max_kib", rows, lambda g: g["cli"]["peak_kib"], max)
        if label == str(max(SIZES)):
            rows["bridge"] = [r["bridge"]["groups"][0] for r in series["scores"]["strict"]]
        for p in ("p50", "p95", "p99"):
            line(f"{label}.http.{p}", rows, lambda g: g["http"]["latency_ms"][p])
        line(f"{label}.http.max_kib", rows, lambda g: g["http"]["peak"]["rss_kib"], max)
    cycles = {v: [c for r in runs for c in r["cycles"]] for v, runs in series["http"].items()}
    line("steady.rps", cycles, lambda c: c["steady"]["success_rps"])
    line("steady.p99", cycles, lambda c: c["steady"]["latency_ms"]["ok"]["p99"])
    line("steady.max_kib", cycles, lambda c: c["steady"]["peak"]["rss_kib"], max)
    line("busy.p99", cycles, lambda c: c["full"]["latency_ms"]["busy"]["p99"])
    line("slow.recovery_ms", cycles, lambda c: c["full"]["recovery_ms"])
    line("recovery.p99", cycles, lambda c: c["recovery"]["latency_ms"]["p99"])
    line("idle.max_kib", cycles, lambda c: c["idle"]["rss_kib"], max)
    for key in ("admitted", "completed", "overload_rejected"):
        line("total." + key, series["http"], lambda r: r["final"][key], sum)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    report(load(parser.parse_args().folder))
