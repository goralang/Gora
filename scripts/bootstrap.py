#!/usr/bin/env python3
"""Rebuild the experimental Gora compiler through Stage 3 and test its output."""

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from example_files import example_files
from check_frontend import check_frontend
from check_gorafmt import check_gorafmt
from check_source import check_source
from check_symbols import check_symbols
from check_compat import CORE, ERRORS, check_program, prepare_error

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "scripts/testdata/bootstrap"
SUFFIX = ".exe" if os.name == "nt" else ""
OFFLINE = dict(os.environ, CGO_ENABLED="0", GOTOOLCHAIN="local", GOWORK="off", GOPROXY="off")
ISOLATED = dict(OFFLINE, PATH="")
BUILD = ["go", "build", "-trimpath", "-buildvcs=false", "-o"]
EXTRA = [
    ("E006", 'let port=70000 app |port{GET "/"=>{ret 200 {}}}'),
    ("E015", 'f(n)=>9|/n app 80{GET "/"=>{let x=0 ret 200 {v:f(x)}}}'),
    ("E015", 'app 80{GET "/"=>{let n=2 ret 200 {v:10|%(n-2)}}}'),
    ("E016", 'app 80{GET "/"=>{ret 200 {x:9223372036854775807|+1}}}'),
    ("E016", 'app 80{GET "/"=>{ret 200 {x:-9223372036854775808|/ -1}}}'),
    ("E016", 'app 80{GET "/"=>{ret 200 {x:3037000500|*3037000500}}}'),
    ("E034", 'app 80{GET "/"=>{let xs=[1] ret 200 {x:xs|[1]}}}'),
    ("E034", 'import t "std/text" app 80{GET "/"=>{let s="😀" ret 200 {x:t.|byte_slice(s,0,2)}}}'),
    ("E035", 'app 80{GET "/"=>{let x=1 |x <- 2 ret 200 {}}}'),
    ("E036", 'main()=>{let x=|chan()}'),
    ("E037", 'app 80{GET "/"=>{let~ n=1 go {let y=|n} ret 200 {}}}'),
    ("E038", 'app 80{GET "/"=>{go {|go {}} ret 200 {}}}'),
    ("E039", 'app 80{POST "/"(q)=>{go {let b=q.|json} ret 200 {}}}'),
    ("E044", 'let x=|read_file("not-read") app 80{GET "/"=>{ret 200 {}}}'),
    ("E045", 'app 80{GET "/:file"(q)=>{let b=|read_file(q.file) ret 200 {}}}'),
    ("E046", 'view t=>|"<b>{{.x + bad}}</b>" app 80{GET "/"=>{ret 200 view t}}'),
    ("E047", 'view t=>"<p>{{.x}}</p>" app 80{GET "/"=>{ret 200 view |t}}'),
    ("E049", 'app 80{static "/files"=>|"missing"}'),
    ("E053", 'app 80{GET "/"=>{ret 200 view |missing}}'),
    ("E055", 'view x=>file |"../a.html" app 80{GET "/"=>{ret 200 view x}}'),
    ("E056", 'view x=>file |"absent.html" app 80{GET "/"=>{ret 200 view x}}'),
    ("E060", 'view x layout |missing=>"ok" app 80{GET "/"=>{ret 200 view x}}'),
    ("E061", 'view x=>|"{{component missing}}" app 80{GET "/"=>{ret 200 view x}}'),
    ("E062", 'layout base=>|"no slot" app 80{GET "/"=>{ret 200 {}}}'),
    ("E063", 'component a=>|"{{component a}}" app 80{GET "/"=>{ret 200 {}}}'),
    ("E065", 'component a=>"{{.x}}" view b=>|"{{component a y=.x}}" app 80{GET "/"=>{ret 200 {}}}'),
    ("E067", 'view x=>|"{{if .x}}" app 80{GET "/"=>{ret 200 {}}}'),
    ("E068", 'view x=>|"{{.}}" app 80{GET "/"=>{ret 200 {}}}'),
    ("E069", 'view x=>|"{{.x}}{{range .x}}{{.}}{{end}}" app 80{GET "/"=>{ret 200 {}}}'),
    ("E011", 'main()=>{if true{let x=1}print(|x)}'),
    ("E012", 'main()=>{let x=1 let |x=2}'),
    ("E014", 'main()=>{print(|len(1))}'),
    ("E014", 'main()=>{let x=[|{a:1}]}'),
    ("E014", 'main()=>{let x=read_file(|0)}'),
    ("E014", 'main()=>{let x=1 print(x|[..])}'),
    ("E014", 'main()=>{print(1|==true)}'),
    ("E016", 'main()=>{print(|9223372036854775808)}'),
    ("E018", 'f(n)=>{if n==0{ret 0}ret 1+|f(n-1)} app 80{GET "/"=>{ret 200 {x:f(128)}}}'),
    ("E019", 'main()=>{if |1{ret 0}}'),
    ("E020", 'f(x)=>{if x{ret 1}|} main()=>{}'),
    ("E022", 'f(x)=>x main()=>{print(|f())}'),
    ("E023", 'main()=>{ret 1 |print(2)}'),
    ("E026", 'main()=>{|1 ? {ok(x)=>ret x err(e)=>ret e}}'),
    ("E032", 'app 80{GET "/"(req)=>{ret 200 {x:req.|id}}}'),
    ("E042", 'type A{x:int} main()=>{let x=A{y:|1}}'),
    ("E044", 'import m "lib.gr" app 80{GET "/"=>{ret 200 {x:m.f()}}}', 'pub f()=>|args()'),
    ("E072", 'type A{b:B} type B{a:|A} main()=>{}'),
    ("E077", 'import x |"../escape.gr" main()=>{}'),
    ("E080", 'import x "lib.gr" import y |"./lib.gr" main()=>{}', 'pub f()=>1'),
    ("E083", 'import m "lib.gr" main()=>{print(m.|hidden())}', 'hidden()=>1'),
]


