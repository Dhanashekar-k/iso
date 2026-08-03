"""Phase 1 — markdown tokenisation, classification and record parsing.

Heading recognition is by ISO clause pattern, NOT by '#' count: the OCR emits 0..9
hashes for real headings. A table, figure or paragraph boundary may start a new
chunk but must never reset the active section; only a real heading changes section
scope. Informative and normative text are disjoint populations, and a block joins
an open NOTE only on positive per-pair evidence — an undecidable case becomes
note_unresolved and belongs to neither population.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import platform
import re
import shutil
import sys
from datetime import datetime, timezone
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional, Sequence

# The full public surface, so `from .parsing import *` in pipeline.py and
# validation.py brings the private helpers too. Generated from the definitions
# below; it is not a curated list.
__all__ = [
    "ABBREVIATION_LINK_STATUS",
    "ABBREVIATION_SOURCE_SHAPES",
    "ABBREVIATION_STOPWORDS",
    "ABBREVIATION_TOKEN_RE",
    "ANNEX_REF_RE",
    "ANNEX_SUBCLAUSE_RE",
    "ATTR_RE",
    "BOILERPLATE_RE",
    "BOILERPLATE_RULES",
    "BOILERPLATE_RULE_IDS",
    "CALIBRATED_SOURCE_DIGEST",
    "CELL_RE",
    "CLAUSE_CUED_RE",
    "CLAUSE_ID_PART",
    "CLAUSE_ID_SHAPE_RE",
    "CLAUSE_LIST_TAIL_RE",
    "CLAUSE_PAREN_RE",
    "CLAUSE_REF_ACCEPTED_CLASSES",
    "CLAUSE_REF_CLASSES",
    "CLAUSE_REF_RESOLVED_CLASSES",
    "CLAUSE_REF_RULES",
    "CLAUSE_REF_TEXT_CLASSES",
    "COPYRIGHT_NOTICE_RE",
    "DECLARED_SOURCE_ABSENCE_WAIVERS",
    "DEFINIENS_STATUS_VALUES",
    "DIV_WRAP_RE",
    "EMITTED_ROW_ROLES",
    "ENTRY_BOUNDARY_STATUS_VALUES",
    "ENUM_ITEM_RE",
    "ESCAPED_BREAK_RE",
    "EXPECTED_OCR_SENTENCE_REPAIRS",
    "EXTERNAL_REF_RELATIONS",
    "EXTERNAL_STANDARD_FORWARD_RE",
    "EXTERNAL_STANDARD_RE",
    "FIGURE_CAPTION_RE",
    "FIGURE_OPEN_RE",
    "FIGURE_REF_RE",
    "GENERIC_REQUIREMENT_RE",
    "HASH_PREFIX_RE",
    "HEADER_CELL_MAX_CHARS",
    "HEADER_CELL_MAX_WORDS",
    "HEADER_MAP_PARTIAL",
    "HEADER_MAP_POSITIONAL",
    "HEADER_MAP_RESOLVED",
    "HEADER_MAP_UNRESOLVED",
    "HEADER_MAX_LEVELS",
    "HEADING_RE",
    "HTML_TAG_RE",
    "JsonlWriter",
    "MARKER_ONLY_RE",
    "MAX_BOILERPLATE_CHARS",
    "MAX_CAPTION_LOOKBACK",
    "MAX_CLAUSE_DEPTH",
    "MAX_FRAGMENT_BLOCK_GAP",
    "MAX_TERM_WORDS",
    "MAX_TOP_LEVEL_CLAUSE",
    "MAX_UNIT_CHARS",
    "MEASUREMENT_HAZARD_RE",
    "MEASUREMENT_UNIT_RE",
    "MdBlock",
    "NOTE_AMBIGUOUS_EVIDENCE",
    "NOTE_BOUNDARY_EVIDENCE",
    "NOTE_CONTINUATION_EVIDENCE",
    "NOTE_EXAMPLE_RE",
    "NOTE_MARKER_RE",
    "NUMBER_TOKEN_RE",
    "OID_HAZARD_RE",
    "OWNERSHIP_NO_DEFINITION",
    "OWNERSHIP_OWNED",
    "OWNERSHIP_STATUS_VALUES",
    "OWNERSHIP_UNRESOLVED_CONFLICT",
    "PAGE_NUMBER_RE",
    "PARTIAL_REQ_RES",
    "PERMISSION_NOTICE_RE",
    "PUBLICATION_FURNITURE_RE",
    "PURE_INT_RE",
    "REQ_DEF_RE",
    "RESOLUTION_INVALID",
    "RESOLUTION_UNRESOLVED",
    "RESOLUTION_WAIVED",
    "ROW_ROLES",
    "ROW_ROLE_DATA",
    "ROW_ROLE_HEADER",
    "ROW_ROLE_IGNORED",
    "ROW_ROLE_UNRESOLVED",
    "RUNNING_HEADER_RE",
    "SECTION_SOURCE_FALLBACK",
    "SECTION_SOURCE_NORMATIVE_UNIT",
    "SECTION_SOURCE_TABLE_ROW",
    "SECTION_SOURCE_UNRESOLVED",
    "SECTION_SOURCE_VALUES",
    "SENTENCE_START_RE",
    "SEPARATOR_RE",
    "Section",
    "TABLE_ATTR_CAPTION_RE",
    "TABLE_ATTR_SUMMARY_RE",
    "TABLE_CAPTION_RE",
    "TABLE_OPEN_TAG_RE",
    "TABLE_REF_RE",
    "TERMINAL_PUNCT_RE",
    "TERM_STATUS_VALUES",
    "TR_RE",
    "UNRESOLVED_ID_PREFIX",
    "VERSION_CONTEXT_RE",
    "VERSION_HAZARD_RE",
    "WHITESPACE_RE",
    "_DIRECTIVE_CLAUSE_CUE",
    "_EXPLICIT_CLAUSE_CUE",
    "_RAW_TARGET",
    "_artifact_kind",
    "_clause_reference_class",
    "_clean_html_cell",
    "_combine_header_rows",
    "_definition_status",
    "_emit_figure",
    "_emit_paragraph",
    "_execution_timestamp",
    "_expand_html_rows",
    "_first_number",
    "_is_label_cell",
    "_is_label_row",
    "_modal_width",
    "_norm_body",
    "_num_only",
    "_parse_html_rows",
    "_record_note_segment",
    "_row_span_flags",
    "_span_body",
    "_strip_leading_marker",
    "_structural_role",
    "analyze_table_fragment",
    "assemble_prose_spans",
    "assign_sections",
    "classify_boilerplate",
    "classify_definiens_status",
    "classify_duplicate_bodies",
    "classify_entry_boundary",
    "classify_heading",
    "classify_note_continuations",
    "classify_term_status",
    "clause_level",
    "extract_annex_refs",
    "extract_clause_reference_occurrences",
    "extract_clause_refs",
    "extract_figure_refs",
    "extract_requirement_refs",
    "extract_table_refs",
    "looks_like_alias_token",
    "looks_like_term_title",
    "map_cells_by_header",
    "norm_text",
    "normalise_definition_key",
    "note_continuation_evidence",
    "parent_clause_id",
    "parse_abbreviation_line",
    "parse_abbreviation_pair",
    "parse_caption_number",
    "parse_markdown_table",
    "parse_note_marker",
    "requirement_definition_num",
    "resolve_header_keys",
    "resolve_requirement_section",
    "slugify",
    "strip_hashes",
    "tokenize",
    "unwrap_div",
]

# ---------------------------------------------------------------------------
# Self-contained helpers (regex extraction + HTML-table parsing + JSONL writer).
# ---------------------------------------------------------------------------

WHITESPACE_RE = re.compile(r"\s+")
GENERIC_REQUIREMENT_RE = re.compile(r"\bV2G20-(\d{3,5})\b")
PARTIAL_REQ_RES = [
    re.compile(r"\bG20-(\d{3,5})\]"),
    re.compile(r"\b20-(\d{3,5})\]"),
    re.compile(r"\b0-(\d{3,5})\]"),
    re.compile(r"(?<![\d-])(\d{4,5})\]"),
]
# A requirement DEFINITION marker: a line whose first non-space content (after any
# OCR '#') is the bracketed id. This mirrors phase_2.extract.REQ_START_RE so the
# two phases agree on what "a definition" is, but Phase 1 owns the detection.
REQ_DEF_RE = re.compile(r"^\s*#*\s*\[V2G20-(\d{1,4})\]")
FIGURE_CAPTION_RE = re.compile(r"^(figure|fig\.?|image)\s+([\dA-Z][\dA-Z.]*)\s*[—–\-:]\s*(.+)$", re.IGNORECASE)
TABLE_CAPTION_RE = re.compile(r"^table\s+([\dA-Z][\dA-Z.]*)\s*[—–\-:]\s*(.+)$", re.IGNORECASE)
FIGURE_REF_RE = re.compile(r"\b(?:figure|fig\.?|image)\s+([A-Z]?\d+(?:\.\d+)*)\b", re.IGNORECASE)
TABLE_REF_RE = re.compile(r"\btable\s+([A-Z]?\d+(?:\.\d+)*)\b", re.IGNORECASE)
ANNEX_REF_RE = re.compile(r"\b(?:annex)\s+([A-Z])\b", re.IGNORECASE)
NOTE_EXAMPLE_RE = re.compile(r"^\s*(NOTE\b|EXAMPLE\b)", re.IGNORECASE)
SEPARATOR_RE = re.compile(r"^\s*[-:]+\s*$")
TR_RE = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.IGNORECASE | re.DOTALL)
CELL_RE = re.compile(r"<(td|th)\b([^>]*)>(.*?)</\1>", re.IGNORECASE | re.DOTALL)
ATTR_RE = re.compile(r"(colspan|rowspan)\s*=\s*[\"\']?(\d+)", re.IGNORECASE)

# Retrieval-unit size budget (chars). Units above this that are NOT a single
# atomic block are a validation failure (see P1-CHUNK). One block bigger than the
# budget stays whole (lossless) but is flagged oversize.
MAX_UNIT_CHARS = 4000

#: Package D: the number of OCR sentence splits the calibrated rule accepts on the
#: AUTHORITATIVE corpus. PINNED, never a floor -- see
#: `ocr_sentence_repair_matches_the_calibration`.
#:
#: The pin is a fact about ONE input, so it is keyed to that input's digest. A synthetic
#: five-line fixture legitimately has 0 OCR repairs, and a gate that failed such a build
#: would be asserting a property of the corpus against a document that is not it. On any
#: other input the gate publishes the observed count non-critically instead, which keeps
#: the number visible without pretending it was calibrated.
CALIBRATED_SOURCE_DIGEST = (
    "sha256:d82fbfb2e3ca41d4a507a9f3d5c1622629cb858e41233f62a6e335c645f87f8d")
EXPECTED_OCR_SENTENCE_REPAIRS = 16

# --- normative-unit assembly (deterministic ownership-window state machine) ---
# A prose requirement OWNS every ordinary text block that follows its line-leading
# definition until a HARD STRUCTURAL boundary: (1) the next line-leading prose
# definition, (2) a section/subsection heading, (3) a section change, (4) end of
# document. Punctuation, paragraph breaks and character length are NEVER boundaries.
# Tables/figures are skipped (kept as independent entities) WITHOUT closing the
# requirement; NOTE and EXAMPLE blocks are attached as typed side context and are
# NEVER merged into normative_text.
MARKER_ONLY_RE = re.compile(r"^\s*#*\s*\[V2G20-\d{1,4}\]\s*$")

# ---------------------------------------------------------------------------
# Pass 3 -- requirement section-association contract
# ---------------------------------------------------------------------------
# Eight requirements are defined inside table rows and therefore have no ordinary
# text-unit ownership. The section a requirement belongs to is resolved by ONE
# declared precedence, recorded on the record, and never inferred from a citation:
#
#   1. SECTION_SOURCE_NORMATIVE_UNIT  the owning section of the assembled normative
#                                     unit (prose definition + its ownership window)
#   2. SECTION_SOURCE_TABLE_ROW       the source section of the defining table row
#   3. SECTION_SOURCE_FALLBACK        documented fallback: the section of the earliest
#                                     *defining* occurrence when the chosen definition
#                                     carries none (never a referencing occurrence)
#   4. SECTION_SOURCE_UNRESOLVED      no defining occurrence resolves to a section
#
# A reference-only requirement is UNRESOLVED by construction. Reading a section off
# the earliest block that merely *cites* the id is precisely the bug this contract
# exists to make impossible.
#
# PACKAGE D (2026-07-31) REMOVED A TIER THAT COULD NEVER FIRE. There used to be a
# precedence 3, `phase1_text_unit`: "the section of the retrieval unit containing the
# authoritative definition block". It reported 0 in every build, and not because the
# corpus never needed it -- because it was UNREACHABLE. The map it consulted was built
# as `{block_id: block.section_id}`, and the candidate it was a fallback for carries
# that same `block.section_id`. So whenever the map had a section, precedence 1 had
# already fired on the identical value, and whenever precedence 1 had none, neither did
# the map. A branch that cannot execute is not a safety net; it is a claim about
# robustness that no input can test. It is deleted rather than renamed, and
# `test_requirement_section_contract` pins the four remaining tiers.
def _execution_timestamp() -> str:
    """Wall clock for the NON-canonical execution log only.

    Honours ``SOURCE_DATE_EPOCH`` so a reproducible-build environment can pin even
    the operational record. No canonical artifact reads this value.
    """
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    if epoch and epoch.strip().isdigit():
        return datetime.fromtimestamp(int(epoch.strip()), tz=timezone.utc).isoformat()
    return datetime.now(timezone.utc).isoformat()


SECTION_SOURCE_NORMATIVE_UNIT = "phase1_normative_unit"
SECTION_SOURCE_TABLE_ROW = "phase1_table_row"
SECTION_SOURCE_FALLBACK = "phase1_documented_fallback"
SECTION_SOURCE_UNRESOLVED = "unresolved"

SECTION_SOURCE_VALUES = (
    SECTION_SOURCE_NORMATIVE_UNIT, SECTION_SOURCE_TABLE_ROW,
    SECTION_SOURCE_FALLBACK, SECTION_SOURCE_UNRESOLVED,
)

# ownership_status is orthogonal to section_source: it says whether a canonical
# defining occurrence was selected at all.
OWNERSHIP_OWNED = "owned"
OWNERSHIP_UNRESOLVED_CONFLICT = "unresolved_conflict"
OWNERSHIP_NO_DEFINITION = "no_definition"
OWNERSHIP_STATUS_VALUES = (OWNERSHIP_OWNED, OWNERSHIP_UNRESOLVED_CONFLICT,
                           OWNERSHIP_NO_DEFINITION)


def resolve_requirement_section(*, role_status: str, chosen: Optional[dict[str, Any]],
                                candidates: Sequence[dict[str, Any]],
                                ) -> dict[str, Any]:
    """Apply the declared section-association precedence to one requirement.

    Returns the association block published on the requirement record, its node and its
    normative unit. Four tiers; see the module header for the one that was deleted and
    why it could never have fired.
    """
    if role_status != "defined":
        return {"section_id": None, "section_source": SECTION_SOURCE_UNRESOLVED,
                "section_association_rule": 4, "source_artifact_id": None,
                "source_artifact_kind": None, "ownership_status": OWNERSHIP_NO_DEFINITION,
                "section_association_reason": "reference_only: no defining occurrence"}
    if chosen is None:
        # materially conflicting duplicate definitions: refusing to pick a body also
        # means refusing to pick its section.
        return {"section_id": None, "section_source": SECTION_SOURCE_UNRESOLVED,
                "section_association_rule": 4,
                "source_artifact_id": None, "source_artifact_kind": None,
                "ownership_status": OWNERSHIP_UNRESOLVED_CONFLICT,
                "section_association_reason":
                    "materially conflicting definitions: no authoritative occurrence"}

    artifact_id = chosen.get("block_id")
    if chosen["kind"] == "table_row":
        if chosen.get("section_id"):
            return {"section_id": chosen["section_id"],
                    "section_source": SECTION_SOURCE_TABLE_ROW,
                    "section_association_rule": 2,
                    "source_artifact_id": artifact_id, "source_artifact_kind": "table_row",
                    "ownership_status": OWNERSHIP_OWNED,
                    "section_association_reason":
                        "defining table row carries its own source section"}
    elif chosen.get("section_id"):
        return {"section_id": chosen["section_id"],
                "section_source": SECTION_SOURCE_NORMATIVE_UNIT,
                "section_association_rule": 1,
                "source_artifact_id": artifact_id, "source_artifact_kind": "block",
                "ownership_status": OWNERSHIP_OWNED,
                "section_association_reason": "owning section of the normative unit"}

    # 3. documented fallback: earliest OTHER defining occurrence that has a section
    for cand in candidates:
        if cand is chosen or not cand.get("section_id"):
            continue
        return {"section_id": cand["section_id"], "section_source": SECTION_SOURCE_FALLBACK,
                "section_association_rule": 3,
                "source_artifact_id": cand.get("block_id"),
                "source_artifact_kind": ("table_row" if cand["kind"] == "table_row"
                                         else "block"),
                "ownership_status": OWNERSHIP_OWNED,
                "section_association_reason":
                    "documented fallback: earliest other DEFINING occurrence with a "
                    "section (never a citation)"}

    return {"section_id": None, "section_source": SECTION_SOURCE_UNRESOLVED,
            "section_association_rule": 4,
            "source_artifact_id": artifact_id,
            "source_artifact_kind": ("table_row" if chosen["kind"] == "table_row"
                                     else "block"),
            "ownership_status": OWNERSHIP_OWNED,
            "section_association_reason":
                "authoritative definition exists but no defining occurrence resolves "
                "to a section"}


# ---------------------------------------------------------------------------
# Pass 2 / B -- publication boilerplate classification
# ---------------------------------------------------------------------------
# Page furniture that the OCR left inline. These blocks stay in the LOSSLESS source
# layer (blocks.jsonl keeps `text` and `raw_text` verbatim) but are excluded from
# every SEMANTIC layer: normative bodies, definitions, retrieval units, table content
# and the citation index. The decision is carried by ONE block predicate,
# `is_semantic_evidence`, and the rule that made it, `boilerplate_rule`.
# A copyright notice needs an actual copyright MARKER. An earlier draft accepted
# "ISO <4 digits>" as a copyright year and swallowed the clause-2 normative
# references ("ISO 3780, Road vehicles ...") -- exactly the over-reach this pass has
# to avoid, so the marker is now mandatory.
COPYRIGHT_NOTICE_RE = re.compile(
    r"Copying\s+not\s+permitted|©\s*ISO|\(c\)\s*ISO|Copyright\s*©|"
    r"All\s+rights\s+reserved", re.IGNORECASE)
PERMISSION_NOTICE_RE = re.compile(r"Copied\s+with\s+the\s+permission", re.IGNORECASE)
# A running header carries the part number AND the ISO edition marker "(E)". Both are
# required so a bare standard designator in the bibliography is never mistaken for
# page furniture.
RUNNING_HEADER_RE = re.compile(
    r"^ISO(?:/IEC)?(?:/[A-Z]{2,4})?\s*\d{3,6}(?:-\d+)+(?::\d{4})?\s*\([A-Z]\)$",
    re.IGNORECASE)
PAGE_NUMBER_RE = re.compile(r"^\d{1,4}$")
PUBLICATION_FURNITURE_RE = re.compile(
    r"^(?:ICS\s+[\d.]+|Price\s+based\s+on\s+\d+\s+pages?)$", re.IGNORECASE)
# Ordered: the first matching rule names the classification. A block is boilerplate
# ONLY if the whole block is furniture -- a notice never shares a block with
# normative prose in this source, and a partial match must never discard content.
BOILERPLATE_RULES: tuple[tuple[str, Any], ...] = (
    ("permission_notice", PERMISSION_NOTICE_RE),
    ("copyright_notice", COPYRIGHT_NOTICE_RE),
    ("running_header", RUNNING_HEADER_RE),
    ("page_number", PAGE_NUMBER_RE),
    ("publication_furniture", PUBLICATION_FURNITURE_RE),
)
BOILERPLATE_RULE_IDS = frozenset(name for name, _ in BOILERPLATE_RULES)
# A furniture block is short. This bound is what stops a normative paragraph that
# merely contains the word "reserved" from being reclassified.
MAX_BOILERPLATE_CHARS = 220


def classify_boilerplate(text: Any) -> Optional[str]:
    """Return the boilerplate rule id for ``text``, else None.

    Deterministic and whole-block: a block qualifies only if it is short AND carries
    no requirement marker. Nothing is deleted -- the caller keeps the raw text and
    only withholds the block from the semantic layers."""
    t = norm_text(text)
    if not t or len(t) > MAX_BOILERPLATE_CHARS:
        return None
    if REQ_DEF_RE.match(t) or GENERIC_REQUIREMENT_RE.search(t):
        return None
    for name, pattern in BOILERPLATE_RULES:
        if pattern.search(t) if name in {"permission_notice", "copyright_notice"} \
                else pattern.match(t):
            return name
    return None


# ---------------------------------------------------------------------------
# Pass 2 / A -- NOTE / EXAMPLE boundary evidence
# ---------------------------------------------------------------------------
# A block joins an OPEN note only with EXPLICIT boundary evidence. There is no
# open-ended flag: each hop is justified on its own, and an undecidable block is
# retained with an *unresolved association* rather than being merged into either
# population.
NOTE_MARKER_RE = re.compile(
    r"^\s*(NOTE|EXAMPLE)\s*(\d{1,2})?\s*(?:[-—–:.]\s*)?(.*)$",
    re.IGNORECASE | re.DOTALL)
# Terminal punctuation = the note is a complete utterance.
TERMINAL_PUNCT_RE = re.compile(r"[.!?;:][\"'”’)\]]?\s*$")
# A block that CAN start a sentence.
SENTENCE_START_RE = re.compile(r"^\s*(?:[A-Z0-9\"'“\[<(]|—)")
# A list item continues whatever introduced it -- which may be the note or an
# enumeration opened before it. Undecidable by construction.
ENUM_ITEM_RE = re.compile(r"^\s*(?:[a-z]\)|\d{1,2}\)|\([a-z0-9]{1,3}\)|[-—–•])\s")

NOTE_CONTINUATION_EVIDENCE = frozenset({
    "marker_only_note_body",
    "mid_sentence_truncation",
    "mid_sentence_truncation_across_artifact",
})
NOTE_AMBIGUOUS_EVIDENCE = frozenset({
    "enumeration_after_note",
    "truncated_note_followed_by_sentence",
})
NOTE_BOUNDARY_EVIDENCE = frozenset({"sentence_boundary"})


def parse_note_marker(text: Any) -> Optional[tuple[str, Optional[str], str]]:
    """``('note'|'example', number|None, body)`` if ``text`` opens a NOTE/EXAMPLE."""
    m = NOTE_MARKER_RE.match(str(text or ""))
    if not m:
        return None
    kind = "example" if m.group(1).upper() == "EXAMPLE" else "note"
    return kind, m.group(2), norm_text(m.group(3))


def note_continuation_evidence(open_note_text: str, marker_only: bool,
                               candidate_text: str, *,
                               artifact_between: bool = False) -> tuple[str, str]:
    """Decide whether ``candidate_text`` continues the open note.

    Returns ``(verdict, evidence)`` where verdict is ``continuation`` /
    ``ambiguous`` / ``boundary`` and evidence names the rule. The rules are ordered
    strongest-first and every one of them is positive evidence about THIS pair of
    blocks -- never "a note was open earlier"."""
    note = norm_text(open_note_text)
    cand = norm_text(candidate_text)
    if marker_only:
        # A marker with no body of its own cannot be a complete note; the following
        # block IS the body. Strongest available evidence.
        return "continuation", "marker_only_note_body"
    unterminated = not TERMINAL_PUNCT_RE.search(note)
    if ENUM_ITEM_RE.match(cand):
        return "ambiguous", "enumeration_after_note"
    if unterminated and not SENTENCE_START_RE.match(cand):
        return ("continuation",
                "mid_sentence_truncation_across_artifact" if artifact_between
                else "mid_sentence_truncation")
    if unterminated:
        return "ambiguous", "truncated_note_followed_by_sentence"
    return "boundary", "sentence_boundary"


def classify_note_continuations(blocks: list["MdBlock"]) -> dict[str, int]:
    """Single document-order pass assigning every text block its informative role.

    Mutates ``discourse_role`` / ``extras`` so that EVERY later stage (spans,
    retrieval units, definitions) sees one consistent decision. Roles assigned:

    * ``note`` / ``example`` with ``note_role='marker'``      -- opens the note
    * ``note`` / ``example`` with ``note_role='continuation'`` -- evidenced body
    * ``note_unresolved``                                      -- undecidable, kept
      separate with an explicit association and excluded from both populations
    """
    stats = {"continuations": 0, "unresolved": 0, "markers": 0}
    open_note: Optional[dict[str, Any]] = None
    for b in blocks:
        if b.label == "paragraph_title":
            open_note = None
            continue
        if b.discourse_role == "boilerplate":
            continue                       # furniture never closes a note
        if b.label in {"table", "image_description", "table_title", "figure_title"}:
            if open_note is not None:
                open_note["artifact_between"] = True
            continue
        if b.label != "text":
            open_note = None
            continue
        if b.requirement_defs:             # a requirement marker is a hard boundary
            open_note = None
            continue
        marker = parse_note_marker(b.text) if b.discourse_role in {"note", "example"} else None
        if marker is not None:
            kind, number, body = marker
            b.extras["note_role"] = "marker"
            b.extras["note_marker"] = "EXAMPLE" if kind == "example" else "NOTE"
            b.extras["note_number"] = number
            stats["markers"] += 1
            open_note = {"kind": kind, "number": number, "anchor": b.node_id,
                         "text": b.text, "marker_only": not body,
                         "artifact_between": False}
            continue
        if open_note is None:
            continue
        # A section change is bounded by the heading block handled above: in this
        # format a section can only open at a `paragraph_title`, so the heading
        # boundary IS the section boundary. No separate check is needed (and this
        # pass runs before `assign_sections`, so none is available).
        verdict, evidence = note_continuation_evidence(
            open_note["text"], open_note["marker_only"], b.text,
            artifact_between=open_note["artifact_between"])
        if verdict == "continuation":
            b.discourse_role = open_note["kind"]
            b.extras["note_role"] = "continuation"
            b.extras["note_of_block_id"] = open_note["anchor"]
            b.extras["note_boundary_evidence"] = evidence
            stats["continuations"] += 1
            # the chain may extend, but only on fresh evidence for the next pair
            open_note = {**open_note, "text": b.text, "marker_only": False,
                         "artifact_between": False}
        elif verdict == "ambiguous":
            b.discourse_role = "note_unresolved"
            b.extras["unresolved_note_association"] = {
                "note_block_id": open_note["anchor"],
                "note_kind": open_note["kind"], "reason": evidence}
            b.extras["note_boundary_evidence"] = evidence
            stats["unresolved"] += 1
            open_note = None
        else:
            b.extras["note_boundary_evidence"] = evidence
            open_note = None
    return stats


# ---------------------------------------------------------------------------
# Pass 2 / C -- internal clause cross-references
# ---------------------------------------------------------------------------
# ISO 15118-20 almost never writes "Clause 8.3.5.3.8"; it writes "refer to
# 8.3.5.3.8", "as defined in 8.3.5.2.2", "(3.21)". Recall comes from the cue set the
# source actually uses; precision comes from NAMED rejection rules, and every
# candidate -- accepted or rejected -- becomes an auditable occurrence record.
_EXPLICIT_CLAUSE_CUE = r"(?:clause|subclause|section)s?"
_DIRECTIVE_CLAUSE_CUE = (
    r"(?:refer(?:s|red|ring)?\s+to|see|"
    r"(?:as\s+)?(?:defined|specified|described|detailed|listed|given|explained|"
    r"introduced)\s+in|according\s+to|in\s+accordance\s+with|as\s+per)")
# The target capture is deliberately permissive so OCR-damaged shapes are RECORDED
# as malformed instead of vanishing.
_RAW_TARGET = r"\d[\d.]{0,39}"
CLAUSE_CUED_RE = re.compile(
    rf"\b({_EXPLICIT_CLAUSE_CUE}|{_DIRECTIVE_CLAUSE_CUE})\s+({_RAW_TARGET})", re.IGNORECASE)
CLAUSE_LIST_TAIL_RE = re.compile(rf"^\s*(?:,\s*(?:and\s+)?|\s+and\s+|\s+or\s+)({_RAW_TARGET})")
CLAUSE_PAREN_RE = re.compile(r"\(\s*(\d{1,2}(?:\.\d{1,3}){1,6})\s*\)")
CLAUSE_ID_SHAPE_RE = re.compile(r"^\d{1,2}(?:\.\d{1,3})*$")
# The literal two-character escapes the OCR left inside raw table HTML.
ESCAPED_BREAK_RE = re.compile(r"\\[nrt]")
MAX_CLAUSE_DEPTH = 7
# --- named precision guards ---
VERSION_CONTEXT_RE = re.compile(
    r"\b(?:TLS|DTLS|SSL|HTTP|HTTPS|IPv|EXI|XML|SOAP|USB|Bluetooth|"
    r"version|Version|rev\.?|Rev\.?|v)\s*$")
VERSION_HAZARD_RE = re.compile(
    r"\b(?:TLS|DTLS|SSL|HTTP|HTTPS|IPv|EXI|XML|SOAP|USB|Bluetooth|version|rev\.?)"
    r"\s+(\d{1,2}(?:\.\d{1,3})+)\b", re.IGNORECASE)
MEASUREMENT_UNIT_RE = re.compile(
    r"^\s*(?:kWh|kW|MW|Wh|kV|mV|kHz|MHz|Hz|ms|us|µs|ns|kg|mm|cm|km|°C|Ohm|Ω|"
    r"V|A|W|s|m|%)\b")
MEASUREMENT_HAZARD_RE = re.compile(
    r"\b(\d{1,3}(?:\.\d{1,3})+)\s*(?:kWh|kW|MW|Wh|kV|mV|kHz|MHz|Hz|ms|us|µs|ns|kg|"
    r"mm|cm|km|°C|Ohm|Ω|V|A|W|s|m|%)\b")
OID_HAZARD_RE = re.compile(r"\b(\d{1,3}(?:\.\d{1,4}){4,})\b")
# An external-standard designator AFTER the number ("5.2.1.2 of NIST SP 800-38D").
EXTERNAL_STANDARD_FORWARD_RE = re.compile(
    r"^\s*(?:of|in|from)\s+(?:the\s+)?(ISO/IEC|ISO|IEC|IETF|NIST|ANSI|SAE|CEN|CENELEC|"
    r"EN|DIN|UL|RFC|BSI|JIS|W3C|IEEE)\b")

CLAUSE_REF_RULES = frozenset({"explicit_keyword", "directive_cue", "cued_list",
                              "parenthesised", "hazard_scan"})
CLAUSE_REF_TEXT_CLASSES = frozenset({
    "internal_candidate", "external_standard", "out_of_clause_space",
    "ambiguous_numeric", "malformed", "version_number", "measurement",
    "object_identifier"})
# Classes resolved by the builder once the section table is known.
CLAUSE_REF_RESOLVED_CLASSES = frozenset({"internal_resolved", "internal_absent"})
CLAUSE_REF_CLASSES = CLAUSE_REF_TEXT_CLASSES | CLAUSE_REF_RESOLVED_CLASSES
CLAUSE_REF_ACCEPTED_CLASSES = frozenset({
    "internal_candidate", "internal_resolved", "internal_absent",
    "external_standard", "out_of_clause_space"})


def _clause_reference_class(raw_target: str, cue: str, before: str, after: str,
                            rule: str = "directive_cue"
                            ) -> tuple[str, str, Optional[str]]:
    """Classify one clause-reference candidate from TEXT EVIDENCE ONLY.

    Returns ``(reference_class, normalised_target, external_standard_context)``.
    Ordered strongest-signal-first so each verdict names exactly one reason."""
    norm = raw_target.strip().rstrip(".")
    parts = norm.split(".")
    explicit = bool(re.match(_EXPLICIT_CLAUSE_CUE, cue or "", re.IGNORECASE))
    # 1. object identifier: an OID always starts on arc 0/1/2 and is deep. Requiring
    # the arc is what stops OCR-concatenated clause ids ("3.5.3.208.3.5.3.19") from
    # being excused as OIDs instead of being reported as malformed.
    if parts[0] in {"0", "1", "2"} and len(parts) >= 5 \
            and all(p.isdigit() for p in parts) \
            and (len(parts) >= 6 or any(int(p) > 99 for p in parts)):
        return "object_identifier", norm, None
    # 2. OCR damage / impossible shape
    if ".." in raw_target or not CLAUSE_ID_SHAPE_RE.match(norm) \
            or len(parts) > MAX_CLAUSE_DEPTH:
        return "malformed", norm, None
    # 3. a magnitude with a unit is a value, not a clause
    if MEASUREMENT_UNIT_RE.match(after):
        return "measurement", norm, None
    # 4. a protocol/document version. NOT applied to the parenthesised form: this
    # source writes internal cross-references as "EXI (7.9.1)" / "TLS (7.7.3)", and a
    # version is never parenthesised, so the preceding acronym is not evidence there.
    if rule != "parenthesised" and VERSION_CONTEXT_RE.search(before):
        return "version_number", norm, None
    # 5. a citation qualified by another standard's designator (either side)
    fwd = EXTERNAL_STANDARD_FORWARD_RE.match(after)
    back = EXTERNAL_STANDARD_RE.search(before)
    if fwd or back:
        return "external_standard", norm, (fwd.group(1) if fwd else back.group(1))
    # 6. outside this document's clause numbering space
    if parts[0].isdigit() and int(parts[0]) > MAX_TOP_LEVEL_CLAUSE:
        return "out_of_clause_space", norm, None
    # 7. a bare integer is a clause only when the word "clause" says so
    if len(parts) == 1 and not explicit:
        return "ambiguous_numeric", norm, None
    return "internal_candidate", norm, None


def extract_clause_reference_occurrences(text: Any) -> list[dict[str, Any]]:
    """Every clause-reference CANDIDATE in ``text`` as an auditable occurrence.

    Text-level only: ``reference_class`` is ``internal_candidate`` for shapes that
    survive every precision guard; the builder resolves those against the section
    table. Occurrences are returned in source order and never deduplicated -- each
    citation is a distinct fact."""
    src = norm_text(text)
    if not src:
        return []
    # Table cells arrive as raw HTML in which the OCR encoded line breaks as the
    # two-character escape ``\n``. Those separate a cue from its target
    # ("refer to\n8.3.5.3.8") in ~40% of the source's clause citations, so the escape
    # is treated as whitespace for MATCHING. Each escape becomes exactly two spaces,
    # so every character offset -- and therefore every verbatim `matched_text` slice
    # taken from the untouched text -- is preserved.
    scan = ESCAPED_BREAK_RE.sub("  ", src)
    occ: list[dict[str, Any]] = []
    claimed: list[tuple[int, int]] = []

    def _add(rule: str, start: int, end: int, raw_target: str, cue: str) -> None:
        # a greedy target capture may have swallowed the sentence-ending period;
        # give it back so `matched_text` is the citation and nothing more
        trailing = len(raw_target) - len(raw_target.rstrip("."))
        if trailing and not raw_target.rstrip(".").endswith("."):
            end -= trailing
            raw_target = raw_target.rstrip(".")
        before, after = scan[:start], scan[end:]
        cls, norm, ext = _clause_reference_class(raw_target, cue, before, after, rule)
        occ.append({
            "rule": rule,
            "matched_text": src[start:end],
            "char_offset": start,
            "target_raw": raw_target,
            "target_clause": norm,
            "reference_class": cls,
            "external_standard_context": ext,
            "status": ("accepted" if cls in CLAUSE_REF_ACCEPTED_CLASSES else "rejected"),
        })
        claimed.append((start, end))

    for m in CLAUSE_CUED_RE.finditer(scan):
        cue, raw = m.group(1), m.group(2)
        rule = ("explicit_keyword"
                if re.match(_EXPLICIT_CLAUSE_CUE, cue, re.IGNORECASE) else "directive_cue")
        _add(rule, m.start(), m.end(), raw, cue)
        # a cued list continues the same citation: "refer to 8.3.5.3.8, 8.3.5.2.2 and 8.6.6"
        pos = m.end()
        while True:
            tail = CLAUSE_LIST_TAIL_RE.match(scan[pos:])
            if not tail:
                break
            _add("cued_list", pos + tail.start(1), pos + tail.end(1), tail.group(1), cue)
            pos += tail.end()
    for m in CLAUSE_PAREN_RE.finditer(scan):
        _add("parenthesised", m.start(), m.end(), m.group(1), "")
    # --- hazard scan: record the numerics we DECLINE, so precision is auditable ---
    for pattern, forced in ((VERSION_HAZARD_RE, "version_number"),
                            (MEASUREMENT_HAZARD_RE, "measurement"),
                            (OID_HAZARD_RE, "object_identifier")):
        for m in pattern.finditer(scan):
            s, e = m.start(1), m.end(1)
            if any(cs <= s and e <= ce for cs, ce in claimed):
                continue
            if forced == "object_identifier":
                _parts = m.group(1).split(".")
                # an OID always starts on arc 0/1/2; anything else that is merely
                # deep is OCR damage and must not be excused as an identifier
                if _parts[0] not in {"0", "1", "2"} or not any(
                        int(p) > 99 for p in _parts if p.isdigit()):
                    continue
            occ.append({
                "rule": "hazard_scan", "matched_text": m.group(0),
                "char_offset": m.start(), "target_raw": m.group(1),
                "target_clause": m.group(1).rstrip("."),
                "reference_class": forced, "external_standard_context": None,
                "status": "rejected",
            })
    occ.sort(key=lambda o: (o["char_offset"], o["rule"]))
    return occ


def _strip_leading_marker(text: str) -> str:
    return re.sub(r"^\s*#*\s*\[V2G20-\d{1,4}\]\s*", "", text or "").strip()


def _norm_body(text: str) -> str:
    """Marker-stripped, whitespace-collapsed, case-folded body used ONLY for
    duplicate comparison (never stored)."""
    return WHITESPACE_RE.sub(" ", _strip_leading_marker(text or "")).strip().casefold()


def _structural_role(b: "MdBlock") -> str:
    """Deterministic source role driving the ownership-window state machine.
    Roles: heading | prose_def | artifact | note | example | text |
    note_unresolved | boilerplate | other.

    ``note`` / ``example`` cover BOTH the marker block and any block the
    Pass-2 evidence rules attached to it; ``note_unresolved`` and ``boilerplate``
    are retained but belong to no normative body."""
    label = b.label
    if label == "paragraph_title":
        return "heading"
    if label in {"table", "image_description", "table_title", "figure_title"}:
        return "artifact"
    if label == "text":
        if b.discourse_role == "boilerplate":
            return "boilerplate"
        if b.requirement_defs:
            return "prose_def"
        if b.discourse_role == "note":
            return "note"
        if b.discourse_role == "example":
            return "example"
        if b.discourse_role == "note_unresolved":
            return "note_unresolved"
        if b.discourse_role == "normative":
            return "text"
    return "other"


def _artifact_kind(b: "MdBlock") -> str:
    return {"table": "table", "image_description": "figure",
            "table_title": "table_caption",
            "figure_title": "figure_caption"}.get(b.label, "artifact")


def _record_note_segment(active: dict[str, Any], b: "MdBlock", role: str) -> None:
    """Group a note marker with the blocks the Pass-2 evidence rules attached to it,
    so the association is a first-class provenance record and not just membership of
    a flat id list."""
    if b.extras.get("note_role") == "continuation":
        anchor = b.extras.get("note_of_block_id")
        for seg in active["note_segments"]:
            if seg["note_block_id"] == anchor:
                seg["block_ids"].append(b.node_id)
                seg["text"] = norm_text(seg["text"] + " " + b.text)
                seg["evidence"].append(b.extras.get("note_boundary_evidence"))
                return
    active["note_segments"].append({
        "note_block_id": b.node_id, "kind": role,
        "marker": b.extras.get("note_marker"), "number": b.extras.get("note_number"),
        "block_ids": [b.node_id], "text": norm_text(b.text), "evidence": [],
    })


def assemble_prose_spans(blocks: list["MdBlock"]) -> list[dict[str, Any]]:
    """Single document-order pass. Emits one ownership SPAN per line-leading prose
    requirement definition. A span collects: ordered normative text segments
    (anchor + continuations), associated NOTE / EXAMPLE block ids, and the table/
    figure entities encountered while the requirement was active. The span closes
    ONLY at a hard structural boundary, recorded in ``boundary_reason``. No
    requirement-specific values are used; behaviour is purely structural."""
    spans: list[dict[str, Any]] = []
    active: Optional[dict[str, Any]] = None

    def _close(reason: str) -> None:
        nonlocal active
        if active is not None:
            active["boundary_reason"] = reason
            spans.append(active)
            active = None

    for b in blocks:
        role = _structural_role(b)
        if role == "heading":                                # (2) heading boundary
            _close("heading")
            continue
        if active is not None and b.section_id != active["section_id"]:
            _close("section_change")                         # (3) section change
        if role == "prose_def":                              # (1) next prose def
            _close("next_requirement")
            active = {
                "requirement_id": b.requirement_defs[0],
                "anchor_block_id": b.node_id,
                "anchor_line_no": b.line_no,
                "section_id": b.section_id,
                "anchor_marker_only": bool(MARKER_ONLY_RE.match(b.text)),
                "segments": [{"order": 0, "block_id": b.node_id, "role": "anchor",
                              "line_no": b.line_no, "text": norm_text(b.text)}],
                "note_ids": [], "example_ids": [], "encountered_artifacts": [],
                "note_segments": [], "unresolved_note_ids": [],
                "boilerplate_ids": [], "boundary_reason": None,
            }
        elif role == "artifact":
            if active is not None:                           # skip; do NOT close
                active["encountered_artifacts"].append(
                    {"block_id": b.node_id, "kind": _artifact_kind(b)})
        elif role == "boilerplate":
            if active is not None:      # retained as provenance, never as body text
                active["boilerplate_ids"].append(b.node_id)
        elif role in {"note", "example"}:
            if active is not None:                           # typed side context
                bucket = "note_ids" if role == "note" else "example_ids"
                active[bucket].append(b.node_id)
                _record_note_segment(active, b, role)
        elif role == "note_unresolved":
            if active is not None:
                # kept separate: neither normative body nor note text
                active["unresolved_note_ids"].append(b.node_id)
        elif role == "text":
            if active is not None:                           # ordered normative segment
                active["segments"].append(
                    {"order": len(active["segments"]), "block_id": b.node_id,
                     "role": "continuation", "line_no": b.line_no,
                     "text": norm_text(b.text)})
        # role == "other" or unowned block -> preserved by its own entity only
    _close("end_of_document")                                # (4) EOD boundary
    return spans


def _span_body(span: dict[str, Any]) -> str:
    return norm_text(" ".join(s["text"] for s in span["segments"]))


def classify_duplicate_bodies(bodies: list[str]) -> str:
    """Classify duplicate definitions on their ASSEMBLED bodies (never raw anchors,
    never accidental longest):
      * identical               - all bodies equal;
      * truncated_vs_complete   - every body is a prefix of the fullest body
                                  (structurally defensible -> auto-reconcilable);
      * materially_conflicting  - otherwise (must stay explicit, no silent body).
    """
    norms = [_norm_body(b) for b in bodies]
    if len(set(norms)) <= 1:
        return "identical"
    fullest = max(norms, key=len)
    if all(fullest.startswith(n) for n in norms):
        return "truncated_vs_complete"
    return "materially_conflicting"


def norm_text(text: Any) -> str:
    return WHITESPACE_RE.sub(" ", str(text or "")).strip()


def clause_level(clause_id: str) -> int:
    if not clause_id:
        return 0
    if clause_id.lower().startswith("annex"):
        return 1
    return len(clause_id.split("."))


# Annex subclause id: single leading uppercase letter then one or more .N parts.
ANNEX_SUBCLAUSE_RE = re.compile(r"^[A-Z](?:\.\d+)+$")


def parent_clause_id(clause_id: str) -> Optional[str]:
    """Region-aware parent. Numeric ``8.4.3`` -> ``8.4``; annex ``B.1`` -> ``Annex B``
    (the annex ROOT is stored with clause_id ``Annex B``, not ``B``); ``B.1.2`` ->
    ``B.1``; roots (``8`` / ``Annex B``) -> None. This fixes the P1-HIER defect
    where ``B.1`` resolved to the non-existent clause ``B``."""
    if not clause_id or "." not in clause_id:
        return None
    parent = clause_id.rsplit(".", 1)[0]
    # An annex parent that collapsed to a bare letter is really "Annex <letter>".
    if re.fullmatch(r"[A-Z]", parent):
        return f"Annex {parent}"
    return parent


def slugify(text: str) -> str:
    value = norm_text(text).lower()
    value = re.sub(r"[^a-z0-9._:-]+", "-", value)
    value = re.sub(r"-+", "-", value).strip("-")
    return value or "unknown"


def requirement_definition_num(text: str) -> Optional[str]:
    """Return the requirement number iff ``text`` begins with a definition marker."""
    m = REQ_DEF_RE.match(text or "")
    return m.group(1) if m else None


def extract_requirement_refs(text: str) -> list[str]:
    if not text:
        return []
    found: list[str] = [f"V2G20-{m.group(1)}" for m in GENERIC_REQUIREMENT_RE.finditer(text)]
    for pattern in PARTIAL_REQ_RES:
        for m in pattern.finditer(text):
            rid = f"V2G20-{m.group(1)}"
            if rid not in found:
                found.append(rid)
    return found


def extract_figure_refs(text: str) -> list[str]:
    return list(dict.fromkeys(FIGURE_REF_RE.findall(text or "")))


def extract_table_refs(text: str) -> list[str]:
    return list(dict.fromkeys(TABLE_REF_RE.findall(text or "")))


def extract_clause_refs(text: str) -> list[str]:
    """The ACCEPTED internal clause targets in ``text``, deduplicated.

    Compatibility surface for callers that only want the id list. The authoritative
    record is ``extract_clause_reference_occurrences``, which also carries the
    extraction rule and the disposition of every candidate it declined."""
    return list(dict.fromkeys(
        o["target_clause"] for o in extract_clause_reference_occurrences(text)
        if o["status"] == "accepted"))


def extract_annex_refs(text: str) -> list[str]:
    return list(dict.fromkeys(ANNEX_REF_RE.findall(text or "")))


# ---------------------------------------------------------------------------
# Pass 2 / D -- definition and abbreviation reconciliation
# ---------------------------------------------------------------------------
# ISO clause-3 terms are conventionally LOWERCASE ("access point", "certificate").
# The pre-Pass-2 rule flagged that convention as `ambiguous`, which made the flag
# useless (51 of 71 terms) and killed abbreviation linking outright. The tests kept
# here are the ones that catch REAL anomalies: a term that is a sentence, or a term
# that is actually a definiens.
MAX_TERM_WORDS = 9
TERM_STATUS_VALUES = frozenset({"ok", "ambiguous", "missing"})
DEFINIENS_STATUS_VALUES = frozenset({"ok", "missing", "merged_suspect"})
ABBREVIATION_LINK_STATUS = frozenset({"resolved", "ambiguous", "no_matching_definition"})
ABBREVIATION_SOURCE_SHAPES = frozenset({"clause4_line", "clause4_table", "clause3_alias"})
# An abbreviation token: uppercase-led, short, may carry digits, hyphens or a
# parenthesised qualifier (`HLC-C`, `PD(Start)`, `V2GTP`, `eMSP`).
ABBREVIATION_TOKEN_RE = re.compile(r"^[A-Za-z][A-Za-z0-9]{0,8}(?:[-(][A-Za-z0-9)]{1,8})?$")
# Words that are prose, not abbreviations: kills the clause-4 lead-in sentence.
ABBREVIATION_STOPWORDS = frozenset({
    "the", "a", "an", "this", "these", "those", "note", "example", "and", "or",
    "abbreviations", "abbreviated", "copied", "copying", "all", "price", "ics",
})


def classify_term_status(term: Any) -> str:
    """``ok`` / ``ambiguous`` / ``missing`` for a clause-3 canonical term."""
    t = norm_text(term)
    if not t:
        return "missing"
    if t.endswith(".") or len(t.split()) > MAX_TERM_WORDS:
        return "ambiguous"
    return "ok"


def looks_like_alias_token(text: Any) -> bool:
    """True if a standalone clause-3 block is an ALIAS, not term or definiens prose.

    Deterministic shape test: one token, no whitespace, at most 10 characters, and at
    least TWO upper-case letters. That admits the source's mixed-case aliases
    (``eMSP``, ``PnC``, ``HLC-C``, ``CPM4PE``, ``ACDP``) while rejecting an ordinary
    lower-case term (``address``) and a one-capital word (``eMobility``)."""
    t = norm_text(text)
    if not t or len(t) > 10 or WHITESPACE_RE.search(t):
        return False
    if sum(1 for c in t if c.isupper()) < 2:
        return False
    return bool(ABBREVIATION_TOKEN_RE.match(t))


ENTRY_BOUNDARY_STATUS_VALUES = frozenset({"ok", "alias_after_prose",
                                          "secondary_term_suspect"})


def classify_entry_boundary(term: Any, body_blocks: Sequence[str],
                            alias_follows_prose: bool) -> str:
    """Detect a clause-3 entry whose SOURCE BOUNDARY is wrong.

    A well-formed entry is written *term, [alias], definiens*. Two structural
    anomalies are therefore visible without reading the wording:

    * ``alias_after_prose``       -- an alias block appears after definiens prose, so
      the previous entry's definiens leaked into this section (3.34).
    * ``secondary_term_suspect``  -- a second TERM-shaped line appears before further
      prose, so this section holds two entries' worth of content (3.14).

    Note for the record: the audit proposed catching 3.14 with a ">9 words" test on
    the term. That test does NOT fire -- 3.14's captured term ("piece of information
    attesting an entity's identity") is seven words. Structure catches it; wording
    does not."""
    if alias_follows_prose:
        return "alias_after_prose"
    for i, text in enumerate(body_blocks[:-1]):
        if looks_like_term_title(text) and not looks_like_alias_token(text):
            return "secondary_term_suspect"
    return "ok"


def classify_definiens_status(definiens: Any, *, alias_follows_prose: bool = False) -> str:
    """``ok`` / ``missing`` / ``merged_suspect``.

    ``merged_suspect`` is decided on SOURCE STRUCTURE, not on wording: a clause-3
    entry is written *term, alias, definiens*, so a standalone alias block that
    appears AFTER definiens prose means the OCR merged the previous entry's
    definiens, this entry's term and this entry's alias into one section (the
    audited 3.33 / 3.34 pair). Text heuristics were rejected here: any
    "all-caps token followed by prose" rule fires on ordinary definiens wording
    such as "... a CA in one organization" and flagged 26 sound records.

    Phase 1 DECLARES the anomaly; it never repairs the OCR."""
    d = norm_text(definiens)
    if not d:
        return "missing"
    return "merged_suspect" if alias_follows_prose else "ok"


def _definition_status(term_status: str, definiens_status: str,
                       entry_boundary_status: str = "ok") -> str:
    """The PRIMARY anomaly of a definition record.

    Definiens problems are reported first because they are what makes the record
    unusable as evidence; ``term_status`` is published alongside and keeps the rest
    of the picture, so nothing is hidden by the ordering."""
    if definiens_status == "missing":
        return "definiens_missing"
    if definiens_status == "merged_suspect":
        return "definiens_merged_suspect"
    if entry_boundary_status == "secondary_term_suspect":
        return "entry_boundary_suspect"
    if term_status == "missing":
        return "term_missing"
    if term_status == "ambiguous":
        return "term_ambiguous"
    return "ok"


def normalise_definition_key(text: Any) -> str:
    """The EXACT-match key used to link an abbreviation to a definition.

    Deterministic and lossless-by-intent: case folding, whitespace collapse, and
    removal of OCR filler runs (``___``) only. No stemming, no edit distance, no
    fuzzy matching -- an unmatched key stays unmatched and is reported."""
    t = norm_text(text)
    t = re.sub(r"[_–—]{2,}", " ", t)
    t = re.sub(r"^[\s_\-–—]+|[\s_\-–—]+$", "", t)
    return WHITESPACE_RE.sub(" ", t).strip().casefold()


def parse_abbreviation_pair(abbr_raw: str, expansion_raw: str) -> Optional[tuple[str, str]]:
    """Validate an (abbreviation, expansion) pair from a clause-4 table row."""
    abbr = norm_text(abbr_raw)
    expansion = norm_text(expansion_raw)
    if not abbr or not expansion or len(expansion) < 3:
        return None
    if abbr.lower() in ABBREVIATION_STOPWORDS or abbr.upper() in {"NOTE", "EXAMPLE"}:
        return None
    # An ISO abbreviation always carries an upper-case letter (AC, eMSP, HLC-C,
    # PnC, V2GTP). Requiring one is what stops an entry whose abbreviation the OCR
    # dropped ("electric vehicle") from being read as abbreviation + expansion.
    if not ABBREVIATION_TOKEN_RE.match(abbr) or not re.search(r"[A-Z]", abbr):
        return None
    if normalise_definition_key(abbr) == normalise_definition_key(expansion):
        return None
    if classify_boilerplate(expansion) or classify_boilerplate(abbr):
        return None
    return abbr, expansion


def parse_abbreviation_line(line: str) -> Optional[tuple[str, str]]:
    """``'ACDP automatic connection device pantograph'`` -> ``('ACDP', '...')``.

    Returns None for the clause-4 lead-in sentence, for an entry whose abbreviation
    the OCR dropped, and for publication furniture."""
    t = norm_text(line)
    if not t or classify_boilerplate(t):
        return None
    m = re.match(r"^(\S+)\s+(.{3,})$", t)
    if not m:
        return None
    return parse_abbreviation_pair(m.group(1), m.group(2))


def parse_caption_number(text: str, kind: str) -> Optional[str]:
    lines = [ln.strip() for ln in str(text or "").splitlines() if ln.strip()]
    for line in lines:
        if kind.lower() == "figure":
            fig = FIGURE_CAPTION_RE.match(line)
            if fig:
                return f"Figure {fig.group(2)}"
        elif kind.lower() == "table":
            tbl = TABLE_CAPTION_RE.match(line)
            if tbl:
                return f"Table {tbl.group(1)}"
    return None


def _clean_html_cell(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text))).strip()


def _parse_html_rows(content: str) -> list[list[tuple[str, int, int, bool]]]:
    rows: list[list[tuple[str, int, int, bool]]] = []
    for tr_html in TR_RE.findall(content):
        row: list[tuple[str, int, int, bool]] = []
        for tag, attrs, inner in CELL_RE.findall(tr_html):
            attr_map = {k.lower(): int(v) for k, v in ATTR_RE.findall(attrs)}
            colspan = max(1, attr_map.get("colspan", 1))
            rowspan = max(1, attr_map.get("rowspan", 1))
            row.append((_clean_html_cell(inner), colspan, rowspan, tag.lower() == "th"))
        if row:
            rows.append(row)
    return rows


def _expand_html_rows(raw_rows: list[list[tuple[str, int, int, bool]]]) -> tuple[list[list[str]], list[bool]]:
    expanded_rows: list[list[str]] = []
    header_flags: list[bool] = []
    active: dict[int, tuple[int, str, bool]] = {}
    for raw_row in raw_rows:
        row: list[str] = []
        row_is_header = True
        col = 0
        while col in active:
            rem, txt, hdr = active[col]
            row.append(txt)
            row_is_header = row_is_header and hdr
            if rem > 1:
                active[col] = (rem - 1, txt, hdr)
            else:
                del active[col]
            col += 1
        for txt, colspan, rowspan, hdr in raw_row:
            while col in active:
                rem, ptxt, phdr = active[col]
                row.append(ptxt)
                row_is_header = row_is_header and phdr
                if rem > 1:
                    active[col] = (rem - 1, ptxt, phdr)
                else:
                    del active[col]
                col += 1
            for _ in range(colspan):
                row.append(txt)
                row_is_header = row_is_header and hdr
                if rowspan > 1:
                    active[col] = (rowspan - 1, txt, hdr)
                col += 1
        while col in active:
            rem, txt, hdr = active[col]
            row.append(txt)
            row_is_header = row_is_header and hdr
            if rem > 1:
                active[col] = (rem - 1, txt, hdr)
            else:
                del active[col]
            col += 1
        expanded_rows.append(row)
        header_flags.append(row_is_header)
    return expanded_rows, header_flags


# ---------------------------------------------------------------------------
# Table row disposition + conservative header inference (P1-PASS1-001)
# ---------------------------------------------------------------------------
# EVERY parsed source <tr> receives EXACTLY ONE disposition. Nothing is dropped:
#   header      - part of the resolved header band (justified by row_role_reason)
#   data        - emitted as a table_row node carrying raw + mapped cells
#   unresolved  - role could not be decided; STILL emitted as a row node with its
#                 raw cells intact and the header mapping explicitly unresolved
#   ignored     - structurally empty row (all cells blank); reason recorded
ROW_ROLE_HEADER = "header"
ROW_ROLE_DATA = "data"
ROW_ROLE_UNRESOLVED = "unresolved"
ROW_ROLE_IGNORED = "ignored"
ROW_ROLES = (ROW_ROLE_HEADER, ROW_ROLE_DATA, ROW_ROLE_UNRESOLVED, ROW_ROLE_IGNORED)
# roles that become emitted table_row nodes (raw cells always survive)
EMITTED_ROW_ROLES = (ROW_ROLE_DATA, ROW_ROLE_UNRESOLVED)

# header-mapping status for an emitted row
HEADER_MAP_RESOLVED = "resolved"        # every cell has a header-derived key
HEADER_MAP_PARTIAL = "partial"          # header narrower than the row; extras positional
HEADER_MAP_POSITIONAL = "positional"    # no header band resolved; col_N keys
HEADER_MAP_UNRESOLVED = "unresolved"    # the row role itself is unresolved

# A header label is SHORT and is NOT a sentence. These bounds are what stop a data
# value from being promoted into a column name (the P1-PASS1-001 defect).
HEADER_CELL_MAX_CHARS = 48
HEADER_CELL_MAX_WORDS = 6
HEADER_MAX_LEVELS = 3

# --- logical-table fragment merging (P1-PASS1-002) --------------------------
# A captionless fragment continues the open table only with POSITIVE evidence:
# clause continuity, block adjacency, no intervening caption/heading, compatible
# column structure. Proximity alone is never enough.
MAX_FRAGMENT_BLOCK_GAP = 4
MAX_CAPTION_LOOKBACK = 6
# Inline OCR page furniture. These blocks sit between a caption and its table in
# the source and must not terminate the caption scan (root cause of Table 132).
BOILERPLATE_RE = re.compile(
    r"Copied with the permission|Copying not permitted|©\s*ISO|All rights reserved",
    re.IGNORECASE)

# Reference relations whose target may legitimately be absent from the document
# (an OCR gap or an outbound citation). Their targets get an explicit
# ``unresolved_reference`` placeholder node so the graph stays closed and the
# dangling-endpoint gate can be strict over EVERY namespace.
EXTERNAL_REF_RELATIONS = frozenset({
    "references_figure", "references_table", "references_clause", "references_annex",
})
# A placeholder NEVER occupies the id a genuine node would use. `figure:73` stays
# absent so a source-existence assertion on it correctly fails; the citation points
# at `unresolved:figure:73` instead, which keeps the graph closed.
UNRESOLVED_ID_PREFIX = "unresolved:"
# Evidence that a citation belongs to ANOTHER standard, not to this document. Matched
# against the text immediately preceding the reference, so the verdict is auditable.
EXTERNAL_STANDARD_RE = re.compile(
    r"\b(ISO/IEC|ISO|IEC|IETF|NIST|ANSI|SAE|CEN|CENELEC|EN|DIN|UL|RFC|BSI|JIS)\b"
    r"[^.;]{0,60}$")
RESOLUTION_UNRESOLVED = "unresolved"   # inside this document's namespace, but absent
RESOLUTION_INVALID = "invalid"         # not a reference to this document at all
RESOLUTION_WAIVED = "waived"           # declared, evidenced source absence
# Declared waivers: {expected_target_id: reason}. Deliberately empty - a waiver must be
# a specific, evidenced decision, never a broad exclusion.
DECLARED_SOURCE_ABSENCE_WAIVERS: dict[str, str] = {}


def _is_label_cell(cell: str) -> bool:
    """True if ``cell`` could be a column label. Blank is permitted (a header band
    legitimately has gaps); a requirement marker, a long string, or a sentence is not."""
    c = (cell or "").strip()
    if not c:
        return True
    if "[V2G20-" in c:
        return False
    if len(c) > HEADER_CELL_MAX_CHARS:
        return False
    words = c.split()
    if len(words) > HEADER_CELL_MAX_WORDS:
        return False
    if c.endswith(".") and len(words) > 2:      # 'Byte No.' is a label; a sentence is not
        return False
    return True


def _is_label_row(cells: list[str]) -> bool:
    if not any((c or "").strip() for c in cells):
        return False
    return all(_is_label_cell(c) for c in cells)


def _row_span_flags(raw_rows: list[list[tuple[str, int, int, bool]]]) -> list[bool]:
    """Per source row: does it carry a colspan/rowspan? A spanning cell is the
    structural signature of a GROUP header sitting above sub-headers."""
    return [any(cs > 1 or rs > 1 for _t, cs, rs, _h in row) for row in raw_rows]


def _modal_width(rows: list[list[str]]) -> int:
    if not rows:
        return 0
    counts: dict[int, int] = {}
    for r in rows:
        counts[len(r)] = counts.get(len(r), 0) + 1
    return max(sorted(counts), key=lambda w: counts[w])


def resolve_header_keys(header: Sequence[str]) -> list[str]:
    """Deterministic, collision-free column keys. A blank label becomes ``col_<i>``;
    a repeated label becomes ``<label>#2``, ``<label>#3``, ... in column order."""
    keys: list[str] = []
    seen: dict[str, int] = {}
    for i, h in enumerate(header):
        base = (h or "").strip() or f"col_{i}"
        n = seen.get(base, 0) + 1
        seen[base] = n
        keys.append(base if n == 1 else f"{base}#{n}")
    return keys


