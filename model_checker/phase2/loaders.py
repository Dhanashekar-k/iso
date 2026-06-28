"""Evidence loading utilities for Goal 2 Phase 2 formal fact extraction.

This loader is designed for the Shared Phase 1 outputs produced by your
Phase1SharedBuilder.

Expected Phase 1 files:
- text_units.jsonl
- tables.jsonl
- figures.jsonl
- blocks.jsonl        optional fallback
- knowledge_base.json optional fallback/debug

Important:
- Figures/images are treated as the same kind: "figure".
- Figure evidence uses VLM-generated textual descriptions, not raw images.
- Tables are processed one-by-one.
- Text units are grouped later by build_tasks().
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional


REQ_RE = re.compile(r"\bV2G20-\d{3,5}\b")


# ---------------------------------------------------------------------------
# Basic IO
# ---------------------------------------------------------------------------


def read_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    if not path.exists():
        return rows

    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue

    return rows


def read_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def write_jsonl(path: Path, rows: Iterable[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Evidence model
# ---------------------------------------------------------------------------


@dataclass
class EvidenceItem:
    evidence_id: str
    kind: str
    text: str
    title: Optional[str] = None
    caption: Optional[str] = None
    section_id: Optional[str] = None
    page_indices: List[int] = field(default_factory=list)
    source_ids: List[str] = field(default_factory=list)
    requirement_ids: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def norm_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def extract_requirement_ids(text: str) -> List[str]:
    return sorted(set(REQ_RE.findall(text or "")))


def _as_page_indices(value: Any) -> List[int]:
    if value is None:
        return []
    if isinstance(value, list):
        out: List[int] = []
        for item in value:
            try:
                out.append(int(item))
            except Exception:
                pass
        return sorted(set(out))
    try:
        return [int(value)]
    except Exception:
        return []


def _as_string_list(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(x) for x in value if x is not None]
    return [str(value)]


# ---------------------------------------------------------------------------
# Text evidence
# ---------------------------------------------------------------------------


def _text_unit_to_evidence(row: Dict[str, Any]) -> Optional[EvidenceItem]:
    text = norm_text(row.get("text"))
    if not text:
        return None

    text_unit_id = str(row.get("text_unit_id") or row.get("id") or "")
    if not text_unit_id:
        text_unit_id = f"text-unit:auto:{abs(hash(text))}"

    reqs = _as_string_list(row.get("requirement_refs") or row.get("requirement_ids"))
    reqs = sorted(set(reqs + extract_requirement_ids(text)))

    return EvidenceItem(
        evidence_id=f"evidence:text:{text_unit_id}",
        kind="text",
        text=text,
        title=None,
        caption=None,
        section_id=row.get("section_id"),
        page_indices=_as_page_indices(row.get("page_indices")),
        source_ids=_as_string_list(row.get("block_ids")),
        requirement_ids=reqs,
        metadata={
            "source_file": "text_units.jsonl",
            "text_unit_id": text_unit_id,
            "start_page_index": row.get("start_page_index"),
            "end_page_index": row.get("end_page_index"),
            "artifact_labels": row.get("artifact_labels", []),
        },
    )


# ---------------------------------------------------------------------------
# Table evidence
# ---------------------------------------------------------------------------


def _format_table_rows(header: List[Any], rows: List[Dict[str, Any]], max_rows: int = 80) -> str:
    """Create a compact markdown-like table text from Phase 1 table rows."""
    header_cells = [norm_text(x) for x in (header or []) if norm_text(x)]

    lines: List[str] = []

    if header_cells:
        lines.append("Header: " + " | ".join(header_cells))

    for idx, row in enumerate(rows or []):
        if idx >= max_rows:
            lines.append(f"... truncated after {max_rows} rows ...")
            break

        cells = row.get("cells", row if isinstance(row, list) else [])
        if not isinstance(cells, list):
            cells = [cells]

        cell_text = " | ".join(norm_text(c) for c in cells if norm_text(c))
        if cell_text:
            lines.append(f"Row {idx + 1}: {cell_text}")

    return "\n".join(lines).strip()


def _table_to_evidence(row: Dict[str, Any]) -> Optional[EvidenceItem]:
    table_id = str(row.get("table_id") or "")
    if not table_id:
        table_id = f"table:auto:{abs(hash(json.dumps(row, sort_keys=True, ensure_ascii=False)))}"

    caption = norm_text(row.get("caption"))
    header = row.get("header") or []
    rows = row.get("rows") or []
    raw_html_parts = row.get("raw_html_parts") or []

    table_text = _format_table_rows(header, rows)

    parts: List[str] = [
        f"Table ID: {table_id}",
    ]

    if caption:
        parts.append(f"Caption: {caption}")

    if row.get("section_id"):
        parts.append(f"Section ID: {row.get('section_id')}")

    if row.get("page_indices"):
        parts.append(f"Pages: {row.get('page_indices')}")

    if table_text:
        parts.append("Table Content:")
        parts.append(table_text)
    elif raw_html_parts:
        parts.append("Raw Table HTML/Text:")
        parts.append("\n\n".join(norm_text(x) for x in raw_html_parts if norm_text(x)))

    content = "\n".join(parts).strip()
    if not content:
        return None

    reqs = extract_requirement_ids(content)

    return EvidenceItem(
        evidence_id=f"evidence:table:{table_id}",
        kind="table",
        text=content,
        title=caption or table_id,
        caption=caption,
        section_id=row.get("section_id"),
        page_indices=_as_page_indices(row.get("page_indices")),
        source_ids=_as_string_list(row.get("source_block_ids")),
        requirement_ids=reqs,
        metadata={
            "source_file": "tables.jsonl",
            "table_id": table_id,
            "caption_block_id": row.get("caption_block_id"),
            "header": header,
            "row_count": len(rows) if isinstance(rows, list) else None,
            "has_raw_html_parts": bool(raw_html_parts),
        },
    )


# ---------------------------------------------------------------------------
# Figure/image evidence
# ---------------------------------------------------------------------------


def _figure_to_evidence(row: Dict[str, Any]) -> Optional[EvidenceItem]:
    figure_id = str(row.get("figure_id") or "")
    if not figure_id:
        figure_id = f"figure:auto:{abs(hash(json.dumps(row, sort_keys=True, ensure_ascii=False)))}"

    caption = norm_text(row.get("caption"))
    clause_context = norm_text(row.get("clause_context"))
    summary_short = norm_text(row.get("summary_short"))
    detailed_description = norm_text(row.get("detailed_description"))

    parts: List[str] = [
        f"Figure ID: {figure_id}",
    ]

    if caption:
        parts.append(f"Caption: {caption}")

    if row.get("caption_number"):
        parts.append(f"Caption Number: {row.get('caption_number')}")

    if clause_context:
        parts.append(f"Clause Context: {clause_context}")

    if row.get("section_id"):
        parts.append(f"Section ID: {row.get('section_id')}")

    if row.get("page_indices"):
        parts.append(f"Pages: {row.get('page_indices')}")

    if row.get("from_image_description") is not None:
        parts.append(f"From Image Description: {bool(row.get('from_image_description'))}")

    if summary_short:
        parts.append("Summary:")
        parts.append(summary_short)

    if detailed_description:
        parts.append("Detailed Description:")
        parts.append(detailed_description)

    content = "\n".join(parts).strip()

    # Some supplemental figures may have only an image path and no useful description.
    # Those are not useful for Phase 2 formal extraction.
    if not caption and not summary_short and not detailed_description:
        return None

    reqs = extract_requirement_ids(content)

    return EvidenceItem(
        evidence_id=f"evidence:figure:{figure_id}",
        kind="figure",
        text=content,
        title=caption or figure_id,
        caption=caption,
        section_id=row.get("section_id"),
        page_indices=_as_page_indices(row.get("page_indices")),
        source_ids=_as_string_list(row.get("source_block_ids")),
        requirement_ids=reqs,
        metadata={
            "source_file": "figures.jsonl",
            "figure_id": figure_id,
            "caption_number": row.get("caption_number"),
            "image_path": row.get("image_path"),
            "caption_block_id": row.get("caption_block_id"),
            "image_block_id": row.get("image_block_id"),
            "from_image_description": row.get("from_image_description"),
            "start_page_index": row.get("start_page_index"),
            "end_page_index": row.get("end_page_index"),
        },
    )


# ---------------------------------------------------------------------------
# Optional block fallback
# ---------------------------------------------------------------------------


def _block_to_evidence(row: Dict[str, Any]) -> Optional[EvidenceItem]:
    label = str(row.get("block_label") or "").lower()
    if label not in {"text", "image_description", "figure_title", "table_title", "paragraph_title", "list"}:
        return None

    text = norm_text(row.get("text"))
    if not text:
        return None

    block_id = str(row.get("block_id") or "")
    if not block_id:
        block_id = f"block:auto:{abs(hash(text))}"

    if label == "image_description":
        kind = "figure"
    elif label == "table_title":
        kind = "text"
    elif label == "figure_title":
        kind = "text"
    else:
        kind = "text"

    reqs = _as_string_list(row.get("requirement_refs"))
    reqs = sorted(set(reqs + extract_requirement_ids(text)))

    return EvidenceItem(
        evidence_id=f"evidence:{kind}:{block_id}",
        kind=kind,
        text=text,
        title=None,
        caption=None,
        section_id=row.get("section_id"),
        page_indices=_as_page_indices(row.get("page_index")),
        source_ids=[block_id],
        requirement_ids=reqs,
        metadata={
            "source_file": "blocks.jsonl",
            "block_id": block_id,
            "block_label": row.get("block_label"),
            "original_block_label": row.get("original_block_label"),
        },
    )


# ---------------------------------------------------------------------------
# Phase 1 evidence loading
# ---------------------------------------------------------------------------


def load_phase1_evidence(
    phase1_root: Path,
    evidence_jsonl: Optional[Path] = None,
) -> List[EvidenceItem]:
    """Load evidence from Shared Phase 1 outputs.

    Priority:
    1. If --evidence-jsonl is provided, load that file as generic evidence.
    2. Otherwise load canonical Phase 1 files:
       - text_units.jsonl
       - tables.jsonl
       - figures.jsonl
    3. If none exist, fallback to blocks.jsonl.
    """
    phase1_root = Path(phase1_root)

    if evidence_jsonl is not None:
        return load_explicit_evidence_jsonl(evidence_jsonl)

    evidence: List[EvidenceItem] = []

    text_units_path = phase1_root / "text_units.jsonl"
    tables_path = phase1_root / "tables.jsonl"
    figures_path = phase1_root / "figures.jsonl"
    blocks_path = phase1_root / "blocks.jsonl"

    text_rows = read_jsonl(text_units_path)
    table_rows = read_jsonl(tables_path)
    figure_rows = read_jsonl(figures_path)

    for row in text_rows:
        item = _text_unit_to_evidence(row)
        if item is not None:
            evidence.append(item)

    for row in table_rows:
        item = _table_to_evidence(row)
        if item is not None:
            evidence.append(item)

    for row in figure_rows:
        item = _figure_to_evidence(row)
        if item is not None:
            evidence.append(item)

    # Fallback only if canonical artifacts were not found/loaded.
    if not evidence and blocks_path.exists():
        for row in read_jsonl(blocks_path):
            item = _block_to_evidence(row)
            if item is not None:
                evidence.append(item)

    # Stable order: text first, then tables, then figures.
    kind_order = {"text": 0, "table": 1, "figure": 2}
    evidence.sort(
        key=lambda ev: (
            kind_order.get(ev.kind, 9),
            ev.page_indices[0] if ev.page_indices else 10**9,
            ev.evidence_id,
        )
    )

    return evidence


def load_explicit_evidence_jsonl(path: Path) -> List[EvidenceItem]:
    rows = read_jsonl(path)
    evidence: List[EvidenceItem] = []

    for idx, row in enumerate(rows):
        kind = infer_evidence_kind(row)

        if kind == "table":
            item = _table_to_evidence(row)
        elif kind == "figure":
            item = _figure_to_evidence(row)
        else:
            item = explicit_row_to_text_evidence(row, idx)

        if item is not None:
            evidence.append(item)

    return evidence


def infer_evidence_kind(row: Dict[str, Any]) -> str:
    raw = " ".join(
        str(row.get(k, ""))
        for k in ["kind", "type", "block_type", "block_label", "evidence_type", "modality"]
    ).lower()

    if (
        "table" in raw
        or row.get("table_id")
        or row.get("header") is not None
        or row.get("rows") is not None
        or row.get("raw_html_parts") is not None
    ):
        return "table"

    if (
        "figure" in raw
        or "image" in raw
        or row.get("figure_id")
        or row.get("image_path")
        or row.get("from_image_description") is True
        or row.get("summary_short")
        or row.get("detailed_description")
    ):
        return "figure"

    return "text"


def explicit_row_to_text_evidence(row: Dict[str, Any], idx: int) -> Optional[EvidenceItem]:
    text = norm_text(
        row.get("text")
        or row.get("content")
        or row.get("section_text")
        or row.get("detailed_description")
        or ""
    )
    if not text:
        return None

    evidence_id = str(
        row.get("evidence_id")
        or row.get("text_unit_id")
        or row.get("block_id")
        or f"explicit:{idx:06d}"
    )

    reqs = _as_string_list(row.get("requirement_refs") or row.get("requirement_ids"))
    reqs = sorted(set(reqs + extract_requirement_ids(text)))

    return EvidenceItem(
        evidence_id=f"evidence:text:{evidence_id}",
        kind="text",
        text=text,
        title=row.get("title"),
        caption=row.get("caption"),
        section_id=row.get("section_id"),
        page_indices=_as_page_indices(row.get("page_indices") or row.get("page_index")),
        source_ids=_as_string_list(row.get("source_block_ids") or row.get("block_ids")),
        requirement_ids=reqs,
        metadata={
            "source_file": str(row.get("source_file") or "explicit_evidence_jsonl"),
            "raw_id": evidence_id,
        },
    )


# ---------------------------------------------------------------------------
# Task construction
# ---------------------------------------------------------------------------


def build_tasks(
    evidence: List[EvidenceItem],
    *,
    text_batch_size: int = 4,
    max_task_chars: int = 24000,
    max_chars_per_item: int = 9000,
) -> List[Dict[str, Any]]:
    """Build independent LLM tasks.

    Strategy:
    - Text: grouped into batches of text_batch_size, respecting max_task_chars.
    - Tables: one table per task.
    - Figures/images: one figure per task.
    """
    tasks: List[Dict[str, Any]] = []

    text_buffer: List[EvidenceItem] = []
    text_buffer_chars = 0
    text_task_count = 0
    table_task_count = 0
    figure_task_count = 0
    other_task_count = 0

    def flush_text_buffer() -> None:
        nonlocal text_buffer, text_buffer_chars, text_task_count
        if not text_buffer:
            return
        text_task_count += 1
        tasks.append(
            {
                "task_id": f"text-batch:{text_task_count:06d}",
                "task_kind": "text_batch",
                "items": list(text_buffer),
            }
        )
        text_buffer = []
        text_buffer_chars = 0

    for ev in evidence:
        kind = ev.kind.lower()

        if kind == "table":
            flush_text_buffer()
            table_task_count += 1
            tasks.append(
                {
                    "task_id": f"table:{table_task_count:06d}",
                    "task_kind": "table",
                    "items": [ev],
                }
            )
            continue

        if kind in {"figure", "image"}:
            flush_text_buffer()
            figure_task_count += 1
            tasks.append(
                {
                    "task_id": f"figure:{figure_task_count:06d}",
                    "task_kind": "figure",
                    "items": [ev],
                }
            )
            continue

        if kind != "text":
            flush_text_buffer()
            other_task_count += 1
            tasks.append(
                {
                    "task_id": f"other:{other_task_count:06d}",
                    "task_kind": kind or "other",
                    "items": [ev],
                }
            )
            continue

        item_chars = min(len(ev.text or ""), max_chars_per_item)

        should_flush = False
        if len(text_buffer) >= text_batch_size:
            should_flush = True
        if text_buffer and (text_buffer_chars + item_chars > max_task_chars):
            should_flush = True

        if should_flush:
            flush_text_buffer()

        text_buffer.append(ev)
        text_buffer_chars += item_chars

    flush_text_buffer()

    return tasks


# ---------------------------------------------------------------------------
# Prompt payload formatting
# ---------------------------------------------------------------------------


def make_evidence_payload(
    items: List[EvidenceItem],
    *,
    max_chars_per_item: int = 9000,
) -> List[Dict[str, Any]]:
    payload: List[Dict[str, Any]] = []

    for ev in items:
        text = ev.text or ""
        if max_chars_per_item > 0 and len(text) > max_chars_per_item:
            text = text[:max_chars_per_item] + "\n...[TRUNCATED]"

        payload.append(
            {
                "evidence_id": ev.evidence_id,
                "kind": ev.kind,
                "title": ev.title,
                "caption": ev.caption,
                "section_id": ev.section_id,
                "page_indices": ev.page_indices,
                "source_ids": ev.source_ids,
                "requirement_ids": ev.requirement_ids,
                "metadata": ev.metadata,
                "text": text,
            }
        )

    return payload