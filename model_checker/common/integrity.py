"""
common/integrity.py — Phase 0 referential-integrity validation.

Runs AFTER normalization (in memory) and BEFORE any contract file is written.
The normalized files are checked for *internal consistency*, not just existence.

Checks (severity in {error, warning}):
  1. requirement.section_id  resolves to a section            -> error
  2. requirement.table_ref   resolves to a table              -> error (waivable)
  3. requirement.figure_ref  resolves to a figure             -> warning, ERROR if critical req (waivable)
  4. FSM edge V2G20 refs      resolve to a normalized req      -> error (waivable)
  5. FSM endpoints            resolve to a valid state/anchor  -> error
  6. duplicate ids (req/section/table/figure/fsm_edge/state)  -> error
  7. empty normative_blocks   recorded; ERROR if critical req  -> warning/error

"critical req" = referenced by an FSM edge OR normative text contains a security keyword.

Returns (issues, summary). The caller fails closed if any issue has severity "error".

Reference-format note (verified 2026-06-27): requirements cite tables/figures by
*number* ('1', 'B.10', '5'), while canonical ids are 'table:1' / 'figure:1'. We
resolve via caption_number (strip 'Table '/'Figure '), so the check compares like
with like instead of falsely failing on format mismatch.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Any


# ---------------------------------------------------------------------------
# resolver builders
# ---------------------------------------------------------------------------
def _num(caption_number: str | None, prefix: str) -> str | None:
    if not caption_number:
        return None
    return re.sub(rf"^{prefix}\s+", "", caption_number).strip()


def build_resolvers(tables: list[dict], figures: list[dict]) -> dict[str, Any]:
    """Map reference-numbers -> canonical ids. Also keep raw id sets for direct hits."""
    table_by_num: dict[str, list[str]] = {}
    table_ids = set()
    for t in tables:
        table_ids.add(t["table_id"])
        n = _num(t.get("caption_number"), "Table")
        if n:
            table_by_num.setdefault(n, []).append(t["table_id"])

    figure_by_num: dict[str, list[str]] = {}
    figure_ids = set()
    for f in figures:
        figure_ids.add(f["figure_id"])
        n = _num(f.get("caption_number"), "Figure")
        if n:
            figure_by_num.setdefault(n, []).append(f["figure_id"])

    return {
        "table_by_num": table_by_num, "table_ids": table_ids,
        "figure_by_num": figure_by_num, "figure_ids": figure_ids,
    }


def _resolve(ref: str, by_num: dict, id_set: set) -> bool:
    """A reference resolves if it matches a caption-number OR a canonical id directly."""
    return ref in by_num or ref in id_set


# ---------------------------------------------------------------------------
# main validator
# ---------------------------------------------------------------------------
def validate(
    *,
    requirements: list[dict],
    sections: list[dict],
    tables: list[dict],
    figures: list[dict],
    fsm_edges: list[dict],
    fsm_states: dict[str, dict],   # {mode: {"state_ids":[...], "state_labels":[...]}}
    cfg,
) -> tuple[list[dict], dict]:
    issues: list[dict] = []

    def add(sev: str, typ: str, **fields):
        issues.append({"type": typ, "severity": sev, **fields})

    sec_ids = {s["section_id"] for s in sections}
    req_ids = {r["id"] for r in requirements}
    res = build_resolvers(tables, figures)

    security_keywords = [k.lower() for k in cfg.get("integrity.security_keywords", [])]
    table_waivers = cfg.get("integrity.table_ref_waivers", {}) or {}
    figure_waivers = cfg.get("integrity.figure_ref_waivers", {}) or {}
    fsm_waivers = cfg.get("integrity.fsm_ref_waivers", {}) or {}
    empty_norm_waivers = cfg.get("integrity.empty_normative_waivers", {}) or {}
    known_absent = set(cfg.get("corrections.known_absent_requirements", {}) or {})

    def waived(waivers: dict, req_id: str, ref: str) -> str | None:
        """Return the reason if a non-empty waiver exists for REQID:REF, else None."""
        reason = waivers.get(f"{req_id}:{ref}")
        return reason if (isinstance(reason, str) and reason.strip()) else None

    # which requirements are referenced by the FSM (bridge to ISO evidence)
    fsm_referenced_reqs: set[str] = set()
    for e in fsm_edges:
        for ref in (e.get("evcc_refs") or []) + (e.get("secc_refs") or []):
            fsm_referenced_reqs.add(ref)

    def is_critical(req: dict) -> bool:
        if req["id"] in fsm_referenced_reqs:
            return True
        text = " ".join(req.get("normative_blocks") or []).lower()
        return any(k in text for k in security_keywords)

    # ---- 6. duplicates (do first; duplicates poison every other check) ----
    for label, ids in [
        ("requirement_id", [r["id"] for r in requirements]),
        ("section_id", [s["section_id"] for s in sections]),
        ("table_id", [t["table_id"] for t in tables]),
        ("figure_id", [f["figure_id"] for f in figures]),
        ("fsm_edge_id", [e["fsm_edge_id"] for e in fsm_edges]),
    ]:
        for dup, n in Counter(ids).items():
            if n > 1:
                add("error", "duplicate_id", id_kind=label, id=dup, count=n)
    # fsm_state_id per mode
    for mode, st in fsm_states.items():
        for dup, n in Counter(st["state_ids"]).items():
            if n > 1:
                add("error", "duplicate_id", id_kind="fsm_state_id", mode=mode, id=dup, count=n)

    # ---- 1. requirement -> section ----
    for r in requirements:
        sid = r.get("section_id")
        if sid and sid not in sec_ids:
            add("error", "missing_section_ref", requirement_id=r["id"], section_id=sid)

    # ---- 2. requirement -> table ----
    for r in requirements:
        for ref in (r.get("table_refs") or []):
            if _resolve(ref, res["table_by_num"], res["table_ids"]):
                continue
            reason = waived(table_waivers, r["id"], ref)
            if reason:
                add("warning", "waived_table_ref", requirement_id=r["id"], table_ref=ref, reason=reason)
            else:
                add("error", "missing_table_ref", requirement_id=r["id"], table_ref=ref)

    # ---- 3. requirement -> figure ----
    for r in requirements:
        crit = is_critical(r)
        for ref in (r.get("figure_refs") or []):
            if _resolve(ref, res["figure_by_num"], res["figure_ids"]):
                continue
            reason = waived(figure_waivers, r["id"], ref)
            if reason:
                add("warning", "waived_figure_ref", requirement_id=r["id"], figure_ref=ref, reason=reason)
            elif crit:
                add("error", "missing_figure_ref", requirement_id=r["id"], figure_ref=ref,
                    critical=True, why="figure ref on FSM/security-relevant requirement")
            else:
                add("warning", "missing_figure_ref", requirement_id=r["id"], figure_ref=ref, critical=False)

    # ---- 4. FSM edge refs -> requirement ----
    for e in fsm_edges:
        for kind, ref in ([("evcc_ref", x) for x in (e.get("evcc_refs") or [])]
                          + [("secc_ref", x) for x in (e.get("secc_refs") or [])]):
            if ref in req_ids:
                continue
            if ref in known_absent:
                # user-verified non-existent requirement: surface, do NOT block
                add("warning", "fsm_ref_to_absent_requirement", fsm_edge_id=e["fsm_edge_id"],
                    mode=e.get("mode"), ref=ref, ref_kind=kind,
                    note="requirement verified not present in spec; guard ungroundable")
                continue
            reason = waived(fsm_waivers, e["fsm_edge_id"], ref)
            if reason:
                add("warning", "waived_fsm_ref", fsm_edge_id=e["fsm_edge_id"], ref=ref,
                    ref_kind=kind, reason=reason)
            else:
                add("error", "unresolved_fsm_requirement_ref", fsm_edge_id=e["fsm_edge_id"],
                    mode=e.get("mode"), ref=ref, ref_kind=kind)

    # ---- 5. FSM endpoints ----
    markers = {cfg.get("fsm.start_node"), cfg.get("fsm.end_node")}
    for e in fsm_edges:
        mode = e.get("mode")
        st = fsm_states.get(mode, {"state_ids": [], "state_labels": []})
        ids, labels = set(st["state_ids"]), set(st["state_labels"])
        kind = e.get("kind")
        if kind == "transition":
            for endpoint in ("from", "to"):
                v = e.get(endpoint)
                if v not in ids:
                    add("error", "unresolved_fsm_endpoint", fsm_edge_id=e["fsm_edge_id"],
                        mode=mode, endpoint=endpoint, value=v, expected="state_id")
        elif kind == "entry":
            v = e.get("to")
            if v not in labels and v not in markers:
                add("error", "unresolved_fsm_endpoint", fsm_edge_id=e["fsm_edge_id"],
                    mode=mode, endpoint="to", value=v, expected="state_label")
        elif kind == "exit":
            v = e.get("from")
            if v not in labels and v not in markers:
                add("error", "unresolved_fsm_endpoint", fsm_edge_id=e["fsm_edge_id"],
                    mode=mode, endpoint="from", value=v, expected="state_label")
        elif kind == "parallel_feature":
            anchor = e.get("may_start_after")
            if anchor is not None and anchor not in labels:
                add("error", "unresolved_parallel_anchor", fsm_edge_id=e["fsm_edge_id"],
                    mode=mode, may_start_after=anchor, expected="state_label")

    # ---- 7. empty normative blocks ----
    empty_ids = [r["id"] for r in requirements if not (r.get("normative_blocks") or [])]
    for r in requirements:
        if r.get("normative_blocks"):
            continue
        rid = r["id"]
        reason = empty_norm_waivers.get(rid)
        reason = reason if (isinstance(reason, str) and reason.strip()) else None
        if reason:
            add("warning", "waived_empty_normative_blocks", requirement_id=rid, reason=reason)
        elif rid in fsm_referenced_reqs:
            add("error", "empty_normative_blocks", requirement_id=rid,
                critical=True, why="empty normative blocks on FSM-referenced requirement")
        else:
            add("warning", "empty_normative_blocks", requirement_id=rid, critical=False)

    # ---- summary ----
    n_err = sum(1 for i in issues if i["severity"] == "error")
    n_warn = sum(1 for i in issues if i["severity"] == "warning")
    by_type = Counter(i["type"] for i in issues)
    summary = {
        "errors": n_err,
        "warnings": n_warn,
        "by_type": dict(by_type),
        "passed": n_err == 0,
        "counts_loaded": {
            "requirements": len(requirements), "sections": len(sections),
            "tables": len(tables), "figures": len(figures), "fsm_edges": len(fsm_edges),
        },
        "empty_normative_blocks_count": len(empty_ids),
        "empty_normative_requirement_ids": empty_ids,
        "fsm_referenced_requirement_count": len(fsm_referenced_reqs),
    }
    return issues, summary
