"""Exercise real process shutdown, unfinished requests and immediate port reuse."""

from contextlib import closing, contextmanager, ExitStack
from http.client import HTTPConnection, HTTPResponse
import os
import signal
import socket
import subprocess
import time

from check_http import busy_response, free_port
from runtime_cases import EMPTY

SHUTDOWN_SETTING = "GORA_HTTP_SHUTDOWN_MS"
SHUTDOWN_DEADLINE = b"[R004] resource limit exceeded: HTTP shutdown deadline\n"


def listening(port):
    with socket.socket() as sock:
        sock.settimeout(.2)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def stopped(port):
    end = time.monotonic() + 2
    while listening(port):
        if time.monotonic() >= end:
            raise AssertionError("still accepting connections during shutdown")
        time.sleep(.01)


@contextmanager
def upload(port):
    with closing(HTTPConnection("127.0.0.1", port, timeout=5)) as client:
        client.request("POST", "/work", headers={"Content-Length": "2", "Expect": "100-continue"})
        with client.sock.makefile("rb") as stream:
            if stream.read(25) != b"HTTP/1.1 100 Continue\r\n\r\n":
                raise AssertionError("upload was not admitted")
        yield client


def finish_upload(client, expected):
    client.send(b"{}")
    response = client.getresponse()
    if response.status != 200 or response.read() != expected:
        raise AssertionError("in-flight request did not finish on the original service")


@contextmanager
def windows_event(env, options):
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateEventW.restype = wintypes.HANDLE
    kernel.SetEvent.argtypes = kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    event = kernel.CreateEventW(None, True, False, None)
    if not event:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        os.set_handle_inheritable(event, True)
        env["GORA_HTTP_STOP_HANDLE"] = str(event)
        options["startupinfo"] = subprocess.STARTUPINFO(lpAttributeList={"handle_list": [event]})
        yield lambda: kernel.SetEvent(event)
    finally:
        kernel.CloseHandle(event)


@contextmanager
def service(args, port, env, *, driver=False):
    options = {}
    env = {**env, "GORA_HTTP_CONNECTIONS": "2"}
    with ExitStack() as stack:
        if os.name == "nt" and not driver:
            notify = stack.enter_context(windows_event(env, options))
        proc = stack.enter_context(subprocess.Popen(
            args, cwd=args[0].parent, env=env, stdin=subprocess.PIPE, stderr=subprocess.PIPE, **options))
        try:
            if os.name != "nt":
                notify = lambda: proc.send_signal(signal.SIGTERM if driver else signal.SIGINT)
            elif driver:
                notify = proc.stdin.close
            end = time.monotonic() + 60
            while proc.poll() is None:
                try:
                    with closing(HTTPConnection("127.0.0.1", port, timeout=1)) as client:
                        client.request("GET", "/")
                        reply = client.getresponse()
                        if reply.status != 200 or reply.read() != b'{"ready":true}':
                            raise AssertionError("wrong health response")
                        break
                except OSError:
                    if time.monotonic() > end:
                        raise AssertionError("service did not start")
                    time.sleep(.03)
            else:
                raise AssertionError(("early exit", proc.returncode, proc.stderr.read()))
            yield proc, notify
        finally:
            if proc.poll() is None:
                proc.kill()


def exited(proc, code=0, error=b""):
    status = proc.wait(timeout=4)
    log = proc.stderr.read()
    if (status, log) != (code, error):
        raise AssertionError((status, log))


def check_shutdown(exe, work, env, build):
    port = free_port()
    src = work / "drain.gr"
    src.write_text('app ' + str(port) + ''' {
    GET "/" => { ret 200 {ready:true} }
    POST "/work" (req) => {
        let ch = chan()
        go { ch <- 42 }
        let json = req.json
        let n = <-ch
        ret 200 {answer:n, data:json}
    }
}''', encoding="ascii")
    binary = build(("drain", src))
    for value in ("-1", "0", "30001", "1s", " 10", "9" * 100):
        p = subprocess.run([binary], env={**EMPTY, SHUTDOWN_SETTING: value}, capture_output=True, timeout=5)
        if (p.returncode, p.stdout, p.stderr) != (
                1, b"", b"[R005] GORA_HTTP_SHUTDOWN_MS must be an integer from 1 to 30000\n"):
            raise AssertionError((value, p))

    expected = b'{"answer":42,"data":{}}'
    with service([binary], port, EMPTY) as (proc, stop):
        # Two acknowledged requests hold all slots. Never promote the third
        # after stop, even if both uploads subsequently complete.
        with upload(port) as first, upload(port) as second, socket.create_connection(
                ("127.0.0.1", port), timeout=3) as queued:
            queued.sendall(b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n")
            time.sleep(.04)
            stop()
            stopped(port)
            try:
                with HTTPResponse(queued) as response:
                    response.begin()
                    if not busy_response(response, response.read()):
                        raise AssertionError("queued request ran during shutdown")
            except ConnectionError:
                pass  # The socket may still have been in the OS listen queue.
            stop()
            finish_upload(second, expected)
            if proc.poll() is not None:
                raise AssertionError("last admitted request was abandoned")
            finish_upload(first, expected)
        exited(proc)

    with service([binary], port, {**EMPTY, SHUTDOWN_SETTING: "450"}) as (proc, stop):
        with upload(port) as client:
            start = time.monotonic()
            stop()
            time.sleep(.2)
            stop()
            exited(proc, 1, SHUTDOWN_DEADLINE)
            if not .38 <= time.monotonic() - start < 2:
                raise AssertionError("shutdown did not honor its budget")
            try:
                if client.sock.recv(1):
                    raise AssertionError("unexpected reply after forced shutdown")
            except ConnectionError:
                pass

    with service([exe, "run", src], port, env, driver=True) as (proc, stop):
        with upload(port) as client:
            stop()
            stopped(port)
            finish_upload(client, expected)
        exited(proc)

    with service([binary], port, {**EMPTY, SHUTDOWN_SETTING: "30000"}) as (proc, stop):
        stop()
        exited(proc)
    if listening(port):
        raise AssertionError("listener survived idle shutdown")
    print("Verified HTTP drain, deadline, run forwarding and same-port restart", flush=True)
