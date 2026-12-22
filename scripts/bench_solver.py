"""Paired Git solver benchmark. Uses local upload-pack, no public network."""
import argparse
import hashlib
import itertools
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import tempfile
import time


def manifest(root, name, deps, version="0.1.0"):
    lines = ["[package]", f'name="{name}"', f'version="{version}"', "[dependencies]"]
    lines.extend(f'{k}="../{k}@{v}"' for k, v in deps.items())
    (root / name / "gora.toml").write_bytes(("\n".join(lines) + "\n").encode())


def fixture(root, env, members, width):
    def release(name, version, deps):
        repo = root / name

        def git(*args):
            subprocess.run(["git", "-c", "core.autocrlf=false", *args], cwd=repo,
                           env=env, check=True, timeout=30)

        if not repo.exists():
            (repo / "src").mkdir(parents=True)
            git("init", "-q")
        manifest(root, name, deps, version)
        (repo / "src/lib.gr").write_bytes(f'pub v()=>"{name}-{version}"\n'.encode())
        git("add", "gora.toml", "src/lib.gr")
        git("commit", "-qs", "-m", version)
        git("tag", "v" + version)

    shared = {f"lib{i}": "latest" for i in range(6)}
    for key in shared:
        release(key, "1.0.0", {})
        release(key, "1.1.0", {})
    release("base", "1.0.0", {})
    release("base", "2.0.0", {})
    release("parent", "1.0.0", {"base": "^1.0.0"})
    release("parent", "1.1.0", {"base": "^2.0.0"})
    release("bound", "1.0.0", {"base": "^1.0.0"})
    noise = {f"noise{i}": "latest" for i in range(width)}
    for key in noise:
        for i in range(3):
            release(key, f"1.0.{i}", {})
    projects = [f"app{i}" for i in range(members)]
    for name in projects:
        (root / name).mkdir()
        manifest(root, name, shared)
    (root / "gora.work").write_text(json.dumps(dict(format=1, members=projects)), encoding="utf-8")
    return projects, shared, {"parent": "latest", **noise, "bound": "latest"}


def measure(exe, root, env, projects, stats):
    events = root / "events"
    pack = root / "pack"
    events.unlink(missing_ok=True)
    pack.unlink(missing_ok=True)
    config = dict(env, GIT_TRACE2_EVENT=str(events), GIT_TRACE_PACKFILE=str(pack))
    args = [exe, "work", "resolve", "--remote", "--allow-source", "./base"]
    if stats:
        args.append("--stats")
    start = time.perf_counter()
    proc = subprocess.run(args, cwd=root, env=config, capture_output=True, timeout=180)
    duration = time.perf_counter() - start
    if proc.returncode:
        raise RuntimeError(f"{exe}: {proc.returncode} {proc.stderr[:600]!r}")
    commands = [json.loads(line) for line in events.read_bytes().splitlines()]
    names = [e["name"] for e in commands if e["event"] == "cmd_name"]
    detail = {}
    if stats:
        detail = json.loads(proc.stderr)
        if (detail["fetches"], detail["catalogs"]) != (names.count("fetch"), names.count("ls-remote")):
            raise RuntimeError("solver counters disagree with Git trace")
    locks = [json.loads((root / name / "gora.lock").read_bytes()) for name in projects]
    digest = hashlib.sha256(json.dumps(locks, sort_keys=True).encode()).hexdigest()
    return dict(ms=round(duration * 1000, 2), fetches=names.count("fetch"),
                catalogs=names.count("ls-remote"), pack_bytes=pack.stat().st_size if pack.exists() else 0,
                digest=digest, **{k: v for k, v in detail.items() if k not in ("fetches", "catalogs")})


def trial(exe, root, env, projects, shared, diamond, stats):
    for name in projects:
        (root / name / "gora.lock").unlink(missing_ok=True)
        if (root / name / ".gora").exists():
            shutil.rmtree(root / name / ".gora")
        manifest(root, name, shared)

    def sample():
        return measure(exe, root, env, projects, stats)

    results = dict(cold=sample(), warm=sample())
    manifest(root, projects[-1], dict(shared, lib0="v1.0.0"))
    results["edit"] = sample()
    for name in projects:
        manifest(root, name, diamond if name == projects[0] else {})
    results["diamond"] = sample()
    results["repeat"] = sample()
    for name in projects:
        lock = json.loads((root / name / "gora.lock").read_bytes())
        if name == projects[0]:
            if lock["packages"]["../parent@latest"]["version"] != "v1.0.0":
                raise RuntimeError("incorrect parent selection")
        elif lock["packages"]:
            raise RuntimeError("unreachable packages retained")
    for a, b in (("cold", "warm"), ("diamond", "repeat")):
        if results[a]["digest"] != results[b]["digest"]:
            raise RuntimeError("unstable locks")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gorac", type=Path)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--members", type=int, default=48)
    parser.add_argument("--width", type=int, default=3)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if not (2 <= args.members <= 64 and 0 <= args.width <= 5 and args.rounds > 0):
        parser.error("require 2..64 members, 0..5 unrelated dependencies and positive rounds")
    env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0")
    for who in ["AUTHOR", "COMMITTER"]:
        for key, val in dict(NAME="Gora fixture", EMAIL="fixture@example.invalid",
                             DATE="2026-01-01T00:00:00Z").items():
            env[f"GIT_{who}_{key}"] = val
    variants = {"candidate": args.gorac.resolve()}
    if args.baseline:
        variants["baseline"] = args.baseline.resolve()
    rows = {name: [] for name in variants}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        setup = fixture(root, env, args.members, args.width)
        for i in range(args.rounds):
            for name in list(variants)[::1 if i % 2 else -1]:
                results = trial(variants[name], root, env, *setup, name == "candidate")
                rows[name].append(results)
                print(i + 1, name, {k: v["ms"] for k, v in results.items()}, flush=True)
    for case in rows["candidate"][0]:
        if len({row[case]["digest"] for row in itertools.chain(*rows.values())}) != 1:
            raise RuntimeError(f"lock divergence in {case}")
        for name, trials in rows.items():
            fields = {k: statistics.median(t[case][k] for t in trials)
                      for k in trials[0][case] if k != "digest"}
            print(case, name, fields)
    if args.out:
        args.out.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
