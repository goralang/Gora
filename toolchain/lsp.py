"""Optional stdio adapter. Parsing, validation and formatting stay in gorac."""
import bisect
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import unquote, urlsplit

MAX_MESSAGE = 16 << 20
CAPABILITIES = dict(positionEncoding="utf-16", textDocumentSync=dict(openClose=True, change=1, save=True),
                    documentFormattingProvider=True, hoverProvider=True, definitionProvider=True,
                    documentSymbolProvider=True, referencesProvider=True, renameProvider=True,
                    completionProvider=dict(triggerCharacters=["."]))
KEYWORDS = "import pub type let if else loop in ret true false none app GET POST view static go cors html null".split()
API = {
    "": "args() exit(code) print(values...) len(value) byte_len(s) push(array,value) join(array,sep) "
        "split(s,sep) contains(s,part) starts_with(s,prefix) ends_with(s,suffix) replace(s,old,new) "
        "lower(s) upper(s) trim(s) is_alpha(s) is_digit(s) read_file(path) write_file(path,s) "
        "ok(value) err(reason) chan() close(channel)",
    "std/data": "encode(value) kind(value) decode_string(raw) render_html(template,data)",
    "std/num": "parse_int(s) format_int(n)",
    "std/io": "write_stdout(s) write_stderr(s)",
    "std/dict": "new() has(dict,key) keys(dict)",
    "std/text": "byte_len(s) byte_slice(s,start,end) rune_count(s) split(s,sep)",
    "std/fs": "read_lines(path) write_lines(path,lines) read_local(root,path) read_tree(root,dir,excluded)",
}
SIGNATURES = {mod: {s.split("(")[0]: s for s in funcs.split()} for mod, funcs in API.items()}


def send(**msg):
    payload = json.dumps(dict(jsonrpc="2.0", **msg), ensure_ascii=False).encode()
    sys.stdout.buffer.write(f"Content-Length: {len(payload)}\r\n\r\n".encode() + payload)
    sys.stdout.buffer.flush()


def receive(stream):
    size = None
    for _ in range(32):
        header = stream.readline(8192)
        if not header:
            raise EOFError
        if header == b"\r\n":
            if size is None or not 0 <= size <= MAX_MESSAGE:
                raise ValueError("bad frame size")
            body = stream.read(size)
            if len(body) != size:
                raise EOFError
            return body
        key, value = header.split(b":", 1)
        if key.lower() == b"content-length":
            if size is not None:
                raise ValueError("duplicate length")
            size = int(value)
    raise ValueError("too many headers")


def local(uri):
    u = urlsplit(uri)
    if u.scheme != "file" or u.netloc not in ("", "localhost") or u.query or u.fragment:
        raise ValueError("expected a local file URI")
    name = unquote(u.path, errors="strict")
    if os.name == "nt":
        name = re.sub(r"^/([A-Za-z]:/)", r"\1", name)
    p = Path(name)
    if not p.is_absolute() or ".." in p.parts or p.suffix != ".gr" or name.startswith(("//", "\\")):
        raise ValueError("expected an absolute .gr file")
    return p


def units(s):
    return len(s.encode("utf-16-le")) // 2


def pos(line, col):
    return dict(line=line, character=col)


def span(start, end):
    return dict(start=start, end=end)


