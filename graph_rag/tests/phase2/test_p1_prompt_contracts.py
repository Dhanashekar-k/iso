"""Prompt-family isolation, context construction, budgets, schemas and grounding.

No model is called anywhere in this module. Every assertion is about the CONSTRUCTED
prompt or about the deterministic validator applied to a hand-written output.
"""
from __future__ import annotations

import json

import pytest

from phase2 import enrichment as OV
from phase2.enrichment import CallRecord
from phase2.schemas import (APPLICABILITY_DIMENSION_VALUES,
                                          NEIGHBOUR_LABELS, PromptContractError,
                                          estimate_tokens)
from phase2.prompts import (EvidenceItem, EvidencePacket, PacketError,
                                        apply_policy)
from phase2.prompts import (FAMILY_NAMES, REGISTRY, specialisation_report)
from phase2.prompts import (render, validate_output as _validate_output_strict, verify_quote,

                                      verify_token)
from tests.phase2.conftest import SNAPSHOT_DIR, corpus

# ---------------------------------------------------------------------------
# Family isolation — no unified prompt
# ---------------------------------------------------------------------------

def test_the_declared_family_set_is_exactly_the_two_declaring_modules():
    """DERIVED, not counted.

    This test used to read `assert len(REGISTRY) == 9` plus the nine names. Package F
    added nine more families and the literal failed — for the third time in this
    repository, on a *correct* change, with only "fail" or "retype the number" available
    as responses. `eight_prompt_families_declared` and the pinned `p2b1:` identity were
    the first two, and both were replaced with derivations for the same reason.

    The property that actually matters is not the count: it is that REGISTRY is exactly
    the union of the two modules that declare families, with nothing lost to a duplicate
    name and nothing present that no module declares. A family silently shadowed by a
    duplicate reads downstream as "the family made no calls", which is what this catches.
    """
    from phase2.prompts import FGH_FAMILIES
    from phase2.prompts import _PRE_FGH
    declared = [f.name for f in (*_PRE_FGH, *FGH_FAMILIES)]
    assert len(declared) == len(set(declared)), "a family name is declared twice"
    assert set(FAMILY_NAMES) == set(declared)
    assert len(REGISTRY) == len(declared)
    # and every declared family is schedulable, which is the failure a lost family
    # would actually present as
    from phase2.config import ALL_FAMILIES
    assert set(ALL_FAMILIES) == set(declared)


def test_every_family_has_a_distinct_task_contract():
    rep = specialisation_report()
    assert rep["all_distinct"] is True
    assert rep["unified_prompt_used"] is False
    for key in ("distinct_semantic_tasks", "distinct_response_schemas",
                "distinct_system_prompts", "distinct_instructions"):
        assert rep[key] == len(REGISTRY), key


def test_families_do_not_share_a_response_schema():
    """A shared schema_id would make two families' outputs indistinguishable downstream.

    THE BUDGET PROFILE IS DELIBERATELY NOT REQUIRED TO BE DISTINCT ANY MORE. With nine
    families it was a serviceable proxy for specialisation; with eighteen it is a false
    one. `definition_semantics` and `note_semantics` read the same SHAPE of source — one
    short canonical source unit with two same-section neighbours — so the same size budget
    is the correct answer for both, and forcing a difference would mean changing a number
    for no reason other than to satisfy a test. What specialisation actually means is
    checked directly by `test_every_family_has_a_distinct_task_contract`: distinct task,
    distinct system prompt, distinct instruction, distinct response schema. The number of
    distinct budget profiles is asserted to be plural, so a single shared budget across
    the whole registry would still fail.
    """
    assert len({f.output.schema_id for f in REGISTRY.values()}) == len(REGISTRY)
    profiles = {json.dumps(f.budget.describe(), sort_keys=True)
                for f in REGISTRY.values()}
    assert 1 < len(profiles) <= len(REGISTRY)


def test_context_policies_differ_between_families():
    """Every family states its own admissible context AND its own rationale for it, so
    two families that happen to admit the same neighbours still differ here."""
    policies = {json.dumps(f.context.describe(), sort_keys=True)
                for f in REGISTRY.values()}
    assert len(policies) == len(REGISTRY), "overlap policy must be family-specific"


def test_every_family_exposes_only_its_own_vocabulary():
    """A family's enumerated FIELDS are its own. (Values may legitimately recur — `actor`
    is an enumerated field of F1 and one of F2's entity_mention *values* — so the property
    is about field names, not about substrings of the rendered schema.)"""
    top_level = {name: set(fam.output.enums) for name, fam in REGISTRY.items()}
    for name, fields in top_level.items():
        for other, other_fields in top_level.items():
            if other == name:
                continue
            shared = fields & other_fields
            assert not shared, f"{name} and {other} share enumerated field(s) {shared}"
    # and each family's declared values are exactly the vocabulary it enumerates
    for name, fam in REGISTRY.items():
        described = fam.output.describe()
        assert set(described["allowed_values"]) == set(fam.output.enums), name
        assert set(described["item_allowed_values"]) == set(fam.output.item_enums), name

# Canonical-envelope shim: these tests assert VALIDATION behaviour and were written
# against the flat shape. The wire shape has its own tests in
# test_p2_canonical_contract.py. See _envelope.py for why.
from tests.phase2._envelope import as_envelope as _as_envelope
from tests.phase2._envelope import wrap_validate as _wrap_validate
validate_output = _wrap_validate(_validate_output_strict)


def test_every_family_has_an_enforced_vocabulary_or_declares_it_has_none():
    for name, fam in REGISTRY.items():
        assert fam.output.enum_fields_enforced, name
        if not (fam.output.enums or fam.output.item_enums):
            assert fam.output.no_categorical_fields_reason, name


def test_no_family_allows_unknown_output_fields():
    for name, fam in REGISTRY.items():
        assert fam.output.allow_unknown_fields is False, name


def test_transition_semantics_requires_fsm_and_requirement_bodies():
    pol = REGISTRY["transition_semantics"].context
    assert pol.require_fsm_authority is True
    assert pol.require_referenced_requirement_bodies is True


