"""The 2026-08-01 fixes: family selection, the applicability dimension contract,
disposition classification, per-family output budgets, and sequential-model resume.

One file, because these are one change: a 37-call probe on a new model exposed all five
at once, and the tests that keep them fixed read better together than scattered across
the suite.

Every test here asserts a CONTRACT, not a count of the current corpus — except the two
that deliberately pin 272 + 230 = 502, which the task specified and which are a fact
about the frozen Phase 1 corpus rather than about the code.
"""
from __future__ import annotations

import asyncio
import json

import pytest

from phase2.config import LLMConfig, Phase2Config, load_config
from phase2.contracts import (APPLICABILITY_DIMENSION_DOMAIN,
                                  DETERMINISTIC_AUTHORITY_DIMENSIONS)
from phase2.enrichment import (CONTRIBUTING, DISPOSITIONS, DISPOSITION_MEANING,
                                   LLMResponse, classify, execute)
from phase2.packets import (SELECTABLE_FAMILIES, FamilySelectionError,
                                build_work_plan, parse_family_selection)
from phase2.prompts import REGISTRY, render, validate_output as _validate_output_strict
# Canonical-envelope shim: these tests assert VALIDATION behaviour and were written
# against the flat shape. The wire shape has its own tests in
# test_p2_canonical_contract.py. See _envelope.py for why.
from tests.phase2._envelope import as_envelope as _as_envelope
from tests.phase2._envelope import wrap_validate as _wrap_validate


def _env(flat):
    """Wire fixtures for `applicability_cue` in the canonical envelope.

    These are end-to-end stub-transport tests: they assert what the executor does with a
    response that came off a wire, so when the wire shape changes the fixtures change with
    it. That is the difference between these and the shimmed validation tests.
    """
    from phase2.prompts import REGISTRY
    return _as_envelope(REGISTRY["applicability_cue"].output, flat)
validate_output = _wrap_validate(_validate_output_strict)

from phase2.schemas import APPLICABILITY_DIMENSION_VALUES

from .conftest import corpus


# =====================================================================================
# 1. Family selection
# =====================================================================================

def test_the_fifteen_selectable_families_are_derived_from_the_planners():
    """Not a retyped list. A family with no planner cannot be selected, because there is
    no plan for it to appear in."""
    assert len(SELECTABLE_FAMILIES) == 15
    for absent in ("relation_verify", "canonical_adjudicate", "targeted_reconcile"):
        assert absent not in SELECTABLE_FAMILIES


def test_no_selection_means_all_families():
    assert parse_family_selection(None) is None
    assert parse_family_selection("") is None
    assert parse_family_selection([]) is None


def test_a_comma_separated_value_and_repeated_arguments_agree():
    a = parse_family_selection("table_semantics,figure_semantics")
    b = parse_family_selection(["table_semantics", "figure_semantics"])
    c = parse_family_selection(["table_semantics,figure_semantics"])
    assert a == b == c == frozenset({"table_semantics", "figure_semantics"})


def test_whitespace_around_a_name_is_tolerated():
    assert parse_family_selection(" table_semantics , figure_semantics ") == frozenset(
        {"table_semantics", "figure_semantics"})


def test_an_unknown_family_is_rejected_and_the_error_lists_the_valid_names():
    with pytest.raises(FamilySelectionError) as exc:
        parse_family_selection("table_semantics,tabel_semantics")
    msg = str(exc.value)
    assert "tabel_semantics" in msg
    assert "table_semantics" in msg            # the valid list is shown
    for name in SELECTABLE_FAMILIES:
        assert name in msg, f"{name} missing from the error's valid-name list"


def test_a_family_without_a_planner_is_rejected_with_the_reason():
    with pytest.raises(FamilySelectionError) as exc:
        parse_family_selection("relation_verify")
    assert "record-driven" in str(exc.value)


@corpus
def test_selecting_two_families_plans_exactly_those_two(pass1, phase1):
    cfg = load_config()
    sel = frozenset({"table_semantics", "figure_semantics"})
    plan = build_work_plan(pass1, phase1, cfg, families=sel)
    assert set(plan.by("family")) == sel
    assert plan.is_filtered is True
    assert set(plan.families_selected) == sel