class Document:
    def __init__(self, path, text, uri=None, version=None):
        self.path, self.text = path, text
        self.uri, self.version = uri or path.as_uri(), version
        self.lines = text.split("\n")
        self.tokens, self.offsets, self.symbols, self.imports = [], {}, {}, {}
        self.calls, self.locals = {}, []
        self.library = self.valid = False

    def position(self, row, col):
        return pos(row, units(self.lines[row][:col]))

    def token_range(self, i):
        t = self.tokens[i]
        s = t["span"]
        start = self.position(s["line"] - 1, s["column"] - 1)
        return span(start, pos(start["line"], start["character"] + units(t["text"])))

    def cursor(self, point):
        row, col = point["line"], point["character"]
        if row < 0 or row >= len(self.lines) or col < 0:
            raise ValueError("position outside document")
        prefix = self.lines[row].encode("utf-16-le")[:2 * col].decode("utf-16-le")
        offset = self.starts[row] + len(prefix.encode())
        i = bisect.bisect_right(self.bytes, offset) - 1
        if i >= 0 and self.tokens[i]["kind"] != "word" and i and self.tokens[i-1]["span"]["end"] == offset:
            i -= 1
        return i, offset

    def index(self, tokens, nodes, library):
        self.valid, self.library = bool(nodes), library
        self.tokens = tokens
        self.words = [t["text"] for t in tokens]
        self.bytes = [t["span"]["start"] for t in tokens]
        self.starts = [0]
        for line in self.lines:
            self.starts.append(self.starts[-1] + len(line.encode()) + 1)
        self.offsets = {b: i for i, b in enumerate(self.bytes)}
        # Keep import completion usable while a trailing dot breaks parsing.
        for i, w in enumerate(self.words):
            if w != "import" or i + 2 >= len(tokens) or tokens[i+2]["kind"] != "string":
                continue
            self.imports[self.words[i+1]] = json.loads(self.words[i+2])
        props = [dict(zip(n["properties"][::2], n["properties"][1::2])) for n in nodes]
        routes = iter(i for i, word in enumerate(self.words) if word in ("GET", "POST")
                      and i+1 < len(tokens) and tokens[i+1]["kind"] == "string")
        for k, node in enumerate(nodes):
            a, kind = props[k], node["kind"]
            off = a.get("Offset")
            if kind == "Route":
                i = next(routes, None)
                if i is not None:
                    self.symbols[a["Pattern"]] = (i, 6, a["Pattern"], False)
            elif kind in ("Function", "Type", "Import"):
                name = a.get("Name") or a["Alias"]
                i = self.offsets[off]
                if kind == "Import":
                    detail = "import " + name + " " + a["Path"]
                elif kind == "Function":
                    end = self.words.index("=>", i)
                    detail = self.text.encode()[off:self.bytes[end]].decode().strip()
                    for j in range(i+2, self.words.index(")", i)):
                        if tokens[j]["kind"] == "word":
                            self.locals.append((j, self.function_end(nodes, props, k), "parameter"))
                else:
                    detail = "type " + name
                self.symbols[name] = (i, {"Function": 12, "Type": 23, "Import": 2}[kind],
                                      detail, a.get("Public", False))
            elif kind == "Statement" and a["Declare"] and a["Name"]:
                end = props[node["parent"]].get("End", 0)
                if end:
                    self.locals.append((self.offsets[off], end, "let"))
            elif kind == "Expr" and off in self.offsets:
                i = self.offsets[off]
                if self.words[i+1:i+2] == ["("]:
                    self.calls[i] = a["Qualifier"]

    def function_end(self, nodes, props, k):
        n = nodes[k]
        for j in range(n["first"], n["first"] + n["count"]):
            if props[j].get("End"):
                return props[j]["End"]
        # Expression bodies have no closing brace.
        if k+1 < len(nodes) and nodes[k+1]["parent"] == 0:
            if "Offset" in props[k+1]:
                return props[k+1]["Offset"]
            if nodes[k+1]["edge"] == "Port" and "app" in self.words:
                return self.bytes[self.words.index("app")]
        return self.bytes[-1]

    def visible(self, offset):
        return {self.words[j]: (j, 13, f"{label} {self.words[j]}", False)
                for j, end, label in self.locals if self.bytes[j] <= offset < end}