def _combine_header_rows(rows: list[list[str]]) -> list[str]:
    if not rows:
        return []
    width = max(len(r) for r in rows)
    out: list[str] = []
    for col in range(width):
        parts: list[str] = []
        for row in rows:
            if col < len(row):
                text = row[col].strip()
                if text and (not parts or parts[-1] != text):
                    parts.append(text)
        out.append(" | ".join(parts))
    return out


def analyze_table_fragment(content: str) -> dict[str, Any]:
    """Parse ONE physical ``<table>`` fragment into a fully accounted row set.

    Header inference is deliberately conservative: the band is ONE row unless there
    is positive structural evidence of a multi-level header (an explicit ``<th>``, a
    spanning cell, or a gapped row above a label row), and it may NEVER consume every
    parsed row. Rows the parser cannot confidently place stay ``unresolved`` with
    their raw cells intact - they are never deleted.
    """
    stripped = (content or "").strip()
    empty_acc = {r: 0 for r in ROW_ROLES}
    empty_acc["parsed"] = 0
    empty = {"parsed_rows": [], "header_rows": [], "header": [], "header_keys": [],
             "header_levels": 0, "header_confidence": "no_rows", "header_only": False,
             "width": 0, "accounting": empty_acc}
    if not stripped or "<table" not in stripped.lower():
        return empty
    raw_rows = _parse_html_rows(stripped)
    if not raw_rows:
        return empty
    expanded, th_flags = _expand_html_rows(raw_rows)
    span_flags = _row_span_flags(raw_rows)
    n = len(expanded)

    # ---- 1. header band -------------------------------------------------
    band: list[int] = []
    confidence = "unresolved"
    if th_flags and th_flags[0]:                        # explicit markup wins
        for i, is_h in enumerate(th_flags):
            if not is_h:
                break
            band.append(i)
        confidence = "explicit_th"
    elif _is_label_row(expanded[0]):
        band = [0]
        confidence = "inferred_single"
        # Extend ONLY on positive structural evidence of a multi-level header: the
        # row already in the band carries a colspan/rowspan, i.e. it is a GROUP label
        # sitting over sub-labels. A blank cell alone is NOT evidence - a data row can
        # have one - so a gapped header is left at one level rather than absorbing the
        # row beneath it.
        i = 1
        while (i < n and len(band) < HEADER_MAX_LEVELS
               and _is_label_row(expanded[i])
               and span_flags[band[-1]]):
            band.append(i)
            confidence = "inferred_multi"
            i += 1

    # ---- 2. a header band may NEVER consume every parsed row ------------
    header_only = False
    if band and len(band) >= n:
        if confidence == "explicit_th":
            header_only = True                          # justified by the markup
        else:
            band = band[: n - 1]
            confidence = ("inferred_single" if len(band) == 1
                          else "inferred_multi" if band else "unresolved")

    band_set = set(band)
    header_rows = [expanded[i] for i in band]
    header = _combine_header_rows(header_rows)
    header_keys = resolve_header_keys(header)
    first_band_row = expanded[band[0]] if band else None

    # ---- 3. exactly one disposition per parsed row ----------------------
    non_band = [expanded[i] for i in range(n) if i not in band_set]
    modal = _modal_width(non_band) or _modal_width(expanded)
    parsed: list[dict[str, Any]] = []
    for i, cells in enumerate(expanded):
        if i in band_set:
            role, reason = ROW_ROLE_HEADER, confidence
        elif not any((c or "").strip() for c in cells):
            role, reason = ROW_ROLE_IGNORED, "empty_row"
        elif first_band_row is not None and cells == first_band_row:
            role, reason = ROW_ROLE_HEADER, "repeated_header_row"
        elif not band and n == 1:
            # a single-row table: header-vs-data is genuinely undecidable
            role, reason = ROW_ROLE_UNRESOLVED, "single_row_table_role_ambiguous"
        elif not band and _is_label_row(cells) and modal and len(cells) != modal:
            role, reason = ROW_ROLE_UNRESOLVED, "ambiguous_label_row_width_mismatch"
        else:
            role, reason = ROW_ROLE_DATA, ("header_resolved" if band
                                           else "no_header_resolved")
        parsed.append({"source_row_index": i, "cells": cells,
                       "row_role": role, "row_role_reason": reason})

    # A <tr> that yields no parsable cell still has to be accounted for, or the
    # conservation gate would be comparing against an inventory the parser silently
    # shrank. Record it explicitly instead.
    source_tr = len(TR_RE.findall(stripped))
    for k in range(len(parsed), source_tr):
        parsed.append({"source_row_index": k, "cells": [],
                       "row_role": ROW_ROLE_IGNORED, "row_role_reason": "no_parsable_cells"})

    acc = {r: sum(1 for p in parsed if p["row_role"] == r) for r in ROW_ROLES}
    acc["parsed"] = len(parsed)
    return {"parsed_rows": parsed, "header_rows": header_rows, "header": header,
            "header_keys": header_keys, "header_levels": len(band),
            "header_confidence": confidence, "header_only": header_only,
            "width": modal, "accounting": acc}


