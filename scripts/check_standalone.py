"""Run the LLVM distribution from outside its installation directory."""

from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
import os
import re
from pathlib import Path
import shutil
import socket
import subprocess
import time

from check_compat import CORE, ERRORS, prepare_error, check_program
from check_bytes import check_bytes
from check_float import check_float
from check_config import check_flow
from check_settings import check_settings
from check_service_stdlib import check_service_stdlib
from check_scores import check_scores
from check_strict_json import check_strict_json
from check_telemetry import check_sensor_tests, check_telemetry
from check_readings import check_readings
from check_records import check_records
from check_indexed import check_indexed
from check_inventory import check_inventory
from check_receiving import check_receiving
from check_ranking import check_rank_tests, check_ranking
from check_sort import check_sort
from check_dicts import check_dicts
from check_lsp_locals import check_locals
from check_language import check_language
from check_arrays import check_arrays
from check_frontend import frontend_cases
from check_gorafmt import check_gorafmt
from check_http import (SERVICES, check_overload, check_service, example_responses, free_port,
                        running, service_entry, service_source)
from check_http_stats import check_stats
from check_limits import diagnose, check_limits
from check_shutdown import (SHUTDOWN_DEADLINE, SHUTDOWN_SETTING, check_shutdown, finish_upload,
                            listening, upload)
from runtime_cases import EMPTY, EXPECTED, VALUE_OUTPUT, SOURCE, VALUES, verify_arch
from runtime_cases import expect
from check_source import check_source
from check_type_warnings import check_type_warnings
from check_symbols import check_symbols
from cli_cases import cli_cases
from diagnostics import EXTRA, FAILURES, EDGE_ERRORS, STRING, ZERO, marked, runtime_error
from evidence import sha, target, SUFFIX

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
            *[([f"--backend={old}", "check", src], env, b"LLVM", 2) for old in ("go", "native", "llvm")],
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
              'GET "/"=>{ret 200 view page,{x:m.value()}} '
              'POST "/work"(r)=>{ret 200 {version:m.value(),data:r.json}}}')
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
        proc = subprocess.Popen([exe, "dev", entry], cwd=work, env={**env, SHUTDOWN_SETTING: "2000"},
                                stdout=out, stderr=out, stdin=subprocess.PIPE)
        try:
            response("/", b"start")
            lib.write_bytes(b"pub value()=>missing")
            wait_for(lambda: b"E011" in log.read_bytes(), "bad edit")
            response("/", b"start")
            with upload(port) as pending:
                lib.write_bytes(b'pub value()=>"fixed"')
                wait_for(lambda: not listening(port), "draining original listener")
                finish_upload(pending, b'{"data":{},"version":"start"}')
            response("/", b"fixed")
            page.write_bytes(b"new {{.x}}")
            response("/", b"new fixed")
            # A stalled client must not prevent the next generation from
            # taking the same port when the old service's budget runs out.
            with upload(port):
                data.write_bytes(b"modified")
                wait_for(lambda: SHUTDOWN_DEADLINE in log.read_bytes(), "reload deadline")
            response("/s/a.txt", b"modified")
            with socket.socket() as taken:
                taken.bind(("127.0.0.1", 0))
                taken.listen()
                entry.write_text(source.replace("PORT", str(taken.getsockname()[1])), encoding="ascii")
                wait_for(lambda: b"cannot start service" in log.read_bytes(), "occupied port")
                response("/", b"new fixed")
                with upload(port) as pending:
                    previous, port = port, free_port()
                    entry.write_text(source.replace("PORT", str(port)), encoding="ascii")
                    response("/", b"new fixed")
                    wait_for(lambda: not listening(previous), "old listener")
                    finish_upload(pending, b'{"data":{},"version":"fixed"}')
            with upload(port) as pending:
                proc.stdin.close()
                if os.name != "nt":
                    proc.terminate()
                wait_for(lambda: not listening(port), "final shutdown")
                finish_upload(pending, b'{"data":{},"version":"fixed"}')
        finally:
            if not proc.stdin.closed:
                proc.stdin.close()
                if os.name != "nt":
                    proc.terminate()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
                raise
    if proc.returncode or listening(port) or log.read_bytes().count(SHUTDOWN_DEADLINE) != 1:
        raise SystemExit(f"dev did not shut down cleanly: {log.read_bytes()[-800:]!r}")
    print("Verified dev recovery, imports, templates, assets, port conflict, reload and draining shutdown", flush=True)


