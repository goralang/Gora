"""Exercise independent project roots with a shared, local Git fixture."""
import json
import os
import shutil


def check_workspace(work, command, online, offline):
    def run(*args, cwd=work, **kw):
        return command(*args, cwd=cwd, **kw)

    run("init", "left")
    run("init", "right")
    left, right = work / "left", work / "工具 子目录/right"
    right.parent.mkdir()
    (work / "right").rename(right)
    sub = right.relative_to(work).as_posix()
    conf = work / "gora.work"
    run("work", "init", "../left", code=1)
    if conf.exists():
        raise SystemExit("invalid work init created a manifest")
    run("work", "init", "left")
    run("work", "add", sub)
    original = conf.read_bytes()
    run("work", "list", contains=("right " + sub).encode())
    run("work", "init", "left", code=1)
    run("work", "add", "left", code=1, contains=b"overlapping")
    run("work", "add", "left/src", code=1)
    run("work", "add", "./left", code=1)
    run("work", "--package", "missing", "check", code=1)
    shutil.copytree(left, work / "duplicate")
    run("work", "add", "duplicate", code=1, contains=b"duplicate member")
    if os.name != "nt":
        (work / "link").symlink_to(left, target_is_directory=True)
        run("work", "add", "link", code=1, contains=b"unsafe")
    if conf.read_bytes() != original:
        raise SystemExit("rejected edit changed gora.work")
    run("work", "remove", "right")
    if b"right" in run("work", "list") or not (right / "gora.toml").exists():
        raise SystemExit("work remove changed member contents or kept membership")
    run("work", "add", sub)
    run("work", "check", config=offline)
    run("work", "--package", "right", "build")
    program = "program.exe" if os.name == "nt" else "program"
    if not (right / program).exists() or (left / program).exists():
        raise SystemExit("member selection or output directory incorrect")

    # Both paths denote the same Git repo. The exact tag is compatible
    # with the other project's range, but their initial locks differ.
    spec = "../计算 lib@^1.0.0"
    fixed = "../../计算 lib@v1.2.0"
    run("work", "--package", "left", "add", spec, "--as", "math", config=online)
    run("add", fixed, "--as", "calc", cwd=right, config=online)
    run("work", "verify", config=offline)
    graph = json.loads(run("work", "deps", "--json", config=offline))
    if graph["left"]["dependencies"] != {"math": spec} or graph["right"]["root"] != sub:
        raise SystemExit("workspace graph mixed member dependencies")
    run("work", "verify", "--strict", code=1, config=offline, contains=b"version conflict")
    locks = [root / "gora.lock" for root in [left, right]]
    before = [p.read_bytes() for p in locks]
    commit = graph["right"]["packages"][fixed]["commit"]
    run("work", "resolve", "--dry-run", config=offline, contains=b"selected: v1.2.0")
    cache = left / ".gora/cache" / commit
    if before != [p.read_bytes() for p in locks] or cache.exists():
        raise SystemExit("preview wrote to a project")
    run("work", "resolve", config=offline, contains=b"lock changes: 1")
    if json.loads(locks[0].read_bytes())["packages"][spec]["commit"] != commit or not cache.is_dir():
        raise SystemExit("resolution did not transfer the selected verified sources")
    run("work", "resolve", config=offline, contains=b"lock changes: 0")
    run("work", "verify", "--strict", config=offline)
    # Two independent locks may record one tag before and after a retag.
    # Refuse to silently choose one of the two commits.
    valid = locks[0].read_bytes()
    retag = json.loads(before[0])
    retag["packages"][spec]["version"] = "v1.2.0"
    locks[0].write_text(json.dumps(retag), encoding="utf-8")
    run("work", "resolve", config=offline, code=1, contains=b"same tag locked to different commits")
    if json.loads(locks[0].read_bytes()) != retag:
        raise SystemExit("ambiguous retag modified the lock")
    locks[0].write_bytes(valid)
    run("work", "vendor", config=offline)
    run("work", "verify", "--strict", "--vendor", config=offline)
    for root in [left, right]:
        shutil.rmtree(root / ".gora")
    run("work", "install", "--locked", "--offline", config=offline)
    run("work", "verify", "--strict", config=offline)
    run("add", "../../计算 lib@v2.0.0", "--as", "calc", cwd=right, config=online)
    incompatible = [p.read_bytes() for p in locks]
    run("work", "resolve", code=1, config=offline, contains=b"no common locked version")
    if incompatible != [p.read_bytes() for p in locks]:
        raise SystemExit("unresolvable conflict changed a lock")
    run("update", "math", config=online, cwd=left)
    run("add", "../计算 lib@v1.2.0", "--as", "exact", config=online, cwd=left)
    run("verify", "--strict", config=offline, cwd=left, code=1)
    run("resolve", config=offline, cwd=left, contains=b"lock changes: 1")
    run("verify", "--strict", config=offline, cwd=left)

    # The exact line/branch expectations below do not use the compiler's map.
    (left / "src/lib.gr").write_bytes(b'''import num "std/num"

pub choose(x, y) => {
    if x && y || x { ret 1 }
    ret 0
}

pub count(xs) => {
    let~ n = 0
    loop x in xs {
        n = n + x
    }
    ret n
}

parsed(s): result[int, string] => {
    let n = num.parse_int(s)?
    ret ok(n)
}

pub read(s) => {
    parsed(s) ? {
        ok(value) => ret value
        err(reason) => ret 0
    }
}
''')
    (left / "tests/main_test.gr").write_bytes(
        b'import lib "pkg/left"\n'
        b'test_yes() => lib.choose(true,true)==1 && lib.count([1])==1 && lib.read("42")==42\n'
        b'test_no() => lib.choose(false,true)==0 && lib.count([])==0 && lib.read("bad")==0\n')
    (left / "src/main.gr").write_bytes(b'import m "pkg/math"\nmain()=>{print(m.twice(21))}\n')
    if b"@start_hits" in run("emit", cwd=left):
        raise SystemExit("regular program was instrumented")
    run("work", "--package", "left", "run", "--", "argument", contains=b"42\n")
    run("work", "run", code=2)
    nested = right / "src/nested"
    nested.mkdir()
    dormant = nested / "idle.gr"
    dormant.write_bytes(b'pub idle(x) => {\n    if x { ret 1 }\n    ret 0\n}\n')
    run("work", "--package", "left", "test", "--branch-min", "100",
        contains=b"branches: total 12/12 (100.0%)")
    summary = run("work", "test", "--filter", "yes", "--branch-min", "59",
                  code=1, contains=b"branch coverage below minimum")
    if b"branches: total 7/12 (58.3%)" not in summary:
        raise SystemExit(f"incorrect filtered branch coverage: {summary!r}")
    result = run("work", "test", "--cover-all", "--coverprofile", "combined.info",
                 "--branch-min", "85", "--cover-min", "85", contains=b"passed: 3 failed: 0")
    if (b"branches: total 12/14 (85.7%)" not in result or b"coverage: total 12/14 (85.7%)" not in result):
        raise SystemExit(f"workspace totals mismatch: {result!r}")
    records = (work / "combined.info").read_text(encoding="utf-8").splitlines()
    if (sorted(x for x in records if x.startswith("SF:")) != sorted([
            "SF:left/src/lib.gr", f"SF:{sub}/src/lib.gr", f"SF:{sub}/src/nested/idle.gr"])
            or records.count("BRH:12") != 1 or records.count("BRF:2") != 1
            or len([x for x in records if x.startswith("BRDA:4,")]) != 6
            or len([x for x in records if x.endswith(",-")]) != 2):
        raise SystemExit(f"invalid workspace LCOV records: {records!r}")
    run("test", "--branch-min", "101", cwd=right, code=2)
    dormant.write_bytes(b"pub invalid()=>missing")
    run("test", "--cover", cwd=right, contains=b"coverage: total 1/1")
    run("test", "--cover-all", cwd=right, code=1, contains=b"E011")
    (left / "tests/main_test.gr").write_bytes(b'test_fail()=>false\n')
    run("work", "test", code=1, contains=b"passed: 1 failed: 1")
    print("Verified workspace isolation, conflict resolution, branch and unloaded module coverage", flush=True)
