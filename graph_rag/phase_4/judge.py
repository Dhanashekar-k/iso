#!/usr/bin/env python3
"""Phase 4 - LLM edge-judge (frontier pruning).

Used ONLY when the expansion frontier is larger than the budget. Typed dependency
edges (DEPENDS_ON, REQUIRES_PRECONDITION, GOVERNS_*) are followed deterministically
and are NOT submitted to the judge - those are exactly the non-obvious long-range
dependencies we must not let an LLM prune on surface relevance. The judge only
adjudicates the *ambiguous* frontier (e.g. reference edges, or when too many
candidates of equal type compete for the budget).

This keeps the LLM in an advisory role at the margin, not in control of recall.
"""
from __future__ import annotations

from typing import Any

_SYSTEM = """You decide which candidate nodes are worth expanding next in a graph \
search over the ISO 15118-20 spec, given a sub-question. You are pruning an \
already-large frontier down to the most promising nodes. Prefer nodes that add \
governing requirements, preconditions, or protocol messages relevant to the \
sub-question. Drop nodes that are clearly off-topic scaffolding.

Return JSON: {"keep": ["node_id", ...], "reason": "<one line>"}"""


def choose_frontier(sub_question: str, candidates: list[dict[str, Any]], client, *,
                    keep_n: int = 20) -> dict[str, Any]:
    """candidates: [{node_id, node_type, via, text_preview}]. Returns kept ids."""
    if len(candidates) <= keep_n:
        return {"keep": [c["node_id"] for c in candidates], "reason": "under budget; kept all"}
    lines = [f"- {c['node_id']} [{c.get('node_type')}] via {c.get('via')}: "
             f"{(c.get('text_preview') or '')[:120]}" for c in candidates]
    user = (f"SUB-QUESTION:\n{sub_question}\n\n"
            f"FRONTIER CANDIDATES ({len(candidates)}); keep at most {keep_n}:\n"
            + "\n".join(lines))
    out = client.chat_json(_SYSTEM, user, max_tokens=700)
    keep = [k for k in (out.get("keep") or []) if k in {c["node_id"] for c in candidates}]
    if not keep:  # never return empty; fall back to first keep_n
        keep = [c["node_id"] for c in candidates[:keep_n]]
    return {"keep": keep[:keep_n], "reason": out.get("reason", "")}
