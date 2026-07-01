"""Generator node.

Produces a TEXTUAL, Dolev-Yao-style candidate attack hypothesis for one (mode,
candidate) unit, grounded in the retrieved ISO 15118-20 evidence. It is a
hypothesis, never a confirmed finding, and there is no formal model in this stage.
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from . import prompts
from .llm_client import LLMClient
from .schemas import (AttackHypothesis, CandidateDirection, CVEThreatPattern,
                      RetrievalResult)


def _cve_block(cve: Optional[CVEThreatPattern]) -> str:
    if cve is None:
        return ""
    return ("CVE-DERIVED SEED (motivation only — not ISO 15118-20 evidence):\n"
            f"{cve.summary_text()}\n\n")


def generate(cfg: Dict[str, Any], llm: LLMClient, *,
             candidate: CandidateDirection,
             retrieval: RetrievalResult,
             user_query: str = "",
             cve: Optional[CVEThreatPattern] = None) -> AttackHypothesis:
    """Generate a candidate attack hypothesis. Requires the LLM (the textual
    Dolev-Yao narrative is the LLM's job); callers gate on llm.configured."""
    system = prompts.render(prompts.GENERATOR_SYSTEM_PROMPT, framing=prompts.DEFENSIVE_FRAMING)
    user = prompts.render(
        prompts.GENERATOR_USER_TEMPLATE,
        mode=candidate.mode,
        candidate_id=candidate.candidate_id,
        title=candidate.title or candidate.hypothesis[:60],
        security_property=candidate.security_property,
        hypothesis=candidate.hypothesis,
        user_query=user_query or "(none)",
        cve_block=_cve_block(cve),
        evidence=retrieval.evidence_text(),
        grounded_answer=retrieval.grounded_answer or "(none)",
        coverage_gaps="; ".join(retrieval.coverage_gaps) or "(none reported)",
    )
    out = llm.chat_json(system, user)
    hyp = AttackHypothesis.from_dict(out, mode=candidate.mode,
                                     candidate_id=candidate.candidate_id)
    # The generator must not claim a formal result in this stage.
    hyp.formally_checked_result = "not_checked"
    if not hyp.security_property or hyp.security_property == "unclear":
        hyp.security_property = candidate.security_property
    return hyp
