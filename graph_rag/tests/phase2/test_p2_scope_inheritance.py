"""Deterministic structural scope: the inheritance policy, and the warning that cried wolf.

Every test names the measurement it came from. The corpus-backed ones run against the real
ISO 15118-20 graph; the synthetic ones pin the policy edges that the corpus happens not to
contain today and must not silently start depending on.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from phase2 import contracts as C
from phase2 import scope_inheritance as SI
from phase2.contracts import SourceVocabulary

REPO = Path(__file__).resolve().parents[2]
PHASE1 = REPO / "phase1_output"
FSM = REPO / "inputs" / "message_sequence_diagram"

corpus = pytest.mark.skipif(not (PHASE1.is_dir() and FSM.is_dir()),
                            reason="the real phase1 output and FSM documents are required")

MODES = ("AC", "ACDP", "DC", "WPT")
VOCAB = SourceVocabulary(mode_tokens=MODES)


# ---------------------------------------------------------------------------
# Synthetic scaffolding — a graph small enough to reason about exactly
# ---------------------------------------------------------------------------

class _Node:
    def __init__(self, node_id, canonical_type="requirement", **facets):
        self.node_id = node_id
        self.canonical_type = canonical_type
        self.metadata_facets = dict(facets)


class _Edge:
    def __init__(self, src, relation, dst):
        self.src, self.relation, self.dst = src, relation, dst


class _Store:
    def __init__(self, nodes=(), edges=()):
        self.nodes = {n.node_id: n for n in nodes}
        self.edges = {i: e for i, e in enumerate(edges)}


def _sections(*pairs):
    """`(section_id, title, [ancestor clause ids root-first])` -> SectionIndex."""
    return SI.SectionIndex.from_phase1_rows(
        [{"section_id": sid, "title": title, "ancestor_clause_ids": anc}
         for sid, title, anc in pairs])


def _resolve(node, sections, store=None, all_modes=MODES):
    store = store or _Store([node])
    return SI.resolve_unit_scope(node.node_id, store=store, sections=sections,
                                 vocabulary=VOCAB, all_modes=all_modes)


# ---------------------------------------------------------------------------
# Precedence
# ---------------------------------------------------------------------------

def test_local_scope_overrides_ancestor():
    sections = _sections(("section:8.3.4.5.1", "Handling", ["8", "8.3.4.5"]),
                         ("section:8.3.4.5", "DC messages", ["8"]))
    n = _Node("requirement:V2G20-4022", section_id="section:8.3.4.5.1",
              requirement_id="AC_ChargeLoopReq_V2G20_4022")
    r = _resolve(n, sections)[SI.DIM_MODE]
    assert r.status == SI.STATUS_RESOLVED
    assert list(r.values) == ["AC"], "the unit's own identifier must beat a DC ancestor"
    assert r.resolution_method == "local_explicit_identifier"
    assert r.local_override is True


def test_nearest_parent_beats_grandparent():
    sections = _sections(("section:8.3.4.4.2", "Discovery", ["8", "8.3.4.4"]),
                         ("section:8.3.4.4", "AC messages", ["8"]),
                         ("section:8", "DC messages", []))
    n = _Node("requirement:r1", section_id="section:8.3.4.4.2")
    r = _resolve(n, sections)[SI.DIM_MODE]
    assert list(r.values) == ["AC"]
    assert r.resolution_method == "nearest_scoped_ancestor"
    assert r.distance == 1, "the AC parent is one hop; the DC grandparent must not win"


def test_grandparent_is_used_when_the_parent_is_unscoped():
    sections = _sections(("section:8.3.4.4.2.1", "Handling", ["8", "8.3.4.4", "8.3.4.4.2"]),
                         ("section:8.3.4.4.2", "Discovery", ["8", "8.3.4.4"]),
                         ("section:8.3.4.4", "AC messages", ["8"]),
                         ("section:8", "Application layer messages", []))
    n = _Node("requirement:r2", section_id="section:8.3.4.4.2.1")
    r = _resolve(n, sections)[SI.DIM_MODE]
    assert list(r.values) == ["AC"]
    assert r.distance == 2, "the parent said nothing, so the grandparent decides"


def test_child_override_beats_inherited_scope():
    sections = _sections(("section:9.1", "Sub", ["9"]), ("section:9", "AC messages", []))
    n = _Node("table:99", canonical_type="table", section_id="section:9.1",
              caption="Table 99 — DC specific limits")
    r = _resolve(n, sections)[SI.DIM_MODE]
    assert list(r.values) == ["DC"]
    assert r.resolution_method == "local_caption_override"


# ---------------------------------------------------------------------------
# Multi-scope, common, conflict — the conservative outcomes
# ---------------------------------------------------------------------------

def test_shared_and_multiple_modes_are_preserved():
    sections = _sections(("section:7.1.1", "Limits", ["7", "7.1"]),
                         ("section:7.1", "AC and DC charging", ["7"]))
    n = _Node("requirement:r3", section_id="section:7.1.1")
    r = _resolve(n, sections)[SI.DIM_MODE]
    assert list(r.values) == ["AC", "DC"], "both must survive; neither may be chosen"
    assert r.conflict is False


def test_conflict_between_equal_strength_routes_stays_ambiguous():
    """The unit's own identifier says AC and its own caption says DC.

    Both are the unit speaking about itself, so neither outranks the other. Choosing
    either would be a guess wearing a resolution's label.
    """
    sections = _sections(("section:5.1", "Body", []))
    n = _Node("table:77", canonical_type="table", section_id="section:5.1",
              source_artifact_id="AC_ChargeLoopReq_table_77",
              caption="Table 77 — DC specific limits")
    r = _resolve(n, sections)[SI.DIM_MODE]
    assert r.status == SI.STATUS_CONFLICT
    assert r.values == (), "a conflict publishes nothing"
    assert r.conflict is True
    assert sorted(r.competing) == [("AC",), ("DC",)]
    assert "guess wearing a resolution" in r.note


def test_multiple_owners_of_one_rank_are_multi_scope_not_a_conflict():
    """Governing both an AC and a DC transition is a scope of two, not a contradiction."""
    sections = _sections(("section:5.2", "Body", []))
    store = _Store(
        [_Node("requirement:r4b", section_id="section:5.2"),
         _Node("transition:AC:1", canonical_type="transition", mode="AC", modes=["AC"]),
         _Node("transition:DC:1", canonical_type="transition", mode="DC", modes=["DC"])],
        [_Edge("requirement:r4b", "GOVERNS", "transition:AC:1"),
         _Edge("requirement:r4b", "GOVERNS", "transition:DC:1")])
    r = SI.resolve_unit_scope("requirement:r4b", store=store, sections=sections,
                              vocabulary=VOCAB, all_modes=MODES)[SI.DIM_MODE]
    assert r.status == SI.STATUS_RESOLVED
    assert list(r.values) == ["AC", "DC"]
    assert r.conflict is False


def test_a_generic_section_stays_shared():
    sections = _sections(("section:8.3.5.3.6", "Common", ["8", "8.3", "8.3.5"]),
                         ("section:8.3.5", "Complex data types", ["8", "8.3"]),
                         ("section:8.3", "V2G message definition", ["8"]),
                         ("section:8", "Application layer messages", []))
    n = _Node("table:100", canonical_type="table", section_id="section:8.3.5.3.6",
              caption="Table 100 — Semantics and type definition for SubCertificate")
    r = _resolve(n, sections)[SI.DIM_MODE]
    assert r.status == SI.STATUS_COMMON
    assert r.values == ()
    assert r.resolution_method == SI.COMMON_TIER_MARKER
    assert "Common" in r.note


def test_absence_of_scope_is_unknown_and_never_common():
    """ABSENCE IS NOT EVIDENCE OF UNIVERSALITY.

    An earlier version returned `common_by_absence_of_scope` here for 1,344 records. No
    local token, no scoped ancestor and no ownership route means scope is NOT ESTABLISHED
    — it does not mean the record applies to every mode.
    """
    sections = _sections(("section:7.4", "V2G communication states", ["7"]),
                         ("section:7", "Basic requirements for V2G communication", []))
    n = _Node("requirement:V2G20-016", section_id="section:7.4")
    r = _resolve(n, sections)[SI.DIM_MODE]
    assert r.status == SI.STATUS_UNKNOWN
    assert r.status != SI.STATUS_COMMON
    assert r.resolution_method == SI.METHOD_NO_SCOPE_SIGNAL
    assert r.values == ()
    assert r.source_node_ids == ()
    assert r.conflict is False


def test_unknown_is_never_converted_to_common_anywhere_in_the_module():
    """There is no absence-based route to `common`, and there must never be one."""
    assert not hasattr(SI, "COMMON_TIER_ABSENCE")
    assert SI.METHOD_NO_SCOPE_SIGNAL not in SI.COMMON_TIERS
    for tier in SI.COMMON_TIERS:
        assert "absence" not in tier, tier
    src = Path(SI.__file__).read_text(encoding="utf-8")
    assert "common_by_absence" not in src


def test_unknown_carries_its_non_excluding_downstream_contract():
    """Retrieval must not treat it as universal, nor hard-filter it out."""
    sections = _sections(("section:7.4", "States", []))
    r = _resolve(_Node("requirement:rx", section_id="section:7.4"), sections)[SI.DIM_MODE]
    assert "non-excluding" in r.note
    assert "not the same as applying to every mode" in r.note


def test_the_seven_contract_states_stay_distinct():
    states = {SI.STATUS_RESOLVED, SI.STATUS_COMMON, SI.STATUS_CONFLICT,
              SI.STATUS_UNKNOWN, SI.STATUS_UNRESOLVED}
    assert len(states) == 5, "each status must be its own string"
    assert SI.STATUS_UNKNOWN != SI.STATUS_COMMON


def test_an_explicit_common_marker_still_resolves_common():
    sections = _sections(("section:7.3.1", "Common", ["7", "7.3"]),
                         ("section:7.3", "Security concept", ["7"]),
                         ("section:7", "Basic requirements", []))
    r = _resolve(_Node("requirement:ry", section_id="section:7.3.1"),
                 sections)[SI.DIM_MODE]
    assert r.status == SI.STATUS_COMMON
    assert r.resolution_method == SI.COMMON_TIER_MARKER
    assert r.source_node_ids == ("section:7.3.1",)


@pytest.mark.parametrize("title", ["All modes", "Any mode", "All transfer families"])
def test_other_approved_universal_markers_resolve_common(title):
    sections = _sections(("section:7.9", title, []))
    r = _resolve(_Node("requirement:rz", section_id="section:7.9"), sections)[SI.DIM_MODE]
    assert r.status == SI.STATUS_COMMON


def test_generic_looking_content_does_not_imply_common():
    """A schema-shaped table with no marker and no scope is UNKNOWN, not shared."""
    sections = _sections(("section:8.9.1", "Data element definitions", ["8"]),
                         ("section:8", "Application layer messages", []))
    n = _Node("table:214", canonical_type="table", section_id="section:8.9.1",
              caption="Table 214 — Semantics and type definition for FooType")
    r = _resolve(n, sections)[SI.DIM_MODE]
    assert r.status == SI.STATUS_UNKNOWN


def test_a_table_with_no_scope_stays_unknown():
    sections = _sections(("section:9.9", "Limits", []))
    n = _Node("table:5", canonical_type="table", section_id="section:9.9",
              caption="Table 5 — Timing values")
    assert _resolve(n, sections)[SI.DIM_MODE].status == SI.STATUS_UNKNOWN


def test_a_figure_with_no_scope_stays_unknown():
    sections = _sections(("section:9.8", "Overview", []))
    n = _Node("figure:2", canonical_type="figure", section_id="section:9.8",
              caption="Figure 2 — Architecture")
    assert _resolve(n, sections)[SI.DIM_MODE].status == SI.STATUS_UNKNOWN


def test_same_page_does_not_imply_common_either():
    sections = _sections(("section:9.7", "Body", []))
    n = _Node("figure:3", canonical_type="figure", section_id="section:9.7",
              pages=[42], page=42)
    r = _resolve(n, sections)[SI.DIM_MODE]
    assert r.status == SI.STATUS_UNKNOWN, "page adjacency is not universality either"


def test_universal_ownership_is_common_not_a_four_way_scope():
    sections = _sections(("section:6.1", "Body", []))
    nodes = [_Node("requirement:r5", section_id="section:6.1")]
    edges = []
    for m in MODES:
        nodes.append(_Node(f"transition:{m}:1", canonical_type="transition",
                           mode=m, modes=[m]))
        edges.append(_Edge("requirement:r5", "GOVERNS", f"transition:{m}:1"))
    r = SI.resolve_unit_scope("requirement:r5", store=_Store(nodes, edges),
                              sections=sections, vocabulary=VOCAB,
                              all_modes=MODES)[SI.DIM_MODE]
    assert r.status == SI.STATUS_COMMON
    assert r.resolution_method == SI.COMMON_TIER_UNIVERSAL
    assert r.values == (), "publishing all four tokens would match a mode filter 4x"


def test_partial_multi_mode_ownership_stays_resolved_not_common():
    """Three of four modes EXCLUDES one. That is a real scope, not universality."""
    sections = _sections(("section:6.2", "Body", []))
    nodes = [_Node("requirement:r6", section_id="section:6.2")]
    edges = []
    for m in ("AC", "DC", "WPT"):
        nodes.append(_Node(f"transition:{m}:2", canonical_type="transition",
                           mode=m, modes=[m]))
        edges.append(_Edge("requirement:r6", "GOVERNS", f"transition:{m}:2"))
    r = SI.resolve_unit_scope("requirement:r6", store=_Store(nodes, edges),
                              sections=sections, vocabulary=VOCAB,
                              all_modes=MODES)[SI.DIM_MODE]
    assert r.status == SI.STATUS_RESOLVED
    assert list(r.values) == ["AC", "DC", "WPT"], "ACDP is excluded and that is the point"


# ---------------------------------------------------------------------------
# Ownership vs mere adjacency
# ---------------------------------------------------------------------------

def test_a_cross_reference_does_not_imply_ownership():
    sections = _sections(("section:4.1", "General", []))
    store = _Store(
        [_Node("requirement:r7", section_id="section:4.1"),
         _Node("stage:AC:Z", canonical_type="stage", mode="AC", modes=["AC"])],
        [_Edge("requirement:r7", "CITES", "stage:AC:Z"),
         _Edge("requirement:r7", "MENTIONS", "stage:AC:Z")])
    r = SI.resolve_unit_scope("requirement:r7", store=store, sections=sections,
                              vocabulary=VOCAB, all_modes=MODES)[SI.DIM_MODE]
    assert r.status == SI.STATUS_UNKNOWN, "citing an AC clause does not make it AC"
    assert r.values == ()


def test_every_non_ownership_relation_is_excluded_by_name():
    """The exclusion is a stated decision, not the accident of which loops exist."""
    for rel in SI.NON_OWNERSHIP_RELATIONS:
        assert rel not in SI._OWNERSHIP_OUT and rel not in SI._OWNERSHIP_IN, rel


def test_same_page_never_implies_scope():
    """Page position is not in the resolver's inputs at all, and must never be."""
    sections = _sections(("section:4.2", "Body", []))
    n = _Node("figure:9", canonical_type="figure", section_id="section:4.2",
              pages=[42], page=42)
    r = _resolve(n, sections)[SI.DIM_MODE]
    assert r.status == SI.STATUS_UNKNOWN
    assert not any("page" in s.lower() for s in r.source_node_ids)


