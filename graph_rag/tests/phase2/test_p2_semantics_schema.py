"""Package B gates: modality preservation, numeric grounding, the evidential taxonomy.

Both gates were calibrated against the real 11,123-call Qwen run, not against fixtures.
The false-positive classes pinned here are ones the first implementation actually had and
that only appeared when the gate was run over 3,203 real summaries.
"""
from __future__ import annotations

import pytest

from phase2.schemas import (
    EVIDENTIAL_STATUS, EVIDENTIAL_STATES, PUBLISHABLE_STATES, GROUNDING_CLASSES,
    AtomicAssertion, ApplicabilityCandidate, Evidence, StructuredCondition,
    assertion_id_for, check_modality_preserved, check_numeric_grounding,
    grounding_may_publish, modals_in, numbers_in)


# ---------------------------------------------------------------------------
# Evidential taxonomy
# ---------------------------------------------------------------------------

def test_nine_states_replace_the_single_unknown():
    assert len(EVIDENTIAL_STATES) == 9
    assert "unknown" not in EVIDENTIAL_STATES


def test_three_states_are_assigned_by_the_validator_not_the_model():
    """That is the whole auditability property: the model cannot mark its own homework
    as `conflicting` or decide its own output was `schema_rejected`."""
    by_validator = {s for s, m in EVIDENTIAL_STATUS.items()
                    if m["assigner"] == "validator"}
    assert by_validator == {"conflicting", "insufficient_packet_context",
                            "schema_rejected"}


def test_every_non_publishable_state_that_carries_content_retains_its_raw_value():
    for s, m in EVIDENTIAL_STATUS.items():
        if not m["publishable"] and s != "model_abstention":
            assert m["retains_raw"], f"{s} discards the value it rejected"


def test_schema_rejected_always_retains_the_raw_value():
    """This is how 135 rejected real ISO actors become an alias table instead of an
    error string."""
    assert EVIDENTIAL_STATUS["schema_rejected"]["retains_raw"] is True
    assert "schema_rejected" not in PUBLISHABLE_STATES


# ---------------------------------------------------------------------------
# Grounding classes
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("cls,ok", [
    ("primary", True),
    ("linked_entity:table:48", True),
    ("context_only", False),
    ("none", False),
    ("", False),
])
def test_only_primary_and_linked_may_publish(cls, ok):
    assert grounding_may_publish(cls) is ok


def test_a_marker_is_context_and_can_never_ground_a_claim():
    """A `[TABLE OCCURS HERE]` marker says an artifact sits at that position. It is not
    evidence about that artifact's contents."""
    assert grounding_may_publish("context_only") is False
    assert "context_only" in GROUNDING_CLASSES


# ---------------------------------------------------------------------------
# Modality preservation
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("gen,src,kind", [
    ("The EVCC should send it.",   "The EVCC shall send it.",  "weakened"),
    ("The EVCC must send it.",     "The EVCC shall send it.",  "substituted"),
    ("The EVCC shall send it.",    "The EVCC may send it.",    "strengthened"),
    ("The EVCC should send it.",   "The EVCC sends it.",       "unsourced"),
    ("It should not be processed.", "It shall not be processed.", "weakened"),
])
def test_each_drift_direction_is_named_separately(gen, src, kind):
    """Four distinguishable defects with different causes and different fixes. Collapsing
    them into "modality mismatch" would hide that 476 of the measured cases are a
    same-strength word substitution (`must` for `shall`) rather than a weakening."""
    found = check_modality_preserved(gen, src)
    assert [f.kind for f in found] == [kind]


def test_a_verbatim_modal_is_never_a_finding():
    assert check_modality_preserved("The EVCC shall send it.",
                                    "The EVCC shall send it.") == []


def test_prose_with_no_modal_at_all_is_never_a_finding():
    assert check_modality_preserved("This clause describes the layout.",
                                    "The EVCC shall send it.") == []


def test_shall_not_is_not_read_as_shall():
    assert "shall not" in modals_in("The EVCC shall not process it.")
    assert "shall" not in modals_in("The EVCC shall not process it.")


def test_the_finding_records_what_it_compared_against():
    f = check_modality_preserved("it should happen", "it shall happen")[0]
    d = f.to_dict()
    assert d["generated_modal"] == "should"
    assert d["strongest_source_modal"] == "shall"
    assert d["reason"] == "modality_weakened_relative_to_primary_evidence"


# ---------------------------------------------------------------------------
# Numeric grounding — every false-positive class here was measured, not imagined
# ---------------------------------------------------------------------------

def test_a_generated_number_absent_from_evidence_is_caught():
    out = check_numeric_grounding("a timeout of 45 s", "the timeout is 60 s")
    assert [v["value"] for v in out] == ["45"]
    assert out[0]["reason"] == "generated_number_absent_from_primary_evidence"


