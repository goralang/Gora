"""Change a transitive library without changing its size or mtime, then compare a fresh build."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

from bench_workspace import fixture, library


def peak_sample(pid):
    """Sample summed RSS in KiB, counting shared pages in each resident process."""
    todo, seen, total = [pid], set(), 0
    while todo:
        pid = todo.pop()
        if pid in seen:
            continue
        seen.add(pid)
        proc = Path("/proc") / str(pid)
        try:
            todo.extend(map(int, (proc / "task" / str(pid) / "children").read_text().split()))
            total += int((proc / "statm").read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE") // 1024
        except (OSError, IndexError, ValueError):
            pass  # A short-lived worker can exit between reads.
    return total


def check_deep(exe, root, env, depth=4, jobs=2, measure=False):
    root.mkdir()
    names = fixture(root, depth + 2, 1)
    # unit0 -> ... -> leaf, another consumer of the leaf, and an unrelated member.
    chain, shared, idle = names[:-2], names[-2], names[-1]
    links = {name: {"dep": nxt} for name, nxt in zip(chain, chain[1:])}
    links[shared] = {"dep": chain[-1]}
    (root / "gora.work").write_text(json.dumps(dict(format=1, members=names, links=links)), encoding="utf-8")
    for name in links:
        (root / name / "src/lib.gr").write_bytes(b'import d "pkg/dep"\npub value(x)=>d.value(x)+1\n')
    config = dict(env, GORA_CACHE_DIR=str(root / "receipts"))
    binary = "program.exe" if os.name == "nt" else "program"
    leaf = root / chain[-1] / "src/lib.gr"
    rows = {}

    def run(cmd, phase, hits):
        args = [exe, "work", cmd, "--jobs", str(jobs), "--stats"]
        if phase == "clean":
            args.append("--no-cache")
        stop = threading.Event()
        peak = 0

        def sample():
            nonlocal peak
            while not stop.is_set():
                peak = max(peak, peak_sample(proc.pid))
                stop.wait(.001)

        start = time.perf_counter()
        with subprocess.Popen(args, cwd=root, env=config, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
            sampler = None
            if measure and sys.platform == "linux":
                sampler = threading.Thread(target=sample)
                sampler.start()
            try:
                out, err = proc.communicate(timeout=180)
                ms = round((time.perf_counter() - start) * 1000, 2)
            except subprocess.TimeoutExpired:
                proc.kill()
                raise
            finally:
                stop.set()
                if sampler:
                    sampler.join()
        if proc.returncode or out.count(b"member: ") != len(names):
            raise SystemExit(f"{cmd} {phase}: {out[:300]!r} {err[:500]!r}")
        stats = json.loads(err)
        if stats != dict(jobs=jobs, hits=hits, misses=len(names) - hits):
            raise SystemExit(f"{cmd} {phase}: expected {hits} hits, got {stats}")
        rows[cmd + "_" + phase] = dict(ms=ms, peak_kib=peak or None, **stats)
        return out

    def outputs(delta, middle):
        results = {}
        for name in names:
            cwd = root / name
            out = subprocess.check_output([cwd / binary], cwd=cwd, env=config, timeout=20).strip()
            expected = 11 if name == idle else 10 + delta + (1 if name == shared else depth - 1 - chain.index(name))
            if middle and name in chain[:depth // 2 + 1]:
                expected += 1
            if out != str(expected).encode():
                raise SystemExit(f"stale program for {name}: {out!r} instead of {expected}")
            results[name] = hashlib.sha256((cwd / binary).read_bytes()).hexdigest()
        return results

    for phase, hits in [("cold", 0), ("warm", len(names)), ("leaf", 1), ("repeat", len(names)),
                        ("middle", len(names) - depth // 2 - 1), ("clean", 0)]:
        if phase in ("leaf", "middle"):
            target = leaf if phase == "leaf" else root / chain[depth // 2] / "src/lib.gr"
            stamp = target.stat()
            target.write_bytes(library(2) if phase == "leaf" else target.read_bytes().replace(b"+1", b"+2"))
            os.utime(target, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
            if target.stat().st_size != stamp.st_size:
                raise SystemExit("edit changed file size")
        if phase == "clean":
            for name in names:
                (root / name / binary).unlink()
        check = run("check", phase, hits)
        if phase in ("warm", "leaf", "repeat", "middle"):
            # Mark the published outputs without changing their bytes. Verify
            # exactly which members were replaced, independent of --stats.
            for name in names:
                os.utime(root / name / binary, (1000000000, 1000000000))
        build = run("build", phase, hits)
        if phase in ("warm", "leaf", "repeat", "middle"):
            changed = [name for name in names if (root / name / binary).stat().st_mtime != 1000000000]
            expected = {"leaf": chain + [shared], "middle": chain[:depth // 2 + 1]}.get(phase, [])
            if changed != expected:
                raise SystemExit(f"{phase}: replaced {changed}, expected {expected}")
        hashes = outputs(1 if phase in ("cold", "warm") else 2, phase in ("middle", "clean"))
        if phase == "middle":
            incremental = (check, build, hashes)
        if phase == "clean":
            if incremental[:2] != (check, build):
                raise SystemExit("clean and incremental diagnostics or output differ")
            # PE timestamps and Mach-O signatures depend on the linker and clock.
            if sys.platform == "linux" and incremental[2] != hashes:
                raise SystemExit("clean and incremental binaries differ")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gorac", type=Path)
    parser.add_argument("--depth", type=int, default=8)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--rounds", type=int, default=1)
    args = parser.parse_args()
    if not (3 <= args.depth <= 30 and 1 <= args.jobs <= min(32, args.depth + 2) and args.rounds >= 1):
        parser.error("need depth 3..30, jobs 1..members, positive rounds")
    results = []
    for _ in range(args.rounds):
        with tempfile.TemporaryDirectory() as tmp:
            results.append(check_deep(args.gorac.resolve(), Path(tmp).resolve() / "deep",
                                      os.environ, args.depth, args.jobs, True))
    print(json.dumps(results, indent=2))