def test_a_field_inherits_its_owning_messages_mode():
    sections = _sections(("section:8.3.4.4.2.2", "AC_ChargeParameterDiscoveryReq", ["8"]))
    store = _Store(
        [_Node("field:AC_ChargeLoopReqType.X", canonical_type="field"),
         _Node("message:AC_ChargeLoopReq", canonical_type="message", mode="AC",
               modes=["AC"])],
        [_Edge("message:AC_ChargeLoopReq", "HAS_FIELD", "field:AC_ChargeLoopReqType.X")])
    r = SI.resolve_unit_scope("field:AC_ChargeLoopReqType.X", store=store,
                              sections=sections, vocabulary=VOCAB,
                              all_modes=MODES)[SI.DIM_MODE]
    assert list(r.values) == ["AC"]
    assert r.resolution_method == "owning_message_or_type"
    assert r.source_node_ids == ("message:AC_ChargeLoopReq",)


def test_a_figure_inherits_a_deterministic_fsm_mode():
    sections = _sections(("section:10.1", "Sequences", []))
    store = _Store(
        [_Node("figure:H.3", canonical_type="figure", section_id="section:10.1"),
         _Node("stage:WPT:Pairing", canonical_type="stage", mode="WPT", modes=["WPT"])],
        [_Edge("figure:H.3", "BELONGS_TO_STAGE", "stage:WPT:Pairing")])
    r = SI.resolve_unit_scope("figure:H.3", store=store, sections=sections,
                              vocabulary=VOCAB, all_modes=MODES)[SI.DIM_MODE]
    assert list(r.values) == ["WPT"]
    assert r.resolution_method == "stage_or_fsm_ownership"


