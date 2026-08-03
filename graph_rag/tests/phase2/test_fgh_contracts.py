"""Package F/G/H — the contract-level invariants, each with a test that can FAIL.

EVERY TEST HERE HAS A PAIRED NEGATIVE. That is a rule this repository learned the
expensive way twice: `stage_coverage_gaps_declared` was literally ``ok=True`` and could
not fail, and `eight_prompt_families_declared` was a count literal that a *correct* change
broke. A gate that cannot fail is not a gate, so where a test asserts "X is refused" there
is a sibling asserting "the legitimate version of X is accepted" — otherwise a check that
refuses everything would pass.
"""
from __future__ import annotations

import json

import pytest

from phase2 import semantics as CAN
from phase2 import semantics as H
from phase2 import semantics as REC
from phase2 import semantics as RP
from phase2.validation import (check_authority, check_condition_groups,

                                         check_id_closure, check_item_numerics,
                                         check_relation_proposals, fgh_checks,
                                         yield_report)
from phase2 import schemas as OS
from phase2.schemas import PromptContractError
from phase2.prompts import (FGH_FAMILIES, F_ENRICHMENT_FAMILIES,
                                            SOURCE_ROLE_FAMILY)
from phase2.prompts import FAMILY_NAMES, REGISTRY, specialisation_report

# Canonical-envelope shim: these tests assert VALIDATION behaviour and were written
# against the flat shape. The wire shape has its own tests in
# test_p2_canonical_contract.py. See _envelope.py for why.
from tests.phase2._envelope import as_envelope as _as_envelope
from tests.phase2._envelope import wrap_validate as _wrap_validate


class _Packet:
    """The minimum a validator needs. Deliberately not the real class: these checks must
    work on a shape, not on a 14,774-node graph."""

    def __init__(self, metadata=None, primary_text="", linked=()):
        self.metadata = dict(metadata or {})
        self._primary = primary_text
        self.linked = list(linked)
        self.neighbours = []
        self.derived = []
        self.candidates = []
        self.primary = []

    def primary_text(self):
        return self._primary


# ===========================================================================
# The registry
# ===========================================================================

def test_every_fgh_family_is_registered_and_schedulable():
    """A family defined and not exported is unschedulable, and the failure reads as
    'the family made no calls' rather than as an error."""
    from phase2.config import ALL_FAMILIES
    for fam in FGH_FAMILIES:
        assert fam.name in REGISTRY
        assert fam.name in FAMILY_NAMES
        assert fam.name in ALL_FAMILIES


def test_the_registry_refuses_a_duplicate_family_name():
    """The negative half. A duplicate silently replaced the first family before."""
    import phase2.prompts as R
    original = R._PRE_FGH
    try:
        R._PRE_FGH = original + (original[0],)
        with pytest.raises(ValueError, match="duplicate prompt family name"):
            R._registry()
    finally:
        R._PRE_FGH = original


def test_families_share_item_shapes_but_no_prompt():
    """Package F shares SHAPES via open_semantics. Sharing a prompt would be a different
    thing entirely, and this is what makes the difference checkable."""
    rep = specialisation_report()
    assert rep["all_distinct"] is True
    assert rep["distinct_semantic_tasks"] == rep["family_count"]
    assert rep["distinct_system_prompts"] == rep["family_count"]
    assert rep["distinct_instructions"] == rep["family_count"]
    assert rep["distinct_response_schemas"] == rep["family_count"]
    assert rep["unified_prompt_used"] is False


def test_the_three_previously_unsupported_roles_now_have_a_family():
    """Package E left note / definition_entry / example EXPLICITLY_UNSUPPORTED."""
    for role in ("definition_entry", "note", "note_unresolved", "example"):
        assert role in SOURCE_ROLE_FAMILY
        assert SOURCE_ROLE_FAMILY[role] in REGISTRY


def test_every_f_family_is_multi_item_by_contract():
    """A singular schema teaches a model to return one item. Every F family's output
    carries at least one list field, and its instruction says so."""
    for name in F_ENRICHMENT_FAMILIES:
        fam = REGISTRY[name]
        lists = [k for k, t in {**fam.output.required, **fam.output.optional}.items()
                 if t == "list"]
        assert lists, f"{name} has no list field and cannot be multi-item"


# ===========================================================================
# open_semantics — what the model may and may not assign
# ===========================================================================

def test_validator_assigned_states_are_absent_from_every_model_schema():
    """`conflicting`, `schema_rejected` and `insufficient_packet_context` are the
    validator's verdicts. A model offered them could mark its own homework."""
    assert set(OS.VALIDATOR_ASSIGNED_EVIDENTIAL_STATES) == {
        "conflicting", "insufficient_packet_context", "schema_rejected"}
    for state in OS.VALIDATOR_ASSIGNED_EVIDENTIAL_STATES:
        assert state not in OS.MODEL_ASSIGNABLE_EVIDENTIAL_STATES
    for fam in REGISTRY.values():
        for _field, enums in fam.output.item_enums.items():
            for key, values in enums.items():
                if key != "evidential_status":
                    continue
                for state in OS.VALIDATOR_ASSIGNED_EVIDENTIAL_STATES:
                    assert state not in values, (
                        f"{fam.name} offers the validator-only state {state!r}")


def test_model_assignable_states_ARE_offered():
    """The paired positive: the taxonomy is not simply empty."""
    assert "stated" in OS.MODEL_ASSIGNABLE_EVIDENTIAL_STATES
    assert "unresolved" in OS.MODEL_ASSIGNABLE_EVIDENTIAL_STATES
    assert len(OS.MODEL_ASSIGNABLE_EVIDENTIAL_STATES) >= 5


