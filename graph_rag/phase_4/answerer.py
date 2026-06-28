#!/usr/bin/env python3
"""Phase 4 - answerer node.

Consumes the final (sufficient or cap-reached) evidence bundle and produces a
grounded answer with explicit citations to node_ids. Runs once at the end of the
loop. If coverage was incomplete, it must say so rather than fabricate.
"""
from __future__ import annotations

from typing import Any

_SYSTEM = """You answer a question about the ISO 15118-20 EV-charging protocol using \
ONLY the supplied evidence. Cite the node_ids you rely on. If the evidence is \
insufficient for part of the question, state exactly what is missing - do NOT \
invent requirements, numbers, or message names.

Return JSON:
{"answer": "<grounded answer>",
 "citations": ["node_id", ...],
 "coverage_gaps": "<what could not be answered from evidence, or ''>"}"""


def _evidence_block(evidence: list[dict[str, Any]], limit: int = 100) -> str:
    lines = []
    for e in evidence[:limit]:
        lines.append(f"[{e['node_id']}] ({e.get('node_type')}) "
                     f"{(e.get('text_preview') or '')[:240]}")
    return "\n".join(lines)


def answer(query: str, evidence: list[dict[str, Any]], client) -> dict[str, Any]:
    user = (f"QUESTION:\n{query}\n\nEVIDENCE:\n{_evidence_block(evidence)}")
    out = client.chat_json(_SYSTEM, user, max_tokens=1500)
    out.setdefault("answer", "")
    out.setdefault("citations", [])
    out.setdefault("coverage_gaps", "")
    return out