def test_a_number_ending_a_sentence_still_grounds():
    """MEASURED false positive. The first pattern excluded a following `.`, so
    "...updated by IETF RFC 6946." did not match in the SOURCE while the same number
    matched mid-sentence in the generated text — 100 false findings on the real run.
    This repo had already learned the identical lesson for identifier grounding
    (`render.py`, `_TRAILING_PUNCT`)."""
    assert numbers_in("the timeout is 60.") == ["60"]
    assert check_numeric_grounding("a timeout of 60 s", "the timeout is 60.") == []
    # and the case that produced the 100 false findings, end to end
    assert check_numeric_grounding("updates from RFC 6946 apply",
                                   "... updated by IETF RFC 6946.") == []


def test_a_dotted_clause_id_is_one_token_not_four_numbers():
    assert numbers_in("see clause 8.3.5.3 for detail") == ["8.3.5.3"]


def test_a_requirement_id_is_not_a_number():
    assert numbers_in("requirement V2G20-2117 and table:48") == []


def test_a_version_after_an_acronym_is_an_identifier_not_a_value():
    """MEASURED false positive: 17 of 40 surviving findings were `TPM 2.0`. The rule is
    generic — an uppercase run of 2+ characters — not a curated technology list, so it
    does not reintroduce a hardcoded vocabulary."""
    assert numbers_in("without TPM 2.0 support") == []
    assert numbers_in("uses TLS 1.3 here") == []
    assert numbers_in("as per IETF RFC 6066") == []
    # ...but a real measurement immediately after a normal word is still a value
    assert numbers_in("a timeout of 45 s") == ["45"]


def test_equivalent_numeric_forms_ground_each_other():
    assert check_numeric_grounding("exactly 5 seconds", "exactly 5.0 seconds") == []


def test_linked_evidence_can_ground_a_number_primary_does_not_carry():
    assert check_numeric_grounding("the limit is 80 A", "see the table",
                                   ) != []
    assert check_numeric_grounding("the limit is 80 A", "see the table\n80 A max") == []


# ---------------------------------------------------------------------------
# Assertion / condition schema
# ---------------------------------------------------------------------------

def test_a_condition_that_cannot_be_structured_is_still_retained():
    """Recording a condition you could not decompose is a success. Omitting it is a
    failure — and the omission is invisible, which is what makes it worse."""
    c = StructuredCondition(original_text="if the conditions of 8.3 are met")
    assert c.is_structured is False
    assert c.to_dict()["original_text"] == "if the conditions of 8.3 are met"
    assert c.operator == "unresolved" and c.value_type == "unresolved"


def test_a_structured_condition_reports_itself_as_structured():
    c = StructuredCondition(original_text="if EVSEProcessing == Ongoing",
                            subject="EVSEProcessing", operator="equals",
                            value="Ongoing", value_type="enum_member")
    assert c.is_structured is True


def test_assertion_ids_are_deterministic_across_rebuilds():
    a = assertion_id_for("requirement:V2G20-2117", 0)
    assert a == assertion_id_for("requirement:V2G20-2117", 0)
    assert a != assertion_id_for("requirement:V2G20-2117", 1)
    assert a.startswith("assertion:")


def test_an_assertion_publishes_only_with_publishable_status_and_real_grounding():
    base = dict(assertion_id="a", source_unit_id="requirement:R", action="send")
    ok = AtomicAssertion(**base, evidential_status="stated",
                         evidence=[Evidence("requirement:R", "q", "primary")])
    assert ok.may_publish is True
    ctx = AtomicAssertion(**base, evidential_status="stated",
                          evidence=[Evidence("section:8", "q", "context_only")])
    assert ctx.may_publish is False, "context-only support cannot publish a claim"
    unres = AtomicAssertion(**base, evidential_status="unresolved",
                            evidence=[Evidence("requirement:R", "q", "primary")])
    assert unres.may_publish is False


def test_one_source_unit_carries_many_assertions():
    rid = "requirement:V2G20-2117"
    xs = [AtomicAssertion(assertion_id=assertion_id_for(rid, i), source_unit_id=rid,
                          action=f"a{i}") for i in range(6)]
    assert len({x.assertion_id for x in xs}) == 6


# ---------------------------------------------------------------------------
# Applicability — open value space, three authority tiers
# ---------------------------------------------------------------------------

def test_applicability_dimension_and_value_are_both_open_strings():
    """USER DECISION 2026-07-30. The closed 5-dimension vocabulary is what rejected 291
    correct extractions; parent/grandparent section titles carry real classifying signal
    that no fixed list anticipates."""
    c = ApplicabilityCandidate(dimension="deployment_environment",
                               value="private charging park")
    d = c.to_dict()
    assert d["dimension"] == "deployment_environment"
    assert d["value"] == "private charging park"


def test_an_llm_inferred_candidate_is_never_authoritative():
    inferred = ApplicabilityCandidate(dimension="transfer_family", value="AC",
                                      derived_from="llm_inference")
    fsm = ApplicabilityCandidate(dimension="transfer_family", value="AC",
                                 derived_from="fsm_mode")
    assert inferred.to_dict()["authoritative"] is False
    assert fsm.to_dict()["authoritative"] is True, \
        "the four FSM modes are a separate, exact authority tier"
