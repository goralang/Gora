"""Drive signatureHelp against saved and in-progress code over LSP stdio."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from check_lsp_search import frame


DISK = '''pub type Row { ids:[int], active:[bool], note }
pub sample(ids:[int], limit:float):result[[bool],string]=>ok([])
hidden(x)=>x
'''
OPEN = '''pub sample(names:[string], flags:[bool]):[string]=>names
pub type Row { source: string, values: [float] }
'''
IMPORTS = 'import m "采样.gr"\r\nimport j "std/json"\r\n'
SAMPLE = "sample(ids: [int], limit: float): result[[bool], string]"
ROW = "Row(ids: [int], active: [bool], note)"
LOCAL = "use(a, b: [int], c: string): int"
PREFIX = "use(a,b:[int],c:string):int=>len(b)\nmain()=>{print(use("
# A marker is the insertion point. Positions count UTF-16 units, including
# when an emoji, a tab or a CRLF occurs before the insertion point.
CASES = [
    ('main()=>{print("中😀",m.sample(|[1,2],3.5))}', SAMPLE, 0),
    ('main()=>{print("中😀",m.sample([1,2],|3.5))}', SAMPLE, 1),
    ('main()=>{let x=m.sample([1,|2],3.5)}', SAMPLE, 0),
    ('main()=>{let x=m.sample([1,2]|,3.5)}', SAMPLE, 0),
    ('main()=>{let x=m.sample([], // 1,2\r\n\t|3.5)}', SAMPLE, 1),
    ('main()=>{let x=m.sample([1,2], |', SAMPLE, 1),
    ('main()=>{let x=m.sample([1,2], |)}', SAMPLE, 1),
    ('main()=>{print(m.Row([1,2],[true,false],|none))}', ROW, 2),
    ('main()=>{let x=m.Row([],[true,|', ROW, 1),
    (PREFIX + 'm.Row([],[],none),[2,3],|"🧪"))}', LOCAL, 2),
    (PREFIX + '{x:1,y:2},|[1],"a"))}', LOCAL, 1),
    (PREFIX + '"(,)//😀", [1,2],|', LOCAL, 2),
    (PREFIX + '1, [len([2,3]),|', LOCAL, 1),
    (PREFIX + '1,[len([2,3]|)],"end"))}', 'len(value)', 0),
    ('type R{weights:[float],ids:[int]} main()=>{let row=R([2.0],|', 'R(weights: [float], ids: [int])', 1),
    ('pub add(x:int, y:int)=>x+y\npub twice(a)=>add(a,|', 'add(x: int, y: int)', 1),
    ('main()=>{print(args(|))}', 'args(): [string]', None),
    ('main()=>{print(1,2,|3)}', 'print(values...)', 0),
    ('main()=>{print(j.at([1,2],|1))}', 'std/json.at(array, index)', 1),
    ('main()=>{print(j.as_ints(|', 'std/json.as_ints(value): result[[int], string]', 0),
    ('main()=>{print(j.as_strings(|[]))}', 'std/json.as_strings(value): result[[string], string]', 0),
    ('main()=>{print(j.as_bools(|[]))}', 'std/json.as_bools(value): result[[bool], string]', 0),
    ('main()=>{print(j.as_floats(|[]))}', 'std/json.as_floats(value): result[[float], string]', 0),
    ('main()=>{print(m.sample([1],2.5)|)}', 'print(values...)', 0),
    ('main()=>{let x=m.sample([1],2.5)|}', None, None),
    ('main()=>{let x=m.sample([], // , m.sample(|\n1.5)}', None, None),
    ('main()=>{let a="m.sample([1],|2.5)"}', None, None),
    ('main()=>{let a=m.hidden(|1)}', None, None),
    ('main()=>{let a=m.unknown(|1)}', None, None),
    ('main()=>{let m=1 let a=m.sample(|[],0.0)}', None, None),
    ('main()=>{let a=missing(|', None, None),
    ('main()=>{let a=m.sample([],1,|', None, None),
    ('main()=>{let a=m.sample([1),|', None, None),
    ('main()=>{let a=("|', None, None),
    ('main(|)=>{}', None, None),
    ('f(x:int,|y)=>x main()=>{}', None, None),
    ('f(x:int,|y)=>x main()=>{', None, None),
    ('f(x)=>{x?{ok(|a)=>ret a err(e)=>ret e}} main()=>{}', None, None),
    ('main()=>{let x=m.Row{ids:[],|active:[],note:none}}', None, None),
    ('|main()=>{}', None, None),
]


def expected(label, active):
    if label is None:
        return None
    names = label.split("(", 1)[1].split(")", 1)[0]
    params = [dict(label=value) for value in names.split(", ")] if names else []
    result = dict(signatures=[dict(label=label, parameters=params)], activeSignature=0)
    if active is not None:
        result["activeParameter"] = active
    return result


def point(prefix):
    return dict(line=prefix.count("\n"), character=len(prefix.rsplit("\n", 1)[-1].encode("utf-16-le")) // 2)


def check_signatures(exe, work, env):
    work.mkdir()
    if work.drive.endswith(":"):
        work = Path(work.drive.upper() + str(work)[2:])
    entry, dep = work / "main.gr", work / "采样.gr"
    uri, lib = entry.as_uri(), dep.as_uri()
    dep.write_bytes(DISK.encode())
    messages = [frame("initialize", dict(capabilities={}), "init"), frame("initialized", {})]
    wanted = {}

    def change(file, version, text, **opts):
        doc = dict(uri=file, version=version)
        if version == 1:
            messages.append(frame("textDocument/didOpen",
                                  dict(textDocument=dict(doc, languageId="gora", text=text))))
        else:
            messages.append(frame("textDocument/didChange",
                                  dict(textDocument=doc, contentChanges=[dict(text=text, **opts)])))

    def ask(key, pos, label, index):
        messages.append(frame("textDocument/signatureHelp", dict(textDocument=dict(uri=uri),
                                                                 position=pos), key))
        wanted[key] = expected(label, index)

    for number, (src, label, active) in enumerate(CASES, 1):
        before, after = (IMPORTS + src).split("|")
        change(uri, number, before + after)
        ask(number, point(before), label, active)

    # Unsaved dependencies override disk until close. A single UTF-16 edit
    # changes the active parameter without changing the declaration.
    version = len(CASES) + 1
    source = IMPORTS + 'main()=>{print("🧪",m.sample([],0.5),m.Row([],[],none))}'
    change(uri, version, source)
    first = point(source.split("[],0.5")[0])
    second = point(source.split("0.5")[0])
    row = point(source.split("[],[],none")[0])
    ask("disk", first, SAMPLE, 0)
    change(lib, 1, OPEN)
    ask("open", second, "sample(names: [string], flags: [bool]): [string]", 1)
    ask("constructor", row, "Row(source: string, values: [float])", 0)
    change(lib, 2, OPEN.replace("flags:[bool]", "weights:[float]"))
    ask("edit", second, "sample(names: [string], weights: [float]): [string]", 1)
    messages.append(frame("textDocument/didClose", dict(textDocument=dict(uri=lib))))
    ask("closed", second, SAMPLE, 1)
    ask("row", row, ROW, 0)
    # Replace a complete call with a partially typed argument list.
    change(uri, version + 1, "", range=dict(start=second, end=point(source)))
    ask("partial", second, SAMPLE, 1)
    for name, invalid in [("split", point(source.split("🧪")[0])), ("negative", dict(line=-1, character=0))]:
        if name == "split":
            invalid["character"] += 1
        messages.append(frame("textDocument/signatureHelp", dict(textDocument=dict(uri=uri),
                                                                 position=invalid), name))
    ask("recovered", second, SAMPLE, 1)
    messages += [frame("shutdown", {}, "stop"), frame("exit", {})]
    config = dict(env, PATH=str(work))
    run = subprocess.run([exe, "lsp", "--stdio"], cwd=work, env=config, input=b"".join(messages),
                         capture_output=True, timeout=90)
    if run.returncode or run.stderr:
        raise AssertionError((run.returncode, run.stderr[:600], run.stdout[-300:]))
    replies = {}
    data = run.stdout
    while data:
        header, data = data.split(b"\r\n\r\n", 1)
        size = int(header.removeprefix(b"Content-Length: "))
        msg, data = json.loads(data[:size]), data[size:]
        if msg.get("method") == "textDocument/publishDiagnostics":
            continue
        key = msg["id"]
        if key in replies:
            raise AssertionError(f"duplicate reply {key}")
        replies[key] = msg
    config = replies.pop("init")["result"]["capabilities"]["signatureHelpProvider"]
    if config != dict(triggerCharacters=["(", ","], retriggerCharacters=[")"]):
        raise AssertionError(config)
    for invalid in ("negative", "split"):
        if replies.pop(invalid)["error"]["code"] != -32602:
            raise AssertionError("invalid UTF-16 position")
    if replies.pop("stop")["result"] is not None or replies.keys() != wanted.keys():
        raise AssertionError("missing signature response")
    for key, result in wanted.items():
        if replies[key]["result"] != result:
            raise AssertionError((key, CASES[key-1] if isinstance(key, int) else key, result, replies[key]))
    if entry.exists() or dep.read_bytes() != DISK.encode():
        raise AssertionError("signature help changed the workspace")
    print(f"Verified {len(wanted)} signature requests and two invalid positions", flush=True)
    return len(wanted) + 2


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check_signatures(Path(sys.argv[1]).resolve(), Path(tmp).resolve() / "signatures", os.environ)
