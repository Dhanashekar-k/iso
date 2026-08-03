"""The `mode` / `transfer_family` authority split (2026-07-31).

WHAT WAS WRONG
--------------
Package C removed an unsourced inference (``ACDP -> DC``) and replaced it with a
different unsourced claim: that an FSM mode token *is* an energy-transfer family. Pass 1
published ``transfer_family = ["ACDP"]`` for 286 records while two files already in this
repository said that value was not admissible —
``p2core.contracts.APPLICABILITY_DIMENSION_DOMAIN`` lists ACDP under ``connection``, and
the Pass-2 prompt contract has always enumerated ``transfer_family`` as AC/DC/WPT.

Nothing failed, because the two vocabularies were independent copies and no gate
compared a published value against the dimension that was supposed to admit it.

WHAT THE CONTRACT IS NOW
------------------------
    mode             deterministic, OPEN domain, derived from message_sequence_diagram/,
                     authoritative for "which FSM mode is this record in"
    transfer_family  DECLARED domain (AC/DC/WPT), projected from the RESOLVED `mode` and
                     narrowed to that domain; a token the domain does not admit is
                     REFUSED with a reason, never translated and never silently dropped

These tests pin the distinction in both directions: the domain must refuse, and the
projection must never be able to publish a family the record's own strongest evidence
did not support.
"""
from __future__ import annotations

import pytest

from phase2 import structural as A
from phase2 import contracts as C
from tests.phase2.conftest import corpus


# ---------------------------------------------------------------------------
# The declared domain
# ---------------------------------------------------------------------------

def test_acdp_is_declared_a_connection_variant_not_a_transfer_family():
    """The two dimensions disagree about ACDP on purpose, and that is the whole point."""
    assert "ACDP" not in (C.APPLICABILITY_DIMENSION_DOMAIN["transfer_family"] or ())
    assert "ACDP" in (C.APPLICABILITY_DIMENSION_DOMAIN["connection"] or ())


def test_the_domain_check_can_actually_fail():
    """A guard whose detector cannot fire is the vacuous-gate bug in test form."""
    with pytest.raises(Exception) as e:
        C.ApplicabilityDimension(dimension="transfer_family", value=["ACDP"],
                                 resolution_status="explicit",
                                 effective_value=["ACDP"]).validate()
    assert "ACDP" in str(e.value) and "declared domain" in str(e.value)


def test_the_domain_check_looks_at_both_value_and_effective_value():
    with pytest.raises(Exception):
        C.ApplicabilityDimension(dimension="transfer_family", value=["ACDP"],
                                 resolution_status="conflict",
                                 effective_value=[]).validate()


def test_an_admissible_value_passes():
    d = C.ApplicabilityDimension(dimension="transfer_family", value=["DC"],
                                 resolution_status="explicit",
                                 effective_value=["DC"]).validate()
    assert d.effective_value == ["DC"]


def test_an_open_domain_refuses_nothing():
    """`mode`'s value set belongs to the FSM input, so the contract may not close it.

    Closing it here would reintroduce exactly the hardcoded vocabulary Package C removed,
    one layer up.
    """
    assert C.dimension_domain("mode") is None
    d = C.ApplicabilityDimension(dimension="mode", value=["ACDP"],
                                 resolution_status="explicit",
                                 effective_value=["ACDP"]).validate()
    assert d.effective_value == ["ACDP"]


def test_the_prompt_vocabulary_is_derived_from_the_one_domain_table():
    """Two copies of a vocabulary are two chances to disagree; there is now one."""
    from phase2.schemas import APPLICABILITY_DIMENSION_VALUES as V
    for dim, values in V.items():
        assert tuple(values) == C.APPLICABILITY_DIMENSION_DOMAIN[dim], dim
    # `mode` has no enumerable value list, so it is not offered to the model as a choice.
    assert "mode" not in V


# ---------------------------------------------------------------------------
# The projection
# ---------------------------------------------------------------------------

def _mode(status, value, *, reason=None, candidates=()):
    return C.ApplicabilityDimension(
        dimension="mode", value=list(value), resolution_status=status,
        effective_value=(list(value) if status not in
                         (C.APPLICABILITY_VALUELESS + ("conflict",)) else []),
        resolution_reason=reason, candidates=list(candidates)).validate()


def test_an_admitted_mode_projects_through_unchanged():
    tf = A.project_transfer_family(_mode("explicit", ["DC"]))
    assert (tf.resolution_status, tf.effective_value) == ("explicit", ["DC"])


def test_a_mixed_mode_is_narrowed_and_says_what_it_dropped():
    tf = A.project_transfer_family(_mode("effective", ["AC", "ACDP", "DC"]))
    assert tf.effective_value == ["AC", "DC"]
    assert tf.resolution_status == "effective"
    assert "ACDP" in (tf.resolution_reason or "")


def test_a_mode_only_token_is_refused_with_a_reason_not_dropped():
    tf = A.project_transfer_family(_mode("explicit", ["ACDP"]))
    assert tf.resolution_status == "not_computed"
    assert tf.effective_value == [] and tf.value == []
    assert "ACDP" in (tf.resolution_reason or "")
    assert "not an energy-transfer family" in (tf.resolution_reason or "") or \
           "is not an" in (tf.resolution_reason or "")


