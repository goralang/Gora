"""Run identical sensor batches through the installed CLI and HTTP example."""
import argparse
from contextlib import closing
from http.client import HTTPConnection
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from check_http import service_entry
from check_shutdown import exited, service
from evidence import SUFFIX
from runtime_cases import EMPTY, expect, verify_arch


LIMIT = 1 << 20
VALID = ('{"ids":[10,11,12,13],"labels":["A","B","泵😀","D"],'
         '"celsius":[79.25,106,80,81.5],"enabled":[true,false,true,true]}').encode()
ALERTS = dict(ids=[12, 13], labels=["泵😀", "D"], celsius=[80.0, 81.5])
EMPTY_RESULT = dict(ids=[], labels=[], celsius=[])


def encoded(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def cases():
    yield VALID, ALERTS
    yield VALID.replace(b'80,81.5', b'8e1,8.15e1'), ALERTS
    yield b'{"ids":[],"labels":[],"celsius":[],"enabled":[]}', EMPTY_RESULT
    yield VALID.replace(b'80,81.5', b'-0.0,79.999'), EMPTY_RESULT
    yield VALID.replace(b'79.25', b'5e-324'), ALERTS
    yield VALID.replace(b'10,11', b'-9223372036854775808,9223372036854775807'), ALERTS
    for raw, reason in [
        (b'null', 'expected JSON object'), (b'[]', 'expected JSON object'),
        (b'{}', 'ids: missing JSON field'), (b'{"ids":null}', 'ids: expected JSON array'),
        (b'{"ids":42}', 'ids: expected JSON array'),
        (b'{"ids":[]}', 'labels: missing JSON field'),
        (b'{"ids":[],"labels":[]}', 'celsius: missing JSON field'),
        (b'{"ids":[],"labels":[],"celsius":[]}', 'enabled: missing JSON field'),
        (b'{"ids":[1.0]}', 'ids: at index 0: expected JSON integer'),
        (b'{"ids":[2,3,1e0]}', 'ids: at index 2: expected JSON integer'),
        (b'{"ids":[1,null,"private"]}', 'ids: at index 1: expected JSON integer'),
        (b'{"ids":[[2]]}', 'ids: at index 0: expected JSON integer'),
        (b'{"ids":[0,9223372036854775808]}', 'ids: at index 1: integer overflow'),
        (VALID.replace(b'"B"', b'false'), 'labels: at index 1: expected JSON string'),
        (VALID.replace(b'106', b'9007199254740993'), 'celsius: at index 1: inexact integer'),
        (VALID.replace(b'106', b'-9223372036854775809'), 'celsius: at index 1: integer overflow'),
        (VALID.replace(b'106', b'1e309'), 'celsius: at index 1: float overflow'),
        (VALID.replace(b'106', b'1e-4000'), 'celsius: at index 1: float underflow'),
        (VALID.replace(b'106', b'"private"'), 'celsius: at index 1: expected JSON number'),
        (VALID.replace(b'true,true', b'0,"secret"'), 'enabled: at index 2: expected JSON boolean'),
        (VALID.replace(b'true,true', b'true'), 'column lengths differ'),
        (VALID.replace(b'10,11,', b''), 'column lengths differ'),
        (VALID.replace(b'"A",', b''), 'column lengths differ'),
        (VALID.replace(b'106,', b''), 'column lengths differ'),
        (b'{', 'invalid JSON'), (b'{"ids":"\xff"}', 'invalid UTF-8'),
        (br'{"ids":[],"\u0069ds":[]}', 'duplicate JSON key'),
        (b'{"ids":[' + b'1,' * 4096 + b'1]}', 'ids: too many rows'),
        (b'{"ids":[' + b'1,' * 4095 + b'false]}', 'ids: at index 4095: expected JSON integer'),
    ]:
        yield raw, dict(error=reason)
    # At the row limit keep the first and last enabled readings, in order.
    n = 4096
    yield encoded(dict(ids=list(range(n)), labels=["ok"] * n, celsius=[80] * n,
                       enabled=[True] + [False] * (n - 2) + [True])), dict(
                           ids=[0, n - 1], labels=["ok", "ok"], celsius=[80.0, 80.0])
    # A compact, valid 1 MiB document should fail before materializing
    # the oversized float column. Follow it with a normal request.
    dense = b'{"ids":[],"labels":[],"celsius":[' + b'1,' * 524202 + b'2],"enabled":[]}'
    yield dense.ljust(LIMIT), dict(error='celsius: too many rows')
    yield VALID.ljust(LIMIT), ALERTS
    yield VALID.ljust(LIMIT + 1), dict(error='file too large')
    yield VALID, ALERTS


def check_telemetry(work, cli, server, port):
    return check_batches(work, cli, server, port, "telemetry", cases())


def check_batches(work, cli, server, port, name, inputs, *, route="/alerts"):
    work.mkdir()
    path = work / "batch.json"
    for args in ([], [path.name, path.name]):
        expect(work, cli, *args, code=2, output=f"usage: {name} FILE\n".encode())
    expect(work, cli, path.name, code=1, output=b'{"error":"file not found"}\n')
    with service([server], port, EMPTY) as (proc, stop):
        for count, (raw, body) in enumerate(inputs, 1):
            path.write_bytes(raw)
            status = 400 if "error" in body else 422 if body.get("issues") else 200
            expect(work, cli, path.name, code=int(status != 200), output=encoded(body) + b"\n")
            if len(raw) > LIMIT:
                status, body = 413, dict(error="request body too large")
            with closing(HTTPConnection("127.0.0.1", port, timeout=10)) as client:
                client.request("POST", route, raw, {"Content-Type": "application/json"})
                reply = client.getresponse()
                got = reply.read()
                if (reply.status != status or got != encoded(body)
                        or reply.getheader("Content-Type") != "application/json; charset=utf-8"):
                    raise AssertionError((count, status, body, reply.status, got[:200]))
        stop()
        exited(proc)
    print(f"Verified {count} {name} inputs through CLI and HTTP", flush=True)
    return count


def check_sensor_tests(exe, src, work, env, *, cases=7, lines=41, branches=42,
                       files=("library.gr",), folder=False):
    shutil.copytree(src, work)
    targets = [] if folder else ["library_test.gr"]
    run = subprocess.run([exe, "test", *targets, "--cover", "--cover-min", "100",
                          "--branch-min", "100", "--json"], cwd=work, env=env,
                         capture_output=True, timeout=120)
    if run.returncode or run.stderr:
        raise AssertionError((run.returncode, run.stdout[:500], run.stderr[:500]))
    report = json.loads(run.stdout)
    cov = report["coverage"]
    if (report["summary"] != dict(total=cases, passed=cases, failed=0, timeout=0, errors=0)
            or cov["lines"] != dict(hit=lines, total=lines) or cov["branches"] != dict(hit=branches, total=branches)
            or tuple(cov["files"]) != files):
        raise AssertionError(report)
    return [report["summary"]["passed"], cov["lines"]["hit"], cov["branches"]["hit"]]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    args = parser.parse_args()
    exe = args.compiler.resolve()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        src = Path(__file__).resolve().parents[1] / "examples/telemetry"
        print(check_sensor_tests(exe, src, root / "examples/telemetry", None))
        entry, port = service_entry(root, "telemetry/server")
        cli, server = root / ("cli" + SUFFIX), root / ("server" + SUFFIX)
        for source, binary in [(entry.with_name("main.gr"), cli), (entry, server)]:
            expect(root, exe, "build", source, "-o", binary, env=None)
            verify_arch(binary)
        check_telemetry(root / "requests", cli, server, port)