def go(args, work):
    subprocess.run(args, cwd=work, env=OFFLINE, check=True, timeout=180)


def compile_source(compiler, source, dest, root, seed=False):
    args = [compiler, "emit", source]
    if not seed:
        args.append(root)
    result = subprocess.run(args, cwd=dest.parent, env=ISOLATED, capture_output=True, timeout=90)
    if result.returncode or result.stderr or not result.stdout:
        raise SystemExit(f"{args} failed ({result.returncode}): {result.stderr!r}")
    dest.write_bytes(result.stdout)


def verify(compiler, work, root):
    for i, case in enumerate(ERRORS + EXTRA):
        folder = work / str(i)
        folder.mkdir()
        prefix, offset = prepare_error(folder, *case)
        expected = prefix + f"[{offset}] ".encode()
        for args in (["check", "main.gr"], ["emit", "main.gr", ROOT]):
            result = subprocess.run([compiler, *args], cwd=folder, env=ISOLATED,
                                    timeout=15, capture_output=True)
            if result.returncode != 1 or result.stdout or not result.stderr.startswith(expected):
                raise SystemExit(f"{case!r}: expected {expected!r}, got {result}")
    result = subprocess.run([compiler, "check", root / "examples/gorac.gr"], cwd=work, env=ISOLATED,
                            timeout=90, capture_output=True)
    if result.returncode or result.stdout or result.stderr:
        raise SystemExit(f"self-check failed: {result}")
    source = work / "core.go"
    program = work / ("core" + SUFFIX)
    compile_source(compiler, CORE / "main.gr", source, root)
    go([*BUILD, program, source], work)
    check_program(program, work, OFFLINE)
    compile_source(compiler, root / "examples/requests.gr", work / "requests.go", root)
    shutil.copyfile(FIXTURES / "routes_test.go", work / "routes_test.go")
    go(["go", "test", "-count=1", "requests.go", "routes_test.go"], work)
    print(f"{compiler.name}: verified CLI, HTTP and {len(ERRORS) + len(EXTRA)} diagnostics")



def check_service(seed, compiler, root, work, name, source):
    folder = work / name
    folder.mkdir()
    shutil.copyfile(FIXTURES / "service_test.go", folder / "service_test.go")
    for exe, label in [(seed, "reference"), (compiler, "generated")]:
        dest = folder / f"{label}.go"
        compile_source(exe, source, dest, root, seed=exe == seed)
        if label == "generated" and name == "fold":
            if dest.read_bytes().count(b"_,_=io.WriteString(w,") != 2:
                raise SystemExit("static responses were not precomputed")
    if name == "asset":
        shutil.rmtree(source.parent / "assets")
    outputs = []
    for label in ("reference", "generated"):
        subprocess.run(["go", "test", "-count=1", "-timeout=45s", label + ".go", "service_test.go"],
                       cwd=folder, env=dict(OFFLINE, GORA_CASE=name), check=True, timeout=180)
        responses = folder / "responses.json"
        outputs.append(responses.read_bytes())
        responses.unlink()
    if outputs[0] != outputs[1]:
        raise SystemExit(f"{name}: generated HTTP headers, status or body differ")


def check_files(compiler, folder, root):
    """Reject aliases of private input before producing any Go source."""
    folder.mkdir()
    source = folder / "main.gr"
    view = folder / "private.html"
    view.write_bytes(b"private")
    public = folder / "assets"
    public.mkdir()

    def reject(code, text):
        source.write_bytes(text.encode())
        result = subprocess.run([compiler, "emit", source.name, root], env=ISOLATED, cwd=folder,
                                capture_output=True, timeout=30)
        if result.returncode != 1 or result.stdout or not result.stderr.startswith(f"[{code}] ".encode()):
            raise SystemExit(f"{text}: expected {code}, got {result}")

    site = 'view x=>file "private.html" app 80{static "/a"=>"assets" GET "/"=>{ret 200 view x}}'
    os.link(view, public / "alias.html")
    reject("E059", site)
    (public / "alias.html").unlink()
    (public / "public.html").write_bytes(b"hidden")
    reject("E059", site.replace("private.html", "assets/public.html"))
    view.write_bytes(b"\xff")
    reject("E057", site)
    if os.name != "nt":
        (public / "file.gr").write_bytes(b"pub identity(x)=>x")
        (folder / "alias").symlink_to(public, target_is_directory=True)
        reject("E056", site.replace("private.html", "alias/public.html"))
        reject("E078", 'import x "alias/file.gr" main()=>{}')
        reject("E049", 'app 80{static "/a"=>"alias"}')