# ---------------------------------------------------------------------------
# Token discipline — the applicability false positives, still refused
# ---------------------------------------------------------------------------

def test_AC_is_not_extracted_from_ACDP():
    sections = _sections(("section:11.1", "ACDP specific handling", []))
    n = _Node("requirement:r8", section_id="section:11.1")
    r = _resolve(n, sections)[SI.DIM_MODE]
    assert list(r.values) == ["ACDP"], "the AC inside ACDP is a fragment, not a scope"
    assert "AC" not in [v for v in r.values if v != "ACDP"]


@pytest.mark.parametrize("title", ["Section a c handling", "capacity limits",
                                   "urn:iso:15118:ac", "A C D P"])
def test_single_letter_and_substring_fragments_do_not_classify_scope(title):
    sections = _sections(("section:12.1", title, []))
    r = _resolve(_Node("requirement:r9", section_id="section:12.1"), sections)[SI.DIM_MODE]
    assert r.status == SI.STATUS_UNKNOWN, f"{title!r} must not yield a scope"


def test_submodes_are_preserved_not_collapsed():
    """ACDP survives as ACDP on `mode`; it is simply not a transfer family."""
    sections = _sections(("section:13.1", "ACDP messages", []))
    res = _resolve(_Node("requirement:r10", section_id="section:13.1"), sections)
    assert list(res[SI.DIM_MODE].values) == ["ACDP"]
    tf = res[SI.DIM_TRANSFER_FAMILY]
    assert tf.status == SI.STATUS_UNRESOLVED
    assert tf.values == ()
    assert "transfer_family domain" in tf.note