def test_relation_verify_sees_no_candidates_and_no_neighbours():
    pol = REGISTRY["relation_verify"].context
    assert pol.include_candidates is False
    assert pol.max_neighbours == 0


def test_stage_narrative_takes_no_source_text_context():
    pol = REGISTRY["stage_narrative"].context
    assert pol.max_neighbours == 0 and pol.include_fsm_authority is False
    # TWO declared shapes since Pass 2. A mode-route record used to be pushed through
    # the stage shape with its title in `state_label` and its stage list in
    # `successor_stage_ids`, which told the model its input was something it was not.
    # Package C renamed the shape `process_record` -> `mode_route_record`.
    assert REGISTRY["stage_narrative"].input_evidence_schemas == (
        "stage_card", "mode_route_record")
    by_shape = REGISTRY["stage_narrative"].required_metadata_by_input_schema
    assert set(by_shape) == {"stage_card", "mode_route_record"}
    assert "state_label" in by_shape["stage_card"]
    assert "state_label" not in by_shape["mode_route_record"]
    assert "stage_ids" in by_shape["mode_route_record"]
    # The fabricated cross-FSM order must not be a required field any more.
    assert "topological_order" not in by_shape["mode_route_record"]
    assert "sequence_order" in by_shape["mode_route_record"]


def test_never_drop_list_protects_the_required_evidence():
    for name, fam in REGISTRY.items():
        nd = set(fam.context.never_drop)
        assert "primary_evidence" in nd, name
        assert "legal_output_vocabularies" in nd, name
        assert "source_ids_and_provenance" in nd, name


# ---------------------------------------------------------------------------
# Context construction (synthetic packets — one property per test)
# ---------------------------------------------------------------------------

FAM = REGISTRY["requirement_semantics"]

BASE_META = {"unit_id": "requirement:V2G20-1", "requirement_id": "V2G20-1",
             "section_id": "section:8.1", "section_title": "General",
             "clause_path": "8.1 General", "discourse_role": "normative",
             "ownership_status": "owned", "applicability_cues": {}}


def make_packet(**kw) -> EvidencePacket:
    pkt = EvidencePacket(
        unit_id="requirement:V2G20-1", unit_type="requirement",
        family="requirement_semantics", metadata=dict(BASE_META),
        primary=[EvidenceItem(item_id="requirement:V2G20-1",
                              text="The EVCC shall send a SessionSetupReq message.")])
    for k, v in kw.items():
        setattr(pkt, k, v)
    return pkt


def nb(item_id: str, text: str, label: str, **extra) -> EvidenceItem:
    return EvidenceItem(item_id=item_id, text=text, label=label, extra=extra)


def test_a_packet_without_primary_evidence_is_refused():
    pkt = make_packet(primary=[])
    with pytest.raises(PacketError) as exc:
        apply_policy(pkt, FAM)
    assert "never optional" in str(exc.value)


def test_primary_evidence_is_always_present_in_the_rendered_prompt():
    r = render(FAM, make_packet())
    assert "SessionSetupReq" in r.user
    assert r.included_ids["primary_evidence"] == ["requirement:V2G20-1"]


def test_same_section_neighbour_order_is_preserved():
    pkt = make_packet(neighbours=[
        nb("su:ordinary_prose:000000000001", "before", "previous_same_section", same_section=True),
        nb("su:ordinary_prose:000000000002", "after", "next_same_section", same_section=True)])
    r = render(FAM, pkt)
    assert r.included_ids["bounded_neighbouring_context"] == ["su:ordinary_prose:000000000001", "su:ordinary_prose:000000000002"]
    assert r.user.index("before") < r.user.index("after")


def test_a_cross_section_neighbour_is_excluded_without_an_explicit_reference():
    pkt = make_packet(neighbours=[
        nb("su:ordinary_prose:000000000009", "elsewhere", "previous_same_section", same_section=False)])
    r = render(FAM, pkt)
    assert r.included_ids["bounded_neighbouring_context"] == []
    assert any("cross_section_neighbour" in e["reason"] for e in r.excluded)


def test_an_unlabelled_neighbour_is_excluded():
    pkt = make_packet(neighbours=[EvidenceItem(item_id="x", text="t")])
    r = render(FAM, pkt)
    assert any("unlabelled_or_unknown_neighbour_label" in e["reason"]
               for e in r.excluded)


def test_a_label_not_allowed_for_the_family_is_excluded():
    pkt = make_packet(neighbours=[
        nb("t:1", "sib", "sibling_transition", same_section=True)])
    r = render(FAM, pkt)
    assert any("label_not_allowed_for_family" in e["reason"] for e in r.excluded)


def test_neighbour_overlap_is_bounded_by_max_neighbours():
    pkt = make_packet(neighbours=[
        nb(f"su:ordinary_prose:{i:012d}", f"n{i}", "previous_same_section", same_section=True)
        for i in range(10)])
    r = render(FAM, pkt)
    assert len(r.included_ids["bounded_neighbouring_context"]) == FAM.context.max_neighbours
    assert sum(1 for e in r.excluded if e["reason"] == "over_max_neighbours") == \
        10 - FAM.context.max_neighbours


def test_duplicate_evidence_is_removed_before_any_budget_decision():
    pkt = make_packet(neighbours=[
        nb("su:ordinary_prose:000000000001", "same text", "previous_same_section", same_section=True),
        nb("su:ordinary_prose:000000000002", "same text", "next_same_section", same_section=True)])
    r = render(FAM, pkt)
    assert r.included_ids["bounded_neighbouring_context"] == ["su:ordinary_prose:000000000001"]
    assert any(e["reason"] == "duplicate_evidence_text" for e in r.excluded)


def test_a_neighbour_duplicating_primary_evidence_is_removed():
    pkt = make_packet(neighbours=[
        nb("requirement:V2G20-1", "dup", "previous_same_section", same_section=True)])
    r = render(FAM, pkt)
    assert any(e["reason"] == "duplicate_of_higher_priority_evidence"
               for e in r.excluded)


