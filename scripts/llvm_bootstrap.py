"""Rebuild gorac.gr with LLVM alone after one seed emission."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile

from bootstrap import EXTRA, FIXTURES, check_cli_examples, check_files, require_same
from check_compat import CORE, ERRORS, check_program, prepare_error
from check_http import SERVICES, check_service, example_responses, free_port, running, service_entry, service_source
from check_limits import check_limits, diagnose
from check_llvm import EMPTY, SUFFIX, emit, llvm_options, verify_arch
from check_native import ROOT, expect
from example_files import example_files
from native_bootstrap import tools_probe


def digest(data):
    return hashlib.sha256(data).hexdigest()


def link(work, clang, name, code=None):
    source = work / (name + ".ll")
    if code is not None:
        source.write_bytes(code)
    binary = work / (name + SUFFIX)
    flags = ["-O1", "-Wno-override-module"]
    if os.name == "nt":
        arch = "aarch64" if platform.machine().lower() in ("arm64", "aarch64") else "x86_64"
        flags.extend(["--target=" + arch + "-pc-windows-msvc", "-Wl,/STACK:16777216"])
    subprocess.run([clang, *flags, source.name, "-o", binary.name], cwd=work, check=True, timeout=300)
    verify_arch(binary)
    data = binary.read_bytes()
    if b"\xff Go buildinf:" in data or b"runtime.morestack" in data:
        raise SystemExit(f"Go runtime in {binary}")
    return binary


def rebuild(work, seed, root):
    clang = shutil.which(os.environ.get("CLANG") or "clang")
    if not clang:
        raise SystemExit("LLVM bootstrap requires Clang")
    src = work / "src"
    shutil.copytree(root / "examples", src / "examples", ignore=shutil.ignore_patterns("*.go"))
    runtime = src / "internal/llvm"
    runtime.mkdir(parents=True)
    interface = {"Windows": "windows", "Darwin": "darwin"}.get(platform.system(), "posix")
    for name in ("runtime.ll", "values.ll", interface + ".ll"):
        shutil.copyfile(root / "internal/llvm" / name, runtime / name)
    entry = src / "examples/gorac.gr"
    manifest = {
        "platform": [platform.system(), platform.machine()],
        "clang": subprocess.check_output([clang, "--version"], text=True).splitlines()[0],
        "inputs": {f.relative_to(src).as_posix(): digest(f.read_bytes())
                   for f in sorted(src.rglob("*")) if f.is_file()},
        "seed": digest(seed.read_bytes()),
        "stages": {},
    }
    compiler = seed
    for name in ("L1", "L2", "L3", "replay"):
        code = emit(work, compiler, entry, None if name == "L1" else src)
        print(f"{name}.ll: {len(code)} bytes, SHA-256 {digest(code)}", flush=True)
        manifest["stages"][name] = {"ir": digest(code)}
        source = work / (name + ".ll")
        source.write_bytes(code)
        if name in ("L3", "replay"):
            require_same(work / "L2.ll", source, work / ("L2-" + name + ".diff"))
        if name != "replay":
            compiler = link(work, clang, name)
            manifest["stages"][name]["binary"] = digest(compiler.read_bytes())
        (work / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    # Hash the generated compiler body separately from the chosen system ABI.
    prelude = b"".join((runtime / name).read_bytes() for name in ("runtime.ll", "values.ll", interface + ".ll"))
    if not code.startswith(prelude):
        raise SystemExit("LLVM compiler does not contain the expected runtime")
    common = digest(code[len(prelude):])
    print("LLVM compiler body SHA-256", common, flush=True)
    manifest["compiler_body"] = common
    (work / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return compiler, src, clang, common


def check_tools(work, program, copy, symbols):
    root = work / "io-test"
    (root / "sub").mkdir(parents=True)
    (root / "private").write_bytes(b"secret")
    (root / "混合.txt").write_bytes(b"a\r\nb\nc\r")
    expected = (r"""empty
