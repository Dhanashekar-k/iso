"""Phase 2 — the prompt families and the renderer.

The 18 families, the evidence-packet dataclasses, the source-document assembly and the
renderer that turns a packet into the exact bytes sent to the model, stamped with the
§5.10 packet identity. Sharing an item SHAPE (from `schemas.py`) is not sharing a prompt:
every family keeps its own task, system prompt and instruction, and the specialisation
report still reports all 18 distinct.

"""
from __future__ import annotations

import json
from typing import Any, Optional
from dataclasses import dataclass, field, replace
from typing import Any, Iterable, Optional
import hashlib
import re

from .schemas import NEIGHBOUR_LABELS, PACKET_SECTIONS, SECTION_CANDIDATES, SECTION_DERIVED, SECTION_FSM, SECTION_LINKED, SECTION_NEIGHBOUR, SECTION_PRIMARY, ContextPolicy, PromptFamilySpec, SizeBudget, estimate_tokens
from .schemas import SAFETY_PREAMBLE, ContextPolicy, GroundingRule, OutputContract, PromptFamilySpec, SECTION_CANDIDATES, SECTION_FSM, SECTION_LINKED, SECTION_PRIMARY, SizeBudget
from .schemas import MENTION_KIND, MODEL_ASSIGNABLE_EVIDENTIAL_STATES, OPEN_SEMANTICS_VERSION, open_grounded_fields, open_item_schemas
from .contracts import LLM_ELIGIBLE_RELATIONS
from .schemas import SAFETY_PREAMBLE, ACTORS, FIELD_EVIDENCE_CATEGORIES, APPLICABILITY_DIMENSION_VALUES, BRANCH_KIND, CARDINALITY, ENTITY_MENTION_TYPES, GUARD_KIND, MODALITY, NEIGHBOUR_LABELS, PASSAGE_INPUT_SCHEMAS, SECTION_FSM, SECTION_LINKED, SECTION_PRIMARY, SUPPORT, SUPPORT_STATUS, ContextPolicy, GroundingRule, OutputContract, PromptFamilySpec, SizeBudget
from .schemas import open_grounded_fields, open_item_schemas
from .contracts import LLM_ELIGIBLE_RELATIONS, RELATIONS
from .schemas import admissible_evidence, zone_manifest
from .schemas import grounding_class_of
from .schemas import GROUNDING_CONTEXT_ONLY, GROUNDING_LINKED, GROUNDING_NONE, GROUNDING_PRIMARY
from .schemas import APPLICABILITY_DIMENSION_VALUES, DEFAULT_INPUT_TOKEN_CEILING, INPUT_TOKEN_ALLOWANCE, PROMPT_CONTRACT_VERSION, SECTION_CANDIDATES, SECTION_DERIVED, SECTION_FSM, SECTION_LINKED, SECTION_NEIGHBOUR, SECTION_PRIMARY, PromptContractError, PromptFamilySpec, estimate_tokens


# ============================================================================
#  phase_2.prompting.source_documents
# ============================================================================
# Complete table and figure records for a prompt packet.
#
# **A table or a figure is sent whole or not at all.**
#
# The earlier design bounded a table's rendered rows and Pass 1 flagged the oversize cases
# rather than cutting them. That was the right instinct with the wrong ceiling: on a
# protocol specification where recall is the point, a row bound is an invisible recall cap —
# the model cannot report what it was never shown, and nothing downstream can tell "the
# table does not say" from "row 41 was not sent". So there is no batching, no sampling, no
# first-N, no representative row, and no narrative summary standing in for rows. Either the
# complete record fits the input allowance and is sent, or it is marked
# ``context_too_large`` with its exact measured size and **no model call is made on a
# partial version**.
#
# Two consequences worth stating because they are easy to get wrong:
#
# * **The graph nodes are NOT the source here.** ``pass1_build._render_table`` caps a
#   table node's ``source_text`` at 40 rows, which truncates 8 of the 272 tables. That cap
#   is part of the frozen deterministic output and is left exactly as it is; these documents
#   are built from Phase 1's ``tables.jsonl`` directly, so the packet is complete while the
#   graph is untouched.
# * **Rows are column-indexed, and the conversion is round-trip verified per row.**
#   ``cells_by_header`` repeats every resolved header string on every row. On the Annex B
#   certificate-profile tables those strings run 40-70 characters across five columns, so the
#   header text cost more than the cells and pushed eight complete tables past the input
#   allowance for a reason that has nothing to do with how much the source says. The complete
#   resolved header now appears ONCE in ``column_order`` and each row carries a positional
#   ``cells`` list — but only after ``dict(zip(column_order, cells))`` is checked for exact
#   equality against the row's original mapping. A row that fails that check keeps its
#   original verbose representation, with the reason recorded. Nothing is simplified on
#   faith: 2,163 of 2,318 rows convert, 155 stay verbose, and the compaction is a change of
#   encoding, not of content.
# * **``raw_cells`` and the original mapping are retained for every irregular row.** A row
#   that cannot be encoded positionally keeps ``cells_by_header``, ``cells`` AND
#   ``raw_cells``, plus ``verbose_because``. An uncertain mapping is never simplified and
#   never discarded.
# ----------------------------------------------------------------------------

class SourceDocumentError(ValueError):
    """Raised when a complete record cannot be built completely."""


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------

def reconstruct_cells_by_header(column_order: list[str],
                                cells: list[Any]) -> dict[str, Any]:
    """The inverse of the positional encoding. One place, so the writer and the checker
    cannot drift apart."""
    return dict(zip([str(c) for c in column_order], cells))


def positional_encoding_is_lossless(column_order: list[str], row: dict[str, Any]
                                    ) -> Optional[str]:
    """None if the row can be sent as ``cells``; otherwise WHY it cannot.

    The round trip is the whole argument for compaction, so it is executed on every row
    rather than assumed from the table's header status. A table can be `resolved` overall
    and still contain a row whose cell count disagrees with the header — that row keeps
    its mapping.
    """
    cells = list(row.get("cells") or [])
    cbh = row.get("cells_by_header") or {}
    if not column_order:
        return "table_has_no_column_order"
    # `header_resolution_status` is deliberately NOT a gate. It says whether the header
    # STRINGS carry meaning, which is a separate question from whether position maps to
    # column — and the round trip below answers the second one directly. Refusing to
    # compact an unresolved header meant `table:224`, whose mapping is literally
    # `col_0..col_N`, paid the full verbose cost to encode "position 0 is position 0".
    # The unresolved status still travels with the record, so nothing is claimed.
    if len(cells) != len(column_order):
        return "row_has_a_different_number_of_cells_than_columns"
    if len(set(str(c) for c in column_order)) != len(column_order):
        return "column_order_contains_duplicate_keys_so_positions_are_ambiguous"
    if reconstruct_cells_by_header(column_order, cells) != cbh:
        return "round_trip_reconstruction_did_not_equal_the_original_mapping"
    return None


def row_index_of(row_id: str) -> Optional[int]:
    """Recover a row's index from its id. The inverse of ``row_id_for``."""
    marker = ":row:"
    if marker not in str(row_id):
        return None
    tail = str(row_id).rsplit(marker, 1)[1]
    return int(tail) if tail.isdigit() else None


def row_id_for(table_id: str, row: dict[str, Any]) -> str:
    """The row's canonical graph node id, so a packet row and a graph row are the same
    thing under the same name."""
    return f"{table_id}:row:{row.get('row_index')}"


def _choose_column_order(header_keys: list[str], source_rows: list[dict[str, Any]]
                         ) -> tuple[list[str], str]:
    """Pick the column order that lets the MOST rows encode positionally.

    Phase 1's resolved header is not always the whole column order. It is empty when no
    header could be resolved (rows then carry positional placeholders ``col_0..col_N``)
    and short when a table has more columns than its header row declared (rows carry the
    resolved keys followed by ``col_<n>``). The rows themselves know the order.

    Taking the LONGEST row sequence is the obvious rule and it is wrong: in
    ``table:block:05230`` thirty-two rows have six keys and one row has seven, so the
    longest sequence forces the other thirty-two into the verbose form — worse than not
    compacting at all. Every distinct sequence is therefore scored by how many rows it
    would actually compact, subject to the resolved header remaining a PREFIX so its
    meanings stay attached to the right positions. Ties break long-then-lexicographic so
    the choice is deterministic.

    Nothing here is trusted: whatever this returns, every row is still round-trip checked
    individually, and a row that fails keeps its original mapping.
    """
    sequences = {tuple(str(k) for k in (r.get("cells_by_header") or {}))
                 for r in source_rows if r.get("cells_by_header")}
    candidates = [tuple(header_keys)] if header_keys else []
    candidates += [sq for sq in sequences
                   if not header_keys or tuple(header_keys) == sq[:len(header_keys)]]
    best, best_key = list(header_keys), (-1, 0, ())
    source = "phase1_resolved_header_keys"
    for cand in candidates:
        if not cand:
            continue
        compacted = sum(1 for r in source_rows
                        if positional_encoding_is_lossless(list(cand), r) is None)
        key = (compacted, len(cand), cand)
        if key > best_key:
            best_key, best = key, list(cand)
    if list(best) != list(header_keys):
        source = ("derived_from_the_row_mappings_header_unresolved" if not header_keys
                  else "phase1_resolved_header_keys_extended_with_row_placeholders")
    return best, source


def complete_table_document(table: dict[str, Any], *,
                            clause_path: Optional[str] = None,
                            section_title: Optional[str] = None) -> dict[str, Any]:
    """Every row of one Phase 1 table, in source order, column-indexed where that is
    provably lossless and verbose where it is not.

    Raises ``SourceDocumentError`` rather than returning a partial document: a caller that
    silently accepted an incomplete table would be the exact failure this module exists to
    prevent.
    """
    table_id = str(table.get("table_id") or "")
    if not table_id:
        raise SourceDocumentError("table record has no table_id")
    source_rows = list(table.get("rows") or [])
    declared = table.get("row_count")
    if declared is not None and int(declared) != len(source_rows):
        raise SourceDocumentError(
            f"{table_id}: row_count={declared} but tables.jsonl carries "
            f"{len(source_rows)} rows; the source disagrees with itself and no packet "
            f"may paper over it")

    # The COMPLETE resolved header strings, stated once. For a multi-level header these are
    # the full joined paths ("ISO 15118-20 certificate profiles | Version | SerialNumber"),
    # not the leaf labels — a leaf alone does not carry the column's meaning.
    column_order = [str(k) for k in (table.get("header_keys") or [])]
    column_order, column_order_source = _choose_column_order(column_order, source_rows)

    # Per-row keys that are constant across the table are stated once. A factorisation, not
    # a summary: a row that differs still carries its own value inline.
    defaults: dict[str, Any] = {}
    for key in ("row_role", "row_role_reason", "header_resolution_status",
                "fragment_id", "source_block_id"):
        values = {json.dumps(r.get(key), sort_keys=True) for r in source_rows}
        if len(values) == 1 and source_rows:
            defaults[key] = source_rows[0].get(key)

    rows: list[dict[str, Any]] = []
    positional = verbose = 0
    verbose_reasons: dict[str, int] = {}
    for r in source_rows:                       # SOURCE ORDER, every row, no filtering
        entry: dict[str, Any] = {"row_id": row_id_for(table_id, r)}
        reason = positional_encoding_is_lossless(column_order, r)
        if reason is None:
            # position -> column_order, verified by round trip on this exact row
            entry["cells"] = list(r.get("cells") or [])
            positional += 1
        else:
            # Uncertain mappings are never simplified. The row keeps the original verbose
            # representation, plus the raw cells, plus the reason it could not be compacted.
            entry["cells_by_header"] = r.get("cells_by_header") or {}
            entry["cells"] = list(r.get("cells") or [])
            entry["raw_cells"] = list(r.get("raw_cells") or [])
            entry["verbose_because"] = reason
            verbose += 1
            verbose_reasons[reason] = verbose_reasons.get(reason, 0) + 1
        # a per-row field that disagrees with the table-level default travels with the row
        for key in ("row_role", "row_role_reason", "header_resolution_status",
                    "fragment_id", "source_block_id"):
            if key not in defaults:
                entry[key] = r.get(key)
        rows.append(entry)

    doc: dict[str, Any] = {
        "record_kind": "complete_table",
        "table_id": table_id,
        "caption_number": table.get("caption_number"),
        "caption": table.get("caption"),
        "section_id": table.get("section_id"),
        "section_title": section_title,
        "clause_path": [p.strip() for p in str(clause_path or "").split(">") if p.strip()],
        "clause_path_text": clause_path,
        "column_order": column_order,
        "column_order_source": column_order_source,
        "column_order_note": (
            "the COMPLETE resolved header string for each column, in order. A row's "
            "`cells` map to these BY POSITION: cells[i] is the value of column_order[i]. "
            "A row that carries `cells_by_header` instead could not be encoded "
            "positionally without loss and states why in `verbose_because`. When "
            "`column_order_source` is `derived_from_the_row_mappings_header_unresolved` "
            "the column NAMES are Phase 1 placeholders and carry no meaning — "
            "`header_resolution_status` and `header_rows_raw` are the authority on what "
            "the columns actually are."),
        "header_resolution_status": table.get("header_resolution_status"),
        "header_confidence": table.get("header_confidence"),
        "header_levels": table.get("header_levels"),
        "header_width": table.get("header_width"),
        "header_rows_raw": table.get("header_rows_raw") or [],
        # rows Phase 1 classified as neither header nor data are carried verbatim too,
        # so "every row is accounted for" is a checkable statement rather than a promise
        "ignored_rows_raw": table.get("ignored_rows_raw") or [],
        "row_accounting": table.get("row_accounting") or {},
        "merge_status": table.get("merge_status"),
        "is_multi_fragment": table.get("is_multi_fragment"),
        "fragment_block_ids": list(table.get("fragment_block_ids") or []),
        "provenance": {
            "source_block_ids": list(table.get("source_block_ids") or []),
            "source_line_no": table.get("source_line_no"),
            "page_indices": list(table.get("page_indices") or []),
            "physical_page": table.get("physical_page"),
        },
        "row_field_defaults": defaults,
        "row_field_defaults_note": (
            "these values hold for EVERY row and are stated once instead of on each row; "
            "a row that differed would carry its own value inline. No row was omitted."),
        "row_representation": {
            "column_indexed_rows": positional,
            "verbose_rows": verbose,
            "verbose_reasons": dict(sorted(verbose_reasons.items())),
            "round_trip_verified": True,
            "note": ("every column-indexed row was checked by reconstructing "
                     "cells_by_header from column_order + cells and requiring exact "
                     "equality with the original mapping"),
        },
        "source_row_count": len(source_rows),
        "rows": rows,
        "completeness": {},
        "delivery_contract": (
            "This table is COMPLETE: every row Phase 1 parsed is present, in source order, "
            "with its row id. No row was sampled, batched, truncated or replaced by a "
            "summary, and no cell text was shortened. Columns are named once in "
            "`column_order`; a row's `cells` map to them by position."),
    }
    doc["completeness"] = table_completeness(doc)
    _assert_complete(doc)
    _assert_round_trip(doc, source_rows)
    return doc


def _assert_round_trip(doc: dict[str, Any], source_rows: list[dict[str, Any]]) -> None:
    """Re-derive every row's mapping from the document alone and require exact equality.

    Deliberately independent of the encoder: it reads the finished document the way a
    consumer would, so an encoder bug cannot certify itself.
    """
    by_index = {row_id_for(doc["table_id"], r): r for r in source_rows}
    cols = doc["column_order"]
    bad: list[str] = []
    for row in doc["rows"]:
        original = (by_index[row["row_id"]].get("cells_by_header") or {})
        if "cells_by_header" in row:
            recovered = row["cells_by_header"]
        else:
            recovered = reconstruct_cells_by_header(cols, row["cells"])
        if recovered != original:
            bad.append(row["row_id"])
    if bad:
        raise SourceDocumentError(
            f"{doc['table_id']}: round-trip reconstruction failed for {bad[:5]}; the "
            f"column-indexed encoding is only admissible when it is exact")


def table_completeness(doc: dict[str, Any]) -> dict[str, Any]:
    """The three assertions the packet has to be able to make about itself."""
    rows = doc.get("rows") or []
    ids = [str(r.get("row_id")) for r in rows]
    # The row id IS the index (`<table_id>:row:<row_index>`), so a separate `row_index`
    # field would be a second copy of the same fact and a second thing to keep in step.
    indices = {int(i) for i in (row_index_of(x) for x in ids) if i is not None}
    expected = set(range(doc.get("source_row_count") or 0))
    from collections import Counter
    duplicated = sorted(i for i, n in Counter(ids).items() if n > 1)
    missing = sorted(f"{doc['table_id']}:row:{i}" for i in (expected - indices))
    return {
        "included_row_count": len(rows),
        "source_row_count": doc.get("source_row_count"),
        "missing_row_ids": missing,
        "duplicated_primary_row_ids": duplicated,
        "rows_carrying_raw_cells": sum(1 for r in rows if "raw_cells" in r),
        "column_indexed_rows": sum(1 for r in rows if "cells_by_header" not in r),
        "verbose_rows": sum(1 for r in rows if "cells_by_header" in r),
        "row_roles": sorted({str(r.get("row_role", (doc.get("row_field_defaults") or {})
                                        .get("row_role"))) for r in rows}),
        "batched": False,
        "sampled": False,
        "truncated": False,
    }


def _assert_complete(doc: dict[str, Any]) -> None:
    c = doc["completeness"]
    # Duplicates first: a duplicated row_index also LOOKS like a missing one, and
    # reporting the wrong cause sends the reader to the wrong end of the pipeline.
    if c["duplicated_primary_row_ids"]:
        raise SourceDocumentError(
            f"{doc['table_id']}: duplicated_primary_row_ids="
            f"{c['duplicated_primary_row_ids'][:5]}")
    if c["included_row_count"] != c["source_row_count"]:
        raise SourceDocumentError(
            f"{doc['table_id']}: included_row_count={c['included_row_count']} != "
            f"source_row_count={c['source_row_count']}")
    if c["missing_row_ids"]:
        raise SourceDocumentError(
            f"{doc['table_id']}: missing_row_ids={c['missing_row_ids'][:5]}")


def mark_target_row(doc: dict[str, Any], target_row_id: str) -> dict[str, Any]:
    """Return a copy of ``doc`` with the field-semantics target row marked.

    The complete table travels with the packet as SUPPORTING context; exactly one row is
    the extraction target. Marking it in the record — rather than trusting the model to
    match a row index out of the metadata — is what keeps "the full table is available"
    from turning into "extract semantics for whichever row looks interesting".
    """
    rows = []
    hits = 0
    for r in doc.get("rows") or []:
        r = dict(r)
        is_target = str(r.get("row_id")) == str(target_row_id)
        r["is_target_row"] = is_target
        hits += int(is_target)
        rows.append(r)
    if hits != 1:
        raise SourceDocumentError(
            f"{doc.get('table_id')}: target row {target_row_id!r} matched {hits} rows; "
            f"exactly one is required")
    out = dict(doc)
    out["rows"] = rows
    out["target_row_id"] = target_row_id
    out["record_kind"] = "complete_table_with_marked_target_row"
    out["delivery_contract"] = (
        out["delivery_contract"] + " Exactly one row carries `is_target_row: true`; it is "
        "the ONLY row you are extracting semantics for. Every other row is context for "
        "resolving the header and the column meanings.")
    return out


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------

def complete_figure_document(figure: dict[str, Any], *,
                             block_texts: Optional[dict[str, str]] = None,
                             linked_requirement_ids: Optional[list[str]] = None,
                             linked_block_ids: Optional[list[str]] = None,
                             clause_path: Optional[str] = None,
                             section_title: Optional[str] = None) -> dict[str, Any]:
    """The complete available figure record — description uncropped, no short summary
    standing in for it.

    A figure in this corpus is reachable only through its caption and its
    ``detailed_description``: there is no image to look at. Shortening either is the same
    as deleting the figure, so both travel whole.
    """
    figure_id = str(figure.get("figure_id") or "")
    if not figure_id:
        raise SourceDocumentError("figure record has no figure_id")
    detailed = figure.get("detailed_description")
    blocks = {bid: (block_texts or {}).get(bid, "")
              for bid in (figure.get("source_block_ids") or [])}
    if figure.get("image_block_id"):
        blocks.setdefault(str(figure["image_block_id"]),
                          (block_texts or {}).get(str(figure["image_block_id"]), ""))
    return {
        "record_kind": "complete_figure",
        "figure_id": figure_id,
        "caption_number": figure.get("caption_number"),
        "caption": figure.get("caption"),
        "detailed_description": detailed,
        "detailed_description_present": bool(detailed),
        "detailed_description_chars": len(str(detailed or "")),
        "summary_short": figure.get("summary_short"),
        "from_image_description": figure.get("from_image_description"),
        "section_id": figure.get("section_id"),
        "section_title": section_title,
        "clause_path": clause_path,
        "clause_context": figure.get("clause_context"),
        "associated_source_text_by_block": blocks,
        "linked_requirement_ids": sorted(linked_requirement_ids or []),
        "linked_block_ids": sorted(linked_block_ids or list(blocks)),
        "provenance": {
            "source_block_ids": list(figure.get("source_block_ids") or []),
            "caption_block_id": figure.get("caption_block_id"),
            "image_block_id": figure.get("image_block_id"),
            "image_path": figure.get("image_path"),
            "source_line_no": figure.get("source_line_no"),
            "page_indices": list(figure.get("page_indices") or []),
            "start_page_index": figure.get("start_page_index"),
            "end_page_index": figure.get("end_page_index"),
            "physical_page": figure.get("physical_page"),
            "bbox": figure.get("bbox"),
        },
        "delivery_contract": (
            "This figure record is COMPLETE: the caption and the detailed description are "
            "uncropped, every associated source block is included, and no shortened "
            "summary has been substituted for the description."),
    }


def group_field_ids_by_owning_message(field_ids: list[str]) -> dict[str, Any]:
    """Group a stage's field inventory by owning message, losing NO id.

    A stage's ``field_ids`` are ``field:<Message>.<Field>``, so an ungrouped list repeats
    the owner on every line and tells the model nothing about which message a field
    belongs to. Grouping states the ownership explicitly. Every id is still present —
    this is a restructuring, not a summary, and ``field_id_total`` plus
    ``all_field_ids_present`` make that checkable at a glance.
    """
    groups: dict[str, list[str]] = {}
    ungrouped: list[str] = []
    for fid in field_ids:
        s = str(fid)
        body = s.split(":", 1)[1] if s.startswith("field:") else s
        if "." in body:
            owner, _ = body.split(".", 1)
            groups.setdefault(f"message:{owner}", []).append(s)
        else:
            ungrouped.append(s)
    grouped = [{"owning_message": owner, "field_count": len(sorted(ids)),
                "field_ids": sorted(ids)}
               for owner, ids in sorted(groups.items())]
    total = sum(g["field_count"] for g in grouped) + len(ungrouped)
    return {
        "fields_by_owning_message": grouped,
        "fields_with_no_resolvable_owner": sorted(ungrouped),
        "field_id_total": total,
        "all_field_ids_present": total == len(field_ids),
        "note": ("grouped by owner for readability; NO field id was dropped, sampled or "
                 "summarised — field_id_total equals the stage's field count"),
    }


# ============================================================================
#  phase_2.prompting.packets
# ============================================================================
# Evidence packets — the structured input to a prompt family.
#
# The model never receives arbitrary overlapping chunks. It receives a packet with seven
# named sections, each with a different authority, and the renderer keeps them apart:
#
#     primary_evidence               the exact record being enriched — never truncated
#     bounded_neighbouring_context   labelled semantic neighbours, capped
#     linked_evidence                records the primary evidence explicitly references
#     fsm_authority                  authoritative topology (fixed; not citable as text)
#     derived_context                paraphrases and summaries — NEVER groundable
#     candidate_entities             ids to choose among; choosing is not evidence
#     metadata                       ids, section, clause path, roles, applicability cues
#
# If the primary evidence alone exceeds its family's budget the packet is marked
# ``context_too_large`` **with the measured size**, and nothing is silently cut. When the
# total budget is exceeded, context is removed in the family's declared ``drop_order`` and
# every excluded id is recorded, so a prompt fixture always says what it left out.
# ----------------------------------------------------------------------------

class PacketError(ValueError):
    pass


@dataclass
class EvidenceItem:
    item_id: str
    text: str
    label: Optional[str] = None       # a NEIGHBOUR_LABELS value for neighbour items
    kind: Optional[str] = None
    extra: dict[str, Any] = field(default_factory=dict)
    # A structured source record (a complete table, a complete figure, a stage card).
    # Carried as an OBJECT, not as a JSON string inside a JSON string: nesting it as text
    # escapes every quote in every cell, which inflates a large table by roughly a fifth
    # and makes the snapshot unreadable for the human who has to review it. `text` still
    # holds the serialised form, because that is what a quote grounds against.
    record: Optional[dict[str, Any]] = None

    def size(self) -> int:
        return len(self.text or "")

    def to_dict(self, preview_chars: int = 0) -> dict[str, Any]:
        d: dict[str, Any] = {"id": self.item_id}
        if self.label:
            d["label"] = self.label
        if self.kind:
            d["kind"] = self.kind
        d.update(self.extra)
        if self.record is not None:
            # A structured record is never previewed: half a table is not a table.
            d["record"] = self.record
            return d
        text = self.text or ""
        if preview_chars and len(text) > preview_chars:
            text = text[:preview_chars]
            d["preview_truncated_to_chars"] = preview_chars
        d["text"] = text
        return d


def structured_item(item_id: str, record: dict[str, Any], *, kind: str,
                    label: Optional[str] = None,
                    extra: Optional[dict[str, Any]] = None) -> EvidenceItem:
    """An evidence item whose payload is a complete structured record."""
    return EvidenceItem(
        item_id=item_id,
        text=json.dumps(record, ensure_ascii=False, sort_keys=False, indent=1),
        label=label, kind=kind, extra=dict(extra or {}), record=record)


