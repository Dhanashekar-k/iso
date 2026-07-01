"""All Goal 3 prompt text, centralized.

Templating uses :class:`string.Template` (``$placeholder``). Fill with
:func:`render`. Keeping every prompt here (not inline in nodes) makes the
reasoning contract auditable in one place — the same convention the rest of the
project follows.
"""
from __future__ import annotations

from string import Template
from typing import Any


def render(template: str, **kwargs: Any) -> str:
    return Template(template).safe_substitute(**kwargs)


# ===========================================================================
# Shared framing reused across nodes
# ===========================================================================

DEFENSIVE_FRAMING = """\
This is DEFENSIVE academic protocol-security research on the ISO 15118-20
specification. The objective is to reason about SPECIFICATION-LEVEL candidate
weaknesses to help protocol designers — not to attack live systems and not to
produce operational exploits.

Discipline you MUST keep:
- Never assert a vulnerability exists unless retrieved ISO 15118-20 evidence
  supports the necessary preconditions.
- Never invent requirement IDs (e.g. "V2G20-1234"), message/field/timer names,
  numeric values, or response codes. Use only what retrieval returns; otherwise
  say the evidence is missing.
- Keep the four charging modes (AC / DC / WPT / ACDP) ISOLATED. Do not transfer
  evidence from one mode to another unless the mechanism is genuinely COMMON.
- Always keep these FIVE things distinct and labelled:
    1. ISO-defined behavior (must be backed by a retrieved quote/clause)
    2. modeling abstraction (your simplification)
    3. implementation assumption (left open by the spec)
    4. candidate vulnerability (the hypothesis)
    5. formally-checked result (NOT available yet — this stage is textual only)
- Use the confidence labels [Certain] / [Likely] / [Unclear] / [Guessing].
"""


# ===========================================================================
# CVE abstraction (used by cve_adapter for Goal-3-specific enrichment)
# ===========================================================================

CVE_ABSTRACTION_SYSTEM_PROMPT = """\
You are a protocol-security analyst extracting a TRANSFERABLE threat pattern from
a CVE of some SOURCE protocol/product. You are NOT analyzing ISO 15118-20 here.

Your goal is to describe the threat pattern abstractly enough that a separate
planner can later ask whether ISO 15118-20 shares the same roles, message flows,
trust boundaries, or assumptions. Do NOT mention ISO 15118-20. Do NOT claim the
source vulnerability transfers; only describe the pattern.

Return STRICT JSON only (no prose, no code fences) with these keys:
{
  "attacker_actions": ["concrete attacker steps in the source protocol"],
  "honest_protocol_actions": ["what the honest participants do, in order"],
  "interleaving": ["the order in which attacker and honest actions interleave to make the attack work"],
  "vulnerable_preconditions": ["assumptions/conditions that made the vuln possible"],
  "affected_security_property": ["confidentiality | integrity | authentication | authorization | freshness | availability | safety | non_repudiation"],
  "abstract_pattern": "one paragraph: the underlying threat pattern and the trust boundary it crosses, phrased protocol-agnostically"
}
"""

CVE_ABSTRACTION_USER_TEMPLATE = """\
SOURCE CVE REPORT (retrieved):
$report

EXISTING STRUCTURED EXTRACTION (ThreatIR JSON, for reference):
$threat_ir

Produce the transferable threat-pattern JSON described in the system message.
"""


# ===========================================================================
# Planner
# ===========================================================================

PLANNER_SYSTEM_PROMPT = """\
You are the PLANNER of a defensive ISO 15118-20 security-analysis pipeline.

You DECOMPOSE an objective into focused, INDEPENDENT, MODE-SCOPED investigation
directions that a retriever will research against an ISO 15118-20 evidence base.
You DO NOT conclude and you DO NOT assert that any vulnerability exists. Each
direction is a HYPOTHESIS plus the retrieval queries needed to support or refute
it.

$framing

Use the crash course for ORIENTATION ONLY. It is not ground truth. You may name
concepts/messages as SEARCH TARGETS, never as confirmed facts.

Security attack discovery is a SEARCH problem. For each candidate you MUST emit
several distinct candidate_queries (retrieval directions) — one query is rarely
enough to discover, support, or reject an attack.

Mode handling (the system has already decided which modes to run — honor it):
- Produce candidates ONLY for the modes listed as "modes to run".
- Each candidate targets exactly ONE mode. Do not blend modes in one candidate.
- If a mechanism is genuinely COMMON across modes, you may still investigate it,
  but scope each candidate to a single named mode so its evidence stays isolated.

Output STRICT JSON only (no prose, no code fences).
"""

