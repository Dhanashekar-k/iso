"""Planner node.

Turns a high-level attack query and/or a CVE-derived threat pattern into
MODE-SCOPED candidate investigation directions, each with its own retrieval
queries. The planner DECOMPOSES; it never concludes.

Mode selection is DETERMINISTIC (not trusted from the LLM): an explicit mode in
the input (or passed by the caller) restricts to that mode; otherwise all
supported modes run, processed one at a time by the orchestrator.

If no LLM endpoint is configured, a deterministic fallback plan is produced so the
pipeline still runs end-to-end offline (with generic, query-derived directions).
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from . import prompts
from .config import section, supported_modes
from .crash_course import CRASH_COURSE
from .llm_client import LLMClient, LLMError
from .schemas import (CandidateDirection, CVEThreatPattern, PlannerResult,
                      ValidationError)

_MODE_TOKENS = ("ACDP", "WPT", "DC", "AC")  # check longest/most-specific first


def detect_modes(text: str, supported: List[str]) -> List[str]:
    """Find explicitly named modes in free text (word-boundary, case-insensitive)."""
    found: List[str] = []
    up = text or ""
    for tok in _MODE_TOKENS:
        if tok not in supported:
            continue
        if re.search(rf"(?<![A-Za-z]){tok}(?![A-Za-z])", up, flags=re.IGNORECASE):
            found.append(tok)
    # preserve supported-list order
    return [m for m in supported if m in found]


def _cve_block(cve: Optional[CVEThreatPattern]) -> str:
    if cve is None:
        return ""
    return ("CVE-DERIVED THREAT-PATTERN SEED (a planning seed only — NOT evidence "
            "that ISO 15118-20 shares this weakness):\n"
            f"{cve.summary_text()}\n\n----\n")


def _fallback_plan(user_query: str, cve: Optional[CVEThreatPattern],
                   modes_to_run: List[str], explicit: bool,
                   max_per_mode: int, queries_per_candidate: int) -> PlannerResult:
    """Deterministic plan used when no LLM is available. Generic but valid."""
    interp = (f"Offline fallback plan for objective: {user_query!r}."
              + (" Seeded by CVE pattern." if cve else ""))
    by_mode: Dict[str, List[CandidateDirection]] = {}
    seed_terms = []
    if cve and cve.abstract_pattern:
        seed_terms.append(cve.abstract_pattern)
    base = user_query.strip() or "security weakness"
    for m in modes_to_run:
        queries = [
            f"{base} in ISO 15118-20 {m} mode",
            f"{m} message sequencing and ordering rules relevant to: {base}",
            f"{m} authorization, TLS, certificate, and session-id rules relevant to: {base}",
        ][:max(1, queries_per_candidate)]
        cand = CandidateDirection(
            candidate_id=f"{m.lower()}_cand_01",
            title=f"{base} ({m})",
            mode=m,
            security_property="unclear",
            hypothesis=f"Investigate whether '{base}' is expressible and supported "
                       f"in ISO 15118-20 {m} mode.",
            candidate_queries=queries,
            expected_evidence=["relevant requirements, message definitions, "
                               "ordering rules, and guard conditions"],
            possible_blocking_guards=["message sequencing", "TLS binding",
                                      "certificate validation", "authorization check"],
            reasoning="Deterministic fallback (no LLM endpoint configured).",
        )
        by_mode[m] = [cand]
    return PlannerResult(
        user_query=user_query, cve_seeded=cve is not None,
        query_interpretation=interp, explicit_mode_found=explicit,
        modes_to_run=modes_to_run, candidates_by_mode=by_mode)


def plan(cfg: Dict[str, Any], llm: LLMClient, *, user_query: str = "",
         cve: Optional[CVEThreatPattern] = None,
         explicit_mode: Optional[str] = None) -> PlannerResult:
    sm = supported_modes(cfg)
    pcfg = section(cfg, "planner")
    max_per_mode = int(pcfg.get("max_candidates_per_mode", 3))
    queries_per_candidate = int(pcfg.get("queries_per_candidate", 3))

    # ---- deterministic mode resolution ----
    if explicit_mode:
        em = explicit_mode.upper()
        if em not in sm:
            raise ValueError(f"explicit_mode {em!r} not in supported {sm}")
        modes_to_run, explicit = [em], True
    else:
        named = detect_modes(user_query, sm)
        # also let a CVE protocol_phase mention a mode (rare) — keep conservative
        if named:
            modes_to_run, explicit = named, True
        else:
            modes_to_run, explicit = list(sm), False

    # ---- offline fallback ----
    if not llm.configured:
        res = _fallback_plan(user_query, cve, modes_to_run, explicit,
                             max_per_mode, queries_per_candidate)
        res.validate(sm, max_per_mode)
        return res

    # ---- LLM plan ----
    system = prompts.render(prompts.PLANNER_SYSTEM_PROMPT, framing=prompts.DEFENSIVE_FRAMING)
    user = prompts.render(
        prompts.PLANNER_USER_TEMPLATE,
        crash_course=CRASH_COURSE,
        input_type=("CVE-seeded" if cve else "high-level attack query"),
        user_query=user_query or "(none — rely on the CVE seed)",
        cve_block=_cve_block(cve),
        supported_modes=", ".join(sm),
        explicit_mode_found=str(explicit),
        modes_to_run=", ".join(modes_to_run),
        max_candidates_per_mode=max_per_mode,
        queries_per_candidate=queries_per_candidate,
    )
    out = llm.chat_json(system, user)

    by_mode: Dict[str, List[CandidateDirection]] = {m: [] for m in modes_to_run}
    raw_cands = out.get("candidates") or out.get("candidate_directions") or []
    counters: Dict[str, int] = {m: 0 for m in modes_to_run}
    for raw in raw_cands:
        if not isinstance(raw, dict):
            continue
        m = str(raw.get("mode", "")).upper()
        if m not in by_mode:
            continue  # silently drop out-of-scope modes (system decides scope)
        if counters[m] >= max_per_mode:
            continue
        counters[m] += 1
        cand = CandidateDirection.from_dict(raw, mode=m, idx=counters[m])
        # ensure unique id
        cand.candidate_id = cand.candidate_id or f"{m.lower()}_cand_{counters[m]:02d}"
        by_mode[m].append(cand)

    # If the LLM produced nothing usable for a mode, fall back for that mode only.
    for m in modes_to_run:
        if not by_mode[m]:
            fb = _fallback_plan(user_query, cve, [m], explicit,
                                max_per_mode, queries_per_candidate)
            by_mode[m] = fb.candidates_by_mode[m]

    res = PlannerResult(
        user_query=user_query,
        cve_seeded=cve is not None,
        query_interpretation=str(out.get("query_interpretation", "")),
        explicit_mode_found=explicit,
        modes_to_run=modes_to_run,
        candidates_by_mode=by_mode,
    )
    res.validate(sm, max_per_mode)
    return res
