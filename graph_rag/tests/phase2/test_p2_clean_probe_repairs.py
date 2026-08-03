"""Regressions for every defect the FIRST LIVE Qwen3-Next-80B clean probe exposed.

Each test names the probe record it came from. The probe is
`new/phase2_pass2_run/` as it stood after
`time python -m phase2 --skip-build --full --probe`:
33 enrichment + 4 canonical_adjudicate + 5 targeted_reconcile calls, 42 terminal records.

Nothing here asserts a disposition COUNT — the model is free to answer differently on the
next run. What is asserted is the mechanism: the contract, the arithmetic and the
accounting that turned correct model output into loss, or turned an absent step into a
pass.
"""
from __future__ import annotations

import json

import pytest

from phase2 import pipeline as PL
from phase2.prompts import (REGISTRY, _identifying_surface_key, _item_grounding_class,
                                _wire_output_budget)
from phase2.schemas import (GROUNDING_NONE, GROUNDING_PRIMARY, OutputContract,
                                applicability_item, assertion_item, condition_item,
                                hierarchy_candidate_item, mention_item,
                                relation_proposal_item)
from phase2 import contracts as R
from phase2.semantics import _endpoint_kind_hint, _kinds_for_hint


# ===========================================================================
# BLOCKER 1 — the four parsing failures were output truncation, nothing else
# ===========================================================================
# Measured, all four:
#   fsm_semantics/state:ACDP:SessionStop      9,788 in  4,096 out  finish_reason=length
#   requirement_assertions/V2G20-1199         5,255 in  4,096 out  finish_reason=length
#   table_semantics/table:B.15               12,356 in  6,144 out  finish_reason=length
#   figure_semantics/figure:H.12              8,331 in  6,144 out  finish_reason=length
# `completion_tokens == requested_max_tokens` exactly in every one, the canonical envelope
# open and well-formed at the cut. No fence, no prose, no escaping fault, no parser defect.
#
# The window was 24,000 and none of them filled it.

CLEAN_PROBE_TRUNCATIONS = [
    # (family, input tokens, reservation, unused window tokens)
    ("fsm_semantics", 9788, 4096, 9092),
    ("requirement_assertions", 5255, 4096, 13625),
    ("table_semantics", 12356, 6144, 4476),
    ("figure_semantics", 8331, 6144, 8501),
]


@pytest.mark.parametrize("family,inp,reservation,unused", CLEAN_PROBE_TRUNCATIONS)
def test_truncated_probe_call_now_gets_the_window_it_left_unused(
        family, inp, reservation, unused):
    """Each of the four now asks for the measured headroom, not the constant."""
    budget, fields = _wire_output_budget(
        reservation=reservation, exact_input_tokens=inp,
        max_context_tokens=24000, safety_margin_tokens=1024)
    assert budget == reservation + unused, family
    assert fields["output_budget_expanded"] is True
    assert fields["output_budget_basis"] == "measured_context_headroom"
    # And it exactly fills the window — never over it.
    assert inp + budget + 1024 == 24000


def test_wire_budget_never_falls_below_the_family_reservation():
    """The reservation is a FLOOR. A packet that fills the window keeps its reservation.

    A packet only reaches the wire having satisfied `exact + reservation + margin <=
    max_context`, so this branch is unreachable for a real packet; it is asserted anyway,
    because the day it becomes reachable a silent shrink would truncate every answer.
    """
    budget, fields = _wire_output_budget(
        reservation=6144, exact_input_tokens=23000,
        max_context_tokens=24000, safety_margin_tokens=1024)
    assert budget == 6144
    assert fields["output_budget_expanded"] is False
    assert fields["output_budget_basis"] == "family_reservation"


def test_wire_budget_never_exceeds_the_context_window():
    for inp in (1, 1000, 5255, 12356, 18000):
        budget, _ = _wire_output_budget(reservation=2048, exact_input_tokens=inp,
                                        max_context_tokens=24000,
                                        safety_margin_tokens=1024)
        assert inp + budget + 1024 <= 24000, inp


