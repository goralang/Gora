"""Exercise the packaged Gora tools against a real, disposable Git repository."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile


def check_editor(exe, project, library, env):
    path = project / "src/main.gr"
    doc = {"uri": path.as_uri()}
    source = path.read_text(encoding="utf-8")
    frames = []

    def send(method, params, key=None):
        msg = dict(jsonrpc="2.0", method=method, params=params)
        if key:
            msg["id"] = key
        raw = json.dumps(msg).encode()
        frames.append(f"Content-Length: {len(raw)}\r\n\r\n".encode() + raw)

    send("initialize", {}, 1)
    send("textDocument/didOpen", dict(textDocument=dict(doc, version=1, text=source)))
    pos = dict(line=1, character=source.splitlines()[1].index("twice") + 1)
    for key, method in enumerate(["definition", "hover", "completion"], 2):
        send("textDocument/" + method, dict(textDocument=doc, position=pos), key)
    send("textDocument/didOpen", dict(textDocument=dict(uri=library.as_uri(), version=1,
                                                       text="pub twice(x) => missing")))
    send("textDocument/didClose", dict(textDocument=dict(uri=library.as_uri())))
    send("textDocument/didChange", dict(textDocument=dict(doc, version=2),
                                        contentChanges=[dict(text=source.replace("pkg/calc", "pkg/unknown"))]))
    send("workspace/didChangeWatchedFiles", {"changes": [{"uri": (project / "gora.lock").as_uri(), "type": 2}]})
    send("shutdown", {}, 5)
    send("exit", {})
    proc = subprocess.run([exe, "lsp"], cwd=project, env=env, input=b"".join(frames),
                          capture_output=True, timeout=45)
    if proc.returncode or proc.stderr:
        raise SystemExit(f"project editor session failed: {proc.stderr!r}")
    out = proc.stdout
    replies, errors = {}, []
    while out:
        header, out = out.split(b"\r\n\r\n", 1)
        n = int(header.split(b":")[1])
        msg, out = json.loads(out[:n]), out[n:]
        if "id" in msg:
            replies[msg["id"]] = msg.get("result")
        else:
            item = msg["params"]
            errors += [(item["uri"], d["code"]) for d in item["diagnostics"]]
    if (replies[2]["uri"] != library.as_uri() or replies[3]["contents"]["value"] != "twice(x)"
            or [v["label"] for v in replies[4]] != ["twice"]
            or errors != [(library.as_uri(), "E011"), (doc["uri"], "E091"), (doc["uri"], "E091")]):
        raise SystemExit(f"project editor mismatch: {replies}, {errors}")


def check_projects(exe, work, env):
    work.mkdir()
    git = shutil.which("git")
    if not git:
        raise SystemExit("Git is required for the package manager regression")
    online = dict(env, PATH=str(Path(git).parent) + os.pathsep + env["PATH"],
                  GIT_TERMINAL_PROMPT="0", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    offline = dict(env, PATH=str(work))
    project = work / "demo"
    repo = work / "计算 lib"
    repo.mkdir()

    def command(*args, cwd=project, config=env, code=0, contains=b""):
        proc = subprocess.run([exe, *args], cwd=cwd, env=config, capture_output=True, timeout=120)
        if proc.returncode != code or contains not in proc.stdout + proc.stderr:
            raise SystemExit(f"gorac {args}: {proc.returncode}, {proc.stdout[:500]!r}, {proc.stderr[:500]!r}")
        return proc.stdout

    def vcs(*args):
        return subprocess.check_output([git, "-c", "user.name=Gora fixture", "-c", "user.email=fixture@example.invalid",
                                        "-c", "core.autocrlf=false", *args], cwd=repo, env=online, timeout=45).strip().decode()

    def coverage(root):
        # The two files link the same module at different offsets. A third
        # party module, the generated dispatcher and test bodies never count.
        (root / "src/lib.gr").write_bytes(
            b'import math "pkg/calc"\npub times(x) => {\n    if x < 0 {\n        ret 0\n'
            b'    }\n    ret math.twice(x)\n}\npub untouched() => 12\n')
        (root / "src/extra.gr").write_bytes(b'pub yes() => true\n')
        (root / "tests/main_test.gr").write_bytes(b'import m "pkg/demo"\ntest_positive():bool=>m.times(7)==21\n')
        (root / "tests/other_test.gr").write_bytes(
            b'import e "../src/extra.gr"\nimport m "../src/lib.gr"\n'
            b'test_negative()=>e.yes() && m.times(-1)==0\ntest_repeat()=>m.times(-2)==0\n')
        report = root / "lines.info"
        out = command("test", "--coverprofile", report.name, "--cover-min", "80", cwd=root,
                      contains=b"coverage: total 4/5 (80.0%)")
        if b"passed: 3 failed: 0" not in out or b"uncovered: src/lib.gr 8" not in out:
            raise SystemExit(f"incorrect merged coverage: {out!r}")
        expected = {"src/lib.gr\nDA:3,1\nDA:4,1\nDA:6,1\nDA:8,0\nLF:4\nLH:3\nBRDA:3,150,0,1\nBRDA:3,150,1,1\nBRF:2\nBRH:2\nend_of_record\n",
                    "src/extra.gr\nDA:1,1\nLF:1\nLH:1\nend_of_record\n"}
        if set(report.read_text().split("SF:")[1:]) != expected:
            raise SystemExit(f"incorrect LCOV: {report.read_bytes()!r}")
        out = command("test", "--filter", "positive", "--cover-min", "51", cwd=root, code=1,
                      contains=b"coverage below minimum")
        if b"coverage: total 2/4 (50.0%)" not in out:
            raise SystemExit("coverage threshold was ignored")
        for bad in [("--timeout", "0"), ("--timeout", "86400001"), ("--cover-min", "101"),
                    ("--cover", "--cover"), ("--coverprofile", "gora.lock")]:
            command("test", *bad, cwd=root, code=2)

    command("init", "demo", cwd=work)
    command("init", code=1, contains=b"overwrite")
    command("verify", config=offline, contains=b"verified packages: 0")
    if json.loads(command("deps", "--json", config=offline)) != {"dependencies": {}, "packages": {}, "multiple": []}:
        raise SystemExit("empty dependency graph mismatch")
    command("verify", "--online", code=2)
    command("deps", "--vendor", code=2)
    command("test", contains=b"passed: 1 failed: 0")
    suite = exe.parent / "examples/project/manager_test.gr"
    if not suite.is_file():
        suite = Path(__file__).resolve().parents[1] / "examples/project/manager_test.gr"
    command("test", suite, "--cover", contains=b"passed: 10 failed: 0")
    command("check", "src/lib.gr", config=offline)
    command("run", contains=b"Hello, demo!")
    vcs("init", "--quiet")
    (repo / "src").mkdir()
    (repo / "src/lib.gr").write_bytes(b'import c "core.gr"\npub twice(x) => c.times(x)\n')

    def release(tag, factor):
        (repo / "src/core.gr").write_bytes(f"pub times(x) => x * {factor}\n".encode())
        vcs("add", "src")
        vcs("commit", "--quiet", "-s", "-m", tag)
        vcs("tag", "-a", tag, "-m", tag)
        return vcs("rev-parse", "HEAD")

    first = release("v1.2.0", 2)
    spec = "../计算 lib@^1.0.0"
    command("add", spec, "--as", "calc", config=online)
    lock = project / "gora.lock"
    manifest = project / "gora.toml"
    raw = lock.read_bytes()
    item = json.loads(raw)["packages"][spec]
    if item["commit"] != first or item["files"]["src/lib.gr"] != hashlib.sha256((repo / "src/lib.gr").read_bytes()).hexdigest():
        raise SystemExit("wrong Git commit or source checksum")
    main = project / "src/main.gr"
    main.write_bytes(b'import lib "pkg/calc"\nmain()=>{print(lib.twice(21))}\n')
    cache = project / ".gora/cache" / first
    command("check", "--warn-types", config=offline)
    command("build", "-o", "test-app.exe" if os.name == "nt" else "test-app")
    command("run", contains=b"42\n")
    check_editor(exe, project, cache / "src/lib.gr", offline)
    command("outdated", config=online, contains=b"calc v1.2.0 v1.2.0 v1.2.0 current")
    second = release("v1.10.0", 3)
    release("v2.0.0", 5)
    from check_workspace import check_workspace
    check_workspace(work, command, online, offline)
    from check_solver import check_solver
    check_solver(work / "solver", command, git, online, offline, exe, check_editor)
    from check_batch import check_batch
    check_batch(work / "batch", exe, env)
    command("outdated", "calc", config=online, contains=b"calc v1.2.0 v1.10.0 v2.0.0 update")
    command("outdated", "missing", code=1, contains=b"unknown dependency")
    command("verify", "--vendor", config=offline, code=1, contains=b"missing file")
    if lock.read_bytes() != raw or (project / "vendor").exists():
        raise SystemExit("read-only dependency query modified the project")
    shutil.rmtree(cache)
    command("deps", config=offline, code=1, contains=b"missing file")
    command("install", "--offline", code=1, config=offline)
    command("install", "--locked", config=online)
    if lock.read_bytes() != raw:
        raise SystemExit("install advanced a locked version")
    command("run", contains=b"42\n")
    command("update", "calc", config=online)
    if json.loads(lock.read_bytes())["packages"][spec]["commit"] != second:
        raise SystemExit("semver update failed")
    command("run", contains=b"63\n")
    command("outdated", config=online, contains=b"calc v1.10.0 v1.10.0 v2.0.0 constrained")
    vcs("tag", "-f", "v1.10.0", first)
    command("outdated", config=online, contains=b" moved")
    vcs("tag", "-d", "v1.10.0")
    command("outdated", config=online, contains=b" removed")
    vcs("tag", "v1.10.0", second)
    command("add", "../计算 lib@v2.0.0", "--as", "other", config=online)
    graph = json.loads(command("deps", "--json", config=offline))
    if graph["multiple"] != ["../计算 lib"] or len(graph["packages"]) != 2:
        raise SystemExit(f"multi-version graph mismatch: {graph}")
    command("deps", config=offline, contains=b"multiple commits:")
    command("remove", "other", config=offline)
    before = lock.read_bytes(), manifest.read_bytes()
    stale = json.loads(before[0])
    stale["packages"]["../unused@latest"] = stale["packages"][spec]
    lock.write_text(json.dumps(stale), encoding="utf-8")
    command("verify", config=offline, code=1, contains=b"unreachable")
    lock.write_bytes(before[0])
    command("add", "../计算 lib@v9.0.0", "--as", "calc", config=online, code=1)
    command("add", "-invalid", config=online, code=1)
    if (lock.read_bytes(), manifest.read_bytes()) != before:
        raise SystemExit("failed add modified project metadata")
    command("vendor", config=offline)
    command("verify", "--vendor", config=offline, contains=b"verified packages: 1")
    vendored = project / "vendor" / second / "src/core.gr"
    original = vendored.read_bytes()
    vendored.write_bytes(b"changed")
    command("verify", config=offline, contains=b"verified packages: 1")
    command("verify", "--vendor", config=offline, code=1, contains=b"checksum mismatch")
    vendored.write_bytes(original)
    # A clean copy must be able to run the same application without Git
    # or the project's source cache.
    clean = work / "fresh"
    shutil.copytree(project, clean, ignore=shutil.ignore_patterns(".gora", "test-app*"))
    graph = json.loads(command("deps", "--json", cwd=clean, config=offline))
    if graph["packages"][spec]["path"] != f"vendor/{second}/" or (clean / ".gora").exists():
        raise SystemExit("offline graph query populated cache or selected wrong root")
    command("install", "--offline", "--locked", cwd=clean, config=offline)
    command("run", cwd=clean, contains=b"63\n")
    command("test", cwd=clean, contains=b"passed: 1 failed: 0")
    coverage(clean)
    shutil.rmtree(project / ".gora")
    repo.rename(work / "unavailable")
    command("check", config=offline)
    check_editor(exe, project, project / "vendor" / second / "src/lib.gr", offline)
    command("install", "--offline", "--locked", config=offline)
    shutil.rmtree(project / "vendor")
    command("install", "--offline", config=offline)
    dependency = project / ".gora/cache" / second / "src/core.gr"
    dependency.write_bytes(b"pub times(x) => 42")
    command("verify", config=offline, code=1, contains=b"checksum mismatch")
    command("check", config=offline, code=1, contains=b"E092")
    command("install", "--offline", config=offline, code=1, contains=b"checksum mismatch")
    manifest.write_bytes(before[1].replace(b"^1.0.0", b"~1.2.0"))
    command("verify", config=offline, code=1, contains=b"out of date")
    command("install", "--locked", config=offline, code=1, contains=b"out of date")
    command("check", config=offline, code=1, contains=b"E091")
    manifest.write_bytes(before[1])
    command("remove", "calc", config=offline)
    if json.loads(lock.read_bytes())["packages"]:
        raise SystemExit("unreachable lock entry")
    # An explicitly trusted, pinned local dependency can be imported
    # transitively through a second Git repository.
    repo = work / "outer"
    repo.mkdir()
    vcs("init", "--quiet")
    pinned = "../unavailable@" + first
    (repo / "gora.toml").write_text('[package]\nname = "outer"\nversion = "1.0.0"\n'
                                    f'[dependencies]\ninner = "{pinned}"\n', encoding="utf-8")
    (repo / "lib.gr").write_bytes(b'import child "pkg/inner"\npub twice(x) => child.twice(x)\n')
    vcs("add", ".")
    vcs("commit", "--quiet", "-s", "-m", "outer")
    vcs("tag", "v1.0.0")
    command("add", "../outer@v1.0.0", "--as", "calc", config=online, code=1, contains=b"explicitly")
    command("add", pinned, "--as", "base", config=online)
    command("add", "../outer@v1.0.0", "--as", "calc", config=online)
    command("run", contains=b"42\n")
    command("outdated", "base", config=offline, contains=b"pinned")
    command("remove", "base", config=offline)
    graph = json.loads(command("deps", "--json", config=offline))
    if (graph["dependencies"] != {"calc": "../outer@v1.0.0"} or
            graph["packages"]["../outer@v1.0.0"]["dependencies"] != {"inner": pinned} or
            graph["packages"][pinned]["commit"] != first):
        raise SystemExit(f"transitive graph mismatch: {graph}")
    command("verify", config=offline, contains=b"verified packages: 2")
    command("remove", "calc", config=offline)
    test = project / "tests/failure_test.gr"
    test.write_bytes(b'import t "std/test"\ntest_bad()=>t.assert(false,"broken")\n'
                     b'test_crash()=>1/0==0\ntest_after()=>true\n')
    out = command("test", "tests/failure_test.gr", code=1, contains=b"[T001] tests/failure_test.gr:2:")
    if b"passed: 1 failed: 2" not in out or b"test_after" not in out:
        raise SystemExit("test isolation failed")
    command("test", "--filter", "after", contains=b"passed: 1 failed: 0")
    command("test", "--filter", "absent", code=1, contains=b"no matching tests")
    test.write_bytes(b'import host "std/driver"\ntest_slow()=>{\n'
                     b'loop i in [1,2,3,4,5,6,7,8] {let ignored=host.call("wait",[])}\nret true\n}\n'
                     b'test_status()=>{exit(124)}\ntest_after()=>true\n')
    out = command("test", "tests/failure_test.gr", "--timeout", "1000", "--cover", code=1,
                  contains=b"TIMEOUT tests/failure_test.gr test_slow")
    if (out.count(b"TIMEOUT") != 1 or b"FAIL tests/failure_test.gr test_status" not in out
            or b"passed: 1 failed: 2" not in out or b"coverage: total 0/0 (n/a)" not in out):
        raise SystemExit(f"timeout isolation failed: {out!r}")
    test.write_bytes(b"test_wrong(argument)=>true")
    command("test", "tests/failure_test.gr", code=1, contains=b"E093")
    print("Verified Gora projects, Git locks, offline recovery, dependency graphs, LSP, coverage and case timeouts", flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check_projects(Path(sys.argv[1]).resolve(), Path(tmp) / "projects", os.environ)