@corpus
def test_the_filtered_plan_reports_the_full_corpus_alongside_the_selection(pass1, phase1):
    """A filtered preflight must still be able to say what fraction it covers, or the
    operator cannot tell a deliberate 502-call run from a corpus that shrank."""
    cfg = load_config()
    full = build_work_plan(pass1, phase1, cfg)
    sel = build_work_plan(pass1, phase1, cfg,
                          families=frozenset({"table_semantics", "figure_semantics"}))
    assert sel.full_corpus_total == full.planned_total
    assert sel.full_corpus_by_family == full.by("family")
    assert sel.planned_total < sel.full_corpus_total


@corpus
def test_table_plus_figure_is_five_hundred_and_two_calls(pass1, phase1):
    """272 + 230. Pinned because the task pinned it; it is a fact about the frozen
    Phase 1 corpus, so it moves only when the corpus does."""
    cfg = load_config()
    plan = build_work_plan(pass1, phase1, cfg,
                           families=frozenset({"table_semantics", "figure_semantics"}))
    by = plan.by("family")
    assert by["table_semantics"] == 272
    assert by["figure_semantics"] == 230
    assert plan.planned_total == 502


@corpus
def test_an_unfiltered_plan_is_not_marked_filtered(pass1, phase1):
    plan = build_work_plan(pass1, phase1, load_config())
    assert plan.is_filtered is False
    assert plan.families_selected == ()


# =====================================================================================
# 2. The applicability dimension contract
# =====================================================================================

def test_mode_is_open_domain_and_deterministically_authoritative():
    """The two facts that decide the design. `mode` has no enumerable value list to offer
    a model, and the deterministic layer owns it outright — so it is not a dimension the
    model may be asked to resolve, and adding it to the response schema would contradict
    both declarations."""
    assert APPLICABILITY_DIMENSION_DOMAIN["mode"] is None
    assert "mode" in DETERMINISTIC_AUTHORITY_DIMENSIONS
    assert "mode" not in APPLICABILITY_DIMENSION_VALUES


def test_mode_is_not_a_second_copy_of_service_variant():
    """The tempting fix — enumerate mode as AC/DC/WPT/ACDP/AC_BPT/... — would duplicate
    `service_variant` under a second name. Two copies of a vocabulary is the defect class
    this codebase has already been bitten by twice."""
    service_variant = set(APPLICABILITY_DIMENSION_DOMAIN["service_variant"] or ())
    assert {"AC", "DC", "WPT", "AC_BPT", "DC_BPT", "DC_ACDP"} <= service_variant


@corpus
def test_every_asked_dimension_is_representable_by_the_response_schema(builder, pass1,
                                                                      phase1):
    """THE INVARIANT. Checked over every applicability packet in the corpus, not a
    sample: this is the defect that made 2,378 planned calls unanswerable."""
    cfg = load_config()
    plan = build_work_plan(pass1, phase1, cfg,
                           families=frozenset({"applicability_cue"}))
    assert plan.units, "no applicability units planned"
    representable = set(APPLICABILITY_DIMENSION_VALUES)
    for u in plan.units:
        md = builder.applicability_cue(u.unit_id).metadata
        asked = set(md["unresolved_dimensions"])
        assert asked <= representable, (
            f"{u.unit_id}: asked about {sorted(asked - representable)}, which this "
            f"family's response schema cannot represent")
        # and the vocabulary offered covers exactly what was asked
        assert set(md["allowed_values_per_dimension"]) == asked


@corpus
def test_a_withheld_dimension_is_recorded_with_its_reason_never_silently_dropped(
        builder, pass1, phase1):
    cfg = load_config()
    plan = build_work_plan(pass1, phase1, cfg,
                           families=frozenset({"applicability_cue"}))
    seen = 0
    for u in plan.units[:200]:
        md = builder.applicability_cue(u.unit_id).metadata
        for w in md.get("withheld_dimensions") or []:
            seen += 1
            assert w["dimension"] not in md["unresolved_dimensions"]
            assert w["reason"] in ("deterministic_authority_never_inferred",
                                   "open_domain_no_enumerable_values_to_offer")
    assert seen, "no withheld dimension observed; the fix would be untested"


