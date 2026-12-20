#!/usr/bin/env python3
"""Build and verify standalone gorac archives. Does not publish anything."""

import argparse
import gzip
import hashlib
import io
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
TARGETS = [(system, arch) for system in ("linux", "darwin", "windows")
           for arch in ("amd64", "arm64")]
FILES = ["LICENSE", "NOTICE", "README.md", "CHANGELOG.md", "ROADMAP.md", "CONTRIBUTING.md"]


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def pack(folder, stem, exe, binary, windows):
    files = {exe: binary.read_bytes()}
    for name in FILES:
        files[name] = Path(name).read_bytes()
    for item in sorted([*Path("examples").glob("*.gr"), *Path("docs").rglob("*.md")]):
        files[item.as_posix()] = item.read_bytes()
    members = {f"{stem}/{name}": data for name, data in files.items()}
    if windows:
        path = folder / (stem + ".zip")
        with zipfile.ZipFile(path, "w") as archive:
            for name, data in members.items():
                info = zipfile.ZipInfo(name)
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
        with zipfile.ZipFile(path) as archive:
            for name, data in members.items():
                if archive.read(name) != data:
                    raise SystemExit(f"archive mismatch: {name}")
    else:
        path = folder / (stem + ".tar.gz")
        with path.open("wb") as raw, gzip.GzipFile(
            fileobj=raw, filename="", mode="wb", mtime=0, compresslevel=6
        ) as gz, tarfile.open(fileobj=gz, mode="w") as archive:
            for name, data in members.items():
                info = tarfile.TarInfo(name)
                info.size = len(data)
                info.mode = 0o755 if name == f"{stem}/{exe}" else 0o644
                archive.addfile(info, io.BytesIO(data))
        with tarfile.open(path) as archive:
            for name, data in members.items():
                if archive.extractfile(name).read() != data:
                    raise SystemExit(f"archive mismatch: {name}")
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", help="exact release tag at HEAD, default is a dev build")
    args = parser.parse_args()
    os.chdir(ROOT)
    target = Path("cmd/gorac/VERSION").read_text().strip()
    if not re.fullmatch(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", target):
        parser.error("invalid cmd/gorac/VERSION")
    rev = output("git", "rev-parse", "HEAD")
    dirty = bool(output("git", "status", "--porcelain"))
    version = target + "-dev"
    if args.tag is not None:
        if args.tag != target or dirty:
            parser.error("release needs a clean checkout and a tag matching cmd/gorac/VERSION")
        if output("git", "rev-parse", f"refs/tags/{target}^{{commit}}") != rev:
            parser.error("release tag does not point to HEAD")
        version = target
    elif dirty:
        version += "-dirty"
    host = (output("go", "env", "GOHOSTOS"), output("go", "env", "GOHOSTARCH"))
    dest = ROOT / "dist" / version
    dest.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        stage = Path(temp)
        checksums = []
        for system, arch in TARGETS:
            windows = system == "windows"
            exe = "gorac.exe" if windows else "gorac"
            path = stage / exe
            stem = f"gorac_{version}_{system}_{arch}"
            print(stem, flush=True)
            env = dict(os.environ, GOOS=system, GOARCH=arch, CGO_ENABLED="0",
                       GOAMD64="v1", GOARM64="v8.0")
            subprocess.run([
                "go", "build", "-trimpath", "-buildvcs=false",
                "-ldflags", f"-s -w -X main.version={version} -X main.revision={rev}",
                "-o", str(path), "./cmd/gorac",
            ], env=env, check=True)
            metadata = output("go", "version", "-m", str(path))
            for flag in (f"GOOS={system}", f"GOARCH={arch}", "CGO_ENABLED=0"):
                if flag not in metadata:
                    raise SystemExit(f"missing {flag} in {stem}")
            if (system, arch) == host:
                reported = output(str(path), "version")
                if not reported.startswith(f"gorac {version} ({rev[:12]},"):
                    raise SystemExit(f"unexpected version: {reported}")
                subprocess.run([path, "fmt", "--check", *sorted(Path("examples").glob("*.gr"))],
                               check=True)
                subprocess.run([path, "check", "examples/main.gr"], check=True)
            archive = pack(stage, stem, exe, path, windows)
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            checksums.append(f"{digest}  {archive.name}\n")
        dest.mkdir(exist_ok=True)
        for line in checksums:
            name = line.split("  ")[1].strip()
            (stage / name).replace(dest / name)
        manifest = stage / "SHA256SUMS"
        manifest.write_bytes("".join(checksums).encode("ascii"))
        manifest.replace(dest / manifest.name)
    print(dest)


if __name__ == "__main__":
    main()