def check_index(exe, work, root):
    check_symbols(exe, root / "examples/positions/model.gr")
    source, dest = work / "input.gr", work / "out"
    dest.write_bytes(b"previous")
    for data, message in [
        ("// 中\r\n  type A { 中: int }".encode(), b"expected field name 2 12"),
        (b"type A{x:int,x:int}", b"duplicate field x 1 14"),
        (b"\xf0\x80\x80\x80", b"invalid UTF-8"),
        (b"\xed\xa0\x80", b"invalid UTF-8"),
        (b"\n"*65537, b"too many lines"),
    ]:
        source.write_bytes(data)
        expect(work, exe, source, dest, code=1, output=message + b"\n")
    source.write_bytes(b"type X{x:int}")
    if os.name == "nt":
        return
    link = work / "link"
    link.symlink_to(dest)
    expect(work, exe, source, link, code=1, output=b"expected a regular file\n")
    if dest.read_bytes() != b"previous" or not link.is_symlink() or list(work.glob(".gora-*")):
        raise SystemExit("failed write changed a file or left temporary output")


def tutorials(root, work, env):
    work.mkdir()
    exe = root / ("gorac" + SUFFIX)

    def blocks(name, section=None, level=2):
        text = (root / "docs" / name).read_text(encoding="utf-8")
        if section:
            heading = "\n" + "#" * level + " "
            text = text.split(heading + section + "\n", 1)[1].split(heading, 1)[0]
        return re.findall(r"^```gora\n(.*?)^```$", text, re.M | re.S)

    def service(filename, code, cases):
        port = free_port()
        entry = work / filename
        entry.write_bytes(code.replace("app 8080", f"app {port}").encode())
        binary = entry.with_suffix(SUFFIX)
        subprocess.run([exe, "build", entry, "-o", binary], cwd=work, env=env, check=True, timeout=90)
        with running(binary, port, env):
            for path, status, expected in cases:
                conn = HTTPConnection("127.0.0.1", port, timeout=5)
                try:
                    if path.startswith("POST "):
                        conn.request("POST", path[5:], b'{"n":21}', {"Content-Type": "application/json"})
                    else:
                        conn.request("GET", path)
                    response = conn.getresponse()
                    body = response.read()
                    actual = body.decode() if isinstance(expected, str) else json.loads(body)
                    if response.status != status or actual != expected:
                        raise SystemExit(f"tutorial HTTP response mismatch: {filename} {path}")
                finally:
                    conn.close()

    home = (ROOT / "README.md").read_text(encoding="utf-8")
    hello, count, web = re.findall(r"^```gora\n(.*?)^```$", home, re.M | re.S)
    (work / "hello.gr").write_bytes(hello.encode())
    expect(work, exe, "run", "hello.gr", env=env, output="Hello, Ada\nHello, Lin\nHello, 梅\n".encode())
    (work / "count.gr").write_bytes(count.encode())
    counter = work / ("count" + SUFFIX)
    expect(work, exe, "build", "count.gr", "-o", counter, env=env)
    expect(work, counter, "3", env=env, output=b"3\n")
    expect(work, counter, "abc", env=env, code=1, output=b"invalid integer\n")
    expect(work, counter, env=env, code=2, output=b"usage: count NUMBER\n")
    service("web.gr", web, [("/hello/Ada", 200, "<h1>Hello, Ada!</h1>")])
    copy, = blocks("spec/03-api.md", "字节缓冲区")
    (work / "binary.gr").write_bytes(copy.encode())
    sample = bytes(range(256))
    (work / "input.bin").write_bytes(sample)
    expect(work, exe, "run", "binary.gr", env=env, output=b"256\ncopied\n")
    if (work / "copy.bin").read_bytes() != sample:
        raise AssertionError("binary copy example changed file contents")
    double, = blocks("spec/03-api.md", "路由与响应")
    service("double.gr", double, [("POST /double/a", 200, {"id": "a", "value": 42})])
    defaults, = blocks("spec/03-api.md", "缺键时使用默认值")
    (work / "defaults.gr").write_bytes(defaults.encode())
    expect(work, exe, "run", "defaults.gr", env=env, output=b"1\n0\nexpected JSON integer\n")
    indexed, = blocks("spec/01-language.md", "带下标的循环", level=3)
    (work / "indexed.gr").write_bytes(indexed.encode())
    expect(work, exe, "run", "indexed.gr", env=env, output="0 Ada\n2 梅\n0 泵\n1 😀\n".encode())
    pairs, = blocks("spec/01-language.md", "遍历字典", level=3)
    missing, = blocks("spec/03-api.md", "字典的缺键与空值")
    for code, want in [(pairs, "2\n泵 2\n阀 1\n"), (missing, "none false\n7 2\n")]:
        (work / "dictionary.gr").write_bytes(code.encode())
        expect(work, exe, "run", "dictionary.gr", env=env, output=want.encode())

    # The second array tutorial exercises record and result annotations
    # together with an explicit conversion from integer to binary64.
    integers, sample = blocks("spec/01-language.md", "一维数组标注", level=3)
    records, = blocks("spec/01-language.md", "命名记录数组", level=3)
    for code, expected in ((integers, b"12 a/b\n"), (sample, b"80.0 true\n"), (records, b"2 7\n")):
        (work / "arrays.gr").write_bytes(code.encode())
        expect(work, exe, "run", "arrays.gr", env=env, output=expected)

    names, roster, report, server = blocks("LANGUAGE.md")
    for name, code in (("names.gr", names), ("roster.gr", roster), ("report.gr", report)):
        (work / name).write_bytes(code.encode())
    expect(work, exe, "run", "names.gr", env=env, output="3 梅\n".encode())
    tool = work / ("report" + SUFFIX)
    expect(work, exe, "build", "report.gr", "-o", tool, env=env)
    for args, output, status in [
        ([" Ada, 梅, Ada, ,Lin "], "3 Ada\n", 0),
        (["梅,Ada,梅"], "2 梅\n", 0),
        ([" , , "], "empty roster\n", 1),
        ([], "usage: report names\n", 2),
    ]:
        expect(work, tool, *args, env=env, code=status, output=output.encode())
    service("server.gr", server, [
        ("/roster/Ada%2CLin%2CAda", 200, {"count": 2, "first": "Ada"}),
        ("/roster/%2C%2C", 400, {"error": "empty roster"}),
    ])

    programs = blocks("SYNTAX.md")
    source = work / "demo.gr"
    outputs = ["34\n", "2 7 😀\nb/c\n", "80 true\n", "4\nodd\n"]
    for code, output in zip(programs[:-1], outputs, strict=True):
        source.write_bytes(code.encode())
        expect(work, exe, "run", source, env=env, output=output.encode())
    service("demo.gr", programs[-1], [("/hello/Ada", 200, {"greeting": "Hello, Ada"})])
    print("Verified language guide and syntax tutorials", flush=True)