@dataclass
class EvidencePacket:
    """One family's input for one unit."""
    unit_id: str
    unit_type: str
    family: str
    metadata: dict[str, Any] = field(default_factory=dict)
    primary: list[EvidenceItem] = field(default_factory=list)
    neighbours: list[EvidenceItem] = field(default_factory=list)
    linked: list[EvidenceItem] = field(default_factory=list)
    fsm: list[EvidenceItem] = field(default_factory=list)
    derived: list[EvidenceItem] = field(default_factory=list)
    candidates: list[dict[str, Any]] = field(default_factory=list)
    # populated by `apply_policy`
    excluded: list[dict[str, Any]] = field(default_factory=list)
    status: str = "ok"        # ok | context_too_large | primary_evidence_empty
    measurements: dict[str, Any] = field(default_factory=dict)

    def primary_text(self) -> str:
        """The concatenated primary evidence — the ONLY thing a quote may ground in."""
        return "\n".join(i.text for i in self.primary)

    def linked_text(self) -> str:
        return "\n".join(i.text for i in self.linked)

    def included_ids(self) -> dict[str, list[str]]:
        return {
            SECTION_PRIMARY: [i.item_id for i in self.primary],
            SECTION_NEIGHBOUR: [i.item_id for i in self.neighbours],
            SECTION_LINKED: [i.item_id for i in self.linked],
            SECTION_FSM: [i.item_id for i in self.fsm],
            SECTION_DERIVED: [i.item_id for i in self.derived],
            SECTION_CANDIDATES: [str(c.get("id")) for c in self.candidates],
        }

    def excluded_ids(self) -> list[str]:
        return [str(e.get("id")) for e in self.excluded]


def preview_chars_for(item: EvidenceItem, policy: ContextPolicy) -> int:
    """0 (= no preview) for a PROTECTED neighbour, the family's preview cap otherwise.

    A protected neighbour is protected because the extraction is impossible without it —
    the complete owning table for a field row, the complete referenced requirement body
    for a transition. Previewing it to 300 characters is truncation with a friendlier
    name, and it is invisible in the packet's own accounting because the preview happens
    at render time. The drop loop and the renderer both go through this function so they
    cannot disagree about what was actually sent.
    """
    if item.record is not None:
        return 0
    if item.label and item.label in policy.protected_neighbour_labels:
        return 0
    return policy.neighbour_preview_chars


def _dedupe(items: list[EvidenceItem], already: set[str]) -> tuple[list[EvidenceItem],
                                                                   list[dict[str, Any]]]:
    """Drop an item whose id or exact text is already present in a higher-priority
    section. Duplicate evidence is removed BEFORE any budget decision, so a duplicate
    never displaces a distinct neighbour."""
    kept, dropped = [], []
    seen_text: set[str] = set()
    for it in items:
        key = (it.text or "").strip()
        if it.item_id in already:
            dropped.append({"id": it.item_id, "section": SECTION_NEIGHBOUR,
                            "reason": "duplicate_of_higher_priority_evidence"})
            continue
        if key and key in seen_text:
            dropped.append({"id": it.item_id, "section": SECTION_NEIGHBOUR,
                            "reason": "duplicate_evidence_text"})
            continue
        seen_text.add(key)
        kept.append(it)
    return kept, dropped


def apply_policy(packet: EvidencePacket, family: PromptFamilySpec) -> EvidencePacket:
    """Enforce the family's context policy and size budget on a packet.

    Priority: primary evidence, then structured metadata, then directly linked evidence,
    then neighbouring overlap, then candidates. Removal order is the family's declared
    ``drop_order``. Primary evidence, table headers for a row, referenced requirement
    bodies for transition semantics, the legal output vocabularies and the provenance ids
    are in ``never_drop`` and are never removed.
    """
    pol, bud = family.context, family.budget
    excluded: list[dict[str, Any]] = []

    if not packet.primary:
        raise PacketError(f"{family.name}/{packet.unit_id}: a packet must carry primary "
                          f"evidence; the record being enriched is never optional")
    if not packet.primary_text().strip():
        # The record exists but Phase 1 has no body for it (an FSM-reference-only
        # requirement, for example). That is a real corpus state and the correct model
        # response is abstention — so it is declared rather than shipped as a blank.
        packet.status = "primary_evidence_empty"

    # --- 1. policy admissibility -------------------------------------------
    admissible: list[EvidenceItem] = []
    for it in packet.neighbours:
        if it.label not in NEIGHBOUR_LABELS:
            excluded.append({"id": it.item_id, "section": SECTION_NEIGHBOUR,
                             "reason": f"unlabelled_or_unknown_neighbour_label:{it.label}"})
            continue
        if it.label not in pol.allowed_neighbour_labels:
            excluded.append({"id": it.item_id, "section": SECTION_NEIGHBOUR,
                             "reason": f"label_not_allowed_for_family:{it.label}"})
            continue
        if (not pol.cross_section_neighbours_allowed
                and it.extra.get("same_section") is False
                and it.label in ("previous_same_section", "next_same_section")):
            excluded.append({"id": it.item_id, "section": SECTION_NEIGHBOUR,
                             "reason": "cross_section_neighbour_without_explicit_reference"})
            continue
        admissible.append(it)

    admissible, dupes = _dedupe(admissible,
                                {i.item_id for i in packet.primary + packet.linked})
    excluded.extend(dupes)

    if len(admissible) > pol.max_neighbours:
        for it in admissible[pol.max_neighbours:]:
            excluded.append({"id": it.item_id, "section": SECTION_NEIGHBOUR,
                             "reason": "over_max_neighbours"})
        admissible = admissible[:pol.max_neighbours]
    packet.neighbours = admissible

    if not pol.include_derived_context and packet.derived:
        for it in packet.derived:
            excluded.append({"id": it.item_id, "section": SECTION_DERIVED,
                             "reason": "derived_context_not_admitted_by_family"})
        packet.derived = []
    if not pol.include_fsm_authority and packet.fsm:
        for it in packet.fsm:
            excluded.append({"id": it.item_id, "section": SECTION_FSM,
                             "reason": "fsm_authority_not_admitted_by_family"})
        packet.fsm = []
    if pol.require_fsm_authority and not packet.fsm:
        raise PacketError(f"{family.name}/{packet.unit_id}: this family requires FSM "
                          f"authority context and the packet has none")
    if pol.require_referenced_requirement_bodies and not packet.linked:
        raise PacketError(
            f"{family.name}/{packet.unit_id}: this family requires the COMPLETE bodies of "
            f"the referenced requirements; an id-only packet forces abstention")
    if not pol.include_candidates and packet.candidates:
        for c in packet.candidates:
            excluded.append({"id": str(c.get("id")), "section": SECTION_CANDIDATES,
                             "reason": "candidates_not_admitted_by_family"})
        packet.candidates = []
    if len(packet.candidates) > pol.max_candidates:
        for c in packet.candidates[pol.max_candidates:]:
            excluded.append({"id": str(c.get("id")), "section": SECTION_CANDIDATES,
                             "reason": "over_max_candidates"})
        packet.candidates = packet.candidates[:pol.max_candidates]

    # --- 2. measure --------------------------------------------------------
    def total_of(items: Iterable[EvidenceItem], cap: int = 0) -> int:
        return sum(min(i.size(), cap) if cap else i.size() for i in items)

    def neighbour_total(items: Iterable[EvidenceItem]) -> int:
        """Measure a neighbour at the size it will actually be RENDERED at."""
        return sum(min(i.size(), c) if (c := preview_chars_for(i, pol)) else i.size()
                   for i in items)

    primary_chars = total_of(packet.primary)
    too_large_reason: Optional[str] = None
    over_primary = primary_chars > bud.primary_max_chars
    # NOT a `context_too_large` decision. Package 2 made the RENDERED prompt against the
    # deployment allowance the authoritative ceiling, and the per-section budgets a
    # composition policy — but this line kept setting the status from the section budget,
    # so a packet whose rendered size was comfortably inside the allowance was still
    # labelled too large, carried the "does not fit" NOTE into the prompt, and would have
    # been skipped instead of called. Four applicability_cue figure packets hit exactly
    # that. The over-budget fact is recorded; the verdict belongs to the renderer.

    # --- 3. drop in the declared order until the total fits ----------------
    def measure() -> dict[str, int]:
        return {
            "primary_evidence_chars": total_of(packet.primary),
            "neighbour_context_chars": neighbour_total(packet.neighbours),
            "linked_context_chars": total_of(packet.linked),
            "fsm_context_chars": total_of(packet.fsm),
            "derived_context_chars": total_of(packet.derived,
                                              pol.neighbour_preview_chars),
            "candidate_context_chars": sum(len(str(c)) for c in packet.candidates),
        }

    for step in pol.drop_order:
        m = measure()
        if sum(m.values()) <= bud.total_max_chars:
            break
        if step == "distant_neighbour_context":
            # A protected label is never dropped, however tight the budget: for a field
            # row that is the owning table's header, and for a transition it is the
            # referenced requirement body.
            droppable = [i for i in packet.neighbours
                         if i.label not in pol.protected_neighbour_labels]
            while droppable and sum(measure().values()) > bud.total_max_chars:
                it = droppable.pop()
                packet.neighbours.remove(it)
                excluded.append({"id": it.item_id, "section": SECTION_NEIGHBOUR,
                                 "reason": "budget_exceeded_distant_neighbour_dropped"})
        elif step == "low_priority_derived_context":
            while packet.derived and sum(measure().values()) > bud.total_max_chars:
                it = packet.derived.pop()
                excluded.append({"id": it.item_id, "section": SECTION_DERIVED,
                                 "reason": "budget_exceeded_derived_context_dropped"})
        elif step == "excess_candidate_descriptions":
            while (len(packet.candidates) > 1
                   and sum(measure().values()) > bud.total_max_chars):
                c = packet.candidates.pop()
                excluded.append({"id": str(c.get("id")), "section": SECTION_CANDIDATES,
                                 "reason": "budget_exceeded_candidate_dropped"})
        elif step == "duplicate_evidence":
            pass   # already removed above, before any budget decision

    m = measure()
    total = sum(m.values())
    over_total = total > bud.total_max_chars
    packet.measurements = {
        **m,
        "total_context_chars": total,
        "estimated_total_tokens": estimate_tokens(total),
        "budget": bud.describe(),
        "over_primary_budget": over_primary,
        "over_total_budget": over_total,
        "section_budgets_are_a_composition_policy_not_the_ceiling": (
            "over_primary_budget / over_total_budget say the packet is crowded relative to "
            "this family's composition budget; only the RENDERED size against the "
            "deployment allowance decides context_too_large"),
        "never_dropped": list(pol.never_drop),
        "drop_order_applied": list(pol.drop_order),
        "context_too_large_reason": too_large_reason,
        "protected_neighbours_rendered_in_full": sorted(
            i.item_id for i in packet.neighbours
            if preview_chars_for(i, pol) == 0 and i.label),
        "delivery": {
            "batched": False, "sampled": False, "truncated": False,
            "note": "a record that does not fit is declared, never cut",
        },
    }
    packet.excluded = excluded
    return packet


# ============================================================================
#  phase_2.prompting.families_fgh
# ============================================================================
# Packages F, G and H — the redesigned semantic-enrichment families.
#
# WHY THESE ARE IN THEIR OWN MODULE
# ---------------------------------
# ``registry.py`` holds the eight families frozen before Package F and the reasoning that
# produced them. Appending nine more to it would bury that reasoning in a 2,000-line file.
# The registry still imports every family and remains the ONE place ``REGISTRY`` is built —
# a family defined here and not exported there would be unschedulable, and
# ``phase2_config.ALL_FAMILIES`` derives from ``FAMILY_NAMES``, so the failure would present
# as "the family made no calls" rather than as an import error.
#
# WHAT PACKAGE F CHANGED ABOUT FAMILY DESIGN
# ------------------------------------------
# The pre-F families ask one question and get one answer: a modality, an actor, a summary, a
# keyword list. That shape is right for routing metadata and wrong for semantics, because a
# single ISO requirement routinely carries an obligation, two conditions, an exception, a
# timing constraint and a postcondition — and a singular schema teaches the model to return
# one of them. Every family here is LIST-shaped and multi-item by contract, and each one says
# so in its own instruction, because a schema that *permits* many items and an instruction
# that *expects* one still yields one.
#
# Three things are shared and nothing else is: the standing prohibitions preamble (imported
# from ``registry``), the item SHAPES in ``open_semantics``, and the renderer. Every
# ``semantic_task``, ``system`` and ``instruction`` below is written for its own source
# family, and ``registry.specialisation_report`` checks that they are all distinct.
#
# THE SOURCE-ROLE AUTHORITY RULE
# ------------------------------
# ``definition_semantics``, ``note_semantics`` and ``example_semantics`` exist because
# Package E left definition-entry, NOTE and EXAMPLE source units ``EXPLICITLY_UNSUPPORTED``.
# They are three families and not one, even though the input is "a short non-normative
# passage" in all three cases, because the three roles have three different *authorities* and
# the whole risk in enriching them is authority leakage: a NOTE read as an obligation, an
# EXAMPLE generalised into a universal rule, a definition's derived paraphrase cited as if it
# were the definiens. One family with three input schemas would have one system prompt
# carrying all three warnings, which is how the warning that matters gets diluted. The
# deterministic backstop is ``open_semantics.AUTHORITY_MODALITY_DOMAIN``, enforced in
# ``pass2_semantics`` — the prompt states the rule, the validator enforces it.
# ----------------------------------------------------------------------------

# The preamble is imported from `contracts`, not from `registry`: `registry` imports THIS
# module to build REGISTRY, so importing it back is a cycle — one that only surfaced when a
# test imported `families_fgh` first. Two copies of a standing prohibition is two chances
# for one of them to be relaxed, so it stays a single constant, just not in `registry`.
_SAFETY = SAFETY_PREAMBLE

#: Appended to every Package F system prompt. It states the ONE thing every F family must
#: get right and no pre-F family had to think about: an F family emits MANY items, and the
#: acceptance is per item.
_F_MULTI = (
    "\nHOW YOUR OUTPUT IS JUDGED (this is Package F's contract, and it is not a "
    "formality):\n"
    "- Every list you return is judged ITEM BY ITEM. One malformed or ungrounded item is "
    "dropped WITH ITS REASON RECORDED; its valid siblings publish. You are therefore "
    "never trading a weak item against a strong one, and withholding a good item to keep "
    "a response 'clean' loses information for nothing.\n"
    "- Return EVERY distinct item the evidence supports. One item from a passage that "
    "states four things is the characteristic failure of this contract, not a "
    "conservative answer.\n"
    "- `quote` is always VERBATIM from the AUTHORITATIVE SOURCE EVIDENCE, copied "
    "character for character. Do not tidy, join, elide or re-punctuate it.\n"
    "- Do NOT return a `grounding_class`. Which evidence zone your quote came from is "
    "resolved by the validator, not asserted by you.\n"
    "- Vocabularies that are OPEN are genuinely open: write the actor, action, object, "
    "entity, concept and applicability dimension AS THE SOURCE NAMES THEM. Do not map a "
    "term onto a nearby one you have seen before, and do not drop a term because it is "
    "not one you recognise.")

_APPLICABILITY_INSTRUCTION = (
    "- `applicability_candidates`: when the evidence itself says WHICH SITUATIONS this "
    "material applies to, return one item per statement. `dimension` and `value` are OPEN "
    "— name the dimension the source implies (energy transfer family, connection type, "
    "control mode, authorisation mode, environment, participant role, certificate "
    "context, protocol stage, directionality, service variant, or anything else the "
    "source actually distinguishes) in the source's own words. `source_surface` is the "
    "phrase you read the dimension OFF; `quote` is the verbatim sentence. These publish "
    "as CANDIDATES that never override a deterministic value — if the metadata already "
    "carries a deterministic value you believe the text contradicts, say so in "
    "`conflicts_with_deterministic_value` rather than returning the value you prefer.")

_RELATION_INSTRUCTION = (
    "- `relation_proposals`: propose a relation ONLY where the quote states or necessarily "
    "implies it. Endpoints are SURFACES in the source's own words, not ids — you are not "
    "given the id registry and inventing an id is worse than naming the surface. "
    f"`relation` must be one of {list(LLM_ELIGIBLE_RELATIONS)}. `support_type=co_mention` "
    "is a legal, useful answer for two entities that merely appear together; it is "
    "recorded and never published as an edge, so use it instead of upgrading a "
    "co-occurrence into a relation.")

_HIERARCHY_INSTRUCTION = (
    "- `hierarchy_candidates`: propose a grouping ONLY where the evidence supports it. "
    "These are candidates for a later phase, never a hierarchy — do not force every item "
    "into one, and do not invent a parent to make a tree.")


def _f_output(schema_id: str, *, required: dict, optional: dict,
              open_fields: tuple[str, ...], abstentions: tuple[str, ...],
              extra_item_schemas: dict | None = None,
              extra_item_enums: dict | None = None) -> OutputContract:
    """Assemble an F-family contract from the shared shapes plus its own fields."""
    schemas, enums = open_item_schemas(*open_fields)
    schemas.update(extra_item_schemas or {})
    enums.update(extra_item_enums or {})
    return OutputContract(
        schema_id=schema_id,
        required=dict(required), optional=dict(optional),
        item_schemas=schemas, item_enums=enums,
        required_abstention_categories=tuple(abstentions))


def _f_grounding(*open_fields: str, token_fields: tuple[str, ...] = (),
                 routing_fields: tuple[str, ...] = ("summary",),
                 sections: tuple[str, ...] = (SECTION_PRIMARY,),
                 extra_quote_fields: tuple[tuple[str, str], ...] = ()) -> GroundingRule:
    return GroundingRule(
        token_grounded_fields=token_fields,
        quote_grounded_item_fields=open_grounded_fields(*open_fields) + extra_quote_fields,
        ungrounded_routing_fields=routing_fields,
        groundable_sections=sections)


# ===========================================================================
# PACKAGE F — the three families Package E left EXPLICITLY_UNSUPPORTED
# ===========================================================================

# ---------------------------------------------------------------------------
# F9 · definition_semantics
# ---------------------------------------------------------------------------
# 73 definition_entry source units. Phase 1 already owns the term, the definiens span, the
# clause number, the alias links and the declared OCR anomalies (`definiens_status`,
# `entry_boundary_status`, `definition_status`) — all deterministic, all in the metadata.
# What it does NOT own is what the definition DISTINGUISHES itself from, what it scopes
# itself to, and which other entities it refers to, and those are what make a definition
# traversable rather than merely retrievable.
F_DEFINITION_SEMANTICS = PromptFamilySpec(
    name="definition_semantics", version="1", layer=2, kind="generation",
    semantic_task="Read ONE clause-3 definition entry into its scope qualifiers, its "
                  "distinctions from neighbouring terms, and the entities its definiens "
                  "names.",
    applies_to=("source_unit", "definition"),
    input_evidence_schemas=("definition_entry",),
    required_metadata=("unit_id", "section_id", "section_title", "clause_path",
                       "discourse_role", "authority_class", "source_unit_id",
                       "term_surface", "declared_definition_status"),
    system=_SAFETY + (
        "TASK SCOPE: one definition entry from the terms-and-definitions clause.\n"
        "THE DEFINITION TEXT IS AUTHORITATIVE AND YOUR READING OF IT IS NOT. Phase 1 "
        "already holds this entry's term, its definiens span, its clause number, its "
        "declared alias links and any OCR anomaly it carries; they are in the metadata and "
        "restating them is not a finding. Your structured interpretation is DERIVED: it "
        "supports retrieval and can never be cited in place of the definiens.\n"
        "A definition is DEFINITIONAL authority, not normative. It states what a term "
        "means. Even where the definiens contains 'shall', you are not extracting an "
        "obligation from it — a requirement that uses the term is where the obligation "
        "lives, and this family does not reach it.\n"
        "This corpus's clause 3 is OCR'd, and Phase 1 declares six entries anomalous by "
        "STRUCTURE. If `declared_definition_status` says the entry is malformed or its "
        "definiens is missing, that is a fact about the source: report what is present and "
        "name the gap. Do not reconstruct a definiens that is not there."
        + _F_MULTI),
    instruction=(
        "Extract this definition's structure.\n"
        "- `canonical_term` is the term VERBATIM as the entry writes it, including its "
        "case. If the entry's term is not recoverable, omit it and name the category in "
        "`abstentions`.\n"
        "- `aliases` are only forms the ENTRY ITSELF declares — a parenthesised "
        "abbreviation, an 'also known as'. A form you have seen elsewhere in the "
        "specification is not an alias declared here.\n"
        "- `definition_statement` restates the definiens in one sentence for routing. It "
        "is DERIVED text and is never citable.\n"
        "- `scope_qualifiers`: each phrase that narrows where the term applies "
        "('in the context of ...', 'for AC charging', 'within this document'), with its "
        "verbatim quote.\n"
        "- `distinctions`: each place the entry separates this term from a related one "
        "('as opposed to', 'excluding', 'unlike'), with the other term named as the source "
        "names it.\n"
        "- `entity_mentions`: every protocol entity, message, field or other defined term "
        "the definiens NAMES.\n"
        + _RELATION_INSTRUCTION + "\n" + _APPLICABILITY_INSTRUCTION + "\n"
        + _HIERARCHY_INSTRUCTION + "\n"
        "- `source_defects`: anything the entry itself makes unreadable — a truncated "
        "definiens, two entries run together, a term with no definiens. Report it; do not "
        "repair it."),
    output=_f_output(
        "definition_semantics/1",
        required={"definition_statement": "str", "entity_mentions": "list"},
        optional={"canonical_term": "str", "aliases": "list", "scope_qualifiers": "list",
                  "distinctions": "list", "applicability_candidates": "list",
                  "relation_proposals": "list", "hierarchy_candidates": "list",
                  "source_defects": "list", "query_intents": "list"},
        open_fields=("entity_mentions", "applicability_candidates", "relation_proposals",
                     "hierarchy_candidates"),
        abstentions=("canonical_term", "aliases", "scope_qualifiers", "distinctions",
                     "entity_mentions", "applicability_candidates", "relation_proposals",
                     "hierarchy_candidates", "source_defects"),
        extra_item_schemas={
            "scope_qualifiers": {"required": {"text": "str", "quote": "str"}},
            "distinctions": {"required": {"other_term": "str", "quote": "str"},
                             "optional": {"basis": "str"}},
            "source_defects": {"required": {"defect": "str", "quote": "str"}},
        }),
    context=ContextPolicy(
        allowed_neighbour_labels=("previous_same_section", "next_same_section",
                                  "parent_section"),
        max_neighbours=2, neighbour_preview_chars=400,
        include_parent_section_title=True, include_derived_context=False,
        rationale="Clause 3 entries are adjacent and frequently contrast with each other "
                  "('as opposed to the term in 3.24'), so the two adjacent entries are "
                  "genuinely useful for reading a distinction. They are CONTEXT and cannot "
                  "ground: a distinction must be quotable from THIS entry, or the "
                  "neighbouring entry's definiens would become this entry's evidence — "
                  "which is precisely the failure that made `EVSE` ambiguous across "
                  "3.24/3.25 in the first place."),
    budget=SizeBudget(primary_max_chars=8000, neighbour_max_chars=1600,
                      linked_max_chars=0, fsm_max_chars=0, candidate_max_chars=0,
                      derived_max_chars=0, total_max_chars=16000),
    grounding=_f_grounding("entity_mentions", "applicability_candidates",
                           "relation_proposals", "hierarchy_candidates",
                           routing_fields=("definition_statement", "query_intents"),
                           extra_quote_fields=(("scope_qualifiers", "quote"),
                                               ("distinctions", "quote"),
                                               ("source_defects", "quote"))),
    abstention_behaviour=(
        "A one-line entry with no scope qualifier and no distinction returns the statement, "
        "an empty list for each, and the categories in `abstentions`. That is the common "
        "case in this clause, not a failure."),
)

# ---------------------------------------------------------------------------
# F10 · note_semantics
# ---------------------------------------------------------------------------
# 543 note + 4 note_unresolved source units — the single largest unsupported population.
# Phase 1 spent a whole pass establishing that informative and normative text are DISJOINT
# populations (5 evidenced continuations, 4 declared unresolved, 0 NOTE blocks inside any
# normative_text). This family is where that separation could be undone by a paraphrase, so
# the non-normativity rule is stated in the system prompt AND enforced deterministically by
# `AUTHORITY_MODALITY_DOMAIN`: an `informative` authority admits only `informative` and
# `non_normative_or_unspecified`, so an obligation extracted here cannot publish.
F_NOTE_SEMANTICS = PromptFamilySpec(
    name="note_semantics", version="1", layer=2, kind="generation",
    semantic_task="Recover what ONE informative NOTE explains, warns about or clarifies, "
                  "and what normative material it annotates — without turning any of it "
                  "into an obligation.",
    applies_to=("source_unit",),
    input_evidence_schemas=("note", "note_unresolved"),
    required_metadata=("unit_id", "section_id", "section_title", "clause_path",
                       "discourse_role", "authority_class", "source_unit_id",
                       "annotates", "note_association_status"),
    system=_SAFETY + (
        "TASK SCOPE: one NOTE. A NOTE IS INFORMATIVE. It explains, motivates, warns or "
        "clarifies; it never creates an obligation, and neither does anything you extract "
        "from it.\n"
        "This is enforced, not requested. Every item you return is stamped with this "
        "unit's authority class — `informative` — and the validator admits only "
        "`informative` and `non_normative_or_unspecified` modalities under it. An item you "
        "return with `shall` is not published as a weaker claim; it is REJECTED and "
        "recorded, and the useful information in it is lost. So when the NOTE says "
        "'the EVCC shall then retry', extract that as what the note SAYS ABOUT the "
        "requirement — an explanation, with the requirement named in `annotated_targets` — "
        "not as an obligation of your own.\n"
        "If the metadata's `note_association_status` says the association is UNRESOLVED, "
        "Phase 1 could not decide which requirement this NOTE belongs to and neither "
        "should you: extract what the note says and leave `annotated_targets` empty rather "
        "than picking the nearest requirement.\n"
        "The material the NOTE annotates is enriched by its own family against its own "
        "complete record. You are not re-extracting it." + _F_MULTI),
    instruction=(
        "Extract what this NOTE contributes.\n"
        "- `note_function`: what the note is DOING — explaining a mechanism, giving a "
        "rationale, warning of a consequence, clarifying an ambiguity, describing an "
        "exception, or giving implementation guidance. Use the source's own emphasis, and "
        "return one item per distinct function; a NOTE that both explains and warns has "
        "two.\n"
        "- `explanations`: each thing the note asserts about the annotated material, with "
        "its verbatim quote. State it as the note states it.\n"
        "- `implementation_guidance`: advice to an implementer, where the note gives it. "
        "This is guidance, not a requirement, however imperative the wording.\n"
        "- `annotated_targets`: the requirement ids, message names, tables, figures or "
        "section topics this note is ABOUT, each with the quote naming it. Leave empty "
        "when the note does not name its subject.\n"
        "- `entity_mentions`: every protocol entity the note names.\n"
        + _RELATION_INSTRUCTION + "\n" + _APPLICABILITY_INSTRUCTION + "\n"
        + _HIERARCHY_INSTRUCTION + "\n"
        "- `summary` is routing text: not grounded, never citable."),
    output=_f_output(
        "note_semantics/1",
        required={"summary": "str", "note_function": "list", "explanations": "list"},
        optional={"implementation_guidance": "list", "annotated_targets": "list",
                  "entity_mentions": "list", "applicability_candidates": "list",
                  "relation_proposals": "list", "hierarchy_candidates": "list",
                  "exception_explanations": "list", "query_intents": "list"},
        open_fields=("entity_mentions", "applicability_candidates", "relation_proposals",
                     "hierarchy_candidates"),
        abstentions=("note_function", "explanations", "implementation_guidance",
                     "annotated_targets", "entity_mentions", "applicability_candidates",
                     "relation_proposals", "hierarchy_candidates",
                     "exception_explanations"),
        extra_item_schemas={
            "note_function": {"required": {"function": "str", "quote": "str"}},
            "explanations": {"required": {"text": "str", "quote": "str"}},
            "implementation_guidance": {"required": {"text": "str", "quote": "str"}},
            "exception_explanations": {"required": {"text": "str", "quote": "str"}},
            "annotated_targets": {"required": {"target_surface": "str", "quote": "str"},
                                  "optional": {"target_kind": "str"}},
        },
        extra_item_enums={"annotated_targets": {"target_kind": MENTION_KIND}}),
    context=ContextPolicy(
        allowed_neighbour_labels=("previous_same_section", "next_same_section",
                                  "parent_section"),
        max_neighbours=2, neighbour_preview_chars=400,
        include_parent_section_title=True,
        rationale="A NOTE's subject is usually the passage immediately before it, and 68 "
                  "corpus blocks directly follow a NOTE while only 5 are continuations — "
                  "so the neighbours resolve 'this' and nothing more. They are CONTEXT: an "
                  "annotated target must be NAMED in the note's own text, because "
                  "inferring the target from adjacency is exactly the over-attribution "
                  "Phase 1 Pass 2 refused to do with an open note-is-active flag."),
    budget=SizeBudget(primary_max_chars=8000, neighbour_max_chars=1600,
                      linked_max_chars=2000, fsm_max_chars=0, candidate_max_chars=0,
                      derived_max_chars=0, total_max_chars=16000),
    grounding=_f_grounding("entity_mentions", "applicability_candidates",
                           "relation_proposals", "hierarchy_candidates",
                           routing_fields=("summary", "query_intents"),
                           extra_quote_fields=(("note_function", "quote"),
                                               ("explanations", "quote"),
                                               ("implementation_guidance", "quote"),
                                               ("exception_explanations", "quote"),
                                               ("annotated_targets", "quote"))),
    abstention_behaviour=(
        "A NOTE that only cross-references ('NOTE  See 8.3.5.') returns an empty "
        "`explanations`, the reference in `annotated_targets`, and the categories in "
        "`abstentions`."),
)

