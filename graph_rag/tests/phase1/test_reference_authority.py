"""P1-REF-AUTH-* — an unresolved reference placeholder may never masquerade as a
source-derived entity.

Acceptance-review requirement A2. Pass 1 closed the graph by emitting a placeholder
node **at the cited id** (`figure:73`), which meant a source-existence assertion on
`figure:73` would have succeeded. These tests pin the corrected contract: the genuine
id stays absent, the citation points at `unresolved:<id>`, and the placeholder carries
explicit non-authority properties.
"""
from __future__ import annotations

import pytest

from phase1 import pipeline as MP
from tests.phase1.conftest import gate, compute_gates
from tests.phase1.fixtures import mini_spec as MS

REQUIRED_NON_AUTHORITY_PROPS = {
    "authority_status": "unresolved",
    "traversable": False,
    "citable": False,
    "is_source_derived": False,
}
REQUIRED_KEYS = ("node_type", "semantic_type", "expected_target_id", "target_namespace",
                 "resolution_status", "reason", "source_occurrence_ids",
                 "classification_evidence", "reference_count")


def _placeholders(build):
    return {n["node_id"]: n for n in build["nodes"]
            if n["node_type"] == "unresolved_reference"}


# ---------------------------------------------------------------------------
# P1-REF-AUTH-001 — the genuine id stays absent
# ---------------------------------------------------------------------------
@pytest.mark.phase1_regression
def test_placeholder_does_not_occupy_the_cited_id(mini_build):
    b = mini_build(MS.spec(MS.clause("8.1", "Refs"),
                           "The behaviour is illustrated in Figure 73."))
    assert "figure:73" not in b["nodes_by_id"], \
        "a placeholder must not occupy the id a genuine figure node would use"
    assert "unresolved:figure:73" in b["nodes_by_id"]


@pytest.mark.phase1_regression
def test_placeholder_cannot_satisfy_a_source_existence_assertion(mini_build):
    """The exact failure mode this test exists for: `figure:73 in nodes` must be False."""
    b = mini_build(MS.spec(MS.clause("8.1", "Refs"), "See Figure 73 for details."))
    genuine_figures = {f["figure_id"] for f in b["figures"]}
    assert "figure:73" not in genuine_figures
    assert "figure:73" not in b["nodes_by_id"]
    node_types = {n["node_type"] for n in b["nodes"] if n["node_id"].startswith("figure:")}
    assert "unresolved_reference" not in node_types


@pytest.mark.phase1_regression
def test_citation_edge_points_at_the_placeholder_and_graph_stays_closed(mini_build):
    b = mini_build(MS.spec(MS.clause("8.1", "Refs"), "See Figure 73 for details."))
    targets = {e["target"] for e in b["edges"] if e["relation"] == "references_figure"}
    assert "unresolved:figure:73" in targets and "figure:73" not in targets
    ids = set(b["nodes_by_id"])
    assert all(e["source"] in ids and e["target"] in ids for e in b["edges"])
    assert gate(b, "no_dangling_edge_endpoints")["passed"]


# ---------------------------------------------------------------------------
# P1-REF-AUTH-002 — explicit non-authority properties
# ---------------------------------------------------------------------------
@pytest.mark.phase1_regression
def test_placeholder_carries_explicit_non_authority_properties(mini_build):
    b = mini_build(MS.spec(MS.clause("8.1", "Refs"), "See Figure 73 for details."))
    p = _placeholders(b)["unresolved:figure:73"]
    for key, expected in REQUIRED_NON_AUTHORITY_PROPS.items():
        assert p[key] == expected, (key, p[key])
    for key in REQUIRED_KEYS:
        assert key in p and p[key] not in (None, ""), key
    assert p["expected_target_id"] == "figure:73"
    assert p["target_namespace"] == "figure"
    assert p["resolution_status"] in (MP.RESOLUTION_UNRESOLVED, MP.RESOLUTION_WAIVED,
                                      MP.RESOLUTION_INVALID)
    assert p["source_occurrence_ids"]


