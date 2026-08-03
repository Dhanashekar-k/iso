"""Package D — the canonical source-unit layer.

`test_prose_repair.py` covers the two RULES (the OCR merge and the run grouping) over
hand-built blocks and pins their corpus measurements. This file covers the LAYER: the
partition of blocks into carriers, identity, provenance, splitting, and the gates.

Every gate assertion here has a paired negative test. A gate that cannot fail is the
defect this project deleted `stage_coverage_gaps_declared` for, and re-introducing one in
Package D while writing a report that counts it would be worse than not having it.
"""
from __future__ import annotations

import json

import pytest

from phase1 import pipeline as MP
from phase1 import validation as _V
from phase1 import source_units as P
from phase1 import source_units as SU


pytestmark = pytest.mark.phase1_contract


# ---------------------------------------------------------------------------
# The partition: one role per unit, no overlap with a typed record
# ---------------------------------------------------------------------------

def _blocks(*rows):
    out = []
    for i, (role, text, section, label) in enumerate(rows, start=1):
        out.append({"block_id": f"block:{i:05d}", "discourse_role": role,
                    "block_label": label, "text": text, "section_id": section,
                    "line_no": i, "source_block_id": i,
                    "is_semantic_evidence": role != "boilerplate"})
    return out


def _roles(blocks, req=(), defsec=()):
    return SU.classify_roles(blocks, requirement_block_ids=req,
                             definition_section_ids=defsec)


def test_the_carrier_partition_is_total_and_disjoint():
    """Every role is either a source unit or has ONE named typed carrier — never both,
    never neither. A role that fell through would be silently unretrievable."""
    all_roles = {getattr(P.Role, n) for n in dir(P.Role) if not n.startswith("_")}
    carriers = set(SU.CARRIER_ROLES)
    external = set(SU.EXTERNAL_CARRIER)
    assert carriers & external == set()
    assert carriers | external == all_roles


def test_a_requirement_body_is_never_published_as_a_source_unit():
    blocks = _blocks(("normative", "The SECC shall do a thing.", "section:5", "text"),
                     ("normative", "Ordinary prose follows.", "section:5", "text"))
    roles = _roles(blocks, req=["block:00001"])
    res = SU.build_source_units(blocks, roles=roles)
    published = {b for u in res["units"] for b in u["block_ids"]}
    assert "block:00001" not in published
    assert res["dispositions"]["block:00001"] == {
        "disposition": "external_carrier", "role": "requirement_body",
        "carrier": "normative_unit"}
    assert "block:00002" in published


def test_a_note_interrupts_a_prose_run_instead_of_joining_it():
    blocks = _blocks(("normative", "First paragraph.", "section:5", "text"),
                     ("note", "NOTE This is informative.", "section:5", "text"),
                     ("normative", "Second paragraph.", "section:5", "text"))
    res = SU.build_source_units(blocks, roles=_roles(blocks))
    roles_published = [u["discourse_role"] for u in res["units"]]
    assert roles_published == ["ordinary_prose", "note", "ordinary_prose"]
    assert all(len(u["block_ids"]) == 1 for u in res["units"])


def test_boilerplate_is_skipped_not_flushed():
    blocks = _blocks(("normative", "A sentence.", "section:5", "text"),
                     ("boilerplate", "(C) ISO 2022", "section:5", "text"),
                     ("normative", "Another sentence.", "section:5", "text"))
    res = SU.build_source_units(blocks, roles=_roles(blocks))
    prose = [u for u in res["units"] if u["discourse_role"] == "ordinary_prose"]
    assert len(prose) == 1
    assert prose[0]["block_ids"] == ["block:00001", "block:00003"]
    assert "ISO 2022" not in prose[0]["text"]


def test_a_unit_never_crosses_a_section():
    blocks = _blocks(("normative", "In five.", "section:5", "text"),
                     ("normative", "In six.", "section:6", "text"))
    res = SU.build_source_units(blocks, roles=_roles(blocks))
    assert len(res["units"]) == 2
    assert [u["section_id"] for u in res["units"]] == ["section:5", "section:6"]


