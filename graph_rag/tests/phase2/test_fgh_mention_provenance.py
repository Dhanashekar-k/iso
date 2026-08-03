"""Part A §2.1 — mention provenance is carried at the EVIDENCE-ITEM level.

THE DEFECT
----------
`fgh_pilot` harvested every canonicalisable surface from a validated response and
attributed it to the packet's UNIT, with `packet.primary_text()[:4000]` as its evidence.
For most families the unit and the text the model read are the same thing. For
`fsm_semantics` they are not: the primary evidence is a serialised state record with no
field or prose text, and every nameable surface came from a LINKED requirement body. So
the mention cited a record that provably does not contain it, the adjudication probe could
not be quote-grounded, and the call was declared unanswerable and skipped — at corpus
scale, real canonicalisations suppressed by packet construction while looking exactly like
model abstention.

The fix is the shape `relation_pipeline.locate_passage` / `RelationProposal.passage_id`
already uses one layer up: locate the evidence item that ACTUALLY contains the surface,
and cite that.

EVERY TEST HERE HAS A PAIRED NEGATIVE. A rule this repository learned twice: a check that
refuses everything passes every refusal test. So each "X is refused" has a sibling "the
legitimate X is accepted", and each "Y is located" has a sibling proving the locator can
return nothing.
"""
from __future__ import annotations

import pytest

from phase2 import semantics as CAN
from phase2.schemas import ZONE_CONTEXT, ZONE_LINKED, ZONE_PRIMARY


# ---------------------------------------------------------------------------
# Doubles — a packet shape, not a 13,753-node graph
# ---------------------------------------------------------------------------

class _Item:
    def __init__(self, item_id, text, kind=None):
        self.item_id, self.text, self.kind = item_id, text, kind


class _Packet:
    """The five sections `locate_surface` searches, and the metadata it reads."""

    def __init__(self, *, unit_id="state:DC:Authorization", metadata=None,
                 primary=(), linked=(), fsm=(), neighbours=(), derived=()):
        self.unit_id = unit_id
        self.metadata = dict(metadata or {})
        self.primary, self.linked = list(primary), list(linked)
        self.fsm, self.neighbours, self.derived = list(fsm), list(neighbours), list(derived)


#: The real shape of the defect: an FSM state record serialises topology and carries no
#: field, prose or complex-type text at all. No window over it could ever contain a
#: surface the model named, which is why the old attribution was unanswerable by
#: construction rather than by accident.
STATE_RECORD = (
    '{"state_id": "state:DC:Authorization", "state_label": "Authorization", '
    '"fsm_id": "dc_sequence", "mode": "DC", "incoming_transitions": [], '
    '"outgoing_transitions": [{"transition_id": "transition:DC:12"}], '
    '"authority": "fsm_derived_deterministic_and_fixed"}')

REQUIREMENT_BODY = (
    "V2G20-1360: The SECC shall verify the ContractCertificate chain before it sends "
    "the AuthorizationRes message to the EVCC.")


def _fsm_packet(**kw):
    return _Packet(
        unit_id="state:DC:Authorization",
        metadata={"unit_id": "state:DC:Authorization",
                  "state_id": "state:DC:Authorization",
                  "state_label": "Authorization", "fsm_id": "dc_sequence", "mode": "DC",
                  "stage_id": "stage:DC:7",
                  "incoming_transition_ids": [], "topology_is_authoritative": True,
                  "outgoing_transition_ids": ["transition:DC:12"]},
        primary=[_Item("state:DC:Authorization", STATE_RECORD, kind="fsm_state")],
        linked=[_Item("requirement:V2G20-1360", REQUIREMENT_BODY, kind="requirement")],
        **kw)


def _response(surface, quote=REQUIREMENT_BODY):
    return {"entity_mentions": [{"surface": surface, "kind": "message", "quote": quote}]}


