#!/usr/bin/env python3
"""
Phase 1 — Structural accounting & conceptual grouping  (Goal 2A Model Checker)
==============================================================================

WHAT  Two deterministic artifacts + optional light LLM enrichment:
        1. unit_inventory.jsonl   — the CANONICAL complete universe: one row per
           requirement / section / table / table_row / figure. This is the
           coverage DENOMINATOR. Nothing is ever dropped from it.
        2. conceptual_units.jsonl — a structure-aware VIEW: one conceptual unit
           per section (built from the has_subsection tree + section_id /
           table_refs / figure_refs links), owning its direct requirements,
           tables, table_rows and figures. A `cu:__orphans__` catch-all owns any
           artifact whose section_id does not resolve, so coverage stays 100%.

WHY   Inventory makes silent omission impossible (Principle 1: account for
      everything). Structure-grouping fixes the old chunking failure where one
      concept spanned pages/tables/figures (Principle 2: structure, not chunks).

HOW   Deterministic core ALWAYS runs (inventory + grouping + a hard coverage
      self-check that fails closed if any inventory id is owned 0 or >1 times).
      The LLM step is LIGHT, OPTIONAL and NOT load-bearing: per content-bearing
      unit it proposes a short topic label (concurrently, bounded by
      llm.max_concurrency); validated, with a deterministic section-title
      fallback so every unit always has a usable label. Cross-section merge
      CANDIDATES are derived deterministically from real cross-references
      (evidence-grounded by construction) and gated behind phase1.merges.enabled.

IN    config.yaml -> outputs.phase0.*   (the Phase 0 normalized contract)
OUT   config.yaml -> outputs.phase1.*   (unit_inventory, conceptual_units, manifest)
LLM   light + optional (topic labels only); degrades to fallback if unreachable.

Run:  python phase1_structure.py        (paths come entirely from config.yaml)
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

# make `common` importable when run as a script from anywhere
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common.config import load_config, Config            # noqa: E402
from common.llm_client import LLMClient, LLMResult, estimate_tokens  # noqa: E402


ORPHAN_SECTION = "__orphan__"


# ---------------------------------------------------------------------------
# fail-closed io helpers (same posture as Phase 0)
# ---------------------------------------------------------------------------
def _die(msg: str) -> "NoReturn":  # type: ignore[name-defined]
    print(f"\n[PHASE 1 ABORT] {msg}", file=sys.stderr)
    sys.exit(1)


def _read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        _die(f"required Phase-0 input not found: {path}")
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
    if not rows:
        _die(f"{path.name}: empty (Phase 0 contract broken)")
    return rows


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------------------
# reference resolvers (requirements cite tables/figures by NUMBER, e.g. "1","5")
# ---------------------------------------------------------------------------
def _num(caption_number: str | None, prefix: str) -> str | None:
    if not caption_number:
        return None
    return re.sub(rf"^{prefix}\s+", "", caption_number).strip()


def build_ref_index(tables: list[dict], figures: list[dict]) -> dict:
    table_by_num: dict[str, str] = {}
    for t in tables:
        n = _num(t.get("caption_number"), "Table")
        if n and n not in table_by_num:
            table_by_num[n] = t["table_id"]
    figure_by_num: dict[str, str] = {}
    for f in figures:
        n = _num(f.get("caption_number"), "Figure")
        if n and n not in figure_by_num:
            figure_by_num[n] = f["figure_id"]
    return {
        "table_by_num": table_by_num,
        "figure_by_num": figure_by_num,
        "table_ids": {t["table_id"] for t in tables},
        "figure_ids": {f["figure_id"] for f in figures},
    }


def _resolve_table_ref(ref: str, idx: dict) -> str | None:
    if ref in idx["table_ids"]:
        return ref
    return idx["table_by_num"].get(ref)


def _resolve_figure_ref(ref: str, idx: dict) -> str | None:
    if ref in idx["figure_ids"]:
        return ref
    return idx["figure_by_num"].get(ref)


# ---------------------------------------------------------------------------
# relevance scan (drives the fail-closed high-relevance gate downstream)
# ---------------------------------------------------------------------------
def _relevance(text: str, keywords: list[str]) -> list[str]:
    if not text:
        return []
    low = text.lower()
    return sorted({k for k in keywords if k and k in low})


# ---------------------------------------------------------------------------
# STEP 1 — canonical inventory (the coverage denominator)
# ---------------------------------------------------------------------------
def build_inventory(reqs, sections, tables, figures, kw, sec_ids) -> tuple[list[dict], dict]:
    inv: list[dict] = []
    counts = Counter()

    # sections
    for s in sections:
        sid = s["section_id"]
        terms = _relevance(s.get("title") or "", kw)
        inv.append({
            "unit_id": sid, "unit_type": "section",
            "section_id": sid, "title_or_caption": s.get("title"),
            "modes": [], "level": s.get("level"),
            "parent_section_id": s.get("parent_section_id"),
            "n_children": len(s.get("children") or []),
            "high_relevance": bool(terms), "relevance_terms": terms,
        })
        counts["section"] += 1

    # requirements
    for r in reqs:
        sid = r.get("section_id")
        norm = r.get("normative_blocks") or []
        terms = _relevance(" ".join(norm) + " " + " ".join(r.get("modes") or []), kw)
        inv.append({
            "unit_id": r["id"], "unit_type": "requirement",
            "section_id": sid if sid in sec_ids else None,
            "raw_section_id": sid,
            "title_or_caption": (norm[0][:120] if norm else None),
            "modes": r.get("modes") or [],
            "has_normative": bool(norm),
            "n_table_refs": len(r.get("table_refs") or []),
            "n_figure_refs": len(r.get("figure_refs") or []),
            "high_relevance": bool(terms), "relevance_terms": terms,
        })
        counts["requirement"] += 1

    # tables + table_rows
    for t in tables:
        tid = t["table_id"]
        sid = t.get("section_id")
        head = " ".join(str(c) for c in (t.get("header") or []))
        terms = _relevance(" ".join(filter(None, [t.get("caption"), t.get("summary"), head])), kw)
        rows = t.get("rows") or []
        inv.append({
            "unit_id": tid, "unit_type": "table",
            "section_id": sid if sid in sec_ids else None, "raw_section_id": sid,
            "title_or_caption": t.get("caption") or t.get("summary"),
            "caption_number": t.get("caption_number"),
            "modes": [], "n_rows": len(rows),
            "high_relevance": bool(terms), "relevance_terms": terms,
        })
        counts["table"] += 1
        for i, row in enumerate(rows):
            cells = row.get("cells") if isinstance(row, dict) else row
            cell_txt = " ".join(str(c) for c in (cells or []))
            rterms = _relevance(cell_txt, kw)
            inv.append({
                "unit_id": f"{tid}#row{i}", "unit_type": "table_row",
                "section_id": sid if sid in sec_ids else None, "raw_section_id": sid,
                "parent_table_id": tid, "row_index": i,
                "title_or_caption": cell_txt[:120], "modes": [],
                "high_relevance": bool(rterms), "relevance_terms": rterms,
            })
            counts["table_row"] += 1

    # figures
    for f in figures:
        fid = f["figure_id"]
        sid = f.get("section_id")
        desc = f.get("detailed_description") or ""
        terms = _relevance(" ".join(filter(None, [f.get("caption"), desc])), kw)
        inv.append({
            "unit_id": fid, "unit_type": "figure",
            "section_id": sid if sid in sec_ids else None, "raw_section_id": sid,
            "title_or_caption": f.get("caption"),
            "caption_number": f.get("caption_number"),
            "modes": [], "has_description": bool(desc.strip()),
            "high_relevance": bool(terms), "relevance_terms": terms,
        })
        counts["figure"] += 1

    # inventory ids must be globally unique (namespaces shouldn't collide)
    dup = [u for u, n in Counter(x["unit_id"] for x in inv).items() if n > 1]
    if dup:
        _die(f"inventory has {len(dup)} duplicate unit_id(s), e.g. {dup[:5]}")

    return inv, dict(counts)


# ---------------------------------------------------------------------------
# STEP 2 — conceptual units (structure-aware VIEW; one per section + orphan)
# ---------------------------------------------------------------------------
def _subtree(sid: str, children_of: dict[str, list[str]]) -> list[str]:
    """All descendant section ids via has_subsection (BFS), excluding self."""
    out, stack, seen = [], list(children_of.get(sid, [])), set()
    while stack:
        c = stack.pop()
        if c in seen:
            continue
        seen.add(c)
        out.append(c)
        stack.extend(children_of.get(c, []))
    return out


def build_conceptual_units(reqs, sections, tables, figures, ref_idx, kw) -> tuple[list[dict], dict]:
    sec_by_id = {s["section_id"]: s for s in sections}
    children_of = {s["section_id"]: (s.get("children") or []) for s in sections}

    # group owned artifacts by their (resolved) section
    owned_reqs = defaultdict(list)
    owned_tables = defaultdict(list)
    owned_figs = defaultdict(list)
    table_rows_of = defaultdict(list)   # table_id -> [row unit ids]

    for t in tables:
        tid = t["table_id"]
        table_rows_of[tid] = [f"{tid}#row{i}" for i in range(len(t.get("rows") or []))]

    def sec_or_orphan(sid):
        return sid if sid in sec_by_id else ORPHAN_SECTION

    for r in reqs:
        owned_reqs[sec_or_orphan(r.get("section_id"))].append(r)
    for t in tables:
        owned_tables[sec_or_orphan(t.get("section_id"))].append(t)
    for f in figures:
        owned_figs[sec_or_orphan(f.get("section_id"))].append(f)

    # which sections get a conceptual unit: ALL real sections (so every section
    # inventory row is owned) + an orphan unit iff any artifact is orphaned.
    cu_sections = list(sec_by_id.keys())
    has_orphans = bool(owned_reqs[ORPHAN_SECTION] or owned_tables[ORPHAN_SECTION] or owned_figs[ORPHAN_SECTION])

    units: list[dict] = []

    def make_unit(sid: str) -> dict:
        is_orphan = sid == ORPHAN_SECTION
        sec = None if is_orphan else sec_by_id[sid]
        rqs = owned_reqs.get(sid, [])
        tbs = owned_tables.get(sid, [])
        fgs = owned_figs.get(sid, [])

        member_req_ids = [r["id"] for r in rqs]
        member_tab_ids = [t["table_id"] for t in tbs]
        member_fig_ids = [f["figure_id"] for f in fgs]
        member_row_ids = [rid for t in tbs for rid in table_rows_of[t["table_id"]]]

        # owned inventory ids = the section row itself (if real) + all artifacts + rows
        owned_ids = list(member_req_ids) + list(member_tab_ids) + list(member_row_ids) + list(member_fig_ids)
        if not is_orphan:
            owned_ids.append(sid)  # the section unit row

        # cross-section LINKS: tables/figures referenced by owned reqs but owned elsewhere
        linked_tables, linked_figures = set(), set()
        own_tab_set, own_fig_set = set(member_tab_ids), set(member_fig_ids)
        for r in rqs:
            for ref in (r.get("table_refs") or []):
                rid = _resolve_table_ref(ref, ref_idx)
                if rid and rid not in own_tab_set:
                    linked_tables.add(rid)
            for ref in (r.get("figure_refs") or []):
                rid = _resolve_figure_ref(ref, ref_idx)
                if rid and rid not in own_fig_set:
                    linked_figures.add(rid)

        modes = sorted({m for r in rqs for m in (r.get("modes") or [])})
        # high relevance if any owned artifact is high-relevance
        hi = any(
            _relevance(t, kw)
            for t in (
                [" ".join(r.get("normative_blocks") or []) for r in rqs]
                + [(t.get("caption") or "") + " " + (t.get("summary") or "") for t in tbs]
                + [(f.get("caption") or "") + " " + (f.get("detailed_description") or "") for f in fgs]
                + ([sec.get("title") or ""] if sec else [])
            )
        )
        content_bearing = bool(rqs or tbs or fgs)

        title = "ORPHANED ARTIFACTS (section_id did not resolve)" if is_orphan else sec.get("title")
        return {
            "cu_id": "cu:__orphans__" if is_orphan else f"cu:{sid}",
            "section_id": None if is_orphan else sid,
            "section_title": title,
            "level": None if is_orphan else sec.get("level"),
            "parent_section_id": None if is_orphan else sec.get("parent_section_id"),
            "subtree_section_ids": [] if is_orphan else _subtree(sid, children_of),
            "members": {
                "section": None if is_orphan else sid,
                "requirements": member_req_ids,
                "tables": member_tab_ids,
                "table_rows": member_row_ids,
                "figures": member_fig_ids,
            },
            "owned_unit_ids": owned_ids,
            "linked_tables": sorted(linked_tables),
            "linked_figures": sorted(linked_figures),
            "modes": modes,
            "high_relevance": hi,
            "content_bearing": content_bearing,
            "n_members": len(owned_ids),
            # filled by the LLM step (or fallback)
            "topic_label": None,
            "topic_source": "none",
            "topic_keywords": [],
        }

    for sid in cu_sections:
        units.append(make_unit(sid))
    if has_orphans:
        units.append(make_unit(ORPHAN_SECTION))

    stats = {
        "conceptual_units": len(units),
        "content_bearing_units": sum(1 for u in units if u["content_bearing"]),
        "empty_units": sum(1 for u in units if not u["content_bearing"]),
        "high_relevance_units": sum(1 for u in units if u["high_relevance"]),
        "orphan_unit": has_orphans,
    }
    return units, stats


# ---------------------------------------------------------------------------
# STEP 3 — hard coverage self-check (fail-closed): every inventory id owned ONCE
# ---------------------------------------------------------------------------
def verify_coverage(inventory: list[dict], units: list[dict]) -> dict:
    inv_ids = {u["unit_id"] for u in inventory}
    owner_count = Counter()
    for cu in units:
        for uid in cu["owned_unit_ids"]:
            owner_count[uid] += 1

    owned = set(owner_count)
    missing = sorted(inv_ids - owned)          # in inventory, owned by no CU
    extra = sorted(owned - inv_ids)            # owned but not in inventory (bug)
    multi = sorted([u for u, n in owner_count.items() if n > 1])  # owned twice

    if missing or extra or multi:
        _die(
            "coverage invariant violated (every inventory id must be owned by "
            f"exactly one conceptual unit):\n"
            f"  not-owned : {len(missing)} e.g. {missing[:5]}\n"
            f"  owned-not-in-inventory : {len(extra)} e.g. {extra[:5]}\n"
            f"  owned-more-than-once   : {len(multi)} e.g. {multi[:5]}"
        )
    return {
        "inventory_ids": len(inv_ids),
        "owned_ids": len(owned),
        "owned_exactly_once": True,
        "missing": 0, "extra": 0, "multi_owned": 0,
    }


# ---------------------------------------------------------------------------
# STEP 4 — LIGHT LLM topic labels (optional, concurrent, validated, fallback)
# ---------------------------------------------------------------------------
def _label_prompt(cu: dict, reqs_by_id: dict, tables_by_id: dict, figs_by_id: dict, budget: int) -> list[dict]:
    title = cu.get("section_title") or "(untitled section)"
    lines = [f"Section: {title}"]
    if cu.get("modes"):
        lines.append(f"Modes: {', '.join(cu['modes'])}")
    for rid in cu["members"]["requirements"][:8]:
        norm = (reqs_by_id.get(rid, {}).get("normative_blocks") or [])
        if norm:
            lines.append(f"- [{rid}] {norm[0][:180]}")
    for tid in cu["members"]["tables"][:4]:
        cap = tables_by_id.get(tid, {}).get("caption") or tables_by_id.get(tid, {}).get("summary")
        if cap:
            lines.append(f"- (table) {cap[:120]}")
    for fid in cu["members"]["figures"][:4]:
        cap = figs_by_id.get(fid, {}).get("caption")
        if cap:
            lines.append(f"- (figure) {cap[:120]}")
    body = "\n".join(lines)
    # keep the prompt within budget (cheap char-based truncation)
    while estimate_tokens(body) > budget and len(lines) > 2:
        lines.pop()
        body = "\n".join(lines)
    system = (
        "You label sections of the ISO 15118-20 EV-charging spec for a security "
        "model checker. Given a section and sample requirements, return a short, "
        "specific topic label (<=8 words) and 2-5 lowercase keywords. "
        'Reply with STRICT JSON only: {"topic_label": str, "topic_keywords": [str]}.'
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": body}]


def enrich_topic_labels(units: list[dict], reqs, tables, figures, client: LLMClient, cfg: Config) -> dict:
    fallback_only = {"used_llm": False, "labeled": 0, "fallback": 0, "rejected": 0, "reason": ""}

    def apply_fallback(cu):
        cu["topic_label"] = (cu.get("section_title") or "Untitled section").strip()[:cfg.get("phase1.llm.max_label_chars", 80)]
        cu["topic_source"] = "fallback:section_title"

    phase1_llm_on = bool(cfg.get("phase1.llm.enabled", False))
    if not phase1_llm_on:
        for cu in units:
            apply_fallback(cu)
        fallback_only["fallback"] = len(units)
        fallback_only["reason"] = "phase1.llm.enabled=false"
        return fallback_only

    usable, reason = client.availability()
    if usable and bool(cfg.get("llm.health_check", True)):
        ok, msg = client.health_check()
        usable, reason = ok, msg
    if not usable:
        require = bool(cfg.get("phase1.llm.require", False))
        if require:
            _die(f"phase1.llm.require=true but LLM unusable: {reason}")
        for cu in units:
            apply_fallback(cu)
        fallback_only["fallback"] = len(units)
        fallback_only["reason"] = f"LLM unusable ({reason}); degraded to fallback (not load-bearing)"
        return fallback_only

    reqs_by_id = {r["id"]: r for r in reqs}
    tables_by_id = {t["table_id"]: t for t in tables}
    figs_by_id = {f["figure_id"]: f for f in figures}
    budget = int(cfg.get("llm.prompt_token_budget", 5200))
    max_chars = int(cfg.get("phase1.llm.max_label_chars", 80))
    by_id = {cu["cu_id"]: cu for cu in units}

    # only content-bearing units are worth labeling; empty sections -> fallback
    targets = [cu for cu in units if cu["content_bearing"]]
    for cu in units:
        if not cu["content_bearing"]:
            apply_fallback(cu)

    labeled = rejected = 0

    def handle(res: LLMResult):
        nonlocal labeled, rejected
        cu = by_id[res.key]
        if res.ok and isinstance(res.parsed, dict):
            label = str(res.parsed.get("topic_label") or "").strip()
            if label and len(label) <= max_chars:
                cu["topic_label"] = label
                cu["topic_source"] = "llm"
                kws = res.parsed.get("topic_keywords") or []
                cu["topic_keywords"] = [str(k).lower()[:40] for k in kws][:5] if isinstance(kws, list) else []
                labeled += 1
                return
        rejected += 1
        apply_fallback(cu)  # validation failed -> deterministic fallback

    concurrent = bool(cfg.get("phase1.llm.label_concurrently", True))
    if concurrent:
        client.map_chat(
            targets,
            build_messages=lambda cu: _label_prompt(cu, reqs_by_id, tables_by_id, figs_by_id, budget),
            key_of=lambda cu: cu["cu_id"],
            json_mode=True, on_result=handle,
        )
    else:
        for cu in targets:
            handle(client.chat(_label_prompt(cu, reqs_by_id, tables_by_id, figs_by_id, budget),
                               key=cu["cu_id"], json_mode=True))

    return {"used_llm": True, "labeled": labeled,
            "fallback": len(units) - labeled, "rejected": rejected, "reason": reason}


# ---------------------------------------------------------------------------
# STEP 5 — deterministic, evidence-grounded cross-section merge CANDIDATES
# (gated by phase1.merges.enabled; inventory + per-section CUs are unaffected)
# ---------------------------------------------------------------------------
def propose_merges(units: list[dict], cfg: Config) -> tuple[list[dict], dict]:
    if not bool(cfg.get("phase1.merges.enabled", False)):
        return [], {"enabled": False, "proposed": 0, "rejected": 0}

    max_units = int(cfg.get("phase1.merges.max_units_per_merge", 4))
    max_members = int(cfg.get("phase1.merges.max_members_per_merge", 60))

    # map an owned table/figure id -> the cu that owns it (for cross-ref evidence)
    owner_of: dict[str, str] = {}
    for cu in units:
        for tid in cu["members"]["tables"]:
            owner_of[tid] = cu["cu_id"]
        for fid in cu["members"]["figures"]:
            owner_of[fid] = cu["cu_id"]

    by_id = {cu["cu_id"]: cu for cu in units}
    edges = defaultdict(list)  # frozenset(pair) -> [evidence]
    for cu in units:
        for tid in cu["linked_tables"]:
            other = owner_of.get(tid)
            if other and other != cu["cu_id"]:
                edges[frozenset((cu["cu_id"], other))].append({"via": "table", "ref": tid})
        for fid in cu["linked_figures"]:
            other = owner_of.get(fid)
            if other and other != cu["cu_id"]:
                edges[frozenset((cu["cu_id"], other))].append({"via": "figure", "ref": fid})

    proposals, rejected = [], 0
    for pair, evid in edges.items():
        cu_ids = sorted(pair)
        members = sum(by_id[c]["n_members"] for c in cu_ids)
        ok = len(cu_ids) <= max_units and members <= max_members and bool(evid)
        rec = {
            "merge_id": "merge:" + "+".join(c.replace("cu:", "") for c in cu_ids),
            "cu_ids": cu_ids,
            "cross_ref_evidence": evid,
            "combined_members": members,
            "accepted": ok,
            "reject_reason": None if ok else (
                "too_many_members" if members > max_members else "too_many_units"),
        }
        if not ok:
            rejected += 1
        proposals.append(rec)
    return proposals, {"enabled": True, "proposed": sum(1 for p in proposals if p["accepted"]),
                       "rejected": rejected, "candidates": len(proposals)}


# ---------------------------------------------------------------------------
# driver
# ---------------------------------------------------------------------------
def main() -> None:
    cfg = load_config()
    print(f"[PHASE 1] project_root = {cfg.project_root}")
    print(f"[PHASE 1] config       = {cfg.config_path}")

    # ---- load Phase 0 contract ----
    reqs = _read_jsonl(cfg.path("outputs.phase0.requirements"))
    sections = _read_jsonl(cfg.path("outputs.phase0.sections"))
    tables = _read_jsonl(cfg.path("outputs.phase0.tables"))
    figures = _read_jsonl(cfg.path("outputs.phase0.figures"))
    print(f"[PHASE 1] loaded: {len(reqs)} reqs, {len(sections)} sections, "
          f"{len(tables)} tables, {len(figures)} figures")

    kw = [k.lower() for k in cfg.get("fail_closed.high_relevance_keywords", [])]
    sec_ids = {s["section_id"] for s in sections}
    ref_idx = build_ref_index(tables, figures)

    # ---- STEP 1: inventory ----
    inventory, inv_counts = build_inventory(reqs, sections, tables, figures, kw, sec_ids)
    print(f"[PHASE 1] inventory: {len(inventory)} units {inv_counts}")

    # ---- STEP 2: conceptual units ----
    units, cu_stats = build_conceptual_units(reqs, sections, tables, figures, ref_idx, kw)
    print(f"[PHASE 1] conceptual units: {cu_stats}")

    # ---- STEP 3: hard coverage self-check (fail-closed) ----
    coverage = verify_coverage(inventory, units)
    print(f"[PHASE 1] coverage OK: {coverage['owned_ids']}/{coverage['inventory_ids']} "
          f"inventory ids owned exactly once")

    # ---- STEP 4: optional LLM topic labels ----
    client = LLMClient(cfg)
    label_stats = enrich_topic_labels(units, reqs, tables, figures, client, cfg)
    print(f"[PHASE 1] topic labels: {label_stats}")

    # ---- STEP 5: optional merge candidates ----
    merges, merge_stats = propose_merges(units, cfg)
    print(f"[PHASE 1] merges: {merge_stats}")

    # ---- WRITE outputs ----
    inv_path = cfg.path("outputs.phase1.unit_inventory")
    cu_path = cfg.path("outputs.phase1.conceptual_units")
    _write_jsonl(inv_path, inventory)
    _write_jsonl(cu_path, units)

    manifest = {
        "phase": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "project_root": str(cfg.project_root),
        "inputs": {
            "requirements": str(cfg.path("outputs.phase0.requirements")),
            "sections": str(cfg.path("outputs.phase0.sections")),
            "tables": str(cfg.path("outputs.phase0.tables")),
            "figures": str(cfg.path("outputs.phase0.figures")),
        },
        "inventory": {"path": str(inv_path), "total": len(inventory), "by_type": inv_counts},
        "conceptual_units": {"path": str(cu_path), **cu_stats},
        "coverage_self_check": coverage,
        "llm_topic_labels": label_stats,
        "merge_candidates": {"stats": merge_stats, "proposals": merges},
        "status": "OK",
    }
    man_path = cfg.path("outputs.phase1.manifest")
    man_path.parent.mkdir(parents=True, exist_ok=True)
    man_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\n[PHASE 1]   unit_inventory   -> {inv_path}  ({len(inventory)} rows)")
    print(f"[PHASE 1]   conceptual_units -> {cu_path}  ({len(units)} rows)")
    print(f"[PHASE 1]   manifest         -> {man_path}")
    print(f"[PHASE 1] OK — inventory canonical, every id owned once, "
          f"{cu_stats['content_bearing_units']} content-bearing units.")


if __name__ == "__main__":
    try:
        main()
    except (FileNotFoundError, ValueError, KeyError, TypeError) as exc:
        _die(f"{type(exc).__name__}: {exc}")
