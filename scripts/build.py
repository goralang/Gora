"""Build the local Gora SDK with the pinned LLVM seed. No network or GitHub access."""

from pathlib import Path
import os
import subprocess
import sys
import tempfile

from standalone import ROOT, SUFFIX, checkout, stage, target


def main():
    version, revision = checkout()
    dest = ROOT / "dist/sdk"
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        root = Path(tmp)
        stage(root, target(), version, revision)
        subprocess.run([sys.executable, "-I", ROOT / "toolchain/bootstrap.py", "--root", root,
                        "--evidence", dest.parent / "build-evidence"], cwd=root, check=True)
        for file in (root / "internal/llvm").iterdir():
            path = dest / file.relative_to(root)
            path.parent.mkdir(parents=True, exist_ok=True)
            os.replace(file, path)
        exe = "gorac" + SUFFIX
        os.replace(root / exe, dest / exe)
        (dest / "internal/llvm/lsp.py").unlink(missing_ok=True)
        print(dest / exe)


if __name__ == "__main__":
    main()
