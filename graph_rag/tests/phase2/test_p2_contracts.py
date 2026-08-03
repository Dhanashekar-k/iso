"""Phase 2 output-contract schema tests (authority, validation, evidence, applicability)."""
from __future__ import annotations

from phase2 import contracts as C


def test_authority_and_validation_vocab():
    assert set(C.AUTHORITY) == {"source", "deterministic_derived", "fsm_derived",
                                "llm_derived", "derived_model_abstraction"}
    assert set(C.VALIDATION_STATUS) == {"accepted", "proposed", "rejected", "quarantined",
                                        "unresolved", "not_evaluated"}


def test_evidence_requires_verbatim_quote():
    ok = C.Evidence("normative_unit:V2G20-014", "normative_text", "the EVCC shall").validate()
    assert ok.source_type == "normative_text"
    try:
        C.Evidence("u", "normative_text", "   ").validate()
        raise AssertionError("empty quote must fail")
    except C.SchemaError:
        pass
    try:
        C.Evidence("u", "made_up_type", "x").validate()
        raise AssertionError("bad source_type must fail")
    except C.SchemaError:
        pass


def test_node_source_text_requires_provenance():
    n = C.Node("requirement:V2G20-1", "requirement", source_text="body", authority="source")
    try:
        n.validate()
        raise AssertionError("source_text without provenance must fail")
    except C.SchemaError:
        pass
    n.provenance = C.Provenance(source_ids=["block:1"], source_digest="sha256:x")
    n.validate()


def test_enrichment_can_never_be_source_authority():
    try:
        C.EnrichmentEnvelope("u", "unit_enrich", "1", "unit_enrich-1",
                             authority="source").validate()
        raise AssertionError("enrichment authority=source must fail")
    except C.SchemaError:
        pass
    C.EnrichmentEnvelope("u", "unit_enrich", "1", "unit_enrich-1",
                         authority="llm_derived").validate()


def test_accepted_recall_bearing_edge_requires_evidence():
    e = C.Edge("requirement:V2G20-1", "REQUIRES_PRECONDITION", "state:AC:X",
               validation_status="accepted", traversal_class="recall_bearing")
    try:
        e.validate()
        raise AssertionError("accepted recall-bearing edge with no evidence must fail")
    except C.SchemaError:
        pass
    e.add_evidence(C.Evidence("normative_unit:V2G20-1", "normative_text", "after ... established"))
    e.validate()


def test_edge_evidence_dedup_keeps_distinct_occurrences():
    e = C.Edge("a", "DEPENDS_ON", "b")
    ev1 = C.Evidence("u1", "normative_text", "quote one")
    ev2 = C.Evidence("u1", "normative_text", "quote one")   # duplicate
    ev3 = C.Evidence("u2", "normative_text", "quote two")   # distinct
    e.add_evidence(ev1); e.add_evidence(ev2); e.add_evidence(ev3)
    assert len(e.evidence) == 2, "duplicate evidence occurrence must be collapsed"


def test_applicability_unknown_cannot_carry_value():
    good = C.ApplicabilityDimension("directionality", value=[], resolution_status="unknown")
    good.validate()
    bad = C.ApplicabilityDimension("directionality", value=["BPT"], resolution_status="unknown")
    try:
        bad.validate()
        raise AssertionError("unknown-with-value must fail (absence != value)")
    except C.SchemaError:
        pass


def test_prompt_execution_record_outcomes():
    r = C.PromptExecutionRecord("pid", "unit_enrich", "1", "u", "ck", outcome="abstention")
    r.validate()
    try:
        C.PromptExecutionRecord("pid", "f", "1", "u", "ck", outcome="banana").validate()
        raise AssertionError("bad outcome must fail")
    except C.SchemaError:
        pass
