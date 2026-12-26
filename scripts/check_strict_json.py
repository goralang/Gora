"""Check opt-in strict JSON requests alongside the legacy request object."""

import argparse
from contextlib import closing
from http.client import HTTPConnection, parse_headers
from pathlib import Path
import tempfile

from check_http import free_port
from check_language import compare, errors
from check_scores import encoded, INTERNAL, INVALID, LIMIT
from check_shutdown import exited, service
from diagnostics import marked
from evidence import SUFFIX
from runtime_cases import EMPTY, expect, verify_arch


IMPORT = 'import j "std/json" '
PURE = IMPORT + '''import d "std/dict"
type Box { n:int }
value(r)=>{r ? {ok(x)=>ret x err(e)=>ret e}}
describe(r)=>{r ? {ok(x)=>ret j.kind(x) err(e)=>ret e}}
lookup(key)=>{
    let~ obj=d.new()
    obj["empty"]=none
    obj["items"]=[[1]]
    ret j.get(obj,key)
}
reals(xs):result[[float],string]=>j.as_floats(xs)
first(xs):result[float,string]=>{let a=reals(xs)? ret ok(a[0])}
edited(xs)=>{
    let~ copy=value(j.as_strings(xs))
    copy[0]="changed"
    ret xs[0]+":"+copy[0]
}
original(xs)=>{
    let result=j.as_floats(xs)
    ret j.kind(xs[0])
}
restored()=>{
    let~ a=[true,1]
    a[1]=false
    ret describe(j.as_bools(a))
}
'''
PAIRS = [
    ("j.kind(none)", "none"), ("j.kind([1])", "array"),
    ("j.kind(d.new())", "dict"), ("j.kind(Box(1))", "record"),
    ("j.kind({n:1})", "object"), ("j.kind(ok(1))", "result"),
    ('describe(lookup("empty"))', "none"), ('describe(lookup("missing"))', "missing JSON field"),
    ('describe(j.get(Box(1),"n"))', "expected JSON object"),
    ('describe(j.at(value(lookup("items")),0))', "array"),
    ('value(j.at(["a","b"][1..],0))', "b"),
    ("describe(j.at([1],-1))", "invalid JSON index"),
    ("describe(j.at(1,0))", "expected JSON array"),
    ('value(j.as_string("ok"))', "ok"), ("describe(j.as_string(1))", "expected JSON string"),
    ("describe(j.as_bool(false))", "bool"), ('describe(j.as_bool("true"))', "expected JSON boolean"),
    ("value(j.as_int(-7))", -7), ("describe(j.as_int(1.0))", "expected JSON integer"),
    ("value(j.as_float(3))", 3.0), ("value(j.as_float(0.25))", 0.25),
    ("describe(j.as_float(9007199254740993))", "inexact integer"),
    ("describe(j.as_float(none))", "expected JSON number"),
    ("describe(j.at([none],0))", "none"),
    ('value(j.as_ints([1,-3]))[1]', -3), ('value(first([1,2.5]))', 1.0),
    ('value(reals([3,2.5]))[1]', 2.5), ('describe(j.as_bools([true,false]))', 'array'),
    ('join(value(j.as_strings(["中","😀"])),":")', '中:😀'),
    ('describe(j.as_ints([]))', 'array'), ('describe(j.as_floats([]))', 'array'),
    ('describe(j.as_strings([]))', 'array'), ('describe(j.as_bools([]))', 'array'),
    ('describe(j.as_ints([1,2.0,none]))', 'at index 1: expected JSON integer'),
    ('describe(j.as_floats([1,9007199254740993]))', 'at index 1: inexact integer'),
    ('describe(j.as_strings(["x",none]))', 'at index 1: expected JSON string'),
    ('describe(j.as_bools([false,"private"]))', 'at index 1: expected JSON boolean'),
    ('describe(j.as_ints([[1]]))', 'at index 0: expected JSON integer'),
    ('describe(j.as_floats([Box(1)]))', 'at index 0: expected JSON number'),
    ('describe(j.as_strings(none))', 'expected JSON array'),
    ('describe(j.as_bools(d.new()))', 'expected JSON array'),
    ('value(j.as_ints([false,2,3][1..]))[0]', 2),
    ('edited(["kept","b"])', 'kept:changed'), ('restored()', 'array'),
    ('original([2,3])', 'int'), ('original([2,false])', 'int'),
]
BAD = [
    ("E022", IMPORT + "main()=>{let a=j.#as_bools()}"),
    ("E022", IMPORT + "main()=>{let a=j.#as_ints([],[])}"),
    ("E075", IMPORT + "f(x):result[[float],string]=>j.#as_ints(x) main()=>{}"),
    ("E014", IMPORT + "f(x):result[int,string]=>{let a=j.as_strings(x)? ret ok(a[0]#-1)} main()=>{}"),
    ("E014", IMPORT + "f(x)=>{j.as_floats(x)?{ok(a)=>ret a[0]#+1 err(e)=>ret 0}} main()=>{}"),
    ("E044", IMPORT + "main()=>{print(j.#request(1))}"),
    ("E044", IMPORT + 'read(r)=>j.#request(r) app 80{POST "/"(r)=>{let x=read(r) ret 200 {}}}'),
    ("E039", IMPORT + 'app 80{POST "/"(r)=>{go{let x=j.#request(r)} ret 200 {}}}'),
    ("E014", IMPORT + 'app 80{POST "/"(r)=>{let x=j.request(#1) ret 200 {}}}'),
    ("E014", IMPORT + 'id(v)=>v app 80{POST "/"(r)=>{let x=j.request(#id(r)) ret 200 {}}}'),
    ("E022", IMPORT + 'app 80{POST "/"(r)=>{let x=j.#request() ret 200 {}}}'),
    ("E044", IMPORT + 'app 80{POST "/"(r)=>{let x=j.#decode("{}") ret 200 {}}}'),
    ("E044", IMPORT + 'app 80{POST "/"(r)=>{let x=j.#encode(1) ret 200 {}}}'),
    ("E044", 'import d "std/data" app 80{GET "/"=>{let x=d.#decode("{}") ret 200 {}}}'),
    ("E044", 'import f "std/fs" app 80{GET "/"=>{let x=f.#read_limit("x",1) ret 200 {}}}'),
    ("E044", 'import e "std/env" app 80{GET "/"=>{let x=e.#get("A") ret 200 {}}}'),
    ("E044", 'import h #"std/driver" app 80{GET "/"=>{ret 200 {}}}'),
]

