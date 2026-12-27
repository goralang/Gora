"""Paired accept/reject cases for the installed compiler."""

import os
import subprocess

from check_reports import diagnostic_parity

ISOLATED = dict(os.environ, PATH="")
MIB = 1 << 20


def diagnose(exe, work, prefix, offset, note=None):
    """Check that optional warnings never precede or change a compiler error."""
    messages = []
    expected = prefix + f"[{offset}] ".encode()
    for lang in ("en", "zh"):
        for command in (["check"], ["check", "--warn-types"], ["emit"]):
            args = [exe, "--lang=" + lang, *command, "main.gr"]
            result = subprocess.run(args, cwd=work, env=ISOLATED, capture_output=True, timeout=30)
            first = result.stderr.split(b"\n", 1)[0]
            if (result.returncode != 1 or result.stdout or not first.startswith(expected)
                    or not first[len(expected):].strip() or result.stderr.count(b"\n[E") != 0):
                raise SystemExit(f"{work.name} {args}: expected {expected!r}, "
                                 f"got {result.returncode} {result.stderr[:300]!r}")
            if note:
                where = "视图声明于" if lang == "zh" else "view declared at"
                if not result.stderr.rstrip().endswith(f"{where} {note}".encode()):
                    raise SystemExit(f"wrong declaration location: {result.stderr[:300]!r}")
            if command == ["check"]:
                messages.append(first)
                baseline = result.stderr
            elif result.stderr != baseline:
                raise SystemExit(f"{exe}: {command} differs from check for {work.name}")
        diagnostic_parity(exe, work, lang, baseline, ISOLATED)
    if messages[0] == messages[1] or not any('\u4e00' <= ch <= '\u9fff' for ch in messages[1].decode()):
        raise SystemExit(f"{exe}: missing localized diagnostic for {work.name}: {messages!r}")


