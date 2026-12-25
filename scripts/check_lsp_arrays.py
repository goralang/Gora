"""Check typed array signatures and diagnostics through unsaved LSP edits."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from check_lsp_search import frame


DISK = 'pub keep(xs:[int]):[int]=>xs\npub parse(n:int):result[int,string]=>ok(n)\n'
OPEN = '\npub keep(xs: [ string ]):[string]=>xs\n'
FORMATTED = 'pub keep(xs: [string]): [string] => xs\n'
MAIN = ('import m "lib.gr"\r\nimport t "std/text"\r\nimport d "std/dict"\r\n'
        'main()=>{print("中😀",m.keep([1,2])) print(args(),split("a",","),t.split("b",","),d.keys(d.new()))}')
WARNING = 'increment(x)=>x+1\nmain()=>{print("中😀",increment(args()[0]))}'


def span(source, needle, token=None):
    """Return the UTF-16 range of a token in the last matching fragment."""
    prefix, _ = source.rsplit(needle, 1)
    if token:
        prefix += needle[:needle.index(token)]
        needle = token
    line = prefix.count("\n")
    col = len(prefix.split("\n")[-1].encode("utf-16-le")) // 2
    return dict(start=dict(line=line, character=col),
                end=dict(line=line, character=col + len(needle.encode("utf-16-le")) // 2))


def check_lsp_arrays(exe, work, env):
    work.mkdir()
    # Match the drive spelling used by the SDK's local file URI decoder.
    if work.drive.endswith(":"):
        work = Path(work.drive.upper() + str(work)[2:])
    entry, dep = work / "入口.gr", work / "lib.gr"
    dep.write_bytes(DISK.encode())
    uri, lib = entry.as_uri(), dep.as_uri()
    messages = [frame("initialize", dict(capabilities={}), "init"), frame("initialized", {})]

    def send(method, file, key=None, version=None, text=None, **args):
        doc = dict(uri=file)
        if version:
            doc["version"] = version
        if text is not None:
            doc.update(languageId="gora", text=text)
        messages.append(frame("textDocument/" + method, dict(textDocument=doc, **args), key))

    def change(file, version, text, **edit):
        send("didChange", file, version=version, contentChanges=[dict(text=text, **edit)])

    signatures, definitions = {}, {}

    def inspect(key, file, source, needle, name, detail, target=None):
        # Use the start of the name so completion sees the module's dot.
        where = span(source, needle, name)
        for method in ("hover", "completion"):
            send(method, file, method + key, position=where["start"])
        signatures[key] = name, detail, where
        if target:
            send("definition", file, "definition" + key, position=where["start"])
            definitions[key] = dict(uri=lib, range=target)

    send("didOpen", uri, version=1, text=MAIN)
    disk = "keep(xs: [int]): [int]"
    inspect("disk", uri, MAIN, "keep", "keep", disk, span(DISK, "keep"))
    inspect("args", uri, MAIN, "args", "args", "args(): [string]")
    inspect("split", uri, MAIN, ",split", "split", "split(s, sep): [string]")
    inspect("text", uri, MAIN, "t.split", "split", "std/text.split(s, sep): [string]")
    inspect("dict", uri, MAIN, "d.keys", "keys", "std/dict.keys(dict): [string]")

    # The signature changes without touching the disk. Fix the caller,
    # break and restore the return expression, then discard the overlay.
    send("didOpen", lib, version=1, text=OPEN)
    inspect("overlay", uri, MAIN, "keep", "keep", "keep(xs: [string]): [string]", span(OPEN, "keep"))
    inspect("param", lib, OPEN, "=>xs", "xs", "parameter xs: [string]", span(OPEN, "xs:", "xs"))
    change(uri, 2, '"a"', range=span(MAIN, "1,2"))
    fixed = MAIN.replace("1,2", '"a"')
    broken = OPEN.replace("=>xs", '=>["中😀",1]')
    change(lib, 2, broken)
    change(lib, 3, OPEN)
    send("formatting", lib, "format")
    whole = dict(start=dict(line=0, character=0), end=dict(line=2, character=0))
    change(lib, 4, FORMATTED, range=whole)
    send("formatting", lib, "again")
    send("didClose", lib)
    inspect("closed", uri, fixed, "keep", "keep", disk, span(DISK, "keep"))
    change(uri, 3, WARNING)
    change(uri, 4, "1", range=span(WARNING, "args()[0]"))
    messages.extend([frame("shutdown", {}, "stop"), frame("exit", {})])
    wire = b"".join(messages)
    config = dict(env, PATH=str(work), GORA_PYTHON="unavailable")
    requests = publications = 0
    for lang, flags in (("en", []), ("zh", ["--warn-types"])):
        run = subprocess.run([exe, "--lang=" + lang, "lsp", "--stdio", *flags], input=wire, cwd=work,
                             capture_output=True, env=config, timeout=90)
        if run.returncode or run.stderr:
            raise AssertionError(f"LSP array session ({lang}): {run.returncode}, {run.stderr!r}")
        replies, updates = {}, {uri: [], lib: []}
        out = run.stdout
        while out:
            header, out = out.split(b"\r\n\r\n", 1)
            size = int(header.removeprefix(b"Content-Length: "))
            msg, out = json.loads(out[:size]), out[size:]
            if msg.get("method") == "textDocument/publishDiagnostics":
                p = msg["params"]
                updates[p["uri"]].append((p.get("version"), p["diagnostics"]))
                publications += 1
            elif "result" in msg and msg["id"] not in replies:
                replies[msg["id"]] = msg["result"]
            else:
                raise AssertionError(f"unexpected LSP array message: {msg}")
        for key, (name, detail, where) in signatures.items():
            hover = replies["hover" + key]
            items = {i["label"]: i.get("detail") for i in replies["completion" + key]}
            if (hover != dict(contents=dict(kind="plaintext", value=detail), range=where)
                    or items.get(name) != detail):
                raise AssertionError(f"LSP {key}: {hover}, {items.get(name)!r}")
        for key, target in definitions.items():
            if replies["definition" + key] != target:
                raise AssertionError(f"LSP {key}: expected {target}, got {replies['definition' + key]}")
        if (replies["format"] != [dict(range=whole, newText=FORMATTED)] or replies["again"] != []
                or {i["label"]: i["detail"] for i in replies["completiondisk"]}.get("parse")
                != "parse(n: int): result[int, string]"):
            raise AssertionError(f"LSP array formatting or result signature: {replies['format']}")
        if replies.pop("init")["capabilities"]["positionEncoding"] != "utf-16" or replies.pop("stop") is not None:
            raise AssertionError("unexpected LSP array session lifecycle")
        requests += len(replies)

        def error(code, source, needle, detail):
            labels = {"E096": ("argument type mismatch", "实参类型不匹配"),
                      "E097": ("return type mismatch", "返回值类型不匹配")}
            message = labels[code][lang == "zh"] + ' "' + detail + '"'
            return [dict(code=code, source="gorac", message=message, severity=1,
                         range=span(source, needle, needle[0]))]

        warning = []
        if flags:
            message = f"increment(x) 需要 int，实际为 string\n  类型约束来自 +，位置 {entry.as_posix()}:1:16 [15]"
            warning = [dict(code="W001", source="gorac", severity=2, message=message,
                            range=span(WARNING, "increment", "i"))]
        expected = {
            uri: [(1, []), (1, error("E096", MAIN, "1", "string != int")), (2, []),
                  (2, error("E096", fixed, '"a"]', "int != string")), (3, warning), (4, [])],
            lib: [(1, []), (2, error("E097", broken, "1", "string != int")), (3, []), (4, []), (None, [])],
        }
        if updates != expected or entry.exists() or dep.read_bytes() != DISK.encode():
            raise AssertionError(f"LSP array overlays ({lang}): expected {expected}, got {updates}")
    print(f"Verified {requests} array LSP requests and {publications} diagnostic updates", flush=True)
    return [requests, publications]


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check_lsp_arrays(Path(sys.argv[1]).resolve(), Path(tmp) / "arrays", os.environ)