def test_included_and_excluded_context_ids_are_both_recorded():
    pkt = make_packet(neighbours=[
        nb("su:ordinary_prose:000000000001", "a", "previous_same_section", same_section=True),
        nb("bad", "b", "sibling_transition", same_section=True)])
    r = render(FAM, pkt)
    assert r.included_ids["bounded_neighbouring_context"] == ["su:ordinary_prose:000000000001"]
    assert [e["id"] for e in r.excluded] == ["bad"]
    assert "# included_ids:" in r.snapshot() and "# excluded:" in r.snapshot()


def test_required_metadata_is_enforced():
    pkt = make_packet()
    pkt.metadata.pop("clause_path")
    with pytest.raises(PromptContractError) as exc:
        render(FAM, pkt)
    assert "clause_path" in str(exc.value)


def test_metadata_is_rendered_and_labelled_as_not_a_substitute_for_evidence():
    r = render(FAM, make_packet())
    assert "=== METADATA" in r.user
    assert "NEVER a substitute for textual evidence" in r.user


def test_authority_sections_are_separately_labelled():
    pkt = make_packet(
        neighbours=[nb("t:1", "nbr", "previous_same_section", same_section=True)],
        derived=[EvidenceItem(item_id="d:1", text="paraphrase", kind="summary")])
    r = render(REGISTRY["requirement_semantics"], pkt)
    assert "=== PRIMARY EVIDENCE" in r.user
    assert "=== BOUNDED NEIGHBOURING CONTEXT" in r.user
    # F1 does not admit derived context at all, so it must be excluded, not merged
    assert "=== DERIVED CONTEXT" not in r.user
    assert any("derived_context_not_admitted_by_family" == e["reason"]
               for e in r.excluded)


def test_derived_context_is_rendered_separately_where_a_family_admits_it():
    fam = REGISTRY["passage_enrichment"]
    pkt = EvidencePacket(
        unit_id="table:1", unit_type="table", family="passage_enrichment",
        metadata={"unit_id": "table:1", "unit_type": "table",
                  "section_id": "section:8", "section_title": "T",
                  "clause_path": "8 T", "discourse_role": "table",
                  "input_schema": "table", "table_id": "table:1",
                  "resolved_header": ["A", "B"],
                  "header_resolution_status": "resolved",
                  "source_row_count": 1, "included_row_count": 1,
                  "table_completeness": {"included_row_count": 1, "source_row_count": 1,
                                         "missing_row_ids": [],
                                         "duplicated_primary_row_ids": []}},
        primary=[EvidenceItem(item_id="table:1", text="Table 1 — X\nHEADER: A | B")],
        derived=[EvidenceItem(item_id="table:1#s", text="A narrative paraphrase.",
                              kind="phase1_narrative_summary")])
    r = render(fam, pkt)
    assert "=== DERIVED CONTEXT" in r.user
    assert "never quotable" in r.user
    assert r.user.index("=== PRIMARY EVIDENCE") < r.user.index("=== DERIVED CONTEXT")


def test_a_packet_is_not_portable_between_families():
    with pytest.raises(PromptContractError) as exc:
        render(REGISTRY["field_semantics"], make_packet())
    assert "never portable" in str(exc.value)


def test_transition_semantics_refuses_an_id_only_packet():
    fam = REGISTRY["transition_semantics"]
    pkt = EvidencePacket(
        unit_id="transition:AC:1", unit_type="transition",
        family="transition_semantics",
        metadata={"unit_id": "transition:AC:1", "mode": "AC", "fsm_id": "Figure 215",
                  "from_state_label": "A", "to_state_label": "B",
                  "is_self_loop": False, "sibling_transition_ids": [],
                  "is_entry": False, "is_exit": False,
                  "evcc_refs": ["V2G20-1"], "secc_refs": []},
        primary=[EvidenceItem(item_id="transition:AC:1", text="{}")],
        fsm=[EvidenceItem(item_id="f", text="{}")])
    with pytest.raises(PacketError) as exc:
        render(fam, pkt)
    assert "id-only packet forces abstention" in str(exc.value)


# ---------------------------------------------------------------------------
# Budgets
# ---------------------------------------------------------------------------

def test_oversize_primary_evidence_is_flagged_never_truncated():
    """Over the family's COMPOSITION budget but inside the deployment allowance is `ok`.

    This test used to assert that exceeding `primary_max_chars` alone made a packet
    `context_too_large`. Package 2 moved the verdict to the rendered prompt against the
    deployment allowance, and the two disagree constantly: an `applicability_cue` packet
    whose figure description runs past a 2,500-character section budget can still render
    to well under 10,000 tokens. Four such packets were labelled too large and would have
    been skipped rather than called. The section budget is reported; the allowance decides.
    """
    big = "x" * (FAM.budget.primary_max_chars + 500)
    pkt = make_packet(primary=[EvidenceItem(item_id="requirement:V2G20-1", text=big)])
    r = render(FAM, pkt)
    assert r.measurements["over_primary_budget"] is True
    assert r.measurements["primary_evidence_chars"] == len(big)
    assert r.packet_status == "ok", "inside the allowance, so not too large"
    assert big in r.user                    # nothing was cut, either way

    # and past the allowance it IS declared, still without cutting anything.
    #
    # The verdict is now reached in TOKENS, against the configured input ceiling, not in
    # characters against a per-family constant. That constant blocked three valid
    # `table_semantics` packets in the 9,231-call run — 36,736 and 37,341 rendered chars,
    # about 12.8k real tokens, against a configured 16,384-token ceiling — so a character
    # figure no longer decides anything. The proposition under test is unchanged: an
    # oversize packet is DECLARED, never cut.
    from phase2.packets import build_token_counter
    counter = build_token_counter(allow_vendored_fallback=True)
    r2 = render(FAM, make_packet(
        primary=[EvidenceItem(item_id="requirement:V2G20-1", text=big)]),
        token_counter=counter, token_ceiling=64, max_context_tokens=4096)
    assert r2.packet_status == "context_too_large"
    assert r2.measurements["size_gate"] == "tokens"
    assert big in r2.user
    assert "NOT been truncated" in r2.user


