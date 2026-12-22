"""Offline documentation checks and PR test selection."""

import argparse
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import unquote, urlsplit

from standalone import stage, TARGETS
from version import target_version

ROOT = Path(__file__).resolve().parents[1]


def checks(paths):
    return any(path in {"INSTALL.md", "docs/LANGUAGE.md", "docs/SYNTAX.md"} or
               not (path.endswith(".md") or path.startswith(".github/ISSUE_TEMPLATE/"))
               for path in paths)


def links(source):
    # Ignore examples and inline code such as Result[T](value).
    source = re.sub(r"^```[^\n]*\n.*?^```[ \t]*$", "", source, flags=re.M | re.S)
    source = re.sub(r"`[^`\n]*`", "", source)
    for href in re.findall(r"\]\(([^\s)]+)\)", source):
        url = urlsplit(href)
        if not url.scheme and not url.netloc and (url.path or url.fragment):
            yield unquote(url.path), unquote(url.fragment)


def headings(text):
    # Markdown headings used in this repository, including Chinese section names.
    for title in re.findall(r"^#{1,6} (.+)$", text, flags=re.M):
        yield re.sub(r"[^\w -]", "", title.lower()).strip().replace(" ", "-")


def check_links(root, pages):
    errors = []
    for page in pages:
        for href, anchor in links(page.read_text(encoding="utf-8")):
            dest = (page.parent / href).resolve() if href else page
            if not dest.is_relative_to(root) or not dest.exists():
                errors.append(f"{page.relative_to(root)}: broken link {href}")
            elif anchor and dest.suffix == ".md" and anchor not in headings(dest.read_text(encoding="utf-8")):
                errors.append(f"{page.relative_to(root)}: missing heading {href}#{anchor}")
    if errors:
        raise SystemExit("\n".join(errors))


def check_boundary(root, files):
    # Maintenance scripts may drive the black-box suite, never the shipped
    # compiler, runtime, language server, or source bootstrap.
    for name in files:
        path = root / name
        if not path.is_file() or name.startswith("scripts/"):
            continue
        if path.suffix.lower() in {".py", ".pyc", ".pyw", ".pyo", ".pyz", ".pyd", ".pyi"}:
            raise SystemExit(f"Python belongs under scripts/: {name}")
        if name.startswith(("examples/", "toolchain/", "internal/")) and path.suffix in {
                ".gr", ".sh", ".ps1", ".c", ".h", ".ll"}:
            source = path.read_bytes()
            if path.suffix == ".ll":
                source = re.sub(rb"(?m)^;.*$", b"", source)
            if re.search(rb"(?i)\bpython(?:w|3(?:\.\d+)?)?\b|gora_python|\.py[cw]?\b|libpython", source):
                raise SystemExit(f"unexpected Python dependency: {name}")


def check_docs():
    for host in TARGETS:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            stage(root, host, target_version(), "0" * 40)
            check_links(root, sorted(root.rglob("*.md")))
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    check_boundary(ROOT, tracked)
    sources = [ROOT / file for file in tracked if file.endswith(".gr") and (ROOT / file).is_file()]
    print(f"Gora: {len(sources)} tracked .gr files, {sum(p.stat().st_size for p in sources)} bytes", file=sys.stderr)
    for file in tracked:
        if (ROOT / file).is_file() and (file.endswith((".go", ".go.tmpl", ".hpp", ".cpp", ".cxx")) or
                                         file in {"go.mod", "go.sum", "examples/compiler/native.gr"}):
            raise SystemExit(f"retired toolchain input: {file}")
    pages = sorted([*ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.md"), *(ROOT / ".github").rglob("*.md")])
    check_links(ROOT, pages)
    print(f"Checked {len(pages)} Markdown files and package inputs for {target_version()}", file=sys.stderr)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", help="base of the PR merge diff; default to full checks")
    args = parser.parse_args()
    check_docs()
    if args.base:
        # Include deleted paths, even when a source file was renamed to documentation.
        names = subprocess.check_output(["git", "diff", "--name-only", "--no-renames", "-z",
                                         args.base, "HEAD", "--"], cwd=ROOT)
        code = checks(p.decode(errors="replace") for p in names.split(b"\0") if p)
        print(f"code={str(code).lower()}")
