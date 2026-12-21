"""Rebuild the native compiler from packaged Gora and C++ sources."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from bootstrap import EXTRA, SUFFIX, check_cli_examples, check_files, require_same
from check_compat import CORE, ERRORS, check_program, prepare_error
from check_limits import check_limits, diagnose
from check_http import SERVICES, check_service, example_responses, service_entry, service_source
from example_files import example_files
from check_native import FLAG, ROOT, expect, toolchain

ISOLATED = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "TEMP", "TMP") if k in os.environ}
ISOLATED["PATH"] = ""


def native_program(compiler, entry, folder, root, env, name, seed=False):
    source = folder / (name + ".cpp")
    cmd = [compiler, FLAG, "emit", entry]
    if not seed:
        cmd.append(root)
    result = subprocess.run(cmd, env=ISOLATED, cwd=folder, capture_output=True, timeout=120)
    if result.returncode or result.stderr or not result.stdout:
        raise SystemExit(f"{cmd}: {result.returncode}, {result.stderr[:500]!r}")
    source.write_bytes(result.stdout)
    digest = hashlib.sha256(result.stdout).hexdigest()
    print(f"{name}: {len(result.stdout)} bytes, SHA-256 {digest}", flush=True)
    if name == "replay":
        return digest
    binary = folder / (name + SUFFIX)
    if os.name == "nt":
        flags = ["/nologo", "/EHsc", "/bigobj", "/std:c++17", "/utf-8", "/O1", source.name,
                 "/Fe" + binary.name, "/link", "/STACK:16777216"]
    else:
        flags = ["-std=c++17", "-O1", "-pthread", source.name, "-o", binary.name]
    subprocess.run([env["CXX"], *flags], check=True, env=env, cwd=folder, timeout=600)
    data = binary.read_bytes()
    if b"\xff Go buildinf:" in data or b"runtime.morestack" in data:
        raise SystemExit(f"unexpected Go runtime in {binary}")
    return binary


def tools_probe(program, work):
    folder = work / "tools-test"
    (folder / "assets/sub").mkdir(parents=True)
    (folder / "private").write_bytes(b"private")
    (folder / "assets/.secret").write_bytes(b"hidden")
    (folder / "assets/sub/x").write_bytes(b"\xff\0\1")
    (folder / "assets/b").write_bytes(b"A")
    prefix = ('{"empty":null,"rows":["a+b","😀"],"show":true,"title":"\\u003c中\\u0026\\"\'\\u003e",'
              '"url":"javascript:alert(1)"}\n😀\0x\nerror invalid JSON string\n'
              '<a href="#ZgotmplZ" title="&lt;中&amp;&#34;&#39;&gt;">a&#43;b:&lt;中&amp;&#34;&#39;&gt;'
              '😀:&lt;中&amp;&#34;&#39;&gt;</a>\n'
               '<a href="/?q=%3c%e4%b8%ad%26%22%27%3e">&lt;中&amp;&#34;&#39;&gt;</a>\nprivate\nerror expected a regular file\n').encode()
    expect(folder, program, env=ISOLATED, output=prefix + b"[[b QQ== 1] [sub/x /wAB 3]]\n")
    os.link(folder / "private", folder / "assets/leak")
    expect(folder, program, env=ISOLATED, output=prefix + b"error excluded: private\n")


def check_examples(compiler, seed, work, src, env):
    entries, sources = example_files()
    # Only change the ephemeral service ports in a separate source copy.
    staging = work / "services"
    shutil.copytree(src / "examples", staging / "examples")
    cli = {}
    targets = {}
    ports = {}
    for entry in entries:
        name = "-".join(entry.relative_to("examples").with_suffix("").parts)
        if name == "gorac":  # Already rebuilt through N3 and replayed.
            continue
        if name in SERVICES:
            targets[name], ports[name] = service_entry(staging, name)
        else:
            targets[name] = src / entry
        expect(work, compiler, FLAG, "check", targets[name], env=ISOLATED)

    def build(name):
        return native_program(compiler, targets[name], work, src, env, "example-" + name)

    with ThreadPoolExecutor(max_workers=2) as pool:
        programs = dict(zip(targets, pool.map(build, targets)))
    shutil.rmtree(staging)
    for name, program in programs.items():
        if name in SERVICES:
            example_responses(name, program, ports[name], ISOLATED)
        else:
            cli[name] = program
    check_cli_examples(cli, src, work, seed, entries, sources)
    print(f"Native Stage 3 verified all {len(entries)} examples including {len(ports)} standalone services")


def native_bootstrap(work, seed, root=ROOT, extensive=False):
    env = toolchain(work)
    # Give the compiler only .gr sources and the native runtime. In particular,
    # the Go backend and Go support files cannot satisfy a missing native input.
    src = work / "src"
    shutil.copytree(root / "examples", src / "examples", ignore=shutil.ignore_patterns("*.go"))
    shutil.copytree(root / "internal/native", src / "internal/native",
                    ignore=shutil.ignore_patterns("*.go"))
    entry = src / "examples/gorac.gr"
    compiler = seed
    for n in range(1, 4):
        compiler = native_program(compiler, entry, work, src, env, f"N{n}", n == 1)
        expect(work, compiler, FLAG, "check", entry, env=ISOLATED)
    digest = native_program(compiler, entry, work, src, env, "replay")
    require_same(work / "N2.cpp", work / "N3.cpp", work / "N2-N3.diff")
    require_same(work / "N3.cpp", work / "replay.cpp", work / "N3-replay.diff")
    check_program(native_program(compiler, CORE / "main.gr", work, src, env, "core"), work, ISOLATED)
    check_examples(compiler, seed, work, src, env)
    tools_probe(native_program(compiler, ROOT / "scripts/testdata/native_tools.gr", work, src, env, "io"), work)
    source, port = service_source(work)
    check_service(native_program(compiler, source, work, src, env, "http"), port, ISOLATED)
    check_files(compiler, work / "private", src, (FLAG,))
    for i, case in enumerate(ERRORS + EXTRA):
        folder = work / str(i)
        folder.mkdir()
        prefix, offset = prepare_error(folder, *case)
        diagnose(compiler, folder, src, prefix, offset, flags=(FLAG,))
    check_limits(work / "limits", src, seed, [compiler], extensive, flags=(FLAG,))
    print(f"Native Stage 3 verified core, symbols, files, JSON, HTML and {len(ERRORS+EXTRA)} bilingual diagnostics")
    return digest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gorac", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--extensive", action="store_true")
    options = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        work = (options.out or Path(tmp) / "native").resolve()
        work.mkdir(parents=True)
        native_bootstrap(work, options.gorac.resolve(), extensive=options.extensive)