# ---------------------------------------------------------------------------
# F11 · example_semantics
# ---------------------------------------------------------------------------
# 16 example source units. Tiny population, disproportionate risk: an EXAMPLE reads like a
# rule with concrete values filled in, and generalising one is how a graph acquires a fact
# the specification never stated. The countermeasure is structural — the family's OUTPUT
# SHAPE has no field for a general rule. It has `illustrated_source_claim`, which points at
# the thing being illustrated, and `scenario_*` fields, which are explicitly particular.
F_EXAMPLE_SEMANTICS = PromptFamilySpec(
    name="example_semantics", version="1", layer=2, kind="generation",
    semantic_task="Recover the PARTICULAR scenario ONE EXAMPLE walks through, and identify "
                  "which source claim it illustrates — never the general rule it might "
                  "suggest.",
    applies_to=("source_unit",),
    input_evidence_schemas=("example",),
    required_metadata=("unit_id", "section_id", "section_title", "clause_path",
                       "discourse_role", "authority_class", "source_unit_id"),
    system=_SAFETY + (
        "TASK SCOPE: one EXAMPLE. An EXAMPLE IS ILLUSTRATIVE. It shows ONE case. It is not "
        "a rule, it is not exhaustive, and the values in it are that case's values — not "
        "defaults, not limits, and not the only permitted ones.\n"
        "GENERALISING IS THE FAILURE THIS FAMILY EXISTS TO AVOID. 'EXAMPLE  If the EVCC "
        "requests 200 A ...' does not license a claim that the EVCC requests 200 A, that "
        "200 A is a maximum, or that this branch is what happens generally. This schema "
        "has NO field for a general rule, and that is deliberate: there is nowhere to put "
        "one. If you find yourself wanting to state the underlying rule, put a pointer to "
        "it in `illustrated_source_claim` instead — the rule itself is stated somewhere "
        "normative, and that passage is enriched by its own family.\n"
        "Every item you return is stamped `illustrative` authority and the validator "
        "admits no obligation modality under it." + _F_MULTI),
    instruction=(
        "Describe the scenario this EXAMPLE walks through.\n"
        "- `illustrated_source_claim`: what the example is an example OF, with the quote "
        "that connects them. If the example does not say what it illustrates, leave this "
        "empty and name the category in `abstentions` — do not guess from the section.\n"
        "- `participants`: the actors and components taking part, as the example names "
        "them.\n"
        "- `scenario_steps`: what happens, in order, one item per step, each with its "
        "quote. Keep the example's own ordering.\n"
        "- `scenario_inputs` / `scenario_outputs`: the concrete values, messages or states "
        "the example starts from and arrives at. Record each value VERBATIM including its "
        "unit. Never round, convert or normalise it — a value you rewrite stops matching "
        "the source and the numeric gate will reject it.\n"
        "- `entity_mentions`: every protocol entity the example names.\n"
        + _RELATION_INSTRUCTION + "\n" + _APPLICABILITY_INSTRUCTION + "\n"
        + _HIERARCHY_INSTRUCTION),
    output=_f_output(
        "example_semantics/1",
        required={"summary": "str", "scenario_steps": "list"},
        optional={"illustrated_source_claim": "list", "participants": "list",
                  "scenario_inputs": "list", "scenario_outputs": "list",
                  "entity_mentions": "list", "applicability_candidates": "list",
                  "relation_proposals": "list", "hierarchy_candidates": "list",
                  "query_intents": "list"},
        open_fields=("entity_mentions", "applicability_candidates", "relation_proposals",
                     "hierarchy_candidates"),
        abstentions=("illustrated_source_claim", "participants", "scenario_steps",
                     "scenario_inputs", "scenario_outputs", "entity_mentions",
                     "applicability_candidates", "relation_proposals",
                     "hierarchy_candidates"),
        extra_item_schemas={
            "illustrated_source_claim": {"required": {"claim_surface": "str",
                                                      "quote": "str"}},
            "participants": {"required": {"surface": "str", "quote": "str"},
                             "optional": {"role": "str"}},
            "scenario_steps": {"required": {"step": "str", "quote": "str"},
                               "optional": {"ordinal": "str", "actor": "str"}},
            "scenario_inputs": {"required": {"name": "str", "value": "str",
                                             "quote": "str"},
                                "optional": {"unit": "str"}},
            "scenario_outputs": {"required": {"name": "str", "value": "str",
                                              "quote": "str"},
                                 "optional": {"unit": "str"}},
        }),
    context=ContextPolicy(
        allowed_neighbour_labels=("previous_same_section", "parent_section"),
        max_neighbours=2, neighbour_preview_chars=400,
        include_parent_section_title=True,
        rationale="An EXAMPLE illustrates the passage before it, so the previous unit is "
                  "the one context that helps identify `illustrated_source_claim`. It "
                  "stays CONTEXT and cannot ground: an example whose illustrated claim can "
                  "only be quoted from the neighbour has not stated what it illustrates, "
                  "and the correct output there is an abstention."),
    budget=SizeBudget(primary_max_chars=8000, neighbour_max_chars=2000,
                      linked_max_chars=0, fsm_max_chars=0, candidate_max_chars=0,
                      derived_max_chars=0, total_max_chars=16000),
    grounding=_f_grounding("entity_mentions", "applicability_candidates",
                           "relation_proposals", "hierarchy_candidates",
                           routing_fields=("summary", "query_intents"),
                           extra_quote_fields=(("illustrated_source_claim", "quote"),
                                               ("participants", "quote"),
                                               ("scenario_steps", "quote"),
                                               ("scenario_inputs", "quote"),
                                               ("scenario_outputs", "quote"))),
    abstention_behaviour=(
        "An EXAMPLE that names no participants and no values returns its steps and names "
        "the rest in `abstentions`. Inventing a general rule is not an alternative to "
        "abstaining; it is the one output this family treats as a defect."),
)

# ===========================================================================
# PACKAGE F — the redesigned families for the already-supported source types
# ===========================================================================

# ---------------------------------------------------------------------------
# F12 · requirement_assertions
# ---------------------------------------------------------------------------
# `requirement_semantics` (v2) returns ONE modality, ONE actor and ONE summary per unit.
# For 1,624 normative units that is one obligation each, and the corpus does not work that
# way: a requirement routinely carries an obligation, an alternative, a condition, an
# exception and a timing constraint. This family replaces the singular reading with the
# Package B `AtomicAssertion` list. `requirement_semantics` is NOT deleted — it is the
# typed-obligation view Phase 3/4 already consume, and both run on the same unit.
F_REQUIREMENT_ASSERTIONS = PromptFamilySpec(
    name="requirement_assertions", version="1", layer=2, kind="generation",
    semantic_task="Decompose ONE complete normative unit into every ATOMIC assertion it "
                  "makes, with the conditions, exceptions and alternatives each one "
                  "carries.",
    applies_to=("requirement", "normative_unit"),
    input_evidence_schemas=("normative_unit",),
    required_metadata=("unit_id", "requirement_id", "section_id", "section_title",
                       "clause_path", "discourse_role", "authority_class",
                       "ownership_status", "deterministic_applicability"),
    system=_SAFETY + (
        "TASK SCOPE: one complete normative unit, decomposed into ATOMIC assertions.\n"
        "ONE ASSERTION PER OBLIGATION, NOT ONE PER REQUIREMENT. Split wherever the unit "
        "contains an independent subject, action, object, obligation, alternative, "
        "condition, exception, temporal constraint, permission or prohibition. A "
        "requirement of three sentences with an exception typically yields three to six "
        "assertions; returning one is the characteristic failure of this contract and is "
        "worse than returning a rough decomposition.\n"
        "DO NOT SUMMARISE. Each assertion is a structured reading of a span of the unit, "
        "and every one carries the span it came from. A single generic sentence covering "
        "the whole unit is not a decomposition.\n"
        "MODALITY IS THE UNIT'S OWN AUXILIARY VERB, per assertion, not your judgement of "
        "importance and not the unit's overall force. A unit whose first sentence says "
        "`shall` and whose second says `may` has assertions with both. Where a span "
        "carries no auxiliary verb at all, use `non_normative_or_unspecified`; do not "
        "supply the modal you think was meant.\n"
        "ACTOR IS OPEN. Write the obligation holder AS THE UNIT NAMES IT — 'the EVCC', "
        "'each V2G entity', 'the CSO', 'the issuing CA', 'the SDP client'. Do not map a "
        "third party onto EVCC or SECC, and do not drop it because it is neither.\n"
        "The leading `[V2G20-XXXX]` marker has been removed from the body you are shown. "
        "The id is in the metadata; a quote can never ground in it." + _F_MULTI),
    instruction=(
        "Decompose this normative unit.\n"
        "- `assertions`: one item per atomic obligation, permission, prohibition or "
        "statement. `action` is required and open; `actor` and `object` are open. `quote` "
        "is the verbatim span the assertion reads. `polarity` records negation separately "
        "from modality, so 'shall not' is `modality=shall_not` AND `polarity=negative`.\n"
        "- `conditions`: one item per condition, precondition, guard, exception or "
        "postcondition, with `scope` saying which. `original_text` and `quote` are "
        "required and are always the source's own words. Decompose into "
        "`subject`/`operator`/`value` WHERE YOU CAN; where you cannot, set "
        "`kind=unresolved_expression` and keep the text. A recorded condition you could "
        "not decompose is a success. A dropped one is not.\n"
        "- Conjunction, disjunction and negation: give the conditions that combine a "
        "shared `group_id` and set `group_operator` to `all_of`, `any_of` or `none_of`. "
        "Reference the group from the assertion it qualifies via "
        "`condition_group_ids`. A condition with no group qualifies nothing on its own.\n"
        "- `alternatives`: where the unit offers a choice ('either ... or', 'otherwise'), "
        "one item per branch, each naming the assertions it selects between.\n"
        "- `entity_mentions`: every message, field, timer, state and response code the "
        "unit names, verbatim.\n"
        + _APPLICABILITY_INSTRUCTION + "\n" + _RELATION_INSTRUCTION + "\n"
        + _HIERARCHY_INSTRUCTION),
    output=_f_output(
        "requirement_assertions/1",
        required={"assertions": "list"},
        optional={"conditions": "list", "alternatives": "list", "entity_mentions": "list",
                  "applicability_candidates": "list", "relation_proposals": "list",
                  "hierarchy_candidates": "list", "unit_summary": "str",
                  "decomposition_note": "str"},
        open_fields=("assertions", "conditions", "entity_mentions",
                     "applicability_candidates", "relation_proposals",
                     "hierarchy_candidates"),
        abstentions=("assertions", "conditions", "alternatives", "entity_mentions",
                     "applicability_candidates", "relation_proposals",
                     "hierarchy_candidates"),
        extra_item_schemas={
            "alternatives": {"required": {"description": "str", "quote": "str"},
                             "optional": {"selects_between": "list"}},
        }),
    context=ContextPolicy(
        allowed_neighbour_labels=("previous_same_section", "next_same_section",
                                  "parent_section", "referenced_requirement",
                                  "referenced_table", "referenced_figure"),
        max_neighbours=4, neighbour_preview_chars=400,
        include_parent_section_title=True, include_section_intro=True,
        include_fsm_authority=True, cross_section_neighbours_allowed=False,
        rationale="Identical to `requirement_semantics`, deliberately: the two families "
                  "read the SAME unit and a difference in admissible context would make "
                  "their outputs incomparable — one could then 'find' a condition the "
                  "other could not, for a reason that has nothing to do with the "
                  "decomposition. FSM authority is admitted because a transition that "
                  "references this requirement is a genuine LINKED fact about when it "
                  "applies."),
    budget=SizeBudget(primary_max_chars=9000, neighbour_max_chars=2000,
                      linked_max_chars=2500, fsm_max_chars=1200,
                      candidate_max_chars=0, derived_max_chars=0, total_max_chars=18000),
    grounding=_f_grounding("assertions", "conditions", "entity_mentions",
                           "applicability_candidates", "relation_proposals",
                           "hierarchy_candidates",
                           routing_fields=("unit_summary", "decomposition_note"),
                           sections=(SECTION_PRIMARY,),
                           extra_quote_fields=(("alternatives", "quote"),)),
    abstention_behaviour=(
        "A one-clause requirement yields ONE assertion and empty condition/alternative "
        "lists with the categories named. That is a correct decomposition of a simple "
        "unit — the failure is one assertion for a COMPOUND unit, which the accounting "
        "reports as a mean assertions-per-requirement figure rather than per call."),
)

# ---------------------------------------------------------------------------
# F13 · table_semantics
# ---------------------------------------------------------------------------
# `passage_enrichment` gives a table a summary and a keyword list. A table in this corpus
# is a field definition, a response-code catalogue or a timer table — the densest semantic
# material in the document — and 2,318 rows currently reach Pass 2 only as routing text.
# Every extracted item here must name the ROW it came from, which is what makes "do not
# sample rows" checkable rather than merely instructed.
F_TABLE_SEMANTICS = PromptFamilySpec(
    name="table_semantics", version="1", layer=2, kind="generation",
    semantic_task="Read ONE complete logical table row by row into per-row meaning: what "
                  "each row defines, the constraints it states, and the values it allows.",
    applies_to=("table",),
    input_evidence_schemas=("table",),
    required_metadata=("unit_id", "table_id", "section_id", "section_title", "clause_path",
                       "discourse_role", "authority_class", "resolved_header",
                       "header_resolution_status", "source_row_count",
                       "included_row_count", "table_completeness", "row_ids"),
    system=_SAFETY + (
        "TASK SCOPE: one COMPLETE logical table.\n"
        "YOU RECEIVE EVERY ROW. The caption, the resolved header keys, the raw header rows "
        "and every row in source order with its row id and `cells_by_header` mapping are "
        "all present. Nothing was sampled, batched, first-N'd or summarised, and "
        "`completeness` states that in checkable form — so a fact you do not find in these "
        "rows is a fact this table does not contain.\n"
        "EXACT CELL TEXT IS DETERMINISTIC SOURCE DATA AND YOU DO NOT RESTATE IT. Phase 1 "
        "already holds every cell verbatim. Your job is what the row MEANS: what it "
        "defines, what constrains it, what depends on it. A row's own cells are already in "
        "the graph, and copying them back adds nothing while risking a transcription "
        "error.\n"
        "EVERY ITEM MUST NAME ITS ROW. `row_id` is required on every extracted item and "
        "must be one of the ids in the table. An item attributed to the wrong row is the "
        "specific error this packet shape risks — a table is the one input where the "
        "evidence for two different claims looks identical — so an unattributable "
        "observation is omitted, not attached to a nearby row.\n"
        "NEVER ROUND, CONVERT OR NORMALISE A VALUE. `$ 2^{9} $` is not `512`. A number you "
        "rewrite stops matching the source and is rejected by the numeric gate."
        + _F_MULTI),
    instruction=(
        "Extract this table's per-row semantics.\n"
        "- `row_semantics`: one item per row that carries meaning worth recording. "
        "`row_id` is required and must be a row id from this table. `role` says what the "
        "row IS in this table — a field definition, a response code, a timer, a parameter, "
        "a state, a constraint row. `meaning` is one sentence on what it denotes.\n"
        "- `constraints`: one item per stated constraint, with `row_id`, the constraint in "
        "the source's terms, and its verbatim `quote` from that row's cells.\n"
        "- `allowed_values`: one item per enumerated or permitted value, with `row_id` and "
        "the value VERBATIM.\n"
        "- `units`: where a row states a unit of measure, with `row_id` and the unit "
        "verbatim.\n"
        "- `dependencies`: where a row's meaning depends on another row, another table, a "
        "message or a clause, with `row_id` and the dependency's surface.\n"
        "- `table_level_semantics`: what the table AS A WHOLE is for. One item, or none. "
        "This is the only field that is not row-scoped and it is never evidence for a "
        "row-level claim.\n"
        "- `entity_mentions`: protocol entities named anywhere in the table.\n"
        + _APPLICABILITY_INSTRUCTION + "\n" + _RELATION_INSTRUCTION + "\n"
        + _HIERARCHY_INSTRUCTION + "\n"
        "- `rows_not_interpreted`: rows you deliberately did not interpret, with the "
        "reason. A row you skip silently is indistinguishable from a row you missed, and "
        "this field is how coverage is measured."),
    output=_f_output(
        "table_semantics/1",
        required={"row_semantics": "list"},
        optional={"constraints": "list", "allowed_values": "list", "units": "list",
                  "dependencies": "list", "table_level_semantics": "list",
                  "entity_mentions": "list", "applicability_candidates": "list",
                  "relation_proposals": "list", "hierarchy_candidates": "list",
                  "rows_not_interpreted": "list", "summary": "str"},
        open_fields=("entity_mentions", "applicability_candidates", "relation_proposals",
                     "hierarchy_candidates"),
        abstentions=("row_semantics", "constraints", "allowed_values", "units",
                     "dependencies", "table_level_semantics", "entity_mentions",
                     "applicability_candidates", "relation_proposals",
                     "hierarchy_candidates"),
        extra_item_schemas={
            "row_semantics": {"required": {"row_id": "str", "meaning": "str",
                                           "quote": "str"},
                              "optional": {"role": "str", "name_surface": "str",
                                           "datatype_surface": "str"}},
            "constraints": {"required": {"row_id": "str", "constraint": "str",
                                         "quote": "str"},
                            "optional": {"unit": "str"}},
            "allowed_values": {"required": {"row_id": "str", "value": "str",
                                            "quote": "str"}},
            "units": {"required": {"row_id": "str", "unit": "str", "quote": "str"}},
            "dependencies": {"required": {"row_id": "str", "depends_on_surface": "str",
                                          "quote": "str"},
                             "optional": {"dependency_kind": "str"}},
            "table_level_semantics": {"required": {"meaning": "str", "quote": "str"}},
            "rows_not_interpreted": {"required": {"row_id": "str", "reason": "str"}},
        }),
    context=ContextPolicy(
        allowed_neighbour_labels=("previous_same_section", "next_same_section",
                                  "parent_section"),
        max_neighbours=2, neighbour_preview_chars=300,
        include_parent_section_title=True, include_derived_context=True,
        rationale="The complete table IS the evidence; the two same-section neighbours "
                  "carry the sentence that introduces the table, which is often where the "
                  "table's purpose is actually stated. Phase 1's narrative table summary "
                  "is admitted as DERIVED CONTEXT and can never ground — it is a "
                  "paraphrase, and a paraphrase grounding a cell-level claim is the exact "
                  "substitution rule 5 forbids."),
    budget=SizeBudget(primary_max_chars=32000, neighbour_max_chars=1200,
                      linked_max_chars=0, fsm_max_chars=0, candidate_max_chars=0,
                      derived_max_chars=1200, total_max_chars=36000),
    grounding=_f_grounding("entity_mentions", "applicability_candidates",
                           "relation_proposals", "hierarchy_candidates",
                           routing_fields=("summary",),
                           extra_quote_fields=(("row_semantics", "quote"),
                                               ("constraints", "quote"),
                                               ("allowed_values", "quote"),
                                               ("units", "quote"),
                                               ("dependencies", "quote"),
                                               ("table_level_semantics", "quote"))),
    abstention_behaviour=(
        "A layout table with no semantic content returns an empty `row_semantics`, every "
        "row listed in `rows_not_interpreted` with a reason, and the categories named. "
        "Coverage is then still complete and visibly so."),
)

# ---------------------------------------------------------------------------
# F14 · figure_semantics
# ---------------------------------------------------------------------------
# THE AUTHORITY SPLIT IS THIS FAMILY'S WHOLE POINT. A figure record carries three things
# with three different authorities: the CAPTION (ISO source text), the introducing PROSE
# (ISO source text), and the DETAILED DESCRIPTION — which for this corpus was generated
# from the image and is DERIVED. Treating the third as source text would let a generated
# sentence become quotable ISO evidence, which is rule 5 inverted.
F_FIGURE_SEMANTICS = PromptFamilySpec(
    name="figure_semantics", version="1", layer=2, kind="generation",
    semantic_task="Recover what ONE figure depicts — entities, relationships and flow — "
                  "keeping the caption, the source prose and the derived description in "
                  "their own authority tiers.",
    applies_to=("figure",),
    input_evidence_schemas=("figure",),
    required_metadata=("unit_id", "figure_id", "section_id", "section_title",
                       "clause_path", "discourse_role", "authority_class",
                       "detailed_description_present", "detailed_description_authority",
                       "figure_record_completeness", "linked_requirement_ids"),
    system=_SAFETY + (
        "TASK SCOPE: one complete figure record. THERE IS NO IMAGE. What you have is the "
        "caption, the associated source blocks, and — where present — a DETAILED "
        "DESCRIPTION.\n"
        "THE THREE PARTS DO NOT HAVE THE SAME AUTHORITY, and every item you return must "
        "say which part it came from in `evidence_part`:\n"
        "  `caption`               ISO source text. Authoritative.\n"
        "  `source_prose`          ISO source text from the associated blocks. "
        "Authoritative.\n"
        "  `detailed_description`  DERIVED. It was produced from the image by a model, not "
        "written by ISO. It may be wrong, and it is never quotable as specification text.\n"
        "A claim whose only support is the detailed description is still worth recording — "
        "it is how the figure's content enters the graph at all — but it is recorded as a "
        "DERIVED claim, and saying so is your job, not the validator's guess. A confident "
        "sentence in a generated description is not evidence that the figure contains what "
        "it says.\n"
        "WHERE THE PARTS DISAGREE, REPORT THE DISAGREEMENT in `unresolved_ambiguity`. Do "
        "not silently prefer one." + _F_MULTI),
    instruction=(
        "Extract what this figure depicts.\n"
        "- `depicted_entities`: one item per entity, actor, component or message shown. "
        "`evidence_part` is required on each.\n"
        "- `depicted_relationships`: one item per relationship BETWEEN depicted entities, "
        "with both surfaces and `evidence_part`.\n"
        "- `flow_steps`: where the figure shows a sequence, one item per step in order, "
        "with `ordinal` and `evidence_part`.\n"
        "- `branches`: where the figure shows a decision or an alternative path, one item "
        "per branch with the condition as the figure states it.\n"
        "- `corresponds_to`: explicit correspondences with a requirement, an FSM "
        "transition or a message the figure NAMES. The linked requirement ids are in the "
        "metadata; naming one is only a correspondence if the figure's own text supports "
        "it.\n"
        "- `unresolved_ambiguity`: anything the record cannot settle — an unlabelled "
        "arrow, a contradiction between caption and description, a step whose actor is not "
        "identified. This field is a finding, not an apology.\n"
        + _APPLICABILITY_INSTRUCTION + "\n" + _RELATION_INSTRUCTION + "\n"
        + _HIERARCHY_INSTRUCTION),
    output=_f_output(
        "figure_semantics/1",
        required={"depicted_entities": "list"},
        optional={"depicted_relationships": "list", "flow_steps": "list",
                  "branches": "list", "corresponds_to": "list",
                  "unresolved_ambiguity": "list", "entity_mentions": "list",
                  "applicability_candidates": "list", "relation_proposals": "list",
                  "hierarchy_candidates": "list", "summary": "str"},
        open_fields=("entity_mentions", "applicability_candidates", "relation_proposals",
                     "hierarchy_candidates"),
        abstentions=("depicted_entities", "depicted_relationships", "flow_steps",
                     "branches", "corresponds_to", "unresolved_ambiguity",
                     "entity_mentions", "applicability_candidates", "relation_proposals",
                     "hierarchy_candidates"),
        extra_item_schemas={
            "depicted_entities": {"required": {"surface": "str", "quote": "str",
                                               "evidence_part": "str"},
                                  "optional": {"kind": "str"}},
            "depicted_relationships": {"required": {"source_surface": "str",
                                                    "target_surface": "str",
                                                    "relationship": "str", "quote": "str",
                                                    "evidence_part": "str"}},
            "flow_steps": {"required": {"step": "str", "quote": "str",
                                        "evidence_part": "str"},
                           "optional": {"ordinal": "str", "actor": "str"}},
            "branches": {"required": {"condition": "str", "quote": "str",
                                      "evidence_part": "str"},
                         "optional": {"leads_to": "str"}},
            "corresponds_to": {"required": {"target_surface": "str", "quote": "str",
                                            "evidence_part": "str"},
                               "optional": {"target_kind": "str"}},
            "unresolved_ambiguity": {"required": {"description": "str"},
                                     "optional": {"quote": "str"}},
        },
        extra_item_enums={
            "depicted_entities": {"kind": MENTION_KIND,
                                  "evidence_part": ("caption", "source_prose",
                                                    "detailed_description")},
            "depicted_relationships": {"evidence_part": ("caption", "source_prose",
                                                         "detailed_description")},
            "flow_steps": {"evidence_part": ("caption", "source_prose",
                                             "detailed_description")},
            "branches": {"evidence_part": ("caption", "source_prose",
                                           "detailed_description")},
            "corresponds_to": {"target_kind": MENTION_KIND,
                               "evidence_part": ("caption", "source_prose",
                                                 "detailed_description")},
        }),
    context=ContextPolicy(
        allowed_neighbour_labels=("previous_same_section", "next_same_section",
                                  "parent_section"),
        max_neighbours=2, neighbour_preview_chars=300,
        include_parent_section_title=True, include_derived_context=True,
        rationale="The figure record is complete and travels as PRIMARY evidence, "
                  "including the derived description — which is primary as TEXT (a quote "
                  "must resolve in it) while being derived as AUTHORITY (an item must "
                  "declare it). Those are two different questions and conflating them is "
                  "what would either make the description unquotable, losing the figure "
                  "entirely, or make it authoritative, which is worse. The neighbours "
                  "carry the sentence that introduces the figure."),
    budget=SizeBudget(primary_max_chars=32000, neighbour_max_chars=1200,
                      linked_max_chars=0, fsm_max_chars=0, candidate_max_chars=0,
                      derived_max_chars=1200, total_max_chars=36000),
    grounding=_f_grounding("entity_mentions", "applicability_candidates",
                           "relation_proposals", "hierarchy_candidates",
                           routing_fields=("summary",),
                           extra_quote_fields=(("depicted_entities", "quote"),
                                               ("depicted_relationships", "quote"),
                                               ("flow_steps", "quote"),
                                               ("branches", "quote"),
                                               ("corresponds_to", "quote"))),
    abstention_behaviour=(
        "A figure with a caption and no description returns whatever the caption supports "
        "and names the rest. `unresolved_ambiguity` carrying 'no description available' is "
        "the correct, informative answer — not an empty response."),
)

