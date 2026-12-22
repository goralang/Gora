"""Maintainer harness for offline rebuilds. Never included in the SDK."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BOOT = ROOT / "bootstrap"
LIB = ROOT / "internal/llvm"
SUFFIX = ".exe" if os.name == "nt" else ""


def sha(data):
    return hashlib.sha256(data).hexdigest()


def target():
    cpu = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}
    return platform.system().lower() + "/" + cpu[platform.machine().lower()]


def verify():
    info = json.loads((BOOT / "manifest.json").read_bytes())
    if info["target"] != target() or not re.fullmatch(r"[0-9a-f]{40}", info["revision"]) or not re.fullmatch(
            r"v[0-9a-z.+-]+", info["version"]):
        raise SystemExit("invalid version, revision or host target")
    for name, digest in info["files"].items():
        path = ROOT / name
        if not path.resolve().is_relative_to(ROOT) or sha(path.read_bytes()) != digest:
            raise SystemExit(f"checksum mismatch: {name}")
    pin = json.loads((BOOT / "seed.json").read_bytes())
    seed = (BOOT / "seed.ll").read_bytes()
    platform_ir = {"linux": "posix"}.get(platform.system().lower(), platform.system().lower())
    prefix = b"".join((LIB / (name + ".ll")).read_bytes() for name in ("runtime", "values", platform_ir))
    if not seed.startswith(prefix):
        raise SystemExit("wrong LLVM runtime")
    body = seed[len(prefix):]
    if len(body) != pin["size"] or sha(body) != pin["body"]:
        raise SystemExit("wrong LLVM seed body")
    return info, seed, body


def rebuild(work, evidence):
    info, expected, body = verify()
    system, cpu = target().split("/")
    clang = shutil.which(os.getenv("CLANG") or "clang")
    if not clang:
        raise SystemExit("Clang missing. Set CLANG to its executable path.")
    flags, link = [], []
    if system == "windows":
        arch = "aarch64" if cpu == "arm64" else "x86_64"
        flags = [f"--target={arch}-pc-windows-msvc", "-D_CRT_SECURE_NO_WARNINGS"]
        link = ["-Wl,/STACK:16777216", "-Wl,/Brepro"]
    info["clang"] = subprocess.check_output([clang, "--version"]).decode().splitlines()[0]
    info["platform"] = platform.platform()
    info["commands"] = []
    info["body"] = sha(body)
    info["ir"], info["bin"] = {}, {}

    def run(*args, stdout=None):
        info["commands"].append(list(map(str, args)))
        subprocess.run(args, check=True, cwd=work, stdout=stdout, timeout=300)

    # Keep the installed compiler untouched until the replay matches. The
    # temporary installation also isolates the host object and the sources.
    for name in info["files"]:
        path = work / name
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, path)
    lib = work / "internal/llvm"
    host = lib / "host.o"
    run(clang, *flags, "-std=c11", "-O1", "-c", work / "bootstrap/host.c", "-o", host)
    source = work / "examples/gorac.gr"
    compiler = work / ("stage0" + SUFFIX)
    run(clang, *flags, "-Wno-override-module", "-O1", *link, work / "bootstrap/seed.ll", host, "-o", compiler)
    for stage in ("L1", "L2", "L3", "replay"):
        ir = evidence / (stage + ".ll")
        with ir.open("wb") as out:
            run(compiler, "emit", source, stdout=out)
        data = ir.read_bytes()
        info["ir"][stage] = sha(data)
        # A source checkout can develop a new compiler using the previous
        # verified seed. Published builds also require equality with Stage 0.
        if "-dev+" in info["version"] and stage in ("L1", "L2"):
            expected = data
        if data != expected:
            raise SystemExit(f"{stage} IR mismatch: {sha(data)} != {sha(expected)}")
        if stage == "replay":
            break
        binary = work / (stage + SUFFIX)
        if stage == "L1" and data == (work / "bootstrap/seed.ll").read_bytes():
            run(compiler, "bootstrap")
            os.replace(work / ("gorac" + SUFFIX), binary)
        else:
            run(compiler, "build", source, "-o", binary)
        code = binary.read_bytes()
        if b"\xff Go buildinf:" in code or b"runtime.goexit" in code:
            raise SystemExit("unexpected Go runtime")
        info["bin"][stage] = sha(code)
        compiler = binary
    banner = f'gorac {info["version"]} ({info["revision"]}, LLVM, {target()})'
    if subprocess.check_output([compiler, "version"], cwd=work).decode().strip() != banner:
        raise SystemExit("version metadata mismatch")
    (evidence / "manifest.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    os.replace(host, LIB / "host.o")
    os.replace(compiler, ROOT / ("gorac" + SUFFIX))
    print(banner, "L2=L3=replay", sha(expected), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--evidence", type=Path)
    args = parser.parse_args()
    ROOT = args.root.resolve()
    BOOT, LIB = ROOT / "bootstrap", ROOT / "internal/llvm"
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        evidence = args.evidence.resolve() if args.evidence else Path(tmp)
        evidence.mkdir(exist_ok=True, parents=True)
        rebuild(Path(tmp), evidence)