# ---------------------------------------------------------------------------
# Identity (§4.3)
# ---------------------------------------------------------------------------

def test_the_id_is_content_derived_not_encounter_order():
    a = SU.mint_unit_id(role="ordinary_prose", section_id="section:5", text="hello")
    b = SU.mint_unit_id(role="ordinary_prose", section_id="section:5", text="hello")
    assert a == b, "the same content must mint the same id on every build"
    assert a.startswith("su:ordinary_prose:")


def test_the_id_changes_when_the_content_changes():
    """§4.3: an id is never silently reused for different content."""
    base = dict(role="ordinary_prose", section_id="section:5")
    assert SU.mint_unit_id(**base, text="a") != SU.mint_unit_id(**base, text="b")
    assert SU.mint_unit_id(**base, text="a") != SU.mint_unit_id(
        role="note", section_id="section:5", text="a")
    assert SU.mint_unit_id(**base, text="a") != SU.mint_unit_id(
        role="ordinary_prose", section_id="section:6", text="a")
    assert SU.mint_unit_id(**base, text="a") != SU.mint_unit_id(**base, text="a",
                                                               disambiguator=1)


def test_inserting_a_paragraph_does_not_renumber_its_neighbours():
    """The property an encounter-order id cannot have."""
    first = _blocks(("normative", "One.", "section:5", "text"),
                    ("heading", "T", "section:6", "paragraph_title"),
                    ("normative", "Three.", "section:6", "text"))
    before = {u["text"]: u["source_unit_id"]
              for u in SU.build_source_units(first, roles=_roles(first))["units"]}
    second = _blocks(("normative", "One.", "section:5", "text"),
                     ("normative", "Inserted.", "section:5", "text"),
                     ("heading", "T", "section:6", "paragraph_title"),
                     ("normative", "Three.", "section:6", "text"))
    after = {u["text"]: u["source_unit_id"]
             for u in SU.build_source_units(second, roles=_roles(second))["units"]}
    assert before["Three."] == after["Three."], (
        "an untouched unit in a later section kept its identity")


# ---------------------------------------------------------------------------
# Provenance and splitting (§4.2 / §4.3)
# ---------------------------------------------------------------------------

def test_every_unit_carries_its_complete_constituent_provenance():
    blocks = _blocks(("normative", "One two three.", "section:5", "text"),
                     ("normative", "Four five six.", "section:5", "text"))
    u = SU.build_source_units(blocks, roles=_roles(blocks))["units"][0]
    for key in ("block_ids", "constituent_source_block_ids", "source_line_start",
                "source_line_end", "source_order", "occurrence_index",
                "merge_operation", "split_operation", "run_boundary_reason",
                "discourse_role", "citable", "authority_status"):
        assert key in u, key
    assert u["block_ids"] == ["block:00001", "block:00002"]
    assert u["constituent_source_block_ids"] == [1, 2]
    assert (u["source_line_start"], u["source_line_end"]) == (1, 2)


def test_an_ocr_severed_sentence_is_repaired_and_says_so():
    blocks = _blocks(("normative", "The header and payload definition that allow to be",
                      "section:5", "text"),
                     ("normative", "separated and process V2G messages.",
                      "section:5", "text"))
    res = SU.build_source_units(blocks, roles=_roles(blocks))
    u = res["units"][0]
    assert "allow to be separated and process" in u["text"]
    assert u["merge_operation"] == "ocr_sentence_split_repair"
    assert u["merged_pairs"] == [["block:00001", "block:00002"]]
    assert u["merge_reason"] == P.MERGE_REASON


