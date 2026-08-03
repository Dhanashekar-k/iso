"""Phase 1 — OCR sentence repair and the canonical source-unit layer.

One discourse role, whole runs, no overlap with any typed record. Identity is
su:<role>:<sha256(layer, role, section_id, text)[:12]> — what it is and where it is,
never when it was encountered. Block ids are deliberately NOT in the digest: they are
encounter order, so digesting them would move every later unit's id on an insertion.
The OCR repair pin is keyed to the corpus digest, because 16 is a fact about one input.

"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Optional, Sequence
import hashlib


# ============================================================================
#  phase_1.prose_repair
# ============================================================================
# Package D — deterministic canonical-prose repair and grouping for Phase 1.
#
# This module is **pure**: it takes ordered block records and returns decisions. It reads
# no files, imports no LLM, uses no embeddings, and has no domain vocabulary. Every
# decision it returns carries a machine-readable reason, because §4.5 and §4.7 require
# that a short unit and an oversized split both be explainable without reading the code.
#
# WHAT THE CORPUS ACTUALLY LOOKS LIKE (measured, not assumed)
# -----------------------------------------------------------
# `python -m phase_1.measure_prose --phase1-root phase1_output` regenerates every number
# below from the installed build.
#
# * 5,960 source blocks; 3,634 carry ``discourse_role="normative"`` and a prose label, but
#   **2,253 of those are consumed by a normative unit** — they are the bodies of
#   requirements, which stay separate typed entities (§4.2). Ordinary prose is the
#   remaining **1,389** blocks, and 172 of those sit inside clause-3 definition entries.
# * A naive "previous block does not end in a terminator AND next starts lowercase" rule
#   finds **113** adjacent pairs. Inspecting them shows the rule is wrong: the top matches
#   are ``AP`` / ``authorization mode`` / ``ACDP`` / ``certificate`` followed by a
#   lowercase definiens. Those are not OCR splits — they are **definition entries**, whose
#   term and definiens are separate blocks by design. Merging them would destroy the
#   definition layer §4.2 says to preserve.
#
# That is why :func:`classify_source_role` runs first and why a merge requires BOTH
# blocks to be ``ORDINARY_PROSE``. The role is derived from Phase 1's own records
# (``discourse_role``, normative-unit membership, definition section membership), never
# from the text.
#
# THE TWO RULES
# -------------
# ``repair_ocr_sentence_splits``  merges a pair only on positive orthographic evidence
#                                 that one sentence was cut. Silence is NOT evidence.
# ``group_prose_runs``            joins adjacent ordinary prose inside one section into a
#                                 non-overlapping run, and stops at the first typed
#                                 entity. There is no minimum size (§4.5): a short run is
#                                 legal and carries the reason it is short.
#
# Both are deliberately conservative. A missed merge leaves two adjacent units in the same
# run, which the grouping step then joins anyway — so the cost of a false negative is
# nearly zero, while a false merge corrupts a canonical unit permanently.
# ----------------------------------------------------------------------------

PROSE_REPAIR_VERSION = "p1-prose-1"


# ---------------------------------------------------------------------------
# Source roles
# ---------------------------------------------------------------------------

class Role:
    ORDINARY_PROSE = "ordinary_prose"
    REQUIREMENT_BODY = "requirement_body"
    DEFINITION_ENTRY = "definition_entry"
    NOTE = "note"
    NOTE_UNRESOLVED = "note_unresolved"
    EXAMPLE = "example"
    HEADING = "heading"
    TABLE = "table"
    CAPTION = "caption"
    FIGURE_DESCRIPTION = "figure_description"
    BOILERPLATE = "boilerplate"


#: Roles that are independently enriched typed entities. Any of them INTERRUPTS a prose
#: run and may never be merged into one.
TYPED_ENTITY_ROLES = frozenset({
    Role.REQUIREMENT_BODY, Role.DEFINITION_ENTRY, Role.NOTE, Role.NOTE_UNRESOLVED,
    Role.EXAMPLE, Role.HEADING, Role.TABLE, Role.CAPTION, Role.FIGURE_DESCRIPTION,
})

#: Publication furniture. It interrupts nothing and joins nothing: Phase 1 keeps it in
#: the lossless layer and the prose layer skips it (never flushes on it), which is the
#: behaviour the Table-132 caption fix depends on.
SKIPPED_ROLES = frozenset({Role.BOILERPLATE})


def classify_source_role(block: dict[str, Any], *,
                         requirement_block_ids: frozenset[str],
                         definition_section_ids: frozenset[str]) -> str:
    """Derive one source role per block from Phase 1's OWN records.

    Precedence matters and is asserted by the tests: a block can be both
    ``discourse_role="normative"`` and the body of a requirement, and the requirement
    wins — otherwise 2,253 requirement-body blocks would enter the prose layer and be
    merged into their neighbours.
    """
    role = str(block.get("discourse_role") or "")
    label = str(block.get("block_label") or "")
    if role == Role.BOILERPLATE or block.get("is_semantic_evidence") is False:
        return Role.BOILERPLATE
    if role == Role.HEADING or label == "paragraph_title":
        return Role.HEADING
    if role == Role.TABLE or label == "table":
        return Role.TABLE
    if role == Role.CAPTION or label in ("table_title", "figure_title"):
        return Role.CAPTION
    if label == "image_description":
        return Role.FIGURE_DESCRIPTION
    if role == Role.NOTE:
        return Role.NOTE
    if role == Role.NOTE_UNRESOLVED:
        return Role.NOTE_UNRESOLVED
    if role == Role.EXAMPLE:
        return Role.EXAMPLE
    if block.get("block_id") in requirement_block_ids:
        return Role.REQUIREMENT_BODY
    if block.get("section_id") in definition_section_ids:
        return Role.DEFINITION_ENTRY
    return Role.ORDINARY_PROSE


# ---------------------------------------------------------------------------
# Orthography (generic; no domain vocabulary, no language model)
# ---------------------------------------------------------------------------

#: A sentence-final terminator, allowing a trailing closing quote or bracket.
_TERMINATOR_RE = re.compile(r"[.!?][\"'”’)\]]?\s*$")
#: A colon or semicolon ends a clause but OPENS a list — see `ends_open_for_a_list`.
_LIST_OPENER_RE = re.compile(r"[:;]\s*$")
#: An enumerated or bulleted list item, by its leading marker only.
_LIST_ITEM_RE = re.compile(
    r"^\s*(?:[-–—•○▪*]\s+"
    r"|\(?[a-zA-Z]\)\s+"
    r"|\(?\d+\)\s+"
    r"|\d+[.)]\s+)")
#: A continuation opening: lowercase word, or punctuation that cannot start a sentence.
_CONTINUATION_START_RE = re.compile(r"^\s*(?:[a-z]|[,;:)\]”’])")
#: A trailing token that only LOOKS terminal — an abbreviation dot or an ordinal.
_FALSE_TERMINATOR_RE = re.compile(
    r"(?:\b[A-Za-z]\.|\b[A-Za-z]{1,4}\.)\s*$")


def ends_sentence(text: Any) -> bool:
    """True when the text ends at a real sentence boundary.

    A trailing abbreviation dot (``e.g.``, ``Fig.``, ``No.``) is NOT treated as a
    boundary, so such a pair stays a merge candidate rather than being silently ruled
    complete. Ruling it complete is the safe direction only when the next block also
    starts a new sentence, and that is checked separately.
    """
    t = str(text or "").rstrip()
    if not t:
        return False
    if _FALSE_TERMINATOR_RE.search(t) and not re.search(r"[.!?][\"')\]]?$", t[:-1] or "."):
        return False
    return bool(_TERMINATOR_RE.search(t))


def ends_open_for_a_list(text: Any) -> bool:
    """The block ends with ``:``/``;`` — it INTRODUCES what follows (§4.6)."""
    return bool(_LIST_OPENER_RE.search(str(text or "").rstrip()))


def is_list_item(text: Any) -> bool:
    return bool(_LIST_ITEM_RE.match(str(text or "")))


def starts_as_continuation(text: Any) -> bool:
    return bool(_CONTINUATION_START_RE.match(str(text or "")))


# ---------------------------------------------------------------------------
# §4.4 — true OCR sentence-split repair
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class MergeDecision:
    left_block_id: str
    right_block_id: str
    merged: bool
    reason: str
    section_id: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {"left_block_id": self.left_block_id,
                "right_block_id": self.right_block_id,
                "merged": self.merged, "reason": self.reason,
                "section_id": self.section_id}


#: Reasons a pair was REFUSED. Named, so a refusal is auditable and countable.
REFUSAL_REASONS = (
    "not_both_ordinary_prose",
    "section_boundary",
    "typed_entity_between",
    "left_completes_the_sentence",
    "right_does_not_start_as_a_continuation",
    "right_is_a_list_item",
    "left_introduces_a_list",
    "left_is_a_list_item_and_right_is_not_its_continuation",
)

MERGE_REASON = "left_does_not_complete_the_sentence_and_right_starts_as_a_continuation"


def decide_merge(left: dict[str, Any], right: dict[str, Any], *,
                 roles: dict[str, str], intervening: Sequence[dict[str, Any]] = ()
                 ) -> MergeDecision:
    """Decide ONE adjacent pair. Every ``False`` carries a named refusal reason."""
    lid, rid = str(left.get("block_id")), str(right.get("block_id"))
    sec = left.get("section_id")

    def no(reason: str) -> MergeDecision:
        return MergeDecision(lid, rid, False, reason, sec)

    if roles.get(lid) != Role.ORDINARY_PROSE or roles.get(rid) != Role.ORDINARY_PROSE:
        return no("not_both_ordinary_prose")
    if left.get("section_id") != right.get("section_id"):
        return no("section_boundary")
    for b in intervening:
        if roles.get(str(b.get("block_id"))) in TYPED_ENTITY_ROLES:
            return no("typed_entity_between")

    ltext, rtext = left.get("text"), right.get("text")
    if is_list_item(rtext):
        # A list item is a new unit even after an unterminated line; §4.6 keeps the
        # intro WITH the items, but as a grouped run, not as one merged sentence.
        return no("right_is_a_list_item")
    if ends_open_for_a_list(ltext):
        return no("left_introduces_a_list")
    if is_list_item(ltext) and not starts_as_continuation(rtext):
        return no("left_is_a_list_item_and_right_is_not_its_continuation")
    if ends_sentence(ltext):
        return no("left_completes_the_sentence")
    if not starts_as_continuation(rtext):
        return no("right_does_not_start_as_a_continuation")
    return MergeDecision(lid, rid, True, MERGE_REASON, sec)


def repair_ocr_sentence_splits(blocks: Sequence[dict[str, Any]], *,
                               roles: dict[str, str]) -> list[MergeDecision]:
    """Decide every adjacent pair in source order. Returns ALL decisions, not just the
    merges: a refusal is evidence too, and §4.10 needs the census to prove nothing was
    dropped silently."""
    out: list[MergeDecision] = []
    for i in range(len(blocks) - 1):
        out.append(decide_merge(blocks[i], blocks[i + 1], roles=roles))
    return out


def join_merged_text(texts: Sequence[str]) -> str:
    """Join fragments of ONE split sentence.

    A single space, unless the left fragment ends with a hyphen — an OCR line-break
    hyphen is removed and the halves are joined with no space. Nothing else is altered;
    the constituent texts remain recoverable verbatim from ``blocks.jsonl``.
    """
    out = ""
    for piece in texts:
        piece = str(piece or "")
        if not out:
            out = piece.rstrip()
            continue
        if out.endswith("-") and not out.endswith("--"):
            out = out[:-1] + piece.lstrip()
        else:
            out = out.rstrip() + " " + piece.lstrip()
    return out


# ---------------------------------------------------------------------------
# §4.5 / §4.6 — legal prose runs
# ---------------------------------------------------------------------------

@dataclass
class ProseRun:
    section_id: Optional[str]
    block_ids: list[str] = field(default_factory=list)
    #: `(left, right)` pairs this run merged as one OCR-split sentence.
    merged_pairs: list[tuple[str, str]] = field(default_factory=list)
    #: Why the run ENDED where it did.
    boundary_reason: str = "end_of_section"
    #: Why the run is short, when it is. Empty when the run is not short.
    short_unit_reason: str = ""
    #: True when the run's first block introduces a list that the run also contains.
    holds_a_list_with_its_introduction: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {"section_id": self.section_id, "block_ids": list(self.block_ids),
                "merged_pairs": [list(p) for p in self.merged_pairs],
                "boundary_reason": self.boundary_reason,
                "short_unit_reason": self.short_unit_reason,
                "holds_a_list_with_its_introduction":
                    self.holds_a_list_with_its_introduction}


#: A run at or below this many characters is asked to justify itself. It is NOT a
#: minimum: §4.5 forbids forcing 250 tokens, and a run below the threshold is emitted
#: unchanged — it just has to say WHY it is short.
SHORT_RUN_CHARS = 200

SHORT_RUN_REASONS = (
    "only_prose_in_its_section",
    "isolated_between_typed_entities",
    "section_tail_after_a_typed_entity",
    "section_head_before_a_typed_entity",
    "short_but_complete_paragraph",
)


def group_prose_runs(blocks: Sequence[dict[str, Any]], *, roles: dict[str, str],
                     merges: Optional[dict[tuple[str, str], MergeDecision]] = None,
                     text_of: Callable[[dict[str, Any]], str] = lambda b: str(
                         b.get("text") or ""),
                     ) -> list[ProseRun]:
    """Join adjacent ordinary prose within one section into non-overlapping runs."""
    return group_runs(blocks, roles=roles, target_role=Role.ORDINARY_PROSE,
                      merges=merges, text_of=text_of)


def group_runs(blocks: Sequence[dict[str, Any]], *, roles: dict[str, str],
               target_role: str = Role.ORDINARY_PROSE,
               merges: Optional[dict[tuple[str, str], MergeDecision]] = None,
               text_of: Callable[[dict[str, Any]], str] = lambda b: str(
                   b.get("text") or ""),
               ) -> list[ProseRun]:
    """Join adjacent blocks of ONE role within one section into non-overlapping runs.

    Generalised from ``group_prose_runs`` for Package D: NOTE, EXAMPLE and clause-3
    definition-entry blocks need the same treatment as prose — grouped by adjacency,
    never merged across roles — and duplicating the boundary logic per role is how the
    two copies eventually disagree about what a boundary is.

    Boilerplate is SKIPPED, not flushed: it does not end a run and does not join one,
    which is the behaviour the Table-132 caption fix depends on. Every OTHER role ends
    the run and is recorded as the boundary reason, so a note between two prose
    paragraphs splits the prose into two units and does not merge into either.
    """
    merges = merges or {}
    runs: list[ProseRun] = []
    cur: Optional[ProseRun] = None
    # what interrupted, per position, so a short run can name its neighbours
    interrupted_before: dict[int, str] = {}
    last_interrupt = "section_start"

    def close(reason: str) -> None:
        nonlocal cur
        if cur is not None and cur.block_ids:
            cur.boundary_reason = reason
            runs.append(cur)
        cur = None

    for idx, b in enumerate(blocks):
        bid = str(b.get("block_id"))
        role = roles.get(bid, Role.ORDINARY_PROSE)
        if role in SKIPPED_ROLES:
            continue
        if role != target_role:
            close(f"typed_entity:{role}")
            last_interrupt = f"typed_entity:{role}"
            continue
        if cur is not None and cur.section_id != b.get("section_id"):
            close("section_boundary")
            last_interrupt = "section_start"
        if cur is None:
            cur = ProseRun(section_id=b.get("section_id"))
            interrupted_before[len(runs)] = last_interrupt
        else:
            key = (cur.block_ids[-1], bid)
            d = merges.get(key)
            if d is not None and d.merged:
                cur.merged_pairs.append(key)
        if ends_open_for_a_list(text_of(b)):
            cur.holds_a_list_with_its_introduction = True
        cur.block_ids.append(bid)
    close("end_of_input")

    by_id = {str(b.get("block_id")): b for b in blocks}
    per_section: dict[Any, int] = {}
    for r in runs:
        per_section[r.section_id] = per_section.get(r.section_id, 0) + 1
    for i, r in enumerate(runs):
        chars = sum(len(text_of(by_id[b])) for b in r.block_ids)
        if chars > SHORT_RUN_CHARS:
            continue
        before = interrupted_before.get(i, "section_start")
        after = r.boundary_reason
        if per_section.get(r.section_id) == 1:
            r.short_unit_reason = "only_prose_in_its_section"
        elif before.startswith("typed_entity") and after.startswith("typed_entity"):
            r.short_unit_reason = "isolated_between_typed_entities"
        elif before.startswith("typed_entity"):
            r.short_unit_reason = "section_tail_after_a_typed_entity"
        elif after.startswith("typed_entity"):
            r.short_unit_reason = "section_head_before_a_typed_entity"
        else:
            r.short_unit_reason = "short_but_complete_paragraph"
    return runs


# ---------------------------------------------------------------------------
# §4.7 — oversized runs, split on real token counts
# ---------------------------------------------------------------------------

#: Split preference order, most-preferred first (§4.7).
SPLIT_SEAMS = ("paragraph_boundary", "completed_list_or_procedure_boundary",
               "canonical_block_boundary", "complete_sentence_boundary")

_SENTENCE_END_RE = re.compile(r"(?<=[.!?])\s+(?=[\"'“(\[]?[A-Z0-9])")


def sentence_spans(text: str) -> list[tuple[int, int]]:
    """Character spans of complete sentences. Never returns a partial sentence."""
    text = str(text or "")
    if not text.strip():
        return []
    out: list[tuple[int, int]] = []
    start = 0
    for m in _SENTENCE_END_RE.finditer(text):
        out.append((start, m.start()))
        start = m.end()
    out.append((start, len(text)))
    return [(a, b) for a, b in out if text[a:b].strip()]


@dataclass(frozen=True)
class SplitPart:
    block_ids: tuple[str, ...]
    text: str
    seam: str
    part_index: int
    part_count: int

    def to_dict(self) -> dict[str, Any]:
        return {"block_ids": list(self.block_ids), "text": self.text,
                "seam": self.seam, "part_index": self.part_index,
                "part_count": self.part_count}


def split_oversized_run(block_ids: Sequence[str], texts: Sequence[str], *,
                        measure: Callable[[str], int], ceiling: int,
                        joiner: str = "\n\n") -> list[SplitPart]:
    """Split a run that exceeds ``ceiling`` MEASURED tokens.

    Preference order is §4.7's: whole blocks first (a block boundary is a paragraph
    boundary in this corpus), then complete sentences inside a single oversized block.
    A sentence is NEVER cut: a single sentence that alone exceeds the ceiling is
    returned as its own part and declared, because truncating it would lose source.
    """
    whole = joiner.join(t for t in texts if t)
    if measure(whole) <= ceiling:
        return [SplitPart(tuple(block_ids), whole, "no_split_required", 0, 1)]

    parts: list[tuple[list[str], list[str], str]] = []
    cur_ids: list[str] = []
    cur_texts: list[str] = []

    def flush(seam: str) -> None:
        if cur_texts:
            parts.append((list(cur_ids), list(cur_texts), seam))
        cur_ids.clear()
        cur_texts.clear()

    for bid, txt in zip(block_ids, texts):
        candidate = joiner.join(cur_texts + [txt]) if cur_texts else txt
        if cur_texts and measure(candidate) > ceiling:
            flush("canonical_block_boundary")
        if measure(txt) > ceiling:
            # one block alone is too large: fall through to sentence seams
            flush("canonical_block_boundary")
            sent_texts: list[str] = []
            for a, b in sentence_spans(txt):
                s = txt[a:b]
                cand = " ".join(sent_texts + [s]) if sent_texts else s
                if sent_texts and measure(cand) > ceiling:
                    parts.append(([bid], [" ".join(sent_texts)],
                                  "complete_sentence_boundary"))
                    sent_texts = [s]
                else:
                    sent_texts.append(s)
            if sent_texts:
                parts.append(([bid], [" ".join(sent_texts)],
                              "complete_sentence_boundary"))
            continue
        cur_ids.append(bid)
        cur_texts.append(txt)
    flush("canonical_block_boundary")

    total = len(parts)
    return [SplitPart(tuple(ids), joiner.join(ts), seam, i, total)
            for i, (ids, ts, seam) in enumerate(parts)]


def reconstructs(parts: Iterable[SplitPart], original_block_ids: Sequence[str]) -> bool:
    """Losslessness proof: the parts cover every block id, in order, without overlap."""
    seen: list[str] = []
    for p in parts:
        seen.extend(p.block_ids)
    # a block split by sentence seams appears once per part; collapse consecutive dupes
    collapsed: list[str] = []
    for b in seen:
        if not collapsed or collapsed[-1] != b:
            collapsed.append(b)
    return collapsed == list(original_block_ids)


# ============================================================================
#  phase_1.source_units
# ============================================================================
# Package D — the canonical SOURCE-UNIT layer.
#
# WHAT THIS REPLACES
# ------------------
# Phase 1 used to publish ``text_units.jsonl``: a character-budget chunker over every
# prose-ish block. Two things were wrong with it as a *source* layer.
#
# 1. **It overlapped the typed records.** A text unit that started at a requirement
#    definition contained that requirement's body blocks, which ``normative_units.jsonl``
#    also owns in full. The same source text was published twice, in two units with two
#    different boundaries, and §4.2's "do not create a second overlapping passage layer"
#    is exactly that defect.
# 2. **Its boundaries were arithmetic.** A unit ended at 4,000 characters, so a paragraph
#    could be cut mid-discourse and an OCR-severed sentence could be split across two
#    units and never repaired.
#
# The canonical source unit is defined the other way round: **one discourse role, whole
# runs, no overlap with any typed record.** A block that already has a complete typed
# carrier (a requirement body, a table, a heading, a caption, a figure description) does
# not become a source unit — it is reachable through the record that owns it, and its
# carrier is named here so the accounting closes.
#
#     ordinary_prose     -> source unit  (OCR-repaired, run-grouped)
#     note               -> source unit
#     note_unresolved    -> source unit
#     example            -> source unit
#     definition_entry   -> source unit
#     ----------------------------------------------------------------
#     requirement_body   -> normative_units.jsonl        (complete, in source order)
#     table              -> tables.jsonl + row nodes     (every row, never sampled)
#     heading            -> sections.jsonl               (the section's own title)
#     caption            -> tables.jsonl / figures.jsonl (caption field)
#     figure_description -> figures.jsonl                (source_block_ids)
#     boilerplate        -> nothing; publication furniture, is_semantic_evidence = false
#
# ``blocks.jsonl`` is unchanged and stays the immutable lossless layer. Every source unit
# resolves back to its constituent block ids, so nothing is lost and nothing is renumbered.
#
# IDENTITY (§4.3)
# ---------------
# ``source_unit_id = "su:<role>:<sha256(...)[:12]>"``, digested over the layer version, the
# discourse role, the section id and the canonical text — WHAT it is and WHERE it is, never
# WHEN it was encountered. The constituent block ids are deliberately NOT in the digest:
# block ids *are* encounter order, so including them would move every later unit's identity
# when a paragraph is inserted earlier in the document, which is §4.3's prohibition
# laundered through a hash. Four consequences, all of them the point:
#
# * it is **not encounter order**, so inserting a paragraph does not renumber the corpus;
# * it **changes when the content changes**, so an id is never silently reused for
#   different text;
# * it is **stable across rebuilds** of the same input, so two builds are byte-identical;
# * it is **derived**, so no counter has to be persisted between runs.
#
# ``source_order`` carries the position separately, because ordering is a real requirement
# and an id is the wrong place to encode it.
#
# This module is PURE and stdlib-only: it takes block dicts and returns unit dicts. The
# real-tokenizer budget belongs to the Package E packet layer, which measures the COMPLETE
# rendered request; Phase 1's ceiling is a structural one in characters and is declared as
# such.
# ----------------------------------------------------------------------------

SOURCE_UNIT_LAYER_VERSION = "p1-source-unit-1"

#: Roles that become canonical source units, in the order they are emitted per section.
CARRIER_ROLES: tuple[str, ...] = (
    Role.ORDINARY_PROSE,
    Role.DEFINITION_ENTRY,
    Role.NOTE,
    Role.NOTE_UNRESOLVED,
    Role.EXAMPLE,
)

#: Roles that are NOT source units, and the typed record that carries them instead.
#: Every entry is checked by the `every_semantic_block_has_exactly_one_carrier` gate:
#: a block claimed by one of these must actually be resolvable in that record.
EXTERNAL_CARRIER: dict[str, str] = {
    Role.REQUIREMENT_BODY: "normative_unit",
    Role.TABLE: "table",
    Role.HEADING: "section",
    Role.CAPTION: "table_or_figure_caption",
    Role.FIGURE_DESCRIPTION: "figure",
    Role.BOILERPLATE: "none_publication_furniture",
}

#: Only ordinary prose is OCR-repaired. A definition entry's term and definiens are
#: separate blocks BY DESIGN — that is the measurement that killed the first merge rule
#: (113 candidates, the top matches all definition entries) — and a NOTE continuation is
#: already decided by Phase 1's own `classify_note_continuations`, upstream of here.
OCR_REPAIRED_ROLES: frozenset[str] = frozenset({Role.ORDINARY_PROSE})

#: Structural split ceiling, in CHARACTERS. Phase 1 is a structure layer and must stay
#: stdlib-only, so it cannot import the Qwen BPE; the authoritative TOKEN ceiling is
#: enforced by Package E on the complete rendered request, which is the only place the
#: instruction, schema and reserved output budget are known. A Phase-1 split is therefore
#: a *structural* one and is harmless downstream: the §5.3 section packet re-joins every
#: unit of its section in source order.
STRUCTURAL_SPLIT_CHARS = 4000


# ---------------------------------------------------------------------------
# Roles
# ---------------------------------------------------------------------------

def classify_roles(blocks: Sequence[dict[str, Any]], *,
                   requirement_block_ids: Iterable[str],
                   definition_section_ids: Iterable[str]) -> dict[str, str]:
    """One source role per block, derived from Phase 1's OWN records."""
    req = frozenset(str(b) for b in requirement_block_ids)
    dsec = frozenset(str(s) for s in definition_section_ids)
    return {str(b.get("block_id")): classify_source_role(
        b, requirement_block_ids=req, definition_section_ids=dsec) for b in blocks}


