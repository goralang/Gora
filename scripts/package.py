#!/usr/bin/env python3
"""Build and verify standalone gorac archives. Does not publish anything."""

import argparse
import gzip
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import tarfile
import tempfile
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]
TARGETS = [(system, arch) for system in ("linux", "darwin", "windows")
           for arch in ("amd64", "arm64")]
FILES = ["examples/assets/site.css", "LICENSE", "NOTICE", "README.md", "CHANGELOG.md", "ROADMAP.md", "CONTRIBUTING.md"]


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


def check_ping(server, root, port):
    # Use a direct connection so proxy settings cannot redirect the probe.
    proc = subprocess.Popen([server], cwd=root)
    try:
        deadline = time.monotonic() + 15
        while True:
            if proc.poll() is not None:
                raise SystemExit(f"server exited before /ping: {proc.returncode}")
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
            try:
                conn.request("GET", "/ping")
                response = conn.getresponse()
                if response.status != 200 or json.loads(response.read()) != {"status": "ok"}:
                    raise SystemExit("unexpected /ping response")
                return
            except ConnectionRefusedError:
                if time.monotonic() >= deadline:
                    raise SystemExit("server did not start within 15 seconds")
                time.sleep(0.1)
            finally:
                conn.close()
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait()


def smoke(folder, version, rev, host):
    system, arch = host
    stem = f"gorac_{version}_{system}_{arch}"
    suffix = ".exe" if system == "windows" else ""
    archive = folder / (stem + (".zip" if suffix else ".tar.gz"))
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    if f"{digest}  {archive.name}" not in (folder / "SHA256SUMS").read_text().splitlines():
        raise SystemExit(f"checksum mismatch: {archive.name}")

    with tempfile.TemporaryDirectory() as temp:
        shutil.unpack_archive(archive, temp)
        root = Path(temp) / stem
        gorac = root / ("gorac" + suffix)

        def run(*args):
            subprocess.run([gorac, *args], cwd=root, check=True, timeout=180)

        reported = subprocess.check_output([gorac, "version"], cwd=root, text=True, timeout=15).strip()
        if not (reported.startswith(f"gorac {version} ({rev[:12]},")
                and reported.endswith(f", {system}/{arch})")):
            raise SystemExit(f"unexpected version: {reported}")
        examples = sorted(Path("examples").glob("*.gr"))
        if sorted((root / "examples").glob("*.gr")) != [root / f for f in examples]:
            raise SystemExit("archive example list differs from source")
        css = Path("examples/assets/site.css")
        if (root / css).read_bytes() != css.read_bytes():
            raise SystemExit("archive stylesheet differs from source")
        run("fmt", "--check", *examples)
        for example in examples:
            run("check", example)

        # Keep the distributed example intact and avoid depending on port 8080.
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        source = (root / "examples/main.gr").read_text(encoding="utf-8")
        if source.count("app 8080 {") != 1:
            raise SystemExit("unexpected main.gr port declaration")
        (root / "ping.gr").write_text(source.replace("app 8080 {", f"app {port} {{"), encoding="utf-8")
        server = root / ("server" + suffix)
        run("build", "ping.gr", "-o", server)
        check_ping(server, root, port)

        run("run", "examples/copy.gr", "--", "examples/text.gr", "copy.txt")
        if (root / "copy.txt").read_bytes() != (root / "examples/text.gr").read_bytes():
            raise SystemExit("archive copy example produced different bytes")
        print(f"Verified {reported}, {len(examples)} examples, /ping and copy")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", help="exact release tag at HEAD, default is a dev build")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--native", action="store_true", help="test only the host archive without saving it")
    mode.add_argument("--verify", type=Path, help="test the host archive from a trusted package directory")
    args = parser.parse_args()
    if args.verify:
        args.verify = args.verify.resolve()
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
    if args.verify:
        smoke(args.verify, version, rev, host)
        return
    if args.native and host not in TARGETS:
        parser.error(f"unsupported host: {host}")
    dest = ROOT / "dist" / version
    dest.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        stage = Path(temp)
        checksums = []
        for system, arch in ([host] if args.native else TARGETS):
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
            archive = pack(stage, stem, exe, path, windows)
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            checksums.append(f"{digest}  {archive.name}\n")
        manifest = stage / "SHA256SUMS"
        manifest.write_bytes("".join(checksums).encode("ascii"))
        if host in TARGETS:
            smoke(stage, version, rev, host)
        if args.native:
            return
        dest.mkdir(exist_ok=True)
        for line in checksums:
            name = line.split("  ")[1].strip()
            (stage / name).replace(dest / name)
        manifest.replace(dest / manifest.name)
    print(dest)


if __name__ == "__main__":
    main()