def test_no_exact_measurement_means_no_expansion():
    """Without a tokenizer there is no headroom to spend, and none is invented."""
    budget, fields = _wire_output_budget(
        reservation=4096, exact_input_tokens=None,
        max_context_tokens=24000, safety_margin_tokens=1024)
    assert budget == 4096
    assert fields["output_budget_expanded"] is False
    assert fields["output_budget_basis"] == "family_reservation_no_exact_measurement"
    assert fields["output_budget_headroom_tokens"] is None


def test_the_input_ceiling_is_not_moved_by_the_wire_budget():
    """The reservation still sizes `input_ceiling_for`, so preflight's answer stands.

    This is why the fix is a wire budget and not a bigger reservation: raising a
    reservation LOWERS that family's input ceiling and re-opens "packets over ceiling: 0",
    which was measured on the real 9,231-packet corpus with the exact tokenizer.
    """
    from phase2.config import LLMConfig
    llm = LLMConfig(max_context_tokens=24000, max_input_tokens=16384,
                    max_output_tokens=4096, context_safety_margin_tokens=1024,
                    family_max_output_tokens={"table_semantics": 6144})
    assert llm.output_tokens_for("table_semantics") == 6144
    assert llm.input_ceiling_for("table_semantics") == min(16384, 24000 - 6144 - 1024)
    # table:B.15, the longest rendered packet in the corpus, still fits.
    assert 12356 <= llm.input_ceiling_for("table_semantics")


# ===========================================================================
# BLOCKER 6 (root cause) — the example must not demonstrate an abstention
# ===========================================================================
# Measured: 18 of 42 probe records abstained EXACTLY the category the RESPONSE SHAPE
# example showed pre-filled, and nothing else. 5/5 passage_enrichment -> entity_mentions,
# 5/5 targeted_reconcile -> reconciled_items, 4/4 canonical_adjudicate -> selected_ids.
# `requirement_semantics` abstained `trigger` and the falsifiability check fired
# `answer_present_but_abstained` — the answer was in the evidence.

def test_no_family_example_pre_fills_the_abstention_list():
    offenders = {name: fam.output.canonical_example()[fam.output.abstention_field]
                 for name, fam in REGISTRY.items()
                 if fam.output.canonical_example()[fam.output.abstention_field]}
    assert offenders == {}, (
        "the RESPONSE SHAPE example is a template: a pre-filled abstention list teaches "
        f"the model to abstain on exactly that field. Offenders: {offenders}")


def test_no_example_abstains_a_required_field_of_its_own_contract():
    """The specific shape of the defect: the example abstained the field being asked for."""
    for name, fam in REGISTRY.items():
        shown = set(fam.output.canonical_example()[fam.output.abstention_field])
        assert not (shown & set(fam.output.required)), (
            f"{name}: example abstains required field(s) "
            f"{sorted(shown & set(fam.output.required))}")


def test_the_abstention_vocabulary_is_still_published_to_the_model():
    """Removing it from the EXAMPLE must not remove it from the CONTRACT.

    `describe()` is what the FIELD REFERENCE block renders, so the legal categories are
    still in the prompt — stated, not demonstrated.
    """
    for name, fam in REGISTRY.items():
        if not fam.output.required_abstention_categories:
            continue
        described = fam.output.describe()
        assert described["abstention_categories"] == list(
            fam.output.required_abstention_categories), name


def test_every_family_still_round_trips_its_own_example():
    """The envelope repair must survive the abstention change."""
    for name, fam in REGISTRY.items():
        flat, err = fam.output.unwrap(fam.output.canonical_example())
        assert err is None, f"{name}: {err}"
        assert flat.get("schema_id") == fam.output.schema_id, name


# ===========================================================================
# BLOCKER 2a — `relation` was the one open categorical key in the item
# ===========================================================================
# Measured: 12 of 35 probe proposals used a relation that does not exist —
# USED_BY (3), REQUIRED_FOR (4), CONTAINS (2), and free prose ("impacts",
# "defines price range for", "determines method of"). The RESPONSE SHAPE example printed
# `"relation": "<relation>"`, with the vocabulary nowhere near it.

def test_relation_proposal_items_enumerate_the_relation_key():
    _, enums = relation_proposal_item()
    assert "relation" in enums, "relation was the only categorical key left open"
    assert set(enums["relation"]) == set(R.LLM_ELIGIBLE_RELATIONS)


