"""Exercise the installed test and diagnostic protocols as a real CLI client."""
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import tempfile

from bench_workspace import fixture


def require(ok, detail):
    if not ok:
        raise SystemExit(f"report regression: {str(detail)[:950]}")


def diagnostic_parity(exe, work, lang, expected, env, warning=False):
    """Round-trip the complete existing CLI message, including multiline notes."""
    proc = subprocess.run([exe, "--lang=" + lang, "check", "--json", "--warn-types", "main.gr"],
                          cwd=work, env=env, timeout=60, capture_output=True)
    require(proc.returncode == int(not warning) and not proc.stderr, (expected, proc))
    doc = json.loads(proc.stdout)
    require(doc["version"] == 1 and doc["ok"] is warning and doc["error"] == "" and len(doc["diagnostics"]) == 1, doc)
    d = doc["diagnostics"][0]
    text = (f"[{d['code']}] {d['file']}:{d['line']}:{d['column']} [{d['byteOffset']}] {d['message']}\n")
    require(text.encode() == expected and d["severity"] == ("warning" if warning else "error"), (text, expected))
    path = work / d["file"]
    if path.is_file():
        data = path.read_bytes()
        at = d["byteOffset"]
        prefix = data[:at].decode().split("\n")[-1]
        ch = data[at:].decode()[:1]
        require(d["utf16Column"] == len(prefix.encode("utf-16-le")) // 2
                and d["utf16Width"] == (0 if ch in "\r\n" else len(ch.encode("utf-16-le")) // 2), d)


def check_reports(exe, root, env):
    root.mkdir()
    cache = root / "build cache"
    config = dict(env, GORA_CACHE_DIR=str(cache))
    bare = root / ("compiler copy" + exe.suffix)
    shutil.copy2(exe, bare)
    isolated = dict(config, PATH="", CLANG=str(root / "no compiler"))
    counts = dict(discovery=0, execution=0, check=0, workspace=0, usage=0)
    section = "discovery"

    def cli(*args, cwd=root, code=0, settings=config, tool=exe):
        proc = subprocess.run([tool, *args], cwd=cwd, env=settings, timeout=120, capture_output=True)
        out, err = (s.replace(b"\r\n", b"\n") for s in (proc.stdout, proc.stderr))
        require(proc.returncode == code, (args, code, proc.returncode, err[:400], out[:450]))
        counts[section] += 1
        return out, err

    def report(*args, **kwargs):
        out, err = cli(*args, "--json", **kwargs)
        require(out.endswith(b"\n") and out.count(b"\n") == 1, (args, out[:400], err[:300]))
        doc = json.loads(out)
        require(doc["version"] == 1, doc)
        if "tests" in doc:
            rows = doc["tests"]
            states = [r["status"] for r in rows]
            require(doc["mode"] == ("list" if "--list" in args else "run"), doc)
            require(doc["summary"] == dict(total=len(rows), errors=len(doc["errors"]),
                                            passed=states.count("passed"), failed=states.count("failed"),
                                            timeout=states.count("timeout")), doc)
            for row in rows:
                if doc["mode"] == "list":
                    require(row["durationMs"] is None and row["exitCode"] is None and row["status"] == "listed", row)
                else:
                    require(row["durationMs"] >= 0 and row["status"] in {"passed", "failed", "timeout"}, row)
        else:
            require(doc["ok"] is (kwargs.get("code", 0) == 0), doc)
        return doc, err

    # No LLVM files, no compiler on PATH, no resolving imports or running tests.
    tests = root / "tests"
    tests.mkdir()
    name = "tests/成绩 score_test.gr"
    source = root / name
    text = ('// test_fake()=>true 😺\r\nhelper()=>"test_inside() => false"\r\n'
            '  test_score():bool=>true\r\ntest_score_invalid()=>{print("PASS injected") ret false}\r\n')
    source.write_bytes(text.encode())
    (tests / "nested").mkdir()
    (tests / "nested/ignored_test.gr").write_text("not valid")
    (root / "ignored.gr").write_text("test_ignored()=>true")
    (root / "src").mkdir()
    (root / "src/z_test.gr").write_text('import x "missing.gr"\ntest_later()=>x.run()')
    (root / "a_test.gr").write_text('test_last()=>{let saved=write_file("side-effect", "1") ret true}')
    before = {f: f.read_bytes() for f in root.rglob("*") if f.is_file()}
    listing, err = report("test", "--list", settings=isolated, tool=bare)
    require(not err and listing["coverage"] is None and not listing["errors"], (listing, err))
    rows = listing["tests"]
    require([r["name"] for r in rows] == ["test_score", "test_score_invalid", "test_later", "test_last"], rows)
    require(rows[0] == dict(file=name, name="test_score", member="", root=".", line=3, column=3,
                            byteOffset=text.encode().index(b"test_score"), status="listed", durationMs=None,
                            exitCode=None), rows[0])
    require(before == {f: f.read_bytes() for f in root.rglob("*") if f.is_file()} and not cache.exists(), "list wrote files")
    out, err = cli("test", "--list", name, "--exact", "test_score", settings=isolated)
    require(out == (name + ":3:3 test_score\n").encode() and not err, (out, err))
    selected, _ = report("test", "--list", "--exact", "test_last", "--exact", "test_score", settings=isolated)
    require(selected["tests"] == [rows[0], rows[3]], selected)
    require(not report("test", "--list", "--filter", "absent")[0]["tests"], "unexpected match")
    bad = tests / "bad_test.gr"
    for raw in ("test_bad(x)=>true", "test_bad():int=>1", "test_dup()=>true test_dup()=>false",
                "pub test_public()=>true", "test_( )=>true", "test_parse("):
        bad.write_text(raw)
        doc, err = report("test", "--list", code=1)
        require(doc["tests"] == rows and len(doc["errors"]) == 1 and doc["errors"][0]["stage"] == "discovery"
                and doc["errors"][0]["file"] == "tests/bad_test.gr" and err.strip() == doc["errors"][0]["message"].encode(),
                (doc, err))
    bad.unlink()
    bad.write_bytes(bytes([0xff]))
    for file in ("+lost_test.gr", "+[lost]_test.gr", "tests/bad_test.gr"):
        doc, err = report("test", "--list", file, code=1)
        require(not doc["tests"] and doc["errors"][0]["file"] == file
                and doc["errors"][0]["stage"] == "discovery" and file.encode() in err, (doc, err))
    bad.unlink()
    (root / "a_test.gr").unlink()
    (root / "src/z_test.gr").unlink()

    section = "usage"
    for invalid in (("--list", "--cover"), ("--list", "--timeout", "10"), ("--list", "--coverprofile", "0.info"),
                    ("--list", "--list"), ("--json", "--json"), ("--exact", "test_bad", "--filter", "test"),
                    ("--exact",), ("--exact", "test_"), ("--exact", "test_bad-name"), ("--exact", "bad"),
                    ("--exact", "test_x", "--exact", "test_x")):
        out, err = cli("test", *invalid, code=2)
        require(not out and b"usage" in err, (invalid, out, err))
    require(not cli("check", "--json", "--json", "main.gr", code=2)[0], "accepted duplicate --json")

    section = "execution"
    old, _ = cli("test", "--filter", "test_score", code=1)
    require(old == (f"PASS {name} test_score\nPASS injected\nFAIL {name} test_score_invalid\n"
                    "passed: 1 failed: 1\n").encode(), old)
    passed, err = report("test", name, "--exact", "test_score")
    require(not err and passed["summary"]["passed"] == 1 and passed["tests"][0]["exitCode"] == 0, passed)
    require(dict(passed["tests"][0], durationMs=None, exitCode=None, status="listed") == rows[0], passed)
    mixed, err = report("test", "--filter", "test_score", code=1)
    require(err == b"PASS injected\n" and [r["exitCode"] for r in mixed["tests"]] == [0, 1], (mixed, err))
    for args in (("--filter", "absent"), ("--exact", "test_score", "--exact", "test_missing")):
        doc, _ = report("test", *args, code=1)
        require(doc["errors"][0]["stage"] == "selection", doc)
    bad.write_text("test_unresolved()=>missing()")
    doc, err = report("test", code=1)
    require(b"E021" in err and doc["errors"][0]["stage"] == "compile" and doc["summary"]["total"] == 2, doc)
    bad.unlink()
    doc, _ = report("test", "--exact", "test_score", code=1, settings=isolated)
    require(doc["errors"][0]["stage"] == "link" and not doc["tests"], doc)
    doc, _ = report("test", "--cover-all", "--exact", "test_score", code=1)
    require(doc["errors"][0]["stage"] == "coverage", doc)
    source.write_bytes(b'import time "std/time"\nimport t "std/test"\n'
                       b'test_late()=>{let paused=time.sleep_ms(4000) ret true}\n'
                       b'test_status()=>{exit(124)}\ntest_assert()=>t.assert(false,"injected")\ntest_after()=>true\n')
    doc, err = report("test", name, "--timeout", "1250", code=1)
    require([(r["status"], r["exitCode"]) for r in doc["tests"]] ==
            [("timeout", None), ("failed", 124), ("failed", 1), ("passed", 0)] and b"T001" in err, (doc, err))

    sample = exe.parent / "examples/strict_scores/library_test.gr"
    if not sample.is_file():
        sample = Path(__file__).resolve().parents[1] / "examples/strict_scores/library_test.gr"
    shutil.copytree(sample.parent, root / "example")
    file = "example/library_test.gr"
    profile = root / "coverage.info"
    cli("test", file, "--coverprofile", profile.name)
    lcov = profile.read_bytes()
    doc, err = report("test", file, "--coverprofile", profile.name, "--cover-min", "100", "--branch-min", "100")
    coverage = doc["coverage"]
    require(not err and doc["summary"]["passed"] == 5 and coverage["lines"] == dict(hit=20, total=20)
            and coverage["branches"] == dict(hit=16, total=16) and profile.read_bytes() == lcov, (doc, err))
    require(set(coverage["files"]["example/library.gr"].values()) == {1}, coverage)
    for flag in ("--cover-min", "--branch-min"):
        partial, _ = report("test", file, "--exact", "test_score", flag, "100", code=1)
        require(partial["errors"][0]["stage"] == "coverage" and partial["summary"]["passed"] == 1
                and partial["coverage"]["lines"]["hit"] < 20, partial)

    section = "check"
    path = root / "检查 file.gr"
    path.write_text("main()=>{}", encoding="utf-8")
    require(report("check", path.name, settings=isolated, tool=bare) ==
            (dict(version=1, ok=True, error="", diagnostics=[]), b""), "clean check failed")
    for prefix, suffix, code, diagnostic, width in (
            ('main()=>{\r\n  print("中😺", ', 'missing())}', 1, "E021", 1),
            ('main()=>{print("😺") ', "😺}", 1, "E001", 2),
            ('main()=>{print("😺")', "", 1, "E003", 0),
            ('add(n)=>n+1\r\nmain()=>{print("中😺", ', 'add("x"))}', 0, "W001", 1)):
        path.write_bytes((prefix + suffix).encode())
        messages = []
        for lang in ("en", "zh"):
            doc, err = report("--lang=" + lang, "check", "--warn-types", path.name, code=code)
            require(not err and len(doc["diagnostics"]) == 1 and not doc["error"], (doc, err))
            d = doc["diagnostics"][0]
            lines = prefix.split("\n")
            messages.append(d.pop("message"))
            expected = dict(code=diagnostic, file=path.name, severity="error" if code else "warning",
                            line=len(lines), column=len(lines[-1]) + 1, byteOffset=len(prefix.encode()),
                            utf16Column=len(lines[-1].encode("utf-16-le")) // 2, utf16Width=width)
            require(d == expected, (d, expected))
        require(messages[0] != messages[1], messages)

    section = "workspace"
    ws = root / "workspace"
    names = fixture(ws, 3, 3)
    order = [names[2], names[0], names[1]]
    (ws / "gora.work").write_text(json.dumps(dict(format=1, members=order)))
    doc, err = report("work", "test", "--list", "--jobs", "3", "--stats", cwd=ws, settings=isolated)
    require([r["member"] for r in doc["tests"]] == [name for name in order for _ in range(3)] and not cache.exists()
            and json.loads(err) == dict(hits=0, misses=0, jobs=3), (err, doc))
    prior = None
    for jobs, hits in ((3, 0), (1, 3)):
        doc, err = report("work", "test", "--jobs", str(jobs), "--stats", "--exact", "test_2", "--exact",
                          "test_1", "--cover-all", "--coverprofile", "work.info", cwd=ws)
        require(json.loads(err) == dict(hits=hits, misses=3-hits, jobs=jobs), err)
        require(doc["summary"]["passed"] == 6 and doc["coverage"]["lines"] == dict(hit=6, total=9), doc)
        for row in doc["tests"]:
            row.pop("durationMs")
            require(row["root"] == row["member"], row)
        current = doc, (ws / "work.info").read_bytes()
        require(prior is None or prior == current, "parallel output changed")
        prior = current
        checks, err = report("work", "--jobs", str(jobs), "check", "--stats", cwd=ws)
        require(json.loads(err) == dict(hits=hits, misses=3-hits, jobs=jobs)
                and [r["member"] for r in checks["checks"]] == order and all(r["ok"] for r in checks["checks"]), checks)
    (ws / "unit0/src/main.gr").write_text('inc(x)=>x+1 main()=>{print(inc("x"))}')
    (ws / "unit1/src/main.gr").write_text("main()=>{print(missing())}")
    doc, err = report("work", "check", "--warn-types", "--jobs", "3", cwd=ws, code=1)
    require(not err and [[d["code"] for d in r["diagnostics"]] for r in doc["checks"]] == [[], ["W001"], ["E021"]]
            and [r["ok"] for r in doc["checks"]] == [True, True, False], (doc, err))
    doc, _ = report("work", "--package", "unit2", "test", "--exact", "test_1", cwd=ws)
    require(len(doc["tests"]) == 1 and doc["tests"][0]["root"] == "unit2", doc)
    (ws / "unit0/tests/all_test.gr").write_text('test_bad()=>{print("fake") ret false}')
    (ws / "unit1/tests/all_test.gr").write_text("test_invalid(x)=>true")
    doc, err = report("work", "test", "--jobs", "3", cwd=ws, code=1)
    require(b"fake" in err and doc["summary"]["failed"] == 1 and doc["errors"][0]["member"] == "unit1", doc)
    doc, err = report("work", "test", "--list", cwd=ws, code=1)
    require(doc["errors"][0]["stage"] == "discovery" and doc["summary"]["total"] == 4, doc)
    (ws / "gora.work").write_text("invalid")
    require(report("work", "test", "--list", cwd=ws, code=1)[0]["errors"][0]["stage"] == "workspace", "bad workspace")
    require(report("work", "check", cwd=ws, code=1)[0]["error"], "invalid workspace not reported")
    return counts


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        print(check_reports(Path(sys.argv[1]).resolve(), Path(folder).resolve() / "report suite", os.environ))
