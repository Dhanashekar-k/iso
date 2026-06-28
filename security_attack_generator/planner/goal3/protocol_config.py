"""
Shared protocol context loader.

All ISO-specific data (state paths, sections, attacker model) lives in
``protocol_context.json`` alongside this module.  Both the Step 1 planner
and Step 2 evidence bridge import from here — nothing is hardcoded in
Python source files.

Usage
-----
    from goal3.protocol_config import load_protocol_context

    ctx = load_protocol_context()           # loads default JSON
    ctx = load_protocol_context(my_path)    # loads custom JSON
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional


_DEFAULT_PATH = Path(__file__).parent / "protocol_context.json"


def load_protocol_context(
    path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Load and return the protocol context dict.

    Parameters
    ----------
    path : Path, optional
        Path to a custom ``protocol_context.json``.  Falls back to the
        default file shipped with this package.
    """
    p = Path(path) if path else _DEFAULT_PATH
    if not p.exists():
        raise FileNotFoundError(f"Protocol context file not found: {p}")
    with p.open("r", encoding="utf-8") as f:
        return json.load(f)


def get_mode_state_paths(
    ctx: Optional[Dict[str, Any]] = None,
) -> Dict[str, List[str]]:
    """Return ``{mode: [state, ...]}`` from the protocol context."""
    if ctx is None:
        ctx = load_protocol_context()
    return ctx.get("mode_state_paths", {})


def get_major_sections(
    ctx: Optional[Dict[str, Any]] = None,
) -> Dict[str, str]:
    """Return ``{section_number: description}``."""
    if ctx is None:
        ctx = load_protocol_context()
    return ctx.get("major_sections", {})


def get_valid_modes(
    ctx: Optional[Dict[str, Any]] = None,
) -> List[str]:
    if ctx is None:
        ctx = load_protocol_context()
    return ctx.get("valid_modes", ["AC", "DC", "WPT", "ACDP"])


def get_attacker_model(
    ctx: Optional[Dict[str, Any]] = None,
) -> Dict[str, List[str]]:
    if ctx is None:
        ctx = load_protocol_context()
    return ctx.get("attacker_model", {"allowed": [], "forbidden": []})


def build_mode_states_text(
    modes: List[str],
    ctx: Optional[Dict[str, Any]] = None,
) -> str:
    """Build a human-readable text block of mode state paths for LLM prompts."""
    paths = get_mode_state_paths(ctx)
    lines: List[str] = []
    for mode in modes:
        if mode in paths:
            lines.append(f"{mode}: {' -> '.join(paths[mode])}")
    return "\n".join(lines)
