#!/usr/bin/env python3
"""Rebuild the Gora compiler through Stage 3 and test its output."""

import argparse
import difflib
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from cli_cases import cli_cases
from diagnostics import EXTRA
from example_files import example_files
from check_limits import check_limits, diagnose
from check_frontend import check_frontend
from check_gorafmt import check_gorafmt
from check_source import check_source
from check_symbols import check_symbols
from runtime_cases import check_files
from check_compat import CORE, ERRORS, check_program, prepare_error

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "scripts/testdata/bootstrap"
SUFFIX = ".exe" if os.name == "nt" else ""
OFFLINE = dict(os.environ, CGO_ENABLED="0", GOTOOLCHAIN="local", GOWORK="off", GOPROXY="off")
ISOLATED = dict(OFFLINE, PATH="")
BUILD = ["go", "build", "-trimpath", "-buildvcs=false", "-o"]


def go(args, work):
    subprocess.run(args, cwd=work, env=OFFLINE, check=True, timeout=180)


def compile_source(compiler, source, dest, root, seed=False):
    args = [compiler, "emit", source]
    if not seed:
        args.append(root)
    result = subprocess.run(args, cwd=dest.parent, env=ISOLATED, capture_output=True, timeout=90)
    if result.returncode or result.stderr or not result.stdout:
        raise SystemExit(f"{args} failed ({result.returncode}): {result.stderr!r}")
    dest.write_bytes(result.stdout)


def verify(compiler, work, root, reference=None):
    for i, case in enumerate(ERRORS + EXTRA):
        folder = work / str(i)
        folder.mkdir()
        prefix, offset = prepare_error(folder, *case)
        if reference:
            diagnose(reference, folder, root, prefix, offset, seed=True)
        diagnose(compiler, folder, root, prefix, offset)
    for args in (["--lang=fr", "check", "main.gr"], ["emit", "main.gr"], ["check", "main.txt"]):
        result = subprocess.run([compiler, *args], cwd=work, env=ISOLATED, capture_output=True, timeout=15)
        if result.returncode != 2 or result.stdout or not result.stderr.startswith(b"usage:"):
            raise SystemExit(f"unexpected usage result: {result}")
    result = subprocess.run([compiler, "check", root / "examples/gorac.gr"], cwd=work, env=ISOLATED,
                            timeout=90, capture_output=True)
    if result.returncode or result.stdout or result.stderr:
        raise SystemExit(f"self-check failed: {result}")
    source = work / "core.go"
    program = work / ("core" + SUFFIX)
    compile_source(compiler, CORE / "main.gr", source, root)
    go([*BUILD, program, source], work)
    check_program(program, work, OFFLINE)
    compile_source(compiler, root / "examples/requests.gr", work / "requests.go", root)
    shutil.copyfile(FIXTURES / "routes_test.go", work / "routes_test.go")
    go(["go", "test", "-count=1", "requests.go", "routes_test.go"], work)
    print(f"{compiler.name}: verified CLI, HTTP and {len(ERRORS) + len(EXTRA)} bilingual diagnostics")


def check_service(seed, compiler, root, work, name, source):
    folder = work / name
    folder.mkdir()
    shutil.copyfile(FIXTURES / "service_test.go", folder / "service_test.go")
    for exe, label in [(seed, "reference"), (compiler, "generated")]:
        dest = folder / f"{label}.go"
        compile_source(exe, source, dest, root, seed=exe == seed)
        if label == "generated" and name == "fold":
            if dest.read_bytes().count(b"_,_=io.WriteString(w,") != 2:
                raise SystemExit("static responses were not precomputed")
    if name == "asset":
        shutil.rmtree(source.parent / "assets")
    outputs = []
    for label in ("reference", "generated"):
        subprocess.run(["go", "test", "-count=1", "-timeout=45s", label + ".go", "service_test.go"],
                       cwd=folder, env=dict(OFFLINE, GORA_CASE=name), check=True, timeout=180)
        responses = folder / "responses.json"
        outputs.append(responses.read_bytes())
        responses.unlink()
    if outputs[0] != outputs[1]:
        raise SystemExit(f"{name}: generated HTTP headers, status or body differ")