SERVER = PURE + '''
app PORT {
    GET "/" => {ret 200 {ready:true}}
    POST "/read/:mode"(r)=>{
        if r.mode=="skip" {ret 200 {skipped:true}}
        let alias=r
        let first=describe(j.request(alias))
        let second=describe(j.request(r))
        ret 200 {first:first,second:second,third:describe(j.request(alias))}
    }
    POST "/both/:order"(r)=>{
        if r.order=="old" {
            let old=r.json
            let state=describe(j.request(r))
            ret 200 {before:old,state:state,after:r.json}
        }
        let state=describe(j.request(r))
        let old=r.json
        ret 200 {before:state,old:old,after:describe(j.request(r))}
    }
    POST "/number"(r)=>{
        let x=value(j.request(r))
        ret 200 {kind:j.kind(x),integer:value(j.as_int(x)),real:value(j.as_float(x))}
    }
    POST "/arrays"(r)=>{
        let xs=value(j.request(r))
        let floats=value(j.as_floats(xs))
        let integers=value(j.as_ints(xs))
        let saved=value(j.request(r))
        ret 200 {f:floats,i:integers,source:[j.kind(saved[0]),j.kind(saved[1])]}
    }
    POST "/budget/:target"(r)=>{
        let xs=value(j.request(r))
        let~ count=0
        loop n in [1,2,3,4] {
            if r.target=="int" {
                count=count+len(value(j.as_ints(xs)))
            } else {
                count=count+len(value(j.|as_floats(xs)))
            }
        }
        ret 200 {count:count}
    }
    POST "/copy"(r)=>{
        let~ doc=value(j.request(r))
        doc["id"]="changed"
        let original=value(j.request(r))
        let ch=chan()
        go {ch <- value(j.as_string(value(j.get(original,"id"))))}
        let id= <-ch
        let flags=value(j.get(original,"flags"))
        ret 200 {copy:doc["id"],original:id,flag:value(j.as_bool(value(j.at(flags,0))))}
    }
}
'''


