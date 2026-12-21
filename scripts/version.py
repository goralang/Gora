"""Version policy shared by packaging, preflight and documentation checks."""

from pathlib import Path
import re
import subprocess

VERSION = Path(__file__).resolve().parents[1] / "cmd/gorac/VERSION"
NUMBER = r"(?:0|[1-9][0-9]*)"


def target_version():
    value = VERSION.read_text(encoding="ascii").strip()
    if not re.fullmatch(rf"v{NUMBER}\.{NUMBER}\.{NUMBER}", value):
        raise ValueError("cmd/gorac/VERSION must contain vMAJOR.MINOR.PATCH without leading zeros")
    return value


def build_version(target, revision, dirty, tag=None, rc=None):
    if tag is not None and rc is not None:
        raise ValueError("choose either a release tag or an RC")
    if tag is not None or rc is not None:
        if dirty:
            raise ValueError("release and candidate builds need a clean checkout")
        if tag is not None:
            if tag != target:
                raise ValueError(f"expected tag {target}, got {tag}")
            actual = subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"refs/tags/{tag}^{{commit}}"],
                                    capture_output=True, text=True)
            if actual.returncode or actual.stdout.strip() != revision:
                raise ValueError(f"tag {tag} is missing or does not point to HEAD")
            return target
        if not re.fullmatch(r"[1-9][0-9]*", rc):
            raise ValueError("RC number must be a positive integer without leading zeros")
        return f"{target}-rc.{rc}"
    return f"{target}-dev+g{revision[:12]}" + (".dirty" if dirty else "")
