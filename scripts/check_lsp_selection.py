"""Check syntax selection, UTF-16 cursor mapping and sorting help over LSP."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from check_lsp_search import frame
from check_lsp_signatures import point


IMPORT = 'import s "std/sort"\r\n'
CALL = "s.indices_desc([7,55,5,1])"
PRINT = 'print("泵😀😀", ' + CALL + ')'
LOOP = 'loop i, pos in s.indices([7,2]){print(i,pos)}'
BODY = '{\r\n    ' + PRINT + ' // [comment ( ]\r\n    ' + LOOP + '\r\n}'
MAIN = 'main()=>' + BODY
SOURCE = IMPORT + MAIN + '\r\n'


def span(code, text):
    start = code.index(text)
    return dict(start=point(code[:start]), end=point(code[:start + len(text)]))


def layers(code, *texts):
    value = dict(range=span(code, code))
    for text in reversed(texts):
        value = dict(range=span(code, text), parent=value)
    return value


def check_selection(exe, work, env):
    work.mkdir()
    if work.drive.endswith(":"):
        work = Path(work.drive.upper() + str(work)[2:])
    path = work / "未保存 排名.gr"
    doc = dict(uri=path.as_uri())
    messages = [frame("initialize", dict(capabilities={}), "init"), frame("initialized", {})]
    wants = {}
    source = SOURCE
    version = 1
    messages.append(frame("textDocument/didOpen", dict(textDocument=dict(doc, text=source,
                          version=version, languageId="gora"))))

    def edit(code, replace=None):
        nonlocal source, version
        version += 1
        change = dict(text=code)
        if replace is not None:
            change["range"] = span(source, replace)
            source = source.replace(replace, code, 1)
        else:
            source = code
        messages.append(frame("textDocument/didChange", dict(textDocument=dict(doc, version=version),
                                                             contentChanges=[change])))

    def request(key, method, want, **args):
        messages.append(frame("textDocument/" + method, dict(textDocument=doc, **args), key))
        wants[key] = want

    def select(key, where, want):
        request(key, "selectionRange", want, positions=where)

    def at(token, delta=1):
        return point(source[:source.index(token) + delta])

    def hover(label, token, where):
        start = source.index(where)
        r = dict(start=point(source[:start]), end=point(source[:start + len(token)]))
        request("hover-" + token, "hover", dict(contents=dict(kind="plaintext", value=label), range=r),
                position=at(where))

    common = PRINT, BODY, MAIN, SOURCE.rstrip()
    number = layers(source, "55", "[7,55,5,1]", CALL, *common)
    name = layers(source, "indices_desc", CALL, *common)
    text = layers(source, '"泵😀😀"', *common)
    select("several", [at("55"), at("indices_desc"), at("😀😀"), at("55"), at("print")],
           [number, name, text, number, layers(source, "print", *common)])
    select("name-end", [at("indices_desc", len("indices_desc"))], [name])
    select("comment", [at("comment"), at("    print")], [layers(source, source.split("\r\n")[2])] * 2)
    select("empty", [], [])
    select("end", [point(source)], [
        dict(range=dict(start=point(source), end=point(source)), parent=layers(source))])
    signature = "std/sort.indices_desc(values): [int]"
    hover(signature, "indices_desc", "indices_desc")
    hover("loop pos: int", "pos", "pos)")
    hover("loop i: int", "i", "i,pos")
    labels = ["asc", "desc", "indices", "indices_desc"]
    items = [dict(label=n, kind=3, detail=f"std/sort.{n}(values)" + (": [int]" if n.startswith("indices") else ""))
             for n in labels]
    request("sort", "completion", items, position=at(".indices_desc"))
    help_item = dict(label=signature, parameters=[dict(label="values")])
    request("signature", "signatureHelp", dict(signatures=[help_item], activeParameter=0, activeSignature=0),
            position=at("([7,55"))
    # The entire request must fail even when the first position is valid.
    middle = at("😀😀")
    middle["character"] -= 1
    for i, positions in enumerate([
        None, False, {}, "x", [None], [at("55"), middle], [dict(line=-1, character=0)],
        [dict(line=2, character=-1)], [dict(line=2, character=True)], [dict(line=False, character=0)],
        [dict(line=2)], [dict(line=0, character=len(IMPORT) - 1)], [dict(line=100, character=0)],
        [point("")] * 129,
    ]):
        select(f"bad-{i}", positions, None)
    request("missing", "selectionRange", None)
    edit("923", "55")
    select("incremental", [at("923")], [layers(source, "923", "[7,923,5,1]", CALL.replace("55", "923"),
           PRINT.replace("55", "923"), BODY.replace("55", "923"), MAIN.replace("55", "923"), source.rstrip())])
    edit("main()=>{print(1+2*3)}")
    select("precedence", [at("3")], [layers(source, "3", "2*3", "1+2*3", "print(1+2*3)", "{print(1+2*3)}")])
    edit("main()=>{let k = [5,1][0] print(k)}")
    select("index", [at("5")], [layers(source, "5", "[5,1]", "[5,1][0]", "let k = [5,1][0]",
                                       "{let k = [5,1][0] print(k)}")])
    edit('app 80{GET "/p/:id"(r)=>{ret 200 {count:19}}}')
    select("route", [at("19")], [layers(source, "19", "count:19", "{count:19}", "200 {count:19}",
           "ret 200 {count:19}", "{ret 200 {count:19}}", 'GET "/p/:id"(r)=>{ret 200 {count:19}}')])
    edit("pub type T { qty: int }\npub value():T=>T(73)")
    select("library", [at("qty")], [layers(source, "qty", "qty: int", "pub type T { qty: int }")])
    edit('main()=>{\r\n    print("😀", [7,555,1]')
    select("unfinished", [at("555")], [layers(source, "555", source.split("\r\n")[1])])
    edit('main()=>{\n    print("open')
    select("bad-string", [at("open")], [layers(source, '    print("open')])
    edit("")
    select("blank", [point("")], [layers("")])
    edit("main()=>{print(" + "len([" * 65 + "42" + "])" * 65 + ")}")
    inner = ["42"]
    for _ in range(14):
        inner.extend(["[" + inner[-1] + "]", "len([" + inner[-1] + "])"])
    select("deep", [at("42")], [layers(source, *inner)])
    calls = [f'print("😀", {i})' for i in range(1000, 1512)]
    body = "{" + " ".join(calls) + "}"
    edit("main()=>" + body)
    order = [(i * 131) % len(calls) for i in range(128)]
    select("many", [at(str(i + 1000)) for i in order],
           [layers(source, str(i + 1000), calls[i], body) for i in order])
    messages.append(frame("textDocument/didClose", dict(textDocument=doc)))
    select("closed", [point("")], None)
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
    if replies.pop("init")["result"]["capabilities"].get("selectionRangeProvider") is not True:
        raise AssertionError("missing selectionRangeProvider")
    if replies.pop("stop")["result"] is not None or replies.keys() != wants.keys():
        raise AssertionError("missing selection response")
    for key, want in wants.items():
        msg = replies[key]
        if want is None:
            if msg.get("error", {}).get("code") != -32602:
                raise AssertionError((key, msg))
        elif msg.get("result") != want:
            raise AssertionError((key, str(want)[:700], str(msg)[:700]))
    if path.exists():
        raise AssertionError("selection changed the workspace")
    print(f"Verified {len(wants)} selection and sorting requests", flush=True)
    return len(wants)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check_selection(Path(sys.argv[1]).resolve(), Path(tmp).resolve() / "selection", os.environ)