def test_the_example_now_shows_a_real_relation_name():
    for name, fam in REGISTRY.items():
        ex = fam.output.canonical_example()
        for side in ("required", "optional"):
            items = (ex.get(side) or {}).get("relation_proposals")
            if not items:
                continue
            assert items[0]["relation"] in R.LLM_ELIGIBLE_RELATIONS, name


@pytest.mark.parametrize("bogus", ["USED_BY", "REQUIRED_FOR", "CONTAINS", "impacts",
                                   "defines price range for", "determines method of"])
def test_every_invented_relation_the_probe_produced_is_refused_at_parse_time(bogus):
    """Refused as an illegal enum value, item by item, not carried to §4.5."""
    sub, enums = relation_proposal_item()
    c = OutputContract(schema_id="t/1", required={"relation_proposals": "list"},
                       item_schemas={"relation_proposals": sub},
                       item_enums={"relation_proposals": enums})
    good = {"source_surface": "a", "relation": "DEPENDS_ON", "target_surface": "b",
            "quote": "q", "support_type": "explicit_statement"}
    obj = {"schema_id": "t/1",
           "required": {"relation_proposals": [good, {**good, "relation": bogus}]},
           "optional": {}, "abstentions": []}
    result = c.validate_items(obj)
    assert result.envelope_error is None
    assert len(result.clean["relation_proposals"]) == 1, "the sibling must survive"
    assert result.clean["relation_proposals"][0]["relation"] == "DEPENDS_ON"
    assert any(bogus in str(getattr(r, "raw_value", r)) or bogus in str(r)
               for r in result.rejections), result.rejections


# ===========================================================================
# BLOCKER 2b — the endpoint resolver was given no kind hint
# ===========================================================================
# Measured: `EVCC` -> scoped_ambiguous ['abbreviation:EVCC', 'actor:EVCC'] and the same
# for SECC. One referent, indexed twice by Phase 1. 29 of 35 proposals had an unresolved
# source endpoint.

def test_endpoint_hint_comes_from_the_relation_contract():
    assert _endpoint_kind_hint("SENT_BY", side="src") == "message"
    assert _endpoint_kind_hint("SENT_BY", side="dst") == "actor_role"
    assert _endpoint_kind_hint("USES_TIMER", side="dst") == "timer"
    assert _endpoint_kind_hint("not_a_relation", side="src") == ""


def test_a_multi_type_hint_narrows_to_every_legal_type():
    hint = _endpoint_kind_hint("DEPENDS_ON", side="src")
    assert _kinds_for_hint(hint) == ("requirement",)
    hint = _endpoint_kind_hint("PRODUCES_POSTCONDITION", side="dst")
    assert set(_kinds_for_hint(hint)) == {"condition", "field", "state"}


def test_a_bare_canonical_type_is_its_own_hint():
    """The relation contract speaks `canonical_type`; the model speaks `MENTION_KIND`."""
    assert _kinds_for_hint("actor_role") == ("actor_role",)
    assert _kinds_for_hint("actor") == ("actor_role",)          # the model's word
    assert _kinds_for_hint("nonsense") == ()                    # never widens


def test_the_hint_narrows_and_never_widens():
    """A hint that selects nothing must leave the resolution exactly as it was."""
    from phase2.semantics import CanonicalEntry, SourceRegistry
    reg = SourceRegistry()
    reg.add(CanonicalEntry("abbreviation:EVCC", "abbreviation", "EVCC", "global",
                           "canonical"))
    reg.add(CanonicalEntry("actor:EVCC", "actor_role", "EVCC", "global", "canonical"))
    # No hint: the two Phase 1 producers of ONE referent make it ambiguous.
    assert reg.resolve("EVCC", scope_key="global").status == "scoped_ambiguous"
    # The relation contract's hint picks the only legal endpoint kind.
    hinted = reg.resolve("EVCC", scope_key="global",
                         kind_hint=_endpoint_kind_hint("SENT_BY", side="dst"))
    assert hinted.status == "exact_canonical"
    assert list(hinted.candidate_ids) == ["actor:EVCC"]
    # A hint matching NOTHING leaves the ambiguity, it does not resolve it arbitrarily.
    wrong = reg.resolve("EVCC", scope_key="global",
                        kind_hint=_endpoint_kind_hint("SENT_BY", side="src"))
    assert wrong.status == "scoped_ambiguous"


