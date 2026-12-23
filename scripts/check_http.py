"""Exercise the LLVM HTTP runtime through real sockets."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager, ExitStack
from http.client import HTTPConnection, HTTPResponse
from pathlib import Path
from select import select
import socket
import subprocess
import sys
import time
import tempfile

from diagnostics import INCOMPATIBLE, INT, ZERO, runtime_error

DEADLINE = runtime_error("server.gr", 88, 22, ("R004", "resource limit exceeded: request deadline"))


def free_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    return port


def service_source(work):
    port = free_port()
    assets = work / "public"
    (assets / "sub").mkdir(parents=True)
    (assets / "sub/空 格.bin").write_bytes(bytes(range(256))*40)
    (assets / ".secret").write_bytes(b"private")
    (assets / "status").write_bytes(b"shadowed")
    template = Path(__file__).parent / "testdata/llvm/http.gr"
    source = work / "server.gr"
    source.write_text(template.read_text(encoding="utf-8").replace("app 8080", f"app {port}"), encoding="utf-8")
    return source, port


def slot_handoffs(port, count, limit=8):
    """Keep all but one handler busy and repeatedly recycle a single slot."""
    ack = b"HTTP/1.1 100 Continue\r\n\r\n"
    timings = []
    with ExitStack() as stack:
        def submit():
            client = stack.enter_context(closing(HTTPConnection("127.0.0.1", port, timeout=5)))
            client.request("POST", "/raw", headers={"Content-Length": "2", "Expect": "100-continue"})
            return client

        def admitted(client):
            with client.sock.makefile("rb") as stream:
                if stream.read(len(ack)) != ack:
                    raise AssertionError("expected 100 Continue on admission")

        def finish(client):
            client.send(b"{}")
            reply = client.getresponse()
            if reply.status != 200 or reply.read() != b"{}":
                raise AssertionError("incorrect response during slot handoff")

        active = [submit() for _ in range(limit)]
        for client in active:
            admitted(client)
        for i in range(count):
            pending = submit()
            if select([pending.sock], [], [], .001)[0]:
                raise AssertionError("request admitted before a slot was released")
            start = time.perf_counter()
            finish(active[i % limit])
            admitted(pending)
            timings.append((time.perf_counter() - start) * 1000)
            active[i % limit] = pending
        for client in active:
            finish(client)
    return timings


def busy_response(reply, body):
    return (reply.status == 503 and not body and reply.getheader("Retry-After") == "1"
            and reply.getheader("Content-Length") == "0" and reply.getheader("Connection") == "close")


def check_overload(single, maximum, env):
    key = "GORA_HTTP_CONNECTIONS"
    binary, port = single
    for value in ("0", "33", "-1", "1x", " 2", "9" * 100):
        p = subprocess.run([binary], env={**env, key: value}, capture_output=True, timeout=5)
        if (p.returncode, p.stdout, p.stderr) != (
                1, b"", b"[R005] GORA_HTTP_CONNECTIONS must be an integer from 1 to 32\n"):
            raise AssertionError((value, p))
    with running(binary, port, {**env, key: "1"}):
        # Short waits still get admitted. Longer waits return a bodyless
        # response before reading any body, even with Expect: 100-continue.
        slot_handoffs(port, 4, 1)
        with closing(HTTPConnection("127.0.0.1", port, timeout=5)) as slow:
            slow.request("POST", "/raw", headers={"Content-Length": "2", "Expect": "100-continue"})
            with slow.sock.makefile("rb") as stream:
                if stream.read(25) != b"HTTP/1.1 100 Continue\r\n\r\n":
                    raise AssertionError("slow request not admitted")
            start = time.monotonic()
            # Hold a peer open without sending even its first byte. The
            # listener must finish rejecting it and serve the rest of the
            # queue without waiting for this peer to close its write side.
            with ExitStack() as peers:
                silent = peers.enter_context(socket.create_connection(("127.0.0.1", port), timeout=3))
                reply = peers.enter_context(HTTPResponse(silent))
                reply.begin()
                if not busy_response(reply, reply.read()):
                    raise AssertionError("silent peer did not receive an overload response")
                for method in ["GET", "HEAD", "POST"] * 12:
                    with closing(HTTPConnection("127.0.0.1", port, timeout=3)) as client:
                        headers = {"Content-Length": "2", "Expect": "100-continue"} if method == "POST" else {}
                        client.request(method, "/raw", headers=headers)
                        reply = client.getresponse()
                        if not busy_response(reply, reply.read()):
                            raise AssertionError((reply.status, reply.headers))
            if not .15 <= time.monotonic() - start < 2.5:
                raise AssertionError("expected a shared wait budget across overload responses")
            slow.send(b"{}")
            reply = slow.getresponse()
            if reply.status != 200 or reply.read() != b"{}":
                raise AssertionError("overload disrupted an admitted request")
        # The client can read the last byte before the peer finishes closing.
        # Only a valid busy reply is allowed until the single slot is returned.
        end = time.monotonic() + 1
        while True:
            with closing(HTTPConnection("127.0.0.1", port, timeout=2)) as client:
                client.request("GET", "/")
                reply = client.getresponse()
                body = reply.read()
                if reply.status == 200 and body == b'{"home":true}':
                    break
                if not busy_response(reply, body) or time.monotonic() >= end:
                    raise AssertionError("listener did not recover")
            time.sleep(.01)
        slot_handoffs(port, 4, 1)
    binary, port = maximum
    with running(binary, port, {**env, key: "32"}):
        slot_handoffs(port, 4, 32)
    print("Verified HTTP admission limits, overload responses and recovery", flush=True)


def probe(port):
    def check(method, path, status, want=None, body=None, headers=None, mime="application/json"):
        conn = HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            conn.request(method, path, body, headers or {})
            r = conn.getresponse()
            data = r.read()
            if r.status not in (status if isinstance(status, tuple) else (status,)) or (want is not None and want != data):
                raise AssertionError(f"{method} {path}: got {r.status} {data[:150]!r}, expected {status} {want!r}")
            if mime and r.getheader("Content-Type") != mime + "; charset=utf-8":
                raise AssertionError(f"bad {mime} response: {r.headers}")
            return r.headers
        finally:
            conn.close()

    check("GET", "/", 200, b'{"home":true}')
    check("GET", "/pair/a/b%2Fc?skip=yes", 200, b'{"member":"b/c","team":"a"}')
    check("GET", "/pair/%E4%B8%AD/all", 202, '{"all":"中"}'.encode())
    check("POST", "/pair/a/all", 201, b'{"post":"a"}')
    headers = check("HEAD", "/pair/a/all", 202, b"", mime=None)
    if headers.get("Content-Length") != "11":
        raise AssertionError(headers)
    headers = check("PUT", "/pair/a/all", 405, mime="text/plain")
    if headers.get("Allow") != "GET, HEAD, POST":
        raise AssertionError(headers)
    redirect = 307
    clean = check("GET", "/pair//a/./all?k=v", redirect, mime="text/html")
    check("POST", "/pair//a/all", redirect, b"", b"{}", mime=None)
    if clean.get("Location") != "/pair/a/all?k=v":
        raise AssertionError(clean)
    check("GET", "/missing", 404, mime="text/plain")
    check("GET", "/page/%3C%26%3E", 200, b"<b>&lt;&amp;&gt;</b>", mime="text/html")
    check("GET", "/markup", 200, b"<i>ready</i>", mime="text/html")
    check("GET", "/error", 500, b'{"error":"internal server error"}')
    check("POST", "/sum/skip", 200, b'{"ignored":true}', b'not json')
    check("POST", "/token", 200, '{"count":2,"word":"中😀"}'.encode(),
          b'{"word":"\\u4e2d\\ud83d\\ude00"}')
    check("POST", "/raw", 200, b'{"a":9007199254740993,"b":[null,{"n":1e-2}]}',
          b'{"b":[null,{"n":1e-2}],"a":9007199254740993}')
    raw_numbers = b'{"items":[-0,-0.0,1.50E+02,9007199254740993,-9223372036854775809,1e309,5e-324]}'
    check("POST", "/raw", 200, raw_numbers, raw_numbers)
    check("POST", "/sum/id", 200, b'{"absent":true,"count":2,"id":"id","total":9007199254740993}',
          b'{"group":{"items":[9007199254740992,1]}}')
    check("POST", "/raw", 200, b'{"last":false}', [b'{"last":1,', b'"last":false}'])
    check("POST", "/raw", 200, b'{}', b'{}', {"Expect": "100-continue"})
    for invalid in (b"", b"null", b"[1]", b"{} {}", b'{"x":01}', b'{"x":1.}', b'{"x":"\xff"}',
                    b'{"x":1,}', b'{"x":1e}', b'{"x":"\\u000"}', b'{"x":[true,]}'):
        check("POST", "/raw", 400, b'{"error":"invalid JSON object or field"}', invalid)
    for items in (b'[null]', b'[1.5]', b'[1.0]', b'[1e0]', b'[9223372036854775808]',
                  b'[-9223372036854775809]', b'[{}]', b'[[1]]'):
        check("POST", "/sum/id", 400, body=b'{"group":{"items":' + items + b'}}')
    check("POST", "/sum/id", 400, body=b'{}')
    check("POST", "/sum/id", 500, body=b'{"group":{"items":["two"]}}')
    check("POST", "/limit", 500, body=b'{"text":"' + b'x' * 140000 + b'"}')
    padded = b'{}' + b' ' * ((1 << 20)-2)
    check("POST", "/raw", 200, b'{}', padded)
    check("POST", "/raw", 413, b'{"error":"request body too large"}', padded + b' ')
    check("POST", "/raw", 413, body=[padded, b' '])

    origin = "https://example.org"
    preflight = {"Origin": origin, "Access-Control-Request-Method": "POST",
                 "Access-Control-Request-Headers": "content-type"}
    response = check("OPTIONS", "/sum/id", 204, b"", headers=preflight, mime=None)
    if (response.get("Access-Control-Allow-Origin") != origin or
            response.get("Access-Control-Allow-Methods") != "POST" or
            response.get("Access-Control-Allow-Headers") != "Content-Type"):
        raise AssertionError(response)
    allowed = check("OPTIONS", "/pair/x/all", 204, b"",
                    headers={**preflight, "Access-Control-Request-Method": "HEAD"}, mime=None)
    if allowed.get("Access-Control-Allow-Methods") != "HEAD":
        raise AssertionError(allowed)
    for override in ({"Origin": "https://other.example"}, {"Access-Control-Request-Method": "GET"},
                     {"Access-Control-Request-Headers": "Authorization"}):
        denied = check("OPTIONS", "/sum/id", 403, headers={**preflight, **override}, mime=None)
        if "Access-Control-Allow-Origin" in denied:
            raise AssertionError(denied)
    if check("POST", "/raw", 400, body=b"?", headers={"Origin": origin}).get("Access-Control-Allow-Origin") != origin:
        raise AssertionError("failure lost CORS headers")

    # Fail in handlers and workers concurrently. Details belong only in
    # stderr. The caller must never see a source location or request value.
    def failing(path):
        check("GET", path, 500, b'{"error":"internal server error"}')

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(failing, ["/bounds/secret", "/worker", "/error"] * 4))
    check("GET", "/many", 200, b'{"total":20}')
    check("GET", "/snapshot", 200, b'{"after":[2],"before":[1]}')
    check("GET", "/cancel", 200, b'{"done":true}')
    for path in ("/closed", "/send", "/worker", "/over"):
        check("GET", path, 500, b'{"error":"internal server error"}')
    start = time.monotonic()
    check("GET", "/timeout", 504, b'{"error":"channel timeout"}')
    if time.monotonic() - start < 4:
        raise AssertionError("channel timed out too early")
    check("POST", "/context", 200,
          br"""<p title=&lt;a&#32;b&#43;&amp;&gt;>&lt;a b&#43;&amp;&gt;</p><a href="#ZgotmplZ">&lt;a b&#43;&amp;&gt;</a><script>let a="\u003ca b+\u0026\u003e";let b='\u003ca b\u002b\u0026\u003e'</script><style>.c{color:ZgotmplZ}</style>""",
          b'{"x":"<a b+&>","url":"javascript:bad","color":"url(x)"}', mime="text/html")
    check("POST", "/flags", 200, b"A-A", b'{"show":true,"flags":[true,false,true]}', mime="text/html")
    check("POST", "/flags", 200, b"empty", b'{"show":true,"flags":[]}', mime="text/html")
    check("POST", "/flags", 500, body=b'{"show":false,"flags":[1]}')
    check("GET", "/public/status", 200, b'{"ok":true}')
    for path in ("/public/", "/public/sub/", "/public/.secret", "/public/%2e%2e/server.gr"):
        check("GET", path, 404, mime="text/plain")
    file = "/public/sub/%E7%A9%BA%20%E6%A0%BC.bin"
    check("POST", file, 405, mime="text/plain")
    headers = check("HEAD", file, 200, b"", mime=None)
    if headers.get("Content-Length") != "10240" or headers.get("X-Content-Type-Options") != "nosniff":
        raise AssertionError(headers)
    for span, expected in [("0-3", bytes(range(4))), ("-2", b"\xfe\xff"), ("10238-", b"\xfe\xff")]:
        headers = check("GET", file, 206, expected, headers={"Range": "bytes="+span}, mime=None)
        if not headers.get("Content-Range", "").endswith("/10240"):
            raise AssertionError(headers)
    check("GET", file, 416, headers={"Range": "bytes=10240-"}, mime=None)
    multi = check("GET", file, 206, headers={"Range": "bytes=1-2,5-6"}, mime=None)
    if not multi.get("Content-Type", "").startswith("multipart/byteranges;"):
        raise AssertionError(multi)
    check("OPTIONS", file, 204, b"", headers={**preflight, "Access-Control-Request-Method": "HEAD"}, mime=None)

    def one(i):
        check("GET", f"/pipe/{i}", 200, f'{{"id":"{i}"}}'.encode())
        check("POST", f"/sum/{i}", 200,
              f'{{"absent":true,"count":2,"id":"{i}","total":{i+1}}}'.encode(),
              f'{{"group":{{"items":[{i},1]}}}}'.encode())

    for request, status in (
        (b"GET / HTTP/1.0\r\n\r\n", 200),
        (b"GET / HTTP/1.1\r\n\r\n", 400),
        (b"GET /%z0 HTTP/1.1\r\nHost: localhost\r\n\r\n", 400),
        (b"GET / HTTP/1.1\r\nHost: localhost\r\nBad Name: x\r\n\r\n", 400),
        (b"POST /raw HTTP/1.1\r\nHost: localhost\r\nContent-Length: 0\r\nContent-Length: 1\r\n\r\n", 400),
        (b"POST /raw HTTP/1.1\r\nHost: localhost\r\nTransfer-Encoding: chunked\r\nContent-Length: 0\r\n\r\n", 400),
        (b"POST /raw HTTP/1.1\r\nHost: localhost\r\nTransfer-Encoding: chunked\r\n\r\nZ\r\n", 400),
        (b"GET / HTTP/1.1\r\nHost: localhost\r\nX-Test: " + b"x"*65536 + b"\r\n\r\n", 431),
    ):
        with socket.create_connection(("127.0.0.1", port), 5) as client:
            client.sendall(request)
            with client.makefile("rb") as stream:
                line = stream.readline()
                if not line.startswith(f"HTTP/1.1 {status} ".encode()):
                    raise AssertionError(f"expected {status}, got {line!r}")
    # Abandon more blocked handlers than the listener has slots. A
    # follow-up request must complete before their five-second deadline.
    for _ in range(12):
        with socket.create_connection(("127.0.0.1", port), 5) as client:
            client.sendall(b"GET /timeout HTTP/1.1\r\nHost: localhost\r\n\r\n")
    with closing(HTTPConnection("127.0.0.1", port, timeout=4)) as conn:
        conn.request("GET", "/")
        response = conn.getresponse()
        if response.status != 200 or response.read() != b'{"home":true}':
            raise AssertionError("abandoned handlers blocked the listener")

    # A slow client must not monopolize the listener or another request's budget.
    with socket.create_connection(("127.0.0.1", port), 5) as slow:
        slow.sendall(b"GET / HTTP/1.1\r\n")
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(one, range(32)))


