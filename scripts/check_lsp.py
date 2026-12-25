"""Drive the installed server through real stdio pipes, without an editor."""
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile


def check_lsp(exe, work, env):
    work.mkdir()
    entry = work / "中文 main.gr"
    dep = work / "helper.gr"
    dep.write_bytes(b"pub twice(n)=>n+n")
    uri, lib = entry.as_uri(), dep.as_uri()
    messages = []
    requests = {}

    def add(method, params=None, key=None):
        request = dict(jsonrpc="2.0", method=method, params=params)
        if key:
            requests[key] = request["id"] = len(requests)
        messages.append(json.dumps(request, ensure_ascii=False).encode())

    def notify(action, file, version=None, source=None):
        info = dict(uri=file)
        args = dict(textDocument=info)
        if version:
            info["version"] = version
            if action == "didOpen":
                info.update(text=source, languageId="gora")
            else:
                args.update(contentChanges=[dict(text=source)])
        add("textDocument/" + action, args)

    def ask(key, line=0, col=0, **args):
        add("textDocument/" + key.split("_")[0], dict(textDocument=dict(uri=uri),
            position=dict(line=line, character=col), **args), key)

    add("test", key="early")
    messages.append(b"{")
    add("initialize", dict(capabilities={}), "init")
    add("initialized", {})
    add("test", key="unknown")
    notify("didOpen", uri, 1, 'main()=>{print("中😀") print(bad)}')
    source = 'import h "helper.gr"\r\nf(x)=>x+1\r\nmain()=>{print(f(h.twice(1)))}'
    notify("didChange", uri, 2, source)
    ask("documentSymbol")
    ask("definition", 2, 21)
    ask("hover", 2, 21)
    ask("references", 2, 15, context=dict(includeDeclaration=True))
    ask("rename", 2, 15, newName="incr")
    ask("rename_bad", 2, 15, newName="main")
    ask("formatting")
    notify("didOpen", lib, 1, "pub twice(n)=>bad")
    notify("didChange", lib, 2, "pub twice(n)=>n+n")
    notify("didClose", lib)
    notify("didChange", uri, 3, 'import h "helper.gr"\nmain()=>{print(h.)}')
    ask("completion", 1, 17)
    notify("didChange", uri, 4, 'f(x)=>x+1\nmain()=>{print(f("x"))}')
    notify("didChange", uri, 3, "stale")
    notify("didSave", uri)
    notify("didClose", uri)
    # Use two ranges in one notification. The second is relative to the
    # preceding edit, and the emoji before both edits occupies two units.
    def edit(start, end, text):
        return dict(range=dict(start=dict(line=0, character=start),
                               end=dict(line=0, character=end)), text=text)

    def change(version, *edits):
        add("textDocument/didChange", dict(textDocument=dict(uri=uri, version=version),
                                          contentChanges=edits))

    notify("didOpen", uri, 5, 'main()=>{print("😀") print(bad)}')
    change(6, edit(17, 18, "x"))  # split surrogate pair, ignore the whole notification
    change(6, edit(18, 18, "中"), edit(28, 31, "42"))
    change(7, edit(28, 30, "bad"))
    notify("didChange", uri, 8, 'import j "std/data"\nmain()=>{let x=j.decode("null")}\nf(a:int,b:string):string=>b')
    ask("hover_param", 2, 26)
    ask("definition_param", 2, 26)
    ask("hover_json", 1, 18)
    ask("completion_json", 1, 17)
    notify("didChange", uri, 9, 'import b "std/bytes"\nmain()=>{let x=b.from_text("abc")}')
    ask("hover_bytes", 1, 18)
    ask("completion_bytes", 1, 17)
    library_ops = [
        ("time", 'format_utc(0)', "format_utc(unixMs)"),
        ("math", 'sqrt(4.0)', "sqrt(x)"),
        ("log", 'info("test",none)', "info(event, detail)"),
        ("random", 'below(2)', "below(bound)"),
        ("env", 'get("KEY")', "get(name)"),
        ("path", 'join("a","b")', "join(base, relative)"),
        ("fs", 'read_limit("x",0)', "read_limit(path, maxBytes)"),
        ("json", 'get(1,"x")', "get(object, key)"),
    ]
    for version, (module, call, _) in enumerate(library_ops, 10):
        notify("didChange", uri, version, f'import c "std/{module}"\nmain()=>{{let x=c.{call}}}')
        ask("hover_config_" + module, 1, 18)
        ask("completion_config_" + module, 1, 17)
    request = 'app 80{POST "/" (r)=>{let doc=j.request(r) ret 200 {}}}'
    notify("didChange", uri, 10 + len(library_ops), 'import j "std/json"\n' + request)
    ask("hover_request", 1, request.index("request") + 1)
    ask("completion_request", 1, request.index("request"))
    notify("didClose", uri)
    add("shutdown", key="stop")
    add("exit")
    wire = b"".join(f"Content-Length: {len(m)}\r\n\r\n".encode() + m for m in messages)
    child = subprocess.run([exe, "--lang=zh", "lsp", "--stdio", "--warn-types"], cwd=work,
                           input=wire, capture_output=True, timeout=90, env=dict(env, PATH=str(work), GORA_PYTHON="unavailable"))
    if child.returncode or child.stderr:
        raise SystemExit(f"LSP exit {child.returncode}: {child.stderr!r}")
    out = child.stdout
    replies, diagnostics = {}, []
    while out:
        header, out = out.split(b"\r\n\r\n", 1)
        size = int(header.removeprefix(b"Content-Length: "))
        msg, out = json.loads(out[:size]), out[size:]
        if "id" in msg:
            replies[msg["id"]] = msg
        elif msg["method"] == "textDocument/publishDiagnostics":
            diagnostics.append(msg["params"])
        else:
            raise SystemExit(f"unexpected server message: {msg}")

    def answer(key):
        return replies[requests[key]]["result"]

    codes = [replies[requests[k]]["error"]["code"] for k in ("early", "unknown", "rename_bad")]
    if codes != [-32002, -32601, -32602] or replies[None]["error"]["code"] != -32700:
        raise SystemExit("LSP error recovery")
    if answer("init")["capabilities"]["textDocumentSync"]["change"] != 2 or answer("stop") is not None:
        raise SystemExit("LSP lifecycle")
    definition = answer("definition")
    if (definition["uri"] != lib or definition["range"]["start"]["character"] != 4
            or answer("hover")["contents"]["value"] != "twice(n)"
            or [s["name"] for s in answer("documentSymbol")] != ["h", "f", "main"]
            or len(answer("references")) != 2 or len(answer("rename")["changes"][uri]) != 2
            or "f(x) => x + 1" not in answer("formatting")[0]["newText"]
            or [i["label"] for i in answer("completion")] != ["twice"]):
        raise SystemExit(f"LSP language features: {replies}")
    if (answer("hover_json")["contents"]["value"] != "std/data.decode(raw)"
            or "decode" not in [item["label"] for item in answer("completion_json")]):
        raise SystemExit("LSP standard library")
    if (answer("hover_param")["contents"]["value"] != "parameter b: string"
            or answer("definition_param")["range"]["start"] != {"line": 2, "character": 8}):
        raise SystemExit("LSP typed parameter")
    if (answer("hover_bytes")["contents"]["value"] != "std/bytes.from_text(text)"
            or {item["label"] for item in answer("completion_bytes")} !=
            {"from_array", "from_text", "to_text", "concat"}):
        raise SystemExit("LSP byte buffer operations")
    for module, call, signature in library_ops:
        if (answer("hover_config_" + module)["contents"]["value"] != f"std/{module}.{signature}"
                or call.split("(")[0] not in {item["label"] for item in answer("completion_config_" + module)}):
            raise SystemExit(f"LSP std/{module} configuration API")
    if (answer("hover_request")["contents"]["value"] != "std/json.request(req)"
            or "request" not in {item["label"] for item in answer("completion_request")}):
        raise SystemExit("LSP strict request API")
    updates = [d for d in diagnostics if d.get("version", 0) >= 5]
    if ([d["version"] for d in updates] != list(range(5, 11 + len(library_ops)))
            or updates[1]["diagnostics"] or any(d["diagnostics"] for d in updates[3:])
            or updates[2]["diagnostics"][0]["range"]["start"]["character"] != 28):
        raise SystemExit(f"LSP UTF-16 edits: {updates}")
    first = diagnostics[0]["diagnostics"][0]
    if (first["code"] != "E011" or first["range"]["start"]["character"] != 28
            or diagnostics[1]["diagnostics"] or diagnostics[-1]["diagnostics"]
            or not any(d["uri"] == lib and d.get("version") == 1 and d["diagnostics"] for d in diagnostics)
            or not any(d["uri"] == lib and d.get("version") == 2 and not d["diagnostics"] for d in diagnostics)
            or [d["diagnostics"][0]["code"] for d in diagnostics if d.get("version") == 4] != ["W001", "W001"]
            or entry.exists() or dep.read_bytes() != b"pub twice(n)=>n+n"):
        raise SystemExit(f"LSP diagnostics: {diagnostics}")
    for invalid in (b"Content-Length: 16777217\r\n\r\n", b"Content-Length: 5\r\n\r\n{}",
                    b"Content-Length: 0\r\nContent-Length: 0\r\n\r\n"):
        result = subprocess.run([exe, "lsp"], input=invalid, cwd=work, capture_output=True, timeout=10,
                                env=dict(env, PATH=str(work)))
        if result.returncode != 1 or result.stdout or result.stderr:
            raise SystemExit(f"invalid LSP framing: {result}")
    print("Verified gorac lsp over stdio", flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check_lsp(Path(sys.argv[1]).resolve(), Path(tmp) / "editor", os.environ)
