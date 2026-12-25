"""Exercise the same raw documents through the file and HTTP score examples."""
import argparse
from contextlib import closing
from http.client import HTTPConnection
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from check_http import free_port, service_entry
from check_limits import diagnose
from check_shutdown import service, exited
from diagnostics import INCOMPATIBLE, INT, STRING, runtime_error
from evidence import SUFFIX
from runtime_cases import EMPTY, expect, verify_arch


ROOT = Path(__file__).resolve().parents[1]
VALID = b'{"scores":[80,90,100]}'
LIMIT = 1 << 20
INVALID = {"error": "invalid JSON object or field"}
INTERNAL = {"error": "internal server error"}
UNCHECKED = """total(items) => {
    let~ sum = 0
    loop n in items { sum = sum + n }
    ret sum
}
"""


def issue(field, reason):
    return {"field": field, "error": reason}


def cases(*, strict=False):
    # Preserve bytes: re-encoding inputs would silently remove duplicate keys.
    # Each row has an independent CLI expectation and, when different, an HTTP one.
    missing = issue("scores", "missing or null field")
    duplicate = issue("$", "duplicate JSON key")
    array = issue("scores", "expected array")
    yield "normal", VALID, {"sum": 270}
    yield "empty", b'{"scores":[]}', {"sum": 0}
    yield "bounds", b'{"scores":[0,100,-0]}', {"sum": 100}
    yield "escaped key", br'{"sc\u006fres":[1]}', {"sum": 1}
    yield "missing", b'{}', issue("scores", "missing field"), missing
    yield "null", b'{"scores":null}', issue("scores", "null field"), missing
    yield "negative", b'{"scores":[-1]}', issue("scores[0]", "expected 0..100")
    yield "high", b'{"scores":[100,101]}', issue("scores[1]", "expected 0..100")
    yield "mixed", b'{"scores":[80,"90",100]}', issue("scores[1]", "expected integer")
    yield "first error", b'{"scores":[80,"90",101]}', issue("scores[1]", "expected integer")
    yield "private", b'{"scores":[80,"secret-123",100]}', issue("scores[1]", "expected integer")
    yield "boolean", b'{"scores":[false]}', issue("scores[0]", "expected integer")
    for value in (b'null', b'90.0', b'1e0', b'9223372036854775808', b'{}', b'[0]'):
        yield value.decode(), b'{"scores":[0,' + value + b']}', issue("scores[1]", "expected integer"), INVALID
    yield "duplicate", b'{"scores":[1],"scores":[2]}', duplicate, {"sum": 2}
    yield "escaped duplicate", br'{"scores":[1],"sc\u006fres":[2]}', duplicate, {"sum": 2}
    yield "depth", b'{"scores":' + b'['*64 + b'0' + b']'*64 + b'}', issue("$", "JSON too deep"), INVALID
    yield "root", b'[]', issue("$", "expected object"), INVALID
    yield "syntax", b'{"scores":[1,]}', issue("$", "invalid JSON"), INVALID
    yield "encoding", b'{"scores":["\xff"]}', issue("$", "invalid UTF-8"), INVALID
    # Known limitations of 2.3 request field access, not the strict API's goals.
    yield "string", b'{"scores":""}', array, {"sum": 0}
    for value in (b'1', b'true', b'{}'):
        yield "not array " + value.decode(), b'{"scores":' + value + b'}', array, INTERNAL
    padded = VALID.ljust(LIMIT)
    yield "exact size", padded, {"sum": 270}
    yield "dense", b'{"scores":[' + b'1,' * 524281 + b'1]}', {"sum": 524282}
    if strict:
        yield "root null", b'null', issue("$", "expected object")
        yield "first range", b'{"scores":[101,"x"]}', issue("scores[0]", "expected 0..100")
        yield "other field duplicate", br'{"scores":[],"a":{"k":0,"\u006b":1}}', duplicate
        # A full 1 MiB body with the first error at the last element.
        late = b'{"scores":[' + b'1,' * 524280 + b'"x"]}'
        yield "dense late error", late, issue("scores[524280]", "expected integer")
    yield "too large", padded + b' ', issue("$", "file too large"), {"error": "request body too large"}
    yield "recovery", VALID, {"sum": 270}


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def post(port, raw, status, body, label):
    with closing(HTTPConnection("127.0.0.1", port, timeout=10)) as client:
        client.request("POST", "/scores", raw, {"Content-Type": "application/json"})
        reply = client.getresponse()
        got = reply.read()
        if (reply.status != status or got != encoded(body)
                or reply.getheader("Content-Type") != "application/json; charset=utf-8"):
            raise AssertionError(f"{label}: got {reply.status} {got[:160]!r}, expected {status} {body}")


