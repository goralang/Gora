"""Pass the same row documents through the installed CLI and HTTP examples."""
import argparse
from pathlib import Path
import tempfile

from check_http import service_entry
from check_telemetry import LIMIT, check_batches, check_sensor_tests, encoded
from evidence import SUFFIX
from runtime_cases import expect, verify_arch


FIRST = dict(id=12, label="泵😀", celsius=80.0, enabled=True)
SECOND = dict(id=13, label="D", celsius=81.5, enabled=True)
SAMPLE = dict(received=4, alerts=[FIRST, SECOND])
SINGLE = b'{"id":13,"label":"D","celsius":81.5,"enabled":true}'


def cases(sample):
    yield sample, SAMPLE
    yield b'[]', dict(received=0, alerts=[])
    yield b'[' + SINGLE + b']', dict(received=1, alerts=[SECOND])
    yield encoded([FIRST, SECOND, FIRST]), dict(received=3, alerts=[FIRST, SECOND, FIRST])
    yield encoded([dict(FIRST, enabled=False), dict(SECOND, celsius=79.99)]), dict(received=2, alerts=[])
    yield br'[{"\u0069d":12,"label":"\u6cf5\ud83d\ude00","celsius":8e1,"enabled":true,"extra":null}]', dict(
        received=1, alerts=[FIRST])
    limits = [dict(FIRST, id=-(1 << 63), label=""), dict(SECOND, id=(1 << 63) - 1, label="a\nb")]
    yield encoded(limits), dict(received=2, alerts=limits)
    yield b'[' + SINGLE.replace(b'81.5', b'5e-324') + b']', dict(received=1, alerts=[])
    for raw, reason in [
        (b'{}', 'expected JSON array'), (b'null', 'expected JSON array'),
        (b'42', 'expected JSON array'), (b'[false]', 'row 0: expected JSON object'),
        (b'[[]]', 'row 0: expected JSON object'), (b'[{}]', 'row 0: id: missing JSON field'),
        (b'[{"id":1}]', 'row 0: label: missing JSON field'),
        (b'[{"id":1,"label":"ok"}]', 'row 0: celsius: missing JSON field'),
        (b'[{"label":"ok","id":1,"celsius":0}]', 'row 0: enabled: missing JSON field'),
        (b'[{"id":1.0}]', 'row 0: id: expected JSON integer'),
        (b'[{"id":1e0}]', 'row 0: id: expected JSON integer'),
        (b'[{"id":"secret"}]', 'row 0: id: expected JSON integer'),
        (b'[{"id":null}]', 'row 0: id: expected JSON integer'),
        (b'[{"id":9223372036854775808}]', 'row 0: id: integer overflow'),
        (b'[{"id":-9223372036854775809}]', 'row 0: id: integer overflow'),
        (br'[{"id":1,"\u0069d":2}]', 'duplicate JSON key'),
        (br'[{"id":1,"label":"\ud800"}]', 'invalid JSON'),
        (b'[', 'invalid JSON'), (b'[{"label":"\xff"}]', 'invalid UTF-8'),
    ]:
        yield raw, dict(error=reason)
    # First failing row and field win. A disabled row is still validated.
    for before, after, reason in [
        (b'"D"', b'null', 'label: expected JSON string'),
        (b'"D"', b'false', 'label: expected JSON string'),
        (b'"D"', b'{}', 'label: expected JSON string'),
        (b'81.5', b'9007199254740993', 'celsius: inexact integer'),
        (b'81.5', b'9223372036854775808', 'celsius: integer overflow'),
        (b'81.5', b'1e309', 'celsius: float overflow'),
        (b'81.5', b'1e-4000', 'celsius: float underflow'),
        (b'81.5', b'"secret"', 'celsius: expected JSON number'),
        (b'81.5', b'[]', 'celsius: expected JSON number'),
        (b'81.5,"enabled":true', b'null,"enabled":false', 'celsius: expected JSON number'),
        (b'true', b'0', 'enabled: expected JSON boolean'),
        (b'true', b'"false"', 'enabled: expected JSON boolean'),
        (b'true', b'null', 'enabled: expected JSON boolean'),
    ]:
        raw = b'[' + SINGLE + b',' + SINGLE.replace(before, after) + b',null]'
        yield raw, dict(error='row 1: ' + reason)
    n = 4096
    yield b'[' + (SINGLE + b',') * (n - 1) + SINGLE + b']', dict(received=n, alerts=[SECOND] * n)
    yield b'[' + (SINGLE + b',') * (n - 1) + b'{}]', dict(error='row 4095: id: missing JSON field')
    yield b'[' + (SINGLE + b',') * n + b'{}]', dict(error='too many rows')
    yield (b'[' + b'0,' * 524280 + b'1]').ljust(LIMIT), dict(error='too many rows')
    yield sample.ljust(LIMIT), SAMPLE
    yield sample.ljust(LIMIT + 1), dict(error='file too large')
    yield sample, SAMPLE


def check_readings(work, cli, server, port, sample):
    return check_batches(work, cli, server, port, "readings", cases(sample.read_bytes()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    args = parser.parse_args()
    exe = args.compiler.resolve()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        src = Path(__file__).resolve().parents[1] / "examples/readings"
        print(check_sensor_tests(exe, src, root / "examples/readings", None, lines=27, branches=28))
        entry, port = service_entry(root, "readings/server")
        cli, server = root / ("cli" + SUFFIX), root / ("server" + SUFFIX)
        for source, binary in [(entry.with_name("main.gr"), cli), (entry, server)]:
            expect(root, exe, "build", source, "-o", binary, env=None)
            verify_arch(binary)
        check_readings(root / "requests", cli, server, port, src / "sample.json")
