"""Assert the exact token set for each read, write, navigation and rename."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from check_lsp_search import frame
from check_lsp_signatures import expected, point


# @ declaration, | read, # write. Every unmarked name must be left alone.
CASES = [
    ('import d "std/dict" main()=>{let~ m=d.new() m["键"]=2 loop @k,v in m{print(|k,v)}}', "loop k: string"),
    ('import d "std/dict" main()=>{loop @k,v in d.new(){print(|k,v)}}', "loop k: string"),
    ('import d "std/dict" main()=>{let m=d.new() let n=m loop @m,v in n{print(|m,v)}}', "loop m: string"),
    ('import d "std/dict" main()=>{loop @i,k in d.keys(d.new()){print(|i,k)}}', "loop i: int"),
    ('import d "std/dict" main()=>{let m=d.new() if true {let m=[] loop @i,k in m{print(|i,k)}}}', "loop i: int"),
    ('import j "std/json" f(doc)=>{if j.kind(doc)!="array"{ret 0} loop @i,r in doc{print(|i,r)} ret 1} main()=>{}',
     "loop i: int"),
    ('import j "std/json" f(xs)=>{loop r in xs{if j.kind(r)!="dict"{continue} '
     'loop @k,v in r{print(|k,v)}} ret 0} main()=>{}', "loop k: string"),
    ('import j "std/json" f(m)=>{if j.kind(m)=="dict"{loop @k,v in m{print(|k,v)}} ret 0} main()=>{}',
     "loop k: string"),
    ('import j "std/json" f(m)=>{if j.kind(m)!="dict"{print(1)} loop @k,v in m{print(|k,v)} ret 0} main()=>{}',
     "loop k"),
    ('kind(x)=>"dict" f(m)=>{if kind(m)=="dict"{loop @k,v in m{print(|k,v)}} ret 0} main()=>{}', "loop k"),
    ('f(xs)=>{loop @key,x in xs{print(|key,x)} ret 1} main()=>{}', "loop key"),
    ('f(xs:[int])=>{loop @i,v in xs{print(|i,v)} ret 1} main()=>{}', "loop i: int"),
    ('f(@xs:[int])=>{loop i,xs in |xs{print(i,xs)} ret |xs} main()=>{}', "parameter xs: [int]"),
    ('f(xs:[int])=>{loop i,@xs in xs{print(i,|xs)} ret xs} main()=>{}', "loop xs"),
    ('main()=>{let @i=2 loop i,x in [|i,|i]{print(i,x)} print(|i)}', "let i"),
    ('main()=>{let i=2 loop @i,x in [i,i]{print(|i,x)} print(i)}', "loop i: int"),
    ('main()=>{loop @i,x in [1,2]{loop i,y in [|i]{print(i,y)} print(|i)}}', "loop i: int"),
    ('main()=>{loop i,x in [1,2]{loop @i,y in [i]{print(|i,y)} print(i)}}', "loop i: int"),
    ('main()=>{loop @i,x in "中😀"{print("中😀",|i) if |i==1{continue} print(|i)}}', "loop i: int"),
    ('main()=>{loop @i,x in []{} loop i,x in [1]{print(i)}}', "loop i: int"),
    ('main()=>{loop @x in [1,2]{print(|x)} loop x in [3]{print(x)}}', "loop x"),
    ('main()=>{let~ @xs=[1] #xs[]=|xs[0] #xs[0]=2 #xs=[|xs[0]] print(|xs)}', "let xs"),
    ('main()=>{let~ @x=1 if true{let x=|x+1 print(x)}else{#x=|x+1} print(|x)}', "let x"),
    ('main()=>{let x=1 if true{let @x=x+1 print(|x)}else{print(x)} print(x)}', "let x"),
    ('f(@x:int)=>|x+|x\r\ng(x)=>x\r\nmain()=>{print(f(1))}', "parameter x: int"),
    ('f(n)=>{n?{ok(@v)=>ret |v err(v)=>ret v}} main()=>{}', "ok v"),
    ('f(n)=>{n?{ok(v)=>ret v err(@v)=>{print(|v) ret |v}}} main()=>{}', "err v"),
    ('read(x):result[int,string]=>{let @v=ok(x)? ret ok(|v+1)} main()=>{}', "let v"),
    ('type R{value:int} main()=>{let @value=1 let r=R{value:|value} print(r.value,|value)}', "let value"),
    ('type Row{row:int} main()=>{loop i,@row in [Row(1)]{print(|row.row,{row:|row.row})}}', "loop row"),
    ('main()=>{\r\n let @data="data😀" // data\r\n print("😀",|data) // data\r\n}', "let data"),
    ('app 80{GET "/:id"(@r)=>{ret 200 {r:|r.id}}}', "request r"),
    ('app 80{GET "/"=>{let ch=chan() loop @i,n in [2]{go{ch <- |i+n}} ret 200 {v:<-ch}}}', "loop i: int"),
    ('app 80{GET "/"=>{let @ch=chan() go{|ch <- 1 close(|ch)} ret 200 {n:<-|ch}}}', "let ch"),
    ('app 80{GET "/"=>{let ch=chan() loop @i,x in ch{print(|i,x)} ret 200 {}}}', "loop i: int"),
]


def marked(text):
    sections, marks = [], []
    pos = 0
    for match in re.finditer(r"([@|#])([a-zA-Z_]\w*)", text):
        sections.append(text[pos:match.start()])
        before = "".join(sections)
        sections.append(match[2])
        area = dict(start=point(before), end=point(before + match[2]))
        marks.append((3 if match[1] != "|" else 2, area))
        pos = match.end()
    return "".join(sections) + text[pos:], marks


def check_locals(exe, work, env):
    work.mkdir()
    if work.drive.endswith(":"):
        work = Path(work.drive.upper() + str(work)[2:])
    file = work / "未保存 变量.gr"
    uri = file.as_uri()
    messages = [frame("initialize", dict(capabilities={}), "init"), frame("initialized", {})]
    wants = {}
    version = 0

    def change(source):
        nonlocal version
        version += 1
        doc = dict(uri=uri, version=version)
        if version == 1:
            params = dict(textDocument=dict(doc, languageId="gora", text=source))
            messages.append(frame("textDocument/didOpen", params))
        else:
            params = dict(textDocument=doc, contentChanges=[dict(text=source)])
            messages.append(frame("textDocument/didChange", params))

    def ask(mode, pos, wanted, **kwargs):
        key = len(wants) + 1
        wants[key] = (version, mode, wanted)
        params = dict(textDocument=dict(uri=uri), position=pos, **kwargs)
        messages.append(frame("textDocument/" + mode, params, key))

    for src, detail in CASES:
        raw, places = marked(src)
        change(raw)
        start, last = places[0][1]["start"], places[-1][1]["start"]
        refs = [dict(uri=uri, range=r) for _, r in places]
        for pos in [start, last]:
            ask("definition", pos, refs[0])
            ask("references", pos, refs, context=dict(includeDeclaration=True))
        ask("references", last, refs[1:], context=dict(includeDeclaration=False))
        ask("hover", last, dict(range=places[-1][1], contents=dict(kind="plaintext", value=detail)))
        ask("documentHighlight", last, [dict(kind=k, range=r) for k, r in places])
        edits = [dict(range=r, newText="newLocal") for _, r in places]
        ask("rename", last, dict(changes={uri: edits}), newName="newLocal")
    raw, places = marked("main()=>{let used=0 loop @i,x in [used]{let y=|i+x}}")
    change(raw)
    for target in ("used", "y", "x", "i", "len", "loop", "main", "", "1x", "x y", "a.b", "else"):
        ask("rename", places[-1][1]["start"], "reject", newName=target)
    raw, places = marked("main()=>{loop @i,i in []{}}")
    change(raw)
    ask("rename", places[0][1]["start"], "reject", newName="fresh")
    # A broken edit must invalidate the previous valid version.
    raw, places = marked("main()=>{loop @i,x in [1]{print(|i")
    change(raw)
    ask("references", places[-1][1]["start"], None, context=dict(includeDeclaration=True))
    prefix = 'import m "std/dict" main()=>{let v=m.get_or(m.new(),"键😀",'
    change(prefix + 'none)}')
    ask("signatureHelp", point(prefix), expected("std/dict.get_or(dict, key, fallback)", 2))
    for kind, value in [("int", "1"), ("float", "1.0"), ("string", '""'), ("bool", "true")]:
        prefix = 'import j "std/json" main()=>{let r=j.get_' + kind + '_or(none,"键😀",'
        change(prefix + value + ")}")
        label = f"std/json.get_{kind}_or(object, key, fallback): result[{kind}, string]"
        ask("signatureHelp", point(prefix), expected(label, 2))
    messages.extend([frame("shutdown", {}, "stop"), frame("exit", {})])
    run = subprocess.run([exe, "lsp", "--stdio"], input=b"".join(messages), capture_output=True,
                         timeout=90, cwd=work, env=dict(env, PATH=""))
    if run.returncode or run.stderr:
        raise AssertionError((run.returncode, run.stderr[:500], run.stdout[-400:]))
    data = run.stdout
    replies = {}
    while data:
        head, data = data.split(b"\r\n\r\n", 1)
        size = int(head.removeprefix(b"Content-Length: "))
        msg, data = json.loads(data[:size]), data[size:]
        if msg.get("method") == "textDocument/publishDiagnostics":
            continue
        key = msg["id"]
        if key in replies:
            raise AssertionError(f"duplicate response {key}")
        replies[key] = msg
    caps = replies.pop("init")["result"]["capabilities"]
    for name in ["referencesProvider", "renameProvider", "documentHighlightProvider", "definitionProvider"]:
        if caps[name] is not True:
            raise AssertionError(name)
    if replies.pop("stop")["result"] is not None or replies.keys() != wants.keys():
        raise AssertionError("missing local binding response")
    for key, (version, mode, want) in wants.items():
        got = replies[key]
        if want == "reject":
            if got.get("error", {}).get("code") != -32602:
                raise AssertionError((key, version, mode, got))
        elif "result" not in got or got["result"] != want:
            raise AssertionError((key, version, mode, want, got))
    if file.exists():
        raise AssertionError("language service wrote an unsaved file")
    print(f"Verified {len(wants)} lexical navigation, reference, highlight, rename and default requests", flush=True)
    return len(wants)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check_locals(Path(sys.argv[1]).resolve(), Path(tmp).resolve() / "locals", os.environ)
