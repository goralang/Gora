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
import shutil
import socket
import subprocess
import tarfile
import tempfile
import time
import zipfile

from bootstrap import bootstrap
from check_compat import check_compat
from check_llvm import check_llvm, SUFFIX
from native_bootstrap import native_bootstrap
from llvm_bootstrap import llvm_bootstrap
from check_frontend import check_frontend
from check_gorafmt import check_gorafmt
from check_source import check_source
from check_symbols import check_symbols
from example_files import example_files
from version import build_version, target_version

ROOT = Path(__file__).resolve().parents[1]
TARGETS = [(system, arch) for system in ("linux", "darwin", "windows")
           for arch in ("amd64", "arm64")]
EXAMPLE_FILES = [
    "examples/assets/site.css",
    "examples/views/greeting.html",
    "examples/views/articles.html",
    "examples/views/article.html",
    "examples/views/layouts/base.html",
    "examples/views/components/nav.html",
    "examples/views/components/footer.html",
    "examples/views/components/card.html",
]
FILES = [*EXAMPLE_FILES, "LICENSE", "NOTICE", "README.md", "CHANGELOG.md", "ROADMAP.md",
         "internal/codegen/runtime.go.tmpl", "internal/codegen/tools.go.tmpl",
         "internal/codegen/static.go.tmpl", "internal/codegen/render.go.tmpl", "internal/codegen/cors.go.tmpl",
         *[f"internal/native/{name}.hpp" for name in ("values", "unicode", "text", "io", "files", "json", "escape", "html", "network", "input", "tasks", "static", "http")],
         "internal/llvm/runtime.ll", "internal/llvm/values.ll", "internal/llvm/posix.ll", "internal/llvm/darwin.ll", "internal/llvm/windows.ll",
         "internal/value/value.go", "internal/value/containers.go",
         "CONTRIBUTING.md", "CODE_OF_CONDUCT.md", "SUPPORT.md", "SECURITY.md"]


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def pack(folder, stem, exe, binary, windows):
    files = {exe: binary.read_bytes()}
    for name in FILES:
        files[name] = Path(name).read_bytes()
    _, sources = example_files()
    for item in sorted([*sources, *Path("docs").rglob("*.md")]):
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


def get(port, path, expected=200):
    # Use a direct connection so proxy settings cannot redirect the probe.
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        conn.request("GET", path)
        response = conn.getresponse()
        if response.status != expected:
            raise SystemExit(f"{path} returned {response.status}")
        return response.read()
    finally:
        conn.close()


def check_server(server, port, css=None):
    proc = subprocess.Popen([server], cwd=server.parent)
    try:
        deadline = time.monotonic() + 15
        ping = "/ping" if css is None else "/api/ping"
        while True:
            if proc.poll() is not None:
                raise SystemExit(f"server exited before {ping}: {proc.returncode}")
            try:
                if json.loads(get(port, ping)) != {"status": "ok"}:
                    raise SystemExit(f"unexpected {ping} response")
                break
            except ConnectionRefusedError:
                if time.monotonic() >= deadline:
                    raise SystemExit("server did not start within 15 seconds")
                time.sleep(0.1)
        if css is not None:
            home = get(port, "/")
            if home != get(port, "/hello/Gora") or b"/assets/site.css" not in home:
                raise SystemExit("home and greeting do not share the same page")
            if b"&lt;b&gt;&amp;" not in get(port, "/hello/%3Cb%3E%26"):
                raise SystemExit("greeting did not escape the supplied name")
            articles = get(port, "/articles")
            if not all(link in articles for link in (b'/articles/layouts', b'/articles/components')):
                raise SystemExit("article cards missing")
            detail = get(port, "/articles/layouts")
            if b'<ul class="tags">' not in detail or b"<li>HTML</li>" not in detail:
                raise SystemExit("article tag list missing")
            for page in (home, articles, detail, get(port, "/articles/missing", 404)):
                if not all(page.count(part) == 1 for part in (b"<nav ", b"<footer>", b"/assets/site.css")):
                    raise SystemExit("shared layout is missing or repeated")
            if get(port, "/assets/site.css") != css:
                raise SystemExit("standalone server returned a different stylesheet")
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait()