def test_no_family_asks_the_model_for_a_grounding_class():
    """The validator resolves the zone. A model cannot know the zone map, so asking it
    would make the CONTEXT-never-grounds rule advisory."""
    for fam in REGISTRY.values():
        assert "grounding_class" not in fam.output.all_field_names()
        for sub in fam.output.item_schemas.values():
            legal = set(sub.get("required") or {}) | set(sub.get("optional") or {})
            assert "grounding_class" not in legal, fam.name


def test_applicability_dimension_and_value_are_open():
    """The closed 5-dimension table rejected 291 correct extractions. It must not come
    back through the item shape."""
    sub, enums = OS.applicability_item()
    assert "dimension" in sub["required"] and "value" in sub["required"]
    assert "dimension" not in enums, "the applicability dimension key must stay OPEN"
    assert "value" not in enums, "the applicability value must stay OPEN"


def test_item_fingerprint_does_not_digest_encounter_order():
    """Package D's lesson: an id that moves on an unrelated insertion is §4.3's
    prohibition laundered through a hash."""
    item = {"action": "send", "quote": "q"}
    a = OS.item_fingerprint("f", "u1", "assertions", item)
    b = OS.item_fingerprint("f", "u1", "assertions", dict(item))
    assert a == b
    assert a != OS.item_fingerprint("f", "u2", "assertions", item)


# ===========================================================================
# The authority gate — a NOTE cannot become an obligation
# ===========================================================================

def test_an_informative_source_cannot_publish_an_obligation():
    pkt = _Packet({"authority_class": "informative", "discourse_role": "note"})
    obj = {"assertions": [{"action": "retry", "quote": "q", "modality": "shall"}]}
    v = check_authority(obj, pkt)
    assert len(v) == 1
    assert v[0]["class"] == "authority"
    assert v[0]["field"] == "assertions[0].modality"


def test_the_same_obligation_from_a_normative_source_is_accepted():
    """The paired positive. Without it, a check that rejected everything would pass."""
    pkt = _Packet({"authority_class": "normative", "discourse_role": "normative"})
    obj = {"assertions": [{"action": "retry", "quote": "q", "modality": "shall"}]}
    assert check_authority(obj, pkt) == []


def test_an_informative_source_may_still_state_things():
    pkt = _Packet({"authority_class": "informative", "discourse_role": "ordinary_prose"})
    obj = {"assertions": [{"action": "describe", "quote": "q",
                           "modality": "informative"}]}
    assert check_authority(obj, pkt) == []


def test_an_unknown_role_defaults_to_the_weakest_authority():
    """A role Phase 1 adds later must not be able to publish an obligation by default."""
    assert OS.authority_class_for("a_role_invented_next_year") == "derived"
    assert not OS.modality_admissible("shall", "derived")


def test_the_non_normative_families_have_no_field_that_can_carry_an_obligation():
    """The STRUCTURAL half of the same rule: `note_semantics`, `example_semantics` and
    `definition_semantics` have nowhere to put a modality at all, so the prompt-level
    warning is backed by an absence rather than only by a check."""
    for name in ("note_semantics", "example_semantics", "definition_semantics"):
        fam = REGISTRY[name]
        for fname, enums in fam.output.item_enums.items():
            assert "modality" not in enums, f"{name}.{fname} can carry a modality"


# ===========================================================================
# Id closure and FSM authority
# ===========================================================================

def test_a_row_id_outside_the_table_is_refused():
    pkt = _Packet({"row_ids": ["t:row:1", "t:row:2"]})
    obj = {"row_semantics": [{"row_id": "t:row:99", "meaning": "m", "quote": "q"}]}
    v, _notes = check_id_closure(obj, pkt)
    assert any(x["reason"] == "row_id_is_not_a_row_of_the_supplied_table" for x in v)


def test_a_row_id_inside_the_table_is_accepted_and_coverage_is_reported():
    pkt = _Packet({"row_ids": ["t:row:1", "t:row:2"]})
    obj = {"row_semantics": [{"row_id": "t:row:1", "meaning": "m", "quote": "q"}],
           "rows_not_interpreted": [{"row_id": "t:row:2", "reason": "layout row"}]}
    v, notes = check_id_closure(obj, pkt)
    assert v == []
    assert any("0 neither" in n for n in notes)


def test_branch_meaning_may_not_be_attributed_to_an_incoming_transition():
    """A branch LEAVES a state. The id is legal and the quote is real, so nothing else
    would notice."""
    pkt = _Packet({"incoming_transition_ids": ["transition:AC:1"],
                   "outgoing_transition_ids": ["transition:AC:2"]})
    obj = {"branch_meanings": [{"transition_id": "transition:AC:1", "meaning": "m",
                                "quote": "q"}]}
    v, _ = check_id_closure(obj, pkt)
    assert any("incoming" in x["reason"] for x in v)


def test_branch_meaning_on_an_outgoing_transition_is_accepted():
    pkt = _Packet({"incoming_transition_ids": ["transition:AC:1"],
                   "outgoing_transition_ids": ["transition:AC:2"]})
    obj = {"branch_meanings": [{"transition_id": "transition:AC:2", "meaning": "m",
                                "quote": "q"}]}
    v, _ = check_id_closure(obj, pkt)
    assert v == []


