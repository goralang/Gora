"""Exercise the same symbols binary checks in the source and archive tests."""

from pathlib import Path
import subprocess
import tempfile


def check_symbols(executable, model):
    expected = b"Span start end line column\nToken text span\nDiagnostic code text span\n"
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        dest = root / "index.txt"

        def check(source, code, message):
            result = subprocess.run(
                [executable, source, dest.name], cwd=root, capture_output=True, timeout=15,
            )
            if result.returncode != code or result.stdout != message or result.stderr:
                raise SystemExit(f"symbols failed on {source}: {result}")
            if dest.read_bytes() != expected or list(root.glob(".gora-*")):
                raise SystemExit(f"incorrect index or temporary file after processing {source}")

        check(model, 0, b"")
        lines = model.read_bytes().splitlines()
        (root / "duplicate.gr").write_bytes(b"\n".join([*lines, lines[0]]))
        check("duplicate.gr", 1, b"duplicate type Span 4 10\n")