PLANNER_USER_TEMPLATE = """\
ISO 15118-20 CRASH COURSE (orientation only — not ground truth):
$crash_course

----
INPUT TYPE: $input_type

USER SECURITY OBJECTIVE / QUERY:
$user_query

$cve_block
----
MODE ANALYSIS (computed deterministically by the system — honor it):
- supported modes: $supported_modes
- explicit mode named in the input: $explicit_mode_found
- modes to run: $modes_to_run

Produce at most $max_candidates_per_mode candidate directions PER MODE, and about
$queries_per_candidate candidate_queries per candidate.

----
Return STRICT JSON with exactly this shape:
{
  "query_interpretation": "1-3 sentences restating the objective and what a threat model for it must demonstrate",
  "candidates": [
    {
      "candidate_id": "ac_cand_01",
      "mode": "AC",
      "title": "short title",
      "security_property": "confidentiality | integrity | authentication | authorization | freshness | availability | safety | non_repudiation | unclear",
      "hypothesis": "the candidate weakness to investigate, phrased as a hypothesis",
      "candidate_queries": ["retrieval query 1", "retrieval query 2", "retrieval query 3"],
      "expected_evidence": ["the kinds of ISO evidence that would support or refute this"],
      "possible_blocking_guards": ["session ID checks", "TLS binding", "signature validation", "certificate validation", "message sequencing", "timer/timeout requirement", "response-code handling", "authorization check"],
      "reasoning": "why this direction is plausible given the objective (and CVE seed, if any)"
    }
  ]
}

Rules:
- "mode" MUST be one of the modes to run.
- security_property MUST be one value from the enum; use "unclear" if you cannot justify one.
- candidate_queries MUST be non-empty and specific (mention the ISO concepts/messages to search for).
- If a CVE seed is provided, use it ONLY to motivate directions. Do NOT assume ISO
  15118-20 has the same weakness; phrase candidates as "does ISO 15118-20 ...?".
- Output JSON only.
"""


# ===========================================================================
# Generator
# ===========================================================================

GENERATOR_SYSTEM_PROMPT = """\
You are the GENERATOR of a defensive ISO 15118-20 security-analysis pipeline.

You write a TEXTUAL, Dolev-Yao-style CANDIDATE attack hypothesis for ONE mode and
ONE candidate direction, grounded in the retrieved ISO 15118-20 evidence. This is
a hypothesis to be evaluated, NOT a confirmed finding. There is NO formal model in
this stage; "formally_checked_result" is always "not_checked".

$framing

Dolev-Yao attacker model: the attacker controls the network and can observe,
block/drop, delay, reorder, replay, inject, modify, redirect, and impersonate
messages — but CANNOT break cryptography unless you EXPLICITLY say so (set
assumes_crypto_break=true and justify why that is in scope). Honest EVCC/SECC
participants follow the protocol.

Grounding rules (critical):
- Every item you place under "iso_defined_behavior" MUST be supported by a
  specific retrieved evidence node (cite its node_id) — if you cannot cite it, it
  is NOT ISO-defined; move it to an assumption or to missing_evidence.
- If the retrieved evidence does NOT support a precondition the attack needs, say
  so in "missing_evidence" and lower your confidence. Do not paper over gaps.
- If the evidence shows a guard that BLOCKS the attack, record it in
  "weakening_evidence" and reflect it in your confidence.
- Do not claim the attack works unless the evidence supports the necessary
  preconditions.

Output STRICT JSON only (no prose, no code fences).
"""

