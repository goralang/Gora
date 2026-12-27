"""Compare the receiving CLI and HTTP report, including order and rejected lines."""
import argparse
from pathlib import Path
import tempfile

from check_http import service_entry
from check_inventory import INTEGER, MISSING, OBJECT, STRING, issue
from check_telemetry import LIMIT, check_batches, check_sensor_tests, encoded
from evidence import SUFFIX
from runtime_cases import expect, verify_arch


def group(sku, first, quantity=1, lines=1):
    return dict(sku=sku, first=first, lines=lines, quantity=quantity)


def report(received, groups=(), issues=()):
    accepted = sum(item["lines"] for item in groups)
    assert accepted + len(issues) == received
    return dict(received=received, accepted=accepted, distinct=len(groups), groups=list(groups),
                issues=list(issues))


MAX = (1 << 63) - 1
PUMP = group("泵😀", 0, 5, 2)
SAMPLE = report(5, [PUMP, group("A", 2), group("B", 4, 0)], [issue(1, "quanity", "unexpected field")])
VALID = report(5, [PUMP, group("B", 1, 4, 2), group("A", 2)])


def cases(src):
    sample = (src / "sample.json").read_bytes()
    valid = (src / "valid.json").read_bytes()
    assert sample.replace(b"quanity", b"quantity") == valid
    yield sample, SAMPLE
    yield valid, VALID
    yield b"[]", report(0)
    yield b'[{"sku":"A"}]', report(1, [group("A", 0)])
    yield br'[{"sku":"a"},{"sk\u0075":"\u0061","quantity":-0}]', report(2, [group("a", 0, 1, 2)])
    # Source order matters. Do not sort the object keys when constructing the wire bytes.
    yield b'[{"z":1,"a":null},{"sku":null,"":2},{"quantity":-1,"extra":3}]', report(3, issues=[
        issue(i, key, "unexpected field") for i, key in enumerate(("z", "", "extra"))])
    labels = ["count", "keys", "value", "tag", "A", "a", " a ", "a\x00", "é", "é", "中😀", 'a".b']
    yield encoded([dict(sku=s) for s in labels * 2]), report(
        len(labels) * 2, [group(s, i, 2, 2) for i, s in enumerate(labels)])
    yield encoded([dict(sku="A", quantity=n) for n in (MAX - 1, 2, 1, 0, 1)]), report(
        5, [group("A", 0, MAX, 3)], [issue(i, "quantity", "total overflow") for i in (1, 4)])
    yield encoded([dict(sku=s, quantity=MAX) for s in ("A", "B")]), report(
        2, [group("A", 0, MAX), group("B", 1, MAX)])
    for row in [None, "private", 0, False, 1.5, [], [1]]:
        yield encoded([row]), report(1, issues=[issue(0, "$", OBJECT)])
    yield b'[{}]', report(1, issues=[issue(0, "sku", MISSING)])
    for field, token, reason in [
        ("sku", '""', "empty SKU"), ("sku", "null", STRING), ("sku", "5", STRING),
        ("sku", "[]", STRING), ("sku", "true", STRING), ("sku", "{}", STRING),
        ("quantity", "-1", "negative quantity"), ("quantity", "1.0", INTEGER),
        ("quantity", "1e0", INTEGER), ("quantity", '"private"', INTEGER),
        ("quantity", "false", INTEGER), ("quantity", "[]", INTEGER), ("quantity", "{}", INTEGER),
        ("quantity", "null", INTEGER), ("quantity", "9223372036854775808", "integer overflow"),
        ("quantity", "-9223372036854775809", "integer overflow"),
    ]:
        start = "" if field == "sku" else '"sku":"A",'
        raw = ('[{"sku":"A"},{' + start + '"' + field + '":' + token + '},{"sku":"A"}]').encode()
        yield raw, report(3, [group("A", 0, 2, 2)], [issue(1, field, reason)])
    for raw, reason in [
        (b"{}", "expected JSON array"), (b"null", "expected JSON array"),
        (b"false", "expected JSON array"), (b"", "invalid JSON"), (b"[", "invalid JSON"),
        (br'[{"sku":"\ud800"}]', "invalid JSON"), (b'[{"sku":"\xff"}]', "invalid UTF-8"),
        (br'[{"sku":"A","sk\u0075":"B"}]', "duplicate JSON key"),
        (b'[' * 65 + b']' * 65, "JSON too deep"),
        (b"[" + b"0," * 1024 + b"0]", "too many rows"),
        ((b"[" + b"0," * 524280 + b"1]").ljust(LIMIT), "too many rows"),
    ]:
        yield raw, {"error": reason}
    n = 1024
    yield encoded([dict(sku="A")] * n), report(n, [group("A", 0, n, n)])
    yield encoded([dict(sku=str(i)) for i in range(n)]), report(n, [group(str(i), i) for i in range(n)])
    yield encoded([dict(sku="A", quantity=MAX)] * n), report(n, [group("A", 0, MAX)], [
        issue(i, "quantity", "total overflow") for i in range(1, n)])
    yield encoded([None] * (n - 1) + [dict(sku="A")]), report(
        n, [group("A", n - 1)], [issue(i, "$", OBJECT) for i in range(n - 1)])
    yield sample.ljust(LIMIT), SAMPLE
    yield valid.ljust(LIMIT + 1), {"error": "file too large"}
    yield valid, VALID


def check_receiving(work, cli, server, port, src):
    return check_batches(work, cli, server, port, "receiving", cases(src), route="/summarize")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    args = parser.parse_args()
    exe = args.compiler.resolve()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        src = Path(__file__).resolve().parents[1] / "examples/receiving"
        print(check_sensor_tests(exe, src, root / "examples/receiving", None, cases=10, lines=41, branches=28))
        entry, port = service_entry(root, "receiving/server")
        cli, server = root / ("cli" + SUFFIX), root / ("server" + SUFFIX)
        for source, binary in [(entry.with_name("main.gr"), cli), (entry, server)]:
            expect(root, exe, "build", source, "-o", binary, env=None)
            verify_arch(binary)
        check_receiving(root / "requests", cli, server, port, src)
