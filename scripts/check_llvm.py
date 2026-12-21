"""Compile and run LLVM IR emitted by the seed and both Stage 3 compilers."""

import argparse
import hashlib
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile

from check_native import RUNTIME_ERROR, expect

SUFFIX = ".exe" if os.name == "nt" else ""

FLAG = "--backend=llvm"
SOURCE = Path(__file__).resolve().parent / "testdata/llvm/main.gr"
EMPTY = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "TEMP", "TMP") if k in os.environ}
EMPTY["PATH"] = ""
EXPECTED = b"""[7 14 55] [99] 155 76 3 14
0 4 -2 -1 0
true false true true true
3
5
8
15 8
-9223372036854775808 9223372036854775807
"""


def emit(work, compiler, source, root=None):
    options = [FLAG]
    if root is not None and os.name == "nt":
        options.append("--target=windows")
    expect(work, compiler, *options, "check", source, env=EMPTY)
    cmd = [compiler, *options, "emit", source]
    if root is not None:
        cmd.append(root)
    result = subprocess.run(cmd, cwd=work, capture_output=True, timeout=60, env=EMPTY)
    if result.returncode or result.stderr or b"define i32 @main()" not in result.stdout:
        raise SystemExit(f"LLVM emit failed: {cmd}: {result.stderr[:500]!r}")
    return result.stdout


def verify_arch(binary):
    # ARM runners may also execute x86_64 programs under emulation.
    arm = platform.machine().lower() in ("arm64", "aarch64")
    data = binary.read_bytes()
    if os.name == "nt":
        offset = int.from_bytes(data[60:64], "little") + 4
        actual = int.from_bytes(data[offset:offset + 2], "little")
        expected = 0xAA64 if arm else 0x8664
    elif platform.system() == "Darwin":
        actual = int.from_bytes(data[4:8], "little")
        expected = 0x0100000C if arm else 0x01000007
    else:
        actual = int.from_bytes(data[18:20], "little")
        expected = 183 if arm else 62
    if actual != expected:
        raise SystemExit(f"unexpected LLVM target {actual:#x} on {platform.machine()}")


def check_llvm(seed, root=None, stages=()):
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
        src = work / "probe.gr"
        for body in ("print(9223372036854775807+1)", "print(-9223372036854775808-1)",
                     "print(4611686018427387904*2)", "print(1/0)", "print(1%0)",
                     "print(-9223372036854775808 / -1)", "print([2][-1])", "exit(256)",
                     "print(f(127))", "print(id(true)+1)"):
            src.write_text("id(x)=>x f(n)=>{if n==0 {ret 1} ret f(n-1)} main()=>{" + body + "}", encoding="ascii")
            expect(work, seed, FLAG, "run", src, code=1, error=RUNTIME_ERROR, env=env)
        src.write_text('main()=>{print("not supported")}', encoding="ascii")
        for compiler in [seed, *stages]:
            for lang in ("en", "zh"):
                p = subprocess.run([compiler, FLAG, "--lang=" + lang, "check", src], cwd=work,
                                   capture_output=True, timeout=30, env=EMPTY)
                if p.returncode != 1 or p.stdout or b"[E089]" not in p.stderr or b":1:16" not in p.stderr:
                    raise SystemExit(f"{compiler} LLVM diagnostic: {p.stderr!r}")
        print(f"Verified LLVM on {platform.system()}/{platform.machine()}: seed and {len(stages)} rebuilt compilers, "
              f"10 runtime failures, bilingual diagnostics, SHA-256 {hashlib.sha256(code).hexdigest()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gorac", type=Path)
    check_llvm(parser.parse_args().gorac.resolve())