def _one(packet, surface, **kw):
    got = CAN.extract_mentions(_response(surface), source_unit_id=packet.unit_id,
                               family="fsm_semantics", packet=packet, **kw)
    assert len(got) == 1, got
    return got[0]


# ===========================================================================
# 1. A mention from a linked requirement resolves to THAT requirement's evidence
# ===========================================================================

def test_a_mention_from_a_linked_requirement_cites_that_requirement():
    m = _one(_fsm_packet(), "ContractCertificate")
    prov = m["provenance"]
    assert prov["status"] == CAN.PROVENANCE_LOCATED
    assert prov["record_id"] == "requirement:V2G20-1360"
    assert prov["evidence_item_id"] == "requirement:V2G20-1360"
    assert prov["zone"] == ZONE_LINKED
    # ...and NOT to the state record, which is the whole point.
    assert prov["record_id"] != "state:DC:Authorization"
    assert m["source_unit_id"] == "state:DC:Authorization", (
        "the unit whose enrichment produced the mention is still recorded; the fix adds "
        "provenance, it does not relabel the call")


def test_paired_negative_a_mention_present_in_the_primary_record_cites_the_primary():
    """The locator must not simply prefer LINKED. Search order is authority order."""
    m = _one(_fsm_packet(), "state:DC:Authorization")
    assert m["provenance"]["zone"] == ZONE_PRIMARY
    assert m["provenance"]["record_id"] == "state:DC:Authorization"


def test_the_located_span_indexes_the_text_it_claims_to_index():
    m = _one(_fsm_packet(), "ContractCertificate")
    prov = m["provenance"]
    assert prov["match"] == "exact"
    assert REQUIREMENT_BODY[prov["span_start"]:prov["span_end"]] == "ContractCertificate"


def test_paired_negative_no_span_is_reported_when_no_exact_span_exists():
    """§2.1 asks for a span 'when available'. A whitespace-normalised match locates the
    surface but cannot index the original text, so it reports NO span rather than one
    that does not point at the surface."""
    pkt = _Packet(primary=[_Item("su:1", "the  Contract   Certificate chain")])
    m = _one(pkt, "Contract Certificate")
    assert m["provenance"]["status"] == CAN.PROVENANCE_LOCATED
    assert m["provenance"]["match"] == "whitespace_normalised_no_span"
    assert m["provenance"]["span_start"] is None
    assert m["provenance"]["span_end"] is None


# ===========================================================================
# 2. The mention surface occurs in the adjudication passage
# ===========================================================================

def test_the_surface_occurs_in_the_passage_the_probe_will_carry():
    m = _one(_fsm_packet(), "ContractCertificate")
    assert "ContractCertificate" in m["evidence_text"]
    assert m["mention_present_in_probe"] is True
    assert CAN.mention_is_probeable(m)[0] is True