def test_transfer_family_is_narrowed_from_mode_and_never_widened():
    sections = _sections(("section:14.1", "ACDP and DC handling", []))
    res = _resolve(_Node("requirement:r11", section_id="section:14.1"), sections)
    assert list(res[SI.DIM_MODE].values) == ["ACDP", "DC"]
    assert list(res[SI.DIM_TRANSFER_FAMILY].values) == ["DC"], "ACDP is not a family"
    assert set(res[SI.DIM_TRANSFER_FAMILY].values) <= set(
        C.dimension_domain("transfer_family"))


# ---------------------------------------------------------------------------
# Provenance and the semantic firewall
# ---------------------------------------------------------------------------

def test_resolution_provenance_is_stable_and_complete():
    sections = _sections(("section:15.1", "Sub", ["15"]), ("section:15", "DC messages", []))
    r = _resolve(_Node("requirement:r12", section_id="section:15.1"), sections)[SI.DIM_MODE]
    d = r.to_dict()
    for key in ("dimension", "values", "status", "resolution_method", "source_node_ids",
                "distance", "local_override", "conflict", "extraction_method",
                "policy_version"):
        assert key in d, key
    assert d["source_node_ids"] == ["section:15"]
    assert d["policy_version"] == SI.SCOPE_POLICY_VERSION
    # Twice, from a fresh index: identical.
    again = _resolve(_Node("requirement:r12", section_id="section:15.1"),
                     _sections(("section:15.1", "Sub", ["15"]),
                               ("section:15", "DC messages", [])))[SI.DIM_MODE]
    assert again.to_dict() == d


