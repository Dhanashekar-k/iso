#!/usr/bin/env python3
"""
Phase 2 — Disposition & grounded fact extraction  (Goal 2A Model Checker)
========================================================================

WHAT  The ONE heavy-LLM step. Per conceptual unit (Phase 1), the LLM PROPOSES a
      disposition for each member unit and extracts typed, evidence-quoted facts
      for the units that enter the model. Deterministic validators (phase2/
      schemas.py) GATE everything; the LLM never has the final say.

WHY   This is the "what stays / what goes" decision and the only place the LLM does
      heavy lifting — everything downstream (Phase 3+) is deterministic. The IR's
      trustworthiness is set here, so the output is gated and fail-closed.

HOW   1. Build one TASK per (conceptual unit, token-budgeted member batch); run them
         CONCURRENTLY (bounded by llm.max_concurrency). Tasks are independent.
      2. Parse each strict-JSON reply; validate every fact (substring grounding +
         finite domains + no raw bytes + decomposed guards); apply the OUT_OF_SCOPE
         high-relevance guard. Any failure -> NEEDS_REVIEW / quarantine.
      3. Build the disposition ledger by iterating unit_inventory, so 100% coverage
         (each id exactly once) is structural — an LLM omission becomes a
         NEEDS_REVIEW row, never a missing one.
      4. FAIL CLOSED: a high-relevance NEEDS_REVIEW on a CONTENT unit -> status
         FAILED_DISPOSITION and non-zero exit (Phase 3 must refuse such input).

      OFFLINE STUB (phase2.offline_stub.enabled): fabricate deterministic,
      NON-AUTHORITATIVE dispositions/facts from real spec substrings so Phases 2..5
      can be exercised BEFORE the LLM endpoint is reserved. Never use for claims.

IN    config.yaml -> outputs.phase1.* (inventory + conceptual units) and
      outputs.phase0.* (requirement/table/figure text for grounding).
OUT   config.yaml -> outputs.phase2.* (disposition_ledger, facts/*, llm_raw, manifest)
LLM   heavy + gated (or offline stub). Prompts: phase2/prompts.py. Validators: schemas.py.

Run:  python phase2/phase2_disposition.py        (paths/policy come from config.yaml)
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

# make `common` and the sibling phase2 modules importable when run from anywhere
_THIS = Path(__file__).resolve()
sys.path.insert(0, str(_THIS.parent.parent))   # model_checker/  -> common.*
sys.path.insert(0, str(_THIS.parent))          # phase2/         -> schemas, prompts
from common.config import load_config, Config            # noqa: E402
from common.llm_client import LLMClient, LLMResult        # noqa: E402
import schemas as S                                        # noqa: E402
import prompts as P                                        # noqa: E402


# ---------------------------------------------------------------------------
# fail-closed io helpers (same posture as Phase 0 / Phase 1)
# ---------------------------------------------------------------------------
def _die(msg: str) -> "NoReturn":  # type: ignore[name-defined]
    print(f"\n[PHASE 2 ABORT] {msg}", file=sys.stderr)
    sys.exit(1)


def _read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        _die(f"required input not found: {path} (run the previous phase first)")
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
        _die(f"{path.name}: empty (previous-phase contract broken)")
    return rows


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------------------
# policy + context assembly
# ---------------------------------------------------------------------------
def _make_policy(cfg: Config) -> S.Policy:
    # assert the code-level vocab matches the config (single source of truth)
    cfg_disp = set(cfg.get("dispositions.classes", []))
    if cfg_disp and cfg_disp != S.DISPOSITIONS:
        _die(f"dispositions.classes in config {sorted(cfg_disp)} != code vocab "
             f"{sorted(S.DISPOSITIONS)} — reconcile before running")
    return S.Policy(
        require_substring_grounding=bool(cfg.get("phase2.evidence.require_substring_grounding", True)),
        normalize_whitespace=bool(cfg.get("phase2.evidence.normalize_whitespace", True)),
        min_quote_chars=int(cfg.get("phase2.evidence.min_quote_chars", 12)),
        element_wise_grounding=bool(cfg.get("phase2.evidence.element_wise_grounding", True)),
        element_min_grounding_chars=int(cfg.get("phase2.evidence.element_min_grounding_chars", 3)),
        schema_must_be_in_scope=bool(cfg.get("phase2.gating.schema_must_be_in_scope", True)),
        out_of_scope_min_reason_chars=int(cfg.get("phase2.gating.out_of_scope_min_reason_chars", 40)),
        generic_reasons=tuple(cfg.get("phase2.gating.generic_reasons", []) or []),
        llm_judged_unit_types=tuple(cfg.get("phase2.gating.llm_judged_unit_types",
                                            ["requirement", "table", "figure"])),
        world_modes=tuple(cfg.get("world.modes", ["AC", "DC", "WPT", "ACDP"])),
        secc_subpredicates=tuple(cfg.get("secc_subpredicates", []) or []),
    )


# ---------------------------------------------------------------------------
# task construction (one per conceptual-unit member batch)
# ---------------------------------------------------------------------------
# --- cross-reference parsing (Phase-2 context assembly) ---------------------
# Phase-0 only records table_refs / figure_refs. Requirement->requirement refs and
# Annex-by-name refs are NOT structured anywhere, so we parse them out of the
# requirement body here. Tolerate an OCR space and leading zeros after the dash, so
# "V2G20- 033" / "V2G20-33" both resolve to canonical "V2G20-033".
_REQ_ID_RE = re.compile(r"V2G20-\s?0*(\d+)")
_ANNEX_RE = re.compile(r"\bAnnex\s+([A-Z])\b")
# Per-batch caps so one verbose requirement cannot crowd out the global linked budget
# (build_user_content still truncates the final list to MAX_LINKED_UNITS).
MAX_REQ_XREFS_PER_BATCH = 6
MAX_ANNEX_UNITS_PER_REF = 6


def _build_ref_maps(ctx: P.PromptContext) -> tuple[dict, dict, dict, dict]:
    """Build the resolver maps Phase-2 context assembly needs:
      tmap/fmap : citation number ('69', 'B.10') -> canonical table/figure unit id
                  (mirrors the Phase-0 integrity resolver).
      annex     : annex letter ('B') -> [unit ids of that annex's tables then figures],
                  derived from caption numbers like 'Table B.3' / 'Figure H.7'.
      req_index : requirement number (int, leading zeros stripped) -> canonical req id,
                  so a 'V2G20-2349' mention in prose resolves to the req unit.
    """
    tmap, fmap = {}, {}
    annex_tabs: dict[str, list] = defaultdict(list)
    annex_figs: dict[str, list] = defaultdict(list)
    req_index: dict = {}
    for rid in ctx.reqs:
        m = re.fullmatch(r"V2G20-0*(\d+)", rid)
        if m:
            req_index.setdefault(int(m.group(1)), rid)
    for tid, t in ctx.tables.items():
        cn = str(t.get("caption_number") or "")
        if cn.lower().startswith("table "):
            num = cn[6:].strip()
            tmap[num] = tid
            am = re.match(r"([A-Z])\.", num)        # 'B.3' -> annex B (plain '69' -> no match)
            if am:
                annex_tabs[am.group(1)].append((num, tid))
    for fid, f in ctx.figs.items():
        cn = str(f.get("caption_number") or "")
        if cn.lower().startswith("figure "):
            num = cn[7:].strip()
            fmap[num] = fid
            am = re.match(r"([A-Z])\.", num)
            if am:
                annex_figs[am.group(1)].append((num, fid))
    annex: dict[str, list] = {}
    for letter in set(annex_tabs) | set(annex_figs):
        annex[letter] = ([tid for _, tid in sorted(annex_tabs.get(letter, []))]
                         + [fid for _, fid in sorted(annex_figs.get(letter, []))])
    return tmap, fmap, annex, req_index


def _member_text(ctx: P.PromptContext, uid: str) -> str:
    """All readable text of a batch member (requirement body, or a table's caption +
    summary + header + cells, or a figure's caption + description). Used to parse
    requirement-> and Annex-> references, since a schema TABLE/FIGURE can cite 'Annex A'
    or 'V2G20-N' just like a requirement, and Phase-0 only structures table_refs/figure_refs.
    """
    if uid in ctx.reqs:
        return " ".join((ctx.reqs[uid].get("normative_blocks") or []))
    if uid in ctx.tables:
        t = ctx.tables[uid]
        parts = [t.get("caption") or "", t.get("summary") or ""]
        parts += [str(c) for c in (t.get("header") or [])]
        for row in (t.get("rows") or []):
            cells = row.get("cells") if isinstance(row, dict) else row
            parts.append(" ".join(str(c) for c in (cells or [])))
        return " ".join(p for p in parts if p)
    if uid in ctx.figs:
        f = ctx.figs[uid]
        return " ".join(p for p in [f.get("caption") or "", f.get("detailed_description") or ""] if p)
    return ""


def _xrefs_for_batch(batch: list[str], ctx: P.PromptContext,
                     tmap: dict, fmap: dict, annex: dict, req_index: dict,
                     enum_groups: list[list[str]], cu_member_reqs: list[str]) -> list[str]:
    """Resolve, in priority order, the context a batch's requirements depend on but that
    lives outside the batch. The model needs to SEE this to fill a domain/field it would
    otherwise mark NEEDS_REVIEW. Returned read-only (the model grounds its quote in the
    member requirement; referenced units only populate finite values).

    Priority (most specific first; build_user_content truncates to MAX_LINKED_UNITS):
      1. explicitly cited Table N / Figure N (Phase-0 structured refs)
      2. requirement->requirement refs parsed from the body ('as defined in V2G20-2349')
      3. declared enum / multi-requirement groups (config: complementary values split
         across sibling requirements, e.g. the per-mode ProtocolNamespace set)
      4. Annex-by-name ('certificate profiles in Annex B') -> that annex's tables/figures
      5. same-CU sibling requirements not in this batch (last-resort complementary context)
    """
    out: list[str] = []

    def add(u: str | None) -> None:
        if (u and u not in batch and u not in out
                and (u in ctx.reqs or u in ctx.tables or u in ctx.figs)):
            out.append(u)

    bset = set(batch)
    # Scan EVERY member's text (requirements AND schema tables/figures) for prose refs.
    bodies = {uid: _member_text(ctx, uid) for uid in batch}

    # 1. explicitly cited tables / figures (existing behavior)
    for uid in batch:
        r = ctx.reqs.get(uid)
        if not r:
            continue
        for n in (r.get("table_refs") or []):
            add(tmap.get(str(n).strip()))
        for n in (r.get("figure_refs") or []):
            add(fmap.get(str(n).strip()))

    # 2. requirement -> requirement references parsed from the body
    req_refs: list[str] = []
    for body in bodies.values():
        for num in _REQ_ID_RE.findall(body):
            tgt = req_index.get(int(num))
            if tgt and tgt not in bset and tgt not in req_refs:
                req_refs.append(tgt)
    for u in req_refs[:MAX_REQ_XREFS_PER_BATCH]:
        add(u)

    # 3. declared enum / multi-requirement groups (deterministic, config-driven)
    for grp in enum_groups:
        if bset & set(grp):
            for u in grp:
                add(u)

    # 4. Annex-by-name -> that annex's tables/figures (capped per annex)
    for body in bodies.values():
        for letter in dict.fromkeys(_ANNEX_RE.findall(body)):
            for u in (annex.get(letter) or [])[:MAX_ANNEX_UNITS_PER_REF]:
                add(u)

    # 5. same-CU sibling requirements not already shown
    for u in cu_member_reqs:
        if u not in bset:
            add(u)

    return out


def build_tasks(units: list[dict], ctx: P.PromptContext, cfg: Config) -> list[dict]:
    judged = set(cfg.get("phase2.gating.llm_judged_unit_types", ["requirement", "table", "figure"]))
    budget = int(cfg.get("llm.prompt_token_budget", 5200)) \
        - int(cfg.get("phase2.batching.system_prompt_token_reserve", 900))
    budget = max(400, budget)
    max_members = int(cfg.get("phase2.batching.max_members_per_batch", 14))
    tmap, fmap, annex, req_index = _build_ref_maps(ctx)
    enum_groups = [[S.normalize_unit_ref(x) for x in (g or [])]
                   for g in (cfg.get("phase2.context.enum_groups", []) or [])]

    tasks: list[dict] = []
    for cu in units:
        if not cu.get("content_bearing"):
            continue
        m = cu.get("members", {})
        cu_member_reqs = list(m.get("requirements") or [])
        member_ids: list[str] = []
        if "requirement" in judged:
            member_ids += (m.get("requirements") or [])
        if "table" in judged:
            member_ids += (m.get("tables") or [])
        if "figure" in judged:
            member_ids += (m.get("figures") or [])
        if not member_ids:
            continue
        section_linked = (cu.get("linked_tables") or []) + (cu.get("linked_figures") or [])
        batches = P.batch_members(member_ids, ctx, token_budget=budget,
                                  max_members_per_batch=max_members)
        for bi, batch in enumerate(batches):
            # cross-references that THIS batch's requirements cite come FIRST (the model
            # needs them to ground); then the section-level linked context. Dedup, and
            # never include a unit that is itself a member of the batch.
            linked: list[str] = []
            xrefs = _xrefs_for_batch(batch, ctx, tmap, fmap, annex, req_index,
                                     enum_groups, cu_member_reqs)
            for u in xrefs + section_linked:
                if u not in linked and u not in batch:
                    linked.append(u)
            tasks.append({
                "key": f"{cu['cu_id']}#b{bi}",
                "cu": cu,
                "batch": batch,
                "linked": linked,
            })
    return tasks


# ---------------------------------------------------------------------------
# result accumulation (shared by real-LLM and offline-stub paths)
# ---------------------------------------------------------------------------
class Accumulator:
    def __init__(self, *, inv_by_id: dict, source_text_of: dict[str, str], pol: S.Policy):
        self.inv_by_id = inv_by_id
        self.source_text_of = source_text_of
        self.pol = pol
        self.member_decisions: dict[str, dict] = {}
        self.facts: dict[str, list[dict]] = {k: [] for k in S.FACT_FILE_KEY.values()}
        self.quarantined: list[dict] = []
        self.llm_raw: list[dict] = []
        self.fact_counter: Counter = Counter()
        self.stats = Counter()

    # -- record a single member's (gated) disposition --------------------------
    def _set_member(self, uid: str, cu_id: str, disposition: str, reason: str,
                    assigned_by: str) -> None:
        high = bool(self.inv_by_id.get(uid, {}).get("high_relevance"))
        disposition, reason = S.gate_member_disposition(
            disposition=disposition, reason=reason, high_relevance=high, pol=self.pol)
        self.member_decisions[uid] = {
            "disposition": disposition, "reason": reason, "assigned_by": assigned_by,
            "cu_id": cu_id, "evidence_ids": [], "fact_ids": [],
        }

    def _force_review(self, uid: str, reason: str) -> None:
        d = self.member_decisions.get(uid)
        if d is None:
            return
        d["disposition"] = "NEEDS_REVIEW"
        d["reason"] = (d.get("reason", "") + " | " + reason).strip(" |")

    # -- ingest one task's parsed reply ---------------------------------------
    def ingest(self, task: dict, parsed: dict, *, assigned_by: str = "llm") -> None:
        cu_id = task["cu"]["cu_id"]
        batch = set(task["batch"])
        allowed_sources = batch | set(task.get("linked") or [])

        # 1. dispositions for batch members (anything outside the batch is ignored)
        seen = set()
        for md in (parsed.get("member_dispositions") or []):
            if not isinstance(md, dict):
                continue
            uid = S.normalize_unit_ref(md.get("unit_id"))   # tolerate "[V2G20-1003]" / ["V2G20-1003"]
            if uid not in batch or uid in seen:
                continue
            seen.add(uid)
            self._set_member(uid, cu_id, md.get("disposition", "NEEDS_REVIEW"),
                             md.get("reason", ""), assigned_by)
        # members the LLM omitted from THIS batch -> NEEDS_REVIEW (logged)
        for uid in batch - seen:
            self._set_member(uid, cu_id, "NEEDS_REVIEW",
                             "LLM omitted this member from its reply", "fallback_needs_review")

        # 2. facts (validated; ungrounded/invalid -> quarantine + downgrade source)
        for raw in (parsed.get("facts") or []):
            ok, cleaned, err = S.validate_fact(
                raw, allowed_source_ids=allowed_sources,
                source_text_of=self.source_text_of, pol=self.pol)
            if not ok:
                self.quarantined.append({"cu_id": cu_id, "error": err, "fact": cleaned})
                self.stats["facts_quarantined"] += 1
                src = S.normalize_unit_ref((raw or {}).get("source_unit_id")) if isinstance(raw, dict) else ""
                if src in batch:
                    self._force_review(src, f"fact rejected ({err})")
                continue
            ftype = cleaned["type"]
            src = cleaned["source_unit_id"]
            n = self.fact_counter[(ftype, src)]
            self.fact_counter[(ftype, src)] += 1
            fid = f"{ftype}:{S.sanitize_id(src)}#{n}"
            cleaned["id"] = fid
            cleaned["cu_id"] = cu_id
            self.facts[S.FACT_FILE_KEY[ftype]].append(cleaned)
            self.stats["facts_accepted"] += 1
            if src in batch and src in self.member_decisions:
                self.member_decisions[src]["fact_ids"].append(fid)
                if src not in self.member_decisions[src]["evidence_ids"]:
                    self.member_decisions[src]["evidence_ids"].append(src)

        # a MODELED/ABSTRACTED member that produced NO accepted fact is suspicious but
        # not fatal (e.g. a pure entity mention) — left as-is; Phase 3 will notice.


# ---------------------------------------------------------------------------
# offline stub — deterministic, NON-AUTHORITATIVE, grounded-by-construction
# ---------------------------------------------------------------------------
def _stub_reply(task: dict, source_text_of: dict[str, str], cfg: Config, pol: S.Policy,
                table_ids: set[str], figure_ids: set[str]) -> dict:
    terms = [t.lower() for t in cfg.get("phase2.offline_stub.model_if_terms", [])]
    cu_id = task["cu"]["cu_id"]
    disps, facts = [], []
    for uid in task["batch"]:
        src = source_text_of.get(uid, "") or ""
        quote = src.strip()[:120]
        if len(quote) < pol.min_quote_chars:
            disps.append({"unit_id": uid, "disposition": "DEFERRED",
                          "reason": "stub: source text too short to ground a fact; deferred"})
            continue
        low = src.lower()
        if any(t in low for t in terms):
            disps.append({"unit_id": uid, "disposition": "MODELED",
                          "reason": "stub heuristic: contains a model-relevant term"})
            if uid in table_ids:  # table -> certificate_profile-ish
                facts.append({"type": "certificate_profile", "source_unit_id": uid,
                              "evidence_quote": quote,
                              "ordered_fields": ["field_a", "field_b"]})
            elif uid in figure_ids:  # figure -> entity
                facts.append({"type": "entity", "source_unit_id": uid,
                              "evidence_quote": quote, "name": "secc", "role": "secc"})
            else:  # requirement -> decomposed guard
                facts.append({"type": "guard", "source_unit_id": uid,
                              "evidence_quote": quote, "name": "stub_guard",
                              "abstraction": "predicate",
                              "subpredicates": ["chain_valid", "trust_root_allowed"]})
        else:
            disps.append({"unit_id": uid, "disposition": "OUT_OF_SCOPE",
                          "reason": "stub heuristic: no model-relevant term found in the unit "
                                    "text; recorded but not part of the honest abstraction"})
    return {"cu_id": cu_id, "member_dispositions": disps, "facts": facts}


# ---------------------------------------------------------------------------
# driver
# ---------------------------------------------------------------------------
def main() -> None:
    cfg = load_config()
    print(f"[PHASE 2] project_root = {cfg.project_root}")
    print(f"[PHASE 2] config       = {cfg.config_path}")

    pol = _make_policy(cfg)

    # ---- load inputs ----
    inventory = _read_jsonl(cfg.path("outputs.phase1.unit_inventory"))
    units = _read_jsonl(cfg.path("outputs.phase1.conceptual_units"))
    reqs = _read_jsonl(cfg.path("outputs.phase0.requirements"))
    tables = _read_jsonl(cfg.path("outputs.phase0.tables"))
    figures = _read_jsonl(cfg.path("outputs.phase0.figures"))
    print(f"[PHASE 2] loaded: {len(inventory)} inventory units, {len(units)} conceptual units, "
          f"{len(reqs)} reqs, {len(tables)} tables, {len(figures)} figures")

    inv_by_id = {u["unit_id"]: u for u in inventory}
    cu_by_section = {u["section_id"]: u for u in units if u.get("section_id")}
    reqs_by_id = {r["id"]: r for r in reqs}
    tables_by_id = {t["table_id"]: t for t in tables}
    figs_by_id = {f["figure_id"]: f for f in figures}

    ctx = P.PromptContext(
        reqs_by_id, tables_by_id, figs_by_id,
        modes=cfg.get("world.modes", None),
        properties=cfg.get("property_catalog", None),
        subpredicates=cfg.get("secc_subpredicates", None),
    )
    table_id_set, figure_id_set = set(tables_by_id), set(figs_by_id)

    source_text_of = S.build_source_text_index(reqs, tables, figures)

    # ---- build tasks ----
    tasks = build_tasks(units, ctx, cfg)
    task_by_key = {t["key"]: t for t in tasks}
    n_members = sum(len(t["batch"]) for t in tasks)
    print(f"[PHASE 2] tasks: {len(tasks)} batches over {n_members} member units "
          f"(from {sum(1 for u in units if u.get('content_bearing'))} content-bearing CUs)")

    acc = Accumulator(inv_by_id=inv_by_id, source_text_of=source_text_of, pol=pol)

    # ---- choose execution path: offline stub vs real LLM ----
    stub_on = bool(cfg.get("phase2.offline_stub.enabled", False))
    llm_stats: dict = {}
    authoritative = True

    if stub_on:
        authoritative = False
        print("[PHASE 2] OFFLINE STUB enabled — NON-AUTHORITATIVE run (plumbing test only).")
        for t in tasks:
            parsed = _stub_reply(t, source_text_of, cfg, pol, table_id_set, figure_id_set)
            acc.ingest(t, parsed, assigned_by="offline_stub")
            acc.llm_raw.append({"key": t["key"], "cu_id": t["cu"]["cu_id"],
                                "source": "offline_stub", "ok": True})
        llm_stats = {"mode": "offline_stub", "tasks": len(tasks)}
    else:
        phase2_llm_on = bool(cfg.get("phase2.llm.enabled", False)) and bool(cfg.get("llm.enabled", False))
        require = bool(cfg.get("phase2.llm.require", True))
        client = LLMClient(cfg)
        usable, reason = client.availability()
        if usable and bool(cfg.get("llm.health_check", True)):
            usable, reason = client.health_check()
        if not (phase2_llm_on and usable):
            why = ("phase2.llm.enabled/llm.enabled is false" if not phase2_llm_on
                   else f"endpoint unusable: {reason}")
            if require:
                _die(f"Phase 2 is load-bearing and phase2.llm.require=true, but {why}. "
                     f"Either deploy the endpoint (README §2) or set phase2.offline_stub.enabled=true "
                     f"for a NON-AUTHORITATIVE plumbing run.")
            _die(f"LLM unavailable ({why}) and require=false — refusing to emit an empty model.")

        print(f"[PHASE 2] LLM ready ({reason}); running {len(tasks)} tasks "
              f"concurrently (max_concurrency={client.max_concurrency}) ...")
        max_tokens = int(cfg.get("phase2.max_tokens", cfg.get("llm.max_tokens", 1024)))
        budget = max(400, int(cfg.get("llm.prompt_token_budget", 5200))
                     - int(cfg.get("phase2.batching.system_prompt_token_reserve", 900)))

        def handle(res: LLMResult):
            t = task_by_key[res.key]
            raw_row = {"key": res.key, "cu_id": t["cu"]["cu_id"], "ok": res.ok,
                       "attempts": res.attempts, "latency_s": round(res.latency_s, 2),
                       "finish_reason": res.finish_reason}
            if res.ok and isinstance(res.parsed, dict):
                acc.ingest(t, res.parsed, assigned_by="llm")
                acc.stats["tasks_ok"] += 1
                # Persist the PARSED reply so a validator/grounding change can be replayed
                # offline (re-run ingest over saved replies) WITHOUT another costly LLM pass.
                raw_row["parsed"] = res.parsed
            else:
                # whole task failed: every batch member -> NEEDS_REVIEW (logged)
                for uid in t["batch"]:
                    acc._set_member(uid, t["cu"]["cu_id"], "NEEDS_REVIEW",
                                    f"LLM task failed: {res.error}", "fallback_needs_review")
                raw_row["error"] = res.error
                raw_row["text"] = (res.text or "")[:2000]
                acc.stats["tasks_failed"] += 1
            acc.llm_raw.append(raw_row)

        client.map_chat(
            tasks,
            build_messages=lambda t: P.build_task_messages(t, ctx),
            key_of=lambda t: t["key"],
            json_mode=True, max_tokens=max_tokens, on_result=handle,
        )

        # ---- REPAIR PASS(ES): re-ask only the members the model OMITTED or whose
        #      task FAILED (parse/length), in SMALL batches. A clean-finishing model
        #      silently drops members from a 14-wide batch even with token room; a
        #      tiny follow-up batch recovers them instead of dumping to NEEDS_REVIEW.
        #      Members whose FACT was rejected by a validator are deliberately NOT
        #      re-asked (assigned_by="llm", not "fallback") — re-asking can't fix a
        #      grounding/abstraction rejection, and that signal must survive. Bounded
        #      rounds; whatever is still unanswered after the last round stays
        #      NEEDS_REVIEW (fail-closed). ----
        reask_rounds = int(cfg.get("phase2.batching.reask_rounds", 2))
        reask_max = int(cfg.get("phase2.batching.reask_max_members_per_batch", 3))
        cu_by_id = {u["cu_id"]: u for u in units}
        for rnd in range(1, reask_rounds + 1):
            pending = [uid for uid, d in acc.member_decisions.items()
                       if d["disposition"] == "NEEDS_REVIEW"
                       and d.get("assigned_by") == "fallback_needs_review"]
            if not pending:
                break
            by_cu: dict[str, list[str]] = {}
            for uid in pending:
                by_cu.setdefault(acc.member_decisions[uid]["cu_id"], []).append(uid)
            reask_tasks: list[dict] = []
            for cu_id, uids in by_cu.items():
                cu = cu_by_id.get(cu_id)
                if not cu:
                    continue
                linked = (cu.get("linked_tables") or []) + (cu.get("linked_figures") or [])
                for bi, b in enumerate(P.batch_members(uids, ctx, token_budget=budget,
                                                       max_members_per_batch=reask_max)):
                    key = f"{cu_id}#reask{rnd}#b{bi}"
                    t = {"key": key, "cu": cu, "batch": b, "linked": linked}
                    reask_tasks.append(t)
                    task_by_key[key] = t
            if not reask_tasks:
                break
            print(f"[PHASE 2] repair round {rnd}: re-asking {len(pending)} omitted/failed "
                  f"member(s) in {len(reask_tasks)} small batch(es) (<= {reask_max} each) ...")
            client.map_chat(
                reask_tasks,
                build_messages=lambda t: P.build_task_messages(t, ctx),
                key_of=lambda t: t["key"],
                json_mode=True, max_tokens=max_tokens, on_result=handle,
            )

        still_pending = sum(1 for d in acc.member_decisions.values()
                            if d["disposition"] == "NEEDS_REVIEW"
                            and d.get("assigned_by") == "fallback_needs_review")
        llm_stats = {"mode": "llm", "model": client.model, "endpoint": client.endpoint,
                     "max_concurrency": client.max_concurrency,
                     "tasks_ok": acc.stats["tasks_ok"], "tasks_failed": acc.stats["tasks_failed"],
                     "reask_rounds": reask_rounds, "unanswered_after_reask": still_pending}
        print(f"[PHASE 2] LLM done: {acc.stats['tasks_ok']} ok, {acc.stats['tasks_failed']} failed; "
              f"facts accepted={acc.stats['facts_accepted']}, quarantined={acc.stats['facts_quarantined']}; "
              f"unanswered after repair={still_pending}")

    # ---- apply sanctioned DEFERRALS (auditable milestone scoping) ----
    # A reviewed unit listed in phase2.deferrals that is currently a NEEDS_REVIEW
    # becomes DEFERRED (non-blocking) with the given reason. This is the ONLY way to
    # clear a genuine evidence gap without inventing evidence; every application is
    # logged. A table deferral flows to its rows via the ledger's inheritance.
    deferrals = cfg.get("phase2.deferrals", {}) or {}
    applied_deferrals: list[dict] = []
    for uid, reason in deferrals.items():
        reason = str(reason or "").strip()
        d = acc.member_decisions.get(uid)
        if not reason:
            print(f"[PHASE 2] WARNING deferral for {uid} ignored (empty reason).")
            continue
        if d is None:
            print(f"[PHASE 2] WARNING deferral for {uid} ignored (unit not judged this run).")
            continue
        if d["disposition"] != "NEEDS_REVIEW":
            print(f"[PHASE 2] WARNING deferral for {uid} ignored "
                  f"(disposition is {d['disposition']}, not NEEDS_REVIEW).")
            continue
        d["disposition"] = "DEFERRED"
        d["reason"] = f"DEFERRED (milestone scoping): {reason}"
        d["assigned_by"] = "deferral_waiver"
        applied_deferrals.append({"unit_id": uid, "reason": reason})
    if applied_deferrals:
        print(f"[PHASE 2] applied {len(applied_deferrals)} sanctioned deferral(s).")

    # ---- build ledger (coverage is structural: iterate inventory) ----
    ledger, ledger_summary = S.build_ledger(
        inventory=inventory, member_decisions=acc.member_decisions,
        cu_by_section=cu_by_section, pol=pol)
    if not ledger_summary["coverage_ok"]:
        _die(f"ledger coverage invariant violated (should be impossible): {ledger_summary}")

    print(f"[PHASE 2] ledger: {ledger_summary['ledger_rows']} rows; "
          f"by_disposition={ledger_summary['by_disposition']}; "
          f"blocking_units={ledger_summary['blocking_units']}")

    # ---- WRITE outputs (always; auditability matters even on a blocked run) ----
    led_path = cfg.path("outputs.phase2.disposition_ledger")
    _write_jsonl(led_path, ledger)
    facts_written = {}
    for ftype, key in S.FACT_FILE_KEY.items():
        p = cfg.path(f"outputs.phase2.facts.{key}")
        _write_jsonl(p, acc.facts[key]) if acc.facts[key] else _write_jsonl(p, [])
        facts_written[key] = len(acc.facts[key])
    qpath = cfg.path("outputs.phase2.facts.quarantined")
    _write_jsonl(qpath, acc.quarantined)
    _write_jsonl(cfg.path("outputs.phase2.llm_raw"), acc.llm_raw)

    blocking = ledger_summary["blocking_units"]
    if stub_on:
        status = "OK_STUB_NONAUTHORITATIVE"
    elif blocking > 0:
        status = "FAILED_DISPOSITION"
    else:
        status = "OK"

    manifest = {
        "phase": 2,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "project_root": str(cfg.project_root),
        "status": status,
        "authoritative": authoritative and status == "OK",
        "inputs": {
            "unit_inventory": str(cfg.path("outputs.phase1.unit_inventory")),
            "conceptual_units": str(cfg.path("outputs.phase1.conceptual_units")),
        },
        "llm": llm_stats,
        "tasks": {"total": len(tasks), "members": n_members},
        "facts": {"accepted": acc.stats["facts_accepted"],
                  "quarantined": acc.stats["facts_quarantined"], "by_file": facts_written},
        "ledger": ledger_summary,
        "deferrals": {"applied": len(applied_deferrals), "units": applied_deferrals},
        "outputs": {
            "disposition_ledger": str(led_path),
            "facts_dir": str(cfg.path("outputs.phase2.facts_dir")),
            "quarantined": str(qpath),
            "llm_raw": str(cfg.path("outputs.phase2.llm_raw")),
        },
    }
    man_path = cfg.path("outputs.phase2.manifest")
    man_path.parent.mkdir(parents=True, exist_ok=True)
    man_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\n[PHASE 2]   disposition_ledger -> {led_path}  ({len(ledger)} rows)")
    print(f"[PHASE 2]   facts/*            -> {cfg.path('outputs.phase2.facts_dir')}  ({facts_written})")
    print(f"[PHASE 2]   quarantined        -> {qpath}  ({len(acc.quarantined)})")
    print(f"[PHASE 2]   manifest           -> {man_path}  (status={status})")

    # ---- FAIL CLOSED on real blocking NEEDS_REVIEW ----
    if status == "FAILED_DISPOSITION":
        logs_dir = cfg.ensure_dir("outputs.logs_dir")
        report = logs_dir / "phase2_blockers.json"
        report.write_text(json.dumps({
            "status": status, "blocking_units": blocking,
            "examples": ledger_summary["blocking_examples"],
        }, indent=2, ensure_ascii=False), encoding="utf-8")

        # Deferral-candidate report: EVERY current blocker with its reason, plus a
        # ready-to-paste YAML snippet. Review it, keep only the genuinely-absent/
        # ambiguous units, and paste them under phase2.deferrals to close the milestone.
        blockers = [r for r in ledger if r.get("blocks_pipeline")]
        cand = logs_dir / "phase2_deferral_candidates.json"
        cand.write_text(json.dumps({
            "note": "Review these. Move ONLY genuinely absent/ambiguous units into "
                    "phase2.deferrals in config.yaml (with the reason). Do NOT defer a "
                    "unit whose evidence the pipeline could supply (cross-ref/retrieval).",
            "count": len(blockers),
            "candidates": [{"unit_id": r["unit_id"], "unit_type": r["unit_type"],
                            "reason": r.get("reason", "")} for r in blockers],
        }, indent=2, ensure_ascii=False), encoding="utf-8")
        snippet = logs_dir / "phase2_deferrals_snippet.yaml"
        lines = ["# Review before use — paste the genuine ones under phase2.deferrals:",
                 "deferrals:"]
        for r in blockers:
            rsn = (r.get("reason", "") or "").replace("\n", " ").replace('"', "'")[:160]
            lines.append(f'  "{r["unit_id"]}": "REVIEW: {rsn}"')
        snippet.write_text("\n".join(lines) + "\n", encoding="utf-8")

        print(f"\n[PHASE 2] blockers           -> {report}")
        print(f"[PHASE 2] deferral candidates -> {cand}")
        print(f"[PHASE 2] deferral snippet    -> {snippet}")
        _die(f"{blocking} high-relevance NEEDS_REVIEW content unit(s) block SMV generation. "
             f"Inspect {report.name}; for genuinely absent/ambiguous units, review "
             f"{cand.name} and add them to phase2.deferrals (snippet: {snippet.name}); "
             f"fix retrieval/prompt for the rest, then re-run. Phase 3 must NOT consume a non-OK manifest.")

    if stub_on:
        print("[PHASE 2] OK (STUB) — NON-AUTHORITATIVE. Re-run with the real LLM before any claim.")
    else:
        print(f"[PHASE 2] OK — {facts_written} grounded facts; 0 blocking NEEDS_REVIEW. "
              f"Ledger ready for Phase 3.")


if __name__ == "__main__":
    try:
        main()
    except (FileNotFoundError, ValueError, KeyError, TypeError) as exc:
        _die(f"{type(exc).__name__}: {exc}")