def check_limits(work, exe):
    work.mkdir()
    source = work / "main.gr"
    total = 0

    def probe(label, entry, code=None, name="main.gr", note=None):
        nonlocal total
        source.write_bytes(entry.encode())
        if code:
            path = work / name
            before, after = path.read_bytes().split(b"|")
            path.write_bytes(before + after)
            lines = before.decode().split("\n")
            prefix = f"[{code}] {name}:{len(lines)}:{len(lines[-1]) + 1} ".encode()
            diagnose(exe, work, prefix, len(before), note=note)
        else:
            result = subprocess.run([exe, "check", source.name], cwd=work, env=ISOLATED,
                                    capture_output=True, timeout=90)
            if result.returncode or result.stdout or result.stderr:
                raise SystemExit(f"{label}: {exe} rejected a valid input: {result.stderr[:300]!r}")
        total += 1

    for n in (255, 256):
        error = "E018" if n == 256 else None
        mark = "|" if error else ""
        probe("parentheses", "main()=>{let a=" + "(" * n + mark + "0" + ")" * n + "}", error)
        probe("left associative", "main()=>{let a=" + mark + "1+" * n + "0}", error)
        probe("blocks", "main()=>{" + "if true{" * 255 + ("|if true{" if error else "")
              + "print(1)" + "}" * (n + 1), error)
    for n in (64, 65):
        probe("arrays", "main()=>{let a=" + "[" * 64 + ("|[" if n > 64 else "") + "0" + "]" * n + "}",
              "E018" if n > 64 else None)
    for n in (127, 128):
        probe("calls", 'f(n)=>{if n==0{ret 0}ret 1+' + ("|" if n == 128 else "") +
              'f(n-1)} app 80{GET "/"=>{ret 200 {x:f(' + str(n) + ')}}}', "E018" if n == 128 else None)

    types = "".join(f"type T{i}{{x:T{i+1}}} " for i in range(180))
    probe("deep type graph", types + "type T180{x:int} main()=>{}")
    probe("deep type cycle", types + "type T180{x:|T0} main()=>{}", "E072")
    # Thirty-two record/array pairs occupy all 64 levels. The next
    # insertion must fail while folding, even if only len is observed.
    declarations, row = "type R0{n:int} ", "R0(1)"
    for i in range(1, 33):
        declarations += f"type R{i}{{items:[R{i-1}]}} "
        row = f"R{i}([{row}])"
        if i == 31:
            probe("nested record response", declarations + 'app 80{GET "/"=>{ret 200 ' + row + "}}")
            probe("record array depth", declarations + 'app 80{GET "/"=>{ret 200 {n:len([' + row + '])}}}')
    for value in ("|[" + row + "]", "|push([]," + row + ")"):
        probe("excess record array depth", declarations + 'app 80{GET "/"=>{ret 200 {n:len(' + value + ')}}}', "E018")
    probe("excess response depth", declarations + 'app 80{GET "/"=>{ret 200 |' + row + "}}", "E018")
    for n in (63, 64):
        probe("computed array depth", 'app 80{GET "/"=>{let~ xs=[] loop k in split("' + "k" * n +
              '",""){xs=' + ("|" if n == 64 else "") + '[xs]} ret 200 {n:len(xs)}}}',
              "E018" if n == 64 else None)
        # Empty containers count as the first level. Interpreter metadata
        # must not use up the user's remaining 63 levels.
        for initial, update in [('d.new()', 'a[|"k"]=a'), ('[]', 'let~ b=[] |b[]=a a=b')]:
            probe("snapshot depth", 'import d "std/dict" app 80{GET "/"=>{let~ a=' + initial +
                  ' loop x in "' + "k" * n + '"{' + (update if n == 64 else update.replace("|", "")) +
                  '} ret 200 {n:len(a)}}}', "E018" if n == 64 else None)
    # Folding reserves a step and a slot for every input, even if the
    # first item fails conversion and the program ignores the error.
    for n in (480, 520):
        probe("bulk conversion", 'import j "std/json"\napp 80{GET "/"=>{let xs=split("' + "x" * 2048 +
              '","") loop k in "' + "k" * n + '"{\nlet r=j.' + ("|" if n == 520 else "") +
              'as_ints(xs)} ret 200 {x:1}}}', "E018" if n == 520 else None)

    # Files are generated in a private directory, never in the source checkout.
    for i in range(129):
        (work / f"m{i}.gr").write_text("pub f()=>1", encoding="ascii")
    imports = "".join(f'import a{i} "m{i}.gr"\n' for i in range(128))
    probe("128 dependencies", imports + "main()=>{}")
    probe("129 dependencies", imports + 'import extra |"m128.gr" main()=>{}', "E081")
    for i in range(31):
        (work / f"m{i}.gr").write_text(f'import m "m{i+1}.gr"', encoding="ascii")
    entry = 'import m "m0.gr" main()=>{}'
    probe("32 imports", entry)
    (work / "m31.gr").write_bytes(b'import m |"m32.gr"')
    probe("33 imports", entry, "E081", "m31.gr")

    template = work / "x.html"
    view = 'view t=>file "x.html" app 80{GET "/"=>{ret 200 {}}}'
    for code, text in [
        ("E046", "{{bad}}"), ("E061", "{{component missing}}"), ("E067", "{{if .x}}"),
        ("E068", "{{.}}"), ("E069", "{{range .x}}{{end}}"),
    ]:
        template.write_bytes(('中😀\r\n\t{{.x}}|' + text).encode())
        probe("external " + code, view, code, "x.html", "main.gr:1:14")
    template.write_bytes(b"\xff")
    probe("invalid HTML encoding", view.replace('"x.html"', '|"x.html"'), "E057")
    for n in (32, 33):
        template.write_bytes(("{{if .x}}" * 32 + ("|{{if .x}}" if n > 32 else "") + "{{end}}" * n).encode())
        probe("view blocks", view, "E067" if n > 32 else None, "x.html", "main.gr:1:14")
        chain = ''.join(f'component c{i}=>' + ("|" if i == 31 else "") +
                        '"{{component c' + str(i+1) + '}}"\n' for i in range(n-1))
        probe("components", chain + f'component c{n-1}=>"ok"\n' +
              'view t=>"{{component c0}}" app 80{GET "/"=>{ret 200 view t}}', "E066" if n > 32 else None)
    for n in (23, 24):
        probe("static string budget", 'app 80{GET "/"=>{let~ s="a" loop k in "' + "k" * n +
              '"{s=s' + ("|" if n == 24 else "") + '+s} ret 200 {n:len(s)}}}',
              "E018" if n == 24 else None)
    probe("HTML escape budget", 'view page=>"' + "{{.x}}" * 300 +
          '" app 1{GET "/"=>{ret 200 view |page,{x:"' + "&" * 12000 + '"}}}', "E018")
    (work / "assets").mkdir()
    for name, size, entry, code in [
        ("lib.gr", 8, 'import lib |"lib.gr" main()=>{}', "E081"),
        ("x.html", 16, 'view t=>file |"x.html" app 80{GET "/"=>{ret 200 view t}}', "E058"),
        ("assets/data", 16, 'app 80{static "/data"=>|"assets"}', "E050"),
    ]:
        path = work / name
        path.write_bytes(b"//" + b"a" * (size * MIB - 2))
        probe(name, entry.replace("|", ""))
        with path.open("ab") as f:
            f.write(b"x")
        probe(name, entry, code)
        path.unlink()
    for i in range(4096):
        (work / f"assets/{i}").touch()
    probe("4096 assets", 'app 80{static "/data"=>"assets"}')
    (work / "assets/extra").touch()
    probe("4097 assets", 'app 80{static "/data"=>|"assets"}', "E050")
    print(f"Verified {total} boundary and external template cases", flush=True)
    return total