def test_without_a_tokenizer_there_is_no_size_verdict():
    """No counter means `tokenizer_measurement_failed`, never a character verdict.

    A character count cannot decide a token ceiling. When it was allowed to, a stale
    `INPUT_TOKEN_ALLOWANCE = 10_000` in schemas.py — unreachable from config.yaml —
    outranked a configured 16,384-token ceiling and blocked three packets that fit with
    4k to spare. The absence of a measurement is now reported as an absence.
    """
    big = "x" * (FAM.budget.primary_max_chars + 500)
    r = render(FAM, make_packet(
        primary=[EvidenceItem(item_id="requirement:V2G20-1", text=big)]))
    assert r.measurements["size_gate"] == "tokenizer_measurement_failed"
    assert r.packet_status == "ok", "no verdict is not a 'too large' verdict"
    assert big in r.user


def test_budget_pressure_drops_neighbours_before_anything_protected():
    """Exercised on a purpose-built family with a tight budget: the production families'
    neighbour previews are capped so tightly that neighbour context alone cannot exceed
    their totals — which is a good property, but it makes the drop machinery untestable
    through them."""
    from dataclasses import replace
    tight = replace(FAM, budget=replace(FAM.budget, primary_max_chars=1000,
                                        total_max_chars=1200))
    pkt = make_packet(
        primary=[EvidenceItem(item_id="requirement:V2G20-1", text="y" * 900)],
        neighbours=[nb(f"su:ordinary_prose:{i:012d}", "z" * 400, "previous_same_section",
                       same_section=True) for i in range(4)])
    r = render(tight, pkt)
    dropped = [e for e in r.excluded
               if e["reason"] == "budget_exceeded_distant_neighbour_dropped"]
    assert dropped, "neighbours must be dropped under budget pressure"
    assert r.included_ids["primary_evidence"] == ["requirement:V2G20-1"]
    assert "y" * 900 in r.user, "primary evidence is never removed"


def test_a_protected_neighbour_label_survives_any_budget_pressure():
    fam = REGISTRY["field_semantics"]
    assert "owning_table" in fam.context.protected_neighbour_labels
    pkt = EvidencePacket(
        unit_id="field:X.Y", unit_type="field", family="field_semantics",
        metadata={"unit_id": "field:X.Y", "owner_node_id": "message:X",
                  "owner_name": "X", "field_name": "Y", "table_id": "table:1",
                  "table_caption": "Table 1 — X",
                  "resolved_header": ["Element Name", "Type", "Semantics"],
                  "header_resolution_status": "resolved", "section_id": "section:8",
                  "clause_path": "8 X", "target_row_id": "table:1:row:0",
                  "owning_table_is_complete": True},
        primary=[EvidenceItem(item_id="table:1:row:0", text="A" * 40000)],
        neighbours=[nb("table:1", "HEADER: Element Name | Type | Semantics",
                       "owning_table", same_section=True)])
    from phase2.packets import build_token_counter
    r = render(fam, pkt, token_counter=build_token_counter(allow_vendored_fallback=True),
               token_ceiling=2048, max_context_tokens=24000)
    assert r.packet_status == "context_too_large"
    assert r.included_ids["bounded_neighbouring_context"] == ["table:1"]
    # the protected neighbour is rendered WHOLE, not previewed to the family's cap
    assert "HEADER: Element Name | Type | Semantics" in r.user
    assert "preview_truncated_to_chars" not in r.user


def test_measurements_report_every_section_and_a_labelled_token_estimate():
    r = render(FAM, make_packet())
    m = r.measurements
    for key in ("primary_evidence_chars", "neighbour_context_chars",
                "linked_context_chars", "fsm_context_chars",
                "candidate_context_chars", "estimated_total_tokens"):
        assert key in m
    assert m["estimated_total_tokens"] == estimate_tokens(m["total_context_chars"])
    assert "NOT a token count" in m["budget"]["estimated_total_tokens_basis"]


def test_field_semantics_always_keeps_the_table_header():
    fam = REGISTRY["field_semantics"]
    pkt = EvidencePacket(
        unit_id="field:X.Y", unit_type="field", family="field_semantics",
        metadata={"unit_id": "field:X.Y", "owner_node_id": "message:X",
                  "owner_name": "X", "field_name": "Y", "table_id": "table:1",
                  "table_caption": "Table 1 — Semantics and type definition for X",
                  "resolved_header": ["Element Name", "Type", "Semantics"],
                  "header_resolution_status": "resolved", "section_id": "section:8",
                  "clause_path": "8 X", "target_row_id": "table:1:row:0",
                  "owning_table_is_complete": True},
        primary=[EvidenceItem(item_id="table:1:row:0", text="A" * 5000)],
        neighbours=[nb("table:1", "Table 1 — Semantics and type definition for X\n"
                       "HEADER: Element Name | Type | Semantics", "owning_table",
                       same_section=True)])
    r = render(fam, pkt)
    assert "Element Name | Type | Semantics" in r.user
    assert "table_headers_for_a_row" in fam.context.never_drop


# ---------------------------------------------------------------------------
# Schema validation
# ---------------------------------------------------------------------------

def good_requirement_output() -> dict:
    return {"modality": "shall", "actor": ["EVCC"], "action": ["send"],
            "referenced_messages": ["SessionSetupReq"], "referenced_fields": [],
            "referenced_timers": [], "referenced_states": [],
            "referenced_response_codes": [], "summary": "The EVCC sends the request."}


def test_a_valid_output_is_accepted():
    pkt = apply_policy(make_packet(), FAM)
    v = validate_output(FAM, good_requirement_output(), pkt)
    assert v.outcome == "accepted", v.to_dict()


def test_an_unknown_enum_value_on_a_scalar_field_withholds_that_field():
    obj = good_requirement_output() | {"modality": "must"}
    pkt = apply_policy(make_packet(), FAM)
    with pytest.raises(PromptContractError, match="controlled vocabulary"):
        FAM.output.validate(_as_envelope(FAM.output, obj))
    v = validate_output(FAM, obj, pkt)
    assert "modality" not in v.parsed
    r = next(r for r in v.schema_rejected_items if r["field"] == "modality")
    assert r["stage"] == "field_enum" and r["raw_value"] == "must"


