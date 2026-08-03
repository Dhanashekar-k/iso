"""Package D — tests for the deterministic prose-repair engine.

Two kinds of test, deliberately:

* **Unit tests** over hand-built blocks, which pin the RULES.
* **Corpus tests** over the installed `phase1_output/`, which pin the MEASUREMENTS. The
  measurements are what stop the rules from being tuned into vacuity: a merge rule that
  fires on everything and a merge rule that fires on nothing both pass a rule test.

The corpus numbers here were produced by `python -m phase_1.measure_prose` and then
every one of the 16 accepted merges was read by hand. All 16 are genuine mid-clause OCR
cuts ("…that allow to be" + "separated and process V2G messages…"). That inspection is
the reason the thresholds below are exact rather than floors.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from phase1 import source_units as P

REPO = Path(__file__).resolve().parents[2]
PHASE1 = REPO / "phase1_output"

corpus = pytest.mark.phase1_corpus


# ---------------------------------------------------------------------------
# Orthography
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("text,expected", [
    ("This is a sentence.", True),
    ("Is it?", True),
    ('He said "yes."', True),
    ("A trailing paren.)", True),
    ("the attacker could be", False),
    ("", False),
    ("A list follows:", False),          # a colon opens, it does not close
    ("see Fig.", False),                 # abbreviation dot is not a boundary
    ("as defined in 8.3.", True),        # a clause number ends with a real stop
])
def test_ends_sentence(text, expected):
    assert P.ends_sentence(text) is expected


@pytest.mark.parametrize("text", ["The following shall apply:", "one of these;"])
def test_ends_open_for_a_list(text):
    assert P.ends_open_for_a_list(text)


@pytest.mark.parametrize("text", [
    "- an item", "a) an item", "(1) an item", "2. an item", "• an item"])
def test_is_list_item(text):
    assert P.is_list_item(text)


@pytest.mark.parametrize("text,expected", [
    ("read by an attacker", True),
    (", and then", True),
    ("The EVCC shall", False),
    ("8.3 applies", False),
])
def test_starts_as_continuation(text, expected):
    assert P.starts_as_continuation(text) is expected


# ---------------------------------------------------------------------------
# Merge rule
# ---------------------------------------------------------------------------

def _b(bid, text, section="section:1"):
    return {"block_id": bid, "text": text, "section_id": section}


def _roles(*pairs):
    return {bid: role for bid, role in pairs}


def test_a_true_ocr_split_is_merged():
    left = _b("block:1", "the private key could be")
    right = _b("block:2", "read by an attacker.")
    d = P.decide_merge(left, right, roles=_roles(
        ("block:1", P.Role.ORDINARY_PROSE), ("block:2", P.Role.ORDINARY_PROSE)))
    assert d.merged and d.reason == P.MERGE_REASON


def test_a_definition_entry_is_never_merged():
    """The corpus case that broke the first implementation.

    Clause 3 writes a term and its definiens as separate blocks, so `ACDP` followed by
    `components supporting the automatic connection...` looks EXACTLY like an OCR split
    to an orthography-only rule. 97 of the naive rule's 113 candidates were this shape.
    """
    left = _b("block:1", "ACDP", "section:3.2")
    right = _b("block:2", "components supporting the automatic connection", "section:3.2")
    d = P.decide_merge(left, right, roles=_roles(
        ("block:1", P.Role.DEFINITION_ENTRY), ("block:2", P.Role.DEFINITION_ENTRY)))
    assert not d.merged and d.reason == "not_both_ordinary_prose"


@pytest.mark.parametrize("role", sorted(P.TYPED_ENTITY_ROLES))
def test_no_typed_entity_is_ever_merged_into_prose(role):
    left = _b("block:1", "an unterminated clause that")
    right = _b("block:2", "continues here.")
    d = P.decide_merge(left, right,
                       roles=_roles(("block:1", P.Role.ORDINARY_PROSE), ("block:2", role)))
    assert not d.merged and d.reason == "not_both_ordinary_prose"


def test_a_section_boundary_blocks_the_merge():
    d = P.decide_merge(_b("block:1", "text that", "section:1"),
                       _b("block:2", "continues", "section:2"),
                       roles=_roles(("block:1", P.Role.ORDINARY_PROSE),
                                    ("block:2", P.Role.ORDINARY_PROSE)))
    assert not d.merged and d.reason == "section_boundary"


def test_a_list_introduction_is_not_merged_into_its_first_item():
    d = P.decide_merge(_b("block:1", "The following checks shall be performed:"),
                       _b("block:2", "a) the first check"),
                       roles=_roles(("block:1", P.Role.ORDINARY_PROSE),
                                    ("block:2", P.Role.ORDINARY_PROSE)))
    assert not d.merged and d.reason in (
        "left_introduces_a_list", "right_is_a_list_item")


def test_a_completed_sentence_is_not_merged():
    d = P.decide_merge(_b("block:1", "A complete sentence."),
                       _b("block:2", "another complete one."),
                       roles=_roles(("block:1", P.Role.ORDINARY_PROSE),
                                    ("block:2", P.Role.ORDINARY_PROSE)))
    assert not d.merged and d.reason == "left_completes_the_sentence"


def test_join_removes_an_ocr_line_break_hyphen():
    assert P.join_merged_text(["communi-", "cation"]) == "communication"
    assert P.join_merged_text(["allow to be", "separated"]) == "allow to be separated"


def test_every_refusal_reason_is_a_declared_name():
    """A refusal reason invented at the call site is unauditable."""
    cases = [
        (_b("b1", "x"), _b("b2", "y"), _roles(("b1", P.Role.NOTE), ("b2", P.Role.NOTE))),
        (_b("b1", "x", "s1"), _b("b2", "y", "s2"),
         _roles(("b1", P.Role.ORDINARY_PROSE), ("b2", P.Role.ORDINARY_PROSE))),
        (_b("b1", "done."), _b("b2", "Next."),
         _roles(("b1", P.Role.ORDINARY_PROSE), ("b2", P.Role.ORDINARY_PROSE))),
        (_b("b1", "open"), _b("b2", "Capitalised start"),
         _roles(("b1", P.Role.ORDINARY_PROSE), ("b2", P.Role.ORDINARY_PROSE))),
        (_b("b1", "intro:"), _b("b2", "tail"),
         _roles(("b1", P.Role.ORDINARY_PROSE), ("b2", P.Role.ORDINARY_PROSE))),
        (_b("b1", "open"), _b("b2", "- item"),
         _roles(("b1", P.Role.ORDINARY_PROSE), ("b2", P.Role.ORDINARY_PROSE))),
        (_b("b1", "- item"), _b("b2", "Next thing"),
         _roles(("b1", P.Role.ORDINARY_PROSE), ("b2", P.Role.ORDINARY_PROSE))),
    ]
    for left, right, roles in cases:
        d = P.decide_merge(left, right, roles=roles)
        if not d.merged:
            assert d.reason in P.REFUSAL_REASONS, d.reason


# ---------------------------------------------------------------------------
# Run grouping
# ---------------------------------------------------------------------------

def test_a_typed_entity_ends_a_run_and_names_the_boundary():
    blocks = [_b("b1", "prose one."), _b("b2", "[V2G20-1] a requirement."),
              _b("b3", "prose two.")]
    roles = _roles(("b1", P.Role.ORDINARY_PROSE), ("b2", P.Role.REQUIREMENT_BODY),
                   ("b3", P.Role.ORDINARY_PROSE))
    runs = P.group_prose_runs(blocks, roles=roles)
    assert [r.block_ids for r in runs] == [["b1"], ["b3"]]
    assert runs[0].boundary_reason == "typed_entity:requirement_body"


def test_boilerplate_is_skipped_not_flushed():
    """A copyright line between two prose blocks must not split the run."""
    blocks = [_b("b1", "prose one."), _b("b2", "© ISO 2022"), _b("b3", "prose two.")]
    roles = _roles(("b1", P.Role.ORDINARY_PROSE), ("b2", P.Role.BOILERPLATE),
                   ("b3", P.Role.ORDINARY_PROSE))
    runs = P.group_prose_runs(blocks, roles=roles)
    assert [r.block_ids for r in runs] == [["b1", "b3"]]


def test_a_list_stays_with_its_introduction():
    blocks = [_b("b1", "The following checks shall be performed:"),
              _b("b2", "a) the first"), _b("b3", "b) the second")]
    roles = {b["block_id"]: P.Role.ORDINARY_PROSE for b in blocks}
    runs = P.group_prose_runs(blocks, roles=roles)
    assert len(runs) == 1
    assert runs[0].block_ids == ["b1", "b2", "b3"]
    assert runs[0].holds_a_list_with_its_introduction


def test_every_short_run_carries_a_machine_readable_reason():
    blocks = [_b("b1", "Short."), _b("b2", "[V2G20-1] req."), _b("b3", "Also short.")]
    roles = _roles(("b1", P.Role.ORDINARY_PROSE), ("b2", P.Role.REQUIREMENT_BODY),
                   ("b3", P.Role.ORDINARY_PROSE))
    runs = P.group_prose_runs(blocks, roles=roles)
    for r in runs:
        assert r.short_unit_reason in P.SHORT_RUN_REASONS, r.to_dict()


def test_there_is_no_minimum_run_size():
    """§4.5 forbids forcing 250 tokens. A one-word run is legal and is emitted."""
    blocks = [_b("b1", "Yes.")]
    runs = P.group_prose_runs(blocks, roles={"b1": P.Role.ORDINARY_PROSE})
    assert [r.block_ids for r in runs] == [["b1"]]
    assert runs[0].short_unit_reason == "only_prose_in_its_section"


# ---------------------------------------------------------------------------
# Oversized splitting
# ---------------------------------------------------------------------------

def _words(s: str) -> int:
    return len(s.split())


def test_a_fitting_run_is_not_split():
    parts = P.split_oversized_run(["b1", "b2"], ["one two", "three"],
                                  measure=_words, ceiling=100)
    assert len(parts) == 1 and parts[0].seam == "no_split_required"


def test_an_oversized_run_splits_on_block_boundaries_first():
    texts = ["a " * 30, "b " * 30, "c " * 30]
    parts = P.split_oversized_run(["b1", "b2", "b3"], texts, measure=_words, ceiling=40)
    assert len(parts) == 3
    assert all(p.seam == "canonical_block_boundary" for p in parts)
    assert P.reconstructs(parts, ["b1", "b2", "b3"])


def test_a_single_oversized_block_splits_on_complete_sentences_only():
    text = "Alpha beta gamma. Delta epsilon zeta. Eta theta iota."
    parts = P.split_oversized_run(["b1"], [text], measure=_words, ceiling=4)
    assert len(parts) == 3
    assert all(p.seam == "complete_sentence_boundary" for p in parts)
    for p in parts:
        assert p.text.strip().endswith("."), "a sentence was cut"
    assert " ".join(p.text for p in parts) == text


def test_one_sentence_larger_than_the_ceiling_is_declared_not_truncated():
    text = "one two three four five six seven eight nine ten."
    parts = P.split_oversized_run(["b1"], [text], measure=_words, ceiling=3)
    assert len(parts) == 1
    assert parts[0].text == text, "an oversized sentence must never be cut"


def test_split_is_lossless_by_reconstruction():
    texts = ["x " * 50, "y. z. w. " * 10]
    parts = P.split_oversized_run(["b1", "b2"], texts, measure=_words, ceiling=25)
    assert P.reconstructs(parts, ["b1", "b2"])


def test_sentence_spans_never_return_a_partial_sentence():
    text = "First one. Second one! Third one? Fourth."
    spans = P.sentence_spans(text)
    assert len(spans) == 4
    assert "".join(text[a:b] for a, b in spans).replace(" ", "") == \
        text.replace(" ", "")


# ---------------------------------------------------------------------------
# Corpus measurements
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def corpus_roles():
    if not (PHASE1 / "blocks.jsonl").is_file():
        pytest.skip("no installed phase1_output/")
    blocks = [json.loads(l) for l in
              (PHASE1 / "blocks.jsonl").read_text(encoding="utf-8").splitlines() if l]
    nus = [json.loads(l) for l in
           (PHASE1 / "normative_units.jsonl").read_text(encoding="utf-8").splitlines() if l]
    defs = [json.loads(l) for l in
            (PHASE1 / "definitions.jsonl").read_text(encoding="utf-8").splitlines() if l]
    req_ids = frozenset(str(b) for n in nus
                        for b in (n.get("segment_block_ids") or []) if isinstance(b, str))
    def_secs = frozenset(str(d.get("section_id")) for d in defs if d.get("section_id"))
    roles = {str(b["block_id"]): P.classify_source_role(
        b, requirement_block_ids=req_ids, definition_section_ids=def_secs)
        for b in blocks}
    return blocks, roles


@corpus
def test_corpus_source_role_census_is_exact(corpus_roles):
    """Every block gets exactly one role, and the populations are the measured ones."""
    blocks, roles = corpus_roles
    assert len(roles) == len(blocks) == 5960
    from collections import Counter
    census = Counter(roles.values())
    assert census[P.Role.ORDINARY_PROSE] == 1156
    assert census[P.Role.REQUIREMENT_BODY] == 2245
    assert census[P.Role.DEFINITION_ENTRY] == 233
    assert census[P.Role.BOILERPLATE] == 38
    assert sum(census.values()) == 5960


@corpus
def test_corpus_merge_rule_is_precise_and_not_vacuous(corpus_roles):
    """Exactly 16 merges, every one inspected by hand and confirmed a real OCR cut.

    The number is pinned rather than floored on purpose. A rule that starts merging 100
    pairs has changed its mind about what evidence means and must be re-inspected, not
    silently accepted; a rule that merges 0 has stopped working.
    """
    blocks, roles = corpus_roles
    decisions = P.repair_ocr_sentence_splits(blocks, roles=roles)
    merged = [d for d in decisions if d.merged]
    assert len(merged) == 16
    assert len(decisions) == len(blocks) - 1, "every adjacent pair must be decided"
    assert all(d.reason in P.REFUSAL_REASONS for d in decisions if not d.merged)
    # and the refusal that carries the most weight is the ROLE guard, not orthography
    from collections import Counter
    reasons = Counter(d.reason for d in decisions if not d.merged)
    assert reasons["not_both_ordinary_prose"] > reasons["left_completes_the_sentence"]


@corpus
def test_corpus_runs_cover_every_ordinary_prose_block_exactly_once(corpus_roles):
    blocks, roles = corpus_roles
    runs = P.group_prose_runs(blocks, roles=roles)
    covered = [b for r in runs for b in r.block_ids]
    prose = [bid for bid, role in roles.items() if role == P.Role.ORDINARY_PROSE]
    assert len(covered) == len(set(covered)), "a block appears in two runs"
    assert set(covered) == set(prose)
    assert len(runs) == 389


@corpus
def test_corpus_every_short_run_is_explained(corpus_roles):
    blocks, roles = corpus_roles
    runs = P.group_prose_runs(blocks, roles=roles)
    by_id = {str(b["block_id"]): b for b in blocks}
    for r in runs:
        chars = sum(len(str(by_id[b].get("text") or "")) for b in r.block_ids)
        if chars <= P.SHORT_RUN_CHARS:
            assert r.short_unit_reason in P.SHORT_RUN_REASONS, r.to_dict()
        assert r.boundary_reason


@corpus
def test_corpus_no_run_crosses_a_section(corpus_roles):
    blocks, roles = corpus_roles
    by_id = {str(b["block_id"]): b for b in blocks}
    for r in P.group_prose_runs(blocks, roles=roles):
        assert {by_id[b].get("section_id") for b in r.block_ids} == {r.section_id}
