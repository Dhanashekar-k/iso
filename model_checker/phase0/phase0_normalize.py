#!/usr/bin/env python3
"""
Phase 0 — Input normalization & path verification  (Goal 2A Model Checker)
==========================================================================

WHAT  Snapshot the verified Goal-1 artifacts into a stable, self-contained input
      contract so the MC pipeline never breaks when Goal 1 changes its layout,
      and so Phase-1 STRUCTURE and Phase-2 requirement TEXT are merged once.

WHY   Decouple the model checker from Goal 1's internal layout. One place asserts
      every needed file/field exists (fail early, not mid-pipeline).

HOW   Deterministic, NO LLM. Copy/normalize:
        requirements.jsonl  (id, normative_blocks, modes, section_id, table_refs, figure_refs)
        sections.jsonl      (section_id, clause_id, title, parent_*, + resolved children/parent)
        tables.jsonl        (table_id, caption, summary, header, ordered rows, section_id)
        figures.jsonl       (figure_id, caption, section_id, detailed_description)
        fsm_edges.jsonl     (flatten the 4 FSM JSONs: mode, kind, from, to, evcc_refs, secc_refs)
      Assert schema + non-empty; ABORT on anything missing (fail-closed).

IN    config.yaml -> goal1_inputs.*    (graph_rag/phase1_output, phase2_full, FSM JSONs)
OUT   config.yaml -> outputs.phase0.*  (model_checker/input/*.jsonl + phase0_manifest.json)
LLM   none.

Run:  python phase0_normalize.py            (paths come entirely from config.yaml)
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

# Allow running as a script from anywhere: put model_checker/ (the parent of
# this phase folder) on the path so `common` is importable.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common.config import load_config, Config  # noqa: E402
from common.integrity import validate  # noqa: E402


# ---------------------------------------------------------------------------
# small fail-closed helpers
# ---------------------------------------------------------------------------
def _die(msg: str) -> "NoReturn":  # type: ignore[name-defined]
    print(f"\n[PHASE 0 ABORT] {msg}", file=sys.stderr)
    sys.exit(1)


def _read_jsonl(path: Path):
    rows = []
    with open(path, "r", encoding="utf-8") as fh:
        for i, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as e:
                _die(f"{path.name}: malformed JSON on line {i}: {e}")
    return rows


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def _require_fields(row: dict, fields: list[str], where: str) -> None:
    missing = [f for f in fields if f not in row]
    if missing:
        _die(f"{where}: record missing required field(s) {missing}: "
             f"{json.dumps(row)[:200]}")


def _floor(cfg: Config, key: str) -> int:
    return int(cfg.get(f"expected_counts.{key}"))


# ---------------------------------------------------------------------------
# per-source normalizers — each returns (normalized_rows, stats)
# ---------------------------------------------------------------------------
def normalize_requirements(cfg: Config) -> tuple[list[dict], dict]:
    """Phase-2 requirements -> stable per-requirement text contract."""
    src = cfg.require_file("goal1_inputs.files.requirements")
    raw = _read_jsonl(src)
    if len(raw) < _floor(cfg, "requirements_min"):
        _die(f"requirements: {len(raw)} rows < floor {_floor(cfg, 'requirements_min')} "
             f"(input shrank — refusing to proceed)")

    out, empty_norm, ids = [], 0, set()
    for r in raw:
        _require_fields(r, ["id", "normative_blocks", "modes", "section_id"], "requirements")
        rid = r["id"]
        if rid in ids:
            _die(f"requirements: duplicate id {rid}")
        ids.add(rid)
        norm = r.get("normative_blocks") or []
        if not norm:
            empty_norm += 1
        out.append({
            "id": rid,
            "normative_blocks": norm,
            "modes": r.get("modes") or [],
            "section_id": r.get("section_id"),
            "table_refs": r.get("table_refs") or [],
            "figure_refs": r.get("figure_refs") or [],
        })
    return out, {
        "count": len(out),
        "with_empty_normative_blocks": empty_norm,
        "source": str(src),
    }


def normalize_sections(cfg: Config) -> tuple[list[dict], dict]:
    """Phase-1 sections + has_subsection edges -> clause tree with resolved children."""
    src = cfg.require_file("goal1_inputs.files.sections")
    edges_src = cfg.require_file("goal1_inputs.files.edges")
    rows = _read_jsonl(src)
    if len(rows) < _floor(cfg, "sections_min"):
        _die(f"sections: {len(rows)} rows < floor {_floor(cfg, 'sections_min')}")

    # Build parent->children from has_subsection edges (filter out other relations).
    children: dict[str, list[str]] = {}
    parent_of: dict[str, str] = {}
    n_subsection_edges = 0
    for e in _read_jsonl(edges_src):
        if e.get("relation") != "has_subsection":
            continue
        s, t = e.get("source"), e.get("target")
        if s is None or t is None:
            continue
        children.setdefault(s, []).append(t)
        parent_of[t] = s
        n_subsection_edges += 1

    known = {r.get("section_id") for r in rows}
    out = []
    dangling = 0
    for r in rows:
        _require_fields(r, ["section_id", "title"], "sections")
        sid = r["section_id"]
        kids = children.get(sid, [])
        # flag children that point at unknown sections (don't drop — record)
        dangling += sum(1 for k in kids if k not in known)
        out.append({
            "section_id": sid,
            "clause_id": r.get("clause_id", ""),
            "title": r.get("title"),
            "level": r.get("level"),
            "parent_section_id": parent_of.get(sid, r.get("parent_clause_id")),
            "children": kids,
            "pages": r.get("pages") or [],
        })
    return out, {
        "count": len(out),
        "has_subsection_edges": n_subsection_edges,
        "dangling_child_refs": dangling,
        "source": str(src),
        "edges_source": str(edges_src),
    }


def normalize_tables(cfg: Config) -> tuple[list[dict], dict]:
    """Phase-1 tables -> table_id, caption, summary, header, ORDERED rows, section_id."""
    src = cfg.require_file("goal1_inputs.files.tables")
    rows = _read_jsonl(src)
    if len(rows) < _floor(cfg, "tables_min"):
        _die(f"tables: {len(rows)} rows < floor {_floor(cfg, 'tables_min')}")

    out, empty_rows = [], 0
    for r in rows:
        _require_fields(r, ["table_id", "header", "rows"], "tables")
        # preserve row order exactly; normalize each row to a plain cell list
        ordered = []
        for row in r.get("rows") or []:
            cells = row.get("cells") if isinstance(row, dict) else row
            ordered.append({"cells": cells or []})
        if not ordered:
            empty_rows += 1
        out.append({
            "table_id": r["table_id"],
            "caption": r.get("caption"),
            "caption_number": r.get("caption_number"),  # e.g. "Table 1" / "Table B.10"; needed to resolve numeric table_refs
            "summary": r.get("summary"),
            "header": r.get("header") or [],
            "rows": ordered,
            "section_id": r.get("section_id"),
        })
    return out, {"count": len(out), "with_no_rows": empty_rows, "source": str(src)}


def normalize_figures(cfg: Config) -> tuple[list[dict], dict]:
    """Phase-1 figures -> figure_id, caption, section_id, detailed_description (image-as-text)."""
    src = cfg.require_file("goal1_inputs.files.figures")
    rows = _read_jsonl(src)
    if len(rows) < _floor(cfg, "figures_min"):
        _die(f"figures: {len(rows)} rows < floor {_floor(cfg, 'figures_min')}")

    out, empty_desc = [], 0
    for r in rows:
        _require_fields(r, ["figure_id"], "figures")
        desc = r.get("detailed_description") or ""
        if not desc.strip():
            empty_desc += 1
        out.append({
            "figure_id": r["figure_id"],
            "caption": r.get("caption"),
            "caption_number": r.get("caption_number"),  # e.g. "Figure 5"; needed to resolve numeric figure_refs
            "section_id": r.get("section_id"),
            "detailed_description": desc,
        })
    return out, {"count": len(out), "with_empty_description": empty_desc, "source": str(src)}


def normalize_fsm(cfg: Config) -> tuple[list[dict], dict]:
    """
    Flatten the 4 per-mode FSM JSONs into one edge list.

    Each emitted edge:
      { mode, kind, from, to, from_label, to_label, evcc_refs, secc_refs, fsm_edge_id, ...extras }
    kind in {"entry","transition","exit","parallel_feature"}.

    Non-sequential transitions (e.g. optional_parallel_feature) have no from/to in
    the source; they are KEPT with kind="parallel_feature" + may_start_after, never dropped.
    """
    modes = cfg.get("world.modes")
    non_seq = set(cfg.get("fsm.non_sequential_types"))
    start_node = cfg.get("fsm.start_node")
    end_node = cfg.get("fsm.end_node")
    emit_markers = bool(cfg.get("fsm.emit_entry_exit_markers"))

    out: list[dict] = []
    per_mode: dict[str, dict] = {}
    fsm_states: dict[str, dict] = {}   # {mode: {"state_ids":[...], "state_labels":[...]}}

    for mode in modes:
        src = cfg.require_file(f"goal1_inputs.files.fsm.{mode}")
        try:
            d = json.loads(src.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            _die(f"FSM {mode}: malformed JSON: {e}")

        # id -> label map for human-readable resolution
        states = d.get("states") or []
        label_of = {s["id"]: s.get("label", s["id"]) for s in states if "id" in s}
        fsm_states[mode] = {
            "state_ids": [s["id"] for s in states if "id" in s],
            "state_labels": [s.get("label") for s in states if s.get("label")],
        }

        n_trans = n_parallel = 0

        # entry marker
        if emit_markers and d.get("entry_point"):
            ep = d["entry_point"]
            tgt = ep.get("target_state")
            out.append({
                "mode": mode, "kind": "entry", "fsm_edge_id": f"{mode}:entry",
                "from": start_node, "to": tgt, "from_label": start_node, "to_label": tgt,
                "evcc_refs": ep.get("evcc_refs") or [], "secc_refs": ep.get("secc_refs") or [],
            })

        for tr in d.get("transitions") or []:
            ttype = tr.get("type")
            base = {
                "mode": mode,
                "fsm_edge_id": f"{mode}:{tr.get('id')}",
                "evcc_refs": tr.get("evcc_refs") or [],
                "secc_refs": tr.get("secc_refs") or [],
            }
            if "label" in tr:
                base["label"] = tr["label"]
            if "note" in tr:
                base["note"] = tr["note"]

            if ttype in non_seq or "from" not in tr or "to" not in tr:
                # parallel/optional feature — no sequential from/to
                n_parallel += 1
                base.update({
                    "kind": "parallel_feature",
                    "from": None, "to": None,
                    "from_label": None,
                    "to_label": label_of.get(tr.get("to"), tr.get("to")),
                    "type": ttype,
                    "may_start_after": tr.get("may_start_after"),
                    "services": tr.get("services") or [],
                })
            else:
                n_trans += 1
                f, t = tr["from"], tr["to"]
                base.update({
                    "kind": "transition",
                    "from": f, "to": t,
                    "from_label": label_of.get(f, f),
                    "to_label": label_of.get(t, t),
                })
            out.append(base)

        # exit marker
        if emit_markers and d.get("exit_point"):
            xp = d["exit_point"]
            srcst = xp.get("source_state")
            out.append({
                "mode": mode, "kind": "exit", "fsm_edge_id": f"{mode}:exit",
                "from": srcst, "to": end_node, "from_label": srcst, "to_label": end_node,
                "evcc_refs": xp.get("evcc_refs") or [], "secc_refs": xp.get("secc_refs") or [],
            })

        per_mode[mode] = {
            "states": len(states),
            "transitions": n_trans,
            "parallel_features": n_parallel,
            "source": str(src),
        }

    if len(per_mode) != _floor(cfg, "fsm_modes"):
        _die(f"FSM: expected {_floor(cfg,'fsm_modes')} modes, got {len(per_mode)}")
    if len(out) < _floor(cfg, "fsm_edges_min"):
        _die(f"FSM: {len(out)} total edges < floor {_floor(cfg, 'fsm_edges_min')}")

    return out, {"total_edges": len(out), "per_mode": per_mode, "fsm_states": fsm_states}


# ---------------------------------------------------------------------------
# verified data corrections (applied after normalize, before validate)
# ---------------------------------------------------------------------------
def apply_corrections(requirements: list[dict], fsm_edges: list[dict], cfg: Config) -> tuple[list[dict], list[dict], dict]:
    """
    Apply user-verified, provenance-carrying corrections from config.corrections:
      - requirement_id_remap: rewrite FSM refs from a corrupted id to the real id,
        and drop the empty phantom requirement entry (the real id already carries text).
      - known_absent_requirements: drop phantom requirement nodes for ids the user
        verified do NOT exist in the spec. Citing FSM edges are kept; their dangling
        citation is surfaced later as a WARNING by the integrity validator.
    Returns (corrected_requirements, corrected_fsm_edges, corrections_log).
    """
    remap: dict = cfg.get("corrections.requirement_id_remap", {}) or {}
    known_absent: dict = cfg.get("corrections.known_absent_requirements", {}) or {}

    req_ids = {r["id"] for r in requirements}

    # 1. rewrite FSM edge refs for any remapped (corrupted) id
    fsm_refs_rewritten = 0
    for e in fsm_edges:
        for key in ("evcc_refs", "secc_refs"):
            arr = e.get(key) or []
            if any(r in remap for r in arr):
                e[key] = [remap.get(r, r) for r in arr]
                fsm_refs_rewritten += sum(1 for r in arr if r in remap)

    # 2. drop phantom requirement entries (remap sources + known-absent)
    kept, phantom_dropped, absent_dropped, remap_target_missing = [], [], {}, []
    for r in requirements:
        rid = r["id"]
        if rid in remap:
            if remap[rid] in req_ids:
                phantom_dropped.append({
                    "id": rid, "remapped_to": remap[rid],
                    "had_normative": bool(r.get("normative_blocks")),
                    "reason": "OCR id corruption; real id carries the text",
                })
                continue
            remap_target_missing.append({"id": rid, "expected_target": remap[rid]})  # safety: keep it
        if rid in known_absent:
            absent_dropped[rid] = known_absent[rid]
            continue
        kept.append(r)

    log = {
        "requirement_id_remap": remap,
        "fsm_refs_rewritten": fsm_refs_rewritten,
        "phantom_requirements_dropped": phantom_dropped,
        "known_absent_requirements_dropped": absent_dropped,
        "remap_target_missing": remap_target_missing,
        "requirements_before": len(requirements),
        "requirements_after": len(kept),
    }
    return kept, fsm_edges, log


# ---------------------------------------------------------------------------
# driver
# ---------------------------------------------------------------------------
def main() -> None:
    cfg = load_config()
    print(f"[PHASE 0] project_root = {cfg.project_root}")
    print(f"[PHASE 0] config       = {cfg.config_path}")

    if not bool(cfg.get("fail_closed.abort_on_missing_input", True)):
        print("[PHASE 0] WARNING: abort_on_missing_input is disabled in config.")

    # ---- 1. NORMALIZE everything into memory (no writes yet) --------------
    print("\n[PHASE 0] normalizing inputs ...")
    requirements, req_stats = normalize_requirements(cfg)
    sections, sec_stats = normalize_sections(cfg)
    tables, tab_stats = normalize_tables(cfg)
    figures, fig_stats = normalize_figures(cfg)
    fsm_edges, fsm_stats = normalize_fsm(cfg)

    # ---- 1b. APPLY verified data corrections (remap + known-absent) -------
    requirements, fsm_edges, corrections_log = apply_corrections(requirements, fsm_edges, cfg)
    if corrections_log["phantom_requirements_dropped"] or corrections_log["known_absent_requirements_dropped"]:
        print(f"[PHASE 0]   corrections: remapped {corrections_log['fsm_refs_rewritten']} FSM ref(s); "
              f"dropped {len(corrections_log['phantom_requirements_dropped'])} phantom + "
              f"{len(corrections_log['known_absent_requirements_dropped'])} known-absent requirement(s)")

    datasets = {
        "requirements": (requirements, "outputs.phase0.requirements", req_stats),
        "sections":     (sections,     "outputs.phase0.sections",     sec_stats),
        "tables":       (tables,       "outputs.phase0.tables",       tab_stats),
        "figures":      (figures,      "outputs.phase0.figures",      fig_stats),
        "fsm_edges":    (fsm_edges,    "outputs.phase0.fsm_edges",    fsm_stats),
    }
    for name, (rows, _key, _stats) in datasets.items():
        if bool(cfg.get("fail_closed.abort_on_empty_output", True)) and not rows:
            _die(f"{name}: normalized output is empty")
        print(f"[PHASE 0]   {name:<13} {len(rows):>5} rows (in memory)")

    # ---- 2. REFERENTIAL-INTEGRITY validation (before any write) ----------
    issues, integ_summary = ([], {"errors": 0, "warnings": 0, "passed": True})
    if bool(cfg.get("integrity.enabled", True)):
        print("\n[PHASE 0] running referential-integrity checks ...")
        issues, integ_summary = validate(
            requirements=requirements, sections=sections, tables=tables,
            figures=figures, fsm_edges=fsm_edges,
            fsm_states=fsm_stats["fsm_states"], cfg=cfg,
        )
        print(f"[PHASE 0]   errors={integ_summary['errors']}  "
              f"warnings={integ_summary['warnings']}  by_type={integ_summary['by_type']}")
    else:
        print("\n[PHASE 0] WARNING: integrity checks DISABLED in config.")

    base_manifest = {
        "phase": 0,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "project_root": str(cfg.project_root),
        "config_path": str(cfg.config_path),
        "corrections": corrections_log,
        "integrity_checks": {"summary": integ_summary, "issues": issues},
    }

    # ---- 3. FAIL CLOSED on errors: write ONLY a diagnostics report -------
    if integ_summary.get("errors", 0) > 0 and bool(cfg.get("integrity.fail_on_error", True)):
        logs_dir = cfg.ensure_dir("outputs.logs_dir")
        report = logs_dir / "phase0_integrity_report.json"
        base_manifest["status"] = "FAILED_INTEGRITY"
        report.write_text(json.dumps(base_manifest, indent=2, ensure_ascii=False), encoding="utf-8")
        errs = [i for i in issues if i["severity"] == "error"]
        print("\n[PHASE 0] INTEGRITY FAILURES (no contract files written):")
        for i in errs[:25]:
            print("   - " + json.dumps(i))
        if len(errs) > 25:
            print(f"   ... and {len(errs) - 25} more")
        print(f"\n[PHASE 0] diagnostics -> {report}")
        _die(f"{len(errs)} integrity error(s). Resolve or add a config waiver "
             f"(integrity.*_waivers) with a reason. No partial outputs created.")

    # ---- 4. PASS: write the 5 contract files + manifest ------------------
    out_dir = cfg.ensure_dir("outputs.input_dir")
    print(f"\n[PHASE 0] integrity OK — writing contract to {out_dir}")
    manifest = dict(base_manifest)
    manifest["status"] = "OK"
    manifest["outputs"] = {}
    for name, (rows, out_key, stats) in datasets.items():
        dst = cfg.path(out_key)
        _write_jsonl(dst, rows)
        manifest["outputs"][name] = {"path": str(dst), "rows": len(rows), "stats": stats}
        print(f"[PHASE 0]   {name:<13} {len(rows):>5} rows -> {dst.name}")

    man_path = cfg.path("outputs.phase0.manifest")
    man_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n[PHASE 0] manifest     -> {man_path}")
    nwarn = integ_summary.get("warnings", 0)
    print(f"[PHASE 0] OK — contract complete, non-empty, referentially consistent "
          f"({nwarn} non-blocking warning(s)).")


if __name__ == "__main__":
    try:
        main()
    except (FileNotFoundError, ValueError, KeyError, TypeError) as exc:
        _die(f"{type(exc).__name__}: {exc}")