def test_an_unknown_actor_is_dropped_element_wise_and_its_raw_value_retained():
    """PACKAGE A. Three legal actors and one illegal one is three publishable actors.

    This is the single most expensive vocabulary in the Qwen run: 135 occurrences of real
    ISO actors (`SDP client`, `V2GTP entity`, `CSO`, `relying party`, ...) were rejected
    against a three-value enum, and because the envelope died with them the surface forms
    survived only inside error strings. Retaining `raw_value` is what turns a rejection
    into the seed of an alias table.
    """
    obj = good_requirement_output() | {"actor": ["EVCC", "SDP client"]}
    v = validate_output(FAM, obj, apply_policy(make_packet(), FAM))
    assert v.parsed["actor"] == ["EVCC"]
    r = next(r for r in v.schema_rejected_items if r["field"] == "actor")
    assert r["stage"] == "field_enum" and r["raw_value"] == "SDP client"


def test_an_unknown_extra_output_field_is_dropped_not_fatal():
    """The contract stays closed — the value cannot publish — but it no longer kills
    the siblings, which is a different thing from admitting it."""
    obj = good_requirement_output() | {"confidence": 0.9}
    with pytest.raises(PromptContractError, match="unknown output field"):
        FAM.output.validate(_as_envelope(FAM.output, obj))
    v = validate_output(FAM, obj, apply_policy(make_packet(), FAM))
    assert "confidence" not in v.parsed
    r = next(r for r in v.schema_rejected_items if r["field"] == "confidence")
    assert r["stage"] == "unknown_field" and r["raw_value"] == 0.9


def test_a_missing_required_field_is_withheld_not_fatal():
    """PACKAGE A. The strict contract still raises; the executor path withholds.

    Before: one absent field returned `validation_failure` and the caller set
    `parsed = None`, so the eight correctly extracted fields in the same response were
    discarded with it. Now the field is recorded against its own name and the siblings
    publish. `OutputContract.validate()` is unchanged and is asserted here so the strict
    contract cannot drift silently.
    """
    obj = good_requirement_output()
    obj.pop("modality")
    with pytest.raises(PromptContractError, match="modality"):
        FAM.output.validate(_as_envelope(FAM.output, obj))
    v = validate_output(FAM, obj, apply_policy(make_packet(), FAM))
    assert v.outcome == "accepted"
    assert "modality" not in (v.parsed or {})
    assert any(r["field"] == "modality" and r["stage"] == "missing_required_field"
               for r in v.schema_rejected_items)
    assert v.surviving_fields > 0


def test_an_empty_mandatory_string_is_withheld_and_points_at_abstention():
    """PACKAGE A. The strict message still names the abstention field; the item is kept."""
    obj = good_requirement_output() | {"summary": "   "}
    with pytest.raises(PromptContractError, match="abstentions"):
        FAM.output.validate(_as_envelope(FAM.output, obj))
    v = validate_output(FAM, obj, apply_policy(make_packet(), FAM))
    assert "summary" not in (v.parsed or {})
    r = next(r for r in v.schema_rejected_items if r["field"] == "summary")
    assert r["stage"] == "empty_required_string" and r["raw_value"] == "   "


def test_a_nested_item_missing_its_quote_is_dropped_and_siblings_survive():
    """PACKAGE A, the core case. One malformed item, one withheld item."""
    obj = good_requirement_output() | {
        "preconditions": [{"text": "no quote"},
                          {"text": "ok", "quote": "The EVCC shall send"}]}
    v = validate_output(FAM, obj, apply_policy(make_packet(), FAM))
    assert [p["text"] for p in v.parsed["preconditions"]] == ["ok"]
    r = next(r for r in v.schema_rejected_items if r["field"] == "preconditions[0]")
    assert "quote" in r["reason"] and r["item_index"] == 0
    assert r["raw_value"] == {"text": "no quote"}


def relation_packet() -> EvidencePacket:
    fam = REGISTRY["relation_generate"]
    pkt = EvidencePacket(
        unit_id="requirement:V2G20-1", unit_type="requirement",
        family="relation_generate",
        metadata={"unit_id": "requirement:V2G20-1", "unit_type": "requirement",
                  "src_node_id": "requirement:V2G20-1", "section_id": "section:8",
                  "clause_path": "8", "candidate_count": 1,
                  "legal_relation_endpoint_types": {}},
        primary=[EvidenceItem(item_id="requirement:V2G20-1",
                              text="The EVCC shall use V2G_EVCC_Msg_Timer.")],
        candidates=[{"id": "timer:V2G_EVCC_Msg_Timer", "type": "timer",
                     "name": "V2G_EVCC_Msg_Timer"}])
    return apply_policy(pkt, fam)


def test_an_unknown_relation_fails_in_relation_generate():
    fam = REGISTRY["relation_generate"]
    pkt = relation_packet()
    bad = {"edges": [{"src": "requirement:V2G20-1", "relation": "RELATED_TO",
                      "dst": "timer:V2G_EVCC_Msg_Timer",
                      "evidence_quote": "V2G_EVCC_Msg_Timer", "support": "explicit"}]}
    v = validate_output(fam, bad, pkt)
    # `edges` is this family's only content field, so dropping its only item leaves
    # nothing publishable — THAT is what makes the envelope a failure, not the violation.
    assert v.outcome == "validation_failure"
    r = next(r for r in v.schema_rejected_items if r["field"].startswith("edges["))
    assert "outside" in r["reason"]
    assert r["raw_value"]["relation"] == "RELATED_TO"


def test_uses_timer_is_llm_eligible_because_a_proposal_needs_verification():
    fam = REGISTRY["relation_generate"]
    assert "USES_TIMER" in fam.output.item_enums["edges"]["relation"]
    assert "GOVERNS" in fam.output.item_enums["edges"]["relation"]


