"""Drive workspace symbols over real pipes, including cancellation and partial frames."""
import argparse
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import threading
import time


def frame(method, params, key=None):
    msg = dict(jsonrpc="2.0", method=method, params=params)
    if key is not None:
        msg["id"] = key
    body = json.dumps(msg, ensure_ascii=False).encode()
    return f"Content-Length: {len(body)}\r\n\r\n".encode() + body


def query(key, name):
    return frame("workspace/symbol", dict(query=name), key)


def folder(path):
    return dict(uri=path.as_uri(), name=path.name)


def check_search(exe, root, env, files=64, repeats=3, examples=False):
    left, right = root / "first 中文", root / "second"
    child = left / "sub"
    child.mkdir(parents=True)
    right.mkdir()
    a, b = child / "中文 lib.gr", right / "lib.gr"
    for path in (a, b):
        path.write_bytes(b"pub diskName(x)=>x\n")
    outside = root / "outside.gr"
    outside.write_bytes(a.read_bytes())
    for ignore in ("vendor", ".git", "node_modules", "dist"):
        (left / ignore).mkdir()
        (left / ignore / "lib.gr").write_bytes(a.read_bytes())
    if os.name != "nt":
        (left / "escape.gr").symlink_to(outside)
        (left / "cycle").symlink_to(root, target_is_directory=True)
        os.mkfifo(left / "pipe.gr")
    (left / "invalid.gr").write_bytes(b"\xff")
    (left / "large.gr").write_bytes(a.read_bytes() + b" " * 262144)
    (left / "broken.gr").write_bytes(b"pub broken(=>")
    (left / "routes.gr").write_bytes(b'app 8080 { GET "/probe" => { ret 200 { ok:true } } }')
    (left / "types.gr").write_bytes(b"pub type ProbeType { value: int }")
    for i in range(files):
        group = left / f"group{i // 32:03d}"
        group.mkdir(exist_ok=True)
        (group / f"unit{i}.gr").write_bytes(f"pub helper{i}(x)=>x+{i}\n".encode())
    # Legacy clients send one root URI. An explicit empty folder list must
    # not silently expand to the fallback root or to the process directory.
    config = dict(env, PATH=str(root))
    for params, paths in [(dict(rootUri=right.as_uri() + "/"), [b]),
                          (dict(rootUri=root.as_uri(), workspaceFolders=[]), []), ({}, [])]:
        wire = (frame("initialize", params, 1) + query(2, "disk") +
                frame("shutdown", {}, 3) + frame("exit", {}))
        result = subprocess.run([exe, "lsp"], input=wire, cwd=root, env=config, capture_output=True, timeout=30)
        out = result.stdout
        replies = []
        while out:
            header, out = out.split(b"\r\n\r\n", 1)
            size = int(header.split(b":")[1])
            replies.append(json.loads(out[:size]))
            out = out[size:]
        if (result.returncode or result.stderr or [r.get("id") for r in replies] != [1, 2, 3]
                or [m["location"]["uri"] for m in replies[1]["result"]] != [p.as_uri() for p in paths]):
            raise SystemExit(f"wrong root fallback: {params}, {result.stderr!r}, {replies[:2]}")
    proc = subprocess.Popen([exe, "lsp", "--stdio"], cwd=root, env=config,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    timer = threading.Timer(120, proc.kill)
    timer.start()

    def send(*messages):
        proc.stdin.write(b"".join(messages))
        proc.stdin.flush()

    def reply(key, code=None):
        while True:
            header = proc.stdout.readline()
            if not header.startswith(b"Content-Length: ") or proc.stdout.readline() != b"\r\n":
                raise SystemExit(f"LSP search {key!r}: {header!r}, status {proc.poll()}")
            msg = json.loads(proc.stdout.read(int(header.split(b":")[1])))
            if msg.get("method") == "textDocument/publishDiagnostics":
                if msg["params"]["diagnostics"]:
                    raise SystemExit(f"unexpected diagnostics: {msg!r}")
                continue
            if (msg.get("id") != key or msg.get("error", {}).get("code") != code
                    or ("result" in msg) != (code is None)):
                raise SystemExit(f"LSP search {key!r}: {str(msg)[:500]}")
            return msg.get("result")

    def expect(key, name, paths):
        send(query(key, name))
        check_paths(reply(key), paths)

    def check_paths(items, paths):
        if sorted(m["location"]["uri"] for m in items) != sorted(p.as_uri() for p in paths):
            raise SystemExit(f"unexpected symbol paths: {str(items)[:400]}")

    def timed(key):
        start = time.perf_counter_ns()
        send(query(key, "DiSkNaMe"))
        items = reply(key)
        duration = (time.perf_counter_ns() - start) / 1e6
        check_paths(items, [a, b])
        for m in items:
            if (m["name"], m["kind"], m["location"]["range"]) != (
                    "diskName", 12, dict(start=dict(line=0, character=4), end=dict(line=0, character=12))):
                raise SystemExit(f"bad workspace symbol: {m}")
        return round(duration, 3)

    try:
        init = dict(rootUri=root.as_uri(), workspaceFolders=[folder(left), folder(child), folder(right),
                                                            dict(uri="https://invalid", name="remote")])
        send(frame("initialize", init, 0), frame("initialized", {}))
        caps = reply(0)["capabilities"]
        if not caps["workspace"]["workspaceFolders"]["changeNotifications"]:
            raise SystemExit("missing folder change capability")
        cold = timed("cold")
        warm = [timed(i + 1) for i in range(repeats)]
        send(query("probe", "probe"))
        probes = reply("probe")
        if sorted((m["name"], m["kind"]) for m in probes) != [("GET /probe", 6), ("ProbeType", 23)]:
            raise SystemExit(f"missing closed route or type: {probes}")
        doc = dict(uri=a.as_uri())
        send(frame("textDocument/didOpen", dict(textDocument=dict(doc, version=1, text="pub overlay()=>1"))))
        expect("disk", "diskname", [b])
        expect("memory", "overlay", [a])
        send(frame("textDocument/didChange", dict(textDocument=dict(doc, version=2),
                                                  contentChanges=[dict(text="pub edited()=>2")])))
        expect("edit", "edited", [a])
        send(frame("textDocument/didClose", dict(textDocument=doc)))
        expect("close", "diskname", [a, b])
        stamp = a.stat()
        a.write_bytes(b"pub nextName(x)=>x\n")
        os.utime(a, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        expect("changed", "nextname", [a])
        a.unlink()
        expect("gone", "nextname", [])
        send(frame("workspace/didChangeWorkspaceFolders", dict(event=dict(removed=[folder(right)], added=[]))))
        expect("removed", "diskname", [])
        send(frame("workspace/didChangeWorkspaceFolders", dict(event=dict(removed=[], added=[folder(right)]))))
        expect("added", "diskname", [b])

        def cancel(key):
            return frame("$/cancelRequest", dict(id=key))

        # One write also exercises read-ahead inside the runtime's stdin buffer.
        send(query("7", "helper"), cancel(7), query(8, "disk"), cancel("7"), cancel(8), query(9, "disk"))
        reply("7", -32800)
        reply(8, -32800)
        check_paths(reply(9), [b])
        # Cancellation is scoped to a single request, even after reusing an ID.
        send(cancel("7"), query("7", "disk"), cancel(7))
        check_paths(reply("7"), [b])
        # A partial header or UTF-8 sequence must never block the preceding request.
        follow = query("中文", "disk")
        for cut in (8, follow.index("中".encode()) + 1):
            send(query("prior", "disk"), follow[:cut])
            check_paths(reply("prior"), [b])
            send(follow[cut:])
            check_paths(reply("中文"), [b])
        # Cross the 8192-byte runtime buffer with unrelated traffic.
        send(query(0, "helper"), frame("$/progress", dict(value="x" * 10000)), cancel(0), query(1, "disk"))
        reply(0, -32800)
        check_paths(reply(1), [b])
        send(query("bad", 42))
        reply("bad", -32602)
        send(query("cap", "helper"))
        if len(reply("cap")) != min(256, files):
            raise SystemExit("wrong symbol cap")

        def peak_rss():
            if sys.platform == "linux":
                status = Path(f"/proc/{proc.pid}/status").read_text()
                return int(next(line.split()[1] for line in status.splitlines() if line.startswith("VmHWM:")))
            return None

        metrics = dict(files=files, peak_kib=peak_rss(), cold_ms=cold,
                       warm_median_ms=round(statistics.median(warm), 3),
                       warm_p95_ms=sorted(warm)[(95 * repeats - 1) // 100], warm_ms=warm)
        if examples:
            # Separate from CI. Send the cancellation after discovery has started.
            project = Path(__file__).resolve().parents[1] / "examples"
            event = dict(removed=[folder(left), folder(child), folder(right)], added=[folder(project)])
            send(frame("workspace/didChangeWorkspaceFolders", dict(event=event)), query("active", "twice"))
            time.sleep(.020)
            start = time.perf_counter_ns()
            send(cancel("active"))
            reply("active", -32800)
            cancelled = round((time.perf_counter_ns() - start) / 1e6, 3)
            samples = []
            for i in range(repeats + 1):
                start = time.perf_counter_ns()
                expect(i, "workspaceSymbols", [project / "gorac.gr"])
                samples.append(round((time.perf_counter_ns() - start) / 1e6, 3))
            metrics["examples"] = dict(cancel_ms=cancelled, first_after_cancel_ms=samples[0],
                                       warm_median_ms=round(statistics.median(samples[1:]), 3),
                                       warm_p95_ms=sorted(samples[1:])[(95 * repeats - 1) // 100],
                                       peak_kib=peak_rss())
        send(frame("shutdown", {}, "end"), frame("exit", {}))
        reply("end")
        proc.stdin.close()
        if proc.wait(timeout=10) or proc.stdout.read() or proc.stderr.read():
            raise SystemExit("stale response or failed shutdown")
    finally:
        timer.cancel()
        if proc.poll() is None:
            proc.kill()
        proc.wait()
        for stream in (proc.stdin, proc.stdout, proc.stderr):
            stream.close()
    return metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gorac", type=Path)
    parser.add_argument("--files", type=int, default=320)
    parser.add_argument("--repeats", type=int, default=20)
    parser.add_argument("--examples", action="store_true", help="also measure a live cancellation in examples/")
    args = parser.parse_args()
    if not 1 <= args.files <= 4096 or args.repeats < 1:
        parser.error("need 1..4096 files and positive repeats")
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(check_search(args.gorac.resolve(), Path(tmp).resolve(), os.environ,
                                      args.files, args.repeats, args.examples), indent=2))