def map_cells_by_header(cells: Sequence[str], header_keys: Sequence[str],
                        row_role: str) -> tuple[dict[str, str], str]:
    """Return ``(cells_by_header, header_resolution_status)``.

    Keys come ONLY from resolved header rows. A cell with no header key gets a
    positional ``col_<i>`` key and the status says so, so a data value is never
    fabricated into a column name."""
    if row_role == ROW_ROLE_UNRESOLVED:
        return ({f"col_{i}": c for i, c in enumerate(cells)}, HEADER_MAP_UNRESOLVED)
    if not header_keys:
        return ({f"col_{i}": c for i, c in enumerate(cells)}, HEADER_MAP_POSITIONAL)
    out: dict[str, str] = {}
    extra = False
    for i, c in enumerate(cells):
        if i < len(header_keys):
            out[header_keys[i]] = c
        else:
            out[f"col_{i}"] = c
            extra = True
    return out, (HEADER_MAP_PARTIAL if extra else HEADER_MAP_RESOLVED)


def parse_markdown_table(content: str) -> tuple[list[str], list[dict[str, Any]]]:
    """Back-compatible view over :func:`analyze_table_fragment`: returns
    ``(resolved_header, emitted_rows)``, where emitted rows are the ``data`` and
    ``unresolved`` dispositions - i.e. every row that is neither header nor blank."""
    a = analyze_table_fragment(content)
    rows = [{"cells": p["cells"], "row_role": p["row_role"],
             "row_role_reason": p["row_role_reason"],
             "source_row_index": p["source_row_index"]}
            for p in a["parsed_rows"] if p["row_role"] in EMITTED_ROW_ROLES]
    return a["header"], rows