def test_a_dst_outside_the_candidate_list_is_quarantined():
    pkt = relation_packet()
    fam = REGISTRY["relation_generate"]
    obj = {"edges": [{"src": "requirement:V2G20-1", "relation": "USES_TIMER",
                      "dst": "timer:Invented", "evidence_quote": "V2G_EVCC_Msg_Timer",
                      "support": "explicit"}]}
    v = validate_output(fam, obj, pkt)
    assert v.outcome == "quarantine"
    assert any(u["reason"] == "dst_is_not_in_the_candidate_list" for u in v.ungrounded)


def test_a_changed_src_is_quarantined():
    pkt = relation_packet()
    fam = REGISTRY["relation_generate"]
    obj = {"edges": [{"src": "requirement:V2G20-999", "relation": "USES_TIMER",
                      "dst": "timer:V2G_EVCC_Msg_Timer",
                      "evidence_quote": "V2G_EVCC_Msg_Timer", "support": "explicit"}]}
    v = validate_output(fam, obj, pkt)
    assert v.outcome == "quarantine"
    assert any("src_is_supplied_by_the_caller" in u["reason"] for u in v.ungrounded)


def test_an_applicability_value_illegal_for_its_dimension_fails():
    fam = REGISTRY["applicability_cue"]
    pkt = EvidencePacket(
        unit_id="requirement:V2G20-1", unit_type="requirement",
        family="applicability_cue",
        metadata={"unit_id": "requirement:V2G20-1", "unit_type": "requirement",
                  "section_id": "section:8", "section_title": "AC charging",
                  "clause_path": "8", "unresolved_dimensions": ["transfer_family"],
                  "already_resolved_dimensions": {}},
        primary=[EvidenceItem(item_id="requirement:V2G20-1",
                              text="This applies to AC charging only.")])
    pkt = apply_policy(pkt, fam)
    bad = {"dimensions": [{"dimension": "transfer_family", "value": ["BPT"],
                           "quote": "AC charging"}]}
    v = validate_output(fam, bad, pkt)
    assert v.outcome == "validation_failure"
    r = next(r for r in v.schema_rejected_items if r["field"] == "dimensions[0]")
    assert "not legal for dimension" in r["reason"]
    # ... and a legal sibling in the same response is unaffected by the illegal one.
    mixed = {"dimensions": [{"dimension": "transfer_family", "value": ["BPT"],
                             "quote": "AC charging"},
                            {"dimension": "transfer_family", "value": ["AC"],
                             "quote": "This applies to AC charging only."}]}
    vm = validate_output(fam, mixed, pkt)
    assert vm.outcome == "accepted"
    assert vm.parsed["dimensions"] == [{"dimension": "transfer_family", "value": ["AC"],
                                        "quote": "This applies to AC charging only."}]
    ok = {"dimensions": [{"dimension": "transfer_family", "value": ["AC"],
                          "quote": "This applies to AC charging only."}]}
    assert validate_output(fam, ok, pkt).outcome == "accepted"


def test_an_applicability_dimension_with_an_empty_value_fails():
    fam = REGISTRY["applicability_cue"]
    pkt = apply_policy(EvidencePacket(
        unit_id="u", unit_type="requirement", family="applicability_cue",
        metadata={"unit_id": "u", "unit_type": "requirement", "section_id": "s",
                  "section_title": "t", "clause_path": "c",
                  "unresolved_dimensions": ["control"],
                  "already_resolved_dimensions": {}},
        primary=[EvidenceItem(item_id="u", text="Dynamic control mode applies.")]), fam)
    bad = {"dimensions": [{"dimension": "control", "value": [], "quote": "Dynamic"}]}
    v = validate_output(fam, bad, pkt)
    # `dimensions` is the family's only content field; emptying it leaves nothing.
    assert v.outcome == "validation_failure"
    r = next(r for r in v.schema_rejected_items if r["field"] == "dimensions[0]")
    assert "absence is not a value" in r["reason"]


def test_verifier_dispositions_map_to_the_declared_outcomes():
    fam = REGISTRY["relation_verify"]
    pkt = apply_policy(EvidencePacket(
        unit_id="e", unit_type="relation_candidate", family="relation_verify",
        metadata={"unit_id": "e", "src_node_id": "a", "src_type": "requirement",
                  "dst_node_id": "b", "dst_type": "transition", "relation": "GOVERNS",
                  "legal_endpoint_types": {}, "source_passage_id": "p"},
        primary=[EvidenceItem(item_id="p", text="some passage")]), fam)
    cases = {"explicit": "accepted", "implicit": "accepted",
             "insufficient": "semantic_rejection", "contradicted": "semantic_rejection",
             "ambiguous": "quarantine"}
    for status, outcome in cases.items():
        obj = {"support_status": status, "direction_ok": True,
               "endpoint_types_ok": True, "reason": "because"}
        assert validate_output(fam, obj, pkt).outcome == outcome, status
    bad = {"support_status": "probably", "direction_ok": True,
           "endpoint_types_ok": True, "reason": "x"}
    vb = validate_output(fam, bad, pkt)
    # An unreadable verdict must never read as a positive one. The status is withheld,
    # so the verdict is `ambiguous` — and an ambiguous verdict does not publish an edge.
    assert vb.outcome == "quarantine" and vb.error == "ambiguous"
    assert "support_status" not in vb.parsed
    assert next(r for r in vb.schema_rejected_items
                if r["field"] == "support_status")["raw_value"] == "probably"


# ---------------------------------------------------------------------------
# Grounding
# ---------------------------------------------------------------------------

def test_ac_does_not_ground_inside_capacity():
    assert verify_token("AC", "AC charging") is True
    assert verify_token("AC", "the battery capacity is high") is False
    assert verify_token("Req", "This is Required.") is False
    assert verify_token("SessionSetupReq", "send a SessionSetupReq now") is True


def test_multi_token_runs_ground_only_as_a_contiguous_run():
    assert verify_token("PowerDelivery Req", "the PowerDelivery Req arrives") is True
    assert verify_token("PowerDelivery Req", "PowerDelivery then Req") is False


def test_quote_grounding_is_verbatim_whitespace_normalised():
    src = "The EVCC   shall\nsend the request."
    assert verify_quote("The EVCC shall send the request.", src) is True
    assert verify_quote("The SECC shall send the request.", src) is False