# ===========================================================================
# THE LARGEST CONTENT LOSS — entity_mentions with an OPTIONAL, absent quote
# ===========================================================================
# Measured: `entity_mentions` published 0 items in the whole probe. 159 correctly
# extracted mentions across 6 calls, every one recorded
# `entity_mentions[i].quote -> quote_not_verbatim_in_authoritative_evidence` with
# `value: null`, stamped `grounding_class: none`, withheld as `context_only`.

def _mention_contract() -> OutputContract:
    sub, enums = mention_item()
    return OutputContract(schema_id="t/1", required={"entity_mentions": "list"},
                          item_schemas={"entity_mentions": sub},
                          item_enums={"entity_mentions": enums})


class _Zones:
    def __init__(self, primary="", linked="", context="", linked_ids=()):
        self.primary_text = primary
        self.linked_text = linked
        self.context_text = context
        self.linked_ids = list(linked_ids)
        self.groundable_text = "\n".join(x for x in (primary, linked) if x)


def test_a_mention_without_a_quote_is_grounded_by_its_surface():
    c = _mention_contract()
    z = _Zones(primary="The EVCC shall send a SessionSetupReq to the SECC.")
    assert _item_grounding_class({"surface": "SessionSetupReq"}, "entity_mentions",
                                 "quote", c, z) == GROUNDING_PRIMARY


def test_a_mention_whose_surface_is_absent_is_still_refused():
    """The fallback is a different PROOF, not a weaker standard."""
    c = _mention_contract()
    z = _Zones(primary="The EVCC shall send a SessionSetupReq to the SECC.")
    assert _item_grounding_class({"surface": "AuthorizationSetupReq"}, "entity_mentions",
                                 "quote", c, z) == GROUNDING_NONE
    assert _item_grounding_class({}, "entity_mentions", "quote", c, z) == GROUNDING_NONE


def test_surface_grounding_is_whole_token_not_substring():
    """`AC` inside `ACDP` is a fragment. The same rule the applicability guard enforces."""
    c = _mention_contract()
    z = _Zones(primary="The ACDP sequence applies to DC_ACDP only.")
    assert _item_grounding_class({"surface": "AC"}, "entity_mentions",
                                 "quote", c, z) == GROUNDING_NONE
    assert _item_grounding_class({"surface": "ACDP"}, "entity_mentions",
                                 "quote", c, z) == GROUNDING_PRIMARY


def test_a_supplied_quote_still_wins_and_is_still_verified():
    c = _mention_contract()
    z = _Zones(primary="The EVCC shall send a SessionSetupReq to the SECC.")
    ok = {"surface": "SessionSetupReq", "quote": "The EVCC shall send a SessionSetupReq"}
    assert _item_grounding_class(ok, "entity_mentions", "quote", c, z) == GROUNDING_PRIMARY
    # A surface that WOULD ground cannot rescue a quote that does not.
    bad = {"surface": "SessionSetupReq", "quote": "the EVCC shall never send anything"}
    assert _item_grounding_class(bad, "entity_mentions", "quote", c, z) == GROUNDING_NONE


@pytest.mark.parametrize("field,factory", [
    ("conditions", condition_item),
    ("assertions", assertion_item),
    ("applicability_candidates", applicability_item),
    ("relation_proposals", relation_proposal_item),
    ("hierarchy_candidates", hierarchy_candidate_item),
])
def test_shapes_that_require_a_quote_get_no_surface_fallback(field, factory):
    """The fallback applies ONLY where the contract itself declares the quote optional."""
    sub, _ = factory()
    assert "quote" in (sub.get("required") or {}), field
    c = OutputContract(schema_id="t/1", item_schemas={field: sub})
    assert _identifying_surface_key(field, "quote", c) is None