class JsonlWriter:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.fh = path.open("w", encoding="utf-8")
        self.count = 0
        self._seen: set[str] = set()

    def write(self, payload: dict[str, Any], unique_key: Optional[str] = None) -> bool:
        if unique_key:
            value = str(payload[unique_key])
            if value in self._seen:
                return False
            self._seen.add(value)
        self.fh.write(json.dumps(payload, ensure_ascii=False) + "\n")
        self.count += 1
        return True

    def close(self) -> None:
        self.fh.close()

# ---------------------------------------------------------------------------
# Heading detection rule (the core of the new format)
# ---------------------------------------------------------------------------
MAX_TOP_LEVEL_CLAUSE = 8

CLAUSE_ID_PART = r"(?:\d+(?:\.\d+)*|[A-Z](?:\.\d+)+|Annex\s+[A-Z])"
HEADING_RE = re.compile(rf"^({CLAUSE_ID_PART})(?:\s+(.*\S))?\s*$")
HASH_PREFIX_RE = re.compile(r"^\s*#+\s*")
DIV_WRAP_RE = re.compile(r"^<div\b[^>]*>(.*)</div>\s*$", re.IGNORECASE | re.DOTALL)
HTML_TAG_RE = re.compile(r"<[^>]+>")
FIGURE_OPEN_RE = re.compile(r'^<figure\b[^>]*\bid="(.*?)"', re.IGNORECASE | re.DOTALL)
TABLE_OPEN_TAG_RE = re.compile(r"<table\b[^>]*>", re.IGNORECASE)
TABLE_ATTR_SUMMARY_RE = re.compile(r'\bsummary="([^"]*)"', re.IGNORECASE)
TABLE_ATTR_CAPTION_RE = re.compile(r'\bcaption="([^"]*)"', re.IGNORECASE)
PURE_INT_RE = re.compile(r"^\d+$")
NUMBER_TOKEN_RE = re.compile(r"(\d+[A-Za-z]?|[A-Z]\.\d+(?:\.\d+)*)")