def check_examples(seed, compiler, root, work):
    check_files(compiler, work / "private", root)
    entries, sources = example_files()
    probes = {"channels", "expressions", "functions", "main", "results", "site", "text"}
    cli = {}
    for entry in entries:
        name = "-".join(entry.relative_to("examples").with_suffix("").parts)
        if name in probes:
            check_service(seed, compiler, root, work, name, root / entry)
        elif name not in {"gorac", "requests"}:  # Already compiled above.
            dest = work / (name + ".go")
            compile_source(compiler, root / entry, dest, root)
            program = work / (name + SUFFIX)
            go([*BUILD, program, dest], work)
            cli[name] = program
    check_service(seed, compiler, root, work, "fold", FIXTURES / "fold/main.gr")
    fixture = work / "binary"
    (fixture / "assets/sub").mkdir(parents=True)
    (fixture / "assets/sub/file.bin").write_bytes(b"\x00\xff\x01")
    (fixture / "assets/.secret").write_bytes(b"private")
    source = fixture / "main.gr"
    source.write_bytes(b'app 80{static "/data"=>"assets"}')
    check_service(seed, compiler, root, work, "asset", source)
    check_symbols(cli.pop("symbols-main"), root / "examples/positions/model.gr")
    check_source(cli.pop("source"))
    check_frontend(cli.pop("frontend"), root, entries, sources)
    check_gorafmt(seed, cli.pop("gorafmt-main"), root, sources)
    text = "// 中😀\nabc"
    (work / "input.txt").write_bytes(text.encode())
    scanner = root / "examples/gorafmt/lexer.gr"
    cases = {
        "copy": (["input.txt", "copy.txt"], f"copied {len(text)} code points\n"),
        "gorafmt-tokens": (["--restore", scanner], scanner.read_bytes().decode()),
        "positions": (["input.txt"], "word abc 11 14 2 1\n"),
        "positions-main": (["input.txt"], "word abc 11 14 2 1\n"),
        "fields": ([], "你好 2 false\nGora 4 false\n"),
        "diagnostics": ([], "abc 11 14\nempty 缺少单词 11 11\n"),
        "modules": ([], "42\n"),
        "words": ([], "中😀 7\nempty 0\n"),
        "tree": ([], "Token text span\n"),
        "dict": ([], "2 4 Token,Span\ntrue false true\n"),
    }
    if cases.keys() != cli.keys():
        raise SystemExit(f"update bootstrap cases for {cases.keys() ^ cli.keys()}")
    for name, (args, expected) in cases.items():
        result = subprocess.run([cli[name], *args], cwd=work, env=ISOLATED,
                                capture_output=True, timeout=30)
        if (result.returncode, result.stdout, result.stderr) != (0, expected.encode(), b""):
            raise SystemExit(f"{name} output mismatch: {result}")
    if (work / "copy.txt").read_bytes() != text.encode():
        raise SystemExit("file copy mismatch")
    print(f"Stage 3 verified all {len(entries)} examples, static evaluation and binary assets")


def bootstrap(work, seed, root=ROOT):
    go(["go", "version"], ROOT)
    if seed is None:
        seed = work / ("stage0" + SUFFIX)
        go([*BUILD, seed, "./cmd/gorac"], ROOT)
    subprocess.run([seed, "version"], cwd=work, env=ISOLATED, check=True, timeout=15)
    compiler = seed
    stages = []
    for i in (1, 2, 3):
        folder = work / str(i)
        folder.mkdir()
        source = folder / f"G{i}.go"
        compile_source(compiler, root / "examples/gorac.gr", source, root, seed=i == 1)
        data = source.read_bytes()
        print(f"G{i}: {len(data)} bytes, SHA-256 {hashlib.sha256(data).hexdigest()}", flush=True)
        if i == 3 and data != (work / "2/G2.go").read_bytes():
            raise SystemExit("G2 and G3 differ; use --out to keep both files for comparison")
        compiler = folder / (f"stage{i}" + SUFFIX)
        go([*BUILD, compiler, source], folder)
        stages.append(compiler)
    for stage in stages:
        verify(stage, stage.parent, root)
    check_examples(seed, compiler, root, work)
    return hashlib.sha256(data).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage0", type=Path, help="trusted Go-based gorac (default: build from checkout)")
    parser.add_argument("--out", type=Path, help="new directory in which to keep sources and binaries")
    args = parser.parse_args()
    seed = args.stage0.resolve() if args.stage0 else None
    if args.out:
        args.out = args.out.resolve()
    os.chdir(ROOT)
    if args.out:
        if args.out.exists():
            parser.error("--out requires a new directory")
        args.out.mkdir(parents=True)
        bootstrap(args.out.resolve(), seed)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            bootstrap(Path(tmp).resolve(), seed)