# ---------------------------------------------------------------------------
# P1-REF-AUTH-003 — classification of unresolved targets
# ---------------------------------------------------------------------------
@pytest.mark.phase1_regression
def test_external_standard_clause_citation_gets_no_internal_placeholder(mini_build):
    """CORRECTED EXPECTATION (Pass 2 / C). This test used to require an
    `unresolved:section:16` placeholder classified `invalid`.

    Why the old expectation was wrong: routing an EXTERNAL-standard clause citation
    through the internal-placeholder mechanism conflates two different facts --
    "this document's clause X is missing" and "the citation is to another document".
    The conflation is not cosmetic: Pass 2's wider cue set also finds
    "ISO 15118-2, Clause 3", whose target `section:3` DOES exist here, so the same
    code path resolved an outbound citation to this document's Clause 3 -- a silent
    false positive that existed before Pass 2 and was invisible.

    Corrected contract: an external-standard section reference is its own category.
    It gets no `references_clause` edge and no internal placeholder; it stays fully
    queryable in `clause_reference_index.json` and in the reference index with
    `resolution_status = external_or_out_of_scope` plus the designator that
    classified it."""
    b = mini_build(MS.spec(
        MS.clause("7.9", "Keys"),
        'The "Name" is calculated as defined in ISO/IEC 11889-1:2015, Clause 16.'))
    assert "unresolved:section:16" not in _placeholders(b)
    assert "section:16" not in {n["node_id"] for n in b["nodes"]}
    occ = [o for o in b["clause_reference_index"] if o["target_clause"] == "16"]
    assert occ, b["clause_reference_index"]
    assert {o["reference_class"] for o in occ} == {"external_standard"}
    assert all(o["external_standard_context"] == "ISO/IEC" for o in occ)
    assert [e for e in b["edges"] if e["relation"] == "references_clause"] == []
    rec = [r for r in b["reference_index"]
           if r.get("reference_class") == "external_standard"]
    assert rec and all(r["resolution_status"] == "external_or_out_of_scope" for r in rec)


@pytest.mark.phase1_regression
def test_an_external_citation_never_resolves_to_a_like_numbered_internal_clause(mini_build):
    """The false positive the corrected classification exists to kill."""
    b = mini_build(MS.spec(
        MS.clause("3", "Terms and definitions"),
        MS.clause("8.1", "X"),
        "The requirement is handed over as defined in ISO 15118-2, Clause 3."))
    assert "section:3" in {n["node_id"] for n in b["nodes"]}      # ours exists
    assert [e for e in b["edges"]
            if e["relation"] == "references_clause" and e["target"] == "section:3"] == []


def test_annex_letter_outside_the_document_is_invalid(mini_build):
    b = mini_build(MS.spec(MS.clause("8.1", "X"), "NOTE See Annex O for the tolerances."))
    p = _placeholders(b)["unresolved:section:Annex O"]
    assert p["resolution_status"] == MP.RESOLUTION_INVALID
    assert "annex" in p["reason"].lower()


def test_absent_in_namespace_target_is_unresolved_not_invalid(mini_build):
    b = mini_build(MS.spec(MS.clause("8.1", "X"), "The sequence is shown in Figure 73."))
    p = _placeholders(b)["unresolved:figure:73"]
    assert p["resolution_status"] == MP.RESOLUTION_UNRESOLVED
    assert not p["external_standard_context"]


def test_resolved_reference_produces_no_placeholder(mini_build):
    b = mini_build(MS.spec(MS.clause("8.1", "X"),
                           MS.caption(7, "Supported named groups"),
                           MS.table_html([["Named group", "Standard"], ["secp521r1", "RFC 8446"]]),
                           "The values are listed in Table 7."))
    assert "unresolved:table:7" not in b["nodes_by_id"]
    assert "table:7" in b["nodes_by_id"]
    assert b["nodes_by_id"]["table:7"]["node_type"] == "table"


# ---------------------------------------------------------------------------
# P1-REF-AUTH-004 — the validation report separates the five populations
# ---------------------------------------------------------------------------
REPORT_SECTIONS = ("dangling_internal_endpoints", "resolved_reference_targets",
                   "unresolved_reference_placeholders", "waived_source_absences",
                   "invalid_reference_candidates")


@pytest.mark.phase1_regression
def test_validation_report_separates_reference_populations(mini_build):
    b = mini_build(MS.spec(
        MS.clause("8.1", "X"),
        MS.caption(7, "Supported named groups"),
        MS.table_html([["Named group", "Standard"], ["secp521r1", "RFC 8446"]]),
        "See Table 7, Figure 73, and ISO/IEC 11889-1:2015, Clause 16."))
    v = b["validation"]
    for key in REPORT_SECTIONS:
        assert key in v, key
    assert v["dangling_internal_endpoint_count"] == 0
    assert "table:7" in v["resolved_reference_targets"]
    assert [p["expected_target_id"] for p in v["unresolved_reference_placeholders"]] == ["figure:73"]
    # CORRECTED EXPECTATION (Pass 2 / C): an external-standard clause citation is no
    # longer an internal `invalid` placeholder -- see
    # test_external_standard_clause_citation_gets_no_internal_placeholder.
    assert [p["expected_target_id"] for p in v["invalid_reference_candidates"]] == []
    assert v["clause_reference_external_targets"] == ["16"]
    assert v["waived_source_absences"] == []
    # nothing hides: every placeholder appears in exactly one population
    populations = (v["unresolved_reference_placeholders"] + v["waived_source_absences"]
                   + v["invalid_reference_candidates"])
    ids = [p["node_id"] for p in populations]
    assert sorted(ids) == sorted(set(ids)) == sorted(_placeholders(b))