class Server:
    def __init__(self, compiler, lang, mode):
        self.compiler, self.lang, self.mode = compiler, lang, mode
        self.open, self.docs, self.published = {}, {}, set()

    def run(self, *args):
        return subprocess.run([self.compiler, self.lang, *args], capture_output=True,
                              stdin=subprocess.DEVNULL, timeout=20)

    def index(self, doc):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "input.gr"
            file.write_bytes(doc.text.encode())
            result = self.run("_index", file)
            doc.index(*(json.loads(result.stdout) if not result.returncode else ([], [], False)))

    def module(self, doc, alias):
        name = doc.imports.get(alias)
        if not name:
            return None
        if name in SIGNATURES:
            return name
        if not name.endswith(".gr") or any(c in name for c in ":\\\0") or name.startswith("/"):
            return None
        p = Path(os.path.abspath(doc.path.parent / name))
        if p not in self.docs and len(self.docs) < len(self.open) + 128:
            roots = [q.parent for q in self.open if doc.path.is_relative_to(q.parent)]
            if not any(p.is_relative_to(root) and p.resolve().is_relative_to(root.resolve()) for root in roots):
                return None
            try:
                if not p.is_file() or p.stat().st_size > 8 << 20:
                    return None
                dep = Document(p, p.read_bytes().decode())
                self.index(dep)
                self.docs[p] = dep
            except (OSError, UnicodeError):
                return None
        return self.docs.get(p)

    def check(self, doc):
        with tempfile.TemporaryDirectory() as tmp:
            for p, buf in self.open.items():
                if p.is_relative_to(doc.path.parent):
                    target = Path(tmp) / p.relative_to(doc.path.parent)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(buf.text.encode())
            mode = "library" if doc.library else "entry"
            result = self.run("_check", doc.path.as_posix(), Path(tmp).as_posix() + "/", self.mode, mode)
        msg = result.stderr.decode(errors="replace").strip()
        if not msg and not result.returncode:
            return None
        match = re.fullmatch(r"\[([EW]\d+)\] ([^\n]+?):(\d+):(\d+) \[\d+\] (.*)", msg, re.S)
        if match:
            code, path, row, col, detail = match.groups()
            path, row, col = Path(path), int(row)-1, int(col)-1
        else:
            path, row, col, code, detail = doc.path, 0, 0, "gorac", msg or "check failed"
        if path in self.open:
            source = self.open[path]
        else:
            try:
                if not path.is_file() or path.stat().st_size > MAX_MESSAGE:
                    raise OSError
                source = Document(path, path.read_bytes().decode())
            except (OSError, UnicodeError):
                source, row, col = doc, 0, 0
        row = max(0, min(row, len(source.lines)-1))
        where = span(source.position(row, col), source.position(row, col+1))
        return source.uri, dict(range=where, code=code, source="gorac", message=detail,
                                severity=2 if code.startswith("W") else 1)

    def refresh(self):
        self.docs = self.open.copy()
        issues = {doc.uri: [] for doc in self.open.values()}
        versions = {doc.uri: doc.version for doc in self.open.values()}
        # A library may import ../ within its entry's tree. Checking it again
        # as a root would incorrectly report E077 and duplicate diagnostics.
        imported = {Path(os.path.abspath(d.path.parent / name))
                    for d in self.open.values() for name in d.imports.values()
                    if name.endswith(".gr") and not Path(name).is_absolute()}
        for doc in self.open.values():
            if doc.library and doc.path in imported and any(not d.library for d in self.open.values()):
                continue
            problem = self.check(doc)
            if problem:
                uri, diagnostic = problem
                if diagnostic not in issues.setdefault(uri, []):
                    issues[uri].append(diagnostic)
        for uri in sorted(self.published | issues.keys()):
            params = dict(uri=uri, diagnostics=issues.get(uri, []))
            if uri in versions:
                params["version"] = versions[uri]
            send(method="textDocument/publishDiagnostics", params=params)
        self.published = set(issues)

    def resolve(self, doc, i):
        if i < 0 or i >= len(doc.words) or doc.tokens[i]["kind"] != "word":
            return None
        name = doc.words[i]
        target = doc
        if i >= 2 and doc.words[i-1] == ".":
            target = self.module(doc, doc.words[i-2])
            if isinstance(target, str):
                sig = SIGNATURES[target].get(name)
                return (None, (0, 12, target + "." + sig, True)) if sig else None
            if not target or not target.symbols.get(name, (None,))[-1]:
                return None
        elif i not in doc.calls:
            entry = doc.visible(doc.bytes[i]).get(name)
            if entry:
                return doc, entry
        if name in target.symbols:
            return target, target.symbols[name]
        sig = SIGNATURES[""].get(name)
        return (None, (0, 12, sig, True)) if sig else None

    def complete(self, doc, i, offset):
        if i >= 0 and (offset == doc.bytes[i] or (doc.tokens[i]["kind"] == "word" and offset <= doc.tokens[i]["span"]["end"])):
            i -= 1
        if i >= 1 and doc.words[i] == ".":
            mod = self.module(doc, doc.words[i-1])
            if isinstance(mod, str):
                return [dict(label=n, kind=3, detail=s) for n, s in SIGNATURES[mod].items()]
            entries = {n: e for n, e in mod.symbols.items() if e[3]} if mod else {}
            items = {}
        else:
            entries = doc.symbols | doc.visible(offset)
            items = {k: dict(label=k, kind=14) for k in KEYWORDS}
            items.update({k: dict(label=k, kind=3, detail=v) for k, v in SIGNATURES[""].items()})
        for name, (_, kind, detail, _) in entries.items():
            if kind == 6:
                continue
            items[name] = dict(label=name, kind={12: 3, 23: 22, 2: 9, 13: 6}[kind], detail=detail)
        return list(items.values())

    def request(self, method, params):
        info = params["textDocument"]
        path = local(info["uri"])
        if method in ("didOpen", "didChange"):
            version = info["version"]
            if method == "didChange" and version <= self.open[path].version:
                return
            text = info["text"] if method == "didOpen" else params["contentChanges"][-1]["text"]
            doc = Document(path, text, info["uri"], version)
            self.index(doc)
            self.open[path] = doc
            return self.refresh()
        if method in ("didClose", "didSave"):
            if method == "didClose":
                self.open.pop(path, None)
            return self.refresh()
        doc = self.open[path]
        if method == "formatting":
            with tempfile.TemporaryDirectory() as tmp:
                file = Path(tmp) / "input.gr"
                file.write_bytes(doc.text.encode())
                result = self.run("fmt", file)
            if result.returncode or result.stdout == doc.text.encode():
                return []
            end = pos(len(doc.lines)-1, units(doc.lines[-1]))
            return [dict(range=span(pos(0, 0), end), newText=result.stdout.decode())]
        if method == "documentSymbol":
            return [dict(name=name, kind=k, location=dict(uri=doc.uri, range=doc.token_range(i)))
                    for name, (i, k, _, _) in doc.symbols.items()]
        i, offset = doc.cursor(params["position"])
        if method == "completion":
            return self.complete(doc, i, offset)
        resolved = self.resolve(doc, i)
        if not resolved or offset > doc.tokens[i]["span"]["end"]:
            return None
        owner, (j, kind, detail, public) = resolved
        if method == "hover":
            return dict(contents=dict(kind="plaintext", value=detail), range=doc.token_range(i))
        if owner is None:
            return None
        location = dict(uri=owner.uri, range=owner.token_range(j))
        if method == "definition":
            return location
        if kind != 12:
            return None
        name = owner.words[j]
        if method == "references":
            refs = [location] if params["context"]["includeDeclaration"] else []
            for other in list(self.docs.values()):
                refs.extend(dict(uri=other.uri, range=other.token_range(k)) for k in other.calls
                            if other.words[k] == name and self.resolve(other, k) == resolved)
            return refs
        new = params["newName"]
        if (public or name == "main" or not owner.valid or new in owner.words or new in KEYWORDS
                or new in SIGNATURES[""] or not re.fullmatch("[a-zA-Z_][a-zA-Z_0-9]*", new)):
            raise ValueError("rename requires a private function and a fresh identifier")
        edits = [dict(range=owner.token_range(k), newText=new) for k in [j, *owner.calls]
                 if owner.words[k] == name and self.resolve(owner, k) == resolved]
        return dict(changes={owner.uri: edits})


