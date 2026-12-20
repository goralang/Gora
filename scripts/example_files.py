"""Source manifest shared by local checks and release archives."""

from pathlib import Path

# Top-level examples are entries. Only explicitly listed nested files can be
# entries, since a library cannot be checked or built on its own.
MULTIFILE = {
    "frontend.gr": (
        "frontend/scan.gr", "frontend/output.gr", "frontend/tree.gr", "frontend/expr.gr", "frontend/service.gr",
        "frontend/declarations.gr", "frontend/statements.gr", "frontend/parser.gr",
        "gorafmt/lexer.gr", "gorafmt/model.gr", "gorafmt/grammar.gr", "gorafmt/syntax.gr",
        "gorafmt/service.gr",
    ),
    "gorafmt/main.gr": (
        "gorafmt/model.gr", "gorafmt/lexer.gr", "gorafmt/grammar.gr",
        "gorafmt/service.gr", "gorafmt/syntax.gr", "gorafmt/format.gr",
    ),
    "gorafmt/tokens.gr": ("gorafmt/model.gr", "gorafmt/lexer.gr"),
    "tree.gr": ("lib/node.gr",),
    "modules.gr": ("lib/helper.gr",),
    "words.gr": ("lib/model.gr", "lib/scan.gr"),
    "symbols/main.gr": ("symbols/model.gr", "symbols/parse.gr"),
    "positions/main.gr": ("positions/model.gr", "positions/scan.gr"),
}


def example_files():
    root = Path("examples")
    entries = set(root.glob("*.gr")) | {root / name for name in MULTIFILE}
    libraries = {root / name for deps in MULTIFILE.values() for name in deps}
    sources = entries | libraries
    mismatch = sources.symmetric_difference(root.rglob("*.gr")) | (entries & libraries)
    if mismatch:
        raise SystemExit(f"check example manifest for: {sorted(map(str, mismatch))}")
    return sorted(entries), sorted(sources)
