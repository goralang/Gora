"""Run paired Gora 2.3 / 2.4 measurements serially on one Linux host."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
from time import perf_counter_ns


ROOT = Path(__file__).resolve().parents[1]
SUITES = {
    "compiler": [],
    "workspace": ["bench_workspace", "check_deep_workspace"],
    "editor": ["check_lsp_search", "check_lsp_session"],
    "arrays": ["bench_arrays"],
    "scores": ["bench_scores", "bench_http", "check_http", "runtime_cases"],
    "http": ["bench_soak", "bench_overload", "bench_http", "check_http", "check_http_stats"],
}
RUNTIME = ("runtime.ll", "values.ll", "posix.ll")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(files):
    return sha(json.dumps({p.relative_to(ROOT).as_posix(): sha(p.read_bytes())
                           for p in files}, sort_keys=True).encode())


def info(exe):
    lib = exe.parent / "internal/llvm"
    return dict(version=subprocess.check_output([exe, "version"], text=True).strip(),
                sha256={p.name: sha(p.read_bytes()) for p in [exe, *(lib / f for f in (*RUNTIME, "host.o"))]})


def inputs(suite, compilers, clang):
    examples = [f for f in (ROOT / "examples").rglob("*") if f.is_file()]
    scripts = [Path(__file__).resolve(), *(ROOT / f"scripts/{name}.py" for name in SUITES[suite])]
    cpus = sorted(os.sched_getaffinity(0))
    cpu = next(s.split(":", 1)[1].strip() for s in Path("/proc/cpuinfo").read_text().splitlines()
               if s.startswith("model name"))
    return dict(sdk={k: info(exe) for k, exe in compilers.items()},
                source_sha256=fingerprint(examples), source_files=len(examples),
                scripts_sha256=fingerprint(scripts), body=json.loads((ROOT/"toolchain/seed.json").read_bytes())["body"],
                platform=platform.platform(), python=platform.python_version(), cpu=cpu, affinity=cpus,
                clang=subprocess.check_output([clang, "--version"], text=True).splitlines()[0],
                clang_sha256=sha(Path(clang).read_bytes()))


def timed(work, exe, *args, output=None):
    # Keep /usr/bin/time's report separate from compiler diagnostics.
    log = work / "rss"
    start = perf_counter_ns()
    proc = subprocess.run(["/usr/bin/time", "-f", "%M", "-o", log, exe, *args],
                          cwd=work, stdout=output or subprocess.PIPE, stderr=subprocess.PIPE, timeout=180)
    elapsed = perf_counter_ns() - start
    if proc.returncode or proc.stdout or proc.stderr:
        raise RuntimeError(f"{exe} {args} failed: {proc.stderr[:400]!r} {proc.stdout!r}")
    return dict(ms=round(elapsed / 1e6, 3), peak_kib=int(log.read_text()))


def compiler_trial(exe, work):
    # Both SDKs compile the same compiler source, including the 2.4 checker.
    shutil.copytree(ROOT / "examples", work / "examples")
    src = "examples/gorac.gr"
    new = work / "gorac"
    lib = Path("internal/llvm")
    (work / lib).mkdir(parents=True)
    for filename in (*RUNTIME, "host.o"):
        shutil.copyfile(exe.parent / lib / filename, work / lib / filename)
    row = {"check": timed(work, exe, "check", src), "warn": timed(work, exe, "check", "--warn-types", src)}
    with (work / "first.ll").open("wb") as out:
        row["emit"] = timed(work, exe, "emit", src, output=out)
    row["build"] = timed(work, exe, "build", src, "-o", new)
    with (work / "second.ll").open("wb") as out:
        row["replay"] = timed(work, new, "emit", src, output=out)
    ir = (work / "first.ll").read_bytes()
    prefix = b"".join((work / lib / f).read_bytes() for f in RUNTIME)
    if not ir.startswith(prefix) or ir != (work / "second.ll").read_bytes():
        raise RuntimeError("self-hosted compiler changed the generated IR")
    body = sha(ir[len(prefix):])
    if body != json.loads((ROOT / "toolchain/seed.json").read_bytes())["body"]:
        raise RuntimeError("compiler body disagrees with the pinned seed")
    return dict(row, body=body, ir=sha(ir), binary=sha(new.read_bytes()))


def arrays_trial(exe, work, typed):
    import bench_arrays as arrays
    calls = 65536
    (work / "main.gr").write_text(arrays.MAIN)
    (work / "calls").write_bytes(b"x" * calls)
    cases = {}
    for kind, pair in arrays.VALUES.items():
        binary = arrays.build(exe, work, kind if typed else "plain")
        for size in arrays.SIZES:
            raw = json.dumps(pair * (size // 2), separators=(",", ":")).encode()
            (work / "input.json").write_bytes(raw)
            cases[f"{kind}_{size}"] = arrays.run(binary, size, pair, calls)
    return dict(calls=calls, cases=cases)


def trial(suite, exe, work, variant, turn):
    if suite == "compiler":
        return compiler_trial(exe, work)
    if suite == "editor":
        from check_lsp_search import check_search
        from check_lsp_session import check_session
        search = check_search(exe, work / "search", os.environ, files=320, repeats=20, examples=True)
        edits = check_session(exe, work / "edits", os.environ, edits=1000)
        return dict(search=search, edits=edits)
    if suite == "workspace":
        from bench_workspace import trial24, trial_apps
        from check_deep_workspace import check_deep
        for name in ("batch", "apps"):
            (work / name).mkdir()
        return dict(batch=trial24(exe, work / "batch"), apps=trial_apps(exe, work / "apps"),
                    deep=check_deep(exe, work / "deep", os.environ, depth=8, jobs=4, measure=True))
    if suite == "arrays":
        return arrays_trial(exe, work, variant == "typed")
    if suite == "scores":
        from bench_scores import trial24
        return trial24(exe, work, strict=variant == "strict", turn=turn)
    if suite == "http":
        from bench_soak import trial
        return trial(exe, work)
    raise ValueError(suite)


def order(suite, turn):
    # Four rounds balance pairwise order even with an extra 2.4 variant.
    pair = ["baseline", "candidate"]
    if turn % 4 >= 2 and suite in ("scores", "arrays"):
        pair.reverse()
    if suite == "scores":
        pair.append("strict")
    if suite == "arrays":
        pair.append("typed")
    return pair[::-1] if turn % 2 else pair


def validate(suite, rounds):
    for i, rows in enumerate(rounds):
        if list(rows) != order(suite, i):
            raise ValueError("wrong variant order")
    if suite == "workspace":
        for case in ("batch", "apps"):
            def signature(result):
                data = result[case]
                return data["sources"], {key: rec["output"] for key, rec in data["rows"].items()}
            reference = signature(rounds[0]["baseline"])
            if any(signature(row) != reference for rows in rounds for row in rows.values()):
                raise ValueError(f"workspace source or output mismatch: {case}")
    if suite == "compiler":
        for variant in ("baseline", "candidate"):
            for key in ("binary", "ir"):
                if len({rows[variant][key] for rows in rounds}) != 1:
                    raise ValueError(f"inconsistent compiler {key} for {variant}")


def benchmark(suite, compilers, clang, count):
    before = inputs(suite, compilers, clang)
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    history = []
    for i in range(count):
        rows = {}
        for variant in order(suite, i):
            print(f"{suite} {i+1}/{count} {variant}", file=sys.stderr, flush=True)
            exe = compilers.get(variant, compilers["candidate"])
            with tempfile.TemporaryDirectory() as tmp:
                rows[variant] = trial(suite, exe, Path(tmp).resolve(), variant, i)
        history.append(rows)
        validate(suite, history)
    if before != inputs(suite, compilers, clang):
        raise RuntimeError("SDK, examples, tools or environment changed during measurement")
    return dict(suite=suite, started_utc=started, inputs=before, rounds=history)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--rounds", type=int, default=4)
    parser.add_argument("--suite", choices=list(SUITES), nargs="+", default=list(SUITES))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not sys.platform.startswith("linux") or not Path("/usr/bin/time").is_file() or args.rounds < 1:
        parser.error("requires Linux procfs, GNU time and a positive round count")
    compilers = {k: getattr(args, k).resolve() for k in ("baseline", "candidate")}
    if compilers["baseline"].samefile(compilers["candidate"]):
        parser.error("expected two distinct compiler installations")
    clang = shutil.which(os.environ.get("CLANG") or "clang")
    if not clang:
        parser.error("clang not found")
    os.environ["CLANG"] = clang
    args.out.mkdir(parents=True, exist_ok=True)
    for suite in args.suite:
        report = benchmark(suite, compilers, clang, args.rounds)
        (args.out / f"{suite}.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
