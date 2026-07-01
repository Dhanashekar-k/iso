"""CVE -> textual threat-pattern adapter for Goal 3.

REUSES the existing CVE tool (``cve_threat_model/cve_to_nusmv``) rather than
reimplementing extraction:
  * CVE-ID path  : ``retrieve_cve_report`` (ReAct + Tavily web search) -> report.
  * pasted-text  : the supplied text IS the report (offline; no Tavily).
  * both paths   : the report is turned into the existing ``ThreatIR`` using the
                   existing ``THREAT_IR_SYSTEM_MESSAGE`` prompt + ``invoke_json_model``.

The NuSMV half of that tool is deliberately NOT used (Goal 3 stops at text).

A single LLM config story: this adapter maps Goal 3's LLM_* settings onto the
``VLLM_*`` env names the CVE tool already reads, so everything hits the same
endpoint. The result is a :class:`CVEThreatPattern` — a transferable, textual
abstraction that SEEDS the Planner (it is never treated as proof that ISO
15118-20 shares the weakness).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, Dict, Optional

from .config import LLMSettings, resolve_llm_settings, resolve_path, section
from .llm_client import LLMClient, LLMNotConfigured
from .schemas import CVEThreatPattern, _as_str_list
from . import prompts


class CVEAdapterError(RuntimeError):
    pass


def _prime_cve_env(settings: LLMSettings) -> None:
    """Map LLM_* -> the VLLM_* names the CVE tool reads. Must run BEFORE importing
    the CVE package, because its config/react modules read env at import time."""
    if settings.base_url:
        os.environ["VLLM_BASE_URL"] = settings.base_url
    if settings.model:
        os.environ["VLLM_MODEL"] = settings.model
    os.environ["VLLM_API_KEY"] = settings.api_key or "EMPTY"


def _cve_tool_dir(cfg: Dict[str, Any]) -> Path:
    p = resolve_path(cfg, section(cfg, "paths").get("cve_tool_dir", "../cve_threat_model"))
    if p is None or not p.is_dir():
        raise CVEAdapterError(f"CVE tool directory not found: {p}")
    return p


def _ensure_on_path(cve_dir: Path) -> None:
    s = str(cve_dir)
    if s not in sys.path:
        sys.path.insert(0, s)


def _retrieve_report_web(cve_id: str, cfg: Dict[str, Any]) -> str:
    """Reuse the existing Tavily ReAct retrieval. Lazily imported so the offline
    pasted-text path never needs langchain/tavily installed."""
    cve_dir = _cve_tool_dir(cfg)
    _ensure_on_path(cve_dir)
    try:
        from cve_to_nusmv.retrieval_agent import retrieve_cve_report  # type: ignore
    except Exception as exc:  # pragma: no cover
        raise CVEAdapterError(
            "CVE web retrieval requires the CVE tool's dependencies "
            f"(see {cve_dir}/requirements.txt: langgraph, langchain, "
            "langchain-openai, langchain-tavily) and TAVILY_API_KEY in the "
            f"environment. Import failed: {exc}"
        ) from exc
    if not os.environ.get("TAVILY_API_KEY"):
        raise CVEAdapterError(
            "CVE-ID web retrieval needs TAVILY_API_KEY (it is in the repo-root "
            ".env). Set it, or pass the CVE description as pasted text instead.")
    return retrieve_cve_report(cve_id)


def _report_to_threat_ir(cve_id: str, report: str, cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Reuse the existing ThreatIR extraction (prompt + normalizer + schema +
    JSON-repair loop) over the report. Hits the same endpoint as Goal 3."""
    cve_dir = _cve_tool_dir(cfg)
    _ensure_on_path(cve_dir)
    try:
        from cve_to_nusmv.react import ir_llm  # type: ignore
        from cve_to_nusmv.prompt import THREAT_IR_SYSTEM_MESSAGE  # type: ignore
        from cve_to_nusmv.nodes import invoke_json_model  # type: ignore
        from cve_to_nusmv.schemas import ThreatIR  # type: ignore
    except Exception as exc:  # pragma: no cover
        raise CVEAdapterError(
            "ThreatIR extraction requires the CVE tool's dependencies "
            f"(see {cve_dir}/requirements.txt). Import failed: {exc}") from exc

    user_payload = (
        f"CVE ID:\n{cve_id or '(none — pasted description)'}\n\n"
        f"Retrieved CVE report:\n{report}\n\n"
        "Convert this report into the ThreatIR JSON schema."
    )
    threat_ir = invoke_json_model(
        llm=ir_llm,
        system_prompt=THREAT_IR_SYSTEM_MESSAGE,
        user_payload=user_payload,
        schema_cls=ThreatIR,
    )
    d = threat_ir.model_dump()
    d["cve_id"] = cve_id or d.get("cve_id") or "pasted_cve"
    return d


