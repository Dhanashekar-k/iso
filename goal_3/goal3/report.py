"""Render a RunResult as a readable textual (Markdown) candidate-attack analysis.

This stage's deliverable is TEXTUAL. The report keeps the five-way distinction
visible and never presents a candidate as a confirmed vulnerability.
"""
from __future__ import annotations

from typing import Any, Dict, List

from .schemas import RunResult


def _bullets(items: List[Any], empty: str = "_none_") -> str:
    items = [str(i) for i in (items or []) if str(i).strip()]
    if not items:
        return empty
    return "\n".join(f"- {i}" for i in items)


def _hyp_section(h: Dict[str, Any]) -> str:
    if not h:
        return "_No hypothesis generated (offline or LLM unavailable)._\n"
    out: List[str] = []
    out.append(f"**Candidate vulnerability (hypothesis):** {h.get('candidate_vulnerability','') or '_n/a_'}")
    out.append(f"**Confidence:** {h.get('confidence_label','Unclear')}  ·  "
               f"**Target property:** {h.get('security_property','unclear')}  ·  "
               f"**Formal result:** {h.get('formally_checked_result','not_checked')}  ·  "
               f"**Assumes crypto break:** {h.get('assumes_crypto_break', False)}")
    out.append("")
    out.append("**Attacker capabilities (Dolev-Yao):** "
               + (", ".join(h.get("attacker_capabilities", []) or []) or "_n/a_"))
    out.append("")
    out.append("**Attack narrative:**\n\n" + (h.get("attack_narrative", "") or "_n/a_"))
    out.append("")
    out.append("**Attack sequence (interleaved honest + attacker steps):**")
    out.append(_bullets(h.get("attack_sequence", [])))
    out.append("")
    out.append("**ISO-defined behavior relied on (cited):**")
    out.append(_bullets(h.get("iso_defined_behavior", [])))
    out.append("")
    out.append("**Modeling abstractions:**")
    out.append(_bullets(h.get("modeling_abstraction", [])))
    out.append("")
    out.append("**Implementation assumptions:**")
    out.append(_bullets(h.get("implementation_assumptions", [])))
    out.append("")
    out.append("**Supporting evidence:**")
    out.append(_bullets(h.get("supporting_evidence", [])))
    out.append("")
    out.append("**Weakening / blocking evidence:**")
    out.append(_bullets(h.get("weakening_evidence", [])))
    out.append("")
    out.append("**Missing evidence:**")
    out.append(_bullets(h.get("missing_evidence", [])))
    return "\n".join(out) + "\n"


def _eval_section(e: Dict[str, Any]) -> str:
    if not e:
        return "_No evaluation (offline or LLM unavailable)._\n"
    out: List[str] = []
    out.append(f"**Verdict:** `{e.get('verdict','')}`  ·  "
               f"**Threat model correct:** {e.get('threat_model_correct')}  ·  "
               f"**Confidence:** {e.get('confidence_label','Unclear')}")
    out.append("")
    out.append(f"**Rationale:** {e.get('rationale','') or '_n/a_'}")
    if e.get("mixes_modes"):
        out.append("\n> ⚠ Evaluator flagged cross-mode evidence mixing.")
    if e.get("assumes_crypto_break_unstated"):
        out.append("\n> ⚠ Evaluator flagged an unstated cryptographic-break assumption.")
    out.append("")
    out.append("**Unsupported parts:**")
    out.append(_bullets(e.get("unsupported_parts", [])))
    return "\n".join(out) + "\n"


def render_markdown(run: RunResult) -> str:
    p = run.planner or {}
    lines: List[str] = []
    lines.append("# ISO 15118-20 — Candidate Attack Analysis (textual, Goal 3)")
    lines.append("")
    lines.append("> Defensive, specification-level analysis. Candidates are "
                 "**hypotheses**, not confirmed vulnerabilities. No formal "
                 "verification is performed in this stage (textual only).")
    lines.append("")
    if run.user_query:
        lines.append(f"**Objective:** {run.user_query}")
    if run.cve_id:
        lines.append(f"**CVE seed:** {run.cve_id} (planning seed only; not "
                     "evidence about ISO 15118-20)")
    lines.append(f"**Planner interpretation:** {p.get('query_interpretation','')}")
    lines.append(f"**Modes run:** {', '.join(p.get('modes_to_run', []))}  "
                 f"(explicit mode in input: {p.get('explicit_mode_found')})")
    lines.append("")

    # group units by mode
    by_mode: Dict[str, List[Any]] = {}
    for u in run.units:
        by_mode.setdefault(u.mode, []).append(u)

    for mode, units in by_mode.items():
        lines.append(f"## Mode: {mode}")
        lines.append("")
        for u in units:
            lines.append(f"### {u.candidate_id} — {u.title or '(untitled)'}")
            lines.append(f"_Final verdict:_ **{u.final_verdict}**  ·  "
                         f"_rounds:_ {u.rounds}  ·  _stop:_ {u.stop_reason}")
            lines.append("")
            lines.append("#### Generated hypothesis")
            lines.append(_hyp_section(u.hypothesis or {}))
            lines.append("#### Evaluation")
            lines.append(_eval_section(u.evaluation or {}))
            # retrieval summary
            lines.append("#### Retrieval trace")
            for t in u.retrieval_trace:
                note = f" — {t.get('note')}" if t.get("note") else ""
                lines.append(
                    f"- round {t.get('round')}: evidence={t.get('n_evidence')} "
                    f"(new={t.get('n_new_evidence')}), "
                    f"sufficient={t.get('sufficient')}, "
                    f"available={t.get('available')}, llm={t.get('used_llm')}{note}")
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"
