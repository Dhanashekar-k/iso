#!/usr/bin/env python3
"""Phase 4 - evaluator node (sufficiency).

This node ONLY evaluates. It does not expand, retrieve, or answer. Given the
sub-questions and the evidence collected so far, it decides per sub-question
whether the evidence is sufficient, and if not, emits a concrete follow-up query
(the gap) for the next round.

Termination is owned by the loop controller (round/budget caps); this node only
provides the signal. "Sufficient" is defined operationally: for each sub-question,
is there evidence that would let an analyst answer it without guessing?
"""
from __future__ import annotations

from typing import Any

_SYSTEM = """You evaluate whether retrieved evidence is sufficient to answer a set \
of sub-questions about the ISO 15118-20 spec. You do NOT answer the questions. For \
each sub-question, judge coverage from the evidence list only.

A sub-question is "covered" only if the evidence contains the specific \
requirements/messages/conditions needed to answer it - not merely related text. \
If a dependency or precondition is referenced but its content is missing, mark it \
uncovered and state precisely what is missing as a search query.

Return JSON:
{"per_sub_question": [
   {"id": "sq1", "covered": true/false, "missing": "<what is missing, or ''>"}],
 "sufficient": true/false,
 "next_query": "<a single focused query for the biggest gap, or ''>"}"""


def _evidence_block(evidence: list[dict[str, Any]], limit: int = 80) -> str:
    lines = []
    for e in evidence[:limit]:
        lines.append(f"- {e['node_id']} [{e.get('node_type')}]: "
                     f"{(e.get('text_preview') or '')[:160]}")
    return "\n".join(lines)


def evaluate(sub_questions: list[dict[str, Any]], evidence: list[dict[str, Any]],
             client) -> dict[str, Any]:
    sq_block = "\n".join(f"- {sq['id']} ({sq.get('kind','core')}): {sq['text']}"
                         for sq in sub_questions)
    user = (f"SUB-QUESTIONS:\n{sq_block}\n\n"
            f"EVIDENCE ({len(evidence)} nodes):\n{_evidence_block(evidence)}")
    out = client.chat_json(_SYSTEM, user, max_tokens=1100)
    out.setdefault("per_sub_question", [])
    out.setdefault("sufficient", False)
    out.setdefault("next_query", "")
    return out
