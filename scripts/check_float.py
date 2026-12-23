"""Exact binary64 cross-checks for the installed SDK, including HTTP."""
from contextlib import closing
from http.client import HTTPConnection
import math
import random
import struct

from check_http import free_port
from check_language import compare, errors
from check_shutdown import service, exited
from runtime_cases import EMPTY, expect


FUNCTIONS = '''import n "std/num"
type Point { x:float }
id(x)=>x
say(b)=>{if b {ret "yes"} ret "no"}
show(r)=>{r ? {ok(v)=>ret n.format_float(v) err(e)=>ret e}}
integer(x)=>{n.to_int(x) ? {ok(v)=>ret n.format_int(v) err(e)=>ret e}}
twice(s:string):result[float,string]=>{let x=n.parse_float(s)? ret ok(x*2.0)}
calc(x:float):float=>-Point(x).x/2.0+1e-1
'''
PAIRS = [
    ("n.float_bits(-0.0)", -(1 << 63)), ("n.float_bits(5e-324)", 1),
    ("n.float_bits(2.2250738585072014e-308)", 1 << 52),
    ("n.float_bits(1.7976931348623157E+308)", 0x7fefffffffffffff),
    ("n.float_bits(0.1)", 0x3fb999999999999a),
    ("n.format_float(calc(-0.4))", "0.30000000000000004"),
    ("n.format_float([0.5,-1.5][1..2][0]-id(0.25))", "-1.75"),
    ("n.format_float(-0.0*id(2.0))", "-0.0"),
    ("say(0.0==-0.0 && 3.0!=2.0 && -2.0<0.0 && 3e1>0.0 && 2.0<=2.0 && 2.0>=1.0)", "yes"),
    ("say(true || 1.0/0.0>0.0)", "yes"), ("say(false && 1e308*2.0>0.0)", "no"),
    ('show(twice("+1.25e-1"))', "0.25"), ('show(twice("NaN"))', "invalid float"),
    ('show(n.checked_float("/",1.0,-0.0))', "division by zero"),
    ('show(n.checked_float("*",1e308,2.0))', "float overflow"),
    ('show(n.checked_float("%",1.0,1.0))', "invalid float operation"),
    ("show(n.to_float(9007199254740993))", "inexact integer"),
    ("show(n.to_float(-9007199254740993))", "inexact integer"),
    ("show(n.to_float(9223372036854775807))", "inexact integer"),
    ("show(n.to_float(9007199254740994))", "9007199254740994.0"),
    ("integer(9223372036854775808.0)", "integer overflow"),
    ("integer(-9223372036854775808.0)", "-9223372036854775808"),
    ("integer(-1.5)", "fractional float"), ("integer(-0.0)", "0"),
    ("integer(9007199254740993.0)", "9007199254740992"),
    ("integer(9007199254740995.0)", "9007199254740996"),
    ('show(n.parse_float("1e309"))', "float overflow"),
    ('show(n.parse_float("1e-4000"))', "float underflow"),
]
BAD = [
    ("E004", "main()=>{print(#01.0)}"), ("E004", "main()=>{print(#1.0e+)}"),
    ("E098", "main()=>{print(#1e309)}"), ("E098", "main()=>{print(#1e-400)}"),
    ("E014", "main()=>{print(1#+2.0)}"), ("E014", "main()=>{print(1.0#==1)}"),
    ("E014", "main()=>{print(1.0#%1.0)}"), ("E014", "main()=>{print([1]#[0.0])}"),
    ("E096", "f(x:float)=>x main()=>{print(f(#1))}"),
    ("E097", "f():float=>#1 main()=>{}"),
]
FAULTS = [
    ("E015", "1.0#/ -0.0", "division by zero"),
    ("E098", "1e308#*2.0", "float overflow"),
    ("E098", "5e-324#/2.0", "float underflow"),
]


def bits(x):
    return struct.unpack(">q", struct.pack(">d", x))[0]


