"""Expected output of the command-line examples."""

import subprocess


def cli_cases(cli, root, work, env):
    text = "// 中😀\nabc"
    (work / "input.txt").write_bytes(text.encode())
    scanner = root / "examples/gorafmt/lexer.gr"
    cases = {
        "copy": (["input.txt", "copy.txt"], f"copied {len(text)} code points\n"),
        "gorafmt-tokens": (["--restore", scanner], scanner.read_bytes().decode()),
        "positions": (["input.txt"], "word abc 11 14 2 1\n"),
        "positions-main": (["input.txt"], "word abc 11 14 2 1\n"),
        "fields": ([], "你好 2 false\nGora 4 false\n"),
        "diagnostics": ([], "abc 11 14\nempty 缺少单词 11 11\n"),
        "modules": ([], "42\n"),
        "words": ([], "中😀 7\nempty 0\n"),
        "tree": ([], "Token text span\n"),
        "dict": ([], "2 4 Token,Span\ntrue false true\n"),
    }
    if cases.keys() != cli.keys():
        raise SystemExit(f"update bootstrap cases for {cases.keys() ^ cli.keys()}")
    for name, (args, expected) in cases.items():
        result = subprocess.run([cli[name], *args], cwd=work, env=env,
                                capture_output=True, timeout=30)
        if (result.returncode, result.stdout, result.stderr) != (0, expected.encode(), b""):
            raise SystemExit(f"{name} output mismatch: {result}")
    if (work / "copy.txt").read_bytes() != text.encode():
        raise SystemExit("file copy mismatch")
