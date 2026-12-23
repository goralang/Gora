"""Pure operations fold identically. Request effects must run only at execution."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
from http.client import HTTPConnection
import json
import re
import subprocess
import sys
import time

from check_http import free_port
from check_http_stats import blocked_log
from check_language import compare, errors
from check_limits import diagnose
from check_shutdown import service
from runtime_cases import EMPTY


PURE = '''import m "std/math"
import t "std/time"
import n "std/num"
value(r)=>{r ? {ok(x)=>ret x err(e)=>ret e}}
'''
PAIRS = [
    ("t.format_utc(0)", "1970-01-01T00:00:00.000Z"),
    ("t.format_utc(-1)", "1969-12-31T23:59:59.999Z"),
    ("t.format_utc(-62135596800000)", "0001-01-01T00:00:00.000Z"),
    ("t.format_utc(253402300799999)", "9999-12-31T23:59:59.999Z"),
    ("t.format_utc(-62135596800001)", "timestamp out of range"),
    ("t.format_utc(253402300800000)", "timestamp out of range"),
    ('t.parse_utc("2000-02-29T12:34:56.789Z")', 951827696789),
    ('t.parse_utc("1969-12-31T23:59:59.999Z")', -1),
    ('t.parse_utc("1900-02-29T00:00:00.000Z")', "invalid UTC timestamp"),
    ('t.parse_utc("2024-02-29T23:59:60.000Z")', "invalid UTC timestamp"),
    ('t.parse_utc("2024-01-01T00:00:00.000+08:00")', "invalid UTC timestamp"),
    ('t.parse_utc("0000-01-01T00:00:00.000Z")', "invalid UTC timestamp"),
    ("m.abs(-9223372036854775808)", "integer overflow"),
    ("m.abs(-9007199254740993)", 9007199254740993),
    ("m.min(9007199254740993,9007199254740994)", 9007199254740993),
    ("m.max(-2,3)", 3), ("m.min(1,1.0)", "different numeric types"),
    ("m.clamp(1.0,0.0,-0.0)", -0.0), ("m.clamp(0.25,0.5,1.0)", 0.5), ("m.clamp(10,3,2)", "invalid clamp range"),
    ("m.sqrt(-1.0)", "negative square root"), ("m.sqrt(2.0)", 1.4142135623730951),
    ("m.ceil(1.1)", 2.0), ("m.floor(-1.1)", -2.0),
    ("m.round(-1.5)", -2.0), ("m.round(0.5)", 1.0),
    ("m.powi(-2.0,-3)", -0.125), ("m.powi(0.0,-1)", "division by zero"),
    ("m.powi(-1.0,-9223372036854775808)", 1.0),
    ("m.powi(2.0,1024)", "float overflow"), ("m.powi(2.0,-1075)", "float underflow"),
]
ZERO = [
    ("m.abs(-0.0)", 0), ("m.ceil(-0.25)", -(1 << 63)), ("m.sqrt(-0.0)", -(1 << 63)),
    ("m.min(0.0,-0.0)", -(1 << 63)), ("m.max(-0.0,0.0)", 0),
]
BAD = [
    ("E014", 'import m "std/math" main()=>{print(m.sqrt(#1))}'),
    ("E014", 'import t "std/time" main()=>{print(t.format_utc(#false))}'),
    ("E014", 'import r "std/random" main()=>{print(r.below(#1.0))}'),
    ("E014", 'import l "std/log" main()=>{print(l.access("done",#"200"))}'),
    ("E022", 'import r "std/random" main()=>{print(r.#unit(1))}'),
    ("E044", 'import t "std/time" let x=t.#unix_ms() app 80{GET "/"=>{ret 200 {}}}'),
    ("E044", 'import r "std/random" let x=r.#unit() app 80{GET "/"=>{ret 200 {}}}'),
    ("E044", 'import l "std/log" let x=l.#info("bad",none) app 80{GET "/"=>{ret 200 {}}}'),
    ("E044", 'import t "std/time" app 80{GET "/"=>{let x=t.#sleep_ms(1) ret 200 {}}}'),
    ("E044", 'import r "std/random" app 80{GET "/"=>{let x=r.#bytes(1) ret 200 {}}}'),
    ("E099", 'import l "std/log" main()=>{print(l.warn(#"bad\\nname",none))}'),
    ("E099", 'import l "std/log" main()=>{print(l.info(#"",none))}'),
    ("E099", 'import l "std/log" main()=>{print(l.error(#"' + "a"*65 + '",none))}'),
    ("E099", 'import l "std/log" app 80{GET "/:id"(r)=>{let x=l.info(r.#id,none) ret 200 {}}}'),
]

CLI = '''import t "std/time"
import l "std/log"
import r "std/random"
v(resultValue)=>{resultValue ? {ok(x)=>ret x err(e)=>ret e}}
main()=>{
    let start=v(t.monotonic_ms())
    print(t.sleep_ms(2),v(t.monotonic_ms())>=start,v(t.unix_ms()))
    print(t.sleep_ms(-1),t.sleep_ms(60001),l.access("cli",200))
    print(r.below(0),r.below(-1),r.hex(0),r.bytes(4097))
    print(len(v(r.bytes(4096))),len(v(r.hex(4096))),v(r.below(1)))
    print(l.warn("''' + "e"*64 + '''","secret\\\\nvalue"))
    loop i in split("x,x,x,x,x,x,x,x",","){
        print(v(r.below(9223372036854775807)),v(r.unit()),v(r.hex(16)))
    }
}'''

BUDGET = '''import l "std/log"
import r "std/random"
import t "std/time"
app PORT {
    GET "/" => {ret 200 {ready:true}}
    GET "/clock" => {
        t.unix_ms() ? {ok(v)=>ret 200 {now:v} err(e)=>ret 503 {error:e}}
    }
    GET "/random" => {
        let ch=chan()
        go {
            r.hex(4096) ? {ok(x)=>{ch <- len(x)} err(e)=>{ch <- 0}}
        }
        let count= <-ch
        r.unit() ? {ok(x)=>ret 500 {} err(e)=>ret 200 {size:count,error:e}}
    }
    GET "/status" => {
        l.access("invalid",600) ? {ok(x)=>ret 500 {} err(e)=>ret 200 {error:e}}
    }
    GET "/logs" => {
        loop i in "12345678901234567" {
            l.info("sample.hit",none) ? {ok(x)=>{} err(e)=>ret 200 {error:e}}
        }
        ret 500 {}
    }
}'''


def request(port, path, body=None):
    with closing(HTTPConnection("127.0.0.1", port, timeout=5)) as client:
        client.request("POST" if body else "GET", path, body,
                       {"Authorization": "Bearer synthetic-secret", "Cookie": "sid=do-not-print"})
        response = client.getresponse()
        return response.status, json.loads(response.read())


def logs(proc, notify):
    notify()
    if proc.wait(timeout=4):
        raise AssertionError("log writer blocked shutdown")
    return [json.loads(line) for line in proc.stderr.read().splitlines()]


def check_sampling(binary, port):
    with service([binary], port, EMPTY) as (proc, notify):
        def sample(percent):
            payload = json.dumps({"token": "secret\ninjected", "nested": {"password": "hidden"}})
            status, result = request(port, f"/sample/{percent}?key=confidential", payload)
            if percent == "private":
                assert (status, result) == (400, {"error": "expected integer percent"})
                return
            assert status == 200 and set(result) == {"at", "sampled", "percent", "id"}
            assert re.fullmatch("[0-9a-f]{16}", result["id"])
            stamp = datetime.strptime(result["at"], "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)
            assert abs(stamp.timestamp()-time.time()) < 60
            assert result["percent"] == (100 if percent == "101" else 0)
            assert result["sampled"] is (percent == "101")
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(sample, ["101", "-1", "private"]*2))
        lines = logs(proc, notify)
    assert len(lines) == 12
    for row in lines:
        assert type(row.pop("unix_ms")) is int
        if row["event"] == "sample.complete":
            assert row.pop("elapsed_ms") >= 0
            assert row == {"event": "sample.complete", "level": "access", "status": 200}
        else:
            assert row in ({"event": "sample.received", "level": "info", "detail": "[redacted]"},
                           {"event": "sample.invalid", "level": "warn", "detail": "[redacted]"})
    assert sorted(row["event"] for row in lines) == sorted(["sample.received"]*6 + ["sample.invalid"]*2 + ["sample.complete"]*4)


def check_service_stdlib(exe, work, env, build, sample, sample_port):
    work.mkdir()
    errors(exe, work, BAD)
    src = work / "main.gr"
    src.write_bytes(b'import m "lib.gr" app 80{GET "/"=>{let x=m.wait() ret 200 {}}}')
    prefix = b'import t "std/time" pub wait()=>t.'
    (work / "lib.gr").write_bytes(prefix + b'sleep_ms(1)')
    diagnose(exe, work, f"[E044] lib.gr:1:{len(prefix)+1} ".encode(), len(prefix))
    exprs = [f"value({s})" for s, _ in PAIRS] + [f"n.float_bits(value({s}))" for s, _ in ZERO]
    compare(exe, work, env, PURE, exprs, [v for _, v in PAIRS+ZERO])

    src.write_bytes(CLI.encode())
    cli = build(("stdlib-cli", src))
    run = subprocess.run([cli], cwd=work, env=EMPTY, capture_output=True, timeout=15, check=True)
    lines = run.stdout.decode().splitlines()
    stamp = int(lines[0].removeprefix("{true none} true "))
    assert abs(time.time()*1000-stamp) < 60000
    assert lines[1:5] == [
        "{false invalid sleep duration} {false invalid sleep duration} {false expected HTTP request}",
        "{false invalid random bound} {false invalid random bound} {false invalid random length} {false invalid random length}",
        "4096 8192 0", "{true none}"]
    assert len(lines) == 13
    for row in lines[5:]:
        integer, unit, digits = row.split()
        assert 0 <= int(integer) < 2**63-1 and 0 <= float(unit) < 1 and re.fullmatch("[0-9a-f]{32}", digits)
    event = json.loads(run.stderr)
    assert type(event.pop("unix_ms")) is int
    assert event == {"event": "e"*64, "level": "warn", "detail": "[redacted]"}

    check_sampling(sample, sample_port)
    port = free_port()
    src.write_bytes(BUDGET.replace("PORT", str(port)).encode())
    ir = json.loads(subprocess.check_output([exe, "ir", src], env=EMPTY, timeout=60))
    assert all(not fixed for _, _, fixed in ir["modules"][-1]["routes"])
    binary = build(("stdlib-http", src))
    with service([binary], port, EMPTY) as (proc, notify):
        for _ in range(2):
            assert request(port, "/random") == (200, {"size":8192, "error":"random budget exceeded"})
        assert request(port, "/status") == (200, {"error":"invalid log status"})
        assert request(port, "/logs") == (200, {"error":"log budget exceeded"})
        first = request(port, "/clock")[1]["now"]
        time.sleep(.03)
        assert request(port, "/clock")[1]["now"] > first
        events = logs(proc, notify)
        assert len(events) == 16 and all(x["event"]=="sample.hit" and "detail" not in x for x in events)
    if sys.platform == "linux":
        def saturate(_path, _status):
            for _ in range(12):
                status, reply = request(port, "/logs")
                assert status == 200
            assert reply == {"error": "log queue full"}
            assert request(port, "/") == (200, {"ready": True})
        blocked_log(binary, port, saturate)
    print("Verified UTC, math, system random, request budgets and redacted service logs", flush=True)
    return [len(exprs), len(BAD)+1]