def strip_hashes(line: str) -> str:
    return HASH_PREFIX_RE.sub("", line, count=1).strip()


def unwrap_div(text: str) -> str:
    m = DIV_WRAP_RE.match(text.strip())
    return m.group(1).strip() if m else text.strip()


def classify_heading(text: str) -> Optional[tuple[str, str]]:
    """Return (clause_id, title) if ``text`` is a clause heading, else None."""
    t = text.strip()
    if not t or "\n" in t:                 # single-line rule (multi-line is body)
        return None
    if "....." in t:                       # TOC leader guard
        return None
    if t.endswith("."):                    # ordinary body sentence guard
        return None
    m = HEADING_RE.match(t)
    if not m:
        return None
    clause_id = m.group(1).strip()
    title = (m.group(2) or "").strip()
    # word-count guard: a candidate that reaches here is single-line (the '\n'
    # guard already excluded paragraphs). Cap very long one-liners that are body
    # text starting with a clause number.
    if title and len(t.split()) > 25:
        return None
    if not title and PURE_INT_RE.match(clause_id):   # page-number artifact
        return None
    if clause_id.lower().startswith("annex"):
        clause_id = "Annex " + clause_id.split()[-1].upper()
        return clause_id, title
    segments = clause_id.split(".")
    if segments[0].isdigit() and int(segments[0]) > MAX_TOP_LEVEL_CLAUSE:
        return None
    if any(seg == "0" for seg in segments[1:]):
        return None
    return clause_id, title


