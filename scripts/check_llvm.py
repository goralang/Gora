"""Compile and run LLVM IR emitted by the seed and rebuilt Stage 3 compilers."""

import argparse
import hashlib
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tempfile

from diagnostics import FAILURES as failures, PREFIX as prefix
from check_http import check_service, service_source
from runtime_cases import EMPTY, EXPECTED, VALUE_OUTPUT, SOURCE, VALUES, verify_arch, RUNTIME_ERROR, expect

SUFFIX = ".exe" if os.name == "nt" else ""

FLAG = "--backend=llvm"
EXAMPLES = {
    "words": "中😀 7\nempty 0\n",
    "fields": "你好 2 false\nGora 4 false\n",
    "diagnostics": "abc 11 14\nempty 缺少单词 11 11\n",
    "dict": "2 4 Token,Span\ntrue false true\n",
    "tree": "Token text span\n",
}


def llvm_options(root):
    options = [FLAG]
    if root is not None and os.name == "nt":
        options.append("--target=windows")
    if root is not None and platform.system() == "Darwin":
        options.append("--target=darwin")
    return options


def emit(work, compiler, source, root=None):
    options = llvm_options(root)
    expect(work, compiler, *options, "check", source, env=EMPTY)
    cmd = [compiler, *options, "emit", source]
    if root is not None:
        cmd.append(root)
    result = subprocess.run(cmd, cwd=work, capture_output=True, timeout=60, env=EMPTY)
    if result.returncode or result.stderr or b"define i32 @gora_main()" not in result.stdout:
        raise SystemExit(f"LLVM emit failed: {cmd}: {result.stderr[:500]!r}")
    return result.stdout


def check_values(work, clang, target, seed, root, stages, sanitize):
    exe = work / ("values" + SUFFIX)
    src = work / "values.ll"
    examples = (root or SOURCE.parents[3]) / "examples"
    cases = [(VALUES, VALUE_OUTPUT)]
    cases.extend((examples / (name + ".gr"), output.encode()) for name, output in EXAMPLES.items())
    digest = hashlib.sha256()
    for source, expected in cases:
        previous = None
        for i, compiler in enumerate((seed, *stages)):
            code = emit(work, compiler, source, root if i else None)
            if i == 0:
                digest.update(code)
            elif previous is not None and previous != code:
                raise SystemExit(f"Stage 3 LLVM mismatch: {source}")
            if i:
                previous = code
            src.write_bytes(code)
            flags = ["-O0" if i == 1 else "-O2"]
            if sanitize:
                # Clang does not add the per-function attribute to .ll inputs.
                code = re.sub(rb"^(define .*?) \{$", rb"\1 sanitize_address {", code, flags=re.M)
                src.write_bytes(code)
                flags.append("-fsanitize=address")
            subprocess.run([clang, *target, *flags, "-Wno-override-module", src, "-o", exe],
                           cwd=work, check=True, timeout=120)
            verify_arch(exe)
            expect(work, exe, output=expected, env=dict(EMPTY, ASAN_OPTIONS="detect_leaks=1"))
    print(f"Verified LLVM values: {len(cases)} programs x {1+len(stages)} compilers, SHA-256 {digest.hexdigest()}")


def check_llvm(seed, root=None, stages=(), sanitize=False):
    clang = shutil.which(os.environ.get("CLANG") or "clang")
    if not clang:
        raise SystemExit("Set CLANG to a Clang executable with LLVM IR support")
    target = []
    if os.name == "nt":
        arch = "aarch64" if platform.machine().lower() in ("arm64", "aarch64") else "x86_64"
        target = [f"--target={arch}-pc-windows-msvc"]
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        if not stages:
            for backend in ("go", "native"):
                expect(work, seed, "--backend=" + backend, "run", SOURCE, code=23, output=EXPECTED, env=os.environ)
        code = emit(work, seed, SOURCE)
        if code != emit(work, seed, SOURCE):
            raise SystemExit("nondeterministic LLVM IR")
        if not all(op in code for op in (b"phi i64", b"call {i64,i1} @llvm.smul.", b"icmp sle i64")):
            raise SystemExit("missing LLVM operations")
        exe = work / ("program" + SUFFIX)
        env = dict(os.environ, CLANG=clang)
        expect(work, seed, FLAG, "build", SOURCE, "-o", exe, env=env)
        verify_arch(exe)
        expect(work, exe, code=23, output=EXPECTED, env=EMPTY)
        # Run outside the compiler's source tree. No other compiler may
        # satisfy a missing runtime file during self-hosted IR emission.
        previous = None
        for stage in stages:
            program = emit(work, stage, SOURCE, root)
            if previous is not None and previous != program:
                raise SystemExit("Go and native Stage 3 emitted different LLVM IR")
            previous = program
            (work / "stage.ll").write_bytes(program)
            subprocess.run([clang, *target, "-O2", "-Wno-override-module", "stage.ll", "-o", exe],
                           cwd=work, check=True, timeout=120)
            verify_arch(exe)
            expect(work, exe, code=23, output=EXPECTED, env=EMPTY)
        check_values(work, clang, target, seed, root, stages, sanitize)
        src = work / "probe.gr"
        (work / "other.gr").write_text("pub type Box {x:int} pub box(n)=>Box(n)", encoding="ascii")
        for body in failures:
            src.write_text(prefix + "main()=>{" + body + "}", encoding="utf-8")
            expect(work, seed, FLAG, "run", src, code=1, error=RUNTIME_ERROR, env=env)
        source, port = service_source(work)
        service = emit(work, seed, source)
        if sanitize:
            service = re.sub(rb"^(define .*?) \{$", rb"\1 sanitize_address {", service, flags=re.M)
        (work / "service.ll").write_bytes(service)
        flags = ["-fsanitize=address"] if sanitize else []
        subprocess.run([clang, *target, *flags, "-Wno-override-module", "-O1", "service.ll", "-o", exe],
                       cwd=work, check=True, timeout=120)
        shutil.rmtree(work / "public")
        source.unlink()
        check_service(exe, port, EMPTY)
        src.write_text('app 80{GET "/" => {ret 200 {id: missing}}}', encoding="ascii")
        for compiler in [seed, *stages]:
            for lang in ("en", "zh"):
                p = subprocess.run([compiler, FLAG, "--lang=" + lang, "check", src], cwd=work,
                                   capture_output=True, timeout=30, env=EMPTY)
                if p.returncode != 1 or p.stdout or b"[E011]" not in p.stderr or b":1:33" not in p.stderr:
                    raise SystemExit(f"{compiler} LLVM diagnostic: {p.stderr!r}")
        print(f"Verified LLVM on {platform.system()}/{platform.machine()}: seed and {len(stages)} rebuilt compilers, "
              f"{len(failures)} runtime failures, bilingual diagnostics, SHA-256 {hashlib.sha256(code).hexdigest()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gorac", type=Path)
    parser.add_argument("--sanitize", action="store_true", help="instrument LLVM values with AddressSanitizer")
    args = parser.parse_args()
    check_llvm(args.gorac.resolve(), sanitize=args.sanitize)