def _applicability_packet(unresolved=("transfer_family",), resolved=None):
    from phase2.prompts import EvidenceItem, EvidencePacket
    return EvidencePacket(
        unit_id="requirement:V2G20-001", unit_type="requirement",
        family="applicability_cue",
        metadata={"unit_id": "requirement:V2G20-001", "unit_type": "requirement",
                  "section_id": "section:1", "section_title": "t", "clause_path": "1",
                  "input_schema": "applicability_probe",
                  "unresolved_dimensions": list(unresolved),
                  "already_resolved_dimensions": dict(resolved or {}),
                  "withheld_dimensions": [],
                  "allowed_values_per_dimension": {
                      d: list(APPLICABILITY_DIMENSION_VALUES.get(d, ()))
                      for d in unresolved},
                  "deterministic_sources_already_tried": ["local_text"]},
        primary=[EvidenceItem(
            item_id="requirement:V2G20-001",
            text="The automatic connection device pantograph (ACDP) components "
                 "supporting the automatic connection and disconnection process "
                 "shall be used for DC transfer.",
            kind="passage")])


def test_a_source_with_no_applicability_cue_can_say_so_by_abstaining():
    """A passage with no applicability cue must have an expressible answer. It did not:
    the only required field is a list, so an empty list was rejected as an empty
    envelope, and the honest answer and the broken answer were the same failure."""
    fam = REGISTRY["applicability_cue"]
    body = _env({"dimensions": [], "abstentions": ["transfer_family"]})
    v = validate_output(fam, json.dumps(body), _applicability_packet())
    assert v.outcome != "validation_failure", v.error


def test_a_genuinely_empty_response_is_still_a_failure():
    """The abstention allowance must not become a way for an empty answer to pass."""
    fam = REGISTRY["applicability_cue"]
    v = validate_output(fam, json.dumps({"dimensions": []}), _applicability_packet())
    assert v.outcome == "validation_failure", v.to_dict()


def test_the_acdp_case_produces_a_representable_answer():
    """The example from the bug report. The model classifies the ACDP definition using
    `transfer_family`, which the schema represents — it is not forced to reach for a
    dimension that cannot validate."""
    fam = REGISTRY["applicability_cue"]
    body = _env({"dimensions": [{"dimension": "transfer_family", "value": ["DC"],
                            "quote": "shall be used for DC transfer"}]})
    v = validate_output(fam, json.dumps(body), _applicability_packet())
    assert v.outcome != "validation_failure", v.error
    assert not v.ungrounded, v.ungrounded


def test_a_prompt_that_asks_an_unrepresentable_dimension_is_a_contract_error():
    """Not a model failure, and not a quiet rejection one response at a time. If the
    packet builder ever regresses, this raises where the defect is."""
    from phase2.schemas import PromptContractError
    from phase2.validation import semantic_checks
    fam = REGISTRY["applicability_cue"]
    pkt = _applicability_packet(unresolved=("transfer_family", "mode"))
    body = _env({"dimensions": [{"dimension": "transfer_family", "value": ["DC"],
                            "quote": "shall be used for DC transfer"}]})
    verdict = validate_output(fam, json.dumps(body), pkt)
    with pytest.raises(PromptContractError) as exc:
        semantic_checks(fam, verdict, pkt, store=None)
    assert "mode" in str(exc.value)


def test_a_proposal_for_a_deterministically_owned_dimension_is_a_violation():
    """Even if a model volunteers `mode` unasked, it is never applied — the deterministic
    layer's value is not overwritten by inference. The item enum rejects it outright, and
    the semantic layer names it for what it is."""
    fam = REGISTRY["applicability_cue"]
    body = _env({"dimensions": [{"dimension": "mode", "value": ["ACDP"], "quote": "ACDP"}],
            "abstentions": ["transfer_family"]})
    v = validate_output(fam, json.dumps(body), _applicability_packet())
    assert v.outcome != "accepted" or v.schema_rejected_items, v.to_dict()
    kept = [d.get("dimension") for d in (v.parsed or {}).get("dimensions", [])]
    assert "mode" not in kept, "a deterministically owned dimension was kept"