# ---------------------------------------------------------------------------
# F15 · fsm_semantics
# ---------------------------------------------------------------------------
# `transition_semantics` reads ONE transition's guard and action. This family reads a STATE
# and its neighbourhood: what the state is FOR, how its outgoing transitions group, which
# process stage it belongs to. The FSM files contain no such information and the topology is
# authoritative — so this family may add meaning and may never touch structure.
F_FSM_SEMANTICS = PromptFamilySpec(
    name="fsm_semantics", version="1", layer=3, kind="generation",
    semantic_task="Recover the SEMANTIC ROLE of ONE FSM state and the meaning of the "
                  "branches leaving it — never its identity, its transitions or their "
                  "targets.",
    applies_to=("state",),
    input_evidence_schemas=("fsm_state",),
    required_metadata=("unit_id", "state_id", "state_label", "fsm_id", "mode",
                       "authority_class", "incoming_transition_ids",
                       "outgoing_transition_ids", "is_entry", "is_exit",
                       "governing_requirement_ids"),
    system=_SAFETY + (
        "TASK SCOPE: one FSM state and its immediate neighbourhood.\n"
        "THE TOPOLOGY IS AUTHORITATIVE, DETERMINISTIC AND FIXED. The state's identity and "
        "label, every incoming and outgoing transition, every transition's source and "
        "target, the entry and exit flags, the explicit message labels, the actor legend, "
        "the explicit requirement references and the deterministic `mode` all come from "
        "`message_sequence_diagram/` and are given to you as facts. You may not invent, "
        "rename, retarget, add or remove any of them. Where the requirement text implies a "
        "structure the topology does not have, that is a CONFLICT to report in "
        "`topology_conflicts`, never a correction to apply.\n"
        "`mode` IS NOT AN ENERGY TRANSFER FAMILY. It is the FSM file this state came from. "
        "`transfer_family` is a separate, projected dimension and this family does not "
        "produce it. Do not translate one into the other.\n"
        "WHAT IS NOT IN THE FSM FILES, AND IS THEREFORE YOUR JOB: what the state is FOR, "
        "why a branch exists, how the outgoing transitions group into normal / "
        "alternative / error / retry paths, and which protocol stage this state belongs "
        "to. All of that has to come out of the referenced requirement BODIES, which are "
        "supplied in full." + _F_MULTI),
    instruction=(
        "Interpret this state.\n"
        "- `state_role`: what this state is FOR, in one or two sentences, grounded in a "
        "quote from a referenced requirement body. This is derived routing text and is "
        "never citable as specification.\n"
        "- `branch_meanings`: one item per outgoing transition whose purpose the "
        "requirement bodies explain. `transition_id` is required and MUST be one of the "
        "supplied outgoing transition ids. `meaning` says what taking that branch means; "
        "`branch_class` groups it.\n"
        "- `transition_purposes`: one item per transition — incoming or outgoing — whose "
        "purpose you can state from a quote. Same id rule.\n"
        "- `stage_candidates`: the protocol stage or sub-stage this state participates in, "
        "as the requirement text names it. A candidate, never an assignment.\n"
        "- `semantic_groups`: where several outgoing transitions form one logical group "
        "(all the error exits, all the retries), one item per group listing their ids.\n"
        "- `unresolved_guards`: an outgoing transition whose activating condition the "
        "supplied bodies do NOT state. This is a real finding about the corpus and is "
        "more valuable than a guessed guard.\n"
        "- `topology_conflicts`: anywhere the requirement text contradicts the given "
        "topology.\n"
        + _APPLICABILITY_INSTRUCTION + "\n" + _RELATION_INSTRUCTION + "\n"
        + _HIERARCHY_INSTRUCTION),
    output=_f_output(
        "fsm_semantics/1",
        required={"state_role": "str", "branch_meanings": "list"},
        optional={"transition_purposes": "list", "stage_candidates": "list",
                  "semantic_groups": "list", "unresolved_guards": "list",
                  "topology_conflicts": "list", "entity_mentions": "list",
                  "applicability_candidates": "list", "relation_proposals": "list",
                  "hierarchy_candidates": "list"},
        open_fields=("entity_mentions", "applicability_candidates", "relation_proposals",
                     "hierarchy_candidates"),
        abstentions=("branch_meanings", "transition_purposes", "stage_candidates",
                     "semantic_groups", "unresolved_guards", "topology_conflicts",
                     "entity_mentions", "applicability_candidates", "relation_proposals",
                     "hierarchy_candidates"),
        extra_item_schemas={
            "branch_meanings": {"required": {"transition_id": "str", "meaning": "str",
                                             "quote": "str"},
                                "optional": {"branch_class": "str",
                                             "requirement_id": "str"}},
            "transition_purposes": {"required": {"transition_id": "str", "purpose": "str",
                                                 "quote": "str"},
                                    "optional": {"requirement_id": "str"}},
            "stage_candidates": {"required": {"stage_label": "str", "quote": "str"},
                                 "optional": {"parent_stage_label": "str"}},
            "semantic_groups": {"required": {"group_label": "str",
                                             "transition_ids": "list", "quote": "str"}},
            "unresolved_guards": {"required": {"transition_id": "str", "reason": "str"}},
            "topology_conflicts": {"required": {"description": "str", "quote": "str"}},
        },
        extra_item_enums={
            "branch_meanings": {"branch_class": ("normal", "alternative", "error",
                                                 "retry", "self_loop", "terminal",
                                                 "optional_parallel")},
        }),
    context=ContextPolicy(
        allowed_neighbour_labels=("referenced_requirement", "sibling_transition"),
        max_neighbours=16, neighbour_preview_chars=0,
        protected_neighbour_labels=("referenced_requirement",),
        require_referenced_requirement_bodies=True,
        include_fsm_authority=True, require_fsm_authority=True,
        rationale="Exactly `transition_semantics`'s reasoning, at state scope: the FSM "
                  "files contain no guard, action or purpose, so an id-only packet forces "
                  "abstention and the COMPLETE referenced requirement bodies are "
                  "mandatory and never previewed. The neighbour cap is higher because a "
                  "state has more referenced requirements than a single transition does.",
    ),
    # MEASURED, not argued. This family's FIXED overhead — safety preamble, system
    # prompt, instruction, and a response schema carrying ten item schemas with their
    # enums — is ~21,350 rendered characters, about 5,900 tokens of the 9,216-token
    # ceiling. That leaves roughly 11,800 characters for evidence, and a busy state's
    # primary record takes ~3,200 of them.
    #
    # The first budget here was 26,000 linked characters, argued from "requirement bodies
    # are mandatory and must not be truncated". It was right about the requirement and
    # wrong about the arithmetic: `state:AC:Authorization` references 31 bodies totalling
    # 21,263 characters, so the budget never bound, the packet rendered at 12,739 tokens,
    # and the splitter correctly REFUSED it as BLOCKED_OVERSIZED_INPUT — a state packet has
    # no seam, because splitting the topology is the one thing this family may not do.
    # A blocked call is not a smaller call; it is no call at all.
    #
    # The bodies are therefore REDUCED to fit, outgoing-transition references first, with
    # every drop recorded on the packet (`build_packets.fsm_semantics`). That is the
    # chunking policy this source type already declares: context reduction only, topology
    # never fragmented.
    budget=SizeBudget(primary_max_chars=3000, neighbour_max_chars=0,
                      linked_max_chars=8000, fsm_max_chars=1200,
                      candidate_max_chars=0, derived_max_chars=0, total_max_chars=13000),
    grounding=_f_grounding("entity_mentions", "applicability_candidates",
                           "relation_proposals", "hierarchy_candidates",
                           routing_fields=("state_role",),
                           sections=(SECTION_PRIMARY, SECTION_LINKED),
                           extra_quote_fields=(("branch_meanings", "quote"),
                                               ("transition_purposes", "quote"),
                                               ("stage_candidates", "quote"),
                                               ("semantic_groups", "quote"),
                                               ("topology_conflicts", "quote"))),
    abstention_behaviour=(
        "A state whose referenced requirements explain nothing returns the role it can "
        "support, empty branch meanings, and every outgoing transition listed in "
        "`unresolved_guards`. An unexplained branch is a corpus finding."),
)

# ===========================================================================
# PACKAGE G — canonicalisation adjudication
# ===========================================================================

# ---------------------------------------------------------------------------
# G1 · canonical_adjudicate
# ---------------------------------------------------------------------------
# Called ONLY on the residue that deterministic resolution left ambiguous AND that
# materially affects later semantics. The packet contains the mention, its evidence, its
# ancestry and the SCOPED candidate records — never a global inventory, because a global
# inventory is how an adjudicator starts pattern-matching on names instead of reading
# evidence.
F_CANONICAL_ADJUDICATE = PromptFamilySpec(
    name="canonical_adjudicate", version="1", layer=4, kind="adjudication",
    semantic_task="Decide which SCOPED canonical entity — if any — ONE ambiguous extracted "
                  "surface refers to, on the evidence of the passage that produced it.",
    applies_to=("open_mention",),
    input_evidence_schemas=("canonicalisation_probe",),
    required_metadata=("unit_id", "mention_surface", "mention_kind", "source_unit_id",
                       "section_id", "clause_path", "ancestor_titles", "scope_key",
                       "candidate_ids", "ambiguity_reason"),
    system=_SAFETY + (
        "TASK SCOPE: one ambiguous mention.\n"
        "Deterministic resolution has already run: exact canonical match, then exact "
        "attested-alias match, then a scoped candidate lookup. It produced more than one "
        "candidate, or none that it could confirm. You are seeing this mention BECAUSE the "
        "exact paths failed.\n"
        "YOU ARE NOT SHOWN A GLOBAL INVENTORY, deliberately. The candidates are the ones "
        "in this mention's SCOPE — the same message, table, mode, section or role. A "
        "correct answer that is not in the candidate list is `new_candidate`, not the "
        "nearest listed id.\n"
        "SCOPE IS REAL IN THIS SPECIFICATION. The same label denotes different entities in "
        "different messages, tables and modes. Two candidates with the same normalised "
        "name are not therefore the same entity, and merging them because the strings "
        "match is the failure this step exists to prevent.\n"
        "`unresolved` IS A CORRECT ANSWER and is often the right one. You may select one "
        "candidate, several, none, propose a new one, or leave it unresolved. Nothing "
        "forces a choice, and a forced choice is worse than an unresolved mention: an "
        "unresolved mention is preserved with its candidates and can be revisited, while a "
        "wrong resolution silently redirects every edge built on it.\n"
        "Your decision is NON-AUTHORITATIVE until validated. It is checked against the "
        "candidate records and the scope before anything is published."),
    instruction=(
        "Decide what this surface refers to.\n"
        "- `decision` is one of `select`, `select_multiple`, `new_candidate`, "
        "`no_candidate`, `unresolved`.\n"
        "- `selected_ids` lists the candidate ids you chose. It must be empty unless "
        "`decision` is `select` or `select_multiple`, and every id must come from the "
        "supplied candidate list.\n"
        "- `new_candidate_surface` is set only for `new_candidate`, and only when the "
        "evidence names an entity that the candidate list does not contain.\n"
        "- `evidence_quote` is the verbatim span of the source passage your decision rests "
        "on. A decision with no quote is not a decision on evidence.\n"
        "- `discriminator`: what in the evidence separates the chosen candidate from the "
        "rejected ones. If nothing does, that is `unresolved`.\n"
        "- `rejected`: one item per candidate you ruled out, with the reason. This is what "
        "makes the adjudication auditable rather than an opinion."),
    output=OutputContract(
        schema_id="canonical_adjudicate/1",
        required={"decision": "str", "evidence_quote": "str"},
        optional={"selected_ids": "list", "new_candidate_surface": "str",
                  "discriminator": "str", "rejected": "list", "reason": "str"},
        enums={"decision": ("select", "select_multiple", "new_candidate", "no_candidate",
                            "unresolved")},
        item_schemas={"rejected": {"required": {"candidate_id": "str", "reason": "str"}}},
        required_abstention_categories=("selected_ids", "discriminator")),
    context=ContextPolicy(
        allowed_neighbour_labels=("parent_section",),
        max_neighbours=1, neighbour_preview_chars=300,
        include_candidates=True, max_candidates=24,
        include_parent_section_title=True,
        rationale="The mention, its passage, its ancestry and its SCOPED candidates — "
                  "nothing else. §4.3 names the exclusion explicitly ('no unrelated global "
                  "inventory') because a wide candidate list turns adjudication into "
                  "string matching: with forty ids in view the nearest name always looks "
                  "plausible, and the evidence stops doing any work."),
    budget=SizeBudget(primary_max_chars=6000, neighbour_max_chars=400, linked_max_chars=0,
                      fsm_max_chars=0, candidate_max_chars=8000, derived_max_chars=0,
                      total_max_chars=16000),
    grounding=GroundingRule(
        token_grounded_fields=(),
        quote_grounded_item_fields=(),
        ungrounded_routing_fields=("discriminator", "reason"),
        groundable_sections=(SECTION_PRIMARY,)),
    abstention_behaviour=(
        "`decision=unresolved` with the categories named. It is a first-class outcome: the "
        "mention keeps its candidate set and its evidence and is published as an "
        "unresolved record, never dropped and never arbitrarily resolved to the first "
        "candidate."),
    abstention_is_expected_by_default=True,
    abstention_default_reason=(
        "This family is reached only by mentions that three deterministic resolution "
        "stages could not settle, so the prior on 'the evidence does not discriminate' is "
        "high by construction. Scoring every `unresolved` as an unexpected abstention "
        "would make the accounting report the selection criterion rather than the model. "
        "The secondary reason `answer_present_but_abstained` still fires when the "
        "discriminator was present and ignored."),
)

# ===========================================================================
# PACKAGE H — targeted reconciliation
# ===========================================================================

# ---------------------------------------------------------------------------
# H1 · targeted_reconcile
# ---------------------------------------------------------------------------
# Fired ONLY by a declared trigger (§5.2), never as a routine pass. The no-new-claim gate is
# the contract: every reconciled item must name the antecedent item ids it came from, and
# `reconciliation.check_no_new_claim` rejects any output text that is not traceable to one
# of them. Without that, a reconciler is just another generator with extra context — and one
# whose output nothing else validates, because it runs after validation.
F_TARGETED_RECONCILE = PromptFamilySpec(
    name="targeted_reconcile", version="1", layer=5, kind="reconciliation",
    semantic_task="Judge whether two or more ALREADY-VALIDATED semantic items about the "
                  "same subject are the same item, different items, or a genuine "
                  "conflict — adding nothing.",
    applies_to=("reconciliation_group",),
    input_evidence_schemas=("reconciliation_group",),
    required_metadata=("unit_id", "trigger", "subject", "item_ids", "source_unit_ids",
                       "family_of_each_item", "deterministic_outcome"),
    system=_SAFETY + (
        "TASK SCOPE: one group of already-validated items about one subject.\n"
        "DETERMINISTIC RECONCILIATION HAS ALREADY RUN. Identical ids, identical evidence, "
        "identical canonical mentions, identical assertions, repeated row groups and "
        "repeated section parts were all merged exactly, without a model. You are seeing "
        "this group because exact comparison did NOT settle it, and the trigger that sent "
        "it here is in the metadata.\n"
        "YOU MAY NOT ADD A CLAIM. This is the one absolute rule of this family and it is "
        "enforced after you answer, not merely requested: every item you return must name "
        "the antecedent item ids it came from in `derived_from`, and its content must be "
        "traceable to those items. A merged item may combine two antecedents' words; it "
        "may not introduce a fact, a condition, an actor or a value that neither antecedent "
        "states. An item that does is rejected whole.\n"
        "DO NOT FORCE A RESOLUTION. `keep_separate`, `mark_conflict` and `mark_unresolved` "
        "are correct outcomes and are frequently the right ones. Two requirements that "
        "genuinely contradict each other are a finding about the specification, and "
        "flattening them into one plausible statement destroys it.\n"
        "You are not shown the source passages beyond the evidence already attached to "
        "these items. If the items' own evidence does not settle the question, the answer "
        "is `mark_unresolved`."),
    instruction=(
        "Reconcile this group.\n"
        "- `outcome` is one of `merge`, `keep_separate`, `mark_conflict`, "
        "`mark_unresolved`, `select_narrower_scope`, `reject_unsupported`.\n"
        "- `reconciled_items`: for `merge` and `select_narrower_scope`, the resulting "
        "item(s). Each REQUIRES `derived_from` — the antecedent item ids — and `text`, "
        "which must be traceable to them.\n"
        "- For `keep_separate`, return no reconciled item and say in `reason` what "
        "distinguishes them. For `mark_conflict`, list the conflicting item ids in "
        "`conflicting_item_ids` and state the incompatibility.\n"
        "- `reject_unsupported` is for an item whose evidence does not support what it "
        "claims once seen beside its siblings. Name it in `rejected_item_ids`.\n"
        "- Never invent an item id. Every id you write must appear in the supplied "
        "`item_ids`."),
    output=OutputContract(
        schema_id="targeted_reconcile/1",
        required={"outcome": "str", "reason": "str"},
        optional={"reconciled_items": "list", "conflicting_item_ids": "list",
                  "rejected_item_ids": "list", "scope_note": "str"},
        enums={"outcome": ("merge", "keep_separate", "mark_conflict", "mark_unresolved",
                           "select_narrower_scope", "reject_unsupported")},
        item_schemas={"reconciled_items": {"required": {"text": "str",
                                                        "derived_from": "list"},
                                           "optional": {"subject": "str",
                                                        "scope": "str"}}},
        required_abstention_categories=("reconciled_items",)),
    context=ContextPolicy(
        allowed_neighbour_labels=(), max_neighbours=0,
        include_candidates=False, include_fsm_authority=False,
        include_derived_context=False,
        rationale="The validated items and their own attached evidence ARE the context. "
                  "Re-supplying the source passages would let the reconciler re-extract "
                  "instead of reconcile — and re-extraction here is unchecked, because "
                  "this family runs AFTER grounding validation. Withholding the passages "
                  "is what makes the no-new-claim gate enforceable: with nothing new to "
                  "read, a new claim can only have been invented."),
    budget=SizeBudget(primary_max_chars=20000, neighbour_max_chars=0, linked_max_chars=0,
                      fsm_max_chars=0, candidate_max_chars=0, derived_max_chars=0,
                      total_max_chars=24000),
    grounding=GroundingRule(
        token_grounded_fields=(),
        quote_grounded_item_fields=(),
        ungrounded_routing_fields=("reason", "scope_note"),
        groundable_sections=(SECTION_PRIMARY,)),
    abstention_behaviour=(
        "`mark_unresolved` with an empty `reconciled_items` and the category named. The "
        "group is then published as an unresolved record carrying every antecedent, which "
        "is strictly more information than a merged item nobody can check."),
)


FGH_FAMILIES: tuple[PromptFamilySpec, ...] = (
    # Package F — the three Package E left EXPLICITLY_UNSUPPORTED, first
    F_DEFINITION_SEMANTICS, F_NOTE_SEMANTICS, F_EXAMPLE_SEMANTICS,
    # Package F — the redesigned families
    F_REQUIREMENT_ASSERTIONS, F_TABLE_SEMANTICS, F_FIGURE_SEMANTICS, F_FSM_SEMANTICS,
    # Package G
    F_CANONICAL_ADJUDICATE,
    # Package H
    F_TARGETED_RECONCILE,
)

#: Families whose output flows into the Package F semantic layer (as opposed to the
#: G adjudication and H reconciliation families, which act ON that layer).
F_ENRICHMENT_FAMILIES: tuple[str, ...] = (
    "definition_semantics", "note_semantics", "example_semantics",
    "requirement_assertions", "table_semantics", "figure_semantics", "fsm_semantics",
    "section_prose",
)

#: The Package F source-family map: Phase 1 discourse role / node type -> family.
#: This is what closes `EXPLICITLY_UNSUPPORTED`; `work_plan` reads it rather than
#: repeating the mapping, so a role added here is scheduled and accounted in one edit.
SOURCE_ROLE_FAMILY: dict[str, str] = {
    "definition_entry": "definition_semantics",
    "note": "note_semantics",
    "note_unresolved": "note_semantics",
    "example": "example_semantics",
    "ordinary_prose": "section_prose",
}


def fgh_report() -> dict[str, object]:
    """What Packages F/G/H added to the prompt layer, in checkable form."""
    return {
        "open_semantics_version": OPEN_SEMANTICS_VERSION,
        "package_f_families": [f.name for f in FGH_FAMILIES if f.layer <= 3],
        "package_g_families": ["canonical_adjudicate"],
        "package_h_families": ["targeted_reconcile"],
        "source_role_to_family": dict(sorted(SOURCE_ROLE_FAMILY.items())),
        "families_closing_explicitly_unsupported": [
            "definition_semantics", "note_semantics", "example_semantics"],
        "model_assignable_evidential_states":
            list(MODEL_ASSIGNABLE_EVIDENTIAL_STATES),
        "multi_item_by_contract": [f.name for f in FGH_FAMILIES
                                   if any(t == "list" for t in f.output.required.values())],
        "shared_item_shapes_not_a_shared_prompt": True,
    }


# ============================================================================
#  phase_2.prompting.registry
# ============================================================================
# The eight frozen Phase 2 prompt families.
#
# Each family has its own semantic task sentence, its own response schema with its own
# enumerated vocabulary, its own context policy and its own size budget. **There is no
# generic unified prompt and no shared "extract semantics" instruction**; the only things
# shared are the rendering utilities in ``render.py`` and the safety preamble, which states
# what the model may never do rather than what it should extract.
#
# Why these eight and not fifteen: definitions/abbreviations, messages, timers, response
# codes, actors, FSM states and FSM topology are all DETERMINISTIC in this corpus (table
# captions, ``cells_by_header``, the FSM JSONs). A model there adds nondeterminism and no
# information. Figures, notes, examples, prose blocks and whole tables share one family with
# five input schemas because the *task* is identical — routing metadata for a non-normative
# passage — and only the input shape differs.
# ----------------------------------------------------------------------------

# The preamble states PROHIBITIONS, not a task. Each family supplies its own task.
# It lives in `contracts` so `families_fgh` can import it without importing this module —
# `registry` imports `families_fgh` to build REGISTRY, so the other direction is a cycle,
# and the cycle only appeared when a test imported `families_fgh` first. A shared constant
# belongs with the contracts, not with one of its two users.
_SAFETY = SAFETY_PREAMBLE


def _relation_pairs() -> dict[str, dict[str, list[str]]]:
    """The legal endpoint types for every LLM-eligible relation, rendered into F6/F7."""
    return {n: {"src_types": list(RELATIONS[n].src_types),
                "dst_types": list(RELATIONS[n].dst_types)}
            for n in LLM_ELIGIBLE_RELATIONS}


# ---------------------------------------------------------------------------
# F1 · requirement_semantics
# ---------------------------------------------------------------------------