def test_fsm_semantics_has_no_field_that_could_overwrite_topology():
    """Rule 3: a model may extract guards and branch meaning; it may never invent or
    alter a state or a transition. The schema is where that is enforced."""
    fam = REGISTRY["fsm_semantics"]
    fields = fam.output.all_field_names()
    for forbidden in ("state_id", "state_label", "from_state", "to_state", "transitions",
                      "mode", "fsm_id"):
        assert forbidden not in fields, f"fsm_semantics can write {forbidden}"


# ===========================================================================
# Open applicability
# ===========================================================================

def test_a_candidate_contradicting_a_settled_value_must_declare_the_conflict():
    pkt = _Packet({"deterministic_applicability": {
        "transfer_family": {"value": ["AC"], "status": "explicit"}}})
    obj = {"applicability_candidates": [
        {"dimension": "transfer_family", "value": "DC", "source_surface": "s",
         "quote": "q"}]}
    out = fgh_checks("section_prose", obj, pkt)
    assert any("without_declaring_the_conflict" in v["reason"]
               for v in out["violations"])


def test_a_declared_contradiction_is_a_note_not_a_violation():
    pkt = _Packet({"deterministic_applicability": {
        "transfer_family": {"value": ["AC"], "status": "explicit"}}})
    obj = {"applicability_candidates": [
        {"dimension": "transfer_family", "value": "DC", "source_surface": "s",
         "quote": "q", "conflicts_with_deterministic_value": "the text says DC"}]}
    out = fgh_checks("section_prose", obj, pkt)
    assert not [v for v in out["violations"] if "applicability" in v["field"]]
    assert any("declared applicability conflict" in n for n in out["notes"])


def test_an_open_dimension_the_pipeline_has_never_seen_is_accepted():
    """The whole point of §3.8. A closed vocabulary here is what published
    `service_variant=Internet` off a bibliography line."""
    pkt = _Packet({"deterministic_applicability": {}})
    obj = {"applicability_candidates": [
        {"dimension": "parking bay geometry", "value": "perpendicular",
         "source_surface": "perpendicular bay", "quote": "q"}]}
    out = fgh_checks("figure_semantics", obj, pkt)
    assert not [v for v in out["violations"] if "applicability" in v["field"]]


def test_an_unresolved_or_not_computed_dimension_is_not_a_settled_value():
    """Package C's distinction: `unknown` = evaluated and silent; `not_computed` = this
    pass did not evaluate it. Neither is something a candidate can contradict."""
    for status in ("unknown", "not_computed"):
        pkt = _Packet({"deterministic_applicability": {
            "connection": {"value": [], "status": status}}})
        obj = {"applicability_candidates": [
            {"dimension": "connection", "value": "ACDP", "source_surface": "s",
             "quote": "q"}]}
        out = fgh_checks("section_prose", obj, pkt)
        assert not [v for v in out["violations"] if "applicability" in v["field"]]


# ===========================================================================
# Relations
# ===========================================================================

def test_co_mention_is_recorded_and_never_published():
    obj = {"relation_proposals": [
        {"source_surface": "A", "relation": "DEPENDS_ON", "target_surface": "B",
         "quote": "q", "support_type": "co_mention"}]}
    v, notes = check_relation_proposals(obj)
    assert v == []          # NOT a model error: the value was offered on purpose
    assert any("never published as an edge" in n for n in notes)


def test_a_co_mention_proposal_fails_validation_with_its_own_named_reason():
    p = RP.RelationProposal(
        source_surface="A", relation="DEPENDS_ON", target_surface="B", quote="q",
        support_type="co_mention", source_unit_id="u", family="f",
        src_id="requirement:1", dst_id="requirement:2",
        src_status="exact_canonical", dst_status="exact_canonical")
    out = RP.validate_proposal(p)
    assert out.ok is False
    assert "support_type_not_publishable" in out.reasons


def test_an_explicit_proposal_with_resolved_endpoints_validates():
    p = RP.RelationProposal(
        source_surface="A", relation="DEPENDS_ON", target_surface="B",
        quote="A depends on B", support_type="explicit_statement",
        source_unit_id="u", family="f", src_id="requirement:1", dst_id="requirement:2",
        src_status="exact_canonical", dst_status="exact_canonical")
    out = RP.validate_proposal(p, primary_text="here A depends on B, always")
    assert out.ok is True, out.reasons


def test_the_edge_identity_distinguishes_direction_unit_and_evidence():
    """§4.6 — a partial join key once merged five unrelated edges' verdicts."""
    a = RP.edge_identity("s", "R", "d", direction="forward", source_unit_id="u1",
                         quote="q1")
    assert a != RP.edge_identity("s", "R", "d", direction="reverse",
                                 source_unit_id="u1", quote="q1")
    assert a != RP.edge_identity("s", "R", "d", direction="forward",
                                 source_unit_id="u2", quote="q1")
    assert a != RP.edge_identity("s", "R", "d", direction="forward",
                                 source_unit_id="u1", quote="q2")
    # whitespace in a quote is not semantics, and an identity that changed with line
    # wrapping would fail to join for a reason unrelated to the claim
    assert a == RP.edge_identity("s", "R", "d", direction="forward",
                                 source_unit_id="u1", quote="q1\n")


def _resolved_proposal(quote="A depends on B"):
    return RP.RelationProposal(
        source_surface="A", relation="DEPENDS_ON", target_surface="B", quote=quote,
        support_type="explicit_statement", source_unit_id="u", family="f",
        src_id="requirement:1", dst_id="requirement:2",
        src_status="exact_canonical", dst_status="exact_canonical")


