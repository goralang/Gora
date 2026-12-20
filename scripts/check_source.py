"""Verify byte-preserving output and Unicode positions from the built source example."""

from pathlib import Path
import subprocess
import tempfile


def check_source(executable):
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        path = root / "input.txt"

        def check(args, code, output=b"", error=b""):
            result = subprocess.run([executable, *args], cwd=root, capture_output=True, timeout=30)
            if (result.returncode, result.stdout, result.stderr) != (code, output, error):
                raise SystemExit(f"source {args}: exit {result.returncode}, "
                                 f"stdout {result.stdout[:100]!r}, stderr {result.stderr[:100]!r}")

        for text in ("", "中😀\r\nx", "\tA\u0301\r\n\n", "a\0b\r", "a" * 4095 + "😀x"):
            data = text.encode()
            path.write_bytes(data)
            check([path.name], 0, data)
            lines = []
            offset, line, column = 0, 1, 1
            for ch in text:
                end = offset + len(ch.encode())
                lines.append(f"char {offset} {end} {line} {column}\n")
                offset = end
                if ch == "\n":
                    line, column = line + 1, 1
                else:
                    column += 1
            lines.append(f"eof {offset} {offset} {line} {column}\n")
            check(["--spans", path.name], 0, "".join(lines).encode())
            if path.read_bytes() != data:
                raise SystemExit("source modified its input")

        # Exceed the old split-to-array size and the request iteration limit.
        data = b"x" * (1 << 20) + b"\n"
        path.write_bytes(data)
        check([path.name], 0, data)
        check([], 2, error=b"usage: source [--spans] INPUT\n")
        check(["--spans"], 2, error=b"usage: source [--spans] INPUT\n")
        check(["missing"], 1, error=b"expected a regular file\n")
        path.write_bytes(b"valid prefix\xff")
        check([path.name], 1, error=b"invalid UTF-8\n")
        with path.open("wb") as stream:
            stream.truncate((16 << 20) + 1)
        check([path.name], 1, error=b"file too large\n")