def test_a_definition_entry_pair_is_never_repaired_as_prose():
    """The measurement that killed the orthography-only rule: 113 candidates, and the
    top matches were clause-3 term/definiens pairs.

    The term and the definiens DO become one definition-entry unit — that is what a
    definition entry is, and they are adjacent blocks of one role. What must never happen
    is the OCR *sentence repair*, which would splice them into a single running sentence
    and destroy the entry boundary.
    """
    blocks = _blocks(("normative", "ACDP", "section:3", "text"),
                     ("normative", "automatic connection device, pantograph",
                      "section:3", "text"))
    res = SU.build_source_units(blocks, roles=_roles(blocks, defsec=["section:3"]))
    assert [u["discourse_role"] for u in res["units"]] == ["definition_entry"]
    assert res["merges"] == []
    assert res["units"][0]["merge_operation"] == "none"
    # the entry boundary survives: the two blocks are joined by the paragraph seam,
    # not spliced into one sentence
    assert "ACDP\n\nautomatic connection device" in res["units"][0]["text"]


def test_an_oversized_run_splits_on_a_declared_seam_and_reconstructs():
    para = "Sentence number {}. ".format
    blocks = _blocks(*[("normative", para(i) * 60, "section:5", "text")
                       for i in range(1, 8)])
    res = SU.build_source_units(blocks, roles=_roles(blocks), split_chars=1200)
    units = res["units"]
    assert len(units) > 1
    assert all(u["split_operation"] == "structural_oversize_split" for u in units)
    assert all(u["split_seam"] in P.SPLIT_SEAMS for u in units)
    assert all(u["char_len"] <= 1200 or len(u["block_ids"]) == 1 for u in units)
    # losslessness: every block appears, in order, exactly once
    seen = [b for u in units for b in u["block_ids"]]
    assert seen == [b["block_id"] for b in blocks]
    assert [u["part_index"] for u in units] == list(range(len(units)))
    assert all(u["part_count"] == len(units) for u in units)


def test_a_single_sentence_over_the_ceiling_is_emitted_whole_never_truncated():
    one = "A" * 5000 + "."
    blocks = _blocks(("normative", one, "section:5", "text"))
    res = SU.build_source_units(blocks, roles=_roles(blocks), split_chars=100)
    assert "".join(u["text"] for u in res["units"]).count("A") == 5000


# ---------------------------------------------------------------------------
# The gates — each with the negative that proves it can fire
# ---------------------------------------------------------------------------

def _gates(**kw):
    builder = MP.MarkdownPhase1Builder.__new__(MP.MarkdownPhase1Builder)
    return {g["name"]: g for g in _V.gate_source_units(builder, **kw)}


def _ok_kwargs():
    blocks = _blocks(("normative", "One.", "section:5", "text"),
                     ("normative", "Two.", "section:5", "text"))
    roles = _roles(blocks)
    res = SU.build_source_units(blocks, roles=roles)
    stats = {"roles": roles, "dispositions": res["dispositions"],
             "merge_decisions": res["merge_decisions"], "merges": res["merges"],
             "role_counts": {"ordinary_prose": len(res["units"])},
             "external_carrier_counts": {}, "split_units": 0}
    return dict(chunk_stats=stats, source_units=res["units"], normative_units=[],
                tables=[], section_ids={"section:5"}, source_digest="sha256:not-the-corpus")


def test_the_package_d_gates_pass_on_a_clean_build():
    g = _gates(**_ok_kwargs())
    assert all(v["passed"] for v in g.values()), [k for k, v in g.items()
                                                  if not v["passed"]]


def test_coverage_gate_fires_when_a_block_loses_its_carrier():
    kw = _ok_kwargs()
    kw["chunk_stats"]["dispositions"]["block:00001"] = {
        "disposition": "external_carrier", "role": "requirement_body",
        "carrier": "normative_unit"}          # ... but `normative_units` is empty
    assert not _gates(**kw)["source_unit_coverage_complete"]["passed"]


def test_overlap_gate_fires_when_a_block_is_in_two_runs():
    kw = _ok_kwargs()
    stolen = dict(kw["source_units"][0])
    stolen["source_unit_id"] = "su:note:deadbeefcafe"
    stolen["discourse_role"] = "note"
    kw["source_units"] = kw["source_units"] + [stolen]
    assert not _gates(**kw)["no_source_unit_overlap"]["passed"]