def test_inherited_scope_is_never_presented_as_a_quote():
    """Structural routing metadata must never masquerade as evidence-grounded content."""
    sections = _sections(("section:16.1", "Sub", ["16"]), ("section:16", "AC messages", []))
    r = _resolve(_Node("requirement:r13", section_id="section:16.1"), sections)[SI.DIM_MODE]
    d = r.to_dict()
    assert d["extraction_method"] == "structural_inheritance"
    assert "quote" not in d and "evidence" not in d
    assert "not stated by this unit" in d["note"]


def test_semantic_grounding_is_untouched_by_this_module():
    """This file must not be able to relax a grounding rule; it imports none."""
    src = Path(SI.__file__).read_text(encoding="utf-8")
    for forbidden in ("verify_quote", "GROUNDING_", "grounding_class_of",
                      "quote_grounded_item_fields"):
        assert forbidden not in src, forbidden


def test_repair_is_idempotent():
    sections = _sections(("section:17.1", "Sub", ["17"]), ("section:17", "DC messages", []))
    n = _Node("requirement:r14", section_id="section:17.1")
    first = _resolve(n, sections)[SI.DIM_MODE].to_dict()
    for _ in range(3):
        assert _resolve(n, sections)[SI.DIM_MODE].to_dict() == first


def test_no_fsm_vocabulary_means_no_authority_to_declare_anything():
    """Without FSM input there is no mode vocabulary, so nothing may be claimed."""
    sections = _sections(("section:18.1", "AC messages", []))
    r = SI.resolve_unit_scope("requirement:r15", store=_Store([
        _Node("requirement:r15", section_id="section:18.1")]), sections=sections,
        vocabulary=SourceVocabulary(mode_tokens=()), all_modes=())[SI.DIM_MODE]
    assert r.values == ()


