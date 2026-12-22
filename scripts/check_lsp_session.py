"""Replay real incremental edits against two independent, same-named project graphs."""
import argparse
import json
import os
from pathlib import Path
import statistics
import subprocess
import tempfile
import threading
import time


def workspace(root):
    names = ["api", "client", "admin", "worker"]
    links = {name: {"common": "shared"} for name in names}
    for name in [*names, "shared"]:
        folder = root / name
        (folder / "src").mkdir(parents=True)
        (folder / "gora.toml").write_bytes(f'[package]\nname="{name}"\nversion="0.1.0"\n'.encode())
    (root / "gora.work").write_text(json.dumps(dict(format=1, members=names + ["shared"], links=links)))
    lib = root / "shared/src/lib.gr"
    lib.write_bytes(b"pub scale(x)=>x+1\n")
    return [(root / name / "src/main.gr").as_uri() for name in names], lib.as_uri()


def check_session(exe, root, env, edits=128, baseline=False):
    left, right = workspace(root / "first"), workspace(root / "second")
    opened = left[0] + right[0]
    prefix = "main()=>{print(h.scale(1)) print("
    source = 'import h "pkg/common"\n' + prefix + '0)}'
    config = dict(env, PATH=str(root), GORA_PYTHON="unavailable")
    proc = subprocess.Popen([exe, "lsp", "--stdio"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, cwd=root, env=config)
    timer = threading.Timer(180, proc.kill)
    timer.start()
    sequence = 0

    def send(method, params, req=False):
        nonlocal sequence
        msg = dict(jsonrpc="2.0", method=method, params=params)
        if req:
            sequence += 1
            msg["id"] = sequence
        payload = json.dumps(msg).encode()
        proc.stdin.write(f"Content-Length: {len(payload)}\r\n\r\n".encode() + payload)
        proc.stdin.flush()

    def request(method, **params):
        send(method, params, True)
        updates = []
        while True:
            header = proc.stdout.readline()
            if not header.startswith(b"Content-Length: ") or proc.stdout.readline() != b"\r\n":
                raise SystemExit(f"invalid language service frame {header!r}, status {proc.poll()}")
            msg = json.loads(proc.stdout.read(int(header.split(b":")[1])))
            if msg.get("method") == "textDocument/publishDiagnostics":
                updates.append(msg["params"])
            elif msg.get("id") == sequence and "result" in msg:
                return msg["result"], updates
            else:
                raise SystemExit(f"unexpected LSP message: {msg!r}")

    try:
        caps, _ = request("initialize", capabilities={})
        if not baseline and not caps["capabilities"].get("workspaceSymbolProvider"):
            raise SystemExit("workspace symbol capability missing")
        send("initialized", {})
        for uri in opened:
            send("textDocument/didOpen", dict(textDocument=dict(uri=uri, version=1, text=source)))
        for docs, lib in (left, right):
            definition, updates = request("textDocument/definition", textDocument=dict(uri=docs[0]),
                                          position=dict(line=1, character=prefix.index("scale") + 1))
            if definition["uri"] != lib or any(d["diagnostics"] for d in updates):
                raise SystemExit(f"cross-workspace lookup: {definition}, {updates[:2]}")

        durations, publications = [], 0
        uri = opened[0]
        prior = "0"
        for i in range(edits):
            version = i + 2
            value = "bad" if i % 2 == 0 else "0"
            span = dict(start=dict(line=1, character=len(prefix)),
                        end=dict(line=1, character=len(prefix) + len(prior)))
            start = time.perf_counter()
            send("textDocument/didChange", dict(textDocument=dict(uri=uri, version=version),
                                                 contentChanges=[dict(range=span, text=value)]))
            send("textDocument/didChange", dict(textDocument=dict(uri=uri, version=version - 1),
                                                 contentChanges=[dict(text="stale")]))
            symbols, updates = request("textDocument/documentSymbol", textDocument=dict(uri=uri))
            durations.append(round((time.perf_counter() - start) * 1000, 3))
            publications += len(updates)
            selected = [d for d in updates if d["uri"] == uri]
            if (len(selected) != 1 or selected[0]["version"] != version
                    or [d["code"] for d in selected[0]["diagnostics"]] != (["E011"] if value == "bad" else [])
                    or not any(s["name"] == "main" for s in symbols)
                    or (not baseline and len(updates) != 1)):
                raise SystemExit(f"stale or unrelated diagnostics after edit {i}: {updates[:2]}")
            prior = value

        if not baseline:
            for docs, lib in (left, right):
                send("textDocument/didOpen", dict(textDocument=dict(uri=lib, version=1, text="pub scale(x)=>x")))
            matches, _ = request("workspace/symbol", query="ScAl")
            if sorted(m["location"]["uri"] for m in matches) != sorted([left[1], right[1]]):
                raise SystemExit(f"workspace symbol isolation: {matches}")
            send("textDocument/didChange", dict(textDocument=dict(uri=left[1], version=2),
                                                contentChanges=[dict(text="pub scale(x)=>bad")]))
            _, updates = request("workspace/symbol", query="scale")
            if (len(updates) != 1 or updates[0]["uri"] != left[1]
                    or [d["code"] for d in updates[0]["diagnostics"]] != ["E011"]):
                raise SystemExit(f"shared module diagnostics: {updates[:2]}")
            send("textDocument/didClose", dict(textDocument=dict(uri=left[1])))
            matches, updates = request("workspace/symbol", query="scale")
            if ([m["location"]["uri"] for m in matches] != [right[1]] or len(updates) != 1
                    or updates[0]["uri"] != left[1] or updates[0]["diagnostics"]):
                raise SystemExit(f"stale symbol or diagnostic after close: {matches}, {updates}")
        request("shutdown")
        send("exit", {})
        proc.stdin.close()
        if proc.wait(timeout=15) or proc.stderr.read():
            raise SystemExit("language service shutdown failed")
    finally:
        timer.cancel()
        if proc.poll() is None:
            proc.kill()
        proc.wait()
        for stream in (proc.stdin, proc.stdout, proc.stderr):
            stream.close()
    return dict(edits=edits, publications=publications, median_ms=statistics.median(durations),
                p95_ms=sorted(durations)[(95 * edits - 1) // 100])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gorac", type=Path)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--edits", type=int, default=1000)
    args = parser.parse_args()
    if args.edits < 1:
        parser.error("positive edit count required")
    for name, exe in [("baseline", args.baseline), ("candidate", args.gorac)]:
        if exe:
            with tempfile.TemporaryDirectory() as tmp:
                print(name, check_session(exe.resolve(), Path(tmp).resolve(), os.environ, args.edits, name == "baseline"))
