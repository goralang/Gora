"""Replay field requests against local, imported and unsaved declarations."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from check_lsp_arrays import span
from check_lsp_search import frame
from check_lsp_signatures import expected, point


DISK = '''pub type Row { value: int, label: string, extra }
pub type Batch { rows: [Row] }
pub type Problem { reason: string }
type Hidden { value: bool }
pub rows():[Row]=>[]
pub read():result[[Row],Problem]=>ok(rows())
hidden():Hidden=>Hidden(true)
'''
OPEN = '\r\npub type Row { active: bool, label: string }\r\npub rows():[Row]=>[]\r\n'
VIA = '''import other "采样.gr"
pub type Page { page: other.Batch, a: other.Row }
pub list(): [other.Row] => other.rows()
'''
BASE = 'import a "采样.gr"\r\nimport r "via.gr"\r\n'
LOCAL = 'type Row { value: string, n: int }\r\n'
DISK_FIELDS = ["Row.value: int", "Row.label: string", "Row.extra"]
LOCAL_FIELDS = ["Row.value: string", "Row.n: int"]
OVERLAY = ["Row.active: bool", "Row.label: string"]


def fields(details):
    return [dict(label=item.split(".")[1].split(":")[0], detail=item, kind=5) for item in details]


def check_members(exe, work, env):
    work.mkdir()
    if work.drive.endswith(":"):
        work = Path(work.drive.upper() + str(work)[2:])
    entry, dep, via = work / "main.gr", work / "采样.gr", work / "via.gr"
    dep.write_bytes(DISK.encode())
    via.write_bytes(VIA.encode())
    uri, lib = entry.as_uri(), dep.as_uri()
    request = [frame("initialize", dict(capabilities={}), "init"), frame("initialized", {})]
    wanted, sources = {}, {}
    version = 0

    def change(text):
        nonlocal version
        version += 1
        doc = dict(uri=uri, version=version)
        if version == 1:
            request.append(frame("textDocument/didOpen", dict(textDocument=dict(doc, languageId="gora", text=text))))
        else:
            request.append(frame("textDocument/didChange", dict(textDocument=doc, contentChanges=[dict(text=text)])))

    def ask(method, text, result, target=uri):
        key = len(wanted) + 1
        wanted[key], sources[key] = result, (method, text)
        where = point(text.split("|")[0])
        request.append(frame("textDocument/" + method, dict(textDocument=dict(uri=target), position=where), key))

    def inspect(fragment, details=DISK_FIELDS, *, detail=None, definition=None, complete=True):
        raw = BASE + fragment
        text = raw.replace("|", "")
        change(text)
        if complete:
            ask("completion", raw, fields(details))
        if detail is None and details:
            detail = details[0]
        if detail is None:
            ask("hover", raw, None)
            ask("definition", raw, None)
            return
        word = detail.split(".")[1].split(":")[0]
        before, after = raw.split("|")
        if not after.startswith(word):
            raise AssertionError((word, after))
        area = dict(start=point(before), end=point(before + word))
        ask("hover", raw, dict(contents=dict(kind="plaintext", value=detail), range=area))
        if definition is None:
            definition = (lib, DISK)
        path, source = definition
        if source is None:
            source = text
        # Anchor to the declaring record even if a later type reuses a name.
        start = source.index("type " + detail.split(".")[0] + " ")
        block = source[:source.index("}", start) + 1]
        target = span(block, word + (":" if ":" in detail else " }"), word)
        ask("definition", raw, dict(uri=path, range=target))

    inspect('f(xs:[a.Row])=>xs[0].|value main()=>{}')
    inspect('f(xs:[a.Row])=>xs[1..][0].|value main()=>{}')
    inspect('f(b:a.Batch)=>b.rows[0].|value main()=>{}')
    inspect('f(b:a.Batch)=>b.|rows[0] main()=>{}', ["Batch.rows: [Row]"])
    inspect('f(x:r.Page)=>x.page.rows[0].|value main()=>{}')
    inspect('f(x:r.Page)=>x.a.|value main()=>{}')
    inspect('main()=>{let all=r.list() loop row in all {print("中😀",row.|value)}}')
    inspect('main()=>{loop i,row in r.list(){print("中😀",i,row.|value)}}')
    inspect('main()=>{loop a,row in r.list(){print(a.|value)}}', [])
    inspect('main()=>{loop i,a in r.list(){print(a.|value)}}')
    inspect('main()=>{let rows=r.list() loop i,rows in rows{print(rows.|value)}}')
    inspect('main()=>{print((a.Row(1,"s",none)).|value)}')
    inspect('main()=>{let x=a.Row{value:1,extra:none,label:"s"} print(x.|value)}')
    inspect('main()=>{print(a.rows()[0].|extra)}', detail="Row.extra")
    inspect('main()=>{let rows=a.rows() let copy=rows print(copy[0].|label)}', detail="Row.label: string")
    inspect('main()=>{let xs=[a.Row(1,"a",none),a.Row(2,"b",none)] print(xs[0].|value)}')
    inspect('f():result[int,a.Problem]=>{let xs=a.read()? ret ok(xs[0].|value)} main()=>{}')
    inspect('main()=>{a.read()?{ok(xs)=>{print(xs[0].|value)} err(e)=>{print(e.reason)}}}')
    inspect('main()=>{let r=a.read() r?{ok(xs)=>{} err(e)=>{print(e.|reason)}}}', ["Problem.reason: string"])
    inspect('f()=>{a.read()?{ok(xs)=>ret xs[0].|value err(e)=>ret 0}} main()=>{}')
    inspect(LOCAL + 'f(x:Row)=>x.|value main()=>{}', LOCAL_FIELDS, definition=(uri, None))
    inspect(LOCAL + 'f(x:Row)=>{if true {let x=a.rows()[0] ret x.|value} ret 0} main()=>{}')
    inspect(LOCAL + 'f(x:Row)=>{if false {let x=a.rows()[0] print(x.value)} ret x.|value} main()=>{}',
            LOCAL_FIELDS, definition=(uri, None))
    inspect(LOCAL + 'f(x:Row)=>{let y=x if true {let x=y print(x.|value)} ret 1} main()=>{}',
            LOCAL_FIELDS, definition=(uri, None))
    inspect(LOCAL + 'f(row:Row)=>{loop row in a.rows(){print(row.|value)} ret 1} main()=>{}')
    inspect(LOCAL + 'main()=>{print(a.rows()[0].|value)}')
    for fragment in [
        'main()=>{print(a.rows()[0].|)}',
        'main()=>{print("文😀",a.rows()[0].|',
        'f(xs:[a.Row])=>xs[0].|',
        'main()=>{loop item in a.rows(){print(item.|',
        'main()=>{loop i,row in r.list(){print(i,row.|',
        'main()=>{print(r.list()[0].val|',
        'main()=>{print(a.rows()[0].| // comment\r\n)}',
    ]:
        change(BASE + fragment.replace("|", ""))
        ask("completion", BASE + fragment, fields(DISK_FIELDS))
    for fragment in [
        'f(x)=>x.|value main()=>{}',
        'f(x:[a.Row])=>x.|value main()=>{}',
        'f(xs:[int])=>xs[0].|value main()=>{}',
        'type float{value:int} f(xs:[float])=>xs[0].|value main()=>{}',
        'f(x:a.Hidden)=>x.|value main()=>{}',
        'main()=>{print(a.hidden().|value)}',
        'main()=>{print(a.read().|value)}',
        'main()=>{let~ xs=a.rows() xs[]=1 print(xs[0].|value)}',
        'main()=>{let xs=[a.Row(1,"a",none),2] print(xs[0].|value)}',
        'main()=>{if true {let x=a.rows()[0]} print(x.|value)}',
        'main()=>{print(x.|value) let x=a.rows()[0]}',
        'main()=>{print(missing.Row(1).|value)}',
    ]:
        inspect(fragment, [])

    inspect('f(a:r.Page)=>a.a.|value main()=>{}')
    inspect('main()=>{loop a in r.list(){print(a.|value)}}')
    inspect('main()=>{loop a in [1,2]{print(a.|value)}}', [])
    inspect('main()=>{a.read()?{ok(a)=>{loop a in a {print(a.|value)}} err(e)=>{}}}')
    inspect('main()=>{print(a.Row{|value:3,label:"",extra:none})}',complete=False)
    inspect('f():a.Row=>a.rows()[0] main()=>{print(f().|value)}')
    inspect('type Outer{a:a.Row} f(v:Outer)=>v.a.|value main()=>{}')
    inspect('main()=>{let a=r.list()[0] print(a.|value)}')
    inspect('main()=>{let a=a.rows()[0] print(a.|value)}')
    inspect('main()=>{print(r.list()[0].|value)}')
    inspect('main()=>{print(a.rows()[0][0].|value)}',[])
    inspect('f(x:unknown.Row)=>x.|value main()=>{}',[])
    inspect('main()=>{print(a.Row(1,"abc",none).|label)}',detail='Row.label: string')
    inspect('main()=>{let s=a.read() s?{ok(a)=>{print(a[0].|value)} err(e)=>{}}}')
    inspect('main()=>{a.read()?{ok(x)=>{} err(a)=>{print(a.|reason)}}}',["Problem.reason: string"])
    raw = BASE + 'main()=>{print(a.rows()[0].|missing)}'
    change(raw.replace("|", ""))
    ask("completion", raw, fields(DISK_FIELDS))
    ask("definition", raw, None)
    ask("hover", raw, None)
    request.append(frame("textDocument/didOpen", dict(textDocument=dict(uri=lib, languageId="gora", version=1, text=OPEN))))
    inspect('main()=>{print(r.list()[0].|active)}', OVERLAY, definition=(lib, OPEN))
    decl = OPEN.replace("active:", "|active:")
    ask("hover", decl, dict(contents=dict(kind="plaintext", value="Row.active: bool"), range=span(OPEN, "active")), lib)
    edit = dict(range=span(OPEN, "active"), text="enabled")
    request.append(frame("textDocument/didChange", dict(textDocument=dict(uri=lib, version=2), contentChanges=[edit])))
    changed = OPEN.replace("active", "enabled")
    inspect('main()=>{print(a.rows()[0].|enabled)}', ["Row.enabled: bool", "Row.label: string"],
            definition=(lib, changed))
    inspect('main()=>{loop i,row in r.list(){print(i,row.|enabled)}}',
            ["Row.enabled: bool", "Row.label: string"], definition=(lib, changed))
    request.append(frame("textDocument/didClose", dict(textDocument=dict(uri=lib))))
    inspect('main()=>{print(r.list()[0].|value)}')
    for name in ["int", "string", "float", "bool"]:
        raw = 'import j "std/json" main()=>{print(j.get_' + name + '(none,|"key"))}'
        change(raw.replace("|", ""))
        label = "std/json.get_" + name + "(object, key): result[" + name + ", string]"
        ask("signatureHelp", raw, expected(label, 1))
    request += [frame("shutdown", {}, "stop"), frame("exit", {})]
    run = subprocess.run([exe, "lsp", "--stdio"], cwd=work, env=dict(env, PATH=str(work)),
                         input=b"".join(request), capture_output=True, timeout=90)
    if run.returncode or run.stderr:
        raise AssertionError((run.returncode, run.stderr[:500], run.stdout[-400:]))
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
        replies[key] = msg["result"]
    if replies.pop("init")["capabilities"]["completionProvider"]["triggerCharacters"] != ["."]:
        raise AssertionError("missing dot trigger")
    if replies.pop("stop") is not None or replies.keys() != wanted.keys():
        raise AssertionError("missing member response")
    for key, result in wanted.items():
        if replies[key] != result:
            raise AssertionError((key, sources[key], result, replies[key]))
    if entry.exists() or dep.read_bytes() != DISK.encode() or via.read_bytes() != VIA.encode():
        raise AssertionError("field lookup changed the workspace")
    print(f"Verified {len(wanted)} field, overlay and JSON accessor requests", flush=True)
    return len(wanted)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check_members(Path(sys.argv[1]).resolve(), Path(tmp) / "members", os.environ)
