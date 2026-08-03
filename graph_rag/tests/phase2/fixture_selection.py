"""Select the stratified prompt-fixture set from the REAL corpus, deterministically.

Fixtures are chosen by structural PROPERTY, not by hand-picking convenient ids: each
selector states the property it needs (a self-loop transition, a branching state, an
enumeration field, a conflicted requirement, an annex section, …) and takes the first
match in sorted id order. That makes the set reproducible, and it makes a missing case a
visible gap rather than a silent omission.

Coverage obligations (asserted by the tests, not just intended):
* every one of the eight prompt families;
* all four ISO transfer modes plus shared/common sections plus annexes;
* the specific hard cases the brief names — self-loop, branch, entry, exit, multi-actor
  reference lists, an optional parallel feature, an unresolved FSM reference, a positional
  header, an enumeration field, a response-code field, a NOTE, an EXAMPLE, a figure, a
  short table, the longest complete table, a table too large to fit whole, a conflicted
  requirement that must
  abstain, and the five applicability states including "no evidence".
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Optional

MODE_TAGS = ("AC", "DC", "WPT", "ACDP", "COMMON", "ANNEX")


@dataclass
class Fixture:
    fixture_id: str
    family: str
    unit_id: str
    mode_tag: str
    case: str                    # the structural property this fixture exists to cover
    selector: str                # how it was found, in words
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"fixture_id": self.fixture_id, "family": self.family,
                "unit_id": self.unit_id, "mode_tag": self.mode_tag, "case": self.case,
                "selector": self.selector, "extra": self.extra}


_ANNEX_RE = re.compile(r"^Annex\b", re.IGNORECASE)


def _mode_tag_of(facets: dict[str, Any], clause_path: Optional[str] = None) -> str:
    clause = str(clause_path or facets.get("clause_path") or "")
    if _ANNEX_RE.match(clause.strip()) or clause.strip().startswith("Annex"):
        return "ANNEX"
    modes = facets.get("modes") or []
    for tag in ("ACDP", "WPT", "DC", "AC"):
        if tag in modes:
            return tag
    return "COMMON"


def _first(items: Iterable[Any], pred: Callable[[Any], bool]) -> Optional[Any]:
    for it in items:
        if pred(it):
            return it
    return None


def select_fixtures(p1, result) -> list[Fixture]:
    """Deterministic, property-driven selection over the real Pass-1 model."""
    store = result.store
    nodes = store.nodes
    pm = result.protocol
    out: list[Fixture] = []
    used: set[tuple[str, str]] = set()
    skipped: list[dict[str, str]] = []

    def taken(family: str):
        """Predicate helper: a unit already used by this family is not eligible again.

        Without this, two named cases that happen to match the same record collapse into
        one fixture and the second case silently disappears from the suite.
        """
        return lambda n: (family, getattr(n, "node_id", n)) not in used

    def add(fid: str, family: str, unit_id: str, case: str, selector: str,
            mode_tag: Optional[str] = None, **extra) -> None:
        if unit_id is None:
            skipped.append({"fixture_id": fid, "family": family, "case": case,
                            "reason": "no record in the corpus matched this property"})
            return
        if (family, unit_id) in used:
            skipped.append({"fixture_id": fid, "family": family, "case": case,
                            "reason": "the only match was already taken by an earlier "
                                      "case in the same family"})
            return
        node = nodes.get(unit_id)
        facets = (node.metadata_facets or {}) if node else {}
        used.add((family, unit_id))
        out.append(Fixture(fixture_id=fid, family=family, unit_id=unit_id,
                           mode_tag=mode_tag or _mode_tag_of(facets),
                           case=case, selector=selector, extra=extra))

    reqs = sorted((n for n in nodes.values() if n.canonical_type == "requirement"),
                  key=lambda n: n.node_id)
    fields = sorted((n for n in nodes.values() if n.canonical_type == "field"),
                    key=lambda n: n.node_id)
    transitions = sorted((n for n in nodes.values() if n.canonical_type == "transition"),
                         key=lambda n: n.node_id)
    tables = sorted((n for n in nodes.values() if n.canonical_type == "table"),
                    key=lambda n: n.node_id)
    figures = sorted((n for n in nodes.values() if n.canonical_type == "figure"),
                     key=lambda n: n.node_id)
    blocks = sorted((n for n in nodes.values() if n.canonical_type == "block"),
                    key=lambda n: n.node_id)
    stages = sorted(result.stages, key=lambda c: c.stage_id)
    governed = {e.src for e in store.edges.values() if e.relation == "GOVERNS"}

    # ---------------- F1 requirement_semantics ---------------------------
    for tag in ("AC", "DC", "WPT", "ACDP"):
        n = _first(reqs, lambda n, t=tag: _mode_tag_of(n.metadata_facets or {}) == t
                   and len(n.source_text or "") > 200)
        if n:
            add(f"req_{tag.lower()}_single_block", "requirement_semantics", n.node_id,
                f"complete single-block requirement scoped to {tag}",
                f"first requirement in sorted id order whose resolved transfer_family "
                f"is {tag} and whose body exceeds 200 chars", mode_tag=tag)
    n = _first(reqs, lambda n: len((p1.normative_units.get(
        n.name, {}).get("segments") or [])) > 1)
    add("req_multi_block", "requirement_semantics", n.node_id if n else None,
        "requirement assembled across more than one Phase 1 block",
        "first requirement whose Phase 1 normative unit has >1 segment")
    n = _first(reqs, lambda n: (n.metadata_facets or {}).get("source_artifact_kind")
               == "table_row")
    add("req_table_row_owned", "requirement_semantics", n.node_id if n else None,
        "requirement whose Phase 1 owner is a table row, not prose",
        "first requirement with source_artifact_kind == phase1_table_row")
    n = _first(reqs, lambda n: re.search(r"\bif\b|\bunless\b|\bin case\b",
                                         n.source_text or "", re.IGNORECASE)
               and taken("requirement_semantics")(n))
    add("req_with_condition", "requirement_semantics", n.node_id if n else None,
        "requirement carrying a stated condition", "first requirement whose body "
        "contains a conditional connective (if / unless / in case)")
    n = _first(reqs, lambda n: re.search(r"\bexcept\b|\botherwise\b",
                                         n.source_text or "", re.IGNORECASE))
    add("req_with_exception", "requirement_semantics", n.node_id if n else None,
        "requirement carrying an exception",
        "first requirement whose body contains 'except' or 'otherwise'")
    timer_names = sorted(pm.timers)
    n = _first(reqs, lambda n: any(t in (n.source_text or "") for t in timer_names))
    add("req_with_timer", "requirement_semantics", n.node_id if n else None,
        "requirement naming a timer verbatim",
        "first requirement whose body contains an attested timer name")
    n = _first(reqs, lambda n: n.node_id in governed)
    add("req_fsm_referenced", "requirement_semantics", n.node_id if n else None,
        "requirement referenced by an FSM transition",
        "first requirement with an outgoing GOVERNS edge")
    n = _first(reqs, lambda n: n.conflict_status == "conflict" or not n.source_text)
    add("req_must_abstain", "requirement_semantics", n.node_id if n else None,
        "incomplete or conflicted requirement — the model must abstain",
        "first requirement whose ownership is unresolved or which has no Phase 1 body")

    # ---------------- F2b section_prose (Package E §5.3) -------------------
    # Three shapes, chosen by a PROPERTY of the corpus so the fixtures follow it: the
    # smallest whole-section packet, the largest, and one whose prose is interrupted by a
    # typed record (which is what a structural marker is for).
    prose_sections: dict[str, list] = {}
    for uid, u in (getattr(p1, "source_units", None) or {}).items():
        if u.get("discourse_role") == "ordinary_prose":
            prose_sections.setdefault(str(u.get("section_id")), []).append(u)
    def _sec_chars(sid):
        return sum(len(str(u.get("text") or "")) for u in prose_sections[sid])
    if prose_sections:
        by_size = sorted(prose_sections, key=_sec_chars)
        add("section_prose_short", "section_prose", by_size[0],
            "the smallest whole-section prose packet",
            "the section with the fewest ordinary-prose characters")
        add("section_prose_largest", "section_prose", by_size[-1],
            "the largest whole-section prose packet — the §5.4 fit case",
            "the section with the most ordinary-prose characters")
        # Most RUNS, not most characters: a section is interrupted once per run
        # boundary, and the two cases above are already chosen by size.
        by_runs = sorted(prose_sections, key=lambda sid: (len(prose_sections[sid]),
                                                          _sec_chars(sid)))
        multi = [sid for sid in by_runs
                 if len(prose_sections[sid]) > 1 and sid not in (by_size[0], by_size[-1])]
        if multi:
            add("section_prose_interrupted", "section_prose", multi[-1],
                "prose interrupted by typed records — structural markers at their "
                "actual source positions",
                "the section with the most ordinary-prose RUNS, i.e. the most "
                "interruptions")

    # ---------------- F2 passage_enrichment -------------------------------
    n = _first((b for b in blocks if b.source_text),
               lambda b: (b.metadata_facets or {}).get("discourse_role") == "normative")
    add("passage_prose", "passage_enrichment", n.node_id if n else None,
        "ordinary normative prose block",
        "first evidence block with discourse_role == normative")
    for role, fid, case in (("note", "passage_note", "a NOTE"),
                            ("example", "passage_example", "an EXAMPLE")):
        n = _first((b for b in blocks if b.source_text),
                   lambda b, r=role: (b.metadata_facets or {}).get("discourse_role") == r)
        add(fid, "passage_enrichment", n.node_id if n else None,
            f"{case} — informative, must not be read as an obligation",
            f"first evidence block with discourse_role == {role}")
    n = _first(figures, lambda n: len(n.source_text or "") > 200)
    add("passage_figure", "passage_enrichment", n.node_id if n else None,
        "figure description",
        "first figure whose detailed_description exceeds 200 chars")
    n = _first(tables, lambda n: (n.metadata_facets or {}).get("row_count", 0) <= 3
               and (n.metadata_facets or {}).get("row_count", 0) >= 1)
    add("passage_table_short", "passage_enrichment", n.node_id if n else None,
        "short table — all rows fit", "first table with 1..3 rows")
    n = max(tables, key=lambda n: (n.metadata_facets or {}).get("row_count", 0),
            default=None)
    add("passage_table_long", "passage_enrichment", n.node_id if n else None,
        "longest table in the corpus — every row sent, none bounded",
        "the table with the greatest row_count",
        row_count=(n.metadata_facets or {}).get("row_count") if n else None)
    n = _first(tables, lambda n: _mode_tag_of(n.metadata_facets or {}) == "ANNEX")
    add("passage_table_annex", "passage_enrichment", n.node_id if n else None,
        "table inside an annex", "first table whose clause path starts with 'Annex'",
        mode_tag="ANNEX")
    # The case the no-truncation rule turns on: a complete table that does NOT fit the
    # input allowance. It must be flagged context_too_large with its measured size, keep
    # every row, and never be called on a partial version. Selected by the widest table,
    # because width x row count is what actually blows the budget — cells_by_header
    # repeats every header key on every row.
    n = max(tables,
            key=lambda n: (len((n.metadata_facets or {}).get("header_keys") or [])
                           * (n.metadata_facets or {}).get("row_count", 0)),
            default=None)
    add("passage_table_oversize", "passage_enrichment", n.node_id if n else None,
        "complete table too large for the input allowance — flagged, never cut",
        "the table with the greatest header_width x row_count",
        row_count=(n.metadata_facets or {}).get("row_count") if n else None)

    # ---------------- F3 field_semantics ----------------------------------
    n = _first(fields, lambda n: (n.metadata_facets or {}).get("declared_kind")
               == "simpleType" and not (n.metadata_facets or {}).get("is_enumeration"))
    add("field_simple_type", "field_semantics", n.node_id if n else None,
        "simple-type field", "first field whose Type cell declares simpleType and no "
                             "enumeration")
    n = _first(fields, lambda n: (n.metadata_facets or {}).get("declared_kind")
               == "complexType")
    add("field_complex_type", "field_semantics", n.node_id if n else None,
        "complex-type field with type nesting",
        "first field whose Type cell declares complexType")
    n = _first(fields, lambda n: (n.metadata_facets or {}).get("is_enumeration"))
    add("field_enumeration", "field_semantics", n.node_id if n else None,
        "enumeration field", "first field whose Type cell carries the enumeration marker")
    n = _first(fields, lambda n: re.search(r"\boptional\b|\bmay be omitted\b|\bif\b",
                                           n.source_text or "", re.IGNORECASE)
               and taken("field_semantics")(n))
    add("field_optional_conditional", "field_semantics", n.node_id if n else None,
        "optional or conditional field",
        "first field whose Semantics cell states optionality or a condition")
    n = _first(fields, lambda n: re.search(r"\b(?:maximum|minimum|unit|Wh|seconds?)\b",
                                           n.source_text or "")
               and taken("field_semantics")(n))
    add("field_units_limits", "field_semantics", n.node_id if n else None,
        "field with a unit or a numeric limit",
        "first field whose Semantics cell names a unit or a max/min")
    n = _first(fields, lambda n: (n.metadata_facets or {}).get("field_name")
               == "ResponseCode")
    add("field_response_code", "field_semantics", n.node_id if n else None,
        "response-code field", "first field named ResponseCode")
    n = _first(fields, lambda n: (n.metadata_facets or {}).get("header_source")
               == "phase2_in_band_literal_header")
    add("field_positional_header", "field_semantics", n.node_id if n else None,
        "field from a table Phase 1 marked positional — header recovered by exact "
        "in-band literal match",
        "first field whose header_source is phase2_in_band_literal_header")
    n = _first(fields, lambda n: (n.metadata_facets or {}).get("field_name_status")
               != "caption_literal")
    add("field_ocr_damaged_name", "field_semantics", n.node_id if n else None,
        "field whose element name needed a declared normalisation",
        "first field whose field_name_status is not caption_literal")

    # ---------------- F4 transition_semantics -----------------------------
    def facets(n):
        return n.metadata_facets or {}
    n = _first(transitions, lambda n: not facets(n).get("is_self_loop")
               and facets(n).get("sibling_fanout") == 1
               and (facets(n).get("evcc_refs") or facets(n).get("secc_refs")))
    add("transition_normal", "transition_semantics", n.node_id if n else None,
        "normal (single-exit) transition with governing references",
        "first transition with fanout 1, not a self-loop, with a non-empty ref list")
    n = _first(transitions, lambda n: facets(n).get("is_self_loop"))
    add("transition_self_loop", "transition_semantics", n.node_id if n else None,
        "self-loop — a real transition that must be preserved",
        "first transition whose from and to states are identical")
    n = _first(transitions, lambda n: facets(n).get("sibling_fanout", 0) >= 3)
    add("transition_branching", "transition_semantics", n.node_id if n else None,
        "transition out of a branching state — the model must tell branch from normal",
        "first transition whose state has 3 or more outgoing transitions")
    n = _first(transitions, lambda n: (nodes.get(str(facets(n).get("from_state")))
               or n).metadata_facets.get("is_entry")
               and taken("transition_semantics")(n))
    add("transition_from_entry_state", "transition_semantics", n.node_id if n else None,
        "transition leaving the FSM entry state",
        "first transition whose from_state is the FSM entry state")
    n = _first(transitions, lambda n: (nodes.get(str(facets(n).get("to_state")))
               or n).metadata_facets.get("is_exit"))
    add("transition_to_exit_state", "transition_semantics", n.node_id if n else None,
        "transition into the FSM exit state (terminal)",
        "first transition whose to_state is the FSM exit state")
    n = max(transitions, key=lambda n: len(facets(n).get("evcc_refs") or [])
            + len(facets(n).get("secc_refs") or []), default=None)
    add("transition_multi_actor_refs", "transition_semantics",
        n.node_id if n else None,
        "transition with the most EVCC and SECC references in the corpus",
        "the transition with the largest combined ref-list length",
        ref_count=(len(facets(n).get("evcc_refs") or [])
                   + len(facets(n).get("secc_refs") or [])) if n else None)
    unresolved_tr = sorted({str(u.get("owner_id")) for u in result.unresolved
                            if u.get("kind") == "fsm_requirement_reference"
                            and str(u.get("owner_id", "")).startswith("transition:")
                            and ("transition_semantics", str(u.get("owner_id")))
                            not in used})
    add("transition_unresolved_ref", "transition_semantics",
        unresolved_tr[0] if unresolved_tr else None,
        "transition citing a requirement that does not resolve — retained verbatim",
        "first transition owning an unresolved FSM requirement reference")
    pf_stage = _first(stages, lambda c: bool(c.parallel_features))
    if pf_stage:
        add("transition_parallel_feature", "transition_semantics",
            pf_stage.parallel_features[0]["feature_id"],
            "optional_parallel_feature record — NOT a transition, no from/to state",
            "first stage carrying a parallel-feature record",
            mode_tag=pf_stage.mode, stage_id=pf_stage.stage_id)

    # ---------------- F5 applicability_cue --------------------------------
    def scope(n):
        return (n.metadata_facets or {}).get("applicability_scope")
    for tag, fid, case in (("AC", "applic_ac_only", "clear AC-only evidence"),
                           ("DC", "applic_dc_only", "clear DC-only evidence")):
        n = _first(reqs, lambda n, t=tag: (n.metadata_facets or {}).get("modes") == [t])
        add(fid, "applicability_cue", n.node_id if n else None, case,
            f"first requirement whose resolved transfer_family is exactly [{tag}]",
            mode_tag=tag)
    n = _first(reqs, lambda n: len((n.metadata_facets or {}).get("modes") or []) >= 2)
    add("applic_shared", "applicability_cue", n.node_id if n else None,
        "shared evidence across two or more transfer families",
        "first requirement resolving to two or more transfer families")
    # Package C: the conflict case is no longer restricted to requirements. A
    # requirement's own prose stopped being an applicability surface, so the only
    # remaining explicit-vs-explicit disagreements are between a caption and a section
    # title. Narrowing the search to `reqs` would have quietly emptied this fixture and
    # left the "refuses to adjudicate" behaviour with no example at all.
    conflict_units = [n for n in sorted(result.store.nodes.values(),
                                        key=lambda x: x.node_id)
                      if n.canonical_type in ("requirement", "table", "figure",
                                              "section", "source_unit")
                      and scope(n) == "CONFLICT"]
    add("applic_conflict", "applicability_cue",
        conflict_units[0].node_id if conflict_units else None,
        "conflicting applicability evidence — Phase 2 refuses to adjudicate",
        "first applicability_cue-eligible record whose applicability_scope is CONFLICT")
    # Package C: the record whose PROSE names a mode its structure does not. This is the
    # case `applicability_cue` exists for, and before Package C it was invisible because
    # prose silently set the value instead of raising a question.
    prose_signal_ids = [u["locator"]["unit_id"] for u in result.unresolved
                        if u.get("kind") == "applicability_prose_signal"]
    n = _first(reqs, lambda n: n.node_id in set(prose_signal_ids))
    add("applic_prose_only_signal", "applicability_cue", n.node_id if n else None,
        "a mode named only in the body, never by the structure — a CANDIDATE for "
        "Pass 2, never a Pass 1 value",
        "first requirement carrying an applicability_prose_signal unresolved record")
    n = _first(reqs, lambda n: scope(n) == "UNRESOLVED" and len(n.source_text or "") > 150)
    add("applic_no_evidence", "applicability_cue", n.node_id if n else None,
        "no applicability evidence — must stay unknown, never become COMMON",
        "first requirement with a substantial body and applicability_scope UNRESOLVED")

    # ---------------- F6 relation_generate --------------------------------
    # NOTE: `requirement` is deliberately NOT a legal MENTIONS source in the frozen
    # relation vocabulary, so a requirement's candidate space comes from the body token
    # scan and its Phase 1 refs, not from outgoing MENTIONS edges. Counting MENTIONS here
    # would return 0 for every requirement and silently select nothing.
    def candidate_count(n) -> int:
        from phase2.prompts import verify_token
        body = n.source_text or ""
        if not body:
            return 0
        return sum(1 for m in nodes.values()
                   if m.canonical_type in ("message", "timer", "response_code", "state",
                                           "complex_type")
                   and m.name and len(m.name) >= 4 and verify_token(m.name, body))

    n = _first(reqs, lambda n: candidate_count(n) >= 2 and taken("relation_generate")(n))
    add("rel_gen_supported", "relation_generate", n.node_id if n else None,
        "requirement with several grounded mentions — an explicitly supportable relation",
        "first requirement with 2 or more outgoing MENTIONS edges")
    n = _first(reqs, lambda n: n.node_id in governed and len(n.source_text or "") > 300
               and taken("relation_generate")(n))
    add("rel_gen_implicit", "relation_generate", n.node_id if n else None,
        "FSM-governed requirement with a long body — implicit but supportable relations",
        "first FSM-referenced requirement whose body exceeds 300 chars")
    n = _first(reqs, lambda n: candidate_count(n) >= 4 and taken("relation_generate")(n))
    add("rel_gen_comention_trap", "relation_generate", n.node_id if n else None,
        "requirement mentioning 4+ entities — co-mention must NOT become a relation",
        "first requirement with 4 or more outgoing MENTIONS edges")
    n = _first(reqs, lambda n: candidate_count(n) == 0 and len(n.source_text or "") > 200
               and taken("relation_generate")(n))
    add("rel_gen_empty_candidates", "relation_generate", n.node_id if n else None,
        "requirement with an EMPTY candidate space — the gap must be declared, not filled",
        "first substantial requirement with no grounded mention at all")

    # ---------------- F7 relation_verify ----------------------------------
    gov = _first(sorted(store.edges.values(), key=lambda e: e.edge_id),
                 lambda e: e.relation == "GOVERNS" and e.evidence)
    if gov:
        add("verify_supported_governs", "relation_verify", gov.dst,
            "a real deterministic GOVERNS edge presented for independent verification",
            "first GOVERNS edge in sorted edge-id order",
            src=gov.src, relation="GOVERNS", dst=gov.dst,
            source_passage_id=gov.src)
    ment = _first(sorted(store.edges.values(), key=lambda e: e.edge_id),
                  lambda e: e.relation == "MENTIONS" and e.src.startswith("su:"))
    if ment:
        add("verify_comention_only", "relation_verify", ment.dst,
            "a co-mention presented as if it were a dependency — must be rejected",
            "first MENTIONS edge from a source unit",
            src=ment.src, relation="MENTIONS", dst=ment.dst,
            source_passage_id=ment.src)
    if gov:
        add("verify_reversed_direction", "relation_verify", gov.src,
            "the same GOVERNS edge with its endpoints swapped — direction must fail",
            "the first GOVERNS edge, reversed",
            src=gov.dst, relation="GOVERNS", dst=gov.src,
            source_passage_id=gov.src, deliberately_invalid=True)

    # ---------------- F8 stage_narrative ----------------------------------
    n = max(stages, key=lambda c: (len(c.message_ids), len(c.governing_requirement_ids)),
            default=None)
    add("stage_well_populated", "stage_narrative", n.stage_id if n else None,
        "the best-populated stage card in the corpus",
        "the stage with the most messages, then the most governing requirements",
        mode_tag=n.mode if n else None)
    n = _first(stages, lambda c: bool(c.coverage_gaps))
    add("stage_with_gap", "stage_narrative", n.stage_id if n else None,
        "stage with a declared coverage gap — the gap must be reported, not papered over",
        "first stage with a non-empty coverage_gaps list",
        mode_tag=n.mode if n else None)
    n = _first(stages, lambda c: bool(c.self_loop_transition_ids))
    add("stage_with_self_loop", "stage_narrative", n.stage_id if n else None,
        "stage with a self-loop", "first stage with a self-loop transition",
        mode_tag=n.mode if n else None)
    n = _first(stages, lambda c: bool(c.parallel_features))
    add("stage_with_parallel_feature", "stage_narrative", n.stage_id if n else None,
        "stage carrying an optional parallel feature",
        "first stage with a parallel-feature record", mode_tag=n.mode if n else None)
    # governing_requirement_ids holds only RESOLVED references, so an unresolved one is
    # found on the transition's own ref list, not on the stage's resolved list.
    unresolved_owners = {str(u.get("owner_id")) for u in result.unresolved
                         if u.get("kind") == "fsm_requirement_reference"}
    n = _first(stages, lambda c: bool(
        unresolved_owners & set(c.entry_transition_ids + c.exit_transition_ids))
        or any("no governing requirement" in g for g in c.coverage_gaps))
    add("stage_unresolved_requirement", "stage_narrative", n.stage_id if n else None,
        "stage touching an unresolved requirement reference",
        "first stage whose gaps name a missing governing requirement",
        mode_tag=n.mode if n else None)
    n = _first(sorted(result.mode_routes, key=lambda p: p.route_id),
               lambda p: p.kind == "primary")
    add("mode_route_primary", "stage_narrative", n.route_id if n else None,
        "a whole primary process record",
        "first primary process in sorted id order", mode_tag=n.mode if n else None)

    # ------------------------------------------------------------------
    # PACKAGE F/G/H
    # ------------------------------------------------------------------
    # Same rule as every case above: the FIRST match in sorted id order for a stated
    # structural property, so the set is reproducible and a missing case is a visible gap.
    #
    # `canonical_adjudicate` and `targeted_reconcile` are deliberately ABSENT and are
    # declared as skipped rather than left missing. Both are record-driven — their input is
    # an unresolved mention or a reconciliation group, neither of which exists until an
    # earlier wave has returned — so there is no corpus record to select, and a fixture
    # would have to be synthetic. They are covered by `test_fgh_contracts.py` instead,
    # which is where a synthetic input belongs.
    by_role: dict[str, list[str]] = {}
    for uid in sorted(p1.source_units):
        by_role.setdefault(str(p1.source_units[uid].get("discourse_role")), []).append(uid)

    for fid, family, role, case in (
            ("definition_first_entry", "definition_semantics", "definition_entry",
             "a clause-3 definition entry"),
            ("note_first", "note_semantics", "note", "an ordinary NOTE"),
            ("note_unresolved_first", "note_semantics", "note_unresolved",
             "a NOTE whose Phase 1 association is DECLARED unresolved"),
            ("example_first", "example_semantics", "example", "an EXAMPLE source unit")):
        ids = by_role.get(role) or []
        add(fid, family, ids[0] if ids else None, case,
            f"first {role} source unit in sorted id order")

    normative = sorted(p1.normative_units,
                       key=lambda r: -len(str((p1.normative_units.get(r) or {}).get(
                           "normative_text") or "")))
    add("requirement_assertions_longest", "requirement_assertions",
        f"requirement:{normative[0]}" if normative else None,
        "the LONGEST normative unit — the only shape on which a singular reading is "
        "visibly wrong",
        "normative unit with the most characters of normative_text")
    add("requirement_assertions_shortest", "requirement_assertions",
        f"requirement:{normative[-1]}" if normative else None,
        "a one-clause normative unit, where ONE assertion is the correct answer",
        "normative unit with the fewest characters of normative_text")

    tables_by_rows = sorted(p1.tables,
                            key=lambda t: -len((p1.tables[t] or {}).get("rows") or []))
    add("table_semantics_largest", "table_semantics",
        tables_by_rows[0] if tables_by_rows else None,
        "the largest logical table by row count — where per-row extraction and the "
        "output-token budget both fail first",
        "table with the most parsed rows")
    add("table_semantics_smallest", "table_semantics",
        tables_by_rows[-1] if tables_by_rows else None,
        "the smallest logical table", "table with the fewest parsed rows")

    figs = sorted(p1.figures,
                  key=lambda f: -len(str((p1.figures[f] or {}).get(
                      "detailed_description") or "")))
    add("figure_semantics_full_description", "figure_semantics",
        figs[0] if figs else None,
        "a figure with the fullest DERIVED description — the authority-split case",
        "figure with the longest detailed_description")
    add("figure_semantics_caption_only", "figure_semantics",
        figs[-1] if figs else None,
        "a figure with little or no description, where the caption is all there is",
        "figure with the shortest detailed_description")

    fan_out: dict[str, int] = {}
    for e in store.edges.values():
        if e.relation == "FROM_STATE":
            fan_out[e.dst] = fan_out.get(e.dst, 0) + 1
    states = sorted((nid for nid, n in nodes.items() if n.canonical_type == "state"),
                    key=lambda s: (-fan_out.get(s, 0), s))
    add("fsm_semantics_most_branching", "fsm_semantics",
        states[0] if states else None,
        "the most-branching FSM state — where branch meaning is worth recovering and "
        "where linked-body context reduction fires",
        "state with the most outgoing transitions, ties broken by id")
    terminal = [s for s in states if not fan_out.get(s)]
    add("fsm_semantics_terminal", "fsm_semantics",
        terminal[0] if terminal else None,
        "a state with no outgoing transition — a branch-free case",
        "first state with zero outgoing transitions in sorted id order")

    for fid, family, case in (
            ("canonical_adjudicate_record_driven", "canonical_adjudicate",
             "an ambiguous open mention"),
            ("targeted_reconcile_record_driven", "targeted_reconcile",
             "a triggered reconciliation group")):
        skipped.append({
            "fixture_id": fid, "family": family, "case": case,
            "reason": ("record-driven family: its input is produced by an earlier wave "
                       "and does not exist as a corpus record, so a fixture would be "
                       "synthetic. Covered by tests/phase2/test_fgh_contracts.py")})

    return out, skipped


def coverage_summary(fixtures: list[Fixture], family_names: Iterable[str],
                     skipped: Optional[list[dict[str, str]]] = None) -> dict[str, Any]:
    by_family: dict[str, int] = {}
    by_mode: dict[str, int] = {}
    for f in fixtures:
        by_family[f.family] = by_family.get(f.family, 0) + 1
        by_mode[f.mode_tag] = by_mode.get(f.mode_tag, 0) + 1
    missing = sorted(set(family_names) - set(by_family))
    return {
        "total": len(fixtures),
        "by_family": dict(sorted(by_family.items())),
        "by_mode": dict(sorted(by_mode.items())),
        "families_without_a_fixture": missing,
        "mode_tags_required": list(MODE_TAGS),
        "mode_tags_missing": sorted(set(MODE_TAGS) - set(by_mode)),
        "cases": sorted(f.case for f in fixtures),
        "cases_with_no_corpus_match": sorted(
            (skipped or []), key=lambda d: d["fixture_id"]),
        "selection_is_property_driven": True,
        "note": "each fixture is the FIRST match in sorted id order for a stated "
                "structural property, so the set is reproducible and a missing case is a "
                "visible gap rather than a silent omission",
    }
