"""Switch a linked workspace from Gora 2.4 to 2.5 and back using one build cache."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

from bench_workspace import fixture


def verify(previous, current, root):
    env = dict(os.environ, GORA_CACHE_DIR=str(root / "cache"))
    members = fixture(root, 3, 4)
    links = {"unit0": {"dep": "unit1"}, "unit1": {"dep": "unit2"}}
    (root / "gora.work").write_text(json.dumps(dict(format=1, members=members, links=links)), encoding="utf-8")
    for member in members[:2]:
        (root / member / "src/lib.gr").write_bytes(b'import d "pkg/dep"\npub value(x) => {\n'
                                                   b'    if x < 0 { ret 0 }\n    ret d.value(x) + 1\n}\n')
    original = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
    profiles = root / "coverage.info"
    commands = {"check": ["check"], "build": ["build"], "test": ["test"],
                "cover": ["test", "--cover-all", "--coverprofile", profiles.name]}
    baseline, programs = {}, {}
    binary = "program.exe" if os.name == "nt" else "program"

    def run(tool, *args, cwd=root):
        proc = subprocess.run([tool, *args], cwd=cwd, env=env, capture_output=True, timeout=180)
        if proc.returncode:
            raise RuntimeError(f"{tool.name} {args}: {proc.stderr[:500]!r}")
        return proc.stdout, proc.stderr

    def same(label, result):
        if result != baseline.setdefault(label, result):
            raise RuntimeError(f"output changed for {label}")

    for name, tool in (("before", previous), ("upgrade", current), ("rollback", previous)):
        print(name, run(tool, "version")[0].decode().strip(), flush=True)
        for args in (("verify", "--strict"), ("install", "--locked", "--offline")):
            same(args, run(tool, "work", *args))
        for phase in ("first", "warm", "uncached"):
            extra = ["--no-cache"] if phase == "uncached" else []
            hits = {}
            for label, args in commands.items():
                if label == "cover":
                    profiles.unlink(missing_ok=True)
                out, err = run(tool, "work", *args, "--stats", "--jobs", "2", *extra)
                stats = json.loads(err)
                hits[label] = stats["hits"]
                if (stats["jobs"] != 2 or stats["hits"] + stats["misses"] != 3
                        or (phase == "warm" and stats["hits"] != 3)
                        or (phase == "uncached" and stats["hits"])):
                    raise RuntimeError(f"{name} {label} {phase}: {stats}")
                same(label, out)
                if label in ("test", "cover") and out.count(b"PASS ") != 12:
                    raise RuntimeError("expected 12 passing cases")
                if label == "cover":
                    same("lcov", profiles.read_bytes())
                if label == "build":
                    artifacts = []
                    for i, member in enumerate(members):
                        target = root / member / binary
                        if run(target, cwd=target.parent)[0].strip() != str(13 - i).encode():
                            raise RuntimeError(f"stale binary in {member}")
                        artifacts.append(hashlib.sha256(target.read_bytes()).hexdigest())
                    if artifacts != programs.setdefault(name, artifacts):
                        raise RuntimeError(f"{name} binary changed across repeats")
            print(phase, "hits", hits, flush=True)
        if name == "upgrade":
            doc = json.loads(run(tool, "work", "test", "--list", "--json")[0])
            if len(doc["tests"]) != 12 or doc["errors"]:
                raise RuntimeError(doc)
            doc = json.loads(run(tool, "work", "test", "--exact", "test_1", "--json", "--cover-all")[0])
            if [r["member"] for r in doc["tests"]] != members or doc["summary"]["passed"] != 3:
                raise RuntimeError(doc)
        if not all(path.read_bytes() == value for path, value in original.items()):
            raise RuntimeError(f"{name} modified a workspace input")
    if programs["before"] != programs["rollback"]:
        raise RuntimeError("rollback did not restore original binaries")
    print(len(original), "unchanged inputs, all 3 original binaries restored, LCOV SHA-256",
          hashlib.sha256(baseline["lcov"]).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("current", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        verify(args.previous.resolve(), args.current.resolve(), Path(folder).resolve())