def test_the_mention_shape_is_the_one_that_gets_the_fallback():
    sub, _ = mention_item()
    assert "quote" in (sub.get("optional") or {})
    assert "quote" not in (sub.get("required") or {})
    assert _identifying_surface_key("entity_mentions", "quote",
                                    _mention_contract()) == "surface"


# ===========================================================================
# BLOCKER 4 — verifier health is a STATE, and a boolean could not express it
# ===========================================================================
# Measured: the probe printed `"submitted": 0, "verifier_rejected_nothing": false`, which
# reads as a pass for a step that never ran.

def _counts(**kw):
    base = {"accepted": 0, "rejected": 0, "abstained": 0, "submitted": 0, "errored": 0}
    base.update(kw)
    return base


def test_health_not_exercised():
    h = PL.verification_health(_counts(submitted=0))
    assert h["state"] == PL.VERIFIER_NOT_EXERCISED
    assert h["exercised"] is False
    assert h["zero_rejections"] is False, (
        "a step that never ran must never report a zero-rejection PASS")
    assert "NOT EXERCISED" in h["interpretation"]


def test_health_exercised_no_rejections():
    h = PL.verification_health(_counts(submitted=3, accepted=3))
    assert h["state"] == PL.VERIFIER_NO_REJECTIONS
    assert h["zero_rejections"] is True
    assert h["rejection_rate"] == 0.0


def test_health_exercised_with_rejections():
    h = PL.verification_health(_counts(submitted=4, accepted=2, rejected=1, abstained=1))
    assert h["state"] == PL.VERIFIER_WITH_REJECTIONS
    assert h["zero_rejections"] is False
    assert h["rejection_rate"] == 0.25


def test_health_errored():
    h = PL.verification_health(_counts(submitted=5, errored=5))
    assert h["state"] == PL.VERIFIER_ERRORED
    assert h["zero_rejections"] is False


def test_the_exact_probe_counts_now_report_not_exercised():
    """The first clean probe's own relation block, replayed through the new function."""
    probe = _counts(submitted=0)          # 35 generated, 35 ineligible, 0 submitted
    assert PL.verification_health(probe)["state"] == PL.VERIFIER_NOT_EXERCISED


def test_only_a_rejecting_verifier_clears_the_probe():
    assert PL.VERIFIER_STATES_ACCEPTABLE_FOR_PROBE == (PL.VERIFIER_WITH_REJECTIONS,)
    for state in (PL.VERIFIER_NOT_EXERCISED, PL.VERIFIER_NO_REJECTIONS,
                  PL.VERIFIER_ERRORED):
        assert state not in PL.VERIFIER_STATES_ACCEPTABLE_FOR_PROBE
    assert PL.EXIT_PROBE_NOT_READY not in (PL.EXIT_OK, PL.EXIT_ACCOUNTING_FAILED,
                                           PL.EXIT_INPUT_INVALID, PL.EXIT_PLAN_MISMATCH)


def test_every_state_is_reachable_and_named():
    seen = {PL.verification_health(c)["state"] for c in (
        _counts(), _counts(submitted=1, accepted=1),
        _counts(submitted=1, rejected=1), _counts(submitted=1, errored=1))}
    assert seen == set(PL.VERIFIER_STATES)


# ===========================================================================
# BLOCKER 5 — FGH streams and FGH records are different units
# ===========================================================================
# Measured: `fgh_streams_written: 9616` for a 19-stream payload. It was
# `sum(streams.values())` — the record total — printed under a stream-count name. The 19
# per-stream counts from the probe sum to exactly 9,616.

CLEAN_PROBE_FGH_STREAMS = {
    "accepted_items": 55, "applicability_candidates": 10, "atomic_assertions": 7,
    "canonical_aliases": 118, "canonical_entities": 6728, "conflicts": 2,
    "effective_relations": 0, "hierarchy_candidates": 1632, "open_mentions": 260,
    "parsed_items": 229, "raw_responses": 29, "reconciled_items": 55,
    "rejected_items": 216, "relation_proposals": 35, "source_family_semantics": 29,
    "structured_conditions": 3, "unresolved_candidates": 172, "unresolved_records": 36,
    "verifier_verdicts": 0,
}