def check_runtime_locations(exe, work, build):
    # Compile from an absolute path. The executable must retain only relative
    # names, and switch back to the caller's operator after a nested call.
    folder = work / "sources"
    lib = "lib/计算 模块.gr"
    (folder / "lib").mkdir(parents=True)
    module, inner = marked(lib, 'pub zero()=>1-1\r\npub bad(x)=>{\r\n\tret "中😀" |+ x\r\n}', STRING)
    (folder / lib).write_bytes(module.encode())
    src = folder / "入口.gr"
    code, outer = marked(src.name, 'import m "' + lib + '"\nmain()=>{\n'
                         '    if len(args())==0 {print(m.bad(1))}\n'
                         '    print(1 |/ m.zero())\n}', ZERO)
    src.write_bytes(code.encode())
    expect(work, exe, "check", src)
    binary = build(("locations", src))
    shutil.rmtree(folder)
    expect(work, binary, code=1, error=inner)
    expect(work, binary, "outer", code=1, error=outer)

    src = work / "budget.gr"
    code, limit = marked(src.name, 'main()=>{let xs=split("' + 'x'*1001 + '","")\n'
                         '    loop i in xs {\n        |loop j in xs {let a=1+1}\n    }\n}',
                         ("R004", "resource limit exceeded: iterations"))
    src.write_bytes(code.encode())
    expect(work, build(("budget", src)), code=1, error=limit)
    # 999 complete passes consume 999 * 1001 steps. The last outer
    # iteration is allowed and the next inner one must fault at its loop.
    code, limit = marked(src.name, 'import d "std/dict" import n "std/num"\n'
                         'main()=>{let~ m=d.new() loop c in "' + 'x'*1000 +
                         '"{m[n.format_int(len(m))]=1}\n'
                         'loop k,v in m {\n    |loop key,value in m {}\n}}',
                         ("R004", "resource limit exceeded: iterations"))
    src.write_bytes(code.encode())
    expect(work, build(("dictionary-budget", src)), code=1, error=limit)
    print("Verified UTF-8 locations across modules, nested calls and loop iterations", flush=True)


