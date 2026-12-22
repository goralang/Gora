"""Use the installed compiler and real, throwaway Git remotes on every target."""
import json
import shutil
import subprocess


def check_solver(root, command, git, online, offline, exe, check_editor):
    root.mkdir()

    def run(*args, cwd=root, **kwargs):
        return command(*args, cwd=cwd, **kwargs)

    def vcs(repo, *args):
        return subprocess.check_output(
            [git, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
             "-c", "core.autocrlf=false", *args], cwd=root / repo, env=online, timeout=45
        ).decode().strip()

    def manifest(name, deps, version="0.1.0"):
        text = f'[package]\nname="{name}"\nversion="{version}"\n[dependencies]\n'
        text += "".join(f'{k}="{v}"\n' for k, v in deps.items())
        (root / name / "gora.toml").write_bytes(text.encode())

    def release(name, tag, deps, source=None, annotated=False):
        if not (root / name).exists():
            run("init", name)
            vcs(name, "init", "-q")
        manifest(name, deps, tag[1:])
        (root / name / "src/lib.gr").write_bytes(source or f'pub v()=>"{tag}"\n'.encode())
        vcs(name, "add", "gora.toml", "src/lib.gr")
        vcs(name, "commit", "-qs", "-m", tag)
        vcs(name, "tag", *(["-a", tag, "-m", tag] if annotated else [tag]))
        return vcs(name, "rev-parse", "HEAD")

    for name in ("app", "lib", "core"):
        run("init", name)
    app, lib, core = (root / name for name in ("app", "lib", "core"))
    run("work", "init", "app", "lib", "core")
    run("work", "link", "app", "lib", "--as", "calc", config=offline)
    run("work", "link", "lib", "core", config=offline)
    conf = root / "gora.work"
    initial = conf.read_bytes()
    run("work", "link", "core", "app", code=1, contains=b"cycle")
    run("work", "link", "app", "core", "--as", "calc", code=1, contains=b"already linked")
    run("work", "remove", "lib", code=1)
    run("add", "../base@latest", "--as", "calc", cwd=app, code=1,
        config=offline, contains=b"conflicting workspace alias")
    graph = json.loads(run("work", "deps", "--json", config=offline))
    if initial != conf.read_bytes() or graph["app"]["links"] != {"calc": "lib"}:
        raise SystemExit("invalid workspace edit changed the graph")
    main = app / "src/main.gr"
    library = lib / "src/lib.gr"
    leaf = core / "src/lib.gr"
    library.write_bytes(b'import c "pkg/core"\npub twice(x)=>c.times(x)\n')
    leaf.write_bytes(b"pub times(x)=>x*2\n")
    main.write_bytes(b'import c "../../lib/src/lib.gr"\nmain()=>{print(c.twice(21))}\n')
    run("check", "src/main.gr", cwd=app, config=offline, code=1, contains=b"E077")
    main.write_bytes(b'import c "pkg/calc"\nmain()=>{print(c.twice(21))}\n')
    check_editor(exe, app, library, offline)
    run("work", "--package", "app", "run", contains=b"42")
    leaf.write_bytes(b"pub times(x)=>x*3\n")
    run("run", "app/src/main.gr", contains=b"63")
    for directory, alias, fn in ((app, "calc", "twice"), (lib, "lib", "twice"), (core, "core", "times")):
        (directory / "tests/main_test.gr").write_bytes(
            f'import c "pkg/{alias}"\ntest_local()=>c.{fn}(2)==6\n'.encode())
    run("work", "test", "--cover-all", "--coverprofile", "all.info", contains=b"passed: 3 failed: 0")
    records = (root / "all.info").read_text().split("SF:")[1:]
    for path in ("lib/src/lib.gr", "core/src/lib.gr"):
        if sum(record.startswith(path + "\n") and "LH:1\n" in record for record in records) != 1:
            raise SystemExit(f"linked coverage was lost or duplicated: {records}")
    run("work", "unlink", "lib", "core")
    run("check", "src/main.gr", cwd=app, config=offline, code=1, contains=b"E091")
    run("work", "link", "lib", "core")

    first = release("base", "v1.0.0", {})
    common = release("base", "v1.4.0", {}, annotated=True)
    latest = release("base", "v2.0.0", {})
    for tag, req in [("v1.0.0", "v1.0.0"), ("v1.1.0", "^1.0.0"), ("v1.2.0", "^2.0.0")]:
        release("parent", tag, {"b": "../base@" + req}, b'import b "pkg/b"\npub v()=>b.v()\n', True)

    def solve(*args, **kwargs):
        return run("work", "resolve", "--remote", *args, config=online, **kwargs)

    manifest("app", {"direct": "../base@~1.4.0"})
    manifest("lib", {"p": "../parent@latest"})
    lock = lib / "gora.lock"
    lock.unlink(missing_ok=True)
    other = app / "gora.lock"
    original = other.read_bytes()
    solve(code=1, contains=b"undeclared local or cross-host")
    allow = ("--allow-source", "./base")
    solve(*allow, "--dry-run", contains=b"v1.1.0")
    if lock.exists() or other.read_bytes() != original or (lib / ".gora/cache").exists():
        raise SystemExit("preview wrote a lock or cache")
    solve(*allow, contains=common.encode())
    solve(*allow, contains=b"lock files changed: 0")
    run("work", "verify", "--strict", config=offline)
    library.write_bytes(b'import p "pkg/p"\npub twice(x)=>p.v()\n')
    run("run", cwd=app, contains=b"v1.4.0")
    shutil.rmtree(lib / ".gora/cache")
    run("install", "--locked", "--allow-source", "../base", cwd=lib, config=online)
    run("install", "--locked", "--offline", cwd=lib, config=offline)

    before = lock.read_bytes(), other.read_bytes()
    manifest("lib", {"p": "../parent@v1.2.0"})
    solve(*allow, code=1, contains=b"p -> ../parent@v1.2.0 -> b requires ^2.0.0")
    solve(*allow, code=1, contains=b"app direct requires ~1.4.0")
    if before != (lock.read_bytes(), other.read_bytes()):
        raise SystemExit("a transitive conflict changed workspace locks")
    manifest("lib", {"p": "../parent@latest"})
    manifest("app", {"direct": "../base@" + first})
    solve(*allow, contains=first.encode())
    if first.encode() not in lock.read_bytes() or common.encode() in lock.read_bytes():
        raise SystemExit("immutable pin was not propagated")
    run("work", "--package", "lib", "resolve", "--remote", "--allow-source", "./base",
        config=online, contains=latest.encode())
    run("work", "verify", "--strict", config=offline, code=1)
    # A diamond with two transitive constraints and no direct base entry.
    # Redirect the HTTPS fixture host to the disposable Git repositories.
    mirror = dict(online, GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="url.../.insteadOf",
                  GIT_CONFIG_VALUE_0="https://fixture.invalid/")
    host = "https://fixture.invalid/"
    release("left", "v1.0.0", {"shared": host + "base@^1.0.0"})
    release("right", "v1.0.0", {"shared": host + "base@~1.4.0"})
    release("right", "v2.0.0", {"shared": host + "base@^2.0.0"})
    manifest("core", {"one": host + "left@latest", "two": host + "right@latest"})
    run("resolve", "--remote", config=mirror, cwd=core, contains=common.encode())
    run("verify", "--strict", cwd=core, config=offline)
    stable = (core / "gora.lock").read_bytes()
    if latest.encode() in stable:
        raise SystemExit("backtracking retained an unreachable dependency")
    manifest("core", {"one": host + "left@latest", "two": host + "right@v2.0.0"})
    run("resolve", "--remote", config=mirror, cwd=core, code=1, contains=b"version conflict")
    if (core / "gora.lock").read_bytes() != stable:
        raise SystemExit("transitive diamond conflict changed a lock")

    previous = lock.read_bytes()
    vcs("base", "tag", "-f", "v2.0.0", common)
    run("resolve", "--remote", "--allow-source", "../base", cwd=lib, config=online,
        code=1, contains=b"moved Git tag")
    release("loopdep", "v1.0.0", {"again": "../loopdep@latest"})
    manifest("lib", {"p": "../loopdep@latest"})
    run("resolve", "--remote", cwd=lib, config=online, code=1, contains=b"dependency cycle")
    if previous != lock.read_bytes():
        raise SystemExit("moved tag or cycle changed the lock")
    print("Verified live workspace libraries, remote backtracking and transitive conflicts", flush=True)
