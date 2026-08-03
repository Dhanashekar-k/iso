"""Address one merged module's region inside a consolidated file.

The consolidation put several former modules into one file, each introduced by a banner:

    # ============================================================================
    #  phase_2.p2core.pass1_build
    # ============================================================================

Most source-scanning tests got STRICTER for free — scanning `enrichment.py` covers more
than scanning `pass2_overlay.py` did. One did not: the no-hardcoded-vocabulary gate
forbids ISO domain literals in the DETERMINISTIC Pass-1 modules, and `contracts.py` is
the file where those same vocabularies are legitimately declared. Scanning the whole file
would either fail on a correct declaration or have to be weakened.

So that gate addresses a REGION instead of a file. The property it asserts is unchanged.
"""
from __future__ import annotations

import ast
from pathlib import Path

BANNER = "#  "
RULE = "# " + "=" * 76


def module_region(path: Path, module: str) -> tuple[str, int]:
    """Return (source_text, first_line) for `module`'s region of a merged file.

    The text is padded with leading newlines so that AST line numbers still point at
    the real line in the file — a failure message that names the wrong line is worse
    than no line at all.
    """
    lines = Path(path).read_text(encoding="utf-8").split("\n")
    start = None
    for i, ln in enumerate(lines):
        if ln.rstrip() == BANNER + module and i and lines[i - 1].rstrip() == RULE:
            start = i - 1
            break
    if start is None:
        raise AssertionError(f"{path}: no merged region for {module!r}")
    end = len(lines)
    for j in range(start + 3, len(lines)):
        if lines[j].rstrip() == RULE and j + 1 < len(lines) \
                and lines[j + 1].startswith(BANNER):
            end = j
            break
    body = lines[start:end]
    return "\n" * start + "\n".join(body), start + 1


def parse_region(path: Path, module: str) -> ast.Module:
    text, _ = module_region(path, module)
    return ast.parse(text, filename=f"{path}::{module}")