# ---------------------------------------------------------------------------
# Identity
# ---------------------------------------------------------------------------

def mint_unit_id(*, role: str, section_id: Optional[str], text: str,
                 disambiguator: int = 0) -> str:
    """A content-and-location derived id: WHAT it is and WHERE it is, never WHEN it was
    encountered.

    The digest deliberately excludes the constituent block ids. Block ids ARE encounter
    order (``block:00042``), so digesting them would make every downstream unit's identity
    move when a paragraph is inserted anywhere earlier in the document -- the exact
    property §4.3 forbids, laundered through a hash. Measured: on this corpus the tuple
    ``(role, section_id, text)`` has **0 collisions** over 1,033 units. ``disambiguator``
    exists for the case it does not, is 0 everywhere today, and is published on the record
    so a collision is visible rather than silently resolved.
    """
    h = hashlib.sha256()
    for piece in (SOURCE_UNIT_LAYER_VERSION, role, str(section_id), text,
                  str(disambiguator)):
        h.update(piece.encode("utf-8"))
        h.update(b"\x1f")
    return f"su:{role}:{h.hexdigest()[:12]}"


# ---------------------------------------------------------------------------
# The layer
# ---------------------------------------------------------------------------

def build_source_units(blocks: Sequence[dict[str, Any]], *, roles: dict[str, str],
                       text_of: Callable[[dict[str, Any]], str] = lambda b: str(
                           b.get("text") or ""),
                       split_chars: int = STRUCTURAL_SPLIT_CHARS,
                       ) -> dict[str, Any]:
    """Build every canonical source unit, in source order.

    Returns ``{"units": [...], "merges": [...], "dispositions": {...}}`` where a
    disposition is recorded for EVERY block, so §4.6's coverage gate has something real
    to check rather than a count that closes by construction.
    """
    by_id = {str(b.get("block_id")): b for b in blocks}
    order = {str(b.get("block_id")): i for i, b in enumerate(blocks)}

    # --- 1. OCR sentence-split repair, ordinary prose only ------------------
    decisions = repair_ocr_sentence_splits(blocks, roles=roles)
    merge_by_pair = {(d.left_block_id, d.right_block_id): d for d in decisions}
    merges = [d for d in decisions if d.merged]

    # --- 2. runs, one role at a time, then re-sorted into source order ------
    runs: list[tuple[str, ProseRun]] = []
    for role in CARRIER_ROLES:
        for r in group_runs(blocks, roles=roles, target_role=role,
                              merges=merge_by_pair if role in OCR_REPAIRED_ROLES else None,
                              text_of=text_of):
            runs.append((role, r))
    runs.sort(key=lambda pair: order[pair[1].block_ids[0]])

    # --- 3. text, split, identity ------------------------------------------
    units: list[dict[str, Any]] = []
    claimed: dict[str, str] = {}
    minted: set[str] = set()
    for run_index, (role, run) in enumerate(runs):
        groups = _run_groups(run, by_id, merge_by_pair, text_of,
                             repair=role in OCR_REPAIRED_ROLES)
        # The splitter works on GROUPS, not on raw blocks: a repaired OCR-severed
        # sentence spans two blocks and must never be re-cut at the place OCR cut it.
        # Synthetic group ids keep `split_oversized_run` unchanged, and the real block
        # ids are expanded back afterwards.
        gids = [f"g{i}" for i in range(len(groups))]
        parts = split_oversized_run(gids, [t for _, t in groups],
                                      measure=len, ceiling=split_chars)
        assert reconstructs(parts, gids), (
            f"source-unit split lost a group in {run.section_id}")
        for part in parts:
            unit_blocks: list[str] = []
            for gid in part.block_ids:
                for bid in groups[int(gid[1:])][0]:
                    if bid not in unit_blocks:
                        unit_blocks.append(bid)
            disambiguator = 0
            while True:
                uid = mint_unit_id(role=role, section_id=run.section_id,
                                   text=part.text, disambiguator=disambiguator)
                if uid not in minted:
                    break
                disambiguator += 1
            minted.add(uid)
            first = by_id[unit_blocks[0]]
            last = by_id[unit_blocks[-1]]
            units.append({
                "source_unit_id": uid,
                "discourse_role": role,
                "section_id": run.section_id,
                "source_order": len(units),
                "occurrence_index": order[unit_blocks[0]],
                "block_ids": unit_blocks,
                "constituent_source_block_ids": [by_id[b].get("source_block_id")
                                                 for b in unit_blocks],
                "source_line_start": first.get("line_no"),
                "source_line_end": last.get("line_no"),
                "text": part.text,
                "char_len": len(part.text),
                # --- what happened to this text, and why ---------------------
                "merge_operation": ("ocr_sentence_split_repair"
                                    if run.merged_pairs else "none"),
                "merged_pairs": [list(p) for p in run.merged_pairs],
                "merge_reason": (MERGE_REASON if run.merged_pairs else ""),
                "split_operation": ("none" if part.part_count == 1
                                    else "structural_oversize_split"),
                "split_seam": part.seam,
                "part_index": part.part_index,
                "part_count": part.part_count,
                "identity_disambiguator": disambiguator,
                "run_boundary_reason": run.boundary_reason,
                "short_unit_reason": run.short_unit_reason,
                "holds_a_list_with_its_introduction":
                    run.holds_a_list_with_its_introduction,
                # --- authority ------------------------------------------------
                "citable": True,
                "authority_status": "source",
                "is_semantic_evidence": True,
                "layer_version": SOURCE_UNIT_LAYER_VERSION,
            })
            for b in unit_blocks:
                # A block split by sentence seams appears in two parts; the FIRST part
                # claims it, and `part_index` says where the rest went.
                claimed.setdefault(b, uid)

    # --- 4. a disposition for EVERY block ----------------------------------
    dispositions: dict[str, dict[str, Any]] = {}
    for b in blocks:
        bid = str(b.get("block_id"))
        role = roles.get(bid, Role.ORDINARY_PROSE)
        if bid in claimed:
            dispositions[bid] = {"disposition": "source_unit", "role": role,
                                 "carrier": claimed[bid]}
        else:
            dispositions[bid] = {
                "disposition": "external_carrier", "role": role,
                "carrier": EXTERNAL_CARRIER.get(role, "unclassified")}
    return {"units": units, "merges": [d.to_dict() for d in merges],
            "merge_decisions": decisions, "dispositions": dispositions,
            "runs": len(runs)}