def test_a_proposal_with_no_joined_verdict_is_not_published():
    """FAIL CLOSED. 'No verdict' is not 'no objection'."""
    out = RP.validate_proposal(_resolved_proposal())
    joined = RP.join_verdicts([out], {})
    assert joined[0]["published"] is False
    assert joined[0]["final_disposition"] == "withheld_no_verdict"
    assert "no_verdict_joined" in joined[0]["rejection_reasons"]


def test_a_proposal_with_a_supporting_verdict_IS_published():
    out = RP.validate_proposal(_resolved_proposal())
    joined = RP.join_verdicts([out], {out.proposal.identity: {
        "support_status": "explicit", "direction_ok": True,
        "endpoint_types_ok": True}})
    assert joined[0]["published"] is True


def test_a_verdict_that_supports_but_rejects_the_direction_does_not_publish():
    out = RP.validate_proposal(_resolved_proposal())
    joined = RP.join_verdicts([out], {out.proposal.identity: {
        "support_status": "explicit", "direction_ok": False,
        "endpoint_types_ok": True}})
    assert joined[0]["published"] is False
    assert joined[0]["final_disposition"] == "verified_but_direction_or_types_rejected"


def test_an_orphan_verdict_is_reported_not_ignored():
    out = RP.validate_proposal(_resolved_proposal())
    joined = RP.join_verdicts([out], {"a|B|c|forward|u|deadbeef": {
        "support_status": "explicit"}})
    orphans = [r for r in joined if r["final_disposition"] == "orphan_verdict"]
    assert len(orphans) == 1


def test_support_merging_keeps_every_occurrence_and_preserves_conflict():
    """§4.7 — do not deduplicate by dropping evidence."""
    a = RP.validate_proposal(_resolved_proposal("A depends on B"))
    b = RP.validate_proposal(_resolved_proposal("B is needed by A"))
    verdicts = {a.proposal.identity: {"support_status": "explicit", "direction_ok": True,
                                      "endpoint_types_ok": True},
                b.proposal.identity: {"support_status": "contradicted"}}
    edges = RP.merge_support(RP.join_verdicts([a, b], verdicts))
    assert len(edges) == 1
    assert len(edges[0]["supports"]) == 1
    assert len(edges[0]["conflicting_supports"]) == 1
    assert edges[0]["has_conflicting_support"] is True


def test_coverage_report_never_reads_a_zero_as_a_negative_result():
    rep = RP.coverage_report([], [], families_run=["note_semantics"])
    assert "is NOT evidence that the relation does not occur" in rep["interpretation"]
    assert "coverage gap to investigate" in rep["interpretation"]
    # A family that ran and proposed nothing is NAMED, so silence is attributable.
    assert rep["source_families_producing_no_relations"] == ["note_semantics"]
    # Every LLM-eligible relation with no published edge is listed, so a zero is a
    # visible gap rather than an absent row.
    assert rep["relation_types_with_zero_published"]


# ===========================================================================
# Canonicalisation
# ===========================================================================

def _registry_with(*entries):
    reg = CAN.SourceRegistry()
    for e in entries:
        reg.add(e)
    return reg


def test_no_fuzzy_matching_one_character_never_resolves():
    reg = _registry_with(CAN.CanonicalEntry("message:SessionSetupReq", "message",
                                            "SessionSetupReq"))
    assert reg.resolve("SessionSetupReq").status == "exact_canonical"
    assert reg.resolve("SessionSetupRes").status == "no_candidate"
    assert reg.resolve("SessionSetupRe").status == "no_candidate"
    assert reg.describe()["fuzzy_matching_used"] is False
    assert reg.describe()["curated_dictionary_used"] is False


def test_ambiguity_is_preserved_and_the_first_candidate_is_never_chosen():
    reg = _registry_with(
        CAN.CanonicalEntry("field:A.X", "field", "X", "owner:A"),
        CAN.CanonicalEntry("field:B.X", "field", "X", "owner:B"))
    r = reg.resolve("X")
    assert r.status == "scoped_ambiguous"
    assert sorted(r.candidate_ids) == ["field:A.X", "field:B.X"]
    assert r.resolved_id is None
    assert r.ambiguity_reason


def test_scope_disambiguates_without_merging():
    reg = _registry_with(
        CAN.CanonicalEntry("field:A.X", "field", "X", "owner:A"),
        CAN.CanonicalEntry("field:B.X", "field", "X", "owner:B"))
    assert reg.resolve("X", scope_key="owner:A").resolved_id == "field:A.X"
    assert reg.resolve("X", scope_key="owner:B").resolved_id == "field:B.X"


def test_the_determiner_strip_never_reduces_to_a_bare_ordinal():
    """Found by the pilot's own adjudicator: `Table 204` stripped to `204` collided two
    independently numbered namespaces and manufactured an adjudication call."""
    reg = _registry_with(CAN.CanonicalEntry("table:204", "table", "table 204"),
                         CAN.CanonicalEntry("figure:204", "figure", "figure 204"),
                         CAN.CanonicalEntry("table:204", "table", "204"),
                         CAN.CanonicalEntry("figure:204", "figure", "204"))
    assert reg.resolve("Table 204").resolved_id == "table:204"
    assert reg.resolve("Figure 204").resolved_id == "figure:204"


def test_the_determiner_strip_stops_rather_than_dropping_tokens_until_it_matches():
    """`the SECC certificate` must NOT resolve to `certificate`. Dropping tokens until
    something matches is soft matching wearing an exact matcher's label."""
    reg = _registry_with(CAN.CanonicalEntry("definition:3.5", "definition", "certificate"))
    assert reg.resolve("the SECC certificate").status == "no_candidate"
    assert reg.resolve("the certificate").resolved_id == "definition:3.5"