@contextmanager
def running(binary, port, env, stderr=None):
    process = subprocess.Popen([binary], cwd=binary.parent, env=env, stderr=stderr)
    try:
        for _ in range(200):
            if process.poll() is not None:
                raise RuntimeError(f"server exited with {process.returncode}")
            try:
                with socket.create_connection(("127.0.0.1", port), .25):
                    break
            except OSError:
                time.sleep(.05)
        yield process
    finally:
        process.terminate()
        process.wait(timeout=10)


def check_service(binary, port, env):
    with tempfile.TemporaryFile() as log:
        with running(binary, port, env, stderr=log) as server:
            probe(port)
            slot_handoffs(port, 24, 12)
            print("Verified 24 single-slot HTTP handoffs under saturation", flush=True)
            if sys.platform == "linux":
                from bench_http import exercise, validate
                validate(exercise(port, server.pid, rounds=2, requests=64, connections=12, smoke=True))
                print("Verified two HTTP load cycles, queue drain and idle resources", flush=True)
        log.seek(0)
        actual = Counter(log.readlines())
    expected = Counter({
        runtime_error("server.gr", 7, 23, INT): 1,
        runtime_error("server.gr", 71, 22, ("R005", "receive on closed channel")): 1,
        runtime_error("server.gr", 76, 9, ("R005", "send on closed channel")): 1,
        runtime_error("server.gr", 82, 21, ZERO): 5,
        DEADLINE: 1,
        runtime_error("server.gr", 92, 13, ("R004", "resource limit exceeded: tasks")): 1,
        runtime_error("server.gr", 100, 22, INCOMPATIBLE): 1,
        runtime_error("server.gr", 122, 28, ZERO): 5,
        runtime_error("server.gr", 141, 25, ("R004", "resource limit exceeded: request budget")): 1,
        runtime_error("server.gr", 146, 25, ("R002", "index out of bounds: index 6, length 1")): 4,
    })
    if actual != expected:
        raise AssertionError(f"unexpected HTTP diagnostics {actual-expected}, missing {expected-actual}")
    print("Verified HTTP routing, JSON, templates, assets, ranges, CORS, tasks, cancellation and timeouts")