def _run_groups(run: "ProseRun", by_id: dict[str, dict[str, Any]],
                merge_by_pair: dict[tuple[str, str], "MergeDecision"],
                text_of: Callable[[dict[str, Any]], str], *, repair: bool
                ) -> list[tuple[list[str], str]]:
    """The run as ``(block_ids, text)`` groups, with OCR-severed sentences rejoined.

    A repaired pair collapses into ONE group, so every seam the splitter may use sits at
    a real boundary and the repair cannot be undone downstream.
    """
    out: list[tuple[list[str], str]] = []
    pend_ids: list[str] = []
    pend_texts: list[str] = []
    ids = [str(b) for b in run.block_ids]
    for i, bid in enumerate(ids):
        pend_ids.append(bid)
        pend_texts.append(text_of(by_id[bid]))
        nxt = ids[i + 1] if i + 1 < len(ids) else None
        d = merge_by_pair.get((bid, nxt)) if (repair and nxt) else None
        if d is not None and d.merged:
            continue
        out.append((list(pend_ids),
                    join_merged_text(pend_texts) if len(pend_texts) > 1
                    else pend_texts[0]))
        pend_ids, pend_texts = [], []
    if pend_ids:
        out.append((list(pend_ids), join_merged_text(pend_texts)))
    return out