def _grounded(surface: str, **kw) -> dict:
    """A mention record carrying the provenance a real one carries (Part A §2.1).

    These fixtures omitted provenance entirely, which was accurate before the block
    existed and is a hole now: `apply_adjudication` and `adjudication_queue` both refuse a
    mention that cannot be quote-grounded, so a provenance-less fixture would silently
    exercise the REFUSAL path while claiming to test the acceptance path — a test passing
    for the opposite of its stated reason. The paired negatives for the refusal itself
    live in `test_fgh_mention_provenance.py`.
    """
    rec = {"mention_id": kw.pop("mention_id", "m"), "surface": surface,
           "candidate_ids": kw.pop("candidate_ids", ["a", "b"]),
           "evidence_text": kw.pop("evidence_text", f"... the {surface} is defined ..."),
           "provenance": {"version": CAN.MENTION_PROVENANCE_VERSION,
                          "status": CAN.PROVENANCE_LOCATED,
                          "zone": CAN.ZONE_PRIMARY,
                          "record_id": "su:ordinary_prose:abc",
                          "evidence_item_id": "su:ordinary_prose:abc",
                          "located_via": "surface", "match": "exact",
                          "span_start": 8, "span_end": 8 + len(surface)}}
    rec.update(kw)
    return rec


def test_an_adjudicator_may_not_mint_a_candidate_id():
    out = CAN.apply_adjudication(_grounded("s"), {"decision": "select",
                                                  "selected_ids": ["c"]})
    assert out["status"] == "unresolved"
    assert out["adjudication_status"] == "refused"
    assert sorted(out["candidate_ids"]) == ["a", "b"]


def test_an_adjudicator_selecting_an_offered_candidate_is_applied():
    out = CAN.apply_adjudication(_grounded("s"),
                                 {"decision": "select", "selected_ids": ["a"]})
    assert out["status"] == "adjudicated"
    assert out["candidate_ids"] == ["a"]


def test_unresolved_mentions_keep_their_candidates_and_are_never_dropped():
    out = CAN.apply_adjudication(_grounded("s"), {"decision": "unresolved"})
    assert out["status"] == "unresolved"
    assert sorted(out["candidate_ids"]) == ["a", "b"]


def test_a_no_candidate_mention_is_never_queued_for_adjudication():
    """There are no candidate records to send, and asking a model to name an entity from
    an empty list is the invention this pipeline forbids everywhere else."""
    resolved = [_grounded("gluon flux", mention_id="m1", status="no_candidate",
                          candidate_ids=[], scope_key="global",
                          field_path="relation_proposals[0].source_surface")]
    assert CAN.adjudication_queue(resolved) == []


def test_the_adjudication_queue_deduplicates_by_question_not_by_occurrence():
    resolved = [_grounded("X", mention_id=f"m{i}", status="scoped_ambiguous",
                          scope_key="global",
                          field_path="relation_proposals[0].source_surface")
                for i in range(5)]
    q = CAN.adjudication_queue(resolved)
    assert len(q) == 1
    assert q[0]["occurrences"] == 5
    assert len(q[0]["occurrence_mention_ids"]) == 5


def test_an_oversized_candidate_set_is_declared_not_silently_truncated():
    resolved = [_grounded("X", status="scoped_ambiguous",
                          candidate_ids=[f"c{i}" for i in range(40)], scope_key="global",
                          field_path="relation_proposals[0].source_surface")]
    q = CAN.adjudication_queue(resolved, max_candidates=5)
    assert q[0]["candidate_ids_truncated_for_the_probe"] is True
    assert q[0]["candidate_ids_total"] == 40
    assert len(q[0]["candidate_ids"]) == 5


# ===========================================================================
# Reconciliation
# ===========================================================================

def test_the_no_new_claim_gate_refuses_a_word_no_antecedent_used():
    ant = {"i1": "The EVCC shall retry the request."}
    v = REC.check_no_new_claim({"text": "Therefore the EVCC shall retry",
                                "derived_from": ["i1"]}, ant)
    assert v.ok is False
    assert "therefore" in v.unsupported_tokens


def test_the_no_new_claim_gate_accepts_a_genuine_recombination():
    """The paired positive: a gate that refused everything would also pass the test above."""
    ant = {"i1": "The EVCC shall retry the request.", "i2": "after 5 seconds"}
    v = REC.check_no_new_claim(
        {"text": "The EVCC shall retry the request after 5 seconds",
         "derived_from": ["i1", "i2"]}, ant)
    assert v.ok is True


def test_an_item_with_no_antecedent_is_a_new_claim_by_definition():
    v = REC.check_no_new_claim({"text": "anything", "derived_from": []}, {"i1": "x"})
    assert v.ok is False


def test_a_reconciler_naming_an_item_outside_the_group_is_refused():
    group = {"group_id": "g", "items": [{"item_id": "i1", "text": "a"}]}
    out = REC.apply_reconciliation(group, {"outcome": "mark_conflict",
                                           "conflicting_item_ids": ["i9"],
                                           "reason": "r"})
    assert out["refused"] is True
    assert out["outcome"] == "mark_unresolved"