def check_streams(program, work):
    folder = work / "names"
    folder.mkdir()
    for name in ["新", "b", "a"]:
        (folder / name).touch()
    # Only int64 tokens normalize -0. Keep decimal spellings independent
    # of the host JSON/float parser.
    tokens = (b'-9223372036854775808,1.50e+2,9223372036854775808,null,'
              b'9007199254740993,9223372036854775807,-9223372036854775809,'
              b'-0.0,1E+000,5e-324,1e309,1e-4000,0.10000000000000001')
    numbers = b'[' + tokens + b',-0]'
    encoded = b'[' + tokens + b',0]'
    # The CR and LF straddle the native buffer. Invalid UTF-8 consumes only its frame.
    header = b"a" * 8191
    raw = (header + "\r\n中😀".encode() + b'\xffend\n{"a":0,"a":' + numbers + b'}\nlast')
    expected = (header + b"\n\nerror invalid byte count\nerror invalid byte count\n"
                + "中😀\nerror invalid UTF-8\nend\ndict array int number number none\n".encode()
                + b'{"a":' + encoded + b'}\n' + "none\ntrue\n0\n😀\n".encode()
                + b"error invalid JSON\n" * 9
                + ("[a b 新]\nfile:///tmp/%E4%B8%AD%20%23%25%3F.gr\n/tmp/中 #%?.gr\n"
                   "C:/project/main.gr\nfile:///C:/project/a%20b.gr\nlast\n"
                   "error end of input\nerror end of input\n").encode())
    proc = subprocess.run([program], input=raw, capture_output=True, cwd=work, env=EMPTY, timeout=30)
    if proc.returncode or proc.stderr or proc.stdout != expected:
        raise SystemExit(f"native streams: {proc.returncode}, {proc.stderr[:500]!r}, {proc.stdout[-400:]!r}")
    print("Verified native streams, JSON, directories and file URIs", flush=True)


