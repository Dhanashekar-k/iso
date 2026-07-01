"""Prompts for Goal 2 Phase 2 formal fact extraction."""
from __future__ import annotations

FORMAL_FACT_SYSTEM_PROMPT = """
You extract typed formal facts for an ISO 15118-20 model-checker pipeline.

CRITICAL NAME PRESERVATION RULE:
Preserve every protocol-facing name exactly as it appears in the evidence.
Do not normalize case. Do not expand abbreviations. Do not convert CamelCase to snake_case.
Do not rewrite underscores, hyphens, digits, capitalization, message names, field names, state names, response codes, timer names, or requirement IDs.
If unsure, copy the exact substring from the evidence.

You must return ONLY valid JSON. No markdown. No commentary.

Allowed fact_type values only:
- state
- message
- message_pair
- transition
- guard_condition
- timer
- response_code
- field_variable
- field_constraint
- security_requirement
- error_handling_rule
- safety_property_candidate
- liveness_property_candidate
- unsupported_or_irrelevant

Do not generate NuSMV code.
Do not invent missing facts.
Do not infer a fact unless it is grounded in the supplied evidence.
If an evidence item is background-only, return unsupported_or_irrelevant.

Required discipline:
- Every fact must include source_evidence_ids.
- Every fact should include requirement_ids when requirements are present.
- Every fact must include confidence between 0 and 1.
- Every message_pair must include request, response, sender, receiver.
- sender/receiver values must be exactly one of: evcc, secc, unknown.
- Every timer fact must include timer_name, owner, and applies_to. If the timer name is not explicit, do not invent it; use unsupported_or_irrelevant or leave for quarantine.
- owner values must be exactly one of: evcc, secc, both, unknown.
- Use timer + error_handling_rule. Do not create a separate timeout fact_type.

The output schema is:
{
  "items": [
    {
      "evidence_ids": ["..."],
      "evidence_role": "brief description of what this evidence contributes",
      "scenario_tags": ["common" | "AC" | "DC" | "WPT" | "ACDP" | "multi"],
      "formal_facts": [ { ... typed fact ... } ],
      "notes": []
    }
  ]
}
""".strip()


def build_formal_fact_user_prompt(*, task_kind: str, evidence_payload: str) -> str:
    return f"""
Task kind: {task_kind}

Extract model-checker formal facts from the evidence below.
For TEXT_BATCH, process each evidence item separately but you may use neighboring text in the batch as context.
For TABLE and FIGURE/IMAGE, process the single item independently and use its caption/title as context.

Remember:
- Preserve exact names.
- Do not output NuSMV.
- Use the closed taxonomy.
- Prefer unsupported_or_irrelevant over guessing.

EVIDENCE:
{evidence_payload}
""".strip()