def test_an_illegal_enum_value_is_still_rejected():
    """The strict validator is not weakened by any of this."""
    fam = REGISTRY["applicability_cue"]
    body = _env({"dimensions": [{"dimension": "transfer_family", "value": ["PLASMA"],
                            "quote": "shall be used for DC transfer"}]})
    v = validate_output(fam, json.dumps(body), _applicability_packet())
    assert v.outcome != "accepted" or v.schema_rejected_items, "an illegal enum passed"


def test_an_unknown_extra_field_is_still_rejected():
    fam = REGISTRY["applicability_cue"]
    body = _env({"dimensions": [], "smuggled_field": "nope"})
    v = validate_output(fam, json.dumps(body), _applicability_packet())
    assert v.outcome == "validation_failure" or v.schema_rejected_items, v.to_dict()


# =====================================================================================
# 3. Disposition classification
# =====================================================================================

def test_parsing_failure_is_its_own_disposition_and_is_declared():
    assert "parsing_failure" in DISPOSITIONS
    assert "parsing_failure" in DISPOSITION_MEANING
    assert "parsing_failure" not in CONTRIBUTING


def test_no_json_is_not_a_schema_failure():
    """The bug: `parsed: null` was reported as `schema_failure`, which points the reader
    at the response contract when the cause is upstream of it."""
    assert classify(verdict_outcome="parsing_failure", packet_status="ok") \
        == "parsing_failure"
    assert classify(verdict_outcome="validation_failure", packet_status="ok") \
        == "schema_failure"


def test_the_two_meanings_do_not_describe_each_other():
    assert "NOT a schema failure" in DISPOSITION_MEANING["parsing_failure"]
    assert "JSON parsed" in DISPOSITION_MEANING["schema_failure"]


class _StubTransport:
    """Returns a prepared LLMResponse. Nothing touches a network."""

    def __init__(self, response):
        self.response = response

    async def complete(self, request):
        r = self.response
        return LLMResponse(request_id=request.request_id, unit_id=request.unit_id,
                           raw_text=r.get("content", ""),
                           http_status=200,
                           finish_reason=r.get("finish_reason"),
                           prompt_tokens=r.get("prompt_tokens", 100),
                           completion_tokens=r.get("completion_tokens", 10),
                           requested_max_tokens=request.max_tokens,
                           reasoning_chars=len(r.get("reasoning", "")),
                           reasoning_text=r.get("reasoning", ""))


def _one_call(_unused=None):
    from phase2.enrichment import plan_call
    return plan_call("applicability_cue", _applicability_packet(),
                     reserved_output_tokens=2048)


@pytest.mark.parametrize("response,expect_disposition,expect_error", [
    ({"content": "", "finish_reason": "stop"}, "parsing_failure", "empty_content"),
    ({"content": "", "finish_reason": "length", "reasoning": "thinking " * 400},
     "parsing_failure", "empty_content_after_reasoning"),
    ({"content": "not json at all", "finish_reason": "stop"},
     "parsing_failure", "invalid_json"),
    ({"content": '{"dimensions": [{"dimension": "transfer_',
      "finish_reason": "length"},
     "parsing_failure", "output_truncated_before_final_json"),
])
def test_failure_modes_are_classified_precisely(response, expect_disposition,
                                                expect_error):
    call = _one_call(None)
    recs = execute([call], _StubTransport(response), transport_mode="mock",
                   model_id="stub", concurrency=1, max_retries=0)
    rec = recs[0]
    assert rec.disposition == expect_disposition, rec.to_dict()
    assert rec.error_class == expect_error, rec.error_class


def test_valid_json_missing_a_required_field_is_a_schema_failure():
    call = _one_call(None)
    recs = execute([call], _StubTransport({"content": '{"wrong_key": 1}',
                                           "finish_reason": "stop"}),
                   transport_mode="mock", model_id="stub", concurrency=1, max_retries=0)
    assert recs[0].disposition == "schema_failure", recs[0].to_dict()
    assert recs[0].parsed is not None or recs[0].schema_rejected_items


def test_a_well_formed_grounded_answer_is_accepted():
    body = _env({"dimensions": [{"dimension": "transfer_family", "value": ["DC"],
                            "quote": "shall be used for DC transfer"}]})
    call = _one_call(None)
    recs = execute([call], _StubTransport({"content": json.dumps(body),
                                           "finish_reason": "stop"}),
                   transport_mode="mock", model_id="stub", concurrency=1, max_retries=0)
    assert recs[0].disposition in CONTRIBUTING, recs[0].to_dict()