def _pattern_from_threat_ir(threat_ir: Dict[str, Any], *, cve_id: str,
                            source: str) -> CVEThreatPattern:
    """Deterministic mapping ThreatIR -> CVEThreatPattern (always available, even
    with no extra LLM enrichment)."""
    actions = threat_ir.get("threat_actions") or []
    attacker_actions = []
    honest_actions = []
    for a in actions:
        if isinstance(a, dict):
            op = a.get("attacker_operation") or a.get("description") or a.get("name")
            if op:
                attacker_actions.append(str(op))
            eff = a.get("effect")
            if eff:
                honest_actions.append(f"(reaction/effect) {eff}")
    return CVEThreatPattern(
        cve_id=cve_id,
        source=source,
        affected_component=_as_str_list(threat_ir.get("affected_product_or_component")),
        vulnerability_type=str(threat_ir.get("vulnerability_type") or ""),
        attack_surface=str(threat_ir.get("attack_surface") or ""),
        protocol_phase=str(threat_ir.get("protocol_phase") or ""),
        attacker_prerequisites=_as_str_list(threat_ir.get("attacker_prerequisites")),
        attacker_capabilities=_as_str_list(threat_ir.get("attacker_capabilities")),
        honest_protocol_actions=honest_actions,
        attacker_actions=attacker_actions,
        interleaving=[],
        vulnerable_preconditions=_as_str_list(threat_ir.get("bad_states"))
            + _as_str_list(threat_ir.get("attacker_prerequisites")),
        affected_security_property=[
            p.get("natural_language", "") if isinstance(p, dict) else str(p)
            for p in (threat_ir.get("protocol_properties") or [])
        ],
        source_protocol_assumptions=_as_str_list(threat_ir.get("assumptions")),
        abstract_pattern="",
        unknowns=_as_str_list(threat_ir.get("unknowns")),
        evidence_strength=str(threat_ir.get("evidence_strength") or "unknown"),
        raw_threat_ir=threat_ir,
    )


def _enrich_pattern(pattern: CVEThreatPattern, report: str, llm: LLMClient) -> CVEThreatPattern:
    """Goal-3-specific enrichment the NuSMV-oriented ThreatIR does not produce:
    honest-protocol actions, attacker/honest interleaving, and a one-paragraph
    transferable abstract pattern. Best-effort; failures keep the deterministic
    mapping."""
    if not llm.configured:
        return pattern
    try:
        user = prompts.render(
            prompts.CVE_ABSTRACTION_USER_TEMPLATE,
            report=report[:20000],
            threat_ir=_compact_json(pattern.raw_threat_ir),
        )
        out = llm.chat_json(prompts.CVE_ABSTRACTION_SYSTEM_PROMPT, user)
    except Exception:
        return pattern
    if out.get("honest_protocol_actions"):
        pattern.honest_protocol_actions = _as_str_list(out.get("honest_protocol_actions"))
    if out.get("attacker_actions"):
        pattern.attacker_actions = _as_str_list(out.get("attacker_actions")) or pattern.attacker_actions
    if out.get("interleaving"):
        pattern.interleaving = _as_str_list(out.get("interleaving"))
    if out.get("vulnerable_preconditions"):
        pattern.vulnerable_preconditions = _as_str_list(out.get("vulnerable_preconditions"))
    if out.get("affected_security_property"):
        pattern.affected_security_property = _as_str_list(out.get("affected_security_property"))
    if out.get("abstract_pattern"):
        pattern.abstract_pattern = str(out.get("abstract_pattern"))
    return pattern


def _compact_json(d: Dict[str, Any]) -> str:
    import json
    try:
        return json.dumps(d, indent=2)[:16000]
    except Exception:
        return str(d)[:16000]


def extract_cve_threat_pattern(*, cfg: Dict[str, Any],
                               cve_id: Optional[str] = None,
                               cve_text: Optional[str] = None,
                               llm: Optional[LLMClient] = None) -> CVEThreatPattern:
    """Produce a textual :class:`CVEThreatPattern` from a CVE ID (web) or pasted
    CVE description (offline).

    Exactly one of ``cve_id`` / ``cve_text`` should be the primary input. If both
    are given, the pasted text is used as the report and ``cve_id`` is kept as the
    label.
    """
    cve_id = (cve_id or "").strip()
    cve_text = (cve_text or "").strip()
    if not cve_id and not cve_text:
        raise CVEAdapterError("Provide either cve_id or cve_text.")

    settings = resolve_llm_settings(cfg)
    _prime_cve_env(settings)

    if cve_text:
        report, source = cve_text, "pasted_text"
    else:
        report, source = _retrieve_report_web(cve_id, cfg), "web_tavily"

    threat_ir = _report_to_threat_ir(cve_id, report, cfg)
    pattern = _pattern_from_threat_ir(threat_ir, cve_id=cve_id or "pasted_cve", source=source)

    if llm is not None:
        pattern = _enrich_pattern(pattern, report, llm)
    return pattern
