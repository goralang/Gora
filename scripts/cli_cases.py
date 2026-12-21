"""Expected output of the command-line examples."""

import subprocess

from runtime_cases import expect


def cli_cases(cli, root, work, env):
    text = "// 中😀\nabc"
    (work / "input.txt").write_bytes(text.encode())
    config = work / "settings.txt"
    for raw, reason in [
        (b"", "expected port=value"), (b"port", "expected port=value"),
        (b"port=+65536", "port must be in 1..65535"), (b"port=0", "port must be in 1..65535"),
        (b"port=1.0", "invalid integer"), (b"port=9223372036854775808", "integer overflow"),
        (b"port=\xff", "invalid UTF-8"),
    ]:
        config.write_bytes(raw)
        expect(work, cli["config"], config.name, env=env, code=1, output=f"settings.txt: {reason}\n".encode())
    expect(work, cli["config"], "absent.txt", env=env, code=1, output=b"absent.txt: expected a regular file\n")
    expect(work, cli["config"], env=env, code=2, output=b"usage: config FILE\n")
    config.write_bytes(b"port = 08080\r\n")
    scanner = root / "examples/gorafmt/lexer.gr"
    cases = {
        "config": ([config.name], "port=8080\n"),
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
