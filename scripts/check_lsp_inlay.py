"""Verify record field labels, half-open ranges and live dependency snapshots."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from check_lsp_search import frame
from check_lsp_signatures import point


DISK = 'pub type Row { name:string, qty:int }\ntype Hidden { secret:int }\npub work(n:int)=>n\n'
OPEN = 'pub type Row { label:string, total:int }\n'
IMPORTS = 'import stock "仓库 模型.gr"\r\n'
ROW = 'type Row { name:string, qty:int }\r\n'
CASES = [
    ROW + 'main()=>{print(Row(@name:"泵😀",@qty:10))}',
    ROW + 'main()=>{let name="A" let qty=1 print(Row(name,qty))}',
    ROW + 'main()=>{let qty=1 print(Row(@name:"",@qty:qty+1))}',
    ROW + 'main()=>{let name="A" print(Row(name,@qty:(1+2)))}',
    ROW + 'main()=>{let a=Row{qty:7,name:"text"} print({name:"x",qty:7})}',
    ROW + 'main()=>{let x="Row(a,b)" // Row(3,4)\r\nprint(x)}',
    ROW + 'main()=>{print("中😀", Row(@name:"a,b", // ,😀\r\n\t@qty:-1))}',
    ROW + 'type Pair { left: Row, right: Row }\nmain()=>{print(Pair(@left:Row(@name:"a",@qty:1),'
          '@right:Row(@name:"b",@qty:2)))}',
    'type Readings { xs:[int], memo } main()=>{print(Readings(@xs:[1,2,3],@memo:none))}',
    'type One { x:int } read()=>One(@x:2) main()=>{print(read())}',
    'work(one:int,two:int)=>one+two main()=>{print(work(1,2))}',
    ROW + 'main()=>{print(Row("x"),Row("x",2,3),Row())}',
    ROW + 'main()=>{let x=Row("x",',
    IMPORTS + 'main()=>{print(stock.Row(@name:"a",@qty:stock.work(1)))}',
    IMPORTS + 'main()=>{print(stock.Hidden(7),stock.work(3))}',
    IMPORTS + 'main()=>{if true{let stock=0 print(stock.Row("x",2))} print(stock.Row(@name:"b",@qty:3))}',
    IMPORTS + 'main()=>{loop stock,v in [1]{print(stock.Row("x",2))}}',
    IMPORTS + 'type Row { local:int }\nmain()=>{print(Row(@local:1),stock.Row(@name:"",@qty:0))}',
    'import x "missing.gr" main()=>{print(x.Row(2,3))}',
    'import d "std/dict" main()=>{print(d.get_or(d.new(),"absent",1))}',
    'type Bad { x:int,x:int } main()=>{print(Bad(2,3))}',
    'type Bad { x:int } type Bad { y:int } main()=>{print(Bad(1))}',
]


def hint(position, field):
    return dict(position=position, label=field + ":", kind=2, paddingRight=True)


def marked(text):
    parts = re.split(r"@(\w+):", text)
    source, hints = parts[0], []
    for name, code in zip(parts[1::2], parts[2::2]):
        hints.append(hint(point(source), name))
        source += code
    return source, hints


def check_inlay(exe, work, env):
    work.mkdir()
    if work.drive.endswith(":"):
        work = Path(work.drive.upper() + str(work)[2:])
    file, dep = work / "unsaved.gr", work / "仓库 模型.gr"
    uri, lib = file.as_uri(), dep.as_uri()
    dep.write_bytes(DISK.encode())
    messages = [frame("initialize", dict(capabilities={}), "init"), frame("initialized", {})]
    wants = {}

    def change(path, version, text, **extra):
        doc = dict(uri=path, version=version)
        if version == 1:
            messages.append(frame("textDocument/didOpen", dict(textDocument=dict(doc, languageId="gora", text=text))))
        else:
            messages.append(frame("textDocument/didChange",
                                  dict(textDocument=doc, contentChanges=[dict(text=text, **extra)])))

    def ask(key, want, start=None, end=None, target=uri, missing=False):
        params = dict(textDocument=dict(uri=target))
        if not missing:
            params["range"] = dict(start=start or point(""), end=end or point(source))
        messages.append(frame("textDocument/inlayHint", params, key))
        wants[key] = want

    for version, case in enumerate(CASES, 1):
        source, hints = marked(case)
        change(uri, version, source)
        ask(version, hints)

    source, hints = marked(IMPORTS + 'main()=>{print("🧪中",stock.Row(@name:"😀",@qty:7))}')
    version = len(CASES) + 1
    change(uri, version, source)
    first, second = (item["position"] for item in hints)
    ask("both", hints)
    ask("before", [], end=first)
    ask("only first", hints[:1], first, second)
    ask("only second", hints[1:], second)
    ask("empty", [], first, first)
    ask("reversed", None, second, first)
    ask("negative", None, dict(line=0, character=-1))
    ask("outside", None, end=dict(line=500, character=0))
    half = point(source.split("🧪")[0])
    half["character"] += 1
    ask("surrogate", None, half)
    ask("missing", None, missing=True)
    ask("unknown", None, target=lib)
    change(lib, 1, OPEN)
    live = [hint(first, "label"), hint(second, "total")]
    ask("overlay", live)
    change(lib, 2, "pub type Row { x: int }\n")
    ask("arity", [])
    change(lib, 3, OPEN.removeprefix("pub "))
    ask("private", [])
    change(lib, 4, OPEN)
    change(lib, 4, DISK)
    ask("stale", live)
    messages.append(frame("textDocument/didClose", dict(textDocument=dict(uri=lib))))
    ask("close", hints)
    prefix = source.split("🧪")[0]
    change(uri, version + 1, "a", range=dict(start=point(prefix), end=point(prefix + "🧪")))
    source = source.replace("🧪", "a")
    ask("shift", [hint(point(source.split('"😀"')[0]), "name"), hint(point(source.split("7)")[0]), "qty")])
    # Many hint positions on one line, all with a non-BMP prefix.
    prefix, call = 'type V{x:int} main()=>{print("😀",', "V(9)"
    source = prefix + ",".join([call] * 512) + ")}"
    change(uri, version + 2, source)
    ask("long", [hint(dict(line=0, character=point(prefix)["character"] + i * 5 + 2), "x") for i in range(512)])
    messages.extend([frame("shutdown", {}, "stop"), frame("exit", {})])
    run = subprocess.run([exe, "lsp", "--stdio"], input=b"".join(messages), capture_output=True,
                         timeout=90, cwd=work, env=dict(env, PATH=""))
    if run.returncode or run.stderr:
        raise AssertionError((run.returncode, run.stderr[:500], run.stdout[-400:]))
    data, replies = run.stdout, {}
    while data:
        header, data = data.split(b"\r\n\r\n", 1)
        size = int(header.removeprefix(b"Content-Length: "))
        msg, data = json.loads(data[:size]), data[size:]
        if msg.get("method") == "textDocument/publishDiagnostics":
            continue
        key = msg["id"]
        if key in replies:
            raise AssertionError(("duplicate reply", key))
        replies[key] = msg
    if replies.pop("init")["result"]["capabilities"].get("inlayHintProvider") is not True:
        raise AssertionError("missing inlayHintProvider")
    if replies.pop("stop")["result"] is not None or replies.keys() != wants.keys():
        raise AssertionError("missing hint response")
    for key, want in wants.items():
        msg = replies[key]
        if want is None:
            if msg.get("error", {}).get("code") != -32602:
                raise AssertionError((key, msg))
        elif msg.get("result") != want:
            raise AssertionError((key, str(want)[:500], str(msg)[:500]))
    if file.exists() or dep.read_bytes() != DISK.encode():
        raise AssertionError("field hints changed the workspace")
    print(f"Verified {len(wants)} positional field hint requests and invalid ranges", flush=True)
    return len(wants)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check_inlay(Path(sys.argv[1]).resolve(), Path(tmp).resolve() / "inlay", os.environ)