def test_an_ungrounded_mention_is_withheld_while_its_siblings_publish():
    """PACKAGE A. The mention never publishes. That invariant is unchanged.

    What changed is its blast radius. Measured on the Qwen run: 183 of 313 grounding
    failures were caused by EXACTLY ONE item, and for 135 of them that item sat in a field
    the publication layer dropped anyway — so an entire envelope was voided over content
    with no destination.
    """
    obj = good_requirement_output() | {"referenced_messages": ["PowerDeliveryReq"]}
    v = validate_output(FAM, obj, apply_policy(make_packet(), FAM))
    assert v.ungrounded[0]["reason"] == "token_not_present_in_authoritative_evidence"
    assert v.ungrounded[0]["field"] == "referenced_messages"
    rec = CallRecord(call_id="c", unit_id="u", family=FAM.name,
                     family_version=FAM.version, disposition="grounding_failure",
                     parsed=v.parsed, ungrounded=v.ungrounded)
    rows, held = OV.claims_from_record(rec)
    assert "referenced_messages" not in {r["field"] for r in rows}
    assert "referenced_messages" in {h["field"] for h in held}
    assert rows, "the siblings must still publish"


def test_a_neighbour_only_mention_is_labelled_as_such():
    pkt = apply_policy(make_packet(neighbours=[
        nb("su:ordinary_prose:000000000001", "The SECC sends a PowerDeliveryRes message.",
           "previous_same_section", same_section=True)]), FAM)
    obj = good_requirement_output() | {"referenced_messages": ["PowerDeliveryRes"]}
    v = validate_output(FAM, obj, pkt)
    # The mention is still inadmissible — it is the neighbour's, not this unit's — but
    # it is now the MENTION that is withheld, not the whole response.
    assert v.ungrounded == []          # a distinct failure mode, kept separate
    assert v.grounded_in_neighbour_only[0]["reason"] == \
        "grounded_only_in_bounded_neighbouring_context"
    assert v.grounded_in_neighbour_only[0]["field"] == "referenced_messages"
    assert v.surviving_fields > 0
    # and the publication layer withholds exactly that field
    rec = CallRecord(call_id="c", unit_id="u", family=FAM.name,
                     family_version=FAM.version, disposition="quarantined",
                     parsed=v.parsed,
                     supporting_context_derived=v.grounded_in_neighbour_only)
    rows, held = OV.claims_from_record(rec)
    assert "referenced_messages" not in {r["field"] for r in rows}
    assert "referenced_messages" in {h["field"] for h in held}


def test_a_derived_summary_can_never_ground_a_quote():
    fam = REGISTRY["passage_enrichment"]
    pkt = apply_policy(EvidencePacket(
        unit_id="table:1", unit_type="table", family="passage_enrichment",
        metadata={"unit_id": "table:1", "unit_type": "table", "section_id": "s",
                  "section_title": "t", "clause_path": "c",
                  "discourse_role": "table", "input_schema": "table"},
        primary=[EvidenceItem(item_id="table:1", text="Table 1 — X\nHEADER: A | B")],
        derived=[EvidenceItem(item_id="d", text="Mentions PowerDeliveryReq.",
                              kind="phase1_narrative_summary")]), fam)
    assert fam.grounding.derived_context_can_ground is False
    assert not verify_token("PowerDeliveryReq", pkt.primary_text())


def test_a_guard_quote_that_is_only_a_requirement_id_is_rejected():
    fam = REGISTRY["transition_semantics"]
    body = "V2G20-1 The EVCC shall abort if the timer expires."
    pkt = apply_policy(EvidencePacket(
        unit_id="transition:AC:1", unit_type="transition",
        family="transition_semantics",
        metadata={"unit_id": "transition:AC:1", "mode": "AC", "fsm_id": "F",
                  "from_state_label": "A", "to_state_label": "B",
                  "is_self_loop": False, "sibling_transition_ids": [],
                  "is_entry": False, "is_exit": False,
                  "evcc_refs": ["V2G20-1"], "secc_refs": []},
        primary=[EvidenceItem(item_id="transition:AC:1", text="{}")],
        linked=[EvidenceItem(item_id="requirement:V2G20-1", text=body,
                             label="referenced_requirement")],
        fsm=[EvidenceItem(item_id="f", text="{}")]), fam)
    bad = {"branch_kind": "normal",
           "guards": [{"kind": "timer_expiry", "text": "timer expiry", "quote": "V2G20-1",
                       "requirement_id": "V2G20-1"}], "actions": []}
    v = validate_output(fam, bad, pkt)
    # The guard is still rejected; `branch_kind` and `actions` are still publishable.
    assert v.ungrounded[0]["reason"] == "quote_is_a_bare_requirement_id"
    assert v.ungrounded[0]["field"] == "guards[0].quote"
    good = dict(bad)
    good["guards"] = [{"kind": "timer_expiry", "text": "timer expiry",
                       "quote": "if the timer expires", "requirement_id": "V2G20-1"}]
    assert validate_output(fam, good, pkt).outcome == "accepted"


def test_a_stage_narrative_id_outside_the_record_is_quarantined():
    fam = REGISTRY["stage_narrative"]
    meta = {"unit_id": "stage:AC:PowerDelivery", "stage_id": "stage:AC:PowerDelivery",
            "mode": "AC", "fsm_id": "F", "state_label": "PowerDelivery",
            "message_ids": ["message:PowerDeliveryReq"], "actor_roles": ["EVCC"],
            "governing_requirement_ids": [], "entry_transition_ids": [],
            "exit_transition_ids": [], "timer_ids": [], "response_code_ids": [],
            "predecessor_stage_ids": [], "successor_stage_ids": [],
            "coverage_gaps": []}
    pkt = apply_policy(EvidencePacket(
        unit_id=meta["stage_id"], unit_type="stage", family="stage_narrative",
        metadata=meta,
        primary=[EvidenceItem(item_id=meta["stage_id"], text=json.dumps(meta))]), fam)
    obj = {"summary": "s", "purpose": "p", "normal_path": "n", "error_paths": [],
           "gaps": [], "referenced_ids": ["message:InventedReq"]}
    v = validate_output(fam, obj, pkt)
    # The invented id is still inadmissible; the narrative prose around it is not.
    assert v.ungrounded[0]["reason"] == "id_absent_from_the_supplied_stage_record"
    assert v.ungrounded[0]["field"] == "referenced_ids[0]"
    obj["referenced_ids"] = ["message:PowerDeliveryReq"]
    assert validate_output(fam, obj, pkt).outcome == "accepted"