def check_examples(seed, compiler, root, work):
    check_files(compiler, work / "private", root)
    entries, sources = example_files()
    probes = {"channels", "expressions", "functions", "main", "results", "site", "text"}
    cli = {}
    for entry in entries:
        name = "-".join(entry.relative_to("examples").with_suffix("").parts)
        if name in probes:
            check_service(seed, compiler, root, work, name, root / entry)
        elif name not in {"gorac", "requests"}:  # Already compiled above.
            dest = work / (name + ".go")
            compile_source(compiler, root / entry, dest, root)
            program = work / (name + SUFFIX)
            go([*BUILD, program, dest], work)
            cli[name] = program
    check_service(seed, compiler, root, work, "fold", FIXTURES / "fold/main.gr")
    fixture = work / "binary"
    (fixture / "assets/sub").mkdir(parents=True)
    (fixture / "assets/sub/file.bin").write_bytes(b"\x00\xff\x01")
    (fixture / "assets/.secret").write_bytes(b"private")
    source = fixture / "main.gr"
    source.write_bytes(b'app 80{static "/data"=>"assets"}')
    check_service(seed, compiler, root, work, "asset", source)
    check_cli_examples(cli, root, work, seed, entries, sources)
    print(f"Stage 3 verified all {len(entries)} examples, static evaluation and binary assets")


def check_cli_examples(cli, root, work, seed, entries, sources):
    check_symbols(cli.pop("symbols-main"), root / "examples/positions/model.gr")
    check_source(cli.pop("source"))
    check_frontend(cli.pop("frontend"), root, entries, sources)
    check_gorafmt(seed, cli.pop("gorafmt-main"), root, sources)
    cli_cases(cli, root, work, ISOLATED)


class SourceMismatch(Exception):
    """A compiler did not reproduce the expected Go source."""


def require_same(expected, actual, report):
    a, b = expected.read_bytes(), actual.read_bytes()
    if a != b:
        diff = difflib.unified_diff(a.decode(errors="replace").splitlines(True),
                                    b.decode(errors="replace").splitlines(True),
                                    fromfile=str(expected), tofile=str(actual))
        report.write_text("".join(diff), encoding="utf-8")
        raise SourceMismatch(f"{expected} and {actual} differ, see {report}")
    report.write_bytes(b"")


def rebuild(work, seed, root):
    compiler = seed
    stages = []
    for i in (1, 2, 3):
        folder = work / str(i)
        folder.mkdir()
        source = folder / f"G{i}.go"
        compile_source(compiler, root / "examples/gorac.gr", source, root, seed=i == 1)
        data = source.read_bytes()
        print(f"G{i}: {len(data)} bytes, SHA-256 {hashlib.sha256(data).hexdigest()}", flush=True)
        if i == 3:
            require_same(work / "2/G2.go", source, work / "G2-G3.diff")
        compiler = folder / (f"stage{i}" + SUFFIX)
        go([*BUILD, compiler, source], folder)
        stages.append(compiler)
    # Have the last compiler reproduce its own input without invoking Stage 0.
    compile_source(compiler, root / "examples/gorac.gr", work / "replay.go", root)
    require_same(source, work / "replay.go", work / "G3-replay.diff")
    return stages


def bootstrap(work, seed, root=ROOT, extensive=False):
    go(["go", "version"], ROOT)
    if seed is None:
        seed = work / ("stage0" + SUFFIX)
        go([*BUILD, seed, "./cmd/gorac"], ROOT)
    subprocess.run([seed, "version"], cwd=work, env=ISOLATED, check=True, timeout=15)
    stages = rebuild(work, seed, root)
    for stage in stages:
        verify(stage, stage.parent, root, seed if stage == stages[0] else None)
    check_limits(work / "limits", root, seed, stages, extensive)
    check_examples(seed, stages[-1], root, work)
    return hashlib.sha256((work / "2/G2.go").read_bytes()).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage0", type=Path, help="trusted Go-based gorac (default: build from checkout)")
    parser.add_argument("--out", type=Path, help="new directory in which to keep sources and binaries")
    parser.add_argument("--extensive", action="store_true", help="also test large file and directory limits")
    args = parser.parse_args()
    seed = args.stage0.resolve() if args.stage0 else None
    if args.out:
        args.out = args.out.resolve()
    os.chdir(ROOT)
    if args.out:
        if args.out.exists():
            parser.error("--out requires a new directory")
        args.out.mkdir(parents=True)
        bootstrap(args.out.resolve(), seed, extensive=args.extensive)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            bootstrap(Path(tmp).resolve(), seed, extensive=args.extensive)