def test_a_failed_reconciliation_costs_a_call_never_an_item():
    group = {"group_id": "g", "subject": "s",
             "items": [{"item_id": "i1", "text": "The EVCC shall retry"},
                       {"item_id": "i2", "text": "The EVCC shall retry"}]}
    out = REC.apply_reconciliation(group, {
        "outcome": "merge", "reason": "same",
        "reconciled_items": [{"text": "Consequently the EVCC shall retry",
                              "derived_from": ["i1", "i2"]}]})
    assert out["outcome"] == "mark_unresolved"
    assert out["downgraded_from"] == "merge"
    assert len(out["rejected_items"]) == 1
    assert sorted(out["antecedent_item_ids"]) == ["i1", "i2"]


def test_deterministic_reconciliation_merges_exact_duplicates_only():
    items = [
        {"family": "f", "field": "assertions", "source_unit_id": "u1",
         "value": {"action": "send", "quote": "q"}, "source_position": 0},
        {"family": "f", "field": "assertions", "source_unit_id": "u2",
         "value": {"action": "send", "quote": "q"}, "source_position": 1},
        {"family": "f", "field": "assertions", "source_unit_id": "u3",
         "value": {"action": "receive", "quote": "q"}, "source_position": 2},
    ]
    out = REC.deterministic_reconcile(items)
    assert out["output_count"] == 2
    assert out["exact_duplicates_merged"] == 1
    merged = [i for i in out["items"] if i["value"]["action"] == "send"][0]
    assert merged["occurrence_count"] == 2


def test_exact_conflicts_are_assigned_by_the_validator_and_keep_both_readings():
    out = REC.exact_conflicts([
        {"item_id": "a", "subject": "transfer_family", "value": "AC",
         "source_unit_id": "u1"},
        {"item_id": "b", "subject": "transfer_family", "value": "DC",
         "source_unit_id": "u2"}])
    assert len(out) == 1
    assert out[0]["evidential_status"] == "conflicting"
    assert out[0]["assigner"] == "validator"
    assert sorted(out[0]["conflicting_values"]) == ["ac", "dc"]


def test_a_group_over_the_cap_is_declared_never_truncated():
    conflicts = [{"subject": "s", "item_ids": [f"i{i}" for i in range(20)]}]
    groups = REC.build_reconciliation_groups(conflicts=conflicts, max_group_size=5)
    assert len(groups) == 1
    assert groups[0]["oversized"] is True
    assert len(groups[0]["items"]) == 20        # NOT cut to 5


def test_no_group_is_built_for_a_trigger_that_is_not_enabled():
    conflicts = [{"subject": "s", "item_ids": ["a", "b"]}]
    assert REC.build_reconciliation_groups(conflicts=conflicts,
                                           enabled_triggers=()) == []


def test_table_row_coverage_distinguishes_silent_from_declared():
    out = REC.table_row_coverage(["r1", "r2", "r3"], ["r1"], ["r2"])
    assert out["silent"] == 1
    assert out["declared_not_interpreted"] == 1
    assert out["coverage_complete"] is False
    assert out["no_rows_lost"] is True


def test_section_part_reconciliation_logs_that_it_never_fires_on_this_corpus():
    out = REC.reconcile_section_parts([])
    assert out["fired"] is False
    assert "this corpus produces none" in out["note"]


def test_section_part_reconciliation_does_not_promote_context_only_claims():
    parts = [
        {"family": "f", "field": "assertions", "source_unit_id": "u#p0",
         "value": {"action": "a", "quote": "q"}, "grounding_class": "primary"},
        {"family": "f", "field": "assertions", "source_unit_id": "u#p1",
         "value": {"action": "b", "quote": "q"}, "grounding_class": "context_only"},
    ]
    out = REC.reconcile_section_parts(parts)
    assert out["fired"] is True
    assert out["context_only_claims_not_promoted"] == 1


# ===========================================================================
# Hierarchy
# ===========================================================================

def test_every_hierarchy_candidate_links_to_evidence():
    ok = H.make_candidate("concept", "authorization",
                          evidence=[{"kind": "quote", "quote": "q",
                                     "source_unit_id": "u"}])
    bad = H.make_candidate("concept", "nothing", evidence=[])
    out = H.validate_candidates([ok, bad])
    assert len(out["accepted"]) == 1
    assert len(out["rejected"]) == 1
    assert "cannot be traced" in out["rejected"][0]["rejection_reason"]


def test_a_candidate_is_a_modelling_abstraction_unless_the_source_defines_it():
    derived = H.make_candidate("mechanism", "m", evidence=[{"kind": "quote",
                                                            "quote": "q"}])
    stated = H.make_candidate("concept", "c", evidence=[{"kind": "section_structure",
                                                         "section_id": "s"}],
                              authority="source_defined")
    assert derived["is_a_modelling_abstraction"] is True
    assert stated["is_a_modelling_abstraction"] is False


def test_competing_parents_are_a_declared_conflict_not_a_last_write_wins():
    a = H.make_candidate("concept", "x", evidence=[{"kind": "quote", "quote": "q"}],
                         parent_candidate_id="p1")
    b = H.make_candidate("concept", "x", evidence=[{"kind": "quote", "quote": "q2"}],
                         parent_candidate_id="p2")
    merged = H.merge_candidates([a, b])
    assert len(merged) == 1
    assert merged[0]["conflict"]
    assert merged[0]["unresolved"] is True
    assert sorted(merged[0]["competing_parent_candidate_ids"]) == ["p1", "p2"]


def test_merging_never_downgrades_a_deterministic_candidate_to_derived():
    d = H.make_candidate("stage", "s", evidence=[{"kind": "fsm_topology",
                                                  "stage_id": "st"}],
                         authority="deterministic")
    m = H.make_candidate("stage", "s", evidence=[{"kind": "quote", "quote": "q"}],
                         authority="derived")
    assert H.merge_candidates([d, m])[0]["authority"] == "deterministic"
    assert H.merge_candidates([m, d])[0]["authority"] == "deterministic"