def test_an_ungrounded_quote_does_not_reach_accepted():
    body = _env({"dimensions": [{"dimension": "transfer_family", "value": ["DC"],
                            "quote": "a sentence the source never contained"}]})
    call = _one_call(None)
    recs = execute([call], _StubTransport({"content": json.dumps(body),
                                           "finish_reason": "stop"}),
                   transport_mode="mock", model_id="stub", concurrency=1, max_retries=0)
    assert recs[0].disposition != "accepted", recs[0].to_dict()


def test_the_response_envelope_is_preserved_on_the_record():
    """finish_reason and the usage counts are the difference between "answered badly" and
    "never finished answering", and they were being discarded."""
    call = _one_call(None)
    recs = execute([call], _StubTransport({"content": "", "finish_reason": "length",
                                           "prompt_tokens": 1234,
                                           "completion_tokens": 2048,
                                           "reasoning": "x" * 99}),
                   transport_mode="mock", model_id="stub", concurrency=1, max_retries=0)
    rec = recs[0]
    assert rec.finish_reason == "length"
    assert rec.prompt_tokens == 1234
    assert rec.completion_tokens == 2048
    assert rec.reasoning_returned is True
    assert rec.reasoning_chars == 99
    assert rec.attempts and rec.attempts[0]["finish_reason"] == "length"


def test_the_bulky_fields_stay_out_of_the_compact_record():
    """records.jsonl has to stay loadable whole; the content and the parse go to
    attempts.jsonl."""
    call = _one_call(None)
    recs = execute([call], _StubTransport({"content": "x" * 5000,
                                           "finish_reason": "stop"}),
                   transport_mode="mock", model_id="stub", concurrency=1, max_retries=0)
    d = recs[0].to_dict()
    assert "raw_content" not in d and "parsed" not in d
    assert recs[0].raw_content == "x" * 5000       # still on the object, for the writer


# =====================================================================================
# 4. Output budgets
# =====================================================================================

def test_a_family_override_is_used_and_a_default_covers_the_rest():
    llm = LLMConfig(max_output_tokens=4096,
                    family_max_output_tokens={"table_semantics": 6144})
    assert llm.output_tokens_for("table_semantics") == 6144
    assert llm.output_tokens_for("note_semantics") == 4096
    assert llm.output_tokens_for(None) == 4096


def test_the_context_arithmetic_is_enforced_per_family():
    """estimated input + reserved output + safety margin <= context limit."""
    llm = LLMConfig(max_context_tokens=16384, max_input_tokens=9216,
                    context_safety_margin_tokens=1024,
                    max_output_tokens=4096,
                    family_max_output_tokens={"table_semantics": 11000})
    # 16384 - 11000 - 1024 = 4360, which is below max_input_tokens, so the ceiling drops
    assert llm.input_ceiling_for("table_semantics") == 4360
    assert llm.input_ceiling_for("note_semantics") == 9216


def test_a_family_budget_that_leaves_no_room_for_input_is_a_config_error():
    llm = LLMConfig(max_context_tokens=4096, context_safety_margin_tokens=1024,
                    family_max_output_tokens={"table_semantics": 4096})
    errs = llm.validate()
    assert any("table_semantics" in e for e in errs), errs


def test_a_misspelled_family_in_the_budget_map_is_rejected():
    cfg = Phase2Config(llm=LLMConfig(
        family_max_output_tokens={"tabel_semantics": 4096}))
    assert any("tabel_semantics" in e for e in cfg.validate())


def test_the_request_records_the_output_tokens_it_actually_asked_for():
    """The 1,500 that appeared on every request came from a dataclass default no
    configuration could reach."""
    fam = REGISTRY["applicability_cue"]
    rp = render(fam, _applicability_packet(), reserved_output_tokens=2048)
    assert rp.measurements["reserved_output_tokens"] == 2048
    assert rp.measurements["requested_max_tokens"] == 2048
    rp2 = render(fam, _applicability_packet(), reserved_output_tokens=6144)
    assert rp2.measurements["requested_max_tokens"] == 6144