def requests():
    # Repeated reads of a proven int snapshot can be shared. Converting
    # four times to float spends the request budget. Check recovery too.
    large = b'[1' + b',1' * 262143 + b']'
    yield '/budget/int', large, 200, b'{"count":1048576}'
    yield '/budget/float', large, 500, encoded(INTERNAL)
    yield '/budget/float', b'[1,2]', 200, b'{"count":8}'
    # Conversion and failure must both leave the cached document intact.
    yield '/arrays', b'[1,2]', 200, b'{"f":[1.0,2.0],"i":[1,2],"source":["int","int"]}'
    yield '/arrays', b'[1,-0.0,2e0]', 200, (
        b'{"f":[1.0,-0.0,2.0],"i":"at index 1: expected JSON integer","source":["int","number"]}')
    yield '/arrays', b'[1,"x"]', 200, (
        b'{"f":"at index 1: expected JSON number","i":"at index 1: expected JSON integer","source":["int","string"]}')
    # Return 200 even on decoding failure. This distinguishes an application
    # handling err from a protocol error or the old automatic rejection.
    for raw, result in [
        (b'{}', 'dict'), (b'null', 'none'), (b'[null,{}]', 'array'), (b'false', 'bool'),
        (br'"\ud83d\ude00"', 'string'), (br'"\ud800"', 'invalid JSON'),
        (br'"\udc00"', 'invalid JSON'), (b'', 'invalid JSON'), (b'{} []', 'invalid JSON'),
        (b'"\xff"', 'invalid UTF-8'), (b'{"x":1,}', 'invalid JSON'),
        (b'{"x":1,"x":2}', 'duplicate JSON key'),
        ([b'{"a":{"x":null,', br'"\u0078":2}}'], 'duplicate JSON key'),
        (b'[' * 64 + b']' * 64, 'array'), (b'[' * 65 + b']' * 65, 'JSON too deep'),
        (b'{}'.ljust(LIMIT), 'dict'), ([b'{', b' ' * (LIMIT - 2), b'}'], 'dict'),
        # Three independent decodes of this compact input would exceed 16 MiB.
        (b'[0' + b',0' * 524286 + b']', 'array'),
    ]:
        yield '/read/check', raw, 200, encoded(dict(first=result, second=result, third=result))
    yield '/read/check', [b'{}'.ljust(LIMIT), b' '], 413, b'{"error":"request body too large"}'
    yield '/read/skip', b'not JSON', 200, b'{"skipped":true}'
    # Use exact response bytes. Re-encoding would hide changes to legacy
    # numbers and would silently collapse duplicates in the request.
    numbers = b'{"x":[-0,-0.0,1.50E+02,9007199254740993,1e309]}'
    for raw, old, state in [
        (numbers, numbers, b'dict'),
        (b'{"x":1,"x":2}', b'{"x":2}', b'duplicate JSON key'),
        (br'{"x":1,"\u0078":3}', b'{"x":3}', b'duplicate JSON key'),
    ]:
        yield '/both/old', raw, 200, b'{"after":%s,"before":%s,"state":"%s"}' % (old, old, state)
        yield '/both/new', raw, 200, b'{"after":"%s","before":"%s","old":%s}' % (state, state, old)
    yield '/both/new', b'[]', 400, encoded(INVALID)
    for raw, kind, integer, real in [
        (b'-0', 'int', 0, 0.0), (b'1.50E+02', 'number', 'expected JSON integer', 150.0),
        (b'9007199254740993', 'int', 9007199254740993, 'inexact integer'),
        (b'9223372036854775808', 'number', 'integer overflow', 'integer overflow'),
        (b'1e309', 'number', 'expected JSON integer', 'float overflow'),
    ]:
        yield '/number', raw, 200, encoded(dict(kind=kind, integer=integer, real=real))
    yield '/copy', b'{"id":"test","flags":[true]}', 200, b'{"copy":"changed","flag":true,"original":"test"}'


def handshake(port):
    # HTTPConnection.getresponse consumes interim responses. Check the wire
    # directly to ensure both readers share a single 100 Continue handshake.
    cases = [
        ('/both/old', 2, 200, b'{"after":{},"before":{},"state":"dict"}'),
        ('/both/new', 2, 200, b'{"after":"dict","before":"dict","old":{}}'),
        ('/read/skip', LIMIT + 1, 200, b'{"skipped":true}'),
        ('/read/check', LIMIT + 1, 413, b'{"error":"request body too large"}'),
    ]
    for path, size, status, expected in cases:
        with closing(HTTPConnection("127.0.0.1", port, timeout=5)) as client:
            client.request("POST", path, headers={"Content-Length": str(size), "Expect": "100-continue"})
            with client.sock.makefile("rb") as stream:
                if size == 2:
                    if stream.read(25) != b"HTTP/1.1 100 Continue\r\n\r\n":
                        raise AssertionError(f"missing 100 Continue on {path}")
                    client.send(b"{}")
                line = stream.readline()
                if not line.startswith(f"HTTP/1.1 {status} ".encode()):
                    raise AssertionError(f"unexpected interim or final response: {path} {line!r}")
                headers = parse_headers(stream)
                if headers.get("Content-Length") != str(len(expected)) or stream.read(len(expected)) != expected:
                    raise AssertionError(f"wrong response after Expect on {path}")
    return len(cases)


def check_strict_json(exe, work, env):
    work.mkdir()
    compare(exe, work, env, PURE, *zip(*PAIRS))
    errors(exe, work, BAD)
    port = free_port()
    source = work / "server.gr"
    text, error = marked(source.name, SERVER.replace("PORT", str(port)),
                         ("R004", "resource limit exceeded: request budget"))
    source.write_bytes(text.encode())
    binary = work / ("server" + SUFFIX)
    expect(work, exe, "check", "--warn-types", source.name)
    expect(work, exe, "build", source.name, "-o", binary, env=env)
    verify_arch(binary)
    with service([binary], port, EMPTY) as (proc, stop):
        count = handshake(port)
        for path, raw, status, expected in requests():
            with closing(HTTPConnection("127.0.0.1", port, timeout=10)) as client:
                client.request("POST", path, body=raw, headers={"Content-Type": "application/json"})
                reply = client.getresponse()
                actual = reply.read()
                if (reply.status != status or actual != expected
                        or reply.getheader("Content-Type") != "application/json; charset=utf-8"):
                    raise AssertionError((path, status, expected, reply.status, actual[:240]))
                count += 1
        stop()
        exited(proc, error=error)
    print("Verified strict JSON accessors, request isolation, legacy cache and HTTP framing", flush=True)
    return [len(PAIRS), len(BAD), count]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        check_strict_json(args.compiler.resolve(), Path(tmp).resolve() / "strict-json", None)