def looks_like_term_title(text: str) -> bool:
    """Short standalone line usable as the title of a bare clause id (clause 3)."""
    t = text.strip()
    if not t or "\n" in t or t.startswith("[") or t.endswith("."):
        return False
    if len(t.split()) > 9:
        return False
    return classify_heading(t) is None


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

@dataclass
class MdBlock:
    block_id: int
    line_no: int
    label: str
    text: str
    raw_text: str
    node_id: str = ""
    section_id: Optional[str] = None
    clause_id: Optional[str] = None
    title: Optional[str] = None
    requirement_defs: list[str] = field(default_factory=list)
    discourse_role: str = "normative"     # normative | note | example | caption | heading | table
    extras: dict[str, Any] = field(default_factory=dict)


@dataclass
class Section:
    section_id: str
    clause_id: str
    title: str
    level: int
    parent_clause_id: Optional[str]
    blocks: list[MdBlock] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Tokenizer: markdown -> blocks
# ---------------------------------------------------------------------------

def tokenize(md_text: str) -> list[MdBlock]:
    lines = md_text.splitlines()
    blocks: list[MdBlock] = []
    counter = 0
    i = 0
    n = len(lines)

    def add(label: str, text: str, raw_text: str, line_no: int, **extras: Any) -> MdBlock:
        nonlocal counter
        counter += 1
        b = MdBlock(
            block_id=counter,
            line_no=line_no,
            label=label,
            text=text,
            raw_text=raw_text,
            node_id=f"block:{counter:05d}",
            extras=extras,
        )
        # requirement-definition role: a text block whose first line leads with id
        dnum = requirement_definition_num(text) if label != "table" else None
        if dnum:
            b.requirement_defs = [f"V2G20-{dnum}"]
        if label == "table":
            b.discourse_role = "table"
        elif label in {"figure_title", "table_title"}:
            b.discourse_role = "caption"
        elif label == "text" and not b.requirement_defs and classify_boilerplate(text):
            # publication furniture: retained losslessly, withheld from semantics
            b.discourse_role = "boilerplate"
            b.extras["boilerplate_rule"] = classify_boilerplate(text)
        elif NOTE_EXAMPLE_RE.match(text):
            b.discourse_role = "example" if text.lstrip().upper().startswith("EXAMPLE") else "note"
        blocks.append(b)
        return b

    while i < n:
        raw = lines[i]
        s = raw.strip()
        if not s:
            i += 1
            continue
        low = s.lower()

        if low.startswith("<figure"):
            start = i
            buf = [raw]
            i += 1
            while i < n and not lines[i].strip().lower().startswith("</figure"):
                buf.append(lines[i])
                i += 1
            if i < n:
                buf.append(lines[i])
                i += 1
            _emit_figure(buf, start + 1, add)
            continue

        if low.startswith("<table"):
            start = i
            buf = [raw]
            if "</table>" in low:
                i += 1
            else:
                i += 1
                while i < n and "</table>" not in lines[i].lower():
                    buf.append(lines[i])
                    i += 1
                if i < n:
                    buf.append(lines[i])
                    i += 1
            raw_html = "\n".join(buf)
            add("table", raw_html, raw_html, start + 1, raw_html=raw_html)
            continue

        start = i
        buf = [raw]
        i += 1
        while i < n:
            nxt = lines[i].strip()
            if not nxt:
                break
            nlow = nxt.lower()
            if nlow.startswith("<figure") or nlow.startswith("<table"):
                break
            buf.append(lines[i])
            i += 1
        _emit_paragraph(buf, start + 1, add)

    # Pass 2 / A: assign the informative role of every text block ONCE, so spans,
    # retrieval units and definitions all consume the same decision.
    classify_note_continuations(blocks)
    return blocks


