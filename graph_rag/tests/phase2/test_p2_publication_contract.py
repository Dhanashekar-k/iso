"""Package A acceptance gates: one source of truth for publication, item-level validation.

Every test here pins a defect that the 11,123-call Qwen2.5-72B run actually shipped. The
docstrings carry the measured cost, because a gate whose reason has been forgotten is the
next thing someone "simplifies".
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from phase2 import enrichment as OV
from phase2.enrichment import CallRecord, classify
from tests.phase2._envelope import as_envelope as _as_envelope
from phase2.packets import merge_edge_support
from phase2.prompts import REGISTRY

REPO = Path(__file__).resolve().parents[2]


def _rec(**kw) -> CallRecord:
    base = dict(call_id="c1", unit_id="u1", family="field_semantics",
                family_version="2", disposition="accepted", model_id="m",
                transport="mock", source_type="field")
    base.update(kw)
    return CallRecord(**base)


# ---------------------------------------------------------------------------
# 3.1 One source of truth for the publishable field set
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("name", sorted(REGISTRY))
def test_publishable_field_set_equals_the_active_contract_field_set(name):
    """THE Package A gate.

    The retired `CLAIM_SUBJECTS` dict dropped 23 declared schema fields across the eight
    families and named 5 keys present in no schema — four of them typos
    (`error_handling`/`error_behaviour`, `default_value`/`default_semantics`,
    `endpoints_ok`/`endpoint_types_ok`, `failure_paths`/`error_paths`), each of which
    dropped the real field twice: once by omission, once by a name that could never match.
    From 888 accepted `requirement_semantics` calls alone that discarded ~3,750 validated
    atomic items.
    """
    spec = REGISTRY[name]
    contract = set(spec.output.required) | set(spec.output.optional)
    assert set(OV.publishable_fields(name)) == contract


def test_no_hardcoded_publication_field_list_survives_anywhere():
    """A second list is the defect. Assert the module cannot grow one back.

    Checked against the AST, not the text, so the docstring that explains why the old
    dict was removed does not itself trip the gate.
    """
    import ast
    tree = ast.parse((REPO / "phase2" / "enrichment.py").read_text())
    assigned = {t.id for n in ast.walk(tree)
                for t in getattr(n, "targets", []) + (
                    [n.target] if isinstance(n, ast.AnnAssign) else [])
                if isinstance(t, ast.Name)}
    assert "CLAIM_SUBJECTS" not in assigned

    # No field name that exists in no schema may appear as a string literal in the code.
    every_field = {f for name in REGISTRY for f in OV.publishable_fields(name)}
    literals = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant)
                and isinstance(n.value, str)}
    for dead in ("endpoints_ok", "failure_paths", "default_value", "error_handling"):
        assert dead not in literals, f"{dead} is a field of no family's schema"
        assert dead not in every_field


def test_the_abstention_field_is_not_publishable():
    """`abstentions` declares what the source does NOT say. That is accounting, not a
    claim, and publishing it would put an absence into the graph as a fact."""
    for name, spec in REGISTRY.items():
        assert spec.output.abstention_field not in OV.publishable_fields(name)


# ---------------------------------------------------------------------------
# 3.2 / 3.3 Item-level validation: a malformed item must not destroy its siblings
# ---------------------------------------------------------------------------

def test_a_bad_list_element_is_dropped_and_its_siblings_are_kept():
    contract = REGISTRY["requirement_semantics"].output
    out = contract.validate_items(_as_envelope(contract, {
        "modality": "shall", "actor": ["EVCC", "SDP client"], "action": ["send"],
        "referenced_messages": [], "referenced_fields": [], "referenced_timers": [],
        "referenced_states": [], "referenced_response_codes": [],
        "summary": "The EVCC shall send it."}))
    assert out.ok
    assert out.clean["actor"] == ["EVCC"]
    rej = [r for r in out.rejections if r.field == "actor"]
    assert len(rej) == 1 and rej[0].raw_value == "SDP client"


def test_every_rejected_item_retains_everything_needed_to_re_judge_it():
    """§3.2. Raw value, field, item index, stage and reason — or the rejection is a
    count, and a count cannot seed an alias table or a schema fix."""
    contract = REGISTRY["requirement_semantics"].output
    out = contract.validate_items(_as_envelope(contract, {
        "modality": "must", "actor": ["EVCC"], "action": ["send"],
        "referenced_messages": [], "referenced_fields": [], "referenced_timers": [],
        "referenced_states": [], "referenced_response_codes": [], "summary": "s",
        "preconditions": [{"text": "no quote"}]}))
    by_field = {r.field: r for r in out.rejections}
    assert by_field["modality"].raw_value == "must"
    assert by_field["modality"].stage == "field_enum"
    assert by_field["preconditions[0]"].item_index == 0
    assert by_field["preconditions[0]"].raw_value == {"text": "no quote"}
    for r in out.rejections:
        d = r.to_dict()
        assert set(d) == {"field", "item_index", "stage", "reason", "raw_value"}
        assert d["reason"]


def test_an_envelope_is_lost_only_when_nothing_publishable_survives():
    contract = REGISTRY["relation_generate"].output
    out = contract.validate_items(_as_envelope(contract, {"edges": [{"src": "a", "relation": "NOT_A_RELATION",
                                              "dst": "b", "evidence_quote": "q",
                                              "support": "explicit"}]}))
    assert not out.ok and out.envelope_error
    assert out.rejections[0].raw_value["relation"] == "NOT_A_RELATION"


def test_the_strict_all_or_nothing_validator_is_unchanged():
    """`validate()` still raises. Item-level acceptance is the EXECUTOR's policy, not a
    weakening of the contract — the contract tests still hold it to the letter."""
    from phase2.schemas import PromptContractError
    contract = REGISTRY["requirement_semantics"].output
    with pytest.raises(PromptContractError):
        contract.validate(_as_envelope(contract, {"modality": "must"}))


# ---------------------------------------------------------------------------
# 3.4 / 3.5 The verifier verdict gates publication, joined on the full edge identity
# ---------------------------------------------------------------------------

def _edge_pair(support_status="explicit", direction_ok=True, endpoint_types_ok=True):
    gen = _rec(family="relation_generate", disposition="accepted",
               parsed={"edges": [{"src": "requirement:R1", "relation": "GOVERNS",
                                  "dst": "message:M", "evidence_quote": "q",
                                  "support": "explicit"}]})
    ver = CallRecord(call_id="v1", unit_id="requirement:R1|GOVERNS|message:M",
                     family="relation_verify", family_version="1",
                     disposition="accepted",
                     parsed={"support_status": support_status,
                             "direction_ok": direction_ok,
                             "endpoint_types_ok": endpoint_types_ok, "reason": "r"})
    return gen, ver


def test_a_positively_verified_edge_publishes():
    out = OV.build_overlay(list(_edge_pair()))
    assert len(out["edges"]["edges"]) == 1
    assert out["edges"]["edges"][0]["verdict"]["support_status"] == "explicit"


@pytest.mark.parametrize("kw,why", [
    ({"support_status": "contradicted"}, "support_status=contradicted"),
    ({"support_status": "insufficient"}, "support_status=insufficient"),
    ({"direction_ok": False}, "direction_ok=false"),
    ({"endpoint_types_ok": False}, "endpoint_types_ok=false"),
])
def test_a_negatively_verified_edge_does_not_publish(kw, why):
    """MEASURED: all 254 edges in the Qwen run were verified, 6 negatively — 4
    `contradicted`, 2 `insufficient`, 6 with `direction_ok=false` — and all 6 were
    published. The verify wave ran, was recorded, and changed nothing."""
    out = OV.build_overlay(list(_edge_pair(**kw)))
    assert out["edges"]["edges"] == []
    assert why in out["rejected_edges"][0]["rejected_because"]


def test_an_unverified_edge_does_not_publish():
    """Treating "no verdict" as "fine" reinstates self-certification quietly."""
    gen, _ = _edge_pair()
    out = OV.build_overlay([gen])
    assert out["edges"]["edges"] == []
    assert out["rejected_edges"][0]["rejected_because"] == \
        "no_independent_verifier_verdict"


def test_a_verdict_is_owned_by_its_edge_not_by_the_generating_requirement():
    """MEASURED: `owner_node_id` was None for the whole family, so reconciliation keyed on
    the source unit alone. 254 verdicts collapsed onto 126 subjects — one accepted claim
    merged five verdicts spanning two USES_TIMER edges, a GOVERNS edge and two
    preconditions — and produced all 8 of the run's "conflicts". Real contradictions: 0.
    """
    a = CallRecord(call_id="v1", unit_id="requirement:R1|GOVERNS|message:A",
                   family="relation_verify", family_version="1", disposition="accepted",
                   parsed={"support_status": "explicit", "direction_ok": True,
                           "endpoint_types_ok": True, "reason": "r"})
    b = CallRecord(call_id="v2", unit_id="requirement:R1|USES_TIMER|timer:T",
                   family="relation_verify", family_version="1", disposition="accepted",
                   parsed={"support_status": "implicit", "direction_ok": True,
                           "endpoint_types_ok": True, "reason": "r"})
    out = OV.build_overlay([a, b])
    owners = {c["owner_node_id"] for c in out["accepted"]}
    assert owners == {"requirement:R1|GOVERNS|message:A",
                      "requirement:R1|USES_TIMER|timer:T"}
    assert out["conflicts"] == [], "two different edges are not a contradiction"


# ---------------------------------------------------------------------------
# 3.6 `support` typing
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("support,expect_records,expect_status", [
    ([{"call_id": "x"}], 1, None),                       # valid one-item list
    ([{"call_id": "x"}, {"call_id": "y"}], 2, None),     # valid multi-item list
    ([], 0, None),                                       # empty list
    ("explicit", 0, "explicit"),                         # string instead of a list
    ("implicit", 0, "implicit"),
    (None, 0, None),
    (7, 0, None),                                        # invalid support value
])
def test_support_is_a_list_of_records_and_a_string_is_never_a_sequence(
        support, expect_records, expect_status):
    """MEASURED: `list("explicit")` produced eight one-character strings, so every one of
    the 254 edges carried `support_count == 9` (8 characters + 1 real record) and the
    model's categorical judgement was destroyed. `support_count` was noise on every edge
    any downstream confidence ranking would read."""
    out = merge_edge_support([{"src": "a", "relation": "GOVERNS", "dst": "b",
                               "support": support}])
    row = out["edges"][0]
    assert isinstance(row["support"], list)
    assert all(isinstance(x, dict) for x in row["support"])
    assert len(row["support"]) == expect_records
    assert row["support_count"] == len(row["support"])
    assert row.get("support_status") == expect_status


def test_support_count_is_never_the_length_of_a_word():
    out = merge_edge_support([{"src": "a", "relation": "GOVERNS", "dst": "b",
                               "support": "explicit", "call_id": "c1"}])
    assert out["edges"][0]["support_count"] == 1      # not 9


# ---------------------------------------------------------------------------
# 3.7 Grounding and semantic violations are different defects
# ---------------------------------------------------------------------------

def test_a_grounded_but_illegal_claim_is_not_labelled_ungrounded():
    """MEASURED: 433 of the 748 violation entries in the Qwen run were semantic, yet the
    overlay published `grounded_in_primary_evidence = not rec.ungrounded`, and
    `_quarantine_class` tested `ungrounded` BEFORE the semantic branch — so every
    semantically illegal claim was filed as a missing quote."""
    rec = _rec(family="relation_generate", disposition="semantic_rejection",
               parsed={"edges": [{"src": "a", "relation": "GOVERNS", "dst": "b",
                                  "evidence_quote": "q", "support": "explicit"}]},
               ungrounded=[{"field": "edges[0].dst",
                            "reason": "illegal_endpoint_types_for_this_relation"}])
    cls = OV.classify_violations(rec)
    assert cls["grounding_violation"] == []
    assert len(cls["endpoint_type_violation"]) == 1
    assert OV._quarantine_class(rec) == "semantically_illegal_claim"


@pytest.mark.parametrize("reason,bucket", [
    ("token_not_present_in_authoritative_evidence", "grounding_violation"),
    ("quote_not_verbatim_in_authoritative_evidence", "grounding_violation"),
    ("illegal_endpoint_types_for_this_relation", "endpoint_type_violation"),
    ("dst_is_not_a_node_in_this_graph", "candidate_resolution_violation"),
    ("dst_is_not_in_the_candidate_list", "candidate_resolution_violation"),
    ("modality_not_attested_by_a_modal_token_in_the_unit_body", "modality_violation"),
])
def test_each_violation_reason_lands_in_its_own_class(reason, bucket):
    rec = _rec(ungrounded=[{"field": "f", "reason": reason}])
    assert len(OV.classify_violations(rec)[bucket]) == 1


def test_an_unlabelled_entry_defaults_to_grounding_not_semantic():
    """It came out of the grounding list. Defaulting it to "semantic" would silently
    relabel the failures this separation exists to count."""
    rec = _rec(ungrounded=[{"field": "allowed_values"}])
    cls = OV.classify_violations(rec)
    assert len(cls["grounding_violation"]) == 1 and cls["semantic_violation"] == []


def test_grounded_in_primary_evidence_reflects_grounding_only():
    rec = _rec(disposition="semantic_rejection",
               parsed={"cardinality": "1", "allowed_values": ["a"]},
               ungrounded=[{"field": "allowed_values",
                            "reason": "dst_is_not_a_node_in_this_graph"}])
    rows, _ = OV.claims_from_record(rec)
    assert rows and all(r["grounded_in_primary_evidence"] for r in rows)


# ---------------------------------------------------------------------------
# The call disposition is a function of accepted-vs-rejected item counts
# ---------------------------------------------------------------------------

def test_a_partially_valid_response_is_accepted_partial_not_a_failure():
    assert classify(verdict_outcome="quarantine", packet_status="ok",
                    ungrounded=[{"field": "x"}], surviving_fields=8) == "accepted_partial"


def test_a_response_with_nothing_left_is_still_a_failure():
    assert classify(verdict_outcome="quarantine", packet_status="ok",
                    ungrounded=[{"field": "x"}],
                    surviving_fields=0) == "grounding_failure"


def test_omitting_the_count_preserves_the_old_all_or_nothing_behaviour():
    """The replay of the original run needs the pre-Package-A mapping to reproduce the
    original numbers for comparison. Keep that path reachable and tested."""
    assert classify(verdict_outcome="quarantine", packet_status="ok",
                    ungrounded=[{"field": "x"}]) == "grounding_failure"


def test_a_transport_failure_is_never_reclassified_by_item_counts():
    assert classify(verdict_outcome=None, packet_status="ok",
                    transport_error="timeout", surviving_fields=9) == "transport_failure"


# ---------------------------------------------------------------------------
# 3.8 Excluded-context reasons survive
# ---------------------------------------------------------------------------

def test_the_call_record_can_carry_an_exclusion_reason():
    """MEASURED: 1,800 terminal calls (16.2%) carried excluded evidence ids and not one
    carried a reason, so "was this call short of context?" was permanently unanswerable
    offline for that whole population."""
    rec = _rec(excluded_evidence_ids=["section:7.7.3"],
               excluded_evidence=[{"id": "section:7.7.3",
                                   "reason": "optional_context_removed_before_splitting",
                                   "section": "7.7.3", "label": "parent_section",
                                   "size_decision": "dropped_for_budget"}])
    d = rec.to_dict()
    assert d["excluded_evidence"][0]["reason"]
    assert d["excluded_evidence_ids"] == ["section:7.7.3"]   # existing consumers unbroken


# ---------------------------------------------------------------------------
# 3.9 Offline replay: zero model calls
# ---------------------------------------------------------------------------

def test_the_replay_module_cannot_reach_a_model():
    """§3.9 is "replay ... without sending any requests". Assert it structurally rather
    than trusting the docstring: the module must not import any transport."""
    import ast
    src = (REPO / "phase2" / "replay.py").read_text()
    imported = set()
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Import):
            imported |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            imported.add(n.module or "")
    for banned in ("httpx", "requests", "urllib", "aiohttp", "socket",
                   "phase_2.p2core.pass2_transport",
                   "phase_2.p2core.production_endpoint", "phase_2.p2core.llm_async"):
        assert not any(banned in m for m in imported), f"{banned} reachable from replay"
    assert ".p2core.pass2_transport" not in src


#: The ARCHIVED completed run, outside the package. It must not be `out/phase2_pass2_run`:
#: that is the LIVE run store, and a three-call smoke against a stub endpoint would then
#: satisfy this guard and fail every invariant a completed 11,123-call run establishes.
#: A test that fires on a scratch directory is a test that reports the wrong thing.
_COMPLETED_RUN = REPO.parent / "output_2" / "phase2_pass2_run"


@pytest.mark.skipif(not (_COMPLETED_RUN / "records.jsonl").exists(),
                    reason="the completed Pass-2 run is not present in this checkout")
def test_replay_of_the_real_run_recovers_content_and_holds_every_invariant():
    """The end-to-end gate. Runs against the real 11,123-call run when it is available."""
    import tempfile
    from phase2.replay import (compare, load_terminal_records,
                                            read_original, replay)
    run = _COMPLETED_RUN
    records, meta = load_terminal_records(run)
    assert meta["attempt_rows"] > meta["terminal_calls"], "census unit is the call, not the row"
    original = read_original(run)
    overlay = replay(records)
    rep = compare(original, overlay, records)

    # more is published than before, and nothing withheld leaked in
    assert rep["published"]["delta_claims"] > 0
    accepted = overlay["accepted"]
    for row in accepted:
        assert row["field"] in OV.publishable_fields(row["family"])
    # every published edge carries a positive verdict
    for e in overlay["edges"]["edges"]:
        v = e.get("verdict")
        assert v and v["support_status"] in ("explicit", "implicit")
        assert v.get("direction_ok") is not False
        assert isinstance(e["support"], list)
        assert all(isinstance(x, dict) for x in e["support"])
    # the six known verifier-rejected triples are gone
    published = {f"{e['src']}|{e['relation']}|{e['dst']}"
                 for e in overlay["edges"]["edges"]}
    assert "requirement:V2G20-2117|PRODUCES_POSTCONDITION|field:PowerDeliveryRes.EVSEStatus" \
        not in published
    # and the recovery is reported honestly, not as one flattering number
    c = rep["composition_of_published_claims"]
    assert set(c["after"]) == {"substantive_semantic_claims",
                               "deterministically_recomputable", "metadata_or_prose"}
    assert c["delta"]["substantive_semantic_claims"] > 0