F_REQUIREMENT_SEMANTICS = PromptFamilySpec(
    name="requirement_semantics", version="2", layer=2, kind="generation",
    semantic_task="Turn ONE complete normative unit into typed obligation semantics: who "
                  "must do what, under what trigger, with which pre- and postconditions "
                  "and exceptions.",
    applies_to=("requirement", "normative_unit"),
    input_evidence_schemas=("normative_unit",),
    required_metadata=("unit_id", "requirement_id", "section_id", "section_title",
                       "clause_path", "discourse_role", "ownership_status",
                       "applicability_cues"),
    system=_SAFETY + (
        "TASK SCOPE: one complete normative unit. All of its ordered segments belong to "
        "the SAME requirement; treat them as one body, not as separate statements.\n"
        "The deterministic layer already knows this requirement's id, section, clause path "
        "and the FSM transitions that reference it. Do not restate them as findings."),
    instruction=(
        "Read the complete normative unit and emit its typed obligation semantics.\n"
        "- `modality` is the unit's own auxiliary verb, not your judgement of importance. "
        "If the unit contains NO auxiliary verb at all — a discretion statement, a "
        "definition, a structural rule — return `non_normative_or_unspecified`. Do not "
        "pick the modal you think was meant.\n"
        "- `actor` is the obligation holder AS THE UNIT NAMES IT. If the holder is not the "
        "EVCC or the SECC — 'each V2G entity', 'the CSO', 'the OEM', 'the issuing CA' — "
        "return `not_stated`. Naming the third party is not an option and neither is "
        "picking whichever of EVCC/SECC seems closer.\n"
        "- Every `referenced_*` entry must be a verbatim token from the unit body.\n"
        "- `preconditions`, `postconditions`, `exceptions` and `trigger` each need a "
        "verbatim `quote` from the unit body.\n"
        "- `summary` and `query_intents` are routing text. They are NOT grounded and are "
        "never citable; keep them short and factual."),
    output=OutputContract(
        schema_id="requirement_semantics/2",
        required={"modality": "str", "actor": "list", "action": "list",
                  "referenced_messages": "list", "referenced_fields": "list",
                  "referenced_timers": "list", "referenced_states": "list",
                  "referenced_response_codes": "list", "summary": "str"},
        optional={"object": "list", "trigger": "list", "preconditions": "list",
                  "postconditions": "list", "exceptions": "list",
                  "timing_constraints": "list", "error_behaviour": "list",
                  "applicability_cues": "list", "dependency_candidates": "list",
                  "query_intents": "list"},
        enums={"modality": MODALITY, "actor": ACTORS},
        item_schemas={
            "trigger": {"required": {"text": "str", "quote": "str"}},
            "preconditions": {"required": {"text": "str", "quote": "str"}},
            "postconditions": {"required": {"text": "str", "quote": "str"}},
            "exceptions": {"required": {"text": "str", "quote": "str"}},
            "timing_constraints": {"required": {"text": "str", "quote": "str"},
                                   "optional": {"timer": "str"}},
            "dependency_candidates": {"required": {"requirement_id": "str",
                                                   "quote": "str"}},
        },
        required_abstention_categories=(
            "trigger", "preconditions", "postconditions", "exceptions",
            "timing_constraints", "referenced_messages", "referenced_fields",
            "referenced_timers", "referenced_states", "referenced_response_codes")),
    context=ContextPolicy(
        allowed_neighbour_labels=("previous_same_section", "next_same_section",
                                  "parent_section", "referenced_requirement",
                                  "referenced_table", "referenced_figure"),
        max_neighbours=4, neighbour_preview_chars=400,
        include_parent_section_title=True, include_section_intro=True,
        include_fsm_authority=True, include_derived_context=False,
        cross_section_neighbours_allowed=False,
        rationale="A requirement's obligation is stated in its own body; neighbours only "
                  "resolve pronouns and continuations, so previous/next in the SAME "
                  "section plus explicitly-referenced records is the whole admissible set. "
                  "A whole parent section is never inlined."),
    budget=SizeBudget(primary_max_chars=9000, neighbour_max_chars=2000,
                      linked_max_chars=2500, fsm_max_chars=1200,
                      candidate_max_chars=0, derived_max_chars=0, total_max_chars=16000),
    grounding=GroundingRule(
        token_grounded_fields=("actor", "referenced_messages", "referenced_fields",
                               "referenced_timers", "referenced_states",
                               "referenced_response_codes"),
        quote_grounded_item_fields=(("trigger", "quote"), ("preconditions", "quote"),
                                    ("postconditions", "quote"), ("exceptions", "quote"),
                                    ("timing_constraints", "quote"),
                                    ("dependency_candidates", "quote")),
        ungrounded_routing_fields=("summary", "query_intents"),
        groundable_sections=(SECTION_PRIMARY,)),
    abstention_behaviour=(
        "Per-field: name the category in `abstentions`. If mentions were emitted and none "
        "grounds in the unit body, the whole envelope is quarantined, not dropped."),
)

# ---------------------------------------------------------------------------
# F2 · passage_enrichment
# ---------------------------------------------------------------------------

F_PASSAGE_ENRICHMENT = PromptFamilySpec(
    name="passage_enrichment", version="1", layer=2, kind="generation",
    semantic_task="Produce lightweight ROUTING metadata for one non-normative passage so "
                  "retrieval can find it. This family extracts no obligations.",
    applies_to=("block", "source_unit", "figure", "table", "note", "example"),
    input_evidence_schemas=PASSAGE_INPUT_SCHEMAS,
    required_metadata=("unit_id", "unit_type", "section_id", "section_title",
                       "clause_path", "discourse_role", "input_schema"),
    required_metadata_by_input_schema={
        "table": ("table_id", "resolved_header", "header_resolution_status",
                  "source_row_count", "included_row_count", "table_completeness"),
        "figure": ("figure_id", "detailed_description_present",
                   "figure_record_completeness"),
    },
    system=_SAFETY + (
        "TASK SCOPE: one non-normative passage — prose, a NOTE, an EXAMPLE, a figure "
        "record, or one table. You produce ROUTING metadata only. You do not extract "
        "obligations, actors or conditions; a different family does that.\n"
        "For the `table` input schema you receive the COMPLETE table: the caption, the "
        "resolved header keys, the raw header rows, and EVERY row in source order with its "
        "row id and its `cells_by_header` mapping. `raw_cells` accompanies any row whose "
        "header mapping is not provably lossless. Nothing was sampled, batched or "
        "truncated, and `completeness` states that in checkable form — so a fact you do "
        "not find in these rows is a fact the table does not contain.\n"
        "For the `figure` input schema you receive the COMPLETE figure record: the full "
        "caption, the UNCROPPED detailed description, and every associated source block. "
        "There is no image; the description is the figure.\n"
        "Phase 1's narrative table summary and short figure summary, when present, appear "
        "only in DERIVED CONTEXT and are paraphrases — never quote them."),
    instruction=(
        "Emit routing metadata for this passage.\n"
        "- `entity_mentions[].surface` must be a verbatim token from the passage.\n"
        "- `summary`, `keywords`, `aliases` and `query_intents` are routing text: not "
        "grounded, never citable.\n"
        "- If the passage names no protocol entity, return an empty `entity_mentions` and "
        "say so in `abstentions`.\n"
        "- For a table, read EVERY row before answering. The rows are complete; there is "
        "no continuation batch and no second call.\n"
        "- For a figure, read the whole detailed description. It has not been shortened."),
    output=OutputContract(
        schema_id="passage_enrichment/1",
        required={"summary": "str", "keywords": "list", "entity_mentions": "list"},
        optional={"aliases": "list", "topic": "str", "query_intents": "list"},
        item_schemas={"entity_mentions": {"required": {"surface": "str", "type": "str"}}},
        item_enums={"entity_mentions": {"type": ENTITY_MENTION_TYPES}},
        required_abstention_categories=("entity_mentions", "topic", "aliases")),
    context=ContextPolicy(
        allowed_neighbour_labels=("previous_same_section", "next_same_section",
                                  "parent_section"),
        max_neighbours=2, neighbour_preview_chars=300,
        include_parent_section_title=True, include_section_intro=False,
        include_derived_context=True,
        rationale="Routing metadata needs the passage and its section heading. Two "
                  "same-section neighbours resolve a truncated NOTE or a dangling "
                  "'this'; nothing further improves a keyword list and every extra "
                  "passage adds a chance of attributing a neighbour's entity to this one."),
    # A complete table is the primary evidence, so the primary ceiling IS the deployment
    # input allowance minus the fixed rendering overhead. The old 4,000 was an artificial
    # limit that would have forced row bounding on 10 of the 272 tables.
    budget=SizeBudget(primary_max_chars=34000, neighbour_max_chars=1200,
                      linked_max_chars=0, fsm_max_chars=0, candidate_max_chars=0,
                      derived_max_chars=1200, total_max_chars=36000),
    grounding=GroundingRule(
        token_grounded_fields=(),
        quote_grounded_item_fields=(),
        ungrounded_routing_fields=("summary", "keywords", "aliases", "query_intents",
                                    "topic"),
        groundable_sections=(SECTION_PRIMARY,)),
    abstention_behaviour=(
        "An empty `entity_mentions` plus a named category in `abstentions` is a valid, "
        "expected result for a passage that names no entity."),
)

# ---------------------------------------------------------------------------
# F2b · section_prose  (Package E §5.3)
# ---------------------------------------------------------------------------
# WHY THIS FAMILY EXISTS.
# `passage_enrichment` calls once per prose unit. On the pre-Package-D corpus that was
# 3,402 calls, each seeing one 4,000-character window of a discourse that runs across the
# whole clause -- so a call could be asked what "this" refers to while the antecedent sat
# in the previous call. Package D made the alternative measurable: grouping the canonical
# prose units by section gives 338 whole-section packets, body p50 62 tokens, p90 415,
# max 3,986 against a 9,216-token ceiling. ZERO sections need splitting. One call per
# section is not a compromise for cost; it is the unit at which the prose is coherent.
#
# `passage_enrichment` is NOT deleted: it still serves tables and figures, which are
# single records and have no section-level grouping.
#
# VERSION 1 -> 2 (Package F §3.3). Version 1 emitted routing metadata only: a summary, a
# keyword list and typed entity mentions. That was the right output while `section_prose`
# existed to replace 3,402 per-unit `passage_enrichment` calls -- but it means the largest
# single population of ISO prose in the corpus contributes NOTHING to the semantic graph
# beyond retrieval keywords. Version 2 keeps every version-1 field and adds the shared
# Package F item shapes, so the same 338 calls now also yield assertions, structured
# conditions, open applicability candidates, relation proposals and hierarchy candidates.
#
# The AUTHORITY does not change with the schema. Ordinary prose is `informative`, and
# `open_semantics.AUTHORITY_MODALITY_DOMAIN` admits only `informative` and
# `non_normative_or_unspecified` under it -- so an assertion extracted here can describe
# what the section says and can never become an obligation. The obligations live in the
# normative units, which `requirement_assertions` reads against their own complete bodies.
#
# `entity_mentions` moves to the shared shape (`surface` + open `kind`) in this version.
# Version 1's closed 9-value `type` enum is the same construct that rejected 291 real ISO
# terms elsewhere in the run, and having two mention shapes would force Package G's
# canonicaliser to special-case one family.
F_SECTION_PROSE = PromptFamilySpec(
    name="section_prose", version="2", layer=2, kind="generation",
    semantic_task="Read the COMPLETE ordinary prose of one section as one discourse and "
                  "extract what it states — entities, descriptive assertions, conditions, "
                  "applicability and candidate relations — without turning any of it into "
                  "an obligation.",
    applies_to=("section",),
    input_evidence_schemas=("section_prose",),
    required_metadata=("unit_id", "section_id", "section_title", "clause_path",
                       "parent_section_title", "grandparent_section_title",
                       "source_unit_ids", "structural_markers", "authority_class"),
    system=_SAFETY + (
        "TASK SCOPE: the complete ordinary prose of ONE section, in source order, as one "
        "discourse.\n"
        "ORDINARY PROSE IS INFORMATIVE. It describes, introduces, motivates and explains. "
        "It is NOT where this specification's obligations live: those are in the numbered "
        "normative units, each of which is read against its own complete body by a "
        "different family. So you extract what this prose STATES — never an obligation. "
        "This is enforced rather than requested: every item you return is stamped with "
        "this unit's authority class, `informative`, and the validator admits only "
        "`informative` and `non_normative_or_unspecified` modalities under it. An "
        "assertion returned with `shall` is rejected and recorded, not weakened.\n"
        "WHAT YOU ARE LOOKING AT. The PRIMARY EVIDENCE is every canonical ordinary-prose "
        "source unit of this section, concatenated in source order, each preceded by its "
        "source unit id. Requirements, tables, figures, definitions, NOTEs and EXAMPLEs "
        "that sit between them are NOT reproduced -- each is enriched by its own family "
        "against its own complete record. Where one interrupted the prose you will find a "
        "compact structural marker at that exact position, e.g. "
        "`<<requirement V2G20-1234>>`. A marker is a POSITION, not evidence: it tells you "
        "the prose you are reading was interrupted there, and it can never be quoted.\n"
        "The section title, its parent's and its grandparent's are given as METADATA. They "
        "are authoritative structure and are not quotable prose."),
    instruction=(
        "Read the section's prose and extract what it states.\n"
        "- Every list is judged ITEM BY ITEM: one bad item is dropped with its reason and "
        "its siblings publish. Return every distinct item the prose supports.\n"
        "- `entity_mentions[].surface` must be a verbatim token from the prose itself, "
        "never from a structural marker, a title or a source unit id. `kind` is a routing "
        "hint for the canonicaliser, not a claim.\n"
        "- `assertions`: one item per distinct thing the prose STATES — what a component "
        "does, what a mechanism is for, what a term covers. `action` and the open `actor` "
        "and `object` fields take the source's own words. `modality` here is `informative` "
        "or `non_normative_or_unspecified`; this prose states no obligations.\n"
        "- `conditions`: one item per circumstance, qualification or exception the prose "
        "states, always with `original_text` and a verbatim `quote`. Decompose into "
        "subject/operator/value where you can; where you cannot, set "
        "`kind=unresolved_expression` and keep the text. Never drop a condition because it "
        "would not decompose.\n"
        "- `applicability_candidates`: where the prose says WHICH SITUATIONS the material "
        "applies to. `dimension` and `value` are OPEN — name the distinction the source "
        "actually draws, in its own words. These are candidates and never override a "
        "deterministic value.\n"
        "- `relation_proposals`: only where a quote states or necessarily implies the "
        "relation. Endpoints are surfaces, not ids. `support_type=co_mention` is the "
        "correct, recorded answer for two entities that merely appear together.\n"
        "- `hierarchy_candidates`: a concept, mechanism, process or stage the prose "
        "introduces. Candidates for a later phase, never a hierarchy — do not invent a "
        "parent to make a tree.\n"
        "- `summary`, `keywords`, `aliases` and `query_intents` are routing text: not "
        "grounded, never citable.\n"
        "- `covered_source_unit_ids` must list the source unit ids you actually read, so "
        "coverage is checkable rather than assumed.\n"
        "- A section whose prose names no protocol entity returns an empty "
        "`entity_mentions` and says so in `abstentions`. That is a normal result."),
    output=OutputContract(
        schema_id="section_prose/2",
        required={"summary": "str", "keywords": "list", "entity_mentions": "list"},
        optional={"aliases": "list", "topic": "str", "query_intents": "list",
                  "covered_source_unit_ids": "list", "assertions": "list",
                  "conditions": "list", "applicability_candidates": "list",
                  "relation_proposals": "list", "hierarchy_candidates": "list"},
        item_schemas=open_item_schemas(
            "entity_mentions", "assertions", "conditions", "applicability_candidates",
            "relation_proposals", "hierarchy_candidates")[0],
        item_enums=open_item_schemas(
            "entity_mentions", "assertions", "conditions", "applicability_candidates",
            "relation_proposals", "hierarchy_candidates")[1],
        required_abstention_categories=("entity_mentions", "topic", "aliases",
                                        "assertions", "conditions",
                                        "applicability_candidates", "relation_proposals",
                                        "hierarchy_candidates")),
    context=ContextPolicy(
        allowed_neighbour_labels=("parent_section",),
        max_neighbours=2, neighbour_preview_chars=300,
        include_parent_section_title=True, include_section_intro=False,
        include_derived_context=False,
        rationale="The packet already IS the whole section, so same-section neighbours "
                  "are not a thing: there is nothing inside the section it does not "
                  "contain. Ancestry three deep is the only context that adds anything, "
                  "and it arrives as metadata rather than as quotable text."),
    budget=SizeBudget(primary_max_chars=34000, neighbour_max_chars=1200,
                      linked_max_chars=0, fsm_max_chars=0, candidate_max_chars=0,
                      derived_max_chars=0, total_max_chars=36000),
    grounding=GroundingRule(
        token_grounded_fields=(),
        # Version 1 declared NO grounded field at all. That was defensible for a pure
        # routing family and is not defensible now: `assertions` and `conditions` are
        # claims about what the section says, and Package B measured what happens to an
        # unvalidated generative field — the family with `token_grounded_fields=()` had the
        # highest yield in the Qwen run precisely because nothing checked it, and 804 of
        # its 3,203 summaries carried a modal the source did not.
        quote_grounded_item_fields=open_grounded_fields(
            "entity_mentions", "assertions", "conditions", "applicability_candidates",
            "relation_proposals", "hierarchy_candidates"),
        ungrounded_routing_fields=("summary", "keywords", "aliases", "query_intents",
                                   "topic"),
        groundable_sections=(SECTION_PRIMARY,)),
    abstention_behaviour=(
        "An empty `entity_mentions` with a named category in `abstentions` is valid for a "
        "section whose prose names no entity."),
)

# ---------------------------------------------------------------------------
# F3 · field_semantics
# ---------------------------------------------------------------------------

F_FIELD_SEMANTICS = PromptFamilySpec(
    name="field_semantics", version="2", layer=2, kind="generation",
    semantic_task="Read the `Semantics` PROSE CELL of one field row into typed "
                  "constraints: cardinality, allowed values, units and limits.",
    applies_to=("field",),
    input_evidence_schemas=("table_row",),
    required_metadata=("unit_id", "owner_node_id", "owner_name", "field_name",
                       "table_id", "table_caption", "resolved_header",
                       "header_resolution_status", "section_id", "clause_path",
                       "target_row_id", "owning_table_is_complete"),
    system=_SAFETY + (
        "TASK SCOPE: the `Semantics` cell of ONE field row.\n"
        "The COMPLETE owning table travels with this packet as SUPPORTING context so you "
        "can resolve the header and see what the columns mean. Exactly one row carries "
        "`is_target_row: true` and its id is in `target_row_id`. Extract semantics for "
        "THAT ROW ONLY. A constraint stated in a sibling row belongs to the sibling row; "
        "attributing it here is the specific wrong-ownership error this packet shape "
        "risks, and it is worse than an abstention.\n"
        "The field's name, its datatype, the simpleType/complexType distinction, its "
        "enumeration marker and its clause reference are ALREADY PARSED from the `Type` "
        "cell and are given to you as metadata. Do not re-derive them and do not "
        "contradict them: if the cell text disagrees with the parsed type, say so in "
        "`abstentions` rather than overwriting the parse."),
    instruction=(
        "Extract the typed constraints this field row states.\n"
        "- The AUTHORITATIVE EVIDENCE is labelled by category. Every claim you make must "
        "name the category it came from in `grounding_sources`, as "
        "`{\"field\": <output field>, \"category\": <one of the listed categories>}`.\n"
        "- `target_row_semantics`, `target_row_type`, `target_row_other_cells` and "
        "`linked_normative_evidence` can support a claim about this field. "
        "`owning_table_caption` and `deterministic_type_metadata` explain what the columns "
        "MEAN; they say nothing about this row and cannot support a claim. A sibling row "
        "says nothing about the target field at all.\n"
        "- `allowed_values` entries must be verbatim tokens from the target row's own "
        "`Semantics` or `Type` cell, or from linked annex evidence when it is supplied.\n"
        "- `cardinality` is `conditional` only when the cell states the condition; put "
        "that condition in `condition_of_presence`.\n"
        "- A numeric limit belongs in `value_constraints` with its verbatim quote.\n"
        "- Quote only from the TARGET row's `Semantics` or `Type` cell. The other rows are "
        "there to explain the columns, not to be extracted."),
    output=OutputContract(
        schema_id="field_semantics/2",
        required={"cardinality": "str", "allowed_values": "list",
                  "value_constraints": "list"},
        optional={"condition_of_presence": "str", "unit": "str",
                  "default_semantics": "str", "absence_semantics": "str",
                  "references_clause": "list", "references_type": "list",
                  "applicability_cues": "list", "grounding_sources": "list"},
        enums={"cardinality": CARDINALITY},
        item_schemas={"value_constraints": {"required": {"constraint": "str",
                                                          "quote": "str"},
                                             "optional": {"unit": "str"}},
                      "grounding_sources": {"required": {"field": "str",
                                                          "category": "str"}}},
        item_enums={"grounding_sources": {"category": FIELD_EVIDENCE_CATEGORIES}},
        required_abstention_categories=("allowed_values", "value_constraints", "unit",
                                        "condition_of_presence", "absence_semantics")),
    context=ContextPolicy(
        allowed_neighbour_labels=("owning_table", "referenced_table"),
        max_neighbours=1, neighbour_preview_chars=300,
        protected_neighbour_labels=("owning_table",),
        include_parent_section_title=False, include_section_intro=False,
        rationale="A field's constraints are stated in its own cell, and the OWNING TABLE "
                  "is mandatory context — without the caption and the resolved header, "
                  "`value1 | value2 | value3` has no meaning. Pass 1 excluded sibling rows "
                  "outright because they are the likeliest source of a wrong-ownership "
                  "error; Pass 2 sends the COMPLETE table instead and controls that risk "
                  "by NAMING the target row in the record (`is_target_row`) and in the "
                  "metadata (`target_row_id`), which is checkable, where exclusion merely "
                  "hid the columns' meaning."),
    budget=SizeBudget(primary_max_chars=6000, neighbour_max_chars=28000,
                      linked_max_chars=0, fsm_max_chars=0, candidate_max_chars=0,
                      derived_max_chars=400, total_max_chars=36000),
    grounding=GroundingRule(
        token_grounded_fields=("allowed_values", "references_type"),
        quote_grounded_item_fields=(("value_constraints", "quote"),),
        ungrounded_routing_fields=(),
        # LINKED is admitted because the target row's own Type cell now travels there as a
        # separately labelled authoritative item. In version 1 it was structured metadata
        # only, so a `references_type` the prompt explicitly invited could not ground.
        groundable_sections=(SECTION_PRIMARY, SECTION_LINKED)),
    abstention_behaviour=(
        "A stub cell yields `cardinality=unknown`, empty lists, and the categories named "
        "in `abstentions`. An empty result is correct here far more often than not."),
)

# ---------------------------------------------------------------------------
# F4 · transition_semantics
# ---------------------------------------------------------------------------

F_TRANSITION_SEMANTICS = PromptFamilySpec(
    name="transition_semantics", version="1", layer=2, kind="generation",
    semantic_task="Recover the GUARD, the ACTION and the BRANCH KIND of one FSM "
                  "transition from the BODIES of the requirements it references.",
    applies_to=("transition", "parallel_feature", "fsm_boundary"),
    input_evidence_schemas=("fsm_transition",),
    required_metadata=("unit_id", "mode", "fsm_id", "from_state_label", "to_state_label",
                       "is_self_loop", "sibling_transition_ids", "is_entry", "is_exit",
                       "evcc_refs", "secc_refs"),
    system=_SAFETY + (
        "TASK SCOPE: one FSM transition.\n"
        "THE FSM TOPOLOGY IS AUTHORITATIVE AND FIXED. You may not invent a state or a "
        "transition, and you may not name a target state other than the given "
        "`to_state_label`; if the requirement text implies a different target, that is a "
        "CONFLICT to report, not a correction to apply.\n"
        "The FSM files contain NO guard, action, condition or branch kind. Everything you "
        "emit must come out of the referenced requirement BODIES, which are supplied in "
        "full and labelled with the actor whose reference list named them.\n"
        "The full list of sibling transitions out of the same state is given so you can "
        "tell a branch from the normal path. A single outgoing transition is not a branch."),
    instruction=(
        "Determine this transition's guard, action and branch kind.\n"
        "- Every guard and every action needs a verbatim `quote` FROM A REFERENCED "
        "REQUIREMENT BODY. A quote that is only a requirement id is rejected.\n"
        "- `branch_kind` must be consistent with the given topology: `self_loop` only when "
        "`is_self_loop` is true; `terminal` only when the target is the exit state; and "
        "`optional_parallel` when the metadata says `record_kind: optional_parallel_feature` "
        "— that record is not a sequential transition, it has no from/to state, and "
        "`optional_parallel` is then the only correct value.\n"
        "- If the referenced bodies state no condition, return empty `guards` and name the "
        "category in `abstentions`. An unguarded transition is a real finding."),
    output=OutputContract(
        schema_id="transition_semantics/1",
        required={"branch_kind": "str", "guards": "list", "actions": "list"},
        optional={"trigger_message": "str", "entry_semantics": "str",
                  "exit_semantics": "str", "conflicts": "list"},
        enums={"branch_kind": BRANCH_KIND},
        item_schemas={
            "guards": {"required": {"kind": "str", "text": "str", "quote": "str",
                                     "requirement_id": "str"}},
            "actions": {"required": {"text": "str", "quote": "str",
                                      "requirement_id": "str"},
                         "optional": {"actor": "str"}},
            "conflicts": {"required": {"description": "str", "quote": "str"}},
        },
        item_enums={"guards": {"kind": GUARD_KIND}, "actions": {"actor": ACTORS}},
        required_abstention_categories=("guards", "actions", "trigger_message",
                                        "entry_semantics", "exit_semantics")),
    context=ContextPolicy(
        allowed_neighbour_labels=("referenced_requirement", "sibling_transition"),
        max_neighbours=12, neighbour_preview_chars=0,
        protected_neighbour_labels=("referenced_requirement",),
        require_referenced_requirement_bodies=True,
        include_fsm_authority=True, require_fsm_authority=True,
        rationale="This family is meaningless without the FSM topology AND the COMPLETE "
                  "referenced requirement bodies — an id-only packet forces abstention "
                  "because the guard is simply not present in the FSM file. Requirement "
                  "bodies are therefore never truncated, and sibling transitions are "
                  "included as identifiers only, since their bodies would triple the "
                  "packet without adding a guard."),
    budget=SizeBudget(primary_max_chars=1500, neighbour_max_chars=0,
                      linked_max_chars=18000, fsm_max_chars=2000,
                      candidate_max_chars=0, derived_max_chars=0, total_max_chars=22000),
    grounding=GroundingRule(
        token_grounded_fields=("trigger_message",),
        quote_grounded_item_fields=(("guards", "quote"), ("actions", "quote"),
                                    ("conflicts", "quote")),
        ungrounded_routing_fields=("entry_semantics", "exit_semantics"),
        groundable_sections=(SECTION_PRIMARY, SECTION_LINKED)),
    abstention_behaviour=(
        "Empty `guards`/`actions` plus the category in `abstentions`. A guard whose quote "
        "is a bare requirement id is a validation failure, not an abstention."),
)

# ---------------------------------------------------------------------------
# F5 · applicability_cue
# ---------------------------------------------------------------------------