def smoke(folder, version, rev, host, rebuild):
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
        check_compat(gorac)
        examples, sources = example_files()
        if sorted((root / "examples").rglob("*.gr")) != [root / f for f in sources]:
            raise SystemExit("archive example list differs from source")
        css = Path("examples/assets/site.css")
        for item in [*EXAMPLE_FILES, *(name for name in FILES if name.startswith("internal/")), *sources]:
            if (root / item).read_bytes() != Path(item).read_bytes():
                raise SystemExit(f"archive file differs from source: {item}")
        run("fmt", "--check", *sources)
        for example in examples:
            run("check", example)

        # Build beside the packaged sources, then run outside the unpacked tree.
        deploy = Path(temp) / "deploy"
        deploy.mkdir()
        for name, expected in [("modules", "42\n"), ("words", "中😀 7\nempty 0\n")]:
            output = subprocess.check_output(
                [gorac, "run", root / f"examples/{name}.gr"], cwd=deploy, encoding="utf-8", timeout=180,
            )
            if output != expected:
                raise SystemExit(f"unexpected {name} output: {output!r}")
        if rebuild:
            work = deploy / "bootstrap"
            work.mkdir()
            digest = bootstrap(work, gorac, root)
            native = deploy / "native"
            native.mkdir()
            native_digest = native_bootstrap(native, gorac, root)
            llvm = deploy / "llvm"
            llvm.mkdir()
            others = (work / "3" / ("stage3" + SUFFIX), native / ("N3" + SUFFIX))
            try:
                stage, body = llvm_bootstrap(llvm, gorac, root, references=others)
            finally:
                if os.environ.get("GITHUB_ACTIONS") == "true":
                    evidence = ROOT / "dist/llvm-evidence"
                    evidence.mkdir(parents=True)
                    for pattern in ("L?.ll", "replay.ll", "manifest.json", "*.diff"):
                        for file in llvm.glob(pattern):
                            shutil.copyfile(file, evidence / file.name)
            check_llvm(gorac, root, (*others, stage))
            if os.environ.get("GITHUB_OUTPUT"):
                with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as outputs:
                    print(f"g2={digest}", file=outputs)
                    print(f"n2={native_digest}", file=outputs)
                    print(f"llvm_body={body}", file=outputs)
        for name in ("main", "site"):
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            example = root / "examples" / (name + ".gr")
            source = example.read_text(encoding="utf-8")
            if source.count("app 8080 {") != 1:
                raise SystemExit(f"unexpected {name}.gr port declaration")
            probe = example.with_name("probe.gr")
            probe.write_text(source.replace("app 8080 {", f"app {port} {{"), encoding="utf-8")
            server = deploy / (name + suffix)
            subprocess.run([gorac, "build", probe, "-o", server], cwd=deploy, check=True, timeout=180)
            if name == "site":
                for item in EXAMPLE_FILES:
                    (root / item).unlink()
            check_server(server, port, css.read_bytes() if name == "site" else None)

        run("run", "examples/copy.gr", "--", "examples/text.gr", "copy.txt")
        if (root / "copy.txt").read_bytes() != (root / "examples/text.gr").read_bytes():
            raise SystemExit("archive copy example produced different bytes")

        # Build outside the archive without module downloads or a workspace.
        offline = dict(os.environ, GOPROXY="off", GOWORK="off", GOTOOLCHAIN="local")
        for entry in ("positions.gr", "positions/main.gr"):
            exe = deploy / ("positions" + suffix)
            subprocess.run([gorac, "build", root / "examples" / entry, "-o", exe],
                           cwd=deploy, env=offline, check=True, timeout=180)
            for text, code, expected in [
                ("// 中😀\nabc", 0, "word abc 11 14 2 1"),
                ("// 中😀\n  @", 1, "unexpected @ 13 14 2 3"),
                ("// 中😀\n", 1, "eof 11 11 2 1"),
            ]:
                (deploy / "input.txt").write_bytes(text.encode("utf-8"))
                result = subprocess.run([exe, "input.txt"], cwd=deploy, capture_output=True,
                                        encoding="utf-8", timeout=15)
                if result.returncode != code or result.stdout != expected + "\n" or result.stderr:
                    raise SystemExit(f"{entry} failed on {text!r}: {result}")
        source_tool = deploy / ("source" + suffix)
        subprocess.run([gorac, "build", root / "examples/source.gr", "-o", source_tool],
                       cwd=deploy, env=offline, check=True, timeout=180)
        check_source(source_tool)
        tokens = deploy / ("tokens" + suffix)
        scanner = root / "examples/gorafmt/lexer.gr"
        subprocess.run([gorac, "build", root / "examples/gorafmt/tokens.gr", "-o", tokens],
                       cwd=deploy, env=offline, check=True, timeout=180)
        restored = subprocess.run([tokens, "--restore", scanner], cwd=deploy, env=dict(offline, PATH=""),
                                  capture_output=True, check=True, timeout=30)
        if restored.stderr or restored.stdout != scanner.read_bytes():
            raise SystemExit("Gora lexer did not restore its own source")
        formatter = deploy / ("gorafmt" + suffix)
        subprocess.run([gorac, "build", root / "examples/gorafmt/main.gr", "-o", formatter],
                       cwd=deploy, env=offline, check=True, timeout=180)
        check_gorafmt(gorac, formatter, root, sources)
        frontend = deploy / ("frontend" + suffix)
        subprocess.run([gorac, "build", root / "examples/frontend.gr", "-o", frontend],
                       cwd=deploy, env=offline, check=True, timeout=180)
        check_frontend(frontend, root, examples, sources)
        compiler = deploy / ("gorac-gr" + suffix)
        subprocess.run([gorac, "build", root / "examples/gorac.gr", "-o", compiler],
                       cwd=deploy, env=offline, check=True, timeout=180)
        generated = subprocess.run([compiler, "emit", root / "examples/words.gr", root],
                                   cwd=deploy, env=dict(offline, PATH=""), capture_output=True, timeout=30)
        if generated.returncode or generated.stderr or not generated.stdout:
            raise SystemExit(f"packaged bootstrap compiler failed: {generated.stderr!r}")
        (deploy / "words.go").write_bytes(generated.stdout)
        words = subprocess.check_output(["go", "run", "words.go"], cwd=deploy, env=offline, timeout=180)
        if words != "中😀 7\nempty 0\n".encode():
            raise SystemExit(f"unexpected bootstrap program output: {words!r}")
        symbols = deploy / ("symbols" + suffix)
        subprocess.run([gorac, "build", root / "examples/symbols/main.gr", "-o", symbols],
                       cwd=deploy, env=offline, check=True, timeout=180)
        check_symbols(symbols, root / "examples/positions/model.gr")
        print(f"Verified {reported}, {len(examples)} examples, /ping, standalone site, copy, positions, source, tokens, gorafmt, frontend, bootstrap and symbols")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    channel = parser.add_mutually_exclusive_group()
    channel.add_argument("--tag", help="exact release tag at HEAD, default is a dev build")
    channel.add_argument("--rc", metavar="N", help="build release candidate N from a clean checkout")
    parser.add_argument("--bootstrap", action="store_true", help="rebuild three stages using packaged sources and compiler")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--print-version", action="store_true", help="validate and print the build version only")
    mode.add_argument("--native", action="store_true", help="test only the host archive without saving it")
    mode.add_argument("--verify", type=Path, help="test the host archive from a trusted package directory")
    args = parser.parse_args()
    if args.verify:
        args.verify = args.verify.resolve()
    os.chdir(ROOT)
    rev = output("git", "rev-parse", "HEAD")
    dirty = bool(output("git", "status", "--porcelain"))
    try:
        version = build_version(target_version(), rev, dirty, args.tag, args.rc)
    except ValueError as exc:
        parser.error(str(exc))
    if args.print_version:
        print(version)
        return
    host = (output("go", "env", "GOHOSTOS"), output("go", "env", "GOHOSTARCH"))
    if args.verify:
        smoke(args.verify, version, rev, host, args.bootstrap)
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
            smoke(stage, version, rev, host, args.bootstrap)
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
