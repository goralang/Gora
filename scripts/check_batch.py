"""Exercise the installed batch driver on real linked projects, without a network."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from bench_workspace import fixture, library


def check_batch(root, exe, env):
    root.mkdir()
    names = fixture(root, 4, 2)
    cache = root / "private cache"
    config = dict(env, GORA_CACHE_DIR=str(cache))

    def run(*args, code=0, stats=None, settings=config):
        proc = subprocess.run([exe, "work", *args, *(["--stats"] if stats else [])],
                              cwd=root, env=settings, capture_output=True, timeout=90)
        err = proc.stderr.replace(b"\r\n", b"\n")
        out = proc.stdout.replace(b"\r\n", b"\n")
        if proc.returncode != code:
            raise SystemExit(f"batch {args} returned {proc.returncode}: {err[:500]!r} {out[-300:]!r}")
        if stats:
            jobs, hits, misses = stats
            if not err or json.loads(err.splitlines()[-1]) != dict(jobs=jobs, hits=hits, misses=misses):
                raise SystemExit(f"batch {args} expected {stats}: {err[:500]!r}")
        if not code and (len(err.splitlines()) != int(bool(stats))):
            raise SystemExit(f"unexpected batch diagnostics: {err[:500]!r}")
        return out, err

    for bad in (["--jobs"], ["--jobs", "0"], ["--jobs", "33"], ["--jobs", "01"],
                ["--jobs", "1", "--jobs", "2"], ["--stats", "--stats"], ["--no-cache", "--no-cache"]):
        run("check", *bad, code=2)
    app, dep, _, last = [root / name for name in names]
    run("link", "unit0", "unit1", "--as", "calc")
    (app / "src/main.gr").write_bytes(b'import m "pkg/calc"\nmain()=>{print(m.value(10))}\n')
    test = app / "tests/all_test.gr"
    test.write_bytes(test.read_bytes().replace(b"pkg/unit0", b"pkg/calc") + b'''
test_probe()=>{
    read_file("probe") ? {
        ok(s)=>ret s=="yes" && len(args())==1
        err(reason)=>ret false
    }
}
''')
    probe = app / "probe"
    probe.write_bytes(b"yes")
    cover = ("test", "--cover-all", "--coverprofile", "batch.info")
    profile = root / "batch.info"
    for cmd in [("check",), ("build",), ("test",), cover]:
        serial = run(*cmd, "--jobs", "1", "--no-cache")[0]
        expected = profile.read_bytes() if cmd == cover else None
        cold = run(*cmd, "--jobs", "3", stats=(3, 0, 4))[0]
        warm = run("--jobs", "32", *cmd, stats=(4, 4, 0))[0]
        if serial != cold or serial != warm or serial.count(b"member: ") != 4:
            raise SystemExit(f"batch output/order changed: {cmd}")
        if expected and (profile.read_bytes() != expected or b"passed: 9 failed: 0" not in warm):
            raise SystemExit("parallel LCOV or case count changed")
    run("--package", "unit0", "check", "--jobs", "4", stats=(1, 1, 0))
    run("check", "--warn-types", "--jobs", "2", stats=(2, 0, 4))
    run("check", "--jobs", "2", settings=dict(config, GORA_CACHE_DIR="relative"), stats=(2, 0, 4))

    # A test must run even when its compiled binary and source have not changed.
    probe.write_bytes(b"no")
    failed = run(*cover, "--jobs", "2", code=1, stats=(2, 4, 0))[0]
    if b"passed: 8 failed: 1" not in failed or b"FAIL tests/all_test.gr test_probe" not in failed:
        raise SystemExit("cached test result concealed a failure")
    probe.write_bytes(b"yes")
    for artifact in cache.glob("*.bin"):
        artifact.write_bytes(b"corrupt")
    run(*cover, "--jobs", "3", stats=(3, 0, 4))
    run(*cover, "--jobs", "3", stats=(3, 4, 0))
    binary = app / ("program.exe" if os.name == "nt" else "program")
    binary.write_bytes(b"corrupt")
    run("build", "--jobs", "3", stats=(3, 3, 1))
    run("--package", "unit0", "build", code=1, settings=dict(config, CLANG=str(root / "absent")))

    leaf = dep / "src/lib.gr"
    stamp = leaf.stat()
    leaf.write_bytes(library(2))
    os.utime(leaf, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
    for cmd in [("check",), ("build",), cover]:
        run(*cmd, "--jobs", "2", stats=(2, 2, 2))
    if subprocess.check_output([binary], cwd=app, env=config, timeout=15).strip() != b"12":
        raise SystemExit("stale transitive executable")
    leaf.write_bytes(b"pub value(x)=>missing(x)\n")
    for _ in range(2):
        out, error = run("check", "--jobs", "3", code=1, stats=(3, 2, 2))
        if out.count(b"member: ") != 4 or error.count(b"lib.gr") < 2:
            raise SystemExit("missing parallel dependency diagnostics")
    leaf.write_bytes(library(2))
    (last / "src/main.gr").unlink()
    run("check", "--jobs", "2", stats=(2, 3, 1))
    run("check", "--jobs", "2", stats=(2, 4, 0))
    (last / "src/lib.gr").write_bytes(b"pub broken()=>missing()\n")
    run("check", "--jobs", "2", code=1, stats=(2, 3, 1))
    # Services must rediscover assets even if no .gr file changed.
    web = root / "unit2/src"
    (web / "assets").mkdir()
    (web / "main.gr").write_bytes(b'app 8080 { static "/assets" => "assets" GET "/" => { ret 200 { ok: true } } }\n')
    (web / "assets/a.txt").write_bytes(b"a")
    service = ("--package", "unit2")
    run(*service, "build", stats=(1, 0, 1))
    run(*service, "build", stats=(1, 1, 0))
    (web / "assets/b.txt").write_bytes(b"b")
    run(*service, "build", stats=(1, 0, 1))
    run(*service, "check", stats=(1, 0, 1))
    run(*service, "check", stats=(1, 0, 1))
    lock = dep / "gora.lock"
    lock.write_bytes(b"{}")
    run("--package", "unit0", "check", code=1)
    print("Verified parallel batch order, incremental checks and links, case replay and LCOV", flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check_batch(Path(tmp).resolve() / "batch", Path(sys.argv[1]).resolve(), os.environ)
