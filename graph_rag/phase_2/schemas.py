"""Phase 2 graph schema: node/edge vocabulary, modes, IDs, builders.

Single source of truth for the graph structure. Keep all schema concerns here
(per the agreed module split). The graph is built deterministic-first; the LLM
only proposes typed dependency edges between nodes that already exist.
"""
from __future__ import annotations

import re
from typing import Any, Iterable, Optional

# ---------------------------------------------------------------------------
# Modes
# ---------------------------------------------------------------------------

MODES = ["COMMON", "AC", "DC", "WPT", "ACDP"]
MODE_MARKERS = ["AC", "DC", "WPT", "ACDP"]  # COMMON is the default / shared part


def normalize_modes(modes: Iterable[str]) -> list[str]:
    """Return a clean, ordered subset of MODES. Empty -> ['COMMON']."""
    seen = {m for m in modes if m in MODES}
    if not seen:
        return ["COMMON"]
    return [m for m in MODES if m in seen]


def derive_mode_scope(modes: list[str]) -> str:
    """mode_scope is DERIVED from modes, never stored as an independent truth."""
    specific = [m for m in modes if m != "COMMON"]
    if not modes:
        return "UNKNOWN"
    if modes == ["COMMON"]:
        return "COMMON"
    if set(specific) == set(MODE_MARKERS):
        return "ALL_MODES"
    if len(specific) == 1:
        return "SINGLE_MODE"
    if len(specific) > 1:
        return "MULTI_MODE"
    return "UNKNOWN"


def mode_block(modes: Iterable[str], source: Iterable[str], conflict: bool = False) -> dict[str, Any]:
    m = normalize_modes(modes)
    return {
        "modes": m,
        "mode_scope": derive_mode_scope(m),
        "mode_source": sorted(set(source)),
        "mode_conflict": bool(conflict),
    }


def include_in_projection(x: dict[str, Any], selected_mode: str) -> bool:
    """Mechanical per-mode projection filter (Stage G)."""
    modes = x.get("modes", ["COMMON"])
    return (
        "COMMON" in modes
        or selected_mode in modes
        or x.get("mode_scope") == "ALL_MODES"
    )


# ---------------------------------------------------------------------------
# Edge-type vocabulary, grouped by traversal layer
# ---------------------------------------------------------------------------

LAYER_STRUCTURE = {"CONTAINS", "NEXT", "HAS_PARENT", "HAS_ROW"}
LAYER_REFERENCE = {"REFERENCES", "DEFINED_IN"}
LAYER_DEPENDENCY = {
    "REQUIRES_PRECONDITION", "DEPENDS_ON", "CONSTRAINS", "TRIGGERS",
    "GOVERNS_TRANSITION", "GOVERNS_MESSAGE", "GOVERNS_FIELD", "GOVERNS_TIMER",
}
LAYER_SEQUENCE = {"OUT_TRANSITION", "TO_STATE", "HAS_MESSAGE", "HAS_RESPONSE", "PART_OF_SEQUENCE"}

EDGE_LAYER: dict[str, str] = {}
for _layer, _types in [
    ("structure", LAYER_STRUCTURE), ("reference", LAYER_REFERENCE),
    ("dependency", LAYER_DEPENDENCY), ("sequence", LAYER_SEQUENCE),
]:
    for _t in _types:
        EDGE_LAYER[_t] = _layer

# Edge types the LLM is allowed to emit (GOVERNS_TRANSITION is deterministic, excluded)
LLM_EDGE_TYPES = {
    "REQUIRES_PRECONDITION", "DEPENDS_ON",
    "GOVERNS_MESSAGE", "GOVERNS_FIELD", "GOVERNS_TIMER",
    "CONSTRAINS", "TRIGGERS",
}

SUPPORT_LEVELS = {"EXPLICIT", "IMPLICIT", "WEAK"}
VALIDATION_STATUS = {"ACCEPTED", "QUARANTINED", "REJECTED"}

# Edge types that traversal expansion may follow (NOT structure/index)
TRAVERSABLE_LAYERS = {"reference", "dependency", "sequence"}


# ---------------------------------------------------------------------------
# Node-type vocabulary
# ---------------------------------------------------------------------------

NODE_TYPES = {
    "document", "section", "chunk", "table", "table_row", "figure",
    "requirement", "state", "transition", "message", "field", "timer",
    "response_code", "actor",
}


# ---------------------------------------------------------------------------
# ID helpers (scoped IDs prevent reusable-name collisions)
# ---------------------------------------------------------------------------

_SLUG_RE = re.compile(r"[^A-Za-z0-9_.:-]+")


def slug(text: str) -> str:
    s = _SLUG_RE.sub("-", str(text or "").strip())
    s = re.sub(r"-+", "-", s).strip("-")
    return s or "unnamed"


def req_id(num: str) -> str:
    return f"requirement:V2G20-{num}"


def section_node_id(clause_or_id: str) -> str:
    s = str(clause_or_id)
    return s if s.startswith("section:") else f"section:{s}"


def state_id(mode: str, label: str) -> str:
    return f"state:{mode}:{slug(label)}"


def transition_node_id(mode: str, frm: str, to: str, tid: Any) -> str:
    return f"transition:{mode}:{slug(frm)}__{slug(to)}:{tid}"


def message_id(name: str) -> str:
    # messages are globally unique by exact name
    return f"message:{slug(name)}"


def field_id(scope: str, name: str) -> str:
    # scoped: field:<message-or-table>.<field> — never raw name alone
    return f"field:{slug(scope)}.{slug(name)}"


def timer_id(name: str) -> str:
    return f"timer:{slug(name)}"


def response_code_id(name: str) -> str:
    return f"response_code:{slug(name)}"


# ---------------------------------------------------------------------------
# Builders
# ---------------------------------------------------------------------------

def make_node(node_id: str, node_type: str, *, name: str = "", source_name: str = "",
              modes: Optional[Iterable[str]] = None, mode_source: Optional[Iterable[str]] = None,
              traversable: bool = True, **extra: Any) -> dict[str, Any]:
    node = {
        "node_id": node_id,
        "node_type": node_type,
        "name": name or source_name or node_id,
        "traversable": traversable,
    }
    if source_name:
        node["source_name"] = source_name
    node.update(mode_block(modes or ["COMMON"], mode_source or []))
    node.update(extra)
    return node


def make_edge(src: str, etype: str, dst: str, *, modes: Optional[Iterable[str]] = None,
              extraction_method: str = "deterministic", **extra: Any) -> dict[str, Any]:
    m = normalize_modes(modes or ["COMMON"])
    edge = {
        "src": src,
        "type": etype,
        "dst": dst,
        "layer": EDGE_LAYER.get(etype, "other"),
        "modes": m,
        "mode_scope": derive_mode_scope(m),
        "extraction_method": extraction_method,
    }
    edge.update(extra)
    return edge


def edge_key(e: dict[str, Any]) -> str:
    return f"{e.get('src')}|{e.get('type')}|{e.get('dst')}"