def round_trip(work, src, build):
    # Independent oracle. Compare the bits after both parse and re-read.
    rng = random.Random(230)
    values = [struct.unpack(">d", rng.getrandbits(64).to_bytes(8, "big"))[0] for _ in range(384)]
    values += [0.0, -0.0, 5e-324, 1.7976931348623157e308, 0.1, 1e-4, 1e16]
    rows = [(repr(v), bits(v)) for v in values if math.isfinite(v)]
    half = "1.00000000000000011102230246251565404236316680908203125"
    rows += [(half, bits(1.0)), (half + "0"*900 + "1", bits(1.0)+1),
             ("1" + "0"*4096 + "e-4096", bits(1.0)), ("-0e" + "9"*4096, bits(-0.0))]
    bad = ["", ".", "1.", ".5", "01", " 1", "1e", "1e+", "Inf", "-NaN", "1,2", "1_0"]
    (work / "numbers.txt").write_bytes("\n".join([s for s, _ in rows] + bad).encode())
    src.write_text(r'''import n "std/num"
import d "std/data"
main()=>{
    print(d.kind(1.0),d.encode([1.0,-0.0,5e-324,9007199254740993]))
    read_file("numbers.txt") ? {
        ok(text)=>{
            loop s in split(text,"\n") {
                n.parse_float(s) ? {
                    ok(x)=>{
                        n.parse_float(n.format_float(x)) ? {
                            ok(y)=>{print(n.float_bits(x),n.float_bits(y))}
                            err(e)=>{print(e)}
                        }
                    }
                    err(e)=>{print(e)}
                }
            }
        }
        err(e)=>{print(e)}
    }
}''', encoding="ascii")
    want = "float {true [1.0,-0.0,5e-324,9007199254740993]}\n"
    want += "".join(f"{b} {b}\n" for _, b in rows) + "invalid float\n"*len(bad)
    expect(work, build(("float-bits", src)), output=want.encode())


def check_float(exe, work, env, build):
    work.mkdir()
    src = work / "main.gr"
    compare(exe, work, env, FUNCTIONS, *zip(*PAIRS))
    errors(exe, work, BAD + [(code, 'app 80{GET "/"=>{ret 200 {x:' + marked + '}}}')
                             for code, marked, _ in FAULTS])
    for _, marked, reason in FAULTS:
        left, right = ("main()=>{print(" + marked + ")}").split("#")
        src.write_bytes((left + right).encode())
        expect(work, exe, "run", src.name, env=env, code=1,
               error=f"[R003] main.gr:1:{len(left)+1} arithmetic error: {reason}\n".encode())
    # Root records do not carry a module prefix. They must retain their
    # printable name without accepting primitive float values at a guard.
    left = 'type float{n:int} id(x)=>x take(x:float)=>x main()=>{print(float(1)) print(take('
    src.write_bytes((left + 'id(1.0)))}').encode())
    expect(work, exe, "run", src.name, env=env, code=1, output=b"{float map[n:1]}\n",
           error=f"[R001] main.gr:1:{len(left)+1} type error: expected record float, got float\n".encode())
    src.write_bytes(b'import float "std/num" f(x:float):float=>x main()=>{print(float.float_bits(f(-0.0)))}')
    expect(work, exe, "run", src.name, env=env, output=b"-9223372036854775808\n")
    round_trip(work, src, build)
    port = free_port()
    src.write_text(FUNCTIONS + 'app ' + str(port) + ''' {
    GET "/" => { ret 200 {ready:true} }
    GET "/calc/:x"(r) => {
        n.parse_float(r.x) ? {
            ok(x)=>{ret 200 {answer:calc(x)}}
            err(e)=>{ret 400 {error:e}}
        }
    }
}''', encoding="ascii")
    binary = build(("float-http", src))
    with service([binary], port, EMPTY) as (proc, notify):
        for x, status, want in [("-0.4", 200, b'{"answer":0.30000000000000004}'),
                                ("1e309", 400, b'{"error":"float overflow"}')]:
            with closing(HTTPConnection("127.0.0.1", port, timeout=5)) as client:
                client.request("GET", "/calc/" + x)
                reply = client.getresponse()
                if (reply.status, reply.read().strip()) != (status, want):
                    raise AssertionError(f"wrong HTTP float result for {x}")
        notify()
        exited(proc)
    print("Verified binary64 arithmetic, exact conversions and decimal round trips", flush=True)
    return [len(PAIRS), len(BAD), len(FAULTS)]
