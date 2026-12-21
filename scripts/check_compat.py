"""Run the fixed v1 core corpus against a standalone gorac."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

CORE = Path(__file__).resolve().parent / "testdata/v1"
IMPORT = 'import m "lib.gr"\nmain()=>{}'

# | marks the first diagnostic, including a position just past the last byte.
ERRORS = [
    ("E001", 'main()=>{let =1\r\n\tprint("中😀") |@}'),
    ("E002", 'main()=>{print(|"abc'),
    ("E003", 'main()=>{print("中😀")|'),
    ("E004", 'main()=>{let x=|01}'),
    ("E012", 'f(x,|x)=>x main()=>{}'),
    ("E076", '|pub f(x)=>x'),
    ("E078", 'import m |"missing.gr" main()=>{}'),
    ("E087", 'import m |"std/missing" main()=>{}'),
    ("E011", 'main()=>{print(|missing) print(other)}'),
    ("E013", 'main()=>{let x=1 |x=2}'),
    ("E015", 'app 80{GET "/"=>{ret 200 {x:1|/0}}}'),
    ("E034", 'import t "std/text" app 80{GET "/"=>{ret 200 {x:t.|byte_slice("中",0,1)}}}'),
    ("E071", 'type T{x:int} main()=>{let a=T(|"x")}'),
    ("E075", 'f():result[int,string]=>ok(|"x") main()=>{print(f())}'),
    ("E009", 'app 80{GET "/"=>{}GET |"/"=>{}}'),
    ("E076", IMPORT, '|main()=>{}'),
    ("E003", IMPORT, 'pub f()=>{\r\n\tret "中😀"|'),
    ("E011", IMPORT, 'pub f()=>{\n\tret |missing\n}'),
    ("E079", IMPORT, 'import self |"lib.gr"'),
]


def prepare_error(work, code, entry, library=None):
    sources = {"main.gr": entry}
    if library is not None:
        sources["lib.gr"] = library
    for name, source in sources.items():
        (work / name).write_bytes(source.replace("|", "").encode())
    name, = [name for name, source in sources.items() if "|" in source]
    before, _ = sources[name].split("|")
    line = before.count("\n") + 1
    column = len(before.rsplit("\n", 1)[-1]) + 1
    expected = f"[{code}] {name}:{line}:{column} ".encode()
    return expected, len(before.encode())


def check_error(gorac, work, *case):
    expected, offset = prepare_error(work, *case)
    for lang in ("en", "zh"):
        result = subprocess.run([gorac, "--lang=" + lang, "check", "main.gr"], cwd=work,
                                capture_output=True, timeout=15)
        if result.returncode != 1 or result.stdout or not result.stderr.startswith(expected):
            raise SystemExit(f"{case!r} ({lang}) expected {expected!r} at byte {offset}, "
                             f"got {result}")


def check_program(program, work, offline):
    result = subprocess.run([program, "中😀", ""], cwd=work, env=dict(offline, PATH=""),
                            capture_output=True, timeout=15)
    expected = "7 6\n中😀 7\n中😀 A😀 b,a true true\n😀 😀 2 7 中|😀\ndone".encode()
    if (result.returncode, result.stdout, result.stderr) != (7, expected, b"empty"):
        raise SystemExit(f"v1 core output mismatch: {result}")
    result = subprocess.run([program, "中"], cwd=work, env=dict(offline, PATH=""),
                            capture_output=True, timeout=15)
    if result.returncode != 1 or result.stdout or not result.stderr:
        raise SystemExit(f"v1 invalid byte boundary: {result}")


def check_compat(gorac):
    gorac = gorac.resolve()
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for i, case in enumerate(ERRORS):
            folder = work / str(i)
            folder.mkdir()
            check_error(gorac, folder, *case)

        shutil.copytree(CORE, work / "src")
        program = work / ("core.exe" if os.name == "nt" else "core")
        offline = dict(os.environ, GOPROXY="off", GOWORK="off", GOTOOLCHAIN="local")
        for args in (["check", "src/main.gr"], ["build", "src/main.gr", "-o", program]):
            result = subprocess.run([gorac, *args], cwd=work, env=offline, capture_output=True, timeout=180)
            if result.returncode or result.stdout or result.stderr:
                raise SystemExit(f"v1 core compilation failed: {result}")
        check_program(program, work, offline)
    print(f"Verified v1 core and {len(ERRORS)} diagnostics in English and Chinese")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gorac", type=Path)
    check_compat(parser.parse_args().gorac)