def test_phase2_publishes_candidates_and_says_so():
    rep = H.hierarchy_report([H.make_candidate("concept", "c",
                                               evidence=[{"kind": "quote",
                                                          "quote": "q"}])], [])
    assert rep["phase2_publishes_a_candidate_set_not_a_hierarchy"] is True
    assert rep["every_candidate_links_to_evidence"] is True


def test_candidate_id_is_content_derived_so_two_sources_merge_for_free():
    a = H.candidate_id_for("concept", "Authorization", "document")
    b = H.candidate_id_for("concept", "authorization", "document")
    assert a == b
    assert a != H.candidate_id_for("concept", "Authorization", "mode:AC")


# ===========================================================================
# Item-level acceptance and the Package B gates
# ===========================================================================

def test_one_invalid_item_does_not_reject_its_valid_siblings():
    fam = REGISTRY["section_prose"]
    obj = {"summary": "s", "keywords": ["k"], "entity_mentions": [],
           "assertions": [{"action": "a", "quote": "q"},
                          {"action": "", "quote": "q"},          # empty required string
                          {"action": "c", "quote": "q"}]}
    checked = fam.output.validate_items(_as_envelope(fam.output, obj))
    assert checked.ok
    assert len(checked.clean["assertions"]) == 2
    assert len(checked.rejections) == 1
    # the RAW value is retained: it is the seed of the alias table
    assert checked.rejections[0].raw_value == {"action": "", "quote": "q"}


def test_an_envelope_is_only_lost_when_nothing_survives():
    fam = REGISTRY["section_prose"]
    checked = fam.output.validate_items(_as_envelope(fam.output, {"assertions": [{"nope": 1}]}))
    assert checked.ok is False


def test_the_numeric_gate_reaches_inside_item_fields():
    """The pre-F gate scanned envelope prose fields only, and no F family has one."""
    obj = {"row_semantics": [{"row_id": "r", "meaning": "the limit is 512 bytes",
                              "quote": "q"}]}
    v = check_item_numerics(obj, "the limit is $ 2^{9} $ bytes")
    assert any(x["value"] == "512" for x in v)


def test_the_numeric_gate_accepts_a_number_the_source_carries():
    obj = {"row_semantics": [{"row_id": "r", "meaning": "the limit is 512 bytes",
                              "quote": "q"}]}
    assert check_item_numerics(obj, "the limit is 512 bytes") == []


def test_an_assertion_may_not_reference_a_condition_group_that_was_not_returned():
    """Silent failure mode: the assertion publishes UNQUALIFIED, which is a stronger
    claim than the correct one and looks perfectly well-formed."""
    obj = {"assertions": [{"action": "reject", "quote": "q",
                           "condition_group_ids": ["g1"]}],
           "conditions": []}
    v = check_condition_groups(obj)
    assert any("would_publish_unqualified" in x["reason"] for x in v)


def test_a_referenced_condition_group_that_exists_is_accepted():
    obj = {"assertions": [{"action": "reject", "quote": "q",
                           "condition_group_ids": ["g1"]}],
           "conditions": [{"original_text": "t", "quote": "q", "group_id": "g1"},
                          {"original_text": "u", "quote": "q", "group_id": "g1"}]}
    assert check_condition_groups(obj) == []


def test_the_yield_report_makes_a_singular_reading_visible():
    r = yield_report({"assertions": [{"action": "a", "quote": "q"}]},
                     "requirement_assertions")
    assert r["open_field_item_counts"]["assertions"] == 1
    assert "single-valued" in r["interpretation"]


# ===========================================================================
# The two RECORD-DRIVEN families
# ===========================================================================
# Neither has a corpus fixture, and that is declared rather than forgotten: their input is
# an unresolved mention / a reconciliation group, produced by an earlier wave. A fixture
# would have to be synthetic, and a synthetic input belongs here — where its shape is
# stated in the test — rather than in a corpus fixture that implies it was found.

def test_canonical_adjudicate_accepts_a_well_formed_decision():
    fam = REGISTRY["canonical_adjudicate"]
    fam.output.validate(_as_envelope(fam.output, {"decision": "select", "selected_ids": ["field:A.X"],
                         "evidence_quote": "the X of A", "discriminator": "A names X",
                         "rejected": [{"candidate_id": "field:B.X",
                                       "reason": "B is not in scope"}],
                         "abstentions": []}))


def test_canonical_adjudicate_refuses_a_decision_outside_its_vocabulary():
    fam = REGISTRY["canonical_adjudicate"]
    with pytest.raises(PromptContractError, match="controlled vocabulary"):
        fam.output.validate(_as_envelope(fam.output, {"decision": "probably_a", "evidence_quote": "q"}))


def test_canonical_adjudicate_declares_unresolved_as_its_expected_outcome():
    """It is reached only by mentions three deterministic stages could not settle, so
    scoring every `unresolved` as unexpected would report the selection criterion."""
    fam = REGISTRY["canonical_adjudicate"]
    assert fam.abstention_is_expected_by_default is True
    assert fam.abstention_default_reason
    assert fam.kind == "adjudication"


def test_targeted_reconcile_accepts_a_merge_that_names_its_antecedents():
    fam = REGISTRY["targeted_reconcile"]
    fam.output.validate(_as_envelope(fam.output, {"outcome": "merge", "reason": "same claim",
                         "reconciled_items": [{"text": "the EVCC shall retry",
                                               "derived_from": ["i1", "i2"]}],
                         "abstentions": []}))


