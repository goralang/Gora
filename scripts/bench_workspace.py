"""Compare workspace wall time, actual output and LCOV with a serial gorac."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import tempfile
import time


def library(value):
    return f"""pub value(x) => {{
    if x < 0 {{ ret 0 }}
    ret x + {value}
}}
""".encode()


def fixture(root, count, cases):
    names = [f"unit{i}" for i in range(count)]
    for name in names:
        member = root / name
        (member / "src").mkdir(parents=True)
        (member / "tests").mkdir()
        (member / "gora.toml").write_bytes(f'[package]\nname="{name}"\nversion="0.1.0"\n'.encode())
        (member / "gora.lock").write_bytes(b'{"dependencies":{},"format":1,"packages":{}}\n')
        (member / "src/lib.gr").write_bytes(library(1))
        (member / "src/idle.gr").write_bytes(b"pub idle()=>0\n")
        header = f'import m "pkg/{name}"\n'
        (member / "src/main.gr").write_bytes((header + 'main()=>{print(m.value(10))}\n').encode())
        tests = "".join(f"test_{i}()=>m.value({i})>{i} && m.value(-1)==0\n" for i in range(cases))
        (member / "tests/all_test.gr").write_bytes((header + tests).encode())
    (root / "gora.work").write_text(json.dumps(dict(format=1, members=names)), encoding="utf-8")
    return names


def trial(root, exe, members, cases, jobs, cache):
    env = dict(os.environ, GORA_CACHE_DIR=str(cache))
    rows = {}
    for command in ("check", "build", "test", "cover"):
        args = ["test", "--cover-all", "--coverprofile", "result.info"] if command == "cover" else [command]
        if jobs:
            args += ["--jobs", str(jobs), "--stats"]
        for phase in ("cold", "warm", "edit"):
            changed = phase == "edit"
            (root / members[-1] / "src/lib.gr").write_bytes(library(2 if changed else 1))
            profile = root / "result.info"
            profile.unlink(missing_ok=True)
            start = time.perf_counter()
            proc = subprocess.run([exe, "work", *args], cwd=root, env=env, capture_output=True, timeout=300)
            ms = round(1000 * (time.perf_counter() - start), 2)
            if proc.returncode:
                raise RuntimeError(f"{exe} {args} {proc.stderr[:800]!r} {proc.stdout[-300:]!r}")
            stats = json.loads(proc.stderr) if jobs else {}
            expected = {"cold": 0, "warm": len(members), "edit": len(members)-1}[phase]
            if jobs and stats != dict(hits=expected, misses=len(members)-expected, jobs=min(jobs, len(members))):
                raise RuntimeError(f"{command} {phase}: unexpected counters {stats}")
            if command in ("test", "cover") and proc.stdout.count(b"PASS ") != cases * len(members):
                raise RuntimeError("a case was skipped")
            digest = hashlib.sha256(proc.stdout.replace(b"\r\n", b"\n"))
            if command == "cover":
                digest.update(profile.read_bytes())
            if command == "build":
                binary = "program.exe" if os.name == "nt" else "program"
                for member in members:
                    result = subprocess.check_output([root / member / binary], cwd=root / member, timeout=15)
                    if result.strip() != (b"12" if changed and member == members[-1] else b"11"):
                        raise RuntimeError("wrong incremental executable")
                    digest.update(result)
            rows[command + "_" + phase] = dict(ms=ms, output=digest.hexdigest(), **stats)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gorac", type=Path)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--members", type=int, default=16)
    parser.add_argument("--cases", type=int, default=8)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if not (1 <= args.members <= 64 and args.rounds > 0 and args.cases > 0 and 1 <= args.jobs <= 32):
        parser.error("need 1..64 members, 1..32 jobs, positive rounds and cases")
    versions = {"candidate": (args.gorac.resolve(), args.jobs)}
    if args.baseline:
        versions["baseline"] = (args.baseline.resolve(), 0)
    history = {name: [] for name in versions}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        names = fixture(root, args.members, args.cases)
        for i in range(args.rounds):
            for name in list(versions)[::1 if i % 2 else -1]:
                exe, jobs = versions[name]
                row = trial(root, exe, names, args.cases, jobs, root / f"cache{i}-{name}")
                history[name].append(row)
                print(i + 1, name, [r["ms"] for r in row.values()], flush=True)
    for case in history["candidate"][0]:
        if len({r[case]["output"] for trials in history.values() for r in trials}) != 1:
            raise RuntimeError(f"output divergence in {case}")
        print(case, {k: statistics.median(t[case]["ms"] for t in v) for k, v in history.items()})
    if args.out:
        args.out.write_text(json.dumps(history, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