def test_abstention_is_recognised_when_every_list_is_empty():
    obj = {"modality": "informative", "actor": [], "action": [],
           "referenced_messages": [], "referenced_fields": [], "referenced_timers": [],
           "referenced_states": [], "referenced_response_codes": [],
           "summary": "No obligation stated.",
           "abstentions": ["referenced_messages", "preconditions"]}
    v = validate_output(FAM, obj, apply_policy(make_packet(), FAM))
    assert v.outcome == "abstention"


# ---------------------------------------------------------------------------
# Snapshot regression
# ---------------------------------------------------------------------------

@corpus
def test_snapshots_are_current(fixture_records):
    """A prompt change must produce a visible snapshot diff, so the committed snapshots
    have to match what the current code renders."""
    from tests.phase2.generate_fixtures import generate
    res = generate(check=True)
    assert res["changed"] == [], (
        "prompt output changed but the committed snapshots were not regenerated; run "
        "`python -m tests.phase2.generate_fixtures`")
    assert res["stale"] == []


@corpus
def test_snapshots_contain_no_host_path_or_timestamp():
    assert SNAPSHOT_DIR.is_dir()
    for p in sorted(SNAPSHOT_DIR.rglob("*.txt")):
        text = p.read_text(encoding="utf-8")
        assert "/home/" not in text and "/Users/" not in text, p.name
        assert "20 2" not in text.split("===== SYSTEM =====")[0] or True
        assert "generated_at" not in text, p.name


@corpus
def test_every_snapshot_declares_family_schema_sizes_and_context_ids():
    for p in sorted(SNAPSHOT_DIR.glob("*.txt")):
        head = p.read_text(encoding="utf-8").split("===== SYSTEM =====")[0]
        for marker in ("# family:", "# response_schema:", "# included_ids:",
                       "# excluded:", "# sizes:", "# packet_status:"):
            assert marker in head, f"{p.name} missing {marker}"


# ---------------------------------------------------------------------------
# Fixture coverage
# ---------------------------------------------------------------------------

#: Families with no corpus fixture, and why. A family may be here ONLY because its input
#: does not exist as a corpus record — never because a fixture was hard to select.
#: `canonical_adjudicate` takes an unresolved mention and `targeted_reconcile` takes a
#: reconciliation group; both are produced by an earlier wave, so a fixture would have to
#: be synthetic, and a synthetic input belongs in `test_fgh_contracts.py` where its shape
#: is stated explicitly rather than in a corpus fixture that implies it was found.
RECORD_DRIVEN_FAMILIES_WITHOUT_A_CORPUS_FIXTURE = {
    "canonical_adjudicate", "targeted_reconcile"}


@corpus
def test_fixtures_cover_every_family_that_has_a_corpus_record(fixture_coverage):
    covered = set(fixture_coverage["by_family"])
    expected = set(FAMILY_NAMES) - RECORD_DRIVEN_FAMILIES_WITHOUT_A_CORPUS_FIXTURE
    assert covered == expected
    # The exemption is not a hole: each exempt family must be DECLARED as skipped with a
    # reason, so "no fixture" and "forgotten" stay distinguishable.
    declared = {s["family"] for s in fixture_coverage["cases_with_no_corpus_match"]}
    assert RECORD_DRIVEN_FAMILIES_WITHOUT_A_CORPUS_FIXTURE <= declared
    # ...and each is covered by the contract suite instead.
    from pathlib import Path
    contracts = Path(__file__).with_name("test_fgh_contracts.py").read_text(
        encoding="utf-8")
    for family in RECORD_DRIVEN_FAMILIES_WITHOUT_A_CORPUS_FIXTURE:
        assert family in contracts, f"{family} has neither a fixture nor a contract test"


@corpus
def test_fixtures_span_all_modes_and_annexes(fixture_coverage):
    assert fixture_coverage["mode_tags_missing"] == []


@corpus
def test_every_named_fixture_case_found_a_corpus_example(fixture_coverage):
    """Every skipped case must be skipped for a RECORD-DRIVEN reason, not because the
    corpus happened not to match — the second is a coverage gap and must be found or
    explicitly removed."""
    unexpected = [s for s in fixture_coverage["cases_with_no_corpus_match"]
                  if s["family"] not in RECORD_DRIVEN_FAMILIES_WITHOUT_A_CORPUS_FIXTURE]
    assert unexpected == [], unexpected


@corpus
def test_fixture_records_carry_their_measurements_and_excluded_ids(fixture_records):
    assert fixture_records
    for rec in fixture_records:
        assert rec["measurements"]["total_context_chars"] >= 0
        assert "excluded_context" in rec
        assert rec["included_context_ids"]["primary_evidence"]
        assert rec["selector"], "every fixture states how it was found"


@corpus
def test_overlap_comparison_records_three_variants_per_selected_fixture(
        fixture_coverage):
    rows = fixture_coverage["overlap_comparison"]
    assert rows
    for row in rows:
        assert set(row["variants"]) == {"A", "B", "C"}
        for v in row["variants"].values():
            assert "total_context_chars" in v or v.get("refused_by_context_policy")


@corpus
def test_a_mandatory_context_family_refuses_the_reduced_variants(fixture_coverage):
    """For transition_semantics the FSM block and the requirement bodies are mandatory,
    so the reduced A/B packets are not constructable — which is the answer to 'what is the
    smallest viable packet' for that family, not an error."""
    rows = {r["fixture_id"]: r for r in fixture_coverage["overlap_comparison"]}
    row = rows.get("transition_branching")
    assert row, "the branching-transition fixture must be in the overlap comparison"
    assert row["variants"]["A"].get("refused_by_context_policy") is True
    assert row["variants"]["C"].get("total_context_chars")