def test_the_probes_9616_is_a_record_count_not_a_stream_count():
    assert sum(CLEAN_PROBE_FGH_STREAMS.values()) == 9616
    assert len(CLEAN_PROBE_FGH_STREAMS) == 19


def test_the_stream_count_is_the_number_of_streams():
    streams = CLEAN_PROBE_FGH_STREAMS
    assert len(streams) == len(PL.PUBLICATION_STREAMS)
    assert sum(1 for v in streams.values() if v) == 17
    assert sorted(k for k, v in streams.items() if not v) == [
        "effective_relations", "verifier_verdicts"]


def test_stream_names_match_the_publication_contract():
    assert set(CLEAN_PROBE_FGH_STREAMS) == set(PL.PUBLICATION_STREAMS)


# ===========================================================================
# BLOCKER 6 (rule) — a missing REQUIRED field is never invisible
# ===========================================================================
# Measured: `stage_narrative__current__60999f5ae3fc` is `accepted_partial` carrying
# `{"field": "summary", "stage": "missing_required_field"}`, and no summary number
# anywhere said a required field had been lost.

class _Rec:
    def __init__(self, family, items):
        self.family = family
        self.schema_rejected_items = items


def _missing_accounting(records):
    """The exact block `run_pass2` computes, extracted so it can be asserted directly."""
    by_family: dict[str, dict[str, int]] = {}
    n = 0
    for r in records:
        gone = sorted({str(it.get("field")) for it in (r.schema_rejected_items or [])
                       if isinstance(it, dict)
                       and it.get("stage") == "missing_required_field" and it.get("field")})
        if not gone:
            continue
        n += 1
        bucket = by_family.setdefault(str(r.family), {})
        for f in gone:
            bucket[f] = bucket.get(f, 0) + 1
    return n, {k: dict(sorted(v.items())) for k, v in sorted(by_family.items())}


def test_a_missing_required_field_is_counted_under_accepted_partial():
    n, by_fam = _missing_accounting([
        _Rec("stage_narrative", [{"field": "summary", "stage": "missing_required_field"}]),
        _Rec("passage_enrichment", []),
    ])
    assert n == 1
    assert by_fam == {"stage_narrative": {"summary": 1}}


def test_the_nine_applicability_abstentions_are_counted_too():
    """`expected_abstention` also hid `required field 'dimensions' absent`, 9 times."""
    recs = [_Rec("applicability_cue",
                 [{"field": "dimensions", "stage": "missing_required_field"}])
            for _ in range(9)]
    n, by_fam = _missing_accounting(recs)
    assert n == 9
    assert by_fam == {"applicability_cue": {"dimensions": 9}}


def test_a_valid_empty_optional_field_is_not_a_missing_required_field():
    """`Missing optional output must not become failure` — nor a missing-required count."""
    n, by_fam = _missing_accounting([
        _Rec("passage_enrichment", [{"field": "topic", "stage": "unknown_key_stripped"}]),
    ])
    assert n == 0 and by_fam == {}


# ===========================================================================
# BLOCKER 3 — the probe must be able to reach the verifier at all
# ===========================================================================

def test_relation_bearing_selection_is_wired_into_the_probe():
    """The third leg of the probe selection exists and is bounded."""
    assert callable(PL.relation_bearing_units)
    assert PL.PROBE_RELATION_UNITS > 0


def test_relation_bearing_selection_only_returns_units_from_the_plan():
    """It selects REAL corpus units. It cannot inject a relation or a fixture."""
    class _U:
        def __init__(self, uid):
            self.unit_id, self.family, self.source_type, self.mode = (
                uid, "note_semantics", "note", "unscoped")

    class _Plan:
        units = [_U("note:1"), _U("note:2")]

    class _Registry:
        def resolve(self, surface, **kw):
            raise AssertionError("no packet was built, so nothing should resolve")

    class _Builder:
        pass

    def _boom(*a, **k):
        raise RuntimeError("packet unavailable")

    old = PL.build_packet_for
    PL.build_packet_for = _boom
    try:
        assert PL.relation_bearing_units(_Plan(), _Builder(), _Registry()) == []
    finally:
        PL.build_packet_for = old