# Exercise every service with a real socket, including the layout, named
# components, inline fields, list branches and binary response bodies.
SERVICES = {
    "sampling": [("/", None, 200, '"ready":true'),
                 ("/sample/invalid", '{"token":"private"}', 400, '"error":"expected integer percent"')],
    "main": [("/ping", None, 200, '"status":"ok"')],
    "expressions": [("/", None, 200, '"name":"Gora"'), ("/sum", None, 200, '"result":30')],
    "functions": [("/score", None, 200, '"grade":"pass"'), ("/missing", None, 404, '"found":false')],
    "results": [("/user/1", None, 200, '"role":"admin"'), ("/user/2", None, 404, '"name":"guest"')],
    "text": [("/sample", None, 200, "你好"), ("/token", '{"text":" hello "}', 200, '"val":"HELLO"'),
             ("/token", '{"text":" "}', 200, '"val":null')],
    "requests": [("/user/1", None, 200, "Zack"), ("/user/2", None, 404, "user not found"),
                 ("/echo", '{"n":9007199254740993}', 201, "9007199254740993"),
                 ("/hello/Gora", '{"greeting":"你好"}', 200, "你好, Gora"),
                 ("/hello/Gora", '{}', 400, "invalid JSON"), ("/hello/Gora", '{"greeting":1}', 500, "internal")],
    "channels": [("/numbers", None, 200, '"sum":10'), ("/stream", None, 200, '"sum":6'),
                 ("/sum", '{"numbers":[1,3,9]}', 200, '"sum":13'), ("/sum", '{"numbers":[]}', 200, '"sum":0')],
    "site": [("/", None, 200, "<footer>"), ("/hello/%3Ci%3E%26", None, 200, "&lt;i&gt;&amp;"),
             ("/articles", None, 200, 'href="/articles/layouts"'), ("/articles/layouts", None, 200, "<li>布局</li>"),
             ("/articles/components", None, 200, "字段映射"), ("/articles/unknown", None, 404, "没有找到"),
             ("/preview", '{"title":"<b>","body":"&","showTags":true,"tags":[]}', 200, "暂无标签"),
             ("/preview", '{"title":"ok","body":"&","showTags":true,"tags":["<x>"]}', 200, "<li>&lt;x&gt;</li>"),
             ("/preview", '{"title":"ok","body":"text","showTags":1,"tags":[]}', 500, "internal"),
             ("/assets/site.css", None, 200, ":root"), ("/assets/missing", None, 404, "404 page not found"),
             ("/api/ping", None, 200, '"status":"ok"')],
}


def service_entry(copy, name):
    path = copy / "examples" / (name + ".gr")
    port = free_port()
    data = path.read_bytes()
    if data.count(b"8080") != 1:
        raise AssertionError(f"expected one port in {path}")
    path.write_bytes(data.replace(b"8080", str(port).encode()))
    return path, port


def example_responses(name, binary, port, env):
    responses = []
    with running(binary, port, env):
        for path, payload, status, marker in SERVICES[name]:
            conn = HTTPConnection("127.0.0.1", port, timeout=10)
            try:
                conn.request("POST" if payload else "GET", path, payload.encode() if payload else None,
                             {"Origin": "http://localhost:5173"})
                r = conn.getresponse()
                data = r.read()
                if r.status != status or marker.encode() not in data:
                    raise AssertionError(f"{name} {path}: {r.status} {data[:200]!r}, expected {status} {marker}")
                if name == "site" and r.getheader("Access-Control-Allow-Origin") != "http://localhost:5173":
                    raise AssertionError(f"{path}: missing CORS header")
                responses.append((r.status, r.getheader("Content-Type"), data))
            finally:
                conn.close()
    return responses