F_APPLICABILITY_CUE = PromptFamilySpec(
    # version 1 -> 2: the family now DECLARES that abstention is its expected default.
    # The rendered prompt text is unchanged, so a cached response stays valid; what
    # changed is how the response is scored. Versioned anyway, because "a contract change
    # requires a version change" is only a rule if it is followed when it is inconvenient.
    # v3: `mode` is no longer listed as an unresolved dimension. It is open-domain
    # and deterministically authoritative, so every answer the model could give was
    # rejected by this family's own response schema. The version bump is what stops
    # a pre-fix cached request being reused against the corrected contract.
    # v4: EVIDENCE DISCIPLINE. The sampled audit of the 9,231-call run read 29 accepted
    # outputs of this family and found 22 of them (75.9%) unsupported — the worst quality
    # result of any family, and invisible in the disposition counts because every one was
    # scored `accepted`. Extrapolated, ~117 of the 154 accepted applicability cues in that
    # run were wrong. Every failure was the same mistake in a different costume: a SURFACE
    # match treated as an applicability assertion.
    #
    #   "conductive energy transfer" (from definition 3.3, ACDP)      -> AC     WRONG
    #   "urn:iso:std:iso:15118:-20:ACDP"                              -> AC     WRONG (substring)
    #   Table 23 CouplingType enumeration listing 0x10 WPT             -> WPT    WRONG (listing != asserting)
    #   "wireless communication according to ISO 15118-8"              -> WPT    WRONG (comms != power transfer)
    #   '<ID Type> = "P" ; one character "P" ... PCID'                 -> WPT    WRONG
    #   a TLS 1.2 backwards-compatibility requirement                  -> AC     WRONG
    #   (one call returned AC+DC+WPT — the COMMON default this prompt forbids in writing)
    #
    # The instruction below is rewritten around those seven, because a rule stated in the
    # abstract ("use explicit evidence") did not survive contact with a substring.
    name="applicability_cue", version="4", layer=5, kind="generation",
    semantic_task="Propose applicability values ONLY for the dimensions that every "
                  "deterministic source left unresolved, and ONLY where the primary "
                  "evidence states applicability outright.",
    applies_to=("requirement", "table", "figure", "section", "source_unit"),
    input_evidence_schemas=("applicability_probe",),
    required_metadata=("unit_id", "unit_type", "section_id", "section_title",
                       "clause_path", "unresolved_dimensions",
                       "already_resolved_dimensions", "withheld_dimensions"),
    system=_SAFETY + (
        "TASK SCOPE: applicability cues for the listed UNRESOLVED dimensions only.\n"
        "You are the LAST resort. Local text, the section title, the linked table, FSM "
        "membership and every ancestor title have already been tried and were silent. "
        "Dimensions already resolved are shown to you so you do not contradict them; do "
        "NOT return a value for any of them.\n"
        "You do NOT arbitrate. A deterministic resolver decides the final value and will "
        "record your proposal as `inferred`, the weakest source. You therefore return no "
        "resolution status and no confidence — asking you for a verdict the code discards "
        "would invite you to assert authority you do not have.\n"
        "ABSTAINING IS THE NORMAL ANSWER. Most units that reach you carry no applicability "
        "statement at all. Returning nothing is a correct, expected result and costs you "
        "nothing. A wrong label is far more expensive than a missing one, because it is "
        "published as a graph fact.\n"
        "Absence of a cue means the dimension stays UNKNOWN. Never return COMMON, "
        "UNIDIRECTIONAL or CONDUCTIVE as a default, and never return every value at once."),
    instruction=(
        "For each unresolved dimension where the PRIMARY EVIDENCE explicitly STATES that "
        "this unit applies to a value, return the dimension, its value(s) from the allowed "
        "list, and the exact verbatim quote that states it. Omit any dimension without "
        "such a statement — do not return it with an empty value.\n"
        "\n"
        "WHAT COUNTS AS AN APPLICABILITY STATEMENT. The quote must say that this material "
        "applies to, is used for, is restricted to, or is specific to that value. "
        "Examples that DO count: \"This message is only used for AC charging\"; \"applies "
        "to WPT only\"; \"in the case of DC bidirectional power transfer, the EVCC "
        "shall...\"; \"[this clause] shall not apply to ACDP\".\n"
        "\n"
        "THE FOLLOWING NEVER ESTABLISH APPLICABILITY. Each of these produced a wrong label "
        "in the previous run:\n"
        "1. SUBSTRINGS. `ACDP`, `AC_BPT`, `DC_ACDP` and `ACD-U` are their own values. "
        "Finding the letters 'AC' inside `ACDP`, inside a namespace like "
        "`urn:iso:std:iso:15118:-20:ACDP`, or inside any identifier, is NOT evidence of AC. "
        "Match whole tokens, never fragments.\n"
        "2. \"conductive\" ALONE. Conductive power transfer covers both AC and DC and "
        "includes ACDP. It never by itself implies AC.\n"
        "3. \"wireless communication\", \"wireless connection\" or a reference to "
        "ISO 15118-8. Wireless COMMUNICATION is not wireless POWER TRANSFER. Only an "
        "explicit statement about wireless power transfer supports WPT.\n"
        "4. ENUMERATIONS, abbreviation lists, tables of allowed values, and type "
        "definitions. A row that DEFINES `0x10 = WPT` is telling you the code for WPT; it "
        "is not telling you this unit applies to WPT. Listing is not asserting.\n"
        "5. CONTEXT-ONLY MATERIAL. A clause path, section heading, parent title, figure "
        "caption or any metadata field may help you DISAMBIGUATE a statement you found in "
        "the primary evidence, but it can never be the quote. The quote must be verbatim "
        "text from the PRIMARY EVIDENCE section.\n"
        "6. A single letter or code fragment (`\"P\"`, `PCID`) that happens to appear in a "
        "value's name.\n"
        "7. Protocol, security or transport requirements with no stated power-transfer "
        "scope. A TLS version requirement is not an AC requirement.\n"
        "\n"
        "MULTI-VALUE ANSWERS ARE ALLOWED AND SOMETIMES CORRECT: if the evidence states the "
        "unit applies to both AC and DC, return both. But return more than one value only "
        "when the evidence states more than one — never as a hedge, and never all of them.\n"
        "Do not force a value. If nothing in the primary evidence states applicability, "
        "return no dimensions."),
    output=OutputContract(
        # /2: the set of dimensions this schema can be ASKED about changed when
        # `mode` was withdrawn from the prompt. The schema_id is part of the
        # request digest, so a response cached against /1 is not reused here.
        # /3: the item schema gained `evidential_status`, and the instruction that decides
        # what a legal item is was rewritten. Both move the request digest, which is what
        # stops a v3 answer being reused against the v4 contract.
        schema_id="applicability_cue/3",
        required={"dimensions": "list"},
        optional={},
        item_schemas={"dimensions": {
            "required": {"dimension": "str", "value": "list", "quote": "str"},
            # `evidential_status` was previously legal on `applicability_candidates` in
            # other families and illegal here, so the model — reasonably — emitted it and
            # lost whole items. It is now declared, and carries useful signal: an item the
            # model itself marks `inferred` is one a reviewer should look at first.
            "optional": {"evidential_status": "str"}}},
        # A dimension paired with a value legal FOR THAT dimension. The generic example
        # builder picks the first entry of each enum independently, which yields
        # `{"dimension": "connection", "value": ["AC"]}` — rejected by this family's own
        # per-dimension validator. An example that fails validation teaches the wrong shape.
        example_overrides={"dimensions": [
            {"dimension": "transfer_family", "value": ["DC"],
             "quote": "<exact verbatim sentence from PRIMARY EVIDENCE that STATES this "
                      "unit applies to DC>",
             "evidential_status": "explicitly_stated"}]},
        item_enums={"dimensions": {
            "dimension": tuple(sorted(APPLICABILITY_DIMENSION_VALUES)),
            # Every legal value across all dimensions; the per-dimension check is done by
            # the deterministic validator, which knows which dimension each item names.
            "value": tuple(sorted({v for vs in APPLICABILITY_DIMENSION_VALUES.values()
                                   for v in vs})),
            "evidential_status": ("explicitly_stated", "inferred")}},
        required_abstention_categories=tuple(sorted(APPLICABILITY_DIMENSION_VALUES))),
    context=ContextPolicy(
        allowed_neighbour_labels=("parent_section",),
        max_neighbours=1, neighbour_preview_chars=250,
        include_parent_section_title=True,
        rationale="Every richer context has already been consulted deterministically and "
                  "was silent, so adding it back only invites the model to re-read a "
                  "signal the resolver already rejected. The parent-section title is kept "
                  "because an inherited cue is a legitimate weak candidate."),
    budget=SizeBudget(primary_max_chars=2500, neighbour_max_chars=400,
                      linked_max_chars=0, fsm_max_chars=0, candidate_max_chars=0,
                      derived_max_chars=0, total_max_chars=3500),
    grounding=GroundingRule(
        token_grounded_fields=(),
        quote_grounded_item_fields=(("dimensions", "quote"),),
        ungrounded_routing_fields=(),
        groundable_sections=(SECTION_PRIMARY,)),
    abstention_behaviour=(
        "Omit the dimension entirely, or name it in `abstentions`. A dimension returned "
        "with an empty value is a validation failure: absence is not a value."),
    abstention_is_expected_by_default=True,
    abstention_default_reason=(
        "LAST-RESORT family. A unit reaches this prompt only because local text, the "
        "section title, the linked table, FSM membership and every ancestor title were "
        "already tried and were silent. Finding no cue is therefore the NORMAL correct "
        "outcome, not an anomaly — the deterministic sources with far better precision "
        "have already failed on this unit. Of 4,276 planned calls in a full run, most are "
        "expected to abstain; scoring those as `unexpected_abstention` would bury the "
        "accounting in false alarms. The secondary reason `answer_present_but_abstained` "
        "still fires when a cue WAS present and was ignored, so this stays falsifiable."),
)

# ---------------------------------------------------------------------------
# F6 · relation_generate
# ---------------------------------------------------------------------------

F_RELATION_GENERATE = PromptFamilySpec(
    name="relation_generate", version="2", layer=4, kind="generation",
    semantic_task="Propose typed relations between ALREADY-CANONICAL entities that no "
                  "deterministic rule produced.",
    applies_to=("requirement", "transition"),
    input_evidence_schemas=("relation_probe",),
    required_metadata=("unit_id", "unit_type", "src_node_id", "section_id", "clause_path",
                       "candidate_count", "legal_relation_endpoint_types"),
    system=_SAFETY + (
        "TASK SCOPE: relation candidates for ONE unit.\n"
        "`src` is supplied by the caller and is NOT yours to choose — echo it unchanged. "
        "`dst` must be an id from the CANDIDATE ENTITIES list; an id that is not in that "
        "list is a validation failure, not a new entity.\n"
        "Co-mention is NOT a relationship. A quote that merely contains both names does "
        "not support an edge.\n"
        "The legal (src_type, dst_type) pairs for every relation are given. An edge whose "
        "endpoint types are illegal for its relation is rejected, and so is any relation "
        "outside the list — including `RELATED_TO`.\n"
        "If the correct entity is absent from the candidate list, do NOT substitute the "
        "nearest one: name the gap in `abstentions`."),
    instruction=(
        "Propose the typed relations the unit body supports.\n"
        "- Each edge needs `src` (echoed), `relation` (from the list), `dst` (a candidate "
        "id), a verbatim `evidence_quote` from the unit body, and `support`.\n"
        "- `support=explicit` only when the quote states the relation; otherwise "
        "`implicit`.\n"
        "- EMITTING NOTHING IS A VALID AND COMMON ANSWER. Most units support no new "
        "relation at all. An empty `edges` list is a correct result, not a failure, and "
        "you are never scored down for it. You ARE scored down for an edge the quote does "
        "not state.\n"
        "\n"
        "PER-RELATION RULES. Each of the following was violated in the previous run and "
        "each violation published a false graph edge:\n"
        "- `USES_TIMER` requires an actual TIMER or explicit temporal mechanism as `dst` — "
        "a named timeout, a performance time, a defined interval. A certificate validity "
        "period, an expiry date, a server, an endpoint, a responder, a distribution point "
        "or a device is NOT a timer. `public key USES_TIMER validity period` and "
        "`SECC USES_TIMER OCSP responder` are both wrong.\n"
        "- `SENT_BY` / `RECEIVED_BY` apply to a MESSAGE, datagram or artifact with an "
        "explicitly named sender or receiver, and the direction must match the text. "
        "Do not use them for a generic communication relationship, and do not use them "
        "when the actor is not named in the quote. `conductive energy transfer RECEIVED_BY "
        "EV` is wrong: energy transfer is not a message.\n"
        "- `CONFLICTS_WITH` requires a stated INCOMPATIBILITY or contradiction — 'shall "
        "not be used together with', 'is mutually exclusive with'. Two things having "
        "different scope, different applicability or different names is not a conflict. "
        "`EVCC CONFLICTS_WITH SA` is wrong.\n"
        "- `GOVERNS` requires an explicit governing or controlling relation — one thing "
        "constrains, controls or determines the other. Co-mention is not governance, and "
        "an entity does not govern itself under another surface form: `issuer GOVERNS "
        "Issuer` is wrong.\n"
        "- `TRIGGERED_BY` requires the quote to state that one thing CAUSES or initiates "
        "the other. A sequence of two sentences is not a trigger.\n"
        "- `src` and `dst` must be different entities. If they resolve to the same "
        "surface, there is no edge.\n"
        "- Co-mention alone NEVER justifies any edge. If the only support you have is "
        "that both names appear in the same sentence, do not emit the edge."),
    output=OutputContract(
        schema_id="relation_generate/2",
        required={"edges": "list"},
        optional={"missing_candidates": "list"},
        item_schemas={"edges": {"required": {"src": "str", "relation": "str", "dst": "str",
                                             "evidence_quote": "str", "support": "str"}}},
        item_enums={"edges": {"relation": LLM_ELIGIBLE_RELATIONS, "support": SUPPORT}},
        required_abstention_categories=tuple(LLM_ELIGIBLE_RELATIONS)),
    context=ContextPolicy(
        allowed_neighbour_labels=("referenced_requirement", "referenced_table"),
        max_neighbours=3, neighbour_preview_chars=300,
        include_candidates=True, max_candidates=40,
        include_fsm_authority=True,
        rationale="The measured blocker was candidate assembly, not relation typing: "
                  "cases failed because the needed entity was absent from the candidate "
                  "set. Candidates therefore come from verbatim mentions in the body PLUS "
                  "the unit's Phase 1 requirement_refs and clause targets PLUS the FSM "
                  "transitions that reference it PLUS the fields of any message it names. "
                  "Neighbour prose is capped tightly because it is the main source of "
                  "edges attributed to the wrong unit."),
    budget=SizeBudget(primary_max_chars=9000, neighbour_max_chars=1200,
                      linked_max_chars=2000, fsm_max_chars=1200,
                      candidate_max_chars=4000, derived_max_chars=0,
                      total_max_chars=18000),
    grounding=GroundingRule(
        token_grounded_fields=(),
        quote_grounded_item_fields=(("edges", "evidence_quote"),),
        ungrounded_routing_fields=(),
        groundable_sections=(SECTION_PRIMARY, SECTION_LINKED)),
    abstention_behaviour=(
        "An empty `edges` list plus the relation names in `abstentions`. For every "
        "relation the caller constructed a candidate space for, the coverage record marks "
        "the result `genuinely_absent`; for the rest it stays `not_evaluated`."),
    # AN EMPTY EDGE SET IS THE EXPECTED ANSWER FOR THIS FAMILY.
    #
    # MEASURED REASON. 191 of 520 calls (36.7%) returned a byte-identical empty result and
    # were all scored `unexpected_abstention`, making it this family's second-largest
    # outcome and the third-largest cluster in the whole run. Inspection of the packets
    # showed nothing was lost: for a `requirement` source, 7 of the 10 relation types the
    # model abstained from were unemittable by construction — SENT_BY, RECEIVED_BY,
    # TRIGGERED_BY and GUARDED_BY are endpoint-illegal from a requirement, and USES_TIMER,
    # DEPENDS_ON and CONFLICTS_WITH had ZERO candidates in all 191 packets. The model was
    # penalised for declining to invent edges, which is the one behaviour this family most
    # needs from it.
    #
    # This is not a softening. Under-generation is still visible: GOVERNS was legal and
    # candidate-backed in all 191, so a run where nothing is proposed anywhere remains a
    # signal — it just is not spelled `unexpected_abstention` on every individual call.
    abstention_is_expected_by_default=True,
    abstention_default_reason=(
        "PROPOSAL family, not an extraction family. It is asked to find relations that no "
        "deterministic rule already produced, over a candidate space the packet builder "
        "constructs — and for most units that space is empty or admits no supportable "
        "edge. Emitting nothing is the instruction's own stated valid answer. The "
        "secondary reason `answer_present_but_abstained` still fires when candidates "
        "existed and were ignored, so under-generation stays falsifiable."),
)

# ---------------------------------------------------------------------------
# F7 · relation_verify
# ---------------------------------------------------------------------------

F_RELATION_VERIFY = PromptFamilySpec(
    name="relation_verify", version="1", layer=4, kind="verification",
    semantic_task="Independently judge ONE proposed edge: does this evidence support this "
                  "exact relation, in this exact direction, between these exact endpoints?",
    applies_to=("relation_candidate",),
    input_evidence_schemas=("edge_candidate",),
    required_metadata=("unit_id", "src_node_id", "src_type", "dst_node_id", "dst_type",
                       "relation", "legal_endpoint_types", "source_passage_id"),
    system=_SAFETY + (
        "TASK SCOPE: verification of one edge. You did NOT generate this candidate and you "
        "are not shown the reasoning that produced it. Judge only the edge, its quote, its "
        "two endpoints and the surrounding source passage.\n"
        "Generation may not self-approve, which is why this is a separate call: agreeing "
        "with a proposal is not verification.\n"
        "Rejecting is expected and healthy. A run in which nothing is rejected is evidence "
        "that this step is not working."),
    instruction=(
        "Decide whether the evidence semantically supports this exact relation and "
        "direction.\n"
        "- `support_status=explicit` — the passage states it.\n"
        "- `implicit` — it follows necessarily from the passage.\n"
        "- `insufficient` — the passage does not establish it (co-mention only).\n"
        "- `contradicted` — the passage states something incompatible.\n"
        "- `ambiguous` — the passage could support either direction or either endpoint.\n"
        "Also report whether the direction and the endpoint types are correct, and give "
        "one sentence of reason."),
    output=OutputContract(
        schema_id="relation_verify/1",
        required={"support_status": "str", "direction_ok": "bool",
                  "endpoint_types_ok": "bool", "reason": "str"},
        optional={},
        enums={"support_status": SUPPORT_STATUS},
        required_abstention_categories=()),
    context=ContextPolicy(
        allowed_neighbour_labels=(), max_neighbours=0,
        include_candidates=False,
        rationale="Verification sees the edge, its quote, both typed endpoints and the "
                  "surrounding source passage — and nothing else. Extra context is a "
                  "liability here: a verifier given the generator's candidate list starts "
                  "reconstructing the generator's reasoning instead of testing the claim."),
    budget=SizeBudget(primary_max_chars=4000, neighbour_max_chars=0, linked_max_chars=0,
                      fsm_max_chars=0, candidate_max_chars=0, derived_max_chars=0,
                      total_max_chars=5500),
    grounding=GroundingRule(
        token_grounded_fields=(), quote_grounded_item_fields=(),
        ungrounded_routing_fields=("reason",),
        groundable_sections=(SECTION_PRIMARY,)),
    abstention_behaviour=(
        "`insufficient` is the abstention for this family. `explicit`/`implicit` are "
        "accepted; `insufficient`/`contradicted` are a semantic rejection; `ambiguous` is "
        "quarantined. Nothing is dropped."),
)

# ---------------------------------------------------------------------------
# F8 · stage_narrative
# ---------------------------------------------------------------------------

F_STAGE_NARRATIVE = PromptFamilySpec(
    name="stage_narrative", version="1", layer=6, kind="synthesis",
    semantic_task="Write the routing narrative for ONE stage card from its "
                  "already-assembled structured facts — not from source text.",
    applies_to=("stage", "mode_route"),
    input_evidence_schemas=("stage_card", "mode_route_record"),
    required_metadata=("unit_id", "record_kind", "mode", "fsm_id", "coverage_gaps",
                       "input_schema"),
    required_metadata_by_input_schema={
        "stage_card": ("stage_id", "state_label", "message_ids", "actor_roles",
                       "governing_requirement_ids", "entry_transition_ids",
                       "exit_transition_ids", "timer_ids", "response_code_ids",
                       "predecessor_stage_ids", "successor_stage_ids",
                       "fields_by_owning_message", "field_id_total"),
        "mode_route_record": ("route_id", "title", "stage_ids", "entry_stage",
                              "exit_stage", "order_status", "sequence_order", "actors"),
    },
    system=_SAFETY + (
        "TASK SCOPE: the narrative of ONE record, which is EITHER a stage card "
        "(`input_schema: stage_card`) OR a mode-route record "
        "(`input_schema: mode_route_record`). "
        "The metadata says which, and the two are not interchangeable: a stage card has a "
        "state label, messages and entry/exit transitions; a process record has an ordered "
        "list of stage ids, an entry and an exit stage, and an `order_status` that may say "
        "the order is breadth-first because the topology contains cycles. Write about the "
        "shape you were actually given.\n"
        "Your input is a STRUCTURED RECORD, not source text — this family is synthesis, "
        "not extraction.\n"
        "You may not introduce any id that is not in the supplied record. Every sentence "
        "must be reconstructible from it.\n"
        "Your output is a DERIVED MODEL ABSTRACTION written to `routing_text`. It is never "
        "written to `source_text`, is not ISO text, and can never satisfy a citation.\n"
        "The record's `coverage_gaps` are facts about what is missing. Report them; do not "
        "paper over them with plausible protocol knowledge."),
    instruction=(
        "Write the stage's routing narrative from the record.\n"
        "- `summary`: two or three sentences on what happens at this stage.\n"
        "- `purpose`: why the stage exists in this process.\n"
        "- `normal_path`: the expected message exchange, using only ids from the record.\n"
        "- `error_paths`: only those the record's response codes and exit transitions "
        "support.\n"
        "- `gaps`: restate the record's coverage gaps, plus anything the record cannot "
        "answer.\n"
        "- For a stage card, the field inventory is grouped by owning message. Every field "
        "id is present — the grouping is a restructuring, not a summary — so an id you "
        "cannot find in it does not belong to this stage.\n"
        "- For a process record, `normal_path` is the ordered stage sequence, and if "
        "`order_status` says the order is breadth-first because of cycles, say so rather "
        "than presenting it as a strict sequence."),
    output=OutputContract(
        schema_id="stage_narrative/1",
        required={"summary": "str", "purpose": "str", "normal_path": "str",
                  "error_paths": "list", "gaps": "list"},
        optional={"referenced_ids": "list"},
        required_abstention_categories=("normal_path", "error_paths"),
        no_categorical_fields_reason=(
            "every output field of this family is free prose or a list of prose. There "
            "is no categorical field to enumerate; the constraint that does the work here "
            "is the id-closure rule — `referenced_ids` must be a subset of the supplied "
            "stage record, enforced by the deterministic validator.")),
    context=ContextPolicy(
        allowed_neighbour_labels=(), max_neighbours=0,
        include_candidates=False, include_fsm_authority=False,
        rationale="The card IS the context. Feeding raw source text back in is the "
                  "failure mode where a paraphrase becomes the retrievable "
                  "representation of normative content; regenerating from structured "
                  "facts makes every sentence checkable against the record."),
    budget=SizeBudget(primary_max_chars=32000, neighbour_max_chars=0, linked_max_chars=0,
                      fsm_max_chars=0, candidate_max_chars=0, derived_max_chars=0,
                      total_max_chars=36000),
    grounding=GroundingRule(
        # `referenced_ids` is checked by the id-CLOSURE rule (subset of the supplied
        # record), not by token grounding: closure gives the precise reason, and token
        # grounding against the serialised record would pass for the wrong reason.
        token_grounded_fields=(),
        quote_grounded_item_fields=(),
        ungrounded_routing_fields=("summary", "purpose", "normal_path", "error_paths",
                                    "gaps"),
        groundable_sections=(SECTION_PRIMARY,),
        derived_context_can_ground=False),
    abstention_behaviour=(
        "A thin card yields a short summary and explicit `gaps`. Inventing a plausible "
        "normal path for a stage with no resolved message is the specific failure this "
        "family must not commit."),
)


#: The nine families frozen before Package F.
_PRE_FGH: tuple[PromptFamilySpec, ...] = (
    F_REQUIREMENT_SEMANTICS, F_PASSAGE_ENRICHMENT, F_SECTION_PROSE, F_FIELD_SEMANTICS,
    F_TRANSITION_SEMANTICS, F_APPLICABILITY_CUE, F_RELATION_GENERATE,
    F_RELATION_VERIFY, F_STAGE_NARRATIVE,
)


def _registry() -> dict[str, PromptFamilySpec]:
    """Build the registry from both modules, refusing a duplicate name.

    The import is deferred to here because `families_fgh` imports `_SAFETY` from this
    module: a top-level import in both directions is a cycle. A duplicate name would
    otherwise silently overwrite a family — the dict-comprehension form this replaces had
    exactly that property, and a shadowed family reads downstream as "the family made no
    calls" rather than as an error.
    """
    pass  # merged: same file
    out: dict[str, PromptFamilySpec] = {}
    for fam in (*_PRE_FGH, *FGH_FAMILIES):
        if fam.name in out:
            raise ValueError(
                f"duplicate prompt family name {fam.name!r}: a family registered twice "
                f"silently replaces the first, and the loss looks like a family that "
                f"made no calls")
        out[fam.name] = fam
    return out


REGISTRY: dict[str, PromptFamilySpec] = _registry()
FAMILY_NAMES = tuple(sorted(REGISTRY))

DETERMINISTIC_BUILDERS_NO_PROMPT = (
    "definitions_and_abbreviations", "messages", "complex_types", "fields_structure",
    "response_codes", "timers", "actor_roles", "fsm_states", "fsm_topology",
    "request_response_pairing", "stage_and_process_assembly",
)


def specialisation_report() -> dict[str, object]:
    """Evidence that the families are specialised, not one prompt with N labels.

    Package F added seven generation families that SHARE ITEM SHAPES (``open_semantics``)
    while sharing no task, system prompt or instruction. This report is what makes that
    distinction checkable: ``all_distinct`` still requires every semantic task, response
    schema, system prompt and instruction to be unique across the whole registry, so a
    family that borrowed another's prompt to save effort would fail here.
    """
    tasks = {f.name: f.semantic_task for f in REGISTRY.values()}
    schemas = {f.name: f.output.schema_id for f in REGISTRY.values()}
    systems = {f.name: f.system for f in REGISTRY.values()}
    instructions = {f.name: f.instruction for f in REGISTRY.values()}
    policies = {f.name: str(sorted(f.context.describe().items()))
                for f in REGISTRY.values()}
    budgets = {f.name: f.budget.total_max_chars for f in REGISTRY.values()}
    vocabs = {f.name: sorted(set(f.output.enums) | set(f.output.item_enums))
              for f in REGISTRY.values()}
    all_distinct = (len(set(tasks.values())) == len(REGISTRY)
                    and len(set(schemas.values())) == len(REGISTRY)
                    and len(set(systems.values())) == len(REGISTRY)
                    and len(set(instructions.values())) == len(REGISTRY))
    return {
        "family_count": len(REGISTRY),
        "distinct_semantic_tasks": len(set(tasks.values())),
        "distinct_response_schemas": len(set(schemas.values())),
        "distinct_system_prompts": len(set(systems.values())),
        "distinct_instructions": len(set(instructions.values())),
        "distinct_context_policies": len(set(policies.values())),
        "distinct_total_budgets": len(set(budgets.values())),
        "controlled_vocabulary_fields_by_family": vocabs,
        "all_distinct": all_distinct,
        "unified_prompt_used": False,
        "shared_component": "a safety PREAMBLE of standing prohibitions plus the "
                            "rendering utilities; no shared semantic task",
        "deterministic_builders_with_no_prompt":
            list(DETERMINISTIC_BUILDERS_NO_PROMPT),
    }


