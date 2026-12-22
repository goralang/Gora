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

    command("init", "demo", cwd=work)
    command("init", code=1, contains=b"overwrite")
    command("test", contains=b"passed: 1 failed: 0")
    suite = exe.parent / "examples/project/manager_test.gr"
    if not suite.is_file():
        suite = Path(__file__).resolve().parents[1] / "examples/project/manager_test.gr"
    command("test", suite, contains=b"passed: 5 failed: 0")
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
    second = release("v1.10.0", 3)
    release("v2.0.0", 5)
    shutil.rmtree(cache)
    command("install", "--offline", code=1, config=offline)
    command("install", "--locked", config=online)
    if lock.read_bytes() != raw:
        raise SystemExit("install advanced a locked version")
    command("run", contains=b"42\n")
    command("update", "calc", config=online)
    if json.loads(lock.read_bytes())["packages"][spec]["commit"] != second:
        raise SystemExit("semver update failed")
    command("run", contains=b"63\n")
    before = lock.read_bytes(), manifest.read_bytes()
    command("add", "../计算 lib@v9.0.0", "--as", "calc", config=online, code=1)
    command("add", "-invalid", config=online, code=1)
    if (lock.read_bytes(), manifest.read_bytes()) != before:
        raise SystemExit("failed add modified project metadata")
    command("vendor", config=offline)
    # A clean copy must be able to run the same application without Git
    # or the project's source cache.
    clean = work / "fresh"
    shutil.copytree(project, clean, ignore=shutil.ignore_patterns(".gora", "test-app*"))
    command("install", "--offline", "--locked", cwd=clean, config=offline)
    command("run", cwd=clean, contains=b"63\n")
    command("test", cwd=clean, contains=b"passed: 1 failed: 0")
    shutil.rmtree(project / ".gora")
    repo.rename(work / "unavailable")
    command("check", config=offline)
    check_editor(exe, project, project / "vendor" / second / "src/lib.gr", offline)
    command("install", "--offline", "--locked", config=offline)
    shutil.rmtree(project / "vendor")
    command("install", "--offline", config=offline)
    dependency = project / ".gora/cache" / second / "src/core.gr"
    dependency.write_bytes(b"pub times(x) => 42")
    command("check", config=offline, code=1, contains=b"E092")
    command("install", "--offline", config=offline, code=1, contains=b"checksum mismatch")
    manifest.write_bytes(before[1].replace(b"^1.0.0", b"~1.2.0"))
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
    command("remove", "calc", config=offline)
    command("remove", "base", config=offline)
    test = project / "tests/failure_test.gr"
    test.write_bytes(b'import t "std/test"\ntest_bad()=>t.assert(false,"broken")\n'
                     b'test_crash()=>1/0==0\ntest_after()=>true\n')
    out = command("test", "tests/failure_test.gr", code=1, contains=b"[T001] tests/failure_test.gr:2:")
    if b"passed: 1 failed: 2" not in out or b"test_after" not in out:
        raise SystemExit("test isolation failed")
    command("test", "--filter", "after", contains=b"passed: 1 failed: 0")
    command("test", "--filter", "absent", code=1, contains=b"no matching tests")
    test.write_bytes(b"test_wrong(argument)=>true")
    command("test", "tests/failure_test.gr", code=1, contains=b"E093")
    print("Verified Gora projects, Git locks, offline recovery, dependency-aware LSP and native tests", flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check_projects(Path(sys.argv[1]).resolve(), Path(tmp) / "projects", os.environ)
