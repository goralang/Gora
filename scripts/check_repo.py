"""Offline documentation checks and PR test selection. No Go toolchain required."""

import argparse
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit

from package import FILES
from version import target_version

ROOT = Path(__file__).resolve().parents[1]


def checks(paths):
    code = package = False
    for path in paths:
        if path.endswith(".md") or path in {"LICENSE", "NOTICE"} or path.startswith(".github/ISSUE_TEMPLATE/"):
            continue
        code = True
        if path in FILES or path.startswith((".github/workflows/", "scripts/", "toolchain/", "cmd/gorac/VERSION", "examples/")):
            package = True
    return code, package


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


def check_docs():
    for name in FILES:
        if not (ROOT / name).is_file():
            raise SystemExit(f"missing package file: {name}")
    pages = sorted([*ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.md"), *(ROOT / ".github").rglob("*.md")])
    errors = []
    for page in pages:
        for href, anchor in links(page.read_text(encoding="utf-8")):
            dest = (page.parent / href).resolve() if href else page
            if not dest.is_relative_to(ROOT) or not dest.exists():
                errors.append(f"{page.relative_to(ROOT)}: broken link {href}")
            elif anchor and dest.suffix == ".md" and anchor not in headings(dest.read_text(encoding="utf-8")):
                errors.append(f"{page.relative_to(ROOT)}: missing heading {href}#{anchor}")
    if errors:
        raise SystemExit("\n".join(errors))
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
        code, package = checks(p.decode(errors="replace") for p in names.split(b"\0") if p)
        print(f"code={str(code).lower()}")
        print(f"package={str(package).lower()}")
