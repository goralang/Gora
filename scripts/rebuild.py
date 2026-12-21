#!/usr/bin/env python3
"""Prove a clean bootstrap, reject a broken candidate and rebuild from the Go seed."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from bootstrap import BUILD, ROOT, SUFFIX, SourceMismatch, require_same


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(dest, working_tree):
    paths = ["go.mod", "cmd", "internal", "examples", "scripts"]
    revision = git("rev-parse", "HEAD").decode().strip()
    dirty = bool(git("status", "--porcelain", "--", *paths))
    if dirty and not working_tree:
        raise SystemExit("modified inputs: use a clean checkout or --working-tree for a local rehearsal")
    files = {}
    for name in git("ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", *paths).split(b"\0"):
        if not name:
            continue
        path = Path(os.fsdecode(name))
        src = ROOT / path
        if src.is_symlink() or not src.is_file():
            raise SystemExit(f"expected a regular source file: {path}")
        target = dest / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, target)
        files[path.as_posix()] = digest(target)
    return {"commit": revision, "dirty": dirty, "inputs": files}


def isolated(base):
    go = shutil.which("go")
    if not go:
        raise SystemExit("Go is required")
    env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "COMSPEC", "PATHEXT") if k in os.environ}
    for key in ("HOME", "GOCACHE", "GOPATH", "GOMODCACHE", "TMPDIR"):
        path = base / key
        path.mkdir()
        env[key] = str(path)
    env.update(PATH=str(Path(go).resolve().parent), GOENV="off", GOWORK="off", GOPROXY="off",
               GOTOOLCHAIN="local", GOSUMDB="off", CGO_ENABLED="0", PYTHONUTF8="1",
               TMP=env["TMPDIR"], TEMP=env["TMPDIR"], USERPROFILE=env["HOME"])
    return env


def run_pass(snapshot_dir, output, recovery):
    output.mkdir()
    with tempfile.TemporaryDirectory() as tmp, (output / "build.log").open("wb") as log:
        base = Path(tmp).resolve()
        src = base / "src"
        shutil.copytree(snapshot_dir, src)
        env = isolated(base)

        def run(*cmd):
            print("+", *cmd, flush=True)
            subprocess.run(cmd, cwd=src, env=env, stdout=log, stderr=subprocess.STDOUT,
                           timeout=1200, check=True)

        tool = subprocess.check_output(["go", "env", "-json", "GOOS", "GOARCH", "GOVERSION",
                                        "CGO_ENABLED", "GOPROXY", "GOTOOLCHAIN", "GOWORK"], cwd=src, env=env)
        (output / "toolchain.json").write_bytes(tool)
        seed = output / ("stage0" + SUFFIX)
        run(*BUILD, seed, "./cmd/gorac")
        if recovery:
            # Prove the retained release path works before running any self-hosted code.
            run(sys.executable, "-B", "scripts/check_compat.py", seed)
            run(seed, "check", "examples/site.gr")
            run(seed, "build", "examples/words.gr", "-o", base / ("words" + SUFFIX))
            result = subprocess.run([base / ("words" + SUFFIX)], cwd=base, env=dict(env, PATH=""),
                                    capture_output=True, check=True, timeout=30)
            if result.stdout != "中😀 7\nempty 0\n".encode() or result.stderr:
                raise SystemExit("Go fallback produced different CLI output")
        work = base / "bootstrap"
        try:
            run(sys.executable, "-B", "-u", "scripts/bootstrap.py", "--stage0", seed, "--out", work,
                *([] if recovery else ["--extensive"]))
        finally:
            # Preserve useful evidence even when a compiler, comparison or test failed.
            for pattern in ("[123]/G?.go", "[123]/stage*" + SUFFIX, "*.diff", "replay.go"):
                for path in work.glob(pattern):
                    if path.is_file():
                        shutil.copyfile(path, output / path.name)
                        shutil.copymode(path, output / path.name)
        print((output / "build.log").read_text(encoding="utf-8").strip().splitlines()[-1], flush=True)


def drill(out, working_tree):
    with tempfile.TemporaryDirectory() as tmp:
        inputs = Path(tmp) / "snapshot"
        data = snapshot(inputs, working_tree)
        data["build"] = BUILD
        data["status"] = "incomplete"
        manifest = out / "manifest.json"

        def save():
            manifest.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")

        save()
        first = out / "primary"
        run_pass(inputs, first, False)
        broken = out / "fault.go"
        broken.write_bytes((first / "G3.go").read_bytes() + b"// injected mismatch\n")
        try:
            require_same(first / "G2.go", broken, out / "fault.diff")
        except SourceMismatch:
            data["fault"] = "rejected"
            save()
            print("Injected mismatch rejected. Rebuilding the Go seed from source in a fresh workspace.", flush=True)
        else:
            raise SystemExit("corrupt candidate was accepted")
        second = out / "recovery"
        run_pass(inputs, second, True)
        for name in ("toolchain.json", "G1.go", "G2.go", "G3.go", "replay.go"):
            require_same(first / name, second / name, out / (name + ".diff"))
        data["outputs"] = {p.relative_to(out).as_posix(): digest(p) for d in (first, second)
                           for p in d.iterdir() if p.suffix == ".go" or p.name.startswith("stage")}
        data["status"] = "passed"
        save()
        print("Clean bootstrap and Go fallback verified. G2/G3/replay SHA-256", digest(first / "G2.go"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new directory for retained evidence")
    parser.add_argument("--working-tree", action="store_true", help="allow uncommitted inputs and record their hashes")
    args = parser.parse_args()
    output = args.out.resolve()
    if output.exists():
        parser.error("--out requires a new directory")
    output.mkdir(parents=True)
    drill(output, args.working_tree)