def test_targeted_reconcile_refuses_a_reconciled_item_with_no_antecedent_field():
    """`derived_from` is REQUIRED by the schema, which is the no-new-claim gate's
    precondition: without an antecedent list there is nothing to check against."""
    fam = REGISTRY["targeted_reconcile"]
    checked = fam.output.validate_items(_as_envelope(fam.output,
        {"outcome": "merge", "reason": "r",
         "reconciled_items": [{"text": "a new claim"}]}))
    assert any(r.field.startswith("reconciled_items") for r in checked.rejections)


def test_targeted_reconcile_offers_three_ways_to_refuse_to_decide():
    """§5.2: 'do not force conflict resolution'."""
    fam = REGISTRY["targeted_reconcile"]
    allowed = set(fam.output.enums["outcome"])
    assert {"keep_separate", "mark_conflict", "mark_unresolved"} <= allowed
    assert fam.kind == "reconciliation"


def test_targeted_reconcile_is_not_shown_the_source_passages():
    """With nothing new to read, a new claim can only have been invented — which is what
    makes `check_no_new_claim` enforceable rather than advisory."""
    fam = REGISTRY["targeted_reconcile"]
    assert fam.context.max_neighbours == 0
    assert fam.context.include_candidates is False
    assert fam.context.include_derived_context is False
    assert fam.context.include_fsm_authority is False


# ===========================================================================
# Publication
# ===========================================================================

def test_the_publication_refuses_an_unverified_effective_relation(tmp_path):
    from phase2 import publication as PUB
    payload = PUB.empty_payload()
    payload["effective_relations"] = [{"src": "a", "relation": "R", "dst": "b",
                                       "published": False, "supports": []}]
    lineage = {"fgh_build_id": "fgh1:test"}
    with pytest.raises(PUB.FghPublicationError, match="joined_verdict"):
        PUB.publish(payload, output_root=tmp_path / "out", lineage=lineage)
    assert not (tmp_path / "out").exists(), "a failed publication must install nothing"


def test_a_clean_publication_installs_atomically_and_digests_every_artifact(tmp_path):
    from phase2 import publication as PUB
    payload = PUB.empty_payload()
    payload["effective_relations"] = [{
        "src": "a", "relation": "R", "dst": "b", "published": True,
        "supports": [{"verdict": {"support_status": "explicit"}}]}]
    payload["hierarchy_candidates"] = [H.make_candidate(
        "concept", "c", evidence=[{"kind": "quote", "quote": "q"}])]
    lineage = {"fgh_build_id": "fgh1:test"}
    out = PUB.publish(payload, output_root=tmp_path / "out", lineage=lineage)
    root = tmp_path / "out"
    assert root.is_dir()
    manifest = json.loads((root / "manifest.json").read_text())
    assert manifest["validation_passed"] is True
    # every canonical artifact is present in the digest table
    for name in PUB.CANONICAL_ARTIFACTS:
        if name == "manifest.json":
            continue
        assert name in manifest["artifacts"], f"{name} is not covered by the manifest"
        assert manifest["artifacts"][name]["sha256"]
    assert manifest["fgh_artifact_set_digest"].startswith("fghas1:")
    assert out["install"]["action"] == "created"


def test_the_build_id_is_derived_from_inputs_and_carries_no_path_or_clock():
    from phase2 import publication as PUB
    kw = dict(phase1_build_id="b1:x", phase2_build_id="p2b1:y",
              prompt_contract_version="p2-prompt-5", artifact_set_version="fgh-1",
              enabled_families=["a", "b"], model_roles={"generator": {"model": "m"}})
    assert PUB.fgh_build_id(**kw) == PUB.fgh_build_id(**kw)
    assert PUB.fgh_build_id(**{**kw, "enabled_families": ["b", "a"]}) == \
        PUB.fgh_build_id(**kw)                      # order is not identity
    assert PUB.fgh_build_id(**{**kw, "model_roles": {
        "generator": {"model": "other"}}}) != PUB.fgh_build_id(**kw)


# ===========================================================================
# Configuration
# ===========================================================================

def test_a_role_that_gave_up_determinism_must_say_why():
    from phase2.config import LLMConfig, ModelRoleConfig
    llm = LLMConfig()
    bad = ModelRoleConfig(greedy_decoding_supported=False, temperature=0.7)
    assert any("non_greedy_reason" in e for e in bad.validate("generator", llm))
    ok = ModelRoleConfig(greedy_decoding_supported=False, temperature=0.7,
                         non_greedy_reason="the served reasoning model rejects temp 0")
    assert [e for e in ok.validate("generator", llm)
            if "non_greedy_reason" in e] == []


def test_publishing_an_unverified_relation_is_not_a_configuration_option():
    from phase2.config import FGHConfig
    cfg = FGHConfig(require_verifier_verdict=False)
    assert any("not a configuration option" in e for e in cfg.validate())


def test_a_rejection_verdict_may_not_be_configured_as_publishing():
    from phase2.config import FGHConfig
    cfg = FGHConfig(publishing_support_status=("explicit", "insufficient"))
    assert any("REJECTION verdict" in e for e in cfg.validate())


def test_an_unknown_fgh_config_key_raises_rather_than_being_ignored():
    from phase2.config import Phase2Config, _load_fgh
    cfg = Phase2Config()
    with pytest.raises(KeyError, match="unknown configuration key"):
        _load_fgh(cfg, {"canonicalisation": {"similarity_threshold": 0.8}}, "test")
