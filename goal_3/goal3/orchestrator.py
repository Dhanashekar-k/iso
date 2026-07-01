"""Orchestrator — the two-level loop.

Outer loop  : over ISO modes (one mode at a time; evidence kept isolated).
Inner loop  : per (mode, candidate):
    retrieve (Graph RAG self-reflection) -> generate (Dolev-Yao hypothesis)
    -> evaluate (verdict + revised queries) -> retrieve again if needed.

Exit per unit (any of):
    terminal verdict (supported / rejected / implementation_dependent /
    inconclusive); retriever finds no NEW evidence; iteration budget reached;
    no LLM endpoint (offline: plan + retrieval only).

This stage stops at TEXTUAL analysis. No NuSMV.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from . import generator as GEN
from . import evaluator as EV
from . import planner as PL
from .config import section
from .cve_adapter import extract_cve_threat_pattern
from .llm_client import LLMClient, LLMError
from .retriever_adapter import RetrieverAdapter
from .schemas import (CandidateDirection, CVEThreatPattern, PlannerResult,
                      RetrievalResult, RunResult, UnitResult)


class Orchestrator:
    def __init__(self, cfg: Dict[str, Any], llm: LLMClient) -> None:
        self.cfg = cfg
        self.llm = llm
        self.retriever = RetrieverAdapter(cfg)
        loop = section(cfg, "loop")
        self.max_inner_rounds = int(loop.get("max_inner_rounds", 3))
        self.retriever_max_rounds = int(loop.get("retriever_max_rounds", 4))

    # -- public API ----------------------------------------------------
    def run(self, *, user_query: str = "", cve_id: Optional[str] = None,
            cve_text: Optional[str] = None,
            explicit_mode: Optional[str] = None) -> RunResult:
        cve: Optional[CVEThreatPattern] = None
        if cve_id or cve_text:
            cve = extract_cve_threat_pattern(
                cfg=self.cfg, cve_id=cve_id, cve_text=cve_text,
                llm=self.llm if self.llm.configured else None)

        plan = PL.plan(self.cfg, self.llm, user_query=user_query, cve=cve,
                       explicit_mode=explicit_mode)

        run = RunResult(user_query=user_query, cve_id=(cve_id or ""),
                        planner=plan.to_dict())

        # ---- OUTER LOOP: one mode at a time ----
        for mode in plan.modes_to_run:
            for cand in plan.candidates_by_mode.get(mode, []):
                run.units.append(self._run_unit(cand, user_query=user_query, cve=cve))
        return run

    # -- inner loop ----------------------------------------------------
    def _run_unit(self, cand: CandidateDirection, *, user_query: str,
                  cve: Optional[CVEThreatPattern]) -> UnitResult:
        unit = UnitResult(mode=cand.mode, candidate_id=cand.candidate_id,
                          title=cand.title)
        queries: List[str] = list(cand.candidate_queries)
        seen_nodes: set[str] = set()
        last_hyp: Optional[Dict[str, Any]] = None
        last_eval: Optional[Dict[str, Any]] = None

        for rnd in range(1, self.max_inner_rounds + 1):
            unit.rounds = rnd
            retrieval = self._retrieve(queries, cand.mode)
            new_nodes = {e.node_id for e in retrieval.evidence} - seen_nodes

            unit.retrieval_trace.append({
                "round": rnd,
                "queries": list(queries),
                "available": retrieval.available,
                "used_llm": retrieval.used_llm,
                "sufficient": retrieval.sufficient,
                "n_evidence": len(retrieval.evidence),
                "n_new_evidence": len(new_nodes),
                "coverage_gaps": retrieval.coverage_gaps,
                "note": retrieval.note,
            })
            seen_nodes |= {e.node_id for e in retrieval.evidence}

            # --- offline / no-LLM: cannot generate or evaluate ---
            if not self.llm.configured:
                unit.final_verdict = "inconclusive"
                unit.stop_reason = ("no LLM endpoint — plan + retrieval only "
                                    "(set LLM_BASE_URL/LLM_MODEL to generate "
                                    "and evaluate hypotheses)")
                return unit

            # --- generate ---
            try:
                hyp = GEN.generate(self.cfg, self.llm, candidate=cand,
                                   retrieval=retrieval, user_query=user_query, cve=cve)
            except LLMError as exc:
                unit.final_verdict = "inconclusive"
                unit.stop_reason = f"generator LLM error: {exc}"
                return unit
            last_hyp = hyp.to_dict()
            unit.hypothesis = last_hyp

            # --- evaluate ---
            try:
                ev = EV.evaluate(self.cfg, self.llm, candidate=cand, hypothesis=hyp,
                                 retrieval=retrieval, round_idx=rnd,
                                 max_rounds=self.max_inner_rounds)
            except LLMError as exc:
                unit.final_verdict = "inconclusive"
                unit.stop_reason = f"evaluator LLM error: {exc}"
                return unit
            last_eval = ev.to_dict()
            unit.evaluation = last_eval
            unit.final_verdict = ev.verdict

            # --- exit checks ---
            if ev.terminal:
                unit.stop_reason = f"terminal verdict: {ev.verdict}"
                return unit
            if rnd >= self.max_inner_rounds:
                unit.final_verdict = "inconclusive"
                unit.stop_reason = "iteration budget reached"
                return unit
            # needs_more_evidence: update queries, but stop if retrieval is stuck
            next_q = ev.revised_candidate_queries or []
            if not next_q:
                unit.final_verdict = "inconclusive"
                unit.stop_reason = "no revised queries proposed"
                return unit
            # If the previous round added no new evidence AND queries didn't change,
            # the retriever is stuck — stop.
            if not new_nodes and set(next_q) == set(queries) and rnd > 1:
                unit.final_verdict = "inconclusive"
                unit.stop_reason = "retriever found no new evidence"
                return unit
            queries = next_q

        unit.stop_reason = "loop ended"
        return unit

    def _retrieve(self, queries: List[str], mode: str) -> RetrievalResult:
        """Hand the candidate queries to the Graph RAG self-reflection loop.

        The queries are joined into one composite request; graph_rag's own planner
        decomposes it into sub-questions, so we let it do the decomposition rather
        than running N independent self-reflection loops per round."""
        composite = "\n".join(q for q in queries if q.strip()) or mode
        return self.retriever.retrieve(composite, mode=mode,
                                       max_rounds=self.retriever_max_rounds)