def test_order_gate_fires_on_a_reversed_unit():
    kw = _ok_kwargs()
    kw["source_units"][0]["block_ids"] = list(
        reversed(kw["source_units"][0]["block_ids"]))
    assert not _gates(**kw)["source_units_preserve_source_order"]["passed"]


def test_role_gate_fires_on_a_mixed_unit():
    kw = _ok_kwargs()
    kw["chunk_stats"]["roles"]["block:00002"] = "note"
    assert not _gates(
        **kw)["a_source_unit_never_mixes_two_discourse_roles"]["passed"]


def test_section_gate_fires_on_an_unknown_section():
    kw = _ok_kwargs()
    kw["source_units"][0]["section_id"] = "section:999"
    assert not _gates(**kw)["a_source_unit_never_crosses_a_section"]["passed"]


def test_identity_gate_fires_when_an_id_no_longer_matches_its_content():
    kw = _ok_kwargs()
    kw["source_units"][0]["text"] += " tampered"
    assert not _gates(
        **kw)["every_source_unit_id_resolves_to_its_constituents"]["passed"]


def test_the_retired_namespace_gate_fires():
    kw = _ok_kwargs()
    kw["source_units"][0]["source_unit_id"] = "text-unit:000001"
    assert not _gates(**kw)["no_retired_text_unit_id_survives"]["passed"]


def test_the_ocr_pin_is_critical_only_on_the_calibrated_input():
    """A five-line fixture legitimately has 0 repairs; the pin is a fact about ONE input.

    Before this was keyed to the digest the gate failed EVERY synthetic build, which is
    a gate asserting a property of the corpus against a document that is not it.
    """
    kw = _ok_kwargs()
    g = _gates(**kw)["ocr_sentence_repair_matches_the_calibration"]
    assert g["critical"] is False and g["passed"] is True
    assert g["detail"]["input_is_the_calibrated_corpus"] is False

    kw["source_digest"] = MP.CALIBRATED_SOURCE_DIGEST
    g = _gates(**kw)["ocr_sentence_repair_matches_the_calibration"]
    assert g["critical"] is True and g["passed"] is False, (
        "on the calibrated input the pin must fire when the count is wrong")


# ---------------------------------------------------------------------------
# The real build
# ---------------------------------------------------------------------------

@pytest.mark.phase1_corpus
def test_corpus_source_unit_layer(corpus_build):
    units = corpus_build["source_units"]
    st = corpus_build["manifest"]["stats"]
    assert st["source_unit_count"] == len(units) == 1033
    assert st["source_unit_role_counts"] == {
        "definition_entry": 73, "example": 16, "note": 543,
        "note_unresolved": 4, "ordinary_prose": 397}
    assert st["source_unit_ocr_repairs"] == 16
    assert st["source_unit_runs"] == 1025
    assert st["source_unit_split_parts"] == 15
    assert st["source_unit_external_carrier_counts"] == {
        "figure": 230, "none_publication_furniture": 38, "normative_unit": 2245,
        "section": 691, "table": 366, "table_or_figure_caption": 252}
    # 5,960 blocks, all accounted for, none twice
    carried = sum(st["source_unit_external_carrier_counts"].values())
    in_units = len({b for u in units for b in u["block_ids"]})
    assert carried + in_units == st["block_count"] == 5960
    assert all(u["source_unit_id"].startswith("su:") for u in units)
    assert len({u["source_unit_id"] for u in units}) == len(units)


@pytest.mark.phase1_corpus
def test_corpus_no_source_unit_contains_a_requirement_body(corpus_build):
    units = corpus_build["source_units"]
    nus = corpus_build["normative_units"]
    req_blocks = {b for n in nus for b in (n.get("segment_block_ids") or [])}
    unit_blocks = {b for u in units for b in u["block_ids"]}
    assert req_blocks & unit_blocks == set(), (
        "the overlapping-passage-layer defect Package D exists to remove")
    assert all(u["defines_requirements"] == [] for u in units)