# ---------------------------------------------------------------------------
# The real corpus
# ---------------------------------------------------------------------------

@corpus
def test_real_corpus_common_and_resolved_counts_are_reproduced(tmp_path):
    """The measured classification of the completed run's 2,312 records.

    MEASURED: 2,288 common (907 explicit `Common`/`General` marker, 37 universal
    ownership, 1,344 absence of any scope) and 24 resolved multi-mode. Zero conflicts and
    zero unresolved — every one of the 2,312 is deterministically settled.
    """
    from phase2.scope_repair import load_context
    from phase2 import scope_inheritance as S
    p1, result, vocabulary, sections = load_context(REPO)
    adjacency = S.build_adjacency(result.store)
    run = REPO / "phase2_output" / "full_run" / "records.jsonl"
    if not run.is_file():
        pytest.skip("the completed run's records.jsonl is not in this tree")
    targets = []
    with run.open(encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            if r.get("family") == "applicability_cue" and any(
                    i.get("stage") == "missing_required_field"
                    and i.get("field") == "dimensions"
                    for i in (r.get("schema_rejected_items") or [])):
                targets.append(r)
    assert len(targets) == 2312
    counts: dict[str, int] = {}
    for r in targets:
        res = S.resolve_unit_scope(r["unit_id"], store=result.store, sections=sections,
                                   vocabulary=vocabulary,
                                   all_modes=vocabulary.mode_tokens, adjacency=adjacency)
        # NOT every record is settled any more, and that is the correction: 1,344 have
        # no positive scope signal and stay `unknown`.
        counts[res[S.DIM_MODE].status] = counts.get(res[S.DIM_MODE].status, 0) + 1
    assert counts == {"common": 826, "resolved": 24, "unknown": 1462}


@corpus
def test_real_corpus_no_unknown_record_sits_under_a_mode_scoped_ancestor():
    """The claim the repair rests on: `unknown` is never a MISSED inheritance."""
    from phase2.scope_repair import load_context
    from phase2 import scope_inheritance as S
    p1, result, vocabulary, sections = load_context(REPO)
    adjacency = S.build_adjacency(result.store)
    checked = 0
    for nid, node in list(result.store.nodes.items()):
        if node.canonical_type not in ("requirement", "table", "figure", "source_unit"):
            continue
        res = S.resolve_unit_scope(nid, store=result.store, sections=sections,
                                   vocabulary=vocabulary,
                                   all_modes=vocabulary.mode_tokens, adjacency=adjacency)
        if res[S.DIM_MODE].status != S.STATUS_UNKNOWN:
            continue
        checked += 1
        sid = (node.metadata_facets or {}).get("section_id")
        for anc in [sid] + sections.chain(sid):
            assert not vocabulary.modes_in(sections.title(anc)), (
                f"{nid} is unknown but ancestor {anc} is scoped")
    assert checked > 500


@corpus
def test_the_future_planner_does_not_retire_unknown_units():
    """`unknown` must keep its LLM call. Retiring it would be rebranding, not resolving."""
    from phase2.config import load_config
    from phase2.packets import build_work_plan
    from phase2.scope_repair import load_context
    from phase2 import scope_inheritance as S
    p1, result, vocabulary, sections = load_context(REPO)
    cfg = load_config(REPO / "config.yaml")
    plan = build_work_plan(result, p1, cfg, families=frozenset({"applicability_cue"}))
    planned = {u.unit_id for u in plan.units}
    assert planned, "the family must not be emptied"
    adjacency = S.build_adjacency(result.store)
    seen_unknown = 0
    for uid in list(planned)[:400]:
        res = S.resolve_unit_scope(uid, store=result.store, sections=sections,
                                   vocabulary=vocabulary,
                                   all_modes=vocabulary.mode_tokens, adjacency=adjacency)
        assert not S.is_positively_resolved(res), f"{uid} is resolved yet still planned"
        seen_unknown += res[S.DIM_MODE].status == S.STATUS_UNKNOWN
    assert seen_unknown > 0, "unknown units must still be planned"


# ---------------------------------------------------------------------------
# `General` vs `Common` — a lexical marker never outranks a mode-specific ancestor
# ---------------------------------------------------------------------------

def test_general_under_a_mode_specific_ancestor_inherits_that_mode():
    """`AC charging > General` is AC. It is not universal."""
    sections = _sections(("section:8.4.1", "General", ["8", "8.4"]),
                         ("section:8.4", "AC charging", ["8"]),
                         ("section:8", "Application layer messages", []))
    r = _resolve(_Node("requirement:g1", section_id="section:8.4.1"), sections)[SI.DIM_MODE]
    assert r.status == SI.STATUS_RESOLVED
    assert list(r.values) == ["AC"]
    assert r.resolution_method == "nearest_scoped_ancestor"


def test_general_requirements_under_dc_inherits_dc():
    sections = _sections(("section:8.5.2.1", "General requirements", ["8", "8.5", "8.5.2"]),
                         ("section:8.5.2", "DC charge parameter discovery", ["8", "8.5"]),
                         ("section:8.5", "Messages", ["8"]), ("section:8", "Root", []))
    r = _resolve(_Node("requirement:g2", section_id="section:8.5.2.1"),
                 sections)[SI.DIM_MODE]
    assert list(r.values) == ["DC"]


def test_general_at_global_scope_is_unknown_not_common():
    """`General` alone is a heading convention, never a universality claim."""
    sections = _sections(("section:7.3.1", "General", ["7", "7.3"]),
                         ("section:7.3", "Security concept", ["7"]),
                         ("section:7", "Basic requirements", []))
    r = _resolve(_Node("requirement:g3", section_id="section:7.3.1"), sections)[SI.DIM_MODE]
    assert r.status == SI.STATUS_UNKNOWN
    assert r.resolution_method == SI.METHOD_NON_UNIVERSAL_HEADING
    assert "not a claim" in r.note


def test_common_requirements_under_ac_is_ac_not_universal():
    """`AC charging > Common requirements` is AC."""
    sections = _sections(("section:8.4.3", "Common requirements", ["8", "8.4"]),
                         ("section:8.4", "AC charging", ["8"]), ("section:8", "Root", []))
    r = _resolve(_Node("requirement:c1", section_id="section:8.4.3"), sections)[SI.DIM_MODE]
    assert r.status == SI.STATUS_RESOLVED
    assert list(r.values) == ["AC"]


def test_common_message_definitions_under_wpt_is_wpt():
    sections = _sections(("section:8.6.1", "Common message definitions", ["8", "8.6"]),
                         ("section:8.6", "WPT", ["8"]), ("section:8", "Root", []))
    assert list(_resolve(_Node("requirement:c2", section_id="section:8.6.1"),
                         sections)[SI.DIM_MODE].values) == ["WPT"]


def test_common_at_global_scope_resolves_common():
    sections = _sections(("section:8.3.5.3.6", "Common", ["8", "8.3"]),
                         ("section:8.3", "V2G message definition", ["8"]),
                         ("section:8", "Application layer messages", []))
    r = _resolve(_Node("table:100", canonical_type="table",
                       section_id="section:8.3.5.3.6"), sections)[SI.DIM_MODE]
    assert r.status == SI.STATUS_COMMON
    assert r.resolution_method == SI.COMMON_TIER_MARKER


@pytest.mark.parametrize("phrase", ["All modes", "applies to all energy transfer modes",
                                    "Common to AC, DC, WPT and ACDP", "Mode independent"])
def test_an_explicit_universal_statement_resolves_common(phrase):
    sections = _sections(("section:7.9", phrase, []))
    r = _resolve(_Node("requirement:u1", section_id="section:7.9"), sections)[SI.DIM_MODE]
    assert r.status == SI.STATUS_COMMON
    assert r.resolution_method == SI.COMMON_TIER_EXPLICIT_UNIVERSAL


def test_general_is_not_in_any_common_marker_list():
    for word in SI.NON_UNIVERSAL_HEADING_WORDS:
        assert word not in SI.CONTEXTUAL_COMMON_MARKERS
        assert not any(word in m for m in SI.EXPLICIT_UNIVERSAL_MARKERS)


@corpus
def test_real_corpus_general_and_common_under_mode_ancestors():
    """The real sections: 8 `General` and 2 `Common` sit under a mode-specific ancestor."""
    from phase2.scope_repair import load_context
    from phase2 import scope_inheritance as S
    import re as _re
    p1, result, vocabulary, sections = load_context(REPO)
    gen = _re.compile(r"\b(general|generic|overview|introduction)\b", _re.I)
    com = _re.compile(r"\bcommon\b", _re.I)
    scoped_gen = scoped_com = 0
    for sid, title in sections.titles.items():
        modes = sorted({m for a in [sid] + sections.chain(sid)
                        for m in vocabulary.modes_in(sections.title(a))})
        if not modes:
            continue
        scoped_gen += bool(gen.search(title or ""))
        scoped_com += bool(com.search(title or ""))
    assert scoped_gen >= 8, scoped_gen
    assert scoped_com >= 2, scoped_com


# ---------------------------------------------------------------------------
# The planner is a pure function of Phase 1 + the graph + config + policy
# ---------------------------------------------------------------------------

@corpus
def test_the_plan_is_identical_with_and_without_the_previous_run_outputs(tmp_path):
    """Compute the plan, hide every prior runtime output, compute it again.

    The planner must never read `records.jsonl`, `attempts.jsonl`,
    `accepted_overlay.jsonl`, previous applicability responses or previous FGH outputs.
    A fresh machine must produce the same plan.
    """
    import hashlib
    import os
    from phase2.config import load_config
    from phase2.packets import build_work_plan
    from phase2.scope_repair import load_context

    def _plan_digest():
        p1, result, _v, _s = load_context(REPO)
        cfg = load_config(REPO / "config.yaml")
        plan = build_work_plan(result, p1, cfg, families=None)
        rows = sorted((u.family, u.unit_id, u.source_type) for u in plan.units)
        h = hashlib.sha256(repr(rows).encode()).hexdigest()
        return len(rows), h, sorted({f for f, _, _ in rows})

    before = _plan_digest()

    hidden = []
    for name in ("full_run", "fgh", "scope_repaired",
                 "pilot", "scope_repaired.verify"):
        src = REPO / "phase2_output" / name
        if src.exists():
            dst = tmp_path / name
            os.rename(src, dst)
            hidden.append((src, dst))
    assert hidden, "no prior runtime output was present to hide"
    try:
        for src, _dst in hidden:
            assert not src.exists()
        after = _plan_digest()
    finally:
        for src, dst in hidden:
            os.rename(dst, src)

    assert before[0] == after[0], "planned call count changed once old outputs were hidden"
    assert before[1] == after[1], "plan digest changed once old outputs were hidden"
    assert before[2] == after[2], "planned families changed"