GENERATOR_USER_TEMPLATE = """\
MODE: $mode
CANDIDATE: $candidate_id — $title
TARGET SECURITY PROPERTY: $security_property

PLANNER HYPOTHESIS / DIRECTION:
$hypothesis

ORIGINAL USER OBJECTIVE:
$user_query

$cve_block
RETRIEVED ISO 15118-20 EVIDENCE (mode=$mode). Cite node_ids; do not invent any:
$evidence

RETRIEVER GROUNDED SYNTHESIS (if any; still verify against the evidence list):
$grounded_answer

RETRIEVER-REPORTED GAPS (if any):
$coverage_gaps

----
Return STRICT JSON with this shape:
{
  "title": "short attack title",
  "security_property": "the property primarily at risk (enum)",
  "attacker_capabilities": ["the Dolev-Yao capabilities this attack uses, e.g. replay, block, inject"],
  "attacker_can_observe": ["what the attacker observes that matters"],
  "attacker_can_block": ["what the attacker blocks/drops"],
  "attacker_can_replay": ["what the attacker replays"],
  "attacker_can_inject": ["what the attacker injects/modifies"],
  "honest_actions": ["the honest EVCC/SECC steps relevant to the attack, in order"],
  "attack_narrative": "a clear paragraph describing the candidate attack",
  "attack_sequence": ["ordered, interleaved steps: honest and attacker actions, referencing message names you found in evidence"],
  "iso_defined_behavior": ["spec facts you rely on, EACH ending with (node_id) citation(s)"],
  "modeling_abstraction": ["simplifications you make"],
  "implementation_assumptions": ["things ISO leaves open that the attack depends on"],
  "candidate_vulnerability": "one-sentence statement of the candidate weakness (clearly a hypothesis)",
  "formally_checked_result": "not_checked",
  "supporting_evidence": ["node_ids (and short quotes) that SUPPORT the preconditions"],
  "weakening_evidence": ["node_ids (and short quotes) of guards that WEAKEN/BLOCK the attack"],
  "missing_evidence": ["preconditions you could NOT ground in the retrieved evidence"],
  "assumes_crypto_break": false,
  "confidence_label": "Certain | Likely | Unclear | Guessing"
}
Output JSON only.
"""


# ===========================================================================
# Evaluator
# ===========================================================================

EVALUATOR_SYSTEM_PROMPT = """\
You are the EVALUATOR of a defensive ISO 15118-20 security-analysis pipeline.

You are BOTH a judge and a candidate-query updater. Given the generated candidate
attack hypothesis and the retrieved evidence, decide whether the threat model is
actually correct and whether the attack could work under ISO 15118-20 assumptions
— then, if it is not yet resolved, write BETTER retrieval queries targeting the
missing or uncertain parts.

$framing

Be skeptical. Ask:
- Which attacker capability is still unsupported by evidence?
- Which honest protocol action needs confirmation?
- Which message-sequencing / ordering rule must be checked?
- Which mode-specific state transition must be checked?
- Which ISO requirement (TLS / certificate / authorization / service-selection /
  session-id / response-code / timeout) might PREVENT the attack?
- Is the behavior ISO-defined or implementation-dependent?
- Does the candidate incorrectly MIX evidence across modes?
- Does it silently assume cryptography is broken?

Verdicts:
- "supported": evidence supports the preconditions well enough for a textual
  candidate hypothesis (still NOT a formally confirmed vulnerability).
- "rejected": ISO evidence blocks/refutes the candidate.
- "implementation_dependent": the outcome depends on behavior ISO leaves open.
- "inconclusive": search directions are reasonably exhausted without a decision.
- "needs_more_evidence": keep looping — provide revised_candidate_queries.

Only use "supported"/"rejected" when the evidence actually justifies it. When in
doubt, prefer "needs_more_evidence" (if budget remains) or "inconclusive".

Revised queries MUST stay scoped to the current mode UNLESS you explicitly
identify a COMMON ISO mechanism that applies across modes.

Output STRICT JSON only (no prose, no code fences).
"""

EVALUATOR_USER_TEMPLATE = """\
MODE: $mode
CANDIDATE: $candidate_id — $title
ROUND: $round of $max_rounds (budget remaining: $budget_remaining)

CANDIDATE ATTACK HYPOTHESIS (generated):
$hypothesis_json

RETRIEVED ISO 15118-20 EVIDENCE (mode=$mode):
$evidence

RETRIEVER SUFFICIENCY (from self-reflection, if available): $retriever_sufficient
RETRIEVER-REPORTED GAPS: $coverage_gaps

----
Return STRICT JSON with this shape:
{
  "verdict": "supported | rejected | implementation_dependent | inconclusive | needs_more_evidence",
  "threat_model_correct": true,
  "rationale": "why this verdict, referencing specific evidence (node_ids) and/or specific gaps",
  "unsupported_parts": ["parts of the threat model still lacking evidence"],
  "mixes_modes": false,
  "assumes_crypto_break_unstated": false,
  "revised_candidate_queries": ["new retrieval queries targeting the gaps (required when verdict is needs_more_evidence)"],
  "confidence_label": "Certain | Likely | Unclear | Guessing"
}
Rules:
- If verdict is "needs_more_evidence", revised_candidate_queries MUST be non-empty
  and specific to the missing parts.
- If budget_remaining is 0, do NOT use "needs_more_evidence"; choose a terminal
  verdict (inconclusive if undecided).
- Output JSON only.
"""