<script>let x="\u003c\u0026\"'/+";</script><style>p{color:ZgotmplZ}</style>
[{"a":[true,null],"z":7}]
�X�
error invalid JSON string
error invalid template
error expected a regular file
error expected a regular file
""" + "[a b c\r]\nnone\nerror data too large\n").encode()
    expect(root, program, env=EMPTY, output=expected)
    dest = root / "输出.txt"
    saved = "中\n\n😀\n".encode()
    if dest.read_bytes() != saved:
        raise SystemExit("LLVM line output mismatch")
    for data, tool, error in [(b"\xed\xa0\x80", copy, b"invalid UTF-8"),
                              (b"\n" * 65537, symbols, b"too many lines"),
                              (b"a" * ((16 << 20) + 1), copy, b"file too large")]:
        (root / "invalid").write_bytes(data)
        expect(root, tool, "invalid", dest, env=EMPTY, code=1, output=error + b"\n")
    if os.name != "nt":
        alias = root / "alias"
        alias.symlink_to(dest)
        expect(root, copy, "private", alias, env=EMPTY, code=1, output=b"expected a regular file\n")
        if not alias.is_symlink():
            raise SystemExit("LLVM replaced a symlink")
    if dest.read_bytes() != saved or list(root.glob(".gora-*")):
        raise SystemExit("LLVM failed write damaged the target or left temporary data")


def large_site(work, compiler, src, clang):
    # The combined module is larger than any one Gora text value.
    base = work / "large-site"
    (base / "public").mkdir(parents=True)
    data = bytes(range(256)) * 65536
    page = ("文".encode() + b'"') * (1 << 22)
    (base / "public/data.bin").write_bytes(data)
    (base / "page.html").write_bytes(page)
    port = free_port()
    entry = base / "main.gr"
    entry.write_text('view t=>file "page.html" app ' + str(port) +
                     '{static "/pub"=>"public" GET "/"=>{ret 200 view t}}', encoding="ascii")
    program = link(work, clang, "large", emit(work, compiler, entry, src))
    shutil.rmtree(base)
    with running(program, port, EMPTY):
        for path, content in [("/", page), ("/pub/data.bin", data)]:
            conn = HTTPConnection("127.0.0.1", port, timeout=30)
            try:
                conn.request("GET", path)
                reply = conn.getresponse()
                if reply.status != 200 or reply.read() != content:
                    raise SystemExit(f"LLVM large site mismatch for {path}")
            finally:
                conn.close()
    print("Verified standalone LLVM site with 16 MiB each of HTML and binary assets")


def llvm_bootstrap(work, seed, root=ROOT, extensive=False, references=()):
    compiler, src, clang, common = rebuild(work, seed, root)
    # The two transitional compilers are independent comparators only.
    for other in references:
        if emit(work, other, src / "examples/gorac.gr", src) != (work / "L2.ll").read_bytes():
            raise SystemExit(f"LLVM compiler IR mismatch: {other}")
    entries, sources = example_files()
    staging = work / "services"
    shutil.copytree(src / "examples", staging / "examples")
    targets, ports = {}, {}
    for entry in entries:
        name = "-".join(entry.relative_to("examples").with_suffix("").parts)
        if name in SERVICES:
            targets[name], ports[name] = service_entry(staging, name)
        elif name != "gorac":
            targets[name] = src / entry

    def build(name):
        return link(work, clang, "example-" + name, emit(work, compiler, targets[name], src))

    with ThreadPoolExecutor(max_workers=2) as pool:
        programs = dict(zip(targets, pool.map(build, targets)))
    # Both emitters must produce self-contained servers from the same
    # sources. Check status, MIME and every response byte after removal.
    # A separate port avoids re-binding a Windows socket in TIME_WAIT.
    reference = staging / "reference"
    shutil.copytree(src / "examples", reference / "examples")
    originals = {name: service_entry(reference, name) for name in ports}

    def build_reference(name):
        return link(work, clang, "seed-" + name, emit(work, seed, originals[name][0]))

    with ThreadPoolExecutor(max_workers=2) as pool:
        baseline = dict(zip(ports, pool.map(build_reference, ports)))
    source, port = service_source(staging)
    service = link(work, clang, "service", emit(work, compiler, source, src))
    shutil.rmtree(staging)
    check_service(service, port, EMPTY)
    for name, number in ports.items():
        expected = example_responses(name, baseline[name], originals[name][1], EMPTY)
        actual = example_responses(name, programs.pop(name), number, EMPTY)
        if expected != actual:
            raise SystemExit(f"LLVM service response mismatch: {name}")
    extra = ROOT / "scripts/testdata/llvm/tools.gr"
    check_tools(work, link(work, clang, "io-extra", emit(work, compiler, extra, src)),
                programs["copy"], programs["symbols-main"])
    check_cli_examples(programs, src, work, seed, entries, sources)
    print(f"LLVM Stage 3 verified all {len(entries)} examples including {len(ports)} standalone services")
    check_program(link(work, clang, "core", emit(work, compiler, CORE / "main.gr", src)), work, EMPTY)
    tools = ROOT / "scripts/testdata/native_tools.gr"
    tools_probe(link(work, clang, "tools", emit(work, compiler, tools, src)), work)
    expect(work, compiler, "check", FIXTURES / "fold/main.gr", env=EMPTY)
    check_files(compiler, work / "private", src, llvm_options(src))
    for i, case in enumerate(ERRORS + EXTRA):
        folder = work / str(i)
        folder.mkdir()
        prefix, offset = prepare_error(folder, *case)
        diagnose(compiler, folder, src, prefix, offset)
    check_limits(work / "limits", src, seed, [compiler], extensive)
    if extensive:
        large_site(work, compiler, src, clang)
    print(f"LLVM Stage 3 verified files, JSON, HTML, static evaluation and {len(ERRORS+EXTRA)} bilingual diagnostics")
    return compiler, common


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gorac", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--extensive", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        folder = (args.out or Path(tmp) / "llvm").resolve()
        folder.mkdir(parents=True)
        llvm_bootstrap(folder, args.gorac.resolve(), extensive=args.extensive)