def test_the_passage_is_windowed_over_the_located_item_not_the_primary_text():
    """The window helper existed with no caller anywhere in the tree; wiring it is part
    of this fix. The window must be taken over the LOCATED item — a window over the state
    record would contain neither the surface nor the quote."""
    long_body = ("filler " * 400) + REQUIREMENT_BODY + (" filler" * 400)
    pkt = _fsm_packet()
    pkt.linked = [_Item("requirement:V2G20-1360", long_body, kind="requirement")]

    def window(text, anchor, width=200):
        i = text.find(anchor)
        return text[max(0, i - width // 2):][:width] if i >= 0 else text[:width]

    m = _one(pkt, "ContractCertificate", window=window)
    assert len(m["evidence_text"]) <= 200
    assert "ContractCertificate" in m["evidence_text"], (
        "a blind prefix of a long body excludes the surface; the window must be centred "
        "on it")


def test_paired_negative_a_surface_and_quote_in_no_evidence_item_yield_no_passage():
    got = CAN.extract_mentions(
        {"entity_mentions": [{"surface": "SessionSetupReq", "kind": "message",
                              "quote": "no such sentence occurs in this packet"}]},
        source_unit_id="state:DC:Authorization", family="fsm_semantics",
        packet=_fsm_packet())
    m = got[0]
    assert m["provenance"]["status"] == CAN.PROVENANCE_UNLOCATED
    assert m["provenance"]["record_id"] is None
    assert m["evidence_text"] == ""
    assert m["mention_present_in_probe"] is False


def test_a_quote_located_mention_whose_surface_is_absent_is_located_but_not_probeable():
    """The two questions are different and both must be answered. Falling back to the
    quote finds WHICH record the model was reading, which is real provenance worth
    publishing. It does not make the probe answerable: an adjudicator asked "which entity
    is `SessionSetupReq`" cannot quote a passage that never says it."""
    m = _one(_fsm_packet(), "SessionSetupReq")   # quote defaults to the requirement body
    assert m["provenance"]["status"] == CAN.PROVENANCE_LOCATED
    assert m["provenance"]["located_via"] == "quote"
    assert m["provenance"]["record_id"] == "requirement:V2G20-1360"
    assert m["mention_present_in_probe"] is False
    assert "does not occur in the passage" in m["not_probeable_reason"]


# ===========================================================================
# 3. FSM state context is retained SEPARATELY
# ===========================================================================

def test_fsm_state_context_is_retained_outside_the_provenance_block():
    m = _one(_fsm_packet(), "ContractCertificate")
    ctx = m["fsm_state_context"]
    assert ctx["state_id"] == "state:DC:Authorization"
    assert ctx["fsm_id"] == "dc_sequence"
    assert ctx["mode"] == "DC"
    assert ctx["outgoing_transition_ids"] == ["transition:DC:12"]
    assert ctx["topology_is_authoritative"] is True
    # It is context, and it says so. Merging it into provenance is the defect.
    assert "is_not_evidence" in ctx
    assert "state_id" not in m["provenance"]
    assert m["provenance"]["record_id"] == "requirement:V2G20-1360"


def test_paired_negative_a_non_fsm_packet_carries_no_fsm_context():
    """`fsm_context_of` must be driven by what the packet has, not attached to every
    mention as an empty shell that later reads as 'no transitions'."""
    pkt = _Packet(unit_id="su:1", metadata={"unit_id": "su:1", "section_id": "section:8"},
                  primary=[_Item("su:1", "the AuthorizationReq message")])
    m = _one(pkt, "AuthorizationReq")
    assert "fsm_state_context" not in m
    assert CAN.fsm_context_of(pkt) == {}


# ===========================================================================
# 4. Missing provenance FAILS CLOSED
# ===========================================================================

def test_a_mention_with_no_provenance_block_is_not_probeable():
    ok, reason = CAN.mention_is_probeable({"surface": "X", "evidence_text": "X"})
    assert ok is False
    assert reason == "no_provenance_block"


def test_a_mention_located_only_in_context_is_not_probeable():
    """CONTEXT grounds nothing, ever (Package E §5.2). A surface that appears only in a
    neighbouring section or a derived summary is published — and never adjudicated."""
    pkt = _Packet(primary=[_Item("su:1", "no surfaces here")],
                  neighbours=[_Item("section:8.4", "about the ContractCertificate")])
    m = _one(pkt, "ContractCertificate")
    assert m["provenance"]["zone"] == ZONE_CONTEXT
    assert m["provenance"]["status"] == CAN.PROVENANCE_LOCATED
    assert m["mention_present_in_probe"] is False
    assert "never grounds a claim" in m["not_probeable_reason"]


def test_packet_is_a_required_argument_so_provenance_cannot_be_optional():
    """An optional packet is an optional provenance block, and an optional provenance
    block is one caller away from the defect this module closes."""
    with pytest.raises(TypeError):
        CAN.extract_mentions(_response("X"), source_unit_id="u", family="f")


def test_paired_negative_a_well_formed_mention_is_probeable():
    ok, reason = CAN.mention_is_probeable(_one(_fsm_packet(), "ContractCertificate"))
    assert ok is True and reason == ""


# ===========================================================================
# 5. No unsupported mention is PROMOTED
# ===========================================================================

def _unprobeable_ambiguous():
    pkt = _Packet(primary=[_Item("su:1", "no surfaces here")],
                  neighbours=[_Item("section:8.4", "about the ResponseCode")])
    m = _one(pkt, "ResponseCode")
    return {**m, "status": "scoped_ambiguous",
            "candidate_ids": ["field:A.ResponseCode", "field:B.ResponseCode"],
            "scope_key": "global",
            "field_path": "relation_proposals[0].source_surface"}


def test_an_unprobeable_mention_never_reaches_the_adjudication_queue():
    assert CAN.adjudication_queue([_unprobeable_ambiguous()]) == []


def test_an_unprobeable_mention_is_reported_not_silently_dropped():
    rows = CAN.unprobeable_mentions([_unprobeable_ambiguous()])
    assert len(rows) == 1
    assert rows[0]["disposition"] == "skipped_mention_not_probe_groundable"
    assert rows[0]["provenance_zone"] == ZONE_CONTEXT
    assert rows[0]["candidate_ids"] == ["field:A.ResponseCode", "field:B.ResponseCode"]


def test_an_adjudication_decision_on_an_unprobeable_mention_is_refused():
    """The queue drops these, but the gate must hold when the queue is bypassed — a
    replayed response, a hand-written fixture, a future caller. `adjudicated` is a
    RESOLVED status and it is the one place a model decision changes published identity."""
    out = CAN.apply_adjudication(
        _unprobeable_ambiguous(),
        {"decision": "select", "selected_ids": ["field:A.ResponseCode"]})
    assert out["status"] != "adjudicated"
    assert out["adjudication_status"] == "refused"
    assert "not probe-groundable" in out["adjudication_refusal_reason"]


def test_paired_negative_the_same_decision_on_a_probeable_mention_is_applied():
    """Without this, a gate that refused every adjudication would pass the test above."""
    pkt = _fsm_packet()
    m = {**_one(pkt, "ContractCertificate"), "status": "scoped_ambiguous",
         "candidate_ids": ["complex_type:ContractCertificate", "field:X.ContractCertificate"],
         "scope_key": "global",
         "field_path": "relation_proposals[0].source_surface"}
    assert CAN.adjudication_queue([m])[0]["mention_id"] == m["mention_id"]
    out = CAN.apply_adjudication(
        m, {"decision": "select", "selected_ids": ["complex_type:ContractCertificate"]})
    assert out["status"] == "adjudicated"
    assert out["candidate_ids"] == ["complex_type:ContractCertificate"]


# ===========================================================================
# The locator itself
# ===========================================================================

def test_locate_surface_returns_none_when_the_surface_is_in_no_item():
    assert CAN.locate_surface(_fsm_packet(), "SessionSetupReq") is None


def test_locate_surface_falls_back_to_the_quote_and_says_so():
    pkt = _Packet(linked=[_Item("requirement:V2G20-1360", REQUIREMENT_BODY)])
    loc = CAN.locate_surface(pkt, "the SECC's certificate check", quote="shall verify the")
    assert loc is not None
    assert loc["located_via"] == "quote"
    assert loc["zone"] == ZONE_LINKED


def test_the_search_order_is_the_authority_order():
    """A surface in both a linked body and a neighbour is attributed to the linked body."""
    pkt = _Packet(primary=[_Item("su:1", "nothing")],
                  linked=[_Item("requirement:R1", "the AuthorizationReq message")],
                  neighbours=[_Item("section:8", "the AuthorizationReq message")])
    assert CAN.locate_surface(pkt, "AuthorizationReq")["zone"] == ZONE_LINKED


def test_an_empty_evidence_item_is_skipped_rather_than_matched():
    """`"" in text` is True for every text. An empty state record must not swallow every
    surface — that would turn the defect into a silent false positive."""
    pkt = _Packet(primary=[_Item("state:X", "")],
                  linked=[_Item("requirement:R1", "the AuthorizationReq message")])
    assert CAN.locate_surface(pkt, "AuthorizationReq")["record_id"] == "requirement:R1"


# ===========================================================================
# Part A §2.2 — the reconciliation groups a dispatch path actually consumes
# ===========================================================================

from phase2 import semantics as REC   # noqa: E402


def _ambiguity(surface, candidates):
    return {"surface": surface, "candidate_ids": list(candidates),
            "ambiguity_reason": "two scoped candidates"}


def test_identical_reconciliation_groups_are_one_question_not_many():
    """Found the moment wave 3 became reachable: 67 group records over 27 distinct
    questions, `EVCC` alone producing 15 identical groups. Dispatching them spends N calls
    to get N answers to one question — the cost `adjudication_queue` dedupes away one
    layer up, missing here only because nothing ever dispatched."""
    ambiguities = [_ambiguity("EVCC", ["abbreviation:EVCC", "actor:EVCC"])] * 15
    groups = REC.build_reconciliation_groups(canonical_ambiguities=ambiguities)
    assert len(groups) == 1
    assert groups[0]["occurrences"] == 15
    assert groups[0]["item_count"] == 2


def test_paired_negative_different_questions_stay_separate():
    """Without this, a deduplicator that collapsed everything to one group would pass."""
    groups = REC.build_reconciliation_groups(canonical_ambiguities=[
        _ambiguity("EVCC", ["abbreviation:EVCC", "actor:EVCC"]),
        _ambiguity("SECC", ["abbreviation:SECC", "actor:SECC"]),
        _ambiguity("EVCC", ["abbreviation:EVCC", "definition:3.24"]),
    ])
    assert len(groups) == 3
    assert all(g["occurrences"] == 1 for g in groups)


# ===========================================================================
# The registry's entry ORDER is part of the published artifact set
# ===========================================================================

def test_registry_entry_order_does_not_depend_on_the_hash_seed():
    """`for surface in {name, local}` iterated a SET of two strings, so the registry's
    entry order followed PYTHONHASHSEED. The same 6,728 entries published from two
    machines gave byte-identical sorted content and two different `fgh_artifact_set_digest`
    values — an "immutable, versioned" publication whose identity meant nothing across
    environments.

    Asserted as a PROPERTY of the source, not by running two interpreters: no module
    reachable from the registry builder may iterate a set or dict literal/comprehension
    directly in a `for` statement. `sorted(...)` around it is fine; that is the fix.
    """
    import ast
    import pathlib

    src = pathlib.Path(CAN.__file__).read_text()
    offenders = []
    for node in ast.walk(ast.parse(src)):
        if not isinstance(node, ast.For):
            continue
        it = node.iter
        if isinstance(it, (ast.Set, ast.SetComp, ast.Dict, ast.DictComp)):
            offenders.append((node.lineno, type(it).__name__))
        # `for x in some_set` where the name is built by `set(...)` is not detectable
        # statically; the literal forms are, and the literal form is what bit.
    assert not offenders, (
        f"set/dict literal iterated directly in a for statement at {offenders}. Its order "
        f"depends on the hash seed and leaks into the published artifact set; wrap it in "
        f"sorted() or build an explicit ordered list")


def test_paired_negative_the_hash_seed_check_can_fail():
    """A check that cannot fail is not a check — this repository has shipped one before
    (`stage_coverage_gaps_declared` was literally `ok=True`)."""
    import ast

    bad = ast.parse("for surface in {name, local}:\n    pass\n")
    found = [type(n.iter).__name__ for n in ast.walk(bad) if isinstance(n, ast.For)
             and isinstance(n.iter, (ast.Set, ast.SetComp, ast.Dict, ast.DictComp))]
    assert found == ["Set"], "the AST probe no longer recognises the defect it guards"