def test_the_wire_asks_for_what_the_measurement_reserved():
    captured = {}

    class _Capture(_StubTransport):
        async def complete(self, request):
            captured["max_tokens"] = request.max_tokens
            return await super().complete(request)

    call = _one_call(None)
    execute([call], _Capture({"content": "{}", "finish_reason": "stop"}),
            transport_mode="mock", model_id="stub", concurrency=1, max_retries=0)
    assert captured["max_tokens"] == call.rendered.measurements["requested_max_tokens"]


def test_changing_a_family_budget_moves_the_config_digest():
    """So a result produced under the old budget is not silently reused under the new."""
    import hashlib

    def digest(cfg):
        return hashlib.sha256(
            json.dumps(cfg.describe(), sort_keys=True).encode()).hexdigest()

    a = Phase2Config(llm=LLMConfig(family_max_output_tokens={"table_semantics": 4096}))
    b = Phase2Config(llm=LLMConfig(family_max_output_tokens={"table_semantics": 6144}))
    assert digest(a) != digest(b)


def test_the_repository_config_gives_every_planned_family_a_budget():
    cfg = load_config()
    for family in SELECTABLE_FAMILIES:
        assert family in cfg.llm.family_max_output_tokens, family
    assert cfg.validate() == []


def test_the_repository_budgets_do_not_shrink_the_frozen_input_ceiling():
    """Every frozen packet measurement was made against a 9,216-token ceiling. If a
    per-family budget dropped it, every one of those measurements would need re-deriving
    — so this asserts the budgets were chosen to leave it alone."""
    cfg = load_config()
    for family in SELECTABLE_FAMILIES:
        # Assert the RULE, not a number from a previous deployment. The ceiling is
        # `min(max_input_tokens, max_context - family_output - margin)`; the proposition
        # under test is that no family's output reservation is large enough to drag the
        # first term below the configured `max_input_tokens`. Hardcoding 9,216 made this
        # test a record of one config rather than a guard on the invariant, and it went
        # stale the moment the deployment moved to a 24,000-token window.
        assert cfg.llm.input_ceiling_for(family) == cfg.llm.max_input_tokens, family


# =====================================================================================
# 5. Sequential model runs: accumulate, never lose, publish only when complete
# =====================================================================================

def _prev(disposition, digest="d1", model="m", family="table_semantics"):
    return {"disposition": disposition, "request_digest": digest, "family": family,
            "model_id": model}


class _Call:
    def __init__(self, digest="d1"):
        class _R:
            request_digest = digest
        self.rendered = _R()


def test_an_accepted_result_is_never_re_requested_even_when_named_for_retry():
    """The safety property of the whole sequential-model workflow: family A's accepted
    results, produced under model X, survive every later invocation."""
    from phase2.pipeline import is_reusable
    aggressive = frozenset({"accepted", "accepted_partial", "schema_failure",
                            "parsing_failure"})
    for good in CONTRIBUTING:
        assert is_reusable(_prev(good), _Call(), aggressive) is True


def test_a_quarantined_result_is_re_requested_only_when_asked_for():
    from phase2.pipeline import is_reusable
    assert is_reusable(_prev("schema_failure"), _Call(), frozenset()) is True
    assert is_reusable(_prev("schema_failure"), _Call(),
                       frozenset({"schema_failure"})) is False
    assert is_reusable(_prev("parsing_failure"), _Call(),
                       frozenset({"parsing_failure"})) is False


def test_a_transport_failure_is_always_re_requested():
    from phase2.pipeline import is_reusable
    assert is_reusable(_prev("transport_failure"), _Call(), frozenset()) is False


def test_a_result_from_a_different_request_is_not_reused():
    """Model X's answer to an older prompt is not model Y's answer to the current one."""
    from phase2.pipeline import is_reusable
    assert is_reusable(_prev("accepted", digest="OLD"), _Call("NEW"),
                       frozenset()) is False


def test_a_record_carries_the_provenance_a_later_run_needs():
    from phase2.enrichment import CallRecord
    fields = CallRecord(call_id="c", unit_id="u", family="f", family_version="1",
                        disposition="accepted").to_dict()
    for required in ("family", "model_id", "config_digest", "request_digest",
                     "run_selection", "retry_count"):
        assert required in fields, required
