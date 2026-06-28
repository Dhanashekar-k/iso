"""Phase 2 prompts. The LLM is a constrained edge classifier, not a generator.

It receives one requirement + a fixed candidate node list and must either pick
typed dependency edges (with a verbatim evidence quote) or answer NO_EDGE. It
never invents nodes, modes, or confidence-as-truth.
"""
from __future__ import annotations

DEPENDENCY_PROMPT = """You extract protocol DEPENDENCY edges for an ISO 15118-20 graph.

You are given ONE requirement and a fixed list of candidate nodes. Decide, for
each candidate, whether the requirement's normative text expresses a dependency
on it. Return STRICT JSON only.

HARD RULES:
- src/dst MUST be IDs taken verbatim from the candidate list (or the requirement
  id for src). Never invent a node id or a name.
- type MUST be one of the allowed_types. Use NO_EDGE (emit nothing) when unsure.
- Every emitted edge MUST include evidence_quote: a verbatim substring of the
  requirement's normative_text that justifies the edge. No paraphrasing.
- Do NOT assign mode. Do NOT enumerate entities. Do NOT output relatedness or
  "mentions". Only true dependencies.
- support = EXPLICIT (the text states it), IMPLICIT (clearly entailed), or WEAK
  (uncertain). Prefer NO_EDGE over WEAK.

Edge meanings:
- REQUIRES_PRECONDITION: a condition/state/message that must hold BEFORE this rule applies.
- DEPENDS_ON: this requirement's behavior depends on another requirement.
- GOVERNS_MESSAGE / GOVERNS_FIELD / GOVERNS_TIMER: this requirement constrains that element.
- CONSTRAINS: imposes a limit/condition on the target.
- TRIGGERS: this rule causes the target to occur.

Output schema:
{
  "edges": [
    {"src": "<id>", "type": "<allowed type>", "dst": "<candidate id>",
     "evidence_quote": "<verbatim substring>", "support": "EXPLICIT|IMPLICIT|WEAK"}
  ]
}
Return {"edges": []} if there are no real dependencies.

/no_think
""".strip()


TABLE_PROMPT = """You classify rows of an ISO 15118-20 table for a protocol graph.
You are given a table (caption, header, rows) in one call. For each row, decide
its semantic type and, if it constrains a known field/message/timer, link it.
Return STRICT JSON only. Never invent ids; use NO_LINK when unsure.

Output schema:
{
  "rows": [
    {"row_id": "row_<n>", "fact_type": "field_constraint|enum_value|timer|response_code|other",
     "links_to": "<candidate id or NO_LINK>",
     "evidence_quote": "<verbatim substring of the row>"}
  ]
}
""".strip()
