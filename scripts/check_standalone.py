"""Run the LLVM distribution from outside its installation directory."""

from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import time

from check_compat import CORE, ERRORS, prepare_error, check_program
from check_frontend import frontend_cases
from check_gorafmt import check_gorafmt
from check_http import SERVICES, check_service, example_responses, free_port, service_entry, service_source
from check_limits import diagnose, check_limits
from runtime_cases import EMPTY, EXPECTED, VALUE_OUTPUT, SOURCE, VALUES, verify_arch
from runtime_cases import expect, RUNTIME_ERROR
from check_source import check_source
from check_symbols import check_symbols
from cli_cases import cli_cases
from diagnostics import EXTRA, PREFIX, FAILURES
from toolchain.bootstrap import sha, target, SUFFIX

ROOT = Path(__file__).resolve().parents[1]


def smoke(root, work, env, version, revision):
    work.mkdir()
    exe = root / ("gorac" + SUFFIX)
    verify_arch(exe)
    expect(work, exe, "version", env=EMPTY, output=f"gorac {version} ({revision}, LLVM, {target()})\n".encode())
    src = work / "中 文.gr"
    src.write_bytes(b"main()=>{print(42)}")
    expect(work, exe, "fmt", "--check", src.name, env=EMPTY, code=1, output=(src.name + "\n").encode())
    expect(work, exe, "fmt", "-w", src, env=EMPTY)
    expect(work, exe, "fmt", "--check", src, env=EMPTY)
    expect(work, exe, "check", src, env=EMPTY)
    ir = json.loads(subprocess.check_output([exe, "ir", src], env=EMPTY, cwd=work))
    if ir["version"] != 1 or ir["modules"][-1]["name"] != src.name:
        raise SystemExit("invalid Gora IR")
    llvm = subprocess.check_output([exe, "emit", src], env=EMPTY, cwd=work)
    if b"define i32 @gora_main()" not in llvm:
        raise SystemExit("invalid LLVM IR")
    out = work / ("输出 test" + SUFFIX)
    out.write_bytes(b"existing")
    for args, config, marker, code in [
            (["build", src, "-o", out], dict(env, CLANG=str(work / "missing-clang")), b"Clang", 1),
            (["--backend=go", "check", src], env, b"LLVM", 2),
            (["--lang=fr", "check", src], env, b"usage:", 2),
            (["dev", src], env, b"HTTP", 1)]:
        p = subprocess.run([exe, *args], env=config, cwd=work, capture_output=True, timeout=30)
        if p.returncode != code or marker not in p.stderr or out.read_bytes() != b"existing":
            raise SystemExit(f"driver error handling: {p}")
    for file, candidate in [(src, src), (root / "examples/words.gr", root / "examples/lib/model.gr"),
                            (root / "examples/site.gr", root / "examples/assets/site.css"),
                            (root / "examples/site.gr", root / "examples/views/article.html")]:
        alias = work / "alias"
        os.link(candidate, alias)
        p = subprocess.run([exe, "build", file, "-o", alias], cwd=work, env=env, capture_output=True, timeout=60)
        if p.returncode != 1 or b"overwrite input" not in p.stderr:
            raise SystemExit(f"input protection failed: {p}")
        alias.unlink()
    subprocess.run([exe, "build", src, "-o", out], cwd=work, env=env, check=True, timeout=90)
    expect(work, out, output=b"42\n", env=EMPTY)
    src.write_text('main()=>{loop a in args(){print(a)}exit(7)}', encoding="ascii")
    args = ["中 😀", "", "--lang=zh", '"abc\\', "a b", "--", "$HOME"]
    p = subprocess.run([exe, "run", src, "--", *args], env=env, cwd=work, capture_output=True, timeout=90)
    if p.returncode != 7 or p.stdout != ("\n".join(args) + "\n").encode():
        raise SystemExit(f"argument forwarding: {p}")
    if list(work.glob(".gorac-*")):
        raise SystemExit("temporary output leaked")
    print("Verified standalone commands, arguments, exit codes, missing Clang and output protection", flush=True)


def dev(exe, work, env):
    (work / "public").mkdir(parents=True)
    entry = work / "server.gr"
    page = work / "page.html"
    data = work / "public/a.txt"
    lib = work / "lib.gr"
    source = ('import m "lib.gr" view page=>file "page.html" app PORT{static "/s"=>"public" '
              'GET "/"=>{ret 200 view page,{x:m.value()}}}')
    port = free_port()
    entry.write_text(source.replace("PORT", str(port)), encoding="ascii")
    page.write_bytes(b"{{.x}}")
    data.write_bytes(b"first")
    lib.write_bytes(b'pub value()=>"start"')
    log = work / "dev.log"

    def wait_for(predicate, label):
        for _ in range(600):
            if proc.poll() is not None:
                break
            if predicate():
                return
            time.sleep(.1)
        raise SystemExit(f"dev failed: {label} {log.read_bytes()[-800:]!r}")

    def response(url, expected):
        def ready():
            conn = HTTPConnection("127.0.0.1", port, timeout=1)
            try:
                conn.request("GET", url)
                return conn.getresponse().read() == expected
            except OSError:
                return False
            finally:
                conn.close()
        wait_for(ready, expected)

    with log.open("wb") as out:
        proc = subprocess.Popen([exe, "dev", entry], cwd=work, env=env, stdout=out, stderr=out, stdin=subprocess.PIPE)
        try:
            response("/", b"start")
            lib.write_bytes(b"pub value()=>missing")
            wait_for(lambda: b"E011" in log.read_bytes(), "bad edit")
            response("/", b"start")
            lib.write_bytes(b'pub value()=>"fixed"')
            response("/", b"fixed")
            page.write_bytes(b"new {{.x}}")
            response("/", b"new fixed")
            data.write_bytes(b"modified")
            response("/s/a.txt", b"modified")
            with socket.socket() as taken:
                taken.bind(("127.0.0.1", 0))
                taken.listen()
                entry.write_text(source.replace("PORT", str(taken.getsockname()[1])), encoding="ascii")
                wait_for(lambda: b"cannot start service" in log.read_bytes(), "occupied port")
                response("/", b"new fixed")
                previous, port = port, free_port()
                entry.write_text(source.replace("PORT", str(port)), encoding="ascii")
                response("/", b"new fixed")
                wait_for(lambda: not listening(previous), "old listener")
        finally:
            proc.stdin.close()
            if os.name != "nt":
                proc.terminate()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
                raise
    if proc.returncode or listening(port):
        raise SystemExit(f"dev did not shut down cleanly: {log.read_bytes()[-800:]!r}")
    print("Verified dev recovery, imports, templates, assets, port conflict, port change and shutdown", flush=True)