# ============================================================================
#  phase_2.prompting.render
# ============================================================================
# Rendering, snapshotting and output validation for the eight prompt families.
#
# Families share these utilities and nothing else. The rendered user message always keeps
# the seven packet sections separate and explicitly labelled, so the model can never read a
# neighbour preview or a Phase 1 narrative summary as source evidence.
#
# Snapshots are deterministic and contain no host path and no timestamp, so a prompt change
# produces a readable diff.
# ----------------------------------------------------------------------------

_HDR = {
    SECTION_PRIMARY: (
        "=== PRIMARY EVIDENCE (verbatim ISO 15118-20 via Phase 1, or verbatim FSM values; "
        "the ONLY basis for a citable claim and the ONLY section a quote may ground in "
        "unless this family says otherwise) ==="),
    SECTION_LINKED: (
        "=== LINKED EVIDENCE (records the primary evidence explicitly references; "
        "authoritative source text, quotable where this family allows it) ==="),
    SECTION_FSM: (
        "=== FSM AUTHORITY (authoritative process topology; FIXED. Do not invent a state "
        "or a transition and do not name a different target state. This is topology, not "
        "normative text: it may not be quoted as ISO wording) ==="),
    SECTION_NEIGHBOUR: (
        "=== BOUNDED NEIGHBOURING CONTEXT (labelled supporting context, NOT the extraction "
        "target; it can never ground a quote and its entities are not this unit's) ==="),
    SECTION_DERIVED: (
        "=== DERIVED CONTEXT (paraphrases and generated summaries; NOT source evidence, "
        "never quotable, never citable) ==="),
    SECTION_CANDIDATES: (
        "=== CANDIDATE ENTITIES (ids to choose among for resolution only; choosing one is "
        "NOT evidence and does not create an entity) ==="),
}


@dataclass
class RenderedPrompt:
    prompt_id: str
    family: str
    version: str
    unit_id: str
    system: str
    user: str
    schema_id: str
    packet_status: str
    included_ids: dict[str, list[str]]
    excluded: list[dict[str, Any]]
    measurements: dict[str, Any]
    content_digest: str
    request_digest: str
    #: Package E §5.2 / §5.10 — which ids the model may ground in, resolved by the SAME
    #: function `validate_output` grounds with. Emitted in the snapshot so a reviewer can
    #: see the rule the packet was built under without running the validator.
    evidence_zones: dict[str, Any] = field(default_factory=dict)
    #: Package E §5.10 — the packet's own identity record.
    packet_identity: dict[str, Any] = field(default_factory=dict)

    def snapshot(self) -> str:
        """Deterministic, human-reviewable. No absolute path, no timestamp."""
        m = self.measurements
        return "\n".join([
            f"# prompt_contract_version: {PROMPT_CONTRACT_VERSION}",
            f"# family: {self.family}@{self.version}",
            f"# response_schema: {self.schema_id}",
            f"# prompt_id: {self.prompt_id}",
            f"# content_digest: {self.content_digest}",
            f"# request_digest: {self.request_digest}",
            f"# unit_id: {self.unit_id}",
            f"# packet_status: {self.packet_status}",
            "# included_ids: " + json.dumps(self.included_ids, sort_keys=True),
            "# evidence_zones: " + json.dumps(
                (self.evidence_zones or {}).get("zones", {}), sort_keys=True),
            "# packet_identity: " + json.dumps(self.packet_identity, sort_keys=True),
            "# excluded: " + json.dumps(self.excluded, sort_keys=True),
            "# sizes: " + json.dumps(
                {k: m.get(k) for k in (
                    "primary_evidence_chars", "neighbour_context_chars",
                    "linked_context_chars", "fsm_context_chars",
                    "derived_context_chars", "candidate_context_chars",
                    "total_context_chars", "estimated_total_tokens",
                    "over_primary_budget", "over_total_budget",
                    "rendered_input_chars", "estimated_input_tokens",
                    "input_token_allowance", "reserved_output_tokens",
                    "estimated_tokens_including_reserved_output",
                    "over_rendered_input_budget")}, sort_keys=True),
            "===== SYSTEM =====", self.system,
            "===== USER =====", self.user,
        ]) + "\n"


def request_digest(system: str, user: str) -> str:
    """Digest of the COMPLETE request. Because `user` embeds the verbatim evidence, the
    FSM block, the derived context and the candidate list, ANY change to any of them
    invalidates prompt identity and cache identity — not just a change to the id list."""
    return hashlib.sha256((system + "\x1f" + user).encode("utf-8")).hexdigest()


def render(family: PromptFamilySpec, packet: EvidencePacket, *,
           apply_context_policy: bool = True,
           token_counter: Any = None,
           token_ceiling: Optional[int] = None,
           reserved_output_tokens: Optional[int] = None,
           max_context_tokens: Optional[int] = None,
           safety_margin_tokens: int = 1024) -> RenderedPrompt:
    """Render one packet.

    ``token_counter`` / ``token_ceiling`` turn the final size gate from a CHARACTER check
    into a TOKEN check on the complete rendered request. Supplying them is what an LLM run
    and the preflight do; omitting them reproduces the historical character behaviour
    byte-for-byte, which is why the frozen Pass-1 artifacts are unaffected.

    The character gate was not merely imprecise, it was unsafe in one direction. Measured
    on the real corpus, the densest rendered packets run at 2.91 characters per token,
    while the gate was calibrated at 3.6. A 36,000-character packet is therefore up to
    ~12,400 real tokens against a 9,216-token ceiling — 34% over — and the character gate
    would pass it. No packet reaches that size today (the largest is 27,439 characters),
    so nothing is currently over budget; but the gate offered no protection, and "no
    packet happens to be too big yet" is not an enforcement mechanism.
    """
    if packet.family != family.name:
        raise PromptContractError(
            f"packet was built for family {packet.family!r} but rendered with "
            f"{family.name!r}; a packet is never portable between families")
    if reserved_output_tokens is not None:
        # The CONFIGURED reservation for this family replaces the family's declared
        # default, so what the measurement reserves and what the request asks for are the
        # same number. They were not: the reservation came from a dataclass default of
        # 1,500 in `SizeBudget` that no configuration could reach, while the wire asked
        # for whatever `llm.max_output_tokens` happened to be. Every request recorded
        # `reserved_output_tokens: 1500` regardless of the deployment.
        family = replace(family, budget=replace(
            family.budget, reserved_output_tokens=int(reserved_output_tokens)))
    if apply_context_policy:
        packet = apply_policy(packet, family)

    required = list(family.required_metadata)
    shape = packet.metadata.get("input_schema")
    by_shape = family.required_metadata_by_input_schema
    if shape is not None and shape not in family.input_evidence_schemas:
        # `input_evidence_schemas` is the family's closed set of shapes. The per-shape
        # metadata table is a SUBSET of it: a shape with no extra requirements simply has
        # no entry, which is not the same thing as an unknown shape.
        raise PromptContractError(
            f"{family.name}/{packet.unit_id}: input_schema {shape!r} is not one of this "
            f"family's declared shapes {list(family.input_evidence_schemas)}")
    required += list(by_shape.get(str(shape), ()))
    missing_meta = [k for k in required if k not in packet.metadata]
    if missing_meta:
        raise PromptContractError(
            f"{family.name}/{packet.unit_id}: missing required metadata {missing_meta} "
            f"(input_schema={shape!r}); metadata is exposed explicitly so the model never "
            f"has to infer it from prose")

    pol = family.context
    # Pass 1 of 2. The `context_too_large` note changes the prompt, so the body is built
    # once to measure the real thing, and rebuilt only if the measurement changes the
    # status. Measuring the evidence sections alone understated every packet by the whole
    # rendering overhead — instruction, metadata, schema and vocabularies — which for a
    # small unit is most of the prompt.
    user = _render_user(family, packet, pol)
    rendered = _measure_rendered(family, packet, user,
                                 token_counter=token_counter, token_ceiling=token_ceiling,
                                 max_context_tokens=max_context_tokens,
                                 safety_margin_tokens=safety_margin_tokens)
    packet.measurements.update(rendered)
    if rendered["over_rendered_input_budget"] and packet.status == "ok":
        packet.status = "context_too_large"
        user = _render_user(family, packet, pol)
        packet.measurements.update(_measure_rendered(
            family, packet, user, token_counter=token_counter,
            token_ceiling=token_ceiling, max_context_tokens=max_context_tokens,
            safety_margin_tokens=safety_margin_tokens))
        if packet.measurements.get("size_gate") == "tokens":
            packet.measurements["context_too_large_reason"] = (
                f"tokenizer_input_tokens="
                f"{packet.measurements['tokenizer_input_tokens']} exceeds the "
                f"{packet.measurements['token_ceiling']}-token input ceiling, measured "
                f"with {packet.measurements.get('token_source')} on the COMPLETE "
                f"rendered request including the chat template")
        else:
            packet.measurements["context_too_large_reason"] = (
                f"rendered_input_chars={packet.measurements['rendered_input_chars']} exceeds "
                f"rendered_input_max_chars={family.budget.rendered_input_max_chars} "
                f"(~{packet.measurements['estimated_input_tokens']} estimated input tokens "
                f"against a {packet.measurements['input_token_allowance']}-token allowance)")

    rd = request_digest(family.system, user)
    pid = "pid_" + hashlib.sha256(json.dumps(
        {"f": family.family_key, "u": packet.unit_id, "req": rd},
        sort_keys=True).encode()).hexdigest()[:24]
    zones = zone_manifest(packet, family)
    m = packet.measurements
    identity = {
        # §5.10: source entity, section, packet/part, contract, tokenizer, tokens, digest
        "source_entity_id": packet.metadata.get("unit_id", packet.unit_id),
        "section_id": packet.metadata.get("section_id"),
        "packet_id": pid,
        "part_index": packet.metadata.get("part_index", 0),
        "part_count": packet.metadata.get("part_count", 1),
        "prompt_contract_version": PROMPT_CONTRACT_VERSION,
        "family_version": family.version,
        "response_schema_id": family.output.schema_id,
        "tokenizer": m.get("token_source"),
        "model_id": m.get("token_model_id"),
        "token_count": {k: m.get(k) for k in (
            "tokenizer_input_tokens", "token_ceiling", "estimated_input_tokens",
            "reserved_output_tokens", "estimated_tokens_including_reserved_output",
            "size_gate") if m.get(k) is not None},
        "structural_markers": packet.metadata.get("structural_markers", []),
        "packet_digest": rd,
    }
    return RenderedPrompt(
        prompt_id=pid, family=family.name, version=family.version,
        unit_id=packet.unit_id, system=family.system, user=user,
        schema_id=family.output.schema_id, packet_status=packet.status,
        included_ids=packet.included_ids(), excluded=packet.excluded,
        measurements=packet.measurements, content_digest=family.content_digest(),
        request_digest=rd, evidence_zones=zones, packet_identity=identity)


def _wire_output_budget(*, reservation: int, exact_input_tokens: Optional[int],
                        max_context_tokens: int, safety_margin_tokens: int
                        ) -> tuple[int, dict[str, Any]]:
    """The `max_tokens` this ONE request may ask for, from its OWN measured input.

    MEASURED REASON. All four `parsing_failure` records of the first live Qwen3-Next-80B
    clean probe were `finish_reason=length` with `completion_tokens` exactly equal to the
    requested budget and the canonical envelope open mid-item. Not one was a fence, prose,
    an escaping fault or a parser defect — the answers were cut off. And they were cut off
    against a window that was not full:

        table:B.15      12,356 in + 6,144 out + 1,024 margin = 19,524 of 24,000
        figure:H.12      8,331 in + 6,144 out + 1,024 margin = 15,499 of 24,000
        state:ACDP:...   9,788 in + 4,096 out + 1,024 margin = 14,908 of 24,000
        requirement:...  5,255 in + 4,096 out + 1,024 margin = 10,375 of 24,000

    4,476 to 13,625 tokens of context went unused while the answer was truncated. The
    family reservation is a CONSTANT, so a small packet in a big-answer family throws its
    headroom away and a big packet gets no more room than a small one.

    WHY THE RESERVATION IS NOT SIMPLY RAISED. `input_ceiling_for(family)` is
    `min(max_input_tokens, max_context - reservation - margin)`. Raising a reservation
    LOWERS that family's input ceiling and re-opens the question preflight already
    answered on the real corpus ("packets over ceiling: 0", longest 12,356). The
    reservation therefore stays exactly as configured and keeps sizing the ceiling; only
    what this request ASKS FOR moves, and it moves on a per-packet measurement.

    THE ARITHMETIC IS SAFE BY CONSTRUCTION. A packet only reaches here having satisfied
    `exact + reservation + margin <= max_context`, so
    `max_context - exact - margin >= reservation` and the budget can only go UP. It can
    never exceed the window, because the window is what computed it. No packet that was
    sendable becomes unsendable.

    Without an exact measurement there is no headroom to spend and the reservation stands.
    """
    fields: dict[str, Any] = {
        "output_budget_reservation_tokens": int(reservation),
        "output_budget_basis": "family_reservation",
        "output_budget_headroom_tokens": None,
        "output_budget_expanded": False,
    }
    if exact_input_tokens is None:
        fields["output_budget_basis"] = "family_reservation_no_exact_measurement"
        return int(reservation), fields
    headroom = (int(max_context_tokens) - int(exact_input_tokens)
                - int(safety_margin_tokens))
    fields["output_budget_headroom_tokens"] = headroom
    if headroom <= int(reservation):
        return int(reservation), fields
    fields["output_budget_basis"] = "measured_context_headroom"
    fields["output_budget_expanded"] = True
    return headroom, fields


def _measure_rendered(family: PromptFamilySpec, packet: EvidencePacket,
                      user: str, *, token_counter: Any = None,
                      token_ceiling: Optional[int] = None,
                      max_context_tokens: Optional[int] = None,
                      safety_margin_tokens: int = 1024) -> dict[str, Any]:
    """Measure what the endpoint actually receives, plus the space kept for the answer."""
    bud = family.budget
    system_chars, user_chars = len(family.system), len(user)
    total = system_chars + user_chars
    overhead = total - packet.measurements.get("total_context_chars", 0)
    token_fields: dict[str, Any] = {}
    #: What actually goes on the wire as `max_tokens`. Defaults to the reservation and is
    #: raised to the MEASURED headroom below when a tokenizer is present. See
    #: `_wire_output_budget`.
    wire_max_tokens = int(bud.reserved_output_tokens)
    budget_fields: dict[str, Any] = {}
    over: bool
    if token_counter is not None:
        # `decide_context` owns the arithmetic: exact rendered input against the input
        # ceiling, AND input + this family's output reservation + the safety margin
        # against the model context. Two separate questions with two separate names —
        # `input_ceiling_exceeded` and `context_reservation_exceeded` — because a call
        # blocked by one is fixed differently from a call blocked by the other, and the
        # previous single boolean could not say which had happened.
        from .packets import decide_context   # local: packets imports prompts
        ceiling = int(token_ceiling if token_ceiling is not None
                      else DEFAULT_INPUT_TOKEN_CEILING)
        decision = decide_context(
            counter=token_counter, system=family.system, user=user,
            family=family.family_key,
            max_input_tokens=ceiling,
            max_context_tokens=(max_context_tokens
                                if max_context_tokens is not None
                                else ceiling + int(bud.reserved_output_tokens)
                                     + int(safety_margin_tokens)),
            output_reservation_tokens=int(bud.reserved_output_tokens),
            safety_margin_tokens=int(safety_margin_tokens),
            estimated_input_tokens=estimate_tokens(total))
        over = not decision.allowed
        n_tok = decision.exact_input_tokens
        ctx_limit = int(max_context_tokens if max_context_tokens is not None
                        else ceiling + int(bud.reserved_output_tokens)
                             + int(safety_margin_tokens))
        wire_max_tokens, budget_fields = _wire_output_budget(
            reservation=int(bud.reserved_output_tokens),
            exact_input_tokens=n_tok, max_context_tokens=ctx_limit,
            safety_margin_tokens=int(safety_margin_tokens))
        token_fields = {
            "size_gate": "tokens",
            "tokenizer_input_tokens": n_tok,
            "token_ceiling": ceiling,
            "token_source": getattr(token_counter, "source", "unknown"),
            "token_headroom": (ceiling - n_tok) if n_tok is not None else None,
            "chars_per_token_observed": (round(total / n_tok, 4)
                                         if n_tok else None),
            "context_decision": decision.describe(),
            "context_outcome": decision.outcome,
        }
    else:
        # NO TOKENIZER, NO SIZE VERDICT.
        #
        # This branch used to compare characters against `rendered_input_max_chars`, a
        # constant derived from a hardcoded 10,000-token allowance in schemas.py. In the
        # 9,231-call run it blocked three real `table_semantics` packets as
        # `context_too_large` — 36,736 and 37,341 rendered characters, about 12.8k actual
        # tokens — while the configured token ceiling was 16,384 and had room for 4k more.
        # A stale constant silently outranked the deployment configuration.
        #
        # A character count cannot decide a token ceiling, so it no longer decides
        # anything. Without a counter the packet is measured and reported, and the size
        # question is answered `tokenizer_measurement_failed` — an explicit "not
        # determined", never a size verdict dressed as one.
        over = False
        token_fields = {
            "size_gate": "tokenizer_measurement_failed",
            "size_gate_note": (
                "no tokenizer was supplied, so no size verdict was reached. The character "
                "ceiling is a packet-composition hint and is NOT a token ceiling; using it "
                "as one blocked three valid packets in the previous run. Supply a "
                "token_counter for an enforceable gate."),
            "context_outcome": "tokenizer_measurement_failed",
        }
    return {
        **token_fields,
        "rendered_system_chars": system_chars,
        "rendered_user_chars": user_chars,
        "rendered_input_chars": total,
        "rendering_overhead_chars": overhead,
        "estimated_input_tokens": estimate_tokens(total),
        "input_token_allowance": INPUT_TOKEN_ALLOWANCE,
        "reserved_output_tokens": bud.reserved_output_tokens,
        # THE PLANNING NUMBER AND THE WIRE NUMBER ARE NOT THE SAME NUMBER. See
        # `_wire_output_budget`: the reservation sizes the input ceiling, the wire budget
        # spends the window this particular packet left unused.
        "requested_max_tokens": wire_max_tokens,
        **budget_fields,
        "estimated_tokens_including_reserved_output":
            estimate_tokens(total) + bud.reserved_output_tokens,
        "rendered_input_max_chars": bud.rendered_input_max_chars,
        "over_rendered_input_budget": over,
        "measurement_basis": (
            "the COMPLETE rendered prompt: system + instruction + metadata + every "
            "evidence section + response schema + vocabularies + abstention rules, plus "
            "the reserved output allowance reported alongside it"),
    }


def _section_block(items, preview_of) -> str:
    """Render one evidence section.

    A structured record is emitted as its OWN block at indent 1 rather than nested inside
    the item array at indent 2. That is formatting, not content — but on a 62-row table
    nested four levels deep the indentation alone was costing more characters than the
    table's cells, which pushed complete tables over the input allowance for a reason that
    has nothing to do with how much the source actually says.
    """
    out: list[str] = []
    plain = [i.to_dict(preview_of(i)) for i in items if i.record is None]
    if plain:
        out.append(json.dumps(plain, ensure_ascii=False, indent=2))
    for i in items:
        if i.record is None:
            continue
        attrs = i.to_dict(0)
        record = attrs.pop("record")
        out.append("--- STRUCTURED RECORD "
                   + json.dumps(attrs, ensure_ascii=False, sort_keys=True) + " ---")
        out.append(json.dumps(record, ensure_ascii=False, indent=1))
    return "\n".join(out)


def _render_user(family: PromptFamilySpec, packet: EvidencePacket, pol) -> str:
    parts: list[str] = [family.instruction, ""]

    parts += ["=== METADATA (authoritative structural facts; usable for classification and "
              "routing, but metadata is NEVER a substitute for textual evidence and may "
              "not be converted into an unsupported semantic claim) ===",
              json.dumps(dict(sorted(packet.metadata.items())), ensure_ascii=False,
                         indent=2), ""]
    parts += [_HDR[SECTION_PRIMARY], _section_block(packet.primary, lambda i: 0)]
    if packet.status == "primary_evidence_empty":
        parts += ["",
                  "NOTE: Phase 1 has NO body text for this record. The correct response is "
                  "abstention across every evidence-bearing field. Do not reconstruct the "
                  "requirement from its id, its section, or protocol knowledge."]
    if packet.status == "context_too_large":
        parts += ["",
                  "NOTE: this record does not fit the input allowance. It has NOT been "
                  "truncated, batched, sampled or summarised; the packet is flagged "
                  "`context_too_large` with its exact measured size, the complete source "
                  "record is preserved, and NO model call is made on a partial version."]
    if packet.linked:
        parts += ["", _HDR[SECTION_LINKED],
                  _section_block(packet.linked, lambda i: 0)]
    if packet.fsm:
        parts += ["", _HDR[SECTION_FSM], _section_block(packet.fsm, lambda i: 0)]
    if packet.neighbours:
        parts += ["", _HDR[SECTION_NEIGHBOUR],
                  _section_block(packet.neighbours,
                                 lambda i: preview_chars_for(i, pol))]
    if packet.derived:
        parts += ["", _HDR[SECTION_DERIVED],
                  _section_block(packet.derived,
                                 lambda i: pol.neighbour_preview_chars)]
    if packet.candidates:
        parts += ["", _HDR[SECTION_CANDIDATES],
                  json.dumps(packet.candidates, ensure_ascii=False, indent=2)]
    # THE SHAPE EXAMPLE COMES FIRST, AND IT IS CONCRETE.
    #
    # The previous contract printed `family.output.describe()` — a type map — under the
    # header "STRICT: return this JSON object and nothing else". `{"action": "list"}` is a
    # statement about a type, but the sentence above it says to return the object. Both
    # readings are defensible and the model took them in different proportions per family:
    # 2,219 of 9,744 responses came back as the envelope and 2,191 of those were discarded,
    # 23.7% of the run, because the validator only read root-level fields.
    #
    # Pinning the canonical shape in the parser (schemas.OutputContract.unwrap) is half the
    # repair. This is the other half: an example with REAL VALUES IN REAL POSITIONS, so
    # there is no type-versus-instance ambiguity left to resolve. The type map is retained
    # below it as a FIELD REFERENCE — it carries the vocabularies and item schemas, which
    # the example cannot show exhaustively — but it is explicitly labelled as reference,
    # not as the thing to return.
    parts += ["", "=== RESPONSE SHAPE (STRICT: return ONE JSON object in exactly this "
                  "shape and nothing else — no prose, no markdown fence, no reasoning) ===",
              json.dumps(family.output.canonical_example(), ensure_ascii=False, indent=2),
              "",
              "The values above are ILLUSTRATIVE PLACEHOLDERS showing where content goes. "
              "Replace them with what the evidence supports. Keep the four root keys "
              f"exactly as shown: \"schema_id\", \"{family.output.ENVELOPE_REQUIRED_KEY}\", "
              f"\"{family.output.ENVELOPE_OPTIONAL_KEY}\", "
              f"\"{family.output.abstention_field}\". Every required field goes inside "
              f"\"{family.output.ENVELOPE_REQUIRED_KEY}\". Optional fields go inside "
              f"\"{family.output.ENVELOPE_OPTIONAL_KEY}\"; omit an optional field the "
              f"source does not support rather than inventing one. A flat object with the "
              f"fields at the root is NOT this contract and will be rejected.",
              "",
              "=== FIELD REFERENCE (types, controlled vocabularies and item schemas for "
              "the fields above — this is documentation, NOT the object to return. Every "
              "enumerated field is checked against its allowed values at parse time and a "
              "value outside them is rejected, not coerced) ===",
              json.dumps(family.output.describe(), ensure_ascii=False, indent=2),
              "",
              "=== ABSTENTION ===",
              family.abstention_behaviour]
    return "\n".join(parts) + "\n"


# ---------------------------------------------------------------------------
# Output validation: schema, then grounding
# ---------------------------------------------------------------------------

GROUNDED_ABSTENTION_VALUES = frozenset({"not_stated",
                                        "non_normative_or_unspecified"})

_TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.\-]*")
_WS_RE = re.compile(r"\s+")


#: Trailing `.` and `-` are SENTENCE PUNCTUATION, never part of an ISO identifier.
#: `.` and `-` have to stay inside the token class — ISO ids are full of them
#: (`ACDP_ConnectRes.ResponseCode`, `8.3.5.3.8`, `V2G20-1234`) — but leaving them
#: attached at the END silently broke grounding for every identifier that closes a
#: sentence.
#:
#: MEASURED IMPACT before this strip: 192 of 1,620 normative units (11.9%) contain at
#: least one identifier that ends a sentence — `AuthorizationSetupRes.`,
#: `V2G_EVCC_Sequence_Performance_Time.`, `CertificateInstallationReq.` and 197 more
#: occurrences. A model that correctly extracted any of them was told the token was
#: "not present in the authoritative evidence", and because one ungrounded mention
#: quarantines the WHOLE envelope, every other correctly-extracted field in that response
#: was discarded with it. This was the single largest source of false grounding failures.
_TRAILING_PUNCT = ".-"


def _tokens(s: Any) -> list[str]:
    out = []
    for t in _TOKEN_RE.findall(str(s or "")):
        t = t.rstrip(_TRAILING_PUNCT)
        if t:
            out.append(t)
    return out


#: Namespace prefixes Phase 1 / Pass 1 mint. A string carrying one of these, or matching a
#: requirement id, is an ID; anything else found while walking a record is prose.
_ID_PREFIXES = (
    "requirement:", "section:", "su:", "block:", "table:", "figure:", "field:",
    "message:", "complex_type:", "response_code:", "timer:", "state:", "transition:",
    "stage:", "mode_route:", "fsm:", "actor:", "definition:", "abbreviation:", "chain:",
)
_REQ_ID_RE = re.compile(r"^V2G20-\d+$")


def _is_id_shaped(value: str) -> bool:
    return value.startswith(_ID_PREFIXES) or bool(_REQ_ID_RE.match(value))