# ---------------------------------------------------------------------------
# P1-GATE-AUTH-* — gate failure paths
# ---------------------------------------------------------------------------
def _good_placeholder(**over):
    p = {"node_id": "unresolved:figure:73", "expected_target_id": "figure:73",
         "target_namespace": "figure", "authority_status": "unresolved",
         "resolution_status": MP.RESOLUTION_UNRESOLVED, "is_source_derived": False,
         "traversable": False, "citable": False, "reason": "absent from source",
         "source_occurrence_ids": ["block:1"]}
    p.update(over)
    return p


@pytest.mark.phase1_gate
def test_shadowing_gate_passes_when_the_genuine_id_is_absent():
    g = compute_gates(placeholders=[_good_placeholder()], node_ids={"block:1"})
    assert g["no_placeholder_shadows_source_namespace"]["passed"] is True
    assert g["no_placeholder_shadows_source_namespace"]["critical"] is True


@pytest.mark.phase1_gate
def test_shadowing_gate_fails_when_a_placeholder_occupies_a_genuine_id():
    g = compute_gates(placeholders=[_good_placeholder()],
                      node_ids={"block:1", "figure:73"})
    gg = g["no_placeholder_shadows_source_namespace"]
    assert gg["passed"] is False and gg["critical"] is True
    assert gg["detail"]["sample"][0]["expected_target_id"] == "figure:73"


@pytest.mark.phase1_gate
@pytest.mark.parametrize("broken", [
    {"authority_status": "authoritative"},
    {"traversable": True},
    {"citable": True},
    {"is_source_derived": True},
    {"resolution_status": "resolved"},
    {"expected_target_id": ""},
    {"target_namespace": ""},
    {"reason": ""},
    {"source_occurrence_ids": []},
])
def test_non_authority_gate_fails_on_each_missing_property(broken):
    g = compute_gates(placeholders=[_good_placeholder(**broken)], node_ids=set())
    gg = g["placeholders_are_non_authoritative"]
    assert gg["passed"] is False and gg["critical"] is True
    assert gg["detail"]["count"] == 1


@pytest.mark.phase1_gate
def test_non_authority_gate_passes_on_a_correct_placeholder():
    g = compute_gates(placeholders=[_good_placeholder()], node_ids=set())
    assert g["placeholders_are_non_authoritative"]["passed"] is True


# ---------------------------------------------------------------------------
# corpus
# ---------------------------------------------------------------------------
@pytest.mark.phase1_corpus
def test_corpus_table132_is_a_genuine_node_not_a_placeholder(corpus_build):
    n = corpus_build["nodes_by_id"].get("table:132")
    assert n is not None and n["node_type"] == "table"
    assert "unresolved:table:132" not in corpus_build["nodes_by_id"]
    assert n["caption"] and "Scheduled_SMDTControlMode" in n["caption"]


@pytest.mark.phase1_corpus
def test_corpus_no_placeholder_shadows_a_genuine_id(corpus_build):
    for n in corpus_build["nodes"]:
        if n["node_type"] == "unresolved_reference":
            assert n["expected_target_id"] not in corpus_build["nodes_by_id"], n["node_id"]
    assert gate(corpus_build, "no_placeholder_shadows_source_namespace")["passed"]
    assert gate(corpus_build, "placeholders_are_non_authoritative")["passed"]


@pytest.mark.phase1_corpus
def test_corpus_reference_populations_are_classified(corpus_build):
    v = corpus_build["validation"]
    unresolved = {p["expected_target_id"] for p in v["unresolved_reference_placeholders"]}
    invalid = {p["expected_target_id"] for p in v["invalid_reference_candidates"]}
    # CORRECTED EXPECTATION (Pass 2 / C+F5). Two changes, both consequences of
    # recovering clause cross-references that Pass 1 could not see:
    #  * `unresolved` gains the three genuinely absent internal clause targets the
    #    new cue set found (8.3.4.2.3, 8.5.2.5, 8.8, 8.8.2 -- all cited by "(see X)"
    #    and all outside this document's clause 8, which ends at 8.6);
    #  * `invalid` loses section:16 and section:6.2.2.2, which are external-standard
    #    section references and are now classified as such instead of being modelled
    #    as missing internal clauses. Annex O stays: it comes from references_annex,
    #    which this pass does not change.
    assert unresolved == {"figure:73", "figure:215", "section:8.3.4.2.3",
                          "section:8.5.2.5", "section:8.8", "section:8.8.2"}, unresolved
    assert invalid == {"section:Annex O"}, invalid
    assert set(corpus_build["validation"]["clause_reference_external_targets"]) == {
        "16", "2", "3", "5.2.1.2", "5.2.2", "6.2.2.2"}
    assert v["waived_source_absences"] == []
    assert v["dangling_internal_endpoint_count"] == 0
    for p in v["invalid_reference_candidates"]:
        assert p["classification_evidence"], p["node_id"]