def listening(port):
    with socket.socket() as sock:
        sock.settimeout(.3)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def regression(root, work, env):
    from runtime_cases import check_files, check_tools, tools_probe
    work.mkdir()
    exe = root / ("gorac" + SUFFIX)
    fixtures = json.loads((ROOT / "toolchain/fixtures.json").read_bytes())
    entries = sorted([*root.glob("examples/*.gr"), *root.glob("examples/*/main.gr"),
                      root / "examples/gorafmt/tokens.gr"])
    sources = sorted(root.glob("examples/**/*.gr"))
    cases = ERRORS + EXTRA
    for i, case in enumerate(cases):
        folder = work / str(i)
        folder.mkdir()
        diagnose(exe, folder, None, *prepare_error(folder, *case))
    check_files(exe, work / "private", None)
    limits = check_limits(work / "limits", None, None, [exe], extensive=True)
    expect(work, exe, "check", ROOT / "scripts/testdata/bootstrap/fold/main.gr", env=EMPTY)
    print(f"Verified {len(cases)} bilingual diagnostics", flush=True)

    def build(item):
        name, path = item
        binary = work / (name + SUFFIX)
        subprocess.run([exe, "build", path, "-o", binary], check=True, env=env, cwd=work, timeout=240)
        verify_arch(binary)
        return binary

    staging = work / "staging"
    shutil.copytree(root / "examples", staging / "examples")
    targets, ports = {}, {}
    for src in entries:
        name = "-".join(src.relative_to(root / "examples").with_suffix("").parts)
        expect(work, exe, "check", src, env=EMPTY)
        if name in SERVICES:
            targets[name], ports[name] = service_entry(staging, name)
        elif name != "gorac":
            targets[name] = src
    targets["service"], port = service_source(staging)
    targets.update(core=CORE / "main.gr", arithmetic=SOURCE, values=VALUES,
                   tools=ROOT / "scripts/testdata/native_tools.gr", io=ROOT / "scripts/testdata/llvm/tools.gr")
    with ThreadPoolExecutor(max_workers=2) as pool:
        programs = dict(zip(targets, pool.map(build, targets.items())))
    shutil.rmtree(staging)
    check_service(programs.pop("service"), port, EMPTY)
    for name, number in ports.items():
        replies = example_responses(name, programs.pop(name), number, EMPTY)
        if [[status, mime, sha(body)] for status, mime, body in replies] != fixtures["http"][name]:
            raise SystemExit(f"HTTP response differs from baseline: {name}")
    check_program(programs.pop("core"), work, EMPTY)
    expect(work, programs.pop("arithmetic"), code=23, output=EXPECTED, env=EMPTY)
    expect(work, programs.pop("values"), output=VALUE_OUTPUT, env=EMPTY)
    tools_probe(programs.pop("tools"), work)
    check_tools(work, programs.pop("io"), programs["copy"], programs["symbols-main"])
    check_symbols(programs.pop("symbols-main"), root / "examples/positions/model.gr")
    check_source(programs.pop("source"))
    frontend = programs.pop("frontend")
    frontend_cases(frontend)
    for src in sources:
        flags = ["--ast"] if src in entries else ["--ast", "--library"]
        actual = [sha(subprocess.check_output([frontend, *cmd, src], env=EMPTY, cwd=work, timeout=60))
                  for cmd in (["--tokens"], flags)]
        if actual != fixtures["frontend"][src.relative_to(root).as_posix()]:
            raise SystemExit(f"token or AST mismatch: {src}")
    check_gorafmt(exe, programs.pop("gorafmt-main"), root, sources)
    cli_cases(programs, root, work, EMPTY)
    print(f"Verified {len(entries)} examples, including {len(ports)} services", flush=True)
    (work / "other.gr").write_text("pub type Box {x:int} pub box(n)=>Box(n)", encoding="ascii")

    def failure(case):
        i, body = case
        src = work / f"failure{i}.gr"
        src.write_text(PREFIX + "main()=>{" + body + "}", encoding="utf-8")
        binary = build((f"failure{i}", src))
        expect(work, binary, env=EMPTY, code=1, error=RUNTIME_ERROR)

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(failure, enumerate(FAILURES)))
    return dict(examples=len(entries), services=len(ports), responses=sum(map(len, SERVICES.values())),
                sources=len(sources), diagnostics=len(cases), limits=limits, failures=len(FAILURES),
                dev=True, recovery=True)
