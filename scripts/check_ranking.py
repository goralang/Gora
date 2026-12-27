"""Check competition ranks, cutoff ties and partial errors through CLI and HTTP."""

import argparse
from pathlib import Path
import random
import tempfile

from check_http import service_entry
from check_inventory import INTEGER, MISSING, OBJECT, issue
from check_receiving import MAX, group, report
from check_telemetry import LIMIT, check_batches, check_sensor_tests, encoded
from evidence import SUFFIX
from runtime_cases import expect, verify_arch


def ranked(batch, limit=10):
    # Independent definition. Rank counts strictly greater totals. Use
    # first-row offsets to break ties even when keys are in reverse order.
    groups = batch["groups"]
    result = {k: v for k, v in batch.items() if k != "groups"}
    places = [dict(g, rank=1 + sum(h["quantity"] > g["quantity"] for h in groups)) for g in groups]
    result["leaders"] = sorted((p for p in places if p["rank"] <= limit), key=lambda p: (p["rank"], p["first"]))
    return dict(result, limit=limit)


def cases(src):
    sample = (src / "rank.json").read_bytes()
    valid = (src / "rank-valid.json").read_bytes()
    assert sample.replace(b"-1", b"8") == valid
    groups = [group("泵😀", 0, 7, 2), group("B", 1, 5), group("A", 2, 5)]
    partial = ranked(report(6, [*groups, group("D", 5)], [issue(4, "quantity", "negative quantity")]), 2)
    complete = ranked(report(6, [*groups, group("C", 4, 8), group("D", 5)]), 2)
    yield sample, partial
    yield valid, complete
    yield b'{"rows":[]}', ranked(report(0))
    yield b'{"rows":[null,{}]}', ranked(report(2, issues=[issue(0, "$", OBJECT), issue(1, "sku", MISSING)]))
    yield b'{"rows":[{"sku":"x","quantity":-1},{"sku":"y"},{"sku":"x"}],"limit":1}', ranked(
        report(3, [group("y", 1), group("x", 2)], [issue(0, "quantity", "negative quantity")]), 1)
    yield encoded(dict(rows=[dict(sku="X", quantity=q) for q in (MAX - 1, 2, 1)])), ranked(
        report(3, [group("X", 0, MAX, 2)], [issue(1, "quantity", "total overflow")]))
    for token, reason in [
        ("-1", "limit must be between 1 and 1024"), ("0", "limit must be between 1 and 1024"),
        ("1025", "limit must be between 1 and 1024"), ("9223372036854775808", "integer overflow"),
        ("null", INTEGER), ("true", INTEGER), ('"1"', INTEGER), ("1e0", INTEGER),
        ("1.0", INTEGER), ("[]", INTEGER), ("{}", INTEGER),
    ]:
        yield b'{"rows":[],"limit":' + token.encode() + b'}', {"error": reason}
    for raw, reason in [
        (b"[]", OBJECT), (b"null", OBJECT), (b"{}", MISSING),
        (b'{"rows":null}', "expected JSON array"), (b'{"rows":{}}', "expected JSON array"),
        (b'{"rows":[],"limt":1}', "unexpected ranking field"),
        (b'{"rows":[], "limit":false, "":1}', "unexpected ranking field"),
        (b"", "invalid JSON"), (b"{", "invalid JSON"), (b'{"rows":["\xff"]}', "invalid UTF-8"),
        (br'{"rows":[],"ro\u0077s":[]}', "duplicate JSON key"),
        (b'{"rows":[],"limit":2,"limit":3}', "duplicate JSON key"),
        (b'{"rows":' + b"[" * 64 + b"]" * 64 + b"}", "JSON too deep"),
        (encoded(dict(rows=[None] * 1025)), "too many rows"),
    ]:
        yield raw, {"error": reason}
    for limit in (1, 2, 3, 4, 10, 1024):
        keys = ["b", "a", "\0", "😀", "A", "é", "é", "Z", "z", "x", "X", " "]
        amounts = [3, 3, 0, 4, 2, 2, 0, 1, 1, 1, 1, 1]
        rows = [dict(sku=s, quantity=q) for s, q in zip(keys, amounts, strict=True)]
        expected = [group(s, i, amounts[i]) for i, s in enumerate(keys)]
        yield encoded(dict(rows=rows, limit=limit)), ranked(report(len(rows), expected), limit)
    n = 1024
    rng = random.Random(210)
    for amounts in ([0] * n, list(range(n)), list(reversed(range(n))), [rng.randrange(16) for _ in range(n)]):
        for limit in (1, 63, 1024):
            rows = [dict(sku=str(i), quantity=q) for i, q in enumerate(amounts)]
            expected = [group(str(i), i, q) for i, q in enumerate(amounts)]
            yield encoded(dict(rows=rows, limit=limit)), ranked(report(n, expected), limit)
    yield encoded(dict(rows=[dict(sku="x")] * n)), ranked(report(n, [group("x", 0, n, n)]))
    yield sample.ljust(LIMIT), partial
    yield valid.ljust(LIMIT + 1), {"error": "file too large"}
    yield valid, complete


def check_ranking(work, cli, server, port, src):
    return check_batches(work, cli, server, port, "rank", cases(src), route="/rank")


def check_rank_tests(exe, src, work, env):
    return check_sensor_tests(exe, src, work, env, cases=22, lines=68, branches=56,
                              files=("library.gr", "ranking.gr"), folder=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    args = parser.parse_args()
    exe = args.compiler.resolve()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        src = Path(__file__).resolve().parents[1] / "examples/receiving"
        print(check_rank_tests(exe, src, root / "examples/receiving", None))
        entry, port = service_entry(root, "receiving/rank_server")
        cli, server = root / ("cli" + SUFFIX), root / ("server" + SUFFIX)
        for source, binary in [(entry.with_name("rank.gr"), cli), (entry, server)]:
            expect(root, exe, "build", source, "-o", binary, env=None)
            verify_arch(binary)
        check_ranking(root / "requests", cli, server, port, src)