METHODS = {"textDocument/" + s for s in ("didOpen", "didChange", "didSave", "didClose", "completion",
                                         "documentSymbol", "hover", "definition", "references", "rename", "formatting")}


def main(server):
    state = "new"
    while True:
        try:
            frame = receive(sys.stdin.buffer)
        except (EOFError, ValueError):
            return 0 if state == "shutdown" else 1
        try:
            msg = json.loads(frame.decode())
        except (ValueError, RecursionError):
            send(id=None, error=dict(code=-32700, message="Parse error"))
            continue
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
            send(id=None, error=dict(code=-32600, message="Invalid request"))
            continue
        method, ident = msg["method"], msg.get("id")
        reply = "id" in msg
        if method == "exit":
            return int(state != "shutdown")
        error = None
        if method == "initialize" and state == "new" and reply:
            result = dict(capabilities=CAPABILITIES, serverInfo=dict(name="gorac"))
            state = "ready"
        elif state == "new":
            error = dict(code=-32002, message="Server not initialized")
        elif state == "shutdown" or method == "initialize":
            error = dict(code=-32600, message="Invalid lifecycle")
        elif method == "shutdown" and reply:
            state, result = "shutdown", None
        elif method not in METHODS:
            error = dict(code=-32601, message="Method not found")
        else:
            try:
                result = server.request(method.split("/")[1], msg["params"])
            except (ValueError, IndexError, KeyError, TypeError, AttributeError, OverflowError):
                error = dict(code=-32602, message="Invalid parameters or unsupported edit")
            except (OSError, subprocess.SubprocessError, RecursionError):
                error = dict(code=-32603, message="Compiler or snapshot unavailable")
        if reply:
            send(id=ident, **({"error": error} if error else {"result": result}))
        elif error and method in METHODS:
            send(method="window/logMessage", params=dict(type=1, message=error["message"]))


if __name__ == "__main__":
    sys.exit(main(Server(*sys.argv[1:])))
