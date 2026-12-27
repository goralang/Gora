"""Check every reported field and original row position in both transports."""
import argparse
from pathlib import Path
import tempfile

from check_http import service_entry
from check_telemetry import LIMIT, check_batches, check_sensor_tests, encoded
from evidence import SUFFIX
from runtime_cases import expect, verify_arch


def item(row, sku, label=None, quantity=1, kg=0.0, active=True):
    return dict(row=row, sku=sku, label=sku if label is None else label,
                quantity=quantity, kg=kg, active=active)


def issue(row, field, reason):
    return dict(row=row, field=field, reason=reason)


def report(received, valid=(), issues=()):
    return dict(received=received, valid=list(valid), issues=list(issues))


MISSING = "missing JSON field"
OBJECT = "expected JSON object"
STRING = "expected JSON string"
INTEGER = "expected JSON integer"
NUMBER = "expected JSON number"
BOOL = "expected JSON boolean"
A = item(0, "A1", "泵😀", kg=2.5)
C = item(2, "C3", quantity=0, active=False)
SAMPLE = report(4, [A, C], [issue(1, "quantity", "negative quantity"),
                            issue(1, "active", BOOL), issue(3, "sku", MISSING)])
VALID = report(4, [A, item(1, "B2", quantity=2), C, item(3, "D4")])


def cases(src):
    sample = (src / "sample.json").read_bytes()
    valid = (src / "valid.json").read_bytes()
    yield sample, SAMPLE
    yield valid, VALID
    yield b"[]", report(0)
    yield b'[{"sku":"A"}]', report(1, [item(0, "A")])
    yield b'[{"sku":"A","label":"","quantity":0,"kg":0,"active":false,"extra":null}]', report(
        1, [item(0, "A", "", 0, 0.0, False)])
    yield br'[{"sk\u0075":"\u6cf5\ud83d\ude00","kg":2.5e1}]', report(
        1, [item(0, "泵😀", kg=25.0)])
    yield b'[{"sku":"A","quantity":9223372036854775807,"kg":9007199254740992}]', report(
        1, [item(0, "A", quantity=(1 << 63) - 1, kg=float(1 << 53))])
    for row in [None, "private", 0, False, 1.5, [], [1]]:
        yield encoded([row]), report(1, issues=[issue(0, "$", OBJECT)])
    yield b'[{}]', report(1, issues=[issue(0, "sku", MISSING)])
    for field, token, reason in [
        ("sku", '""', "empty SKU"), ("sku", "null", STRING), ("sku", "5", STRING),
        ("label", "true", STRING), ("label", "null", STRING), ("label", "[]", STRING),
        ("quantity", "-1", "negative quantity"), ("quantity", "1.0", INTEGER),
        ("quantity", "1e0", INTEGER), ("quantity", '"private"', INTEGER),
        ("quantity", "null", INTEGER), ("quantity", "9223372036854775808", "integer overflow"),
        ("quantity", "-9223372036854775809", "integer overflow"),
        ("kg", "-0.25", "negative weight"), ("kg", "9007199254740993", "inexact integer"),
        ("kg", "9223372036854775808", "integer overflow"), ("kg", "null", NUMBER),
        ("kg", "false", NUMBER), ("kg", "{}", NUMBER), ("kg", '"1"', NUMBER),
        ("active", "0", BOOL), ("active", '"true"', BOOL), ("active", "null", BOOL),
    ]:
        start = "" if field == "sku" else '"sku":"B",'
        raw = ('[{"sku":"A"},{' + start + '"' + field + '":' + token + '},{"sku":"C"}]').encode()
        yield raw, report(3, [item(0, "A"), item(2, "C")], [issue(1, field, reason)])
    for raw, reason in [
        (b"{}", "expected JSON array"), (b"null", "expected JSON array"),
        (b"false", "expected JSON array"), (b"", "invalid JSON"), (b"[", "invalid JSON"),
        (br'[{"sku":"\ud800"}]', "invalid JSON"), (b'[{"sku":"\xff"}]', "invalid UTF-8"),
        (br'[{"sku":"A","sk\u0075":"B"}]', "duplicate JSON key"),
        (b'[' * 65 + b']' * 65, "JSON too deep"),
        (b"[0," + b"0," * 1023 + b"0]", "too many rows"),
        ((b"[" + b"0," * 524280 + b"1]").ljust(LIMIT), "too many rows"),
    ]:
        yield raw, {"error": reason}
    n = 1024
    yield encoded([dict(sku="A")] * n), report(n, [item(i, "A") for i in range(n)])
    bad = dict(sku="", label=0, quantity=False, kg=None, active="private")
    fields = [("sku", "empty SKU"), ("label", STRING), ("quantity", INTEGER), ("kg", NUMBER), ("active", BOOL)]
    yield encoded([bad] * n), report(n, issues=[issue(i, k, e) for i in range(n) for k, e in fields])
    yield encoded([None] * (n - 1) + [dict(sku="A")]), report(
        n, [item(n - 1, "A")], [issue(i, "$", OBJECT) for i in range(n - 1)])
    yield sample.ljust(LIMIT), SAMPLE
    yield valid.ljust(LIMIT + 1), {"error": "file too large"}
    yield valid, VALID


def check_inventory(work, cli, server, port, src):
    return check_batches(work, cli, server, port, "inventory", cases(src), route="/validate")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    args = parser.parse_args()
    exe = args.compiler.resolve()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        src = Path(__file__).resolve().parents[1] / "examples/inventory"
        print(check_sensor_tests(exe, src, root / "examples/inventory", None, cases=8, lines=40, branches=26))
        entry, port = service_entry(root, "inventory/server")
        cli, server = root / ("cli" + SUFFIX), root / ("server" + SUFFIX)
        for source, binary in [(entry.with_name("main.gr"), cli), (entry, server)]:
            expect(root, exe, "build", source, "-o", binary, env=None)
            verify_arch(binary)
        check_inventory(root / "requests", cli, server, port, src)