def _walk_ids(obj: Any, into: set[str]) -> None:
    """Collect every id-shaped string anywhere in a supplied record, at any depth."""
    if isinstance(obj, str):
        if _is_id_shaped(obj):
            into.add(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            _walk_ids(v, into)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _walk_ids(v, into)


def verify_token(token: str, source_text: str) -> bool:
    """Whole-token (or whole-token-run) grounding for a MENTION.

    This is why ``AC`` cannot ground inside ``capacity`` and ``Req`` cannot ground inside
    ``Required``: the comparison is on the token stream, never on the raw substring.
    """
    tt = [t.lower() for t in _tokens(token)]
    if not tt:
        return False
    src = [t.lower() for t in _tokens(source_text)]
    if len(tt) == 1:
        return tt[0] in src
    n = len(tt)
    return any(src[i:i + n] == tt for i in range(0, len(src) - n + 1))


def verify_quote(quote: str, source_text: str) -> bool:
    """Whitespace-normalised verbatim substring grounding for a PROSE SPAN."""
    q = _WS_RE.sub(" ", str(quote or "")).strip().lower()
    if not q:
        return False
    return q in _WS_RE.sub(" ", str(source_text or "")).strip().lower()


@dataclass
class OutputVerdict:
    outcome: str            # accepted | abstention | validation_failure | parsing_failure
                            # | quarantine | semantic_rejection
    parsed: Optional[dict[str, Any]] = None
    error: Optional[str] = None
    ungrounded: list[dict[str, Any]] = field(default_factory=list)
    grounded_in_neighbour_only: list[dict[str, Any]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    #: Items dropped by item-level contract validation. The raw value is retained on each,
    #: which is how a real ISO term rejected by a too-narrow enum survives to seed the
    #: alias table instead of vanishing into an error string.
    schema_rejected_items: list[dict[str, Any]] = field(default_factory=list)
    #: How many publishable fields came through validation and grounding intact. The
    #: call-level disposition is a function of this and the withheld count, not of
    #: whether any violation occurred at all.
    surviving_fields: int = 0
    #: How many of those survivors are REQUIRED fields of the contract. This is the number
    #: that decides `semantic_rejection`: a call is only a rejection when NO required claim
    #: survives. A valid table with one illegal relation proposal is `accepted_partial`.
    surviving_required_fields: int = 0
    #: The surviving required field names, for the audit trail.
    surviving_required_names: list[str] = field(default_factory=list)
    #: PACKAGE F. `open list field -> [grounding_class per item, in order]`, resolved by
    #: the VALIDATOR from the packet's zone map — never asserted by the model, which has no
    #: way to know which zone a quote came from.
    #:
    #: It is deliberately NOT written back into `parsed`. Stamping a `grounding_class` key
    #: into each item would make the parsed object fail its own closed contract on any
    #: re-validation, and the replay path re-validates. The class travels beside the
    #: response, where it is auditable and cannot corrupt it.
    item_grounding: dict[str, list[str]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"outcome": self.outcome, "error": self.error,
                "ungrounded": self.ungrounded,
                "grounded_in_neighbour_only": self.grounded_in_neighbour_only,
                "schema_rejected_items": self.schema_rejected_items,
                "surviving_fields": self.surviving_fields,
                "item_grounding": self.item_grounding,
                "notes": self.notes}


#: Phrases that legitimately state an applicability value without spelling out its code.
#: Deliberately tiny and deliberately specific. Every entry has to be a phrase that ASSERTS
#: the value, which is why "conductive" is absent from AC (it covers AC, DC and ACDP) and
#: "wireless communication" is absent from WPT (communication is not power transfer).
#: Those two inferences produced 5 of the 22 wrong accepted cues in the previous run.
_APPLICABILITY_SYNONYMS: dict[str, tuple[str, ...]] = {
    "AC": ("alternating current",),
    "DC": ("direct current",),
    "WPT": ("wireless power transfer",),
    "ACDP": ("automatic connection device", "pantograph"),
    "BPT": ("bidirectional power transfer",),
    "AC_BPT": ("ac bidirectional power transfer",),
    "DC_BPT": ("dc bidirectional power transfer",),
}

#: A token is the maximal run of characters that can carry an ISO identifier. `ACDP`,
#: `AC_BPT` and `DC_ACDP` are single tokens under this rule, which is the whole point: the
#: `AC` inside them is a fragment, not a mention.
_APPLIC_TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_\-]*")


def _value_stated_as_whole_token(value: str, quote: Any) -> bool:
    """True when `quote` mentions `value` as a whole token or a declared synonym phrase.

    THE SUBSTRING GUARD. Of 29 sampled `accepted` applicability cues in the 9,231-call run,
    22 were wrong, and the single most common mechanism was a substring: `AC` read out of
    `ACDP`, out of `urn:iso:std:iso:15118:-20:ACDP`, out of `AC_BPT`. `ACDP` is a DC
    technology, so that particular slip inverts the answer.

    This is a deterministic gate, not a taste judgement: either the value appears as its
    own token in the quote the model itself supplied, or the quote does not state it. The
    gate cannot make a correct cue wrong — a quote that genuinely asserts AC contains the
    token `AC` — and it cannot be argued with, which is the property the prompt rule alone
    turned out not to have.
    """
    if not isinstance(quote, str) or not quote.strip():
        return False
    v = str(value).strip()
    if not v:
        return False
    tokens = {t.upper() for t in _APPLIC_TOKEN_RE.findall(quote)}
    if v.upper() in tokens:
        return True
    low = quote.lower()
    return any(p in low for p in _APPLICABILITY_SYNONYMS.get(v, ()))


def _identifying_surface_key(list_field: str, quote_key: str,
                             contract: Any) -> Optional[str]:
    """The item key that grounds an item whose OPTIONAL quote key is absent, or ``None``.

    MEASURED REASON — this is the largest single content loss in the first live
    Qwen3-Next-80B clean probe.

    `mention_item()` declares `{"required": {"surface": "str"}, "optional": {..., "quote":
    "str", ...}}`. `OPEN_QUOTE_GROUNDED_FIELDS` is derived over every shared open shape
    and therefore adds `("entity_mentions", "quote")` unconditionally. So the contract
    tells the model `quote` is optional, the RESPONSE SHAPE example prints the item as
    `{"surface": "<surface>"}` with no quote at all — and the grounding loop then demanded
    one. Every mention arrived as `{"surface": "ISO 15118-1"}`, was recorded
    `entity_mentions[i].quote -> quote_not_verbatim_in_authoritative_evidence` with
    `value: null`, was stamped `grounding_class: none`, and was withheld as
    `context_only_evidence_never_grounds_a_primary_claim`.

    Measured over the 42-call probe: `entity_mentions` published **0** items. 64 from one
    `definition_semantics` call, 6 from a `table_semantics` call, 3 from another
    `definition_semantics` call and more besides — all destroyed, all correctly extracted.
    Package G's canonicalisation input was empty for the whole probe.

    THIS DOES NOT WEAKEN GROUNDING. An item taking this path must still prove itself
    against the SAME groundable text; it proves it with the surface it is claiming rather
    than with a quote it was never asked for, and `verify_token` is the whole-token check,
    not a substring. An item with no verifiable quote AND no verifiable surface is still
    ungrounded and still withheld. The fallback applies ONLY where the contract itself
    declares the quote key optional: `condition_item`, `assertion_item`,
    `applicability_item`, `relation_proposal_item` and `hierarchy_candidate_item` all
    declare `quote` REQUIRED, so none of them reaches this path and none of them is
    relaxed by it.
    """
    sub = (getattr(contract, "item_schemas", {}) or {}).get(list_field)
    if not isinstance(sub, dict):
        return None
    if quote_key in (sub.get("required") or {}):
        return None                       # the contract demands a quote: no substitute
    if quote_key not in (sub.get("optional") or {}):
        return None                       # not this item's key at all
    required = sub.get("required") or {}
    # The first REQUIRED string key, in declaration order — for every shared shape that
    # reaches here that is the surface the item is about. Derived, so a new optional-quote
    # shape cannot be left ungroundable by omission.
    for key, tname in required.items():
        if tname == "str":
            return key
    return None


def _item_grounding_class(item: Any, list_field: str, quote_key: str,
                          contract: Any, zones: Any) -> str:
    """Which zone grounds this item — by quote, or by surface when the quote is optional.

    Must agree with the withholding loop in `validate_output`; a class computed one way
    and a rejection computed another is how an item ends up published with
    `grounding_class: none` or withheld while reading as primary.
    """
    if not isinstance(item, dict):
        return grounding_class_of(None, zones)
    quote = item.get(quote_key)
    if quote:
        return grounding_class_of(quote, zones)
    skey = _identifying_surface_key(list_field, quote_key, contract)
    if skey is None:
        return grounding_class_of(None, zones)
    surface = item.get(skey)
    if not surface:
        return grounding_class_of(None, zones)
    # Whole-token, in zone-authority order, mirroring `grounding_class_of`.
    if verify_token(str(surface), getattr(zones, "primary_text", "") or ""):
        return GROUNDING_PRIMARY
    linked = getattr(zones, "linked_text", "") or ""
    if linked and verify_token(str(surface), linked):
        ids = list(getattr(zones, "linked_ids", []) or [])
        return f"{GROUNDING_LINKED}:{ids[0]}" if ids else GROUNDING_LINKED
    context = getattr(zones, "context_text", "") or ""
    if context and verify_token(str(surface), context):
        return GROUNDING_CONTEXT_ONLY
    return GROUNDING_NONE


def validate_output(family: PromptFamilySpec, raw: str | dict[str, Any],
                    packet: EvidencePacket) -> OutputVerdict:
    """Parse, schema-check, then ground one model output against its own packet.

    Order matters: an ungrounded item can only be judged after the shape is known, and a
    schema violation must not be reported as a grounding failure.
    """
    if isinstance(raw, str):
        try:
            obj = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return OutputVerdict("parsing_failure", error="invalid_json")
    else:
        obj = raw

    # Item-level validation. A malformed list item withholds itself, not its siblings —
    # and whatever it withholds is retained with its raw value rather than discarded.
    # `validate()` (raising, all-or-nothing) is unchanged and still used by the contract
    # tests; this is the path the executor takes.
    checked = family.output.validate_items(obj)
    rejected = [r.to_dict() for r in checked.rejections]
    obj = checked.clean
    if checked.envelope_error is not None:
        return OutputVerdict("validation_failure", error=checked.envelope_error,
                             parsed=obj or None, schema_rejected_items=rejected)

    # F5's per-dimension value legality can only be checked knowing the dimension. The
    # generic contract check cannot express it: `value` is validated against the union of
    # every dimension's legal values, so a `directionality` value under `transfer_family`
    # passes there and must be caught here. Per item, not per envelope.
    if family.name == "applicability_cue":
        kept = []
        for i, item in enumerate(obj.get("dimensions") or []):
            dim, vals = item.get("dimension"), item.get("value") or []
            allowed = APPLICABILITY_DIMENSION_VALUES.get(dim, ())
            bad = [v for v in vals if v not in allowed]
            if bad:
                rejected.append({"field": f"dimensions[{i}]", "item_index": i,
                                 "stage": "item_enum",
                                 "reason": f"value(s) {bad} are not legal for dimension "
                                           f"{dim!r}; allowed={list(allowed)}",
                                 "raw_value": item})
                continue
            if not vals:
                rejected.append({"field": f"dimensions[{i}]", "item_index": i,
                                 "stage": "item_shape",
                                 "reason": f"dimension {dim!r} returned with an empty "
                                           f"value — absence is not a value; omit the "
                                           f"dimension instead",
                                 "raw_value": item})
                continue
            substring_only = [v for v in vals
                              if not _value_stated_as_whole_token(v, item.get("quote"))]
            if substring_only:
                rejected.append({
                    "field": f"dimensions[{i}]", "item_index": i,
                    "stage": "applicability_substring_guard",
                    "reason": (
                        f"value(s) {substring_only} do not appear in the quote as a whole "
                        f"token or a declared synonym phrase — the quote supports them "
                        f"only as a fragment of a longer token (e.g. 'AC' inside 'ACDP' or "
                        f"inside a urn), which is not an applicability statement"),
                    "raw_value": item})
                continue
            kept.append(item)
        if obj.get("dimensions") is not None:
            obj = {**obj, "dimensions": kept}

    # The family-specific filters above can empty a field the generic contract accepted,
    # so the "did anything survive" question is answered once, here, after ALL schema-level
    # filtering. An envelope is a failure only when nothing publishable is left in it —
    # and, as in `OutputContract.validate_items`, a DECLARED ABSTENTION is something
    # rather than nothing. Both places have to agree: this one is reached after the
    # per-family filters and the other is not, so a rule stated only once would be
    # applied inconsistently depending on which filter emptied the field.
    survived = any(obj.get(f) not in (None, [], "")
                   for f in family.output.publishable_fields())
    abstained = bool(family.output.required_abstention_categories
                     and obj.get(family.output.abstention_field))
    if not survived and not abstained:
        return OutputVerdict("validation_failure",
                             error="no field of this contract survived validation",
                             parsed=obj or None, schema_rejected_items=rejected)

    g = family.grounding
    # Package E §5.2: ONE resolution of the three zones, shared with the renderer, so the
    # evidence the model is shown and the evidence the validator accepts cannot drift.
    zones = admissible_evidence(packet, family)
    primary = zones.primary_text
    groundable = zones.groundable_text
    neighbour_text = "\n".join(i.text for i in packet.neighbours)
    derived_text = zones.context_text

    ungrounded: list[dict[str, Any]] = []
    neighbour_only: list[dict[str, Any]] = []
    notes: list[str] = []

    # PACKAGE F: resolve, per item, WHICH ZONE each quote actually came from. The
    # quote-grounding loop below already withholds an item whose quote does not verify in
    # the groundable text; this records the positive answer as well, so a published item
    # carries "grounded in PRIMARY" as a fact rather than as the absence of a complaint.
    item_grounding: dict[str, list[str]] = {}
    for list_field, quote_key in g.quote_grounded_item_fields:
        values = obj.get(list_field)
        if not isinstance(values, list) or not values:
            continue
        item_grounding[list_field] = [
            _item_grounding_class(it, list_field, quote_key, family.output, zones)
            for it in values]

    for fname in g.token_grounded_fields:
        for value in (obj.get(fname) or []) if isinstance(obj.get(fname), list) \
                else ([obj[fname]] if obj.get(fname) else []):
            if str(value) in GROUNDED_ABSTENTION_VALUES:
                # `not_stated` is a declaration that the source does NOT name one. It can
                # never be a token in the body, so token-grounding it turns the correct
                # answer into a grounding failure — which is exactly what the D4 fix did
                # on its first pass: `actor: not_stated` was counted as a hallucination.
                continue
            if verify_token(str(value), groundable):
                continue
            entry = {"field": fname, "value": value}
            if neighbour_text and verify_token(str(value), neighbour_text):
                entry["reason"] = "grounded_only_in_bounded_neighbouring_context"
                neighbour_only.append(entry)
            elif derived_text and verify_token(str(value), derived_text):
                entry["reason"] = "grounded_only_in_derived_context_which_cannot_ground"
                ungrounded.append(entry)
            else:
                entry["reason"] = "token_not_present_in_authoritative_evidence"
                ungrounded.append(entry)

    for list_field, quote_key in g.quote_grounded_item_fields:
        for i, item in enumerate(obj.get(list_field) or []):
            if not isinstance(item, dict):
                continue
            quote = item.get(quote_key)
            # AN ITEM WHOSE QUOTE KEY IS OPTIONAL AND ABSENT IS GROUNDED BY ITS SURFACE.
            # See `_identifying_surface_key`. Without this the item falls straight through
            # to the `else` below and is recorded ungrounded with `value: null`.
            if not quote:
                skey = _identifying_surface_key(list_field, quote_key, family.output)
                if skey is not None:
                    surface = item.get(skey)
                    if surface and verify_token(str(surface), groundable):
                        continue
                    entry = {"field": f"{list_field}[{i}].{skey}", "value": surface,
                             "grounded_by": "surface_token"}
                    if surface and neighbour_text and verify_token(str(surface),
                                                                   neighbour_text):
                        entry["reason"] = "grounded_only_in_bounded_neighbouring_context"
                        neighbour_only.append(entry)
                    elif surface and derived_text and verify_token(str(surface),
                                                                   derived_text):
                        entry["reason"] = \
                            "grounded_only_in_derived_context_which_cannot_ground"
                        ungrounded.append(entry)
                    else:
                        entry["reason"] = (
                            "surface_not_present_in_authoritative_evidence"
                            if surface else
                            f"item declares neither {quote_key!r} nor {skey!r}")
                        ungrounded.append(entry)
                    continue
            if quote and verify_quote(str(quote), groundable):
                # a guard whose "quote" is only a requirement id is not a quote
                if (family.name == "transition_semantics"
                        and re.fullmatch(r"\s*V2G20-\d+\s*", str(quote))):
                    ungrounded.append({"field": f"{list_field}[{i}].{quote_key}",
                                       "value": quote,
                                       "reason": "quote_is_a_bare_requirement_id"})
                continue
            entry = {"field": f"{list_field}[{i}].{quote_key}", "value": quote}
            if quote and neighbour_text and verify_quote(str(quote), neighbour_text):
                entry["reason"] = "grounded_only_in_bounded_neighbouring_context"
                neighbour_only.append(entry)
            elif quote and derived_text and verify_quote(str(quote), derived_text):
                entry["reason"] = "grounded_only_in_derived_context_which_cannot_ground"
                ungrounded.append(entry)
            else:
                entry["reason"] = "quote_not_verbatim_in_authoritative_evidence"
                ungrounded.append(entry)

    if family.name == "relation_generate":
        legal = {str(c.get("id")) for c in packet.candidates}
        src = packet.metadata.get("src_node_id")
        for i, e in enumerate(obj.get("edges") or []):
            if e.get("dst") not in legal:
                ungrounded.append({"field": f"edges[{i}].dst", "value": e.get("dst"),
                                   "reason": "dst_is_not_in_the_candidate_list"})
            if src is not None and e.get("src") != src:
                ungrounded.append({"field": f"edges[{i}].src", "value": e.get("src"),
                                   "reason": "src_is_supplied_by_the_caller_and_was_changed"})
    if family.name == "stage_narrative":
        allowed_ids = set()
        # The allowed set must be EVERY id the supplied record contains. It used to list
        # only eight keys, so a narrative that correctly named the stage's own
        # `state_id` — a fact printed in the record it was told to write from — was
        # rejected as ungrounded. That produced 21 grounding failures across 17 of 22
        # stage packets: a validator defect reported as a model hallucination, which is
        # the most expensive kind of wrong number in an experiment like this.
        #
        # Widening the key list fixed the symptom, not the class. The list was still
        # hand-maintained, so `evidence[].section_id` — printed in the record, cited
        # correctly by the model — was still rejected, on 3 of 5 stage packets. An
        # allow-list that has to be kept in step with a record schema by hand will drift
        # again every time the schema grows.
        #
        # It is now derived STRUCTURALLY: walk the metadata and the primary record to
        # whatever depth they go, and admit every string that is id-SHAPED. Prose cannot
        # sneak in, because an id must carry a known namespace prefix or match a
        # requirement id. The key list below is kept as well, because it also admits
        # non-prefixed values (`mode`, `state_label`, actor names).
        _walk_ids(packet.metadata, allowed_ids)
        if packet.primary and isinstance(getattr(packet.primary[0], "record", None), dict):
            _walk_ids(packet.primary[0].record, allowed_ids)
        for key in ("message_ids", "governing_requirement_ids", "timer_ids",
                    "response_code_ids", "entry_transition_ids", "exit_transition_ids",
                    "predecessor_stage_ids", "successor_stage_ids",
                    "self_loop_transition_ids", "branch_transition_ids", "actor_roles",
                    # process shape
                    "stage_ids", "sequence_order", "actors", "shared_labels"):
            allowed_ids.update(str(x) for x in (packet.metadata.get(key) or []))
        # the grouped field inventory is still supplied in full, so every field id in it
        # is legitimately referenceable; grouping must not narrow id closure
        for group in (packet.metadata.get("fields_by_owning_message") or []):
            allowed_ids.add(str(group.get("owning_message")))
            allowed_ids.update(str(x) for x in (group.get("field_ids") or []))
        for key in ("stage_id", "route_id", "entry_stage", "exit_stage", "state_id",
                    "fsm_id", "mode", "state_label", "title"):
            if packet.metadata.get(key):
                allowed_ids.add(str(packet.metadata[key]))
        # ids that live inside the primary record but not in the metadata mirror
        record = packet.primary[0].record if packet.primary else None
        if isinstance(record, dict):
            for key in ("state_id", "fsm_id", "stage_id", "route_id"):
                if record.get(key):
                    allowed_ids.add(str(record[key]))
            for pf in (record.get("parallel_features") or []):
                if isinstance(pf, dict) and pf.get("feature_id"):
                    allowed_ids.add(str(pf["feature_id"]))
            for group in (record.get("fields_by_owning_message") or []):
                allowed_ids.add(str(group.get("owning_message")))
                allowed_ids.update(str(x) for x in (group.get("field_ids") or []))
        for i, x in enumerate(obj.get("referenced_ids") or []):
            if str(x) not in allowed_ids:
                ungrounded.append({"field": f"referenced_ids[{i}]", "value": x,
                                   "reason": "id_absent_from_the_supplied_stage_record"})

    if neighbour_only:
        notes.append("items grounded ONLY in the bounded neighbouring context are kept in "
                     "a separate list and quarantined: a mention the unit's own body does "
                     "not contain is the neighbour's, not this unit's. The distinct reason "
                     "is preserved so the two failure modes stay separable.")

    # How much of the contract survived BOTH item validation and grounding. A field named
    # by a violation is withheld; the rest publish. Counting this here is what lets the
    # disposition be a function of accepted-vs-rejected items instead of a boolean on
    # "did anything go wrong".
    withheld = {_violated_field(v) for v in (ungrounded + neighbour_only)}
    withheld |= {_violated_field(r) for r in rejected}
    surviving = [f for f in family.output.publishable_fields()
                 if obj.get(f) not in (None, [], "") and f not in withheld]
    # WHICH of the survivors are REQUIRED decides whether the call is a rejection.
    #
    # MEASURED REASON. In the 9,231-call run, 1,622 calls ended `semantic_rejection` or
    # `grounding_failure`, and 1,130 of them (69.7%) had violations ONLY in fields this
    # family marks OPTIONAL — overwhelmingly `entity_mentions` and `relation_proposals`.
    # `note_semantics` lost 434 calls that way, `requirement_assertions` 455. Their
    # required content was valid and was discarded with the bad optional item.
    #
    # The per-item machinery to keep it already existed and was correct; what was missing
    # was this distinction. "A violation occurred" was being read as "no required claim
    # survives", and those are different sentences.
    surviving_required = [f for f in surviving if f in family.output.required]

    if family.name == "relation_verify":
        status = obj.get("support_status")
        if ungrounded or neighbour_only:
            return OutputVerdict("quarantine", parsed=obj, error="ungrounded_items",
                                 ungrounded=ungrounded,
                                 grounded_in_neighbour_only=neighbour_only,
                                 schema_rejected_items=rejected, notes=notes, item_grounding=item_grounding)
        if status in ("explicit", "implicit"):
            return OutputVerdict("accepted", parsed=obj, notes=notes,
                                 schema_rejected_items=rejected,
                                 surviving_fields=len(surviving),
                                 surviving_required_fields=len(surviving_required),
                                 surviving_required_names=list(surviving_required),
                         item_grounding=item_grounding)
        if status in ("insufficient", "contradicted"):
            return OutputVerdict("semantic_rejection", parsed=obj, error=status,
                                 schema_rejected_items=rejected, notes=notes, item_grounding=item_grounding)
        return OutputVerdict("quarantine", parsed=obj, error="ambiguous",
                             schema_rejected_items=rejected, notes=notes, item_grounding=item_grounding)

    if (ungrounded or neighbour_only) and not surviving:
        # Nothing came through. Only now is the whole response a quarantine.
        return OutputVerdict("quarantine", parsed=obj,
                             error=("ungrounded_items" if ungrounded
                                    else "grounded_only_in_neighbouring_context"),
                             ungrounded=ungrounded,
                             grounded_in_neighbour_only=neighbour_only,
                             schema_rejected_items=rejected, notes=notes,
                             item_grounding=item_grounding)

    af = family.output.abstention_field
    list_required = [k for k, t in family.output.required.items() if t == "list"]
    all_lists_empty = bool(list_required) and all(not obj.get(k) for k in list_required)
    # AN EMPTY RESULT CAN BE THE CORRECT RESULT, AND FOR SOME FAMILIES IT USUALLY IS.
    #
    # MEASURED REASON. 191 `relation_generate` calls returned a byte-identical
    # `{"edges": [], "abstentions": [10 relation types]}` and every one was scored
    # `unexpected_abstention` — the family's second-largest outcome. Nothing was lost:
    # those are true empties. But 7 of the 10 abstained relation types were UNEMITTABLE BY
    # CONSTRUCTION for a requirement source (SENT_BY / RECEIVED_BY / TRIGGERED_BY /
    # GUARDED_BY are endpoint-illegal there, and USES_TIMER / DEPENDS_ON / CONFLICTS_WITH
    # had zero candidates in all 191 packets), so the model was marked down for declining
    # to answer questions the packet made unanswerable — while the family's own
    # instruction says in as many words that emitting nothing is a valid answer.
    #
    # `abstention_is_expected_by_default` on the family carries that judgement, and the
    # disposition follows it. A family that declares an empty answer normal gets
    # `expected_abstention`; one that does not still gets `unexpected_abstention`. What
    # changes is that the declaration is now honoured for a family whose required field is
    # a list of proposals rather than a list of extractions.
    if obj.get(af) and all_lists_empty:
        return OutputVerdict("abstention", parsed=obj, notes=notes,
                             ungrounded=ungrounded,
                             grounded_in_neighbour_only=neighbour_only,
                             schema_rejected_items=rejected,
                             surviving_fields=len(surviving),
                                 surviving_required_fields=len(surviving_required),
                                 surviving_required_names=list(surviving_required),
                         item_grounding=item_grounding)
    return OutputVerdict("accepted", parsed=obj, notes=notes,
                         ungrounded=ungrounded,
                         grounded_in_neighbour_only=neighbour_only,
                         schema_rejected_items=rejected,
                         surviving_fields=len(surviving),
                                 surviving_required_fields=len(surviving_required),
                                 surviving_required_names=list(surviving_required),
                         item_grounding=item_grounding)


def _violated_field(entry: dict[str, Any]) -> str:
    """`guards[0].quote` -> `guards`. The top-level field a violation path names."""
    m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)", str((entry or {}).get("field") or ""))
    return m.group(1) if m else ""