def check_scores(work, cli, server, port, *, strict=False):
    work.mkdir()
    path = work / "scores.json"
    for args in ([], [path.name, path.name]):
        expect(work, cli, *args, code=2, output=b"usage: scores FILE\n")
    expect(work, cli, path.name, code=1, output=encoded(issue("$", "file not found")) + b"\n")
    total = failures = 0
    with service([server], port, EMPTY) as (proc, stop):
        for label, raw, expected, *override in cases(strict=strict):
            path.write_bytes(raw)
            expect(work, cli, path.name, code=int("error" in expected), output=encoded(expected) + b"\n")
            # The transport, not JSON validation, rejects oversized bodies.
            # Otherwise the strict path must reproduce the CLI's exact JSON.
            http = override[0] if override and (not strict or len(raw) > LIMIT) else expected
            status = 200 if "sum" in http else 400
            if http == INTERNAL:
                status = 500
                failures += 1
            elif len(raw) > LIMIT:
                status = 413
            post(port, raw, status, http, label)
            total += 1
        stop()
        exited(proc, error=runtime_error("library.gr", 11, 5, INCOMPATIBLE) * failures)
    mode = "strict" if strict else "legacy"
    print(f"Verified {total} score documents through CLI and {mode} HTTP, plus usage and missing file")
    return total


def unchecked_service(exe, work):
    port = free_port()
    source = work / "server.gr"
    binary = work / ("unchecked" + SUFFIX)
    source.write_text(UNCHECKED + "app " + str(port) + """ {
    GET "/" => { ret 200 { ready: true } }
    POST "/scores" (req) => { ret 200 { sum: total(req.json.scores) } }
}
""", encoding="utf-8")
    subprocess.run([exe, "build", source, "-o", binary], cwd=work, check=True, timeout=120)
    with service([binary], port, EMPTY) as (proc, stop):
        for raw, status, body in [
            (VALID, 200, {"sum": 270}),
            (b'{"scores":[80,"90",100]}', 500, INTERNAL),
            (b'{}', 400, INVALID),
            (b'{"scores":null}', 400, INVALID),
            (b'{"scores":[]}', 200, {"sum": 0}),
            (b'{"scores":[101]}', 200, {"sum": 101}),
            (b'{"scores":[90.0]}', 400, INVALID),
            (b'{"scores":[1],"scores":[2]}', 200, {"sum": 2}),
            (VALID, 200, {"sum": 270}),
        ]:
            post(port, raw, status, body, f"unchecked {raw!r}")
        stop()
        exited(proc, error=runtime_error(source.name, 3, 33, INT))


def baseline(exe, work):
    # Only run these negative probes on the old SDK. A future release should
    # be free to accept array annotations and infer more element types.
    source = work / "main.gr"
    for text, line, column, reason in [
        ('increment(n) => n + 1\nmain() => { print(increment(args()[0])) }', 1, 19, STRING),
        (UNCHECKED + 'main() => { print(total([80, "90", 100])) }', 3, 33, INT),
    ]:
        source.write_bytes(text.encode())
        expect(work, exe, "check", "--warn-types", source.name)
        expect(work, exe, "run", source.name, "--", "3", env=None, code=1,
               error=runtime_error(source.name, line, column, reason))
    for text, code in [
        ('total(items: #[int]): int => 0 main() => { print(total([80])) }', 'E005'),
        ('import j "std/json" app 80{GET "/"=>{let x=j.#decode("{}") ret 200 {}}}', 'E044'),
    ]:
        prefix, suffix = text.split("#")
        source.write_bytes((prefix + suffix).encode())
        diagnose(exe, work, f"[{code}] main.gr:1:{len(prefix)+1} ".encode(), len(prefix))
    unchecked_service(exe, work)
    print("Verified 2.3 inference, runtime locations, compiler boundaries and unchecked HTTP totals")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--strict", action="store_true", help="check the 2.4 strict request example")
    mode.add_argument("--baseline-2.3", action="store_true", dest="baseline",
                      help="also reproduce the original unvalidated service and 2.3 compiler limits")
    args = parser.parse_args()
    exe = args.compiler.resolve()
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp).resolve()
        staging = work / "staging"
        name = "strict_scores" if args.strict else "scores"
        scores = staging / "examples" / name
        shutil.copytree(ROOT / "examples" / name, scores)
        server, port = service_entry(staging, name + "/server")
        programs = []
        for src in (scores / "main.gr", server):
            binary = work / (src.stem + SUFFIX)
            expect(work, exe, "check", src)
            expect(work, exe, "check", "--warn-types", src)
            subprocess.run([exe, "build", src, "-o", binary], cwd=work, check=True, timeout=120)
            verify_arch(binary)
            programs.append(binary)
        shutil.rmtree(staging)
        check_scores(work / "cases", *programs, port, strict=args.strict)
        if args.baseline:
            baseline(exe, work)


if __name__ == "__main__":
    main()