def regression(root, work, env):
    from check_lsp import check_lsp
    from check_lsp_arrays import check_lsp_arrays
    from check_lsp_members import check_members
    from check_lsp_inlay import check_inlay
    from check_lsp_selection import check_selection
    from check_lsp_signatures import check_signatures
    from check_lsp_session import check_session
    from check_lsp_search import check_search
    from check_deep_workspace import check_deep
    from check_projects import check_projects
    from check_reports import check_reports
    from runtime_cases import check_files, check_tools, tools_probe
    work.mkdir()
    tutorials(root, work / "tutorials", env)
    check_lsp(root / ("gorac" + SUFFIX), work / "editor", env)
    lsp_arrays = check_lsp_arrays(root / ("gorac" + SUFFIX), work / "editor-arrays", env)
    members = check_members(root / ("gorac" + SUFFIX), work / "editor-members", env)
    local_requests = check_locals(root / ("gorac" + SUFFIX), work / "editor-locals", env)
    inlay = check_inlay(root / ("gorac" + SUFFIX), work / "editor-inlay", env)
    selection = check_selection(root / ("gorac" + SUFFIX), work / "editor-selection", env)
    signatures = check_signatures(root / ("gorac" + SUFFIX), work / "editor-signatures", env)
    session = check_session(root / ("gorac" + SUFFIX), work / "session", env)
    print("Verified two workspaces and incremental editor traffic", session, flush=True)
    check_projects(root / ("gorac" + SUFFIX), work / "projects", env)
    exe = root / ("gorac" + SUFFIX)
    reports = check_reports(exe, work / "reports", env)
    print("Verified test and diagnostic reports", reports, flush=True)
    search = check_search(exe, work / "symbols", env)
    deep = check_deep(exe, work / "deep", env)
    print("Verified disk symbols, cancellation and deep workspace invalidation", flush=True)
    fixtures = json.loads((ROOT / "toolchain/fixtures.json").read_bytes())
    entries = sorted([*root.glob("examples/*.gr"), *root.glob("examples/*/main.gr"),
                      root / "examples/gorafmt/tokens.gr", root / "examples/scores/server.gr",
                      root / "examples/strict_scores/server.gr", root / "examples/telemetry/server.gr",
                      root / "examples/readings/server.gr", root / "examples/inventory/server.gr",
                      root / "examples/receiving/server.gr", root / "examples/receiving/rank.gr",
                      root / "examples/receiving/rank_server.gr"])
    sources = sorted(root.glob("examples/**/*.gr"))
    cases = ERRORS + EXTRA
    for i, case in enumerate(cases):
        folder = work / str(i)
        folder.mkdir()
        diagnose(exe, folder, *prepare_error(folder, *case))
    check_files(exe, work / "private")
    limits = check_limits(work / "limits", exe)
    expect(work, exe, "check", ROOT / "scripts/testdata/bootstrap/fold/main.gr", env=EMPTY)
    print(f"Verified {len(cases)} bilingual diagnostics", flush=True)

    def build(item):
        name, path = item
        binary = work / (name + SUFFIX)
        subprocess.run([exe, "build", path, "-o", binary], check=True, env=env, cwd=work, timeout=240)
        verify_arch(binary)
        return binary

    check_streams(build(("streams", ROOT / "scripts/testdata/llvm/streams.gr")), work)
    flow = check_flow(exe, work / "flow", env)
    check_language(exe, work / "language", env, build)
    arrays = check_arrays(exe, work / "arrays", env)
    records = check_records(exe, work / "records", env)
    indexed = check_indexed(exe, work / "indexed", env)
    dictionaries = check_dicts(exe, work / "dictionaries", env)
    sorting = check_sort(exe, work / "sorting", env)
    strict_json = check_strict_json(exe, work / "strict-json", env)
    sensor_tests = check_sensor_tests(exe, root / "examples/telemetry", work / "sensor-tests", env)
    row_tests = check_sensor_tests(exe, root / "examples/readings", work / "row-tests", env, lines=27, branches=28)
    inventory_tests = check_sensor_tests(exe, root / "examples/inventory", work / "inventory-tests", env,
                                         cases=8, lines=40, branches=26)
    receiving_tests = check_sensor_tests(exe, root / "examples/receiving", work / "receiving-tests", env,
                                         cases=10, lines=41, branches=28)
    rank_tests = check_rank_tests(exe, root / "examples/receiving", work / "rank-tests", env)
    check_bytes(exe, work / "bytes", build)
    float_cases = check_float(exe, work / "float", env, build)
    type_cases = check_type_warnings(exe, work / "warnings", env)
    check_runtime_locations(exe, work, build)
    check_shutdown(exe, work, env, build)
    check_stats(work, build)
    staging = work / "staging"
    shutil.copytree(root / "examples", staging / "examples")
    targets, ports = {}, {}
    for src in entries:
        name = "-".join(src.relative_to(root / "examples").with_suffix("").parts)
        expect(work, exe, "check", src, env=EMPTY)
        expect(work, exe, "check", "--warn-types", src, env=EMPTY)
        if name in SERVICES or name in ("scores-server", "strict_scores-server", "telemetry-server",
                                        "readings-server", "inventory-server", "receiving-server",
                                        "receiving-rank_server"):
            entry = src.relative_to(root / "examples").with_suffix("").as_posix()
            targets[name], ports[name] = service_entry(staging, entry)
        elif name != "gorac":
            targets[name] = src
    targets["service"], port = service_source(staging)
    # Windows uses exclusive address binding. Avoid reusing a listener's
    # port while previously accepted sockets may still be closing.
    variants = []
    if os.name == "nt":
        for variant in ("single", "maximum"):
            targets[variant], number = service_source(staging / variant)
            variants.append((variant, number))
    targets.update(edge=SOURCE.with_name("edge.gr"), core=CORE / "main.gr", arithmetic=SOURCE, values=VALUES,
                   tools=ROOT / "scripts/testdata/llvm/files.gr", io=ROOT / "scripts/testdata/llvm/tools.gr")
    with ThreadPoolExecutor(max_workers=2) as pool:
        programs = dict(zip(targets, pool.map(build, targets.items())))
    shutil.rmtree(staging)
    score_cases = check_scores(work / "scores", programs.pop("scores-main"),
                               programs.pop("scores-server"), ports["scores-server"])
    strict_cases = check_scores(work / "strict_scores", programs.pop("strict_scores-main"),
                                programs.pop("strict_scores-server"), ports["strict_scores-server"], strict=True)
    sensors = check_telemetry(work / "telemetry", programs.pop("telemetry-main"),
                              programs.pop("telemetry-server"), ports["telemetry-server"])
    rows = check_readings(work / "readings", programs.pop("readings-main"), programs.pop("readings-server"),
                          ports["readings-server"], root / "examples/readings/sample.json")
    inventory = check_inventory(work / "inventory", programs.pop("inventory-main"), programs.pop("inventory-server"),
                                ports["inventory-server"], root / "examples/inventory")
    receiving = check_receiving(work / "receiving", programs.pop("receiving-main"), programs.pop("receiving-server"),
                                ports["receiving-server"], root / "examples/receiving")
    ranking = check_ranking(work / "ranking", programs.pop("receiving-rank"), programs.pop("receiving-rank_server"),
                            ports["receiving-rank_server"], root / "examples/receiving")
    settings = check_settings(exe, work / "settings", programs["config"], build)
    service_api = check_service_stdlib(exe, work / "service-api", env, build,
                                       programs["sampling"], ports["sampling"])
    service = programs.pop("service")
    check_service(service, port, EMPTY)
    listeners = [(programs.pop(name), number) for name, number in variants] or [(service, port)] * 2
    check_overload(*listeners, EMPTY)
    for name in SERVICES:
        replies = example_responses(name, programs.pop(name), ports[name], EMPTY)
        if [[status, mime, sha(body)] for status, mime, body in replies] != fixtures["http"][name]:
            raise SystemExit(f"HTTP response differs from baseline: {name}")
    check_program(programs.pop("core"), work, EMPTY)
    edge = programs.pop("edge")
    expect(work, edge, "--backend=go", env=EMPTY, code=23, output=(
        "中\x007 --backend=go 0 -2 -1\nABÉΣ iç true true 😀\n.中.😀. xx\n2\n1\n3\n4\n"
        "1 2 7\n0\n9\n[9 8 [9 1]] [0 1] [9 1 [9 1]] x,self\n6 0\n").encode())
    for case, location in EDGE_ERRORS.items():
        expect(work, edge, case, env=EMPTY, code=1, error=runtime_error("edge.gr", *location))
    expect(work, programs.pop("arithmetic"), code=23, output=EXPECTED, env=EMPTY)
    expect(work, programs.pop("values"), output=VALUE_OUTPUT, env=EMPTY)
    tools_probe(programs.pop("tools"), work)
    check_tools(work, programs.pop("io"), programs["copy"], programs["symbols-main"])
    check_index(programs.pop("symbols-main"), work, root)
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
        i, (reason, source) = case
        src = work / f"failure{i}.gr"
        code, error = marked(src.name, source, reason)
        src.write_text(code, encoding="utf-8")
        binary = build((f"failure{i}", src))
        expect(work, binary, env=EMPTY, code=1, error=error)

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(failure, enumerate(FAILURES)))
    return dict(examples=len(entries), services=len(ports),
                responses=sum(map(len, SERVICES.values())) + score_cases + strict_cases + sensors + rows + inventory + receiving + ranking,
                ranking=ranking, rank_tests=rank_tests, sorting=sorting, selection=selection,
                receiving=receiving, receiving_tests=receiving_tests, dictionaries=dictionaries, inlay=inlay,
                inventory=inventory, inventory_tests=inventory_tests, indexed=indexed, local_requests=local_requests,
                records=records, readings=rows, row_tests=row_tests,
                telemetry=sensors, sensor_tests=sensor_tests,
                scores=score_cases, strict_scores=strict_cases, strict_json=strict_json, arrays=arrays,
                sources=len(sources), diagnostics=len(cases), reports=reports, limits=limits, failures=len(FAILURES),
                type_warnings=type_cases, binary64=float_cases, settings=settings, service_api=service_api, flow=flow, streams=True, projects=True, coverage=True,
                dependencies=True, workspace=True, branches=True, links=True, solver=True, incremental=True, batch=True,
                lsp=True, lsp_arrays=lsp_arrays, signatures=signatures, members=members, edits=session["edits"],
                search_files=search["files"], deep_steps=len(deep),
                dev=True, recovery=True)