def test_a_mode_conflict_does_not_resolve_into_a_transfer_family():
    """`table:210` / `table:211`: the structural sources disagree ACDP vs DC.

    Removing ACDP leaves a set that agrees with itself, which is NOT a resolution of the
    conflict — it is the conflict with a token taken out. The negative state has to stay
    reachable, or the goldset exemplar for CONFLICT quietly stops existing.
    """
    tf = A.project_transfer_family(_mode("conflict", ["ACDP", "DC"]))
    assert tf.resolution_status == "conflict"
    assert tf.effective_value == []
    assert tf.value == ["DC"]          # kept visible, never published


@pytest.mark.parametrize("status", ["unknown", "not_computed"])
def test_a_valueless_mode_projects_a_valueless_family(status):
    tf = A.project_transfer_family(_mode(status, []))
    assert tf.resolution_status == status
    assert not tf.value and not tf.effective_value


def test_the_projection_can_never_widen_beyond_the_resolved_mode():
    """The regression that made filtering the RAW candidates the wrong design.

    ``V2G20-4022/4023/4024`` carry ACDP in their own identifier — their strongest
    evidence. Filtering ACDP out of that candidate and re-arbitrating let a weaker
    *ancestor-title* candidate win, and Pass 1 published
    ``transfer_family = [AC, DC] inherited`` for three requirements whose own source says
    ACDP. Projecting from the RESOLVED dimension makes that unreachable.
    """
    identifier_wins = _mode(
        "explicit", ["ACDP"],
        candidates=[{"value": ["ACDP"], "source": "local_text"},
                    {"value": ["AC", "DC"], "source": "ancestor_title"}])
    tf = A.project_transfer_family(identifier_wins)
    assert tf.resolution_status == "not_computed"
    assert tf.effective_value == []
    assert "AC" not in tf.effective_value and "DC" not in tf.effective_value


def test_build_candidates_puts_the_mode_token_on_the_mode_dimension():
    from phase2.contracts import SourceVocabulary
    vocab = SourceVocabulary(mode_tokens=("AC", "ACDP", "DC", "WPT"),
                             legend={"EVCC": "EVCC"})
    cands = A.build_candidates(vocabulary=vocab, unit_id="x", fsm_modes=["ACDP"])
    assert [c["value"] for c in cands["mode"]] == [["ACDP"]]
    # `transfer_family` never carries candidates of its own; it is derived.
    assert cands["transfer_family"] == []


def test_flat_facets_projects_modes_from_mode_not_from_transfer_family():
    """`modes` is the flat field Phase 3/4 read, and it always MEANT the FSM mode."""
    dims = A.resolve_all({"mode": [{"value": ["ACDP"], "source": "fsm", "evidence": []}]})
    flat = A.flat_facets(dims)
    assert flat["modes"] == ["ACDP"]
    assert flat["transfer_family"] == []
    assert flat["transfer_family_status"] == "not_computed"
    # `fsm` is a mid-precedence source, so a lone FSM candidate resolves `effective`.
    assert flat["mode_status"] == "effective"
    # An ACDP record is structurally placed, so its scope is not "we know nothing" —
    # which is what it collapsed to while scope was read off `transfer_family`.
    assert flat["applicability_scope"] == "EFFECTIVE"


# ---------------------------------------------------------------------------
# The real graph
# ---------------------------------------------------------------------------

@corpus
def test_corpus_publishes_no_acdp_transfer_family(pass1):
    offenders = [n.node_id for n in pass1.store.nodes.values()
                 for d in n.applicability
                 if d.dimension == "transfer_family"
                 and "ACDP" in set(d.value) | set(d.effective_value)]
    assert offenders == []


@corpus
def test_corpus_mode_carries_exactly_what_transfer_family_used_to(pass1):
    """Nothing was lost by the split — the FSM fact moved, it did not shrink.

    The numbers below are the CURRENT (post-Package-D) graph. On the pre-D graph the
    same assertion read AC 521 · ACDP 287 · DC 581 · WPT 525 over statuses
    conflict 2 · effective 49 · explicit 1719 · inherited 87 · unknown 3604 — and those
    were byte-for-byte the pre-split ``transfer_family`` numbers, which is how the split
    was shown to move the fact rather than shrink it. Package D then replaced 2,155
    character-budget text units with 1,033 canonical source units, so the node population
    the dimension is counted over is smaller; the mode/transfer_family RELATIONSHIP is
    what this test pins, and it is unchanged.
    """
    from collections import Counter
    values, statuses = Counter(), Counter()
    for n in pass1.store.nodes.values():
        for d in n.applicability:
            if d.dimension != "mode":
                continue
            statuses[d.resolution_status] += 1
            values.update(d.effective_value)
    assert dict(values) == {"AC": 418, "ACDP": 230, "DC": 453, "WPT": 412}
    assert dict(statuses) == {"conflict": 2, "effective": 49, "explicit": 1356,
                              "inherited": 73, "unknown": 2859}


@corpus
def test_corpus_refuses_the_acdp_family_with_a_reason_rather_than_shrugging(pass1):
    refused = [d for n in pass1.store.nodes.values() for d in n.applicability
               if d.dimension == "transfer_family"
               and d.resolution_status == "not_computed"
               and d.candidates]
    assert len(refused) == 229
    assert all(d.resolution_reason for d in refused)
    # the refused record still carries the mode evidence Pass 2 needs
    assert all(any(c.get("value") for c in d.candidates) for d in refused)


@corpus
def test_corpus_transfer_family_equals_mode_minus_the_inadmissible_token(pass1):
    from collections import Counter
    values = Counter()
    for n in pass1.store.nodes.values():
        for d in n.applicability:
            if d.dimension == "transfer_family":
                values.update(d.effective_value)
    assert dict(values) == {"AC": 418, "DC": 453, "WPT": 412}