def _emit_figure(buf: list[str], line_no: int, add) -> None:
    open_line = buf[0].strip()
    m = FIGURE_OPEN_RE.match(open_line)
    caption = m.group(1).strip() if m else norm_text(HTML_TAG_RE.sub(" ", open_line))
    body_lines = [ln for ln in buf[1:-1] if ln.strip()]
    description = norm_text(" ".join(body_lines))
    caption_number = parse_caption_number(caption, "figure") or _first_number(caption, "Figure")
    add(
        "image_description",
        description or caption,
        "\n".join(buf),
        line_no,
        caption=caption,
        caption_number=caption_number,
        detailed_description=description,
    )


def _emit_paragraph(buf: list[str], line_no: int, add) -> None:
    nonblank = [ln for ln in buf if ln.strip()]
    raw_text = "\n".join(buf)
    single_line = len(nonblank) == 1

    if single_line:
        inner = unwrap_div(strip_hashes(nonblank[0]))
        cap_tbl = parse_caption_number(inner, "table")
        cap_fig = parse_caption_number(inner, "figure")
        if cap_tbl and inner.lower().startswith("table"):
            add("table_title", inner, raw_text, line_no, caption=inner, caption_number=cap_tbl)
            return
        if cap_fig and inner.lower().startswith("figure"):
            add("figure_title", inner, raw_text, line_no, caption=inner, caption_number=cap_fig)
            return
        # A line-leading requirement definition is body text, NOT a heading, even
        # though OCR may have '#'-prefixed it.
        if not requirement_definition_num(inner):
            h = classify_heading(inner)
            if h:
                b = add("paragraph_title", inner, raw_text, line_no)
                b.clause_id, b.title = h
                b.discourse_role = "heading"
                return
        add("text", inner, raw_text, line_no)
        return

    first = strip_hashes(nonblank[0])
    rest = nonblank[1:]
    text = norm_text(" ".join([first] + rest))
    add("text", text, raw_text, line_no)


