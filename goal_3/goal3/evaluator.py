"""Evaluator node.

Judges whether the generated candidate attack could work under ISO 15118-20
assumptions AND acts as a candidate-query updater: when the candidate is not yet
resolved, it returns revised, mode-scoped retrieval queries targeting the missing
or uncertain parts, which the orchestrator feeds back to the retriever.
"""
from __future__ import annotations

import json
from typing import Any, Dict

from . import prompts
from .llm_client import LLMClient
from .schemas import AttackHypothesis, CandidateDirection, EvaluatorResult, RetrievalResult


def evaluate(cfg: Dict[str, Any], llm: LLMClient, *,
             candidate: CandidateDirection,
             hypothesis: AttackHypothesis,
             retrieval: RetrievalResult,
             round_idx: int,
             max_rounds: int) -> EvaluatorResult:
    budget_remaining = max(0, max_rounds - round_idx)
    system = prompts.render(prompts.EVALUATOR_SYSTEM_PROMPT, framing=prompts.DEFENSIVE_FRAMING)
    user = prompts.render(
        prompts.EVALUATOR_USER_TEMPLATE,
        mode=candidate.mode,
        candidate_id=candidate.candidate_id,
        title=candidate.title or candidate.hypothesis[:60],
        round=round_idx,
        max_rounds=max_rounds,
        budget_remaining=budget_remaining,
        hypothesis_json=json.dumps(hypothesis.to_dict(), indent=2)[:16000],
        evidence=retrieval.evidence_text(),
        retriever_sufficient=str(retrieval.sufficient),
        coverage_gaps="; ".join(retrieval.coverage_gaps) or "(none reported)",
    )
    out = llm.chat_json(system, user)
    res = EvaluatorResult.from_dict(out)

    # Enforce the budget invariant deterministically: no "needs_more_evidence"
    # without remaining budget, and never without revised queries.
    if res.verdict == "needs_more_evidence":
        if budget_remaining <= 0 or not res.revised_candidate_queries:
            res.verdict = "inconclusive"
    return res
