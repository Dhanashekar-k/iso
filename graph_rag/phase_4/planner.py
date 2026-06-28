#!/usr/bin/env python3
"""Phase 4 - planner node.

Decomposes the user query into atomic sub-questions and resolves the charging
mode + a common-vs-rare split. The sub-questions become the *coverage contract*:
the evaluator later checks each one off, and the loop terminates when all are
covered (or the round cap trips).

Keeping decomposition here (not in expansion) is deliberate: it means Phase 4
expands one focused sub-question at a time instead of one vague mega-query.
"""
from __future__ import annotations

from typing import Any, Optional

_SYSTEM = """You are a planning module for a retrieval system over the ISO 15118-20 \
EV-charging protocol specification. Given a user question, you:
1. Decompose it into 2-5 atomic sub-questions, each answerable by a small set of \
requirements/messages. Each sub-question must be self-contained.
2. Identify the charging mode in scope: one of AC, DC, WPT, ACDP, or COMMON \
(use COMMON if the question is not mode-specific).
3. Split sub-questions into "core" (directly asked) vs "supporting" (dependencies \
/ preconditions that must also hold for a complete answer).

Return JSON:
{"mode": "<MODE>",
 "sub_questions": [{"id": "sq1", "text": "...", "kind": "core|supporting"}],
 "notes": "<one line on the decomposition>"}"""


def plan(query: str, client, *, mode_hint: Optional[str] = None) -> dict[str, Any]:
    user = f"USER QUESTION:\n{query}"
    if mode_hint:
        user += f"\n\nMODE HINT (use unless clearly wrong): {mode_hint}"
    out = client.chat_json(_SYSTEM, user, max_tokens=900)
    # normalize
    sqs = out.get("sub_questions") or []
    norm = []
    for i, sq in enumerate(sqs):
        if isinstance(sq, str):
            sq = {"id": f"sq{i+1}", "text": sq, "kind": "core"}
        sq.setdefault("id", f"sq{i+1}")
        sq.setdefault("kind", "core")
        norm.append(sq)
    if not norm:  # fallback: treat the whole query as one sub-question
        norm = [{"id": "sq1", "text": query, "kind": "core"}]
    return {"mode": (out.get("mode") or mode_hint or "COMMON").upper(),
            "sub_questions": norm, "notes": out.get("notes", "")}