def _first_number(caption: str, kind: str) -> Optional[str]:
    m = NUMBER_TOKEN_RE.search(caption)
    return f"{kind} {m.group(1)}" if m else None


def _num_only(caption_number: Optional[str]) -> Optional[str]:
    if not caption_number:
        return None
    m = NUMBER_TOKEN_RE.search(caption_number)
    return m.group(1) if m else None


# ---------------------------------------------------------------------------
# Sectioning
# ---------------------------------------------------------------------------

def assign_sections(blocks: list[MdBlock]) -> list[Section]:
    sections: list[Section] = []
    by_id: dict[str, Section] = {}
    current: Optional[Section] = None

    def open_section(clause_id: str, title: str) -> Section:
        nonlocal current
        sid = f"section:{clause_id}" if clause_id else f"section:title:{slugify(title) or 'preamble'}"
        if sid in by_id:
            current = by_id[sid]
            if title and not current.title:
                current.title = title
            return current
        sec = Section(
            section_id=sid,
            clause_id=clause_id,
            title=title,
            level=clause_level(clause_id),
            parent_clause_id=parent_clause_id(clause_id),
        )
        sections.append(sec)
        by_id[sid] = sec
        current = sec
        return sec

    for idx, b in enumerate(blocks):
        if b.label == "paragraph_title" and b.clause_id is not None:
            clause_id, title = b.clause_id, (b.title or "")
            if clause_id and not title:
                nxt = blocks[idx + 1] if idx + 1 < len(blocks) else None
                if nxt is not None and nxt.label in {"text"} and looks_like_term_title(nxt.text):
                    title = nxt.text.strip()
            sec = open_section(clause_id, title)
            b.section_id = sec.section_id
            sec.blocks.append(b)
            continue

        if current is None:
            open_section("", "PREAMBLE")
        assert current is not None
        b.section_id = current.section_id
        current.blocks.append(b)

    return sections


# ---------------------------------------------------------------------------
# Builder
# ---------------------------------------------------------------------------
