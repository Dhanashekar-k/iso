"""Phase 1 structural build for the NEW single stitched markdown format.

This is the markdown-native front end that replaces the old per-page
(JSON + bbox) loader in ``pipeline.py``. It consumes ONE cleaned ``.md`` file
(header/footer/page-numbers/TOC already stripped, images already replaced by
``<figure>`` textual descriptions) and emits the same canonical Phase 1
artifacts that Phases 2-4 consume.

Reused, proven helpers are imported from ``pipeline.py`` (regex extraction,
HTML table parsing, JSONL writer); the knowledge-base derivation is reused from
``kb_writer.py``. Everything page/bbox specific is dropped: ordering is line
order in the file, and there is a single synthetic page for schema parity.

Run:
    python -m phase_1.md_pipeline --input stitched_iso20_spec.md --output-root phase1_output
"""

from __future__ import annotations

import argparse
import html
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional, Sequence

from .kb_writer import KnowledgeBaseWriter

# ---------------------------------------------------------------------------
# Self-contained helpers (regex extraction + HTML-table parsing + JSONL writer).
# Copied from the retired per-page pipeline so this module has no dependency on
# the old format code.
# ---------------------------------------------------------------------------

WHITESPACE_RE = re.compile(r"\s+")
GENERIC_REQUIREMENT_RE = re.compile(r"\bV2G20-(\d{3,5})\b")
PARTIAL_REQ_RES = [
    re.compile(r"\bG20-(\d{3,5})\]"),
    re.compile(r"\b20-(\d{3,5})\]"),
    re.compile(r"\b0-(\d{3,5})\]"),
    re.compile(r"(?<![\d-])(\d{4,5})\]"),
]
FIGURE_CAPTION_RE = re.compile(r"^(figure|fig\.?|image)\s+([\dA-Z][\dA-Z.]*)\s*[—–\-:]\s*(.+)$", re.IGNORECASE)
TABLE_CAPTION_RE = re.compile(r"^table\s+([\dA-Z][\dA-Z.]*)\s*[—–\-:]\s*(.+)$", re.IGNORECASE)
FIGURE_REF_RE = re.compile(r"\b(?:figure|fig\.?|image)\s+([A-Z]?\d+(?:\.\d+)*)\b", re.IGNORECASE)
TABLE_REF_RE = re.compile(r"\btable\s+([A-Z]?\d+(?:\.\d+)*)\b", re.IGNORECASE)
CLAUSE_REF_RE = re.compile(r"\b(?:clause|subclause|section)\s+(\d+(?:\.\d+)*)\b", re.IGNORECASE)
ANNEX_REF_RE = re.compile(r"\b(?:annex)\s+([A-Z])\b", re.IGNORECASE)
SEPARATOR_RE = re.compile(r"^\s*[-:]+\s*$")
TR_RE = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.IGNORECASE | re.DOTALL)
CELL_RE = re.compile(r"<(td|th)\b([^>]*)>(.*?)</\1>", re.IGNORECASE | re.DOTALL)
ATTR_RE = re.compile(r"(colspan|rowspan)\s*=\s*[\"\']?(\d+)", re.IGNORECASE)


def norm_text(text: Any) -> str:
    return WHITESPACE_RE.sub(" ", str(text or "")).strip()


def clause_level(clause_id: str) -> int:
    return len(clause_id.split(".")) if clause_id else 0


def parent_clause_id(clause_id: str) -> Optional[str]:
    if not clause_id or "." not in clause_id:
        return None
    return clause_id.rsplit(".", 1)[0]


def slugify(text: str) -> str:
    value = norm_text(text).lower()
    value = re.sub(r"[^a-z0-9._:-]+", "-", value)
    value = re.sub(r"-+", "-", value).strip("-")
    return value or "unknown"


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
    return list(dict.fromkeys(CLAUSE_REF_RE.findall(text or "")))


def extract_annex_refs(text: str) -> list[str]:
    return list(dict.fromkeys(ANNEX_REF_RE.findall(text or "")))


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


def parse_markdown_table(content: str) -> tuple[list[str], list[dict[str, Any]]]:
    stripped = content.strip()
    if not stripped or "<table" not in stripped.lower():
        return [], []
    raw_rows = _parse_html_rows(stripped)
    if not raw_rows:
        return [], []
    expanded_rows, header_flags = _expand_html_rows(raw_rows)
    split_idx = 0
    for i, is_header in enumerate(header_flags):
        if is_header:
            split_idx = i + 1
        else:
            break
    header_rows = expanded_rows[:split_idx] if split_idx else expanded_rows[:1]
    data_rows = expanded_rows[split_idx:] if split_idx else expanded_rows[1:]
    header = _combine_header_rows(header_rows)
    rows = [{"cells": row} for row in data_rows if any(cell.strip() for cell in row)]
    return header, rows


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
# A heading is detected by the CLAUSE-ID + TITLE pattern, NOT by '#' markers,
# because some real headings lost their '#' and some page numbers gained one.
# '#' is only stripped/ignored. Rules enforced (see phase1_new_format.md):
#   * single-line only (multi-line paragraphs are never headings)
#   * begins with a clause id  (\d+(.\d+)*  |  [A-Z](.\d+)+  |  Annex [A-Z])
#   * heading text is < 10 words OR a single line  (user constraint)
#   * not a pure number with no title  -> page-number artifact
#   * contains no '.....' dotted leader -> table-of-contents entry
#   * does not end in '.'  -> ordinary body sentence that happens to start
#                              with a clause number

# Document-specific: ISO 15118-20 has top-level clauses 1..8 (plus Annex A..J).
# Used to reject surviving footers like "44 © ISO 2022 ..." that start with a
# page number. Raise this if applied to a spec with more top-level clauses.
MAX_TOP_LEVEL_CLAUSE = 8

CLAUSE_ID_PART = r"(?:\d+(?:\.\d+)*|[A-Z](?:\.\d+)+|Annex\s+[A-Z])"
HEADING_RE = re.compile(rf"^({CLAUSE_ID_PART})(?:\s+(.*\S))?\s*$")
HASH_PREFIX_RE = re.compile(r"^\s*#{1,6}\s*")
DIV_WRAP_RE = re.compile(r"^<div\b[^>]*>(.*)</div>\s*$", re.IGNORECASE | re.DOTALL)
HTML_TAG_RE = re.compile(r"<[^>]+>")
FIGURE_OPEN_RE = re.compile(r'^<figure\b[^>]*\bid="(.*?)"', re.IGNORECASE | re.DOTALL)
# summary + caption are carried INSIDE the <table ...> opening tag (one entity).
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
    if not t or "\n" in t:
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
    # word-count / single-line rule (< 10 words OR one line). Paragraph headings
    # are always single line, so long real headings still pass; the word cap is
    # the documented guard for the rare multi-clause case.
    if not (len(t.split()) < 10 or "\n" not in t):
        return None
    if not title and PURE_INT_RE.match(clause_id):   # page-number artifact
        return None
    if clause_id.lower().startswith("annex"):
        clause_id = "Annex " + clause_id.split()[-1].upper()
        return clause_id, title
    segments = clause_id.split(".")
    # surviving footer guard: numeric top-level beyond the document's range
    if segments[0].isdigit() and int(segments[0]) > MAX_TOP_LEVEL_CLAUSE:
        return None
    # ISO never numbers a subclause '.0'  -> OCR line-wrap fragment (e.g. "2.0")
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
    label: str            # paragraph_title | text | image_description | table | table_title | figure_title
    text: str
    raw_text: str
    node_id: str = ""
    section_id: Optional[str] = None
    clause_id: Optional[str] = None
    title: Optional[str] = None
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
        blocks.append(b)
        return b

    while i < n:
        raw = lines[i]
        s = raw.strip()
        if not s:
            i += 1
            continue
        low = s.lower()

        # --- figure span -------------------------------------------------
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

        # --- table span --------------------------------------------------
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

        # --- ordinary paragraph -----------------------------------------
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
        # caption divs / lines: "Table N — ..." / "Figure N — ..."
        cap_tbl = parse_caption_number(inner, "table")
        cap_fig = parse_caption_number(inner, "figure")
        if cap_tbl and inner.lower().startswith("table"):
            add("table_title", inner, raw_text, line_no, caption=inner, caption_number=cap_tbl)
            return
        if cap_fig and inner.lower().startswith("figure"):
            add("figure_title", inner, raw_text, line_no, caption=inner, caption_number=cap_fig)
            return
        h = classify_heading(inner)
        if h:
            b = add("paragraph_title", inner, raw_text, line_no)
            b.clause_id, b.title = h
            return
        add("text", inner, raw_text, line_no)
        return

    # multi-line -> body text (strip a leading hash on the first line only)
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
        if sid in by_id:                       # merge repeated clause id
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
                # bare clause id (clause 3 terms): adopt next short line as title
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

class MarkdownPhase1Builder:
    PAGE_INDEX = 1  # single synthetic page for schema parity

    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args

    def run(self) -> dict[str, Any]:
        input_path = Path(self.args.input)
        output_root = Path(self.args.output_root)
        kb_path = Path(self.args.kb_output) if self.args.kb_output else (output_root / "knowledge_base.json")
        output_root.mkdir(parents=True, exist_ok=True)

        md_text = input_path.read_text(encoding="utf-8")
        blocks = tokenize(md_text)
        sections = assign_sections(blocks)
        section_lookup = {s.section_id: s for s in sections}

        # prev/next links in document order
        for i, b in enumerate(blocks):
            b.extras["previous_block_id"] = blocks[i - 1].node_id if i > 0 else None
            b.extras["next_block_id"] = blocks[i + 1].node_id if i + 1 < len(blocks) else None

        # writers
        sections_w = JsonlWriter(output_root / "sections.jsonl")
        pages_w = JsonlWriter(output_root / "pages.jsonl")
        blocks_w = JsonlWriter(output_root / "blocks.jsonl")
        text_units_w = JsonlWriter(output_root / "text_units.jsonl")
        figures_w = JsonlWriter(output_root / "figures.jsonl")
        tables_w = JsonlWriter(output_root / "tables.jsonl")
        edges_w = JsonlWriter(output_root / "edges.jsonl")
        nodes_w = JsonlWriter(output_root / "nodes.jsonl")
        edge_seen: set[str] = set()
        reference_index: list[dict[str, Any]] = []
        artifact_catalog: dict[str, list[str]] = {
            k: [] for k in (
                "section", "page", "block", "text_unit", "requirement",
                "table", "table_row", "figure", "caption", "image_description",
            )
        }
        requirement_ids_seen: set[str] = set()

        def edge(src: str, rel: str, dst: str, **props: Any) -> None:
            key = f"{src}|{rel}|{dst}"
            if key in edge_seen:
                return
            edge_seen.add(key)
            edges_w.write({"source": src, "relation": rel, "target": dst, **props})

        # ---- single page record ----------------------------------------
        page_id = f"page:{self.PAGE_INDEX}"
        page_record = {
            "page_index": self.PAGE_INDEX,
            "page_id": page_id,
            "source_path": str(input_path.resolve()),
            "block_count": len(blocks),
        }
        pages_w.write(page_record, unique_key="page_id")
        nodes_w.write({"node_type": "page", "node_id": page_id, **page_record}, unique_key="node_id")
        artifact_catalog["page"].append(page_id)

        # ---- sections ---------------------------------------------------
        for sec in sections:
            payload = {
                "section_id": sec.section_id,
                "clause_id": sec.clause_id,
                "title": sec.title,
                "level": sec.level,
                "parent_clause_id": sec.parent_clause_id,
                "pages": [self.PAGE_INDEX],
            }
            sections_w.write(payload, unique_key="section_id")
            nodes_w.write({"node_type": "section", "node_id": sec.section_id, **payload}, unique_key="node_id")
            artifact_catalog["section"].append(sec.section_id)
            if sec.parent_clause_id:
                parent_sid = f"section:{sec.parent_clause_id}"
                if parent_sid in section_lookup:
                    edge(parent_sid, "has_subsection", sec.section_id)

        # ---- figures & tables (build first so references resolve) -------
        figures = self._build_figures(blocks)
        tables = self._build_tables(blocks)
        figure_numbers = {f["caption_number_num"] for f in figures if f["caption_number_num"]}
        table_numbers = {t["caption_number_num"] for t in tables if t["caption_number_num"]}

        # ---- blocks + cross-references ----------------------------------
        last_block_id: Optional[str] = None
        for b in blocks:
            reqs = extract_requirement_refs(b.text) if b.label in {"text", "image_description", "table"} else []
            fig_refs = extract_figure_refs(b.text)
            tbl_refs = extract_table_refs(b.text)
            clause_refs = extract_clause_refs(b.text)
            annex_refs = extract_annex_refs(b.text)
            payload = {
                "block_id": b.node_id,
                "page_index": self.PAGE_INDEX,
                "line_no": b.line_no,
                "source_block_id": b.block_id,
                "block_label": b.label,
                "text": b.text,
                "raw_text": b.raw_text,
                "clean_text": b.text,
                "normalized_text": b.text.lower(),
                "section_id": b.section_id,
                "previous_block_id": b.extras.get("previous_block_id"),
                "next_block_id": b.extras.get("next_block_id"),
                "requirement_refs": reqs,
                "figure_refs": fig_refs,
                "table_refs": tbl_refs,
                "clause_refs": clause_refs,
                "annex_refs": annex_refs,
                "extras": {k: v for k, v in b.extras.items() if k not in {"previous_block_id", "next_block_id"}},
            }
            blocks_w.write(payload, unique_key="block_id")
            nodes_w.write({"node_type": "block", "node_id": b.node_id, **payload}, unique_key="node_id")
            artifact_catalog["block"].append(b.node_id)
            if b.label == "image_description":
                artifact_catalog["image_description"].append(b.node_id)

            if b.section_id:
                edge(b.section_id, "contains_block", b.node_id)
            if last_block_id:
                edge(last_block_id, "next_block", b.node_id)
            last_block_id = b.node_id

            self._emit_refs(b.node_id, reqs, fig_refs, tbl_refs, clause_refs, annex_refs,
                            section_lookup, figure_numbers, table_numbers,
                            edge, reference_index, requirement_ids_seen)

        # ---- emit figures ----------------------------------------------
        for f in figures:
            figures_w.write(f["row"], unique_key="figure_id")
            nodes_w.write({"node_type": "figure", "node_id": f["row"]["figure_id"], **f["row"]}, unique_key="node_id")
            artifact_catalog["figure"].append(f["row"]["figure_id"])
            if f["row"]["section_id"]:
                edge(f["row"]["section_id"], "contains_figure", f["row"]["figure_id"])
                edge(f["row"]["figure_id"], "appears_in_section", f["row"]["section_id"])
            edge(f["row"]["figure_id"], "has_source_block", f["block_id"])

        # ---- emit tables ------------------------------------------------
        for t in tables:
            tables_w.write(t["row"], unique_key="table_id")
            nodes_w.write({"node_type": "table", "node_id": t["row"]["table_id"], **t["row"]}, unique_key="node_id")
            artifact_catalog["table"].append(t["row"]["table_id"])
            if t["row"]["section_id"]:
                edge(t["row"]["section_id"], "contains_table", t["row"]["table_id"])
            edge(t["row"]["table_id"], "has_source_block", t["block_id"])
            for r_idx, trow in enumerate(t["row"]["rows"] or []):
                row_id = f"{t['row']['table_id']}:row:{r_idx}"
                cells = trow.get("cells", [])
                row_reqs = extract_requirement_refs(" | ".join(str(c) for c in cells))
                nodes_w.write({"node_type": "table_row", "node_id": row_id, "table_id": t["row"]["table_id"],
                               "row_index": r_idx, "cells": cells, "requirement_refs": row_reqs}, unique_key="node_id")
                artifact_catalog["table_row"].append(row_id)
                edge(t["row"]["table_id"], "has_row", row_id)
                for rid in row_reqs:
                    edge(row_id, "table_row_references_requirement", f"requirement:{rid}")
                    requirement_ids_seen.add(f"requirement:{rid}")

        # ---- requirement nodes -----------------------------------------
        for req_id in sorted(requirement_ids_seen):
            nodes_w.write({"node_type": "requirement", "node_id": req_id, "requirement_id": req_id.split(":", 1)[1]},
                          unique_key="node_id")
            artifact_catalog["requirement"].append(req_id)

        # ---- text units -------------------------------------------------
        text_unit_count = self._build_text_units(
            blocks, text_units_w, nodes_w, edge, artifact_catalog, reference_index,
            section_lookup, figure_numbers, table_numbers, requirement_ids_seen, page_id,
        )

        # ---- manifest / reports ----------------------------------------
        manifest = {
            "phase": 1,
            "format": "single-stitched-markdown",
            "description": "Phase 1 structural build over a single stitched markdown spec.",
            "input": str(input_path.resolve()),
            "outputs": {name: str((output_root / f"{name}.jsonl").resolve())
                        for name in ("sections", "pages", "blocks", "text_units", "figures", "tables", "edges", "nodes")},
            "stats": {
                "section_count": sections_w.count,
                "block_count": blocks_w.count,
                "text_unit_count": text_units_w.count,
                "figure_count": figures_w.count,
                "table_count": tables_w.count,
                "edge_count": edges_w.count,
                "node_count": nodes_w.count,
                "requirement_count": len(requirement_ids_seen),
                "reference_count": len(reference_index),
            },
            "notes": [
                "Headings detected by clause-id pattern (single line, <10 words OR 1 line); '#' markers are hints only.",
                "Preprocessing assumed done on the .md: header/footer/page-numbers/TOC removed; images -> <figure> text.",
                "No bbox/page concept: block order = line order; single synthetic page kept for schema parity.",
            ],
        }
        (output_root / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        (output_root / "artifact_catalog.json").write_text(json.dumps(artifact_catalog, ensure_ascii=False, indent=2), encoding="utf-8")
        (output_root / "reference_index.json").write_text(json.dumps(reference_index, ensure_ascii=False, indent=2), encoding="utf-8")

        unresolved = [r for r in reference_index if r.get("resolution_status") == "unresolved"]
        validation = {
            "stats": manifest["stats"],
            "sections_without_title": [s.section_id for s in sections if not s.title],
            "unresolved_reference_count": len(unresolved),
            "unresolved_sample": unresolved[:25],
            "figures_without_number": [f["row"]["figure_id"] for f in figures if not f["row"]["caption_number"]],
            "tables_without_number": [t["row"]["table_id"] for t in tables if not t["row"]["caption_number"]],
        }
        (output_root / "validation_report.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2), encoding="utf-8")

        for w in (sections_w, pages_w, blocks_w, text_units_w, figures_w, tables_w, edges_w, nodes_w):
            w.close()

        # ---- derived knowledge base ------------------------------------
        kb = KnowledgeBaseWriter(
            sections=self._read_jsonl(output_root / "sections.jsonl"),
            pages=self._read_jsonl(output_root / "pages.jsonl"),
            blocks=self._read_jsonl(output_root / "blocks.jsonl"),
            text_units=self._read_jsonl(output_root / "text_units.jsonl"),
            figures=self._read_jsonl(output_root / "figures.jsonl"),
            tables=self._read_jsonl(output_root / "tables.jsonl"),
            manifest=manifest,
        )
        kb.save(kb_path, include_section_text=not self.args.no_section_text)
        return manifest

    # ------------------------------------------------------------------
    def _emit_refs(self, src, reqs, fig_refs, tbl_refs, clause_refs, annex_refs,
                   section_lookup, figure_numbers, table_numbers, edge, reference_index, requirement_ids_seen):
        for rid in reqs:
            req_node = f"requirement:{rid}"
            edge(src, "mentions_requirement", req_node)
            edge(src, "references_requirement", req_node)
            edge(req_node, "referenced_by", src)
            requirement_ids_seen.add(req_node)
            reference_index.append({"source": src, "relation": "references_requirement",
                                    "target_raw": rid, "target_resolved": req_node, "resolution_status": "resolved"})
        for fref in fig_refs:
            target = f"figure:{fref}"
            resolved = fref in figure_numbers
            edge(src, "references_figure", target)
            reference_index.append({"source": src, "relation": "references_figure", "target_raw": f"Figure {fref}",
                                    "target_resolved": target if resolved else None,
                                    "resolution_status": "resolved" if resolved else "unresolved"})
        for tref in tbl_refs:
            target = f"table:{tref}"
            resolved = tref in table_numbers
            edge(src, "references_table", target)
            reference_index.append({"source": src, "relation": "references_table", "target_raw": f"Table {tref}",
                                    "target_resolved": target if resolved else None,
                                    "resolution_status": "resolved" if resolved else "unresolved"})
        for cref in clause_refs:
            target = f"section:{cref}"
            resolved = target in section_lookup
            edge(src, "references_clause", target)
            reference_index.append({"source": src, "relation": "references_clause", "target_raw": f"Clause {cref}",
                                    "target_resolved": target if resolved else None,
                                    "resolution_status": "resolved" if resolved else "unresolved"})
        for aref in annex_refs:
            target = f"section:Annex {aref}"
            resolved = target in section_lookup
            edge(src, "references_annex", target)
            reference_index.append({"source": src, "relation": "references_annex", "target_raw": f"Annex {aref}",
                                    "target_resolved": target if resolved else None,
                                    "resolution_status": "resolved" if resolved else "unresolved"})

    # ------------------------------------------------------------------
    def _build_figures(self, blocks: list[MdBlock]) -> list[dict[str, Any]]:
        figures: list[dict[str, Any]] = []
        seen: set[str] = set()
        for b in blocks:
            if b.label != "image_description":
                continue
            caption = b.extras.get("caption", "")
            caption_number = b.extras.get("caption_number")
            num = _num_only(caption_number)
            figure_id = f"figure:{num}" if num else f"figure:{b.node_id}"
            if figure_id in seen:
                figure_id = f"figure:{b.node_id}"
            seen.add(figure_id)
            figures.append({
                "block_id": b.node_id,
                "caption_number_num": num,
                "row": {
                    "figure_id": figure_id,
                    "caption": caption,
                    "caption_number": caption_number,
                    "page_indices": [self.PAGE_INDEX],
                    "start_page_index": self.PAGE_INDEX,
                    "end_page_index": self.PAGE_INDEX,
                    "section_id": b.section_id,
                    "image_path": "",
                    "source_block_ids": [b.node_id],
                    "caption_block_id": b.node_id,
                    "image_block_id": b.node_id,
                    "bbox": None,
                    "clause_context": b.section_id,
                    "from_image_description": True,
                    "summary_short": None,
                    "detailed_description": b.extras.get("detailed_description", b.text),
                },
            })
        return figures

    def _build_tables(self, blocks: list[MdBlock]) -> list[dict[str, Any]]:
        tables: list[dict[str, Any]] = []
        seen: set[str] = set()
        fallback = 0
        for idx, b in enumerate(blocks):
            if b.label != "table":
                continue
            header, rows = parse_markdown_table(b.raw_text)
            # caption = nearest preceding table_title block (within 2 blocks)
            caption = None
            caption_number = None
            caption_block_id = None
            for j in range(idx - 1, max(-1, idx - 3), -1):
                if blocks[j].label == "table_title":
                    caption = blocks[j].extras.get("caption")
                    caption_number = blocks[j].extras.get("caption_number")
                    caption_block_id = blocks[j].node_id
                    break
                if blocks[j].label == "table":
                    break
            num = _num_only(caption_number)
            if num and f"table:{num}" not in seen:
                table_id = f"table:{num}"
            else:
                fallback += 1
                table_id = f"table:{b.node_id}"
            seen.add(table_id)
            # summary + caption are carried INSIDE the <table ...> opening tag,
            # so summary + table are ONE entity (mirrors the <figure> convention).
            open_tag = ""
            mt = TABLE_OPEN_TAG_RE.search(b.raw_text)
            if mt:
                open_tag = mt.group(0)
            ms = TABLE_ATTR_SUMMARY_RE.search(open_tag)
            summary = html.unescape(ms.group(1)) if ms else None
            mc = TABLE_ATTR_CAPTION_RE.search(open_tag)
            if mc and mc.group(1).strip():
                caption = html.unescape(mc.group(1).strip())
                caption_number = parse_caption_number(caption, "table") or caption_number
            tables.append({
                "block_id": b.node_id,
                "caption_number_num": num,
                "row": {
                    "table_id": table_id,
                    "caption": caption,
                    "caption_number": caption_number,
                    "summary": summary,
                    "header": header,
                    "rows": rows,
                    "page_indices": [self.PAGE_INDEX],
                    "section_id": b.section_id,
                    "source_block_ids": [b.node_id],
                    "caption_block_id": caption_block_id,
                    "raw_html_parts": [b.raw_text],
                },
            })
        return tables

    def _build_text_units(self, blocks, text_units_w, nodes_w, edge, artifact_catalog,
                          reference_index, section_lookup, figure_numbers, table_numbers,
                          requirement_ids_seen, page_id) -> int:
        UNIT_LABELS = {"text", "image_description"}
        count = 0
        prev_unit_id: Optional[str] = None
        cur: Optional[dict[str, Any]] = None

        def flush() -> None:
            nonlocal cur, count, prev_unit_id
            if not cur:
                return
            count += 1
            tu_id = f"text-unit:{count:06d}"
            text = norm_text(" ".join(cur["parts"]))
            reqs = sorted(set(extract_requirement_refs(text)))
            fig_refs = extract_figure_refs(text)
            tbl_refs = extract_table_refs(text)
            clause_refs = extract_clause_refs(text)
            annex_refs = extract_annex_refs(text)
            payload = {
                "text_unit_id": tu_id,
                "page_indices": [self.PAGE_INDEX],
                "start_page_index": self.PAGE_INDEX,
                "end_page_index": self.PAGE_INDEX,
                "section_id": cur["section_id"],
                "block_ids": cur["block_ids"],
                "text": text,
                "raw_text": text,
                "clean_text": text,
                "normalized_text": text.lower(),
                "requirement_refs": reqs,
                "figure_refs": fig_refs,
                "table_refs": tbl_refs,
                "clause_refs": clause_refs,
                "annex_refs": annex_refs,
                "artifact_labels": cur["labels"],
            }
            text_units_w.write(payload, unique_key="text_unit_id")
            nodes_w.write({"node_type": "text_unit", "node_id": tu_id, **payload}, unique_key="node_id")
            artifact_catalog["text_unit"].append(tu_id)
            for bid in cur["block_ids"]:
                edge(tu_id, "has_block", bid)
            if cur["section_id"]:
                edge(cur["section_id"], "contains_text_unit", tu_id)
            if prev_unit_id:
                edge(prev_unit_id, "next_text_unit", tu_id)
            self._emit_refs(tu_id, reqs, fig_refs, tbl_refs, clause_refs, annex_refs,
                            section_lookup, figure_numbers, table_numbers, edge,
                            reference_index, requirement_ids_seen)
            prev_unit_id = tu_id
            cur = None

        for b in blocks:
            if b.label not in UNIT_LABELS or not b.text:
                if b.label in {"paragraph_title", "table"}:
                    flush()
                continue
            if cur is None or cur["section_id"] != b.section_id:
                flush()
                cur = {"section_id": b.section_id, "block_ids": [b.node_id], "parts": [b.text], "labels": [b.label]}
            else:
                cur["block_ids"].append(b.node_id)
                cur["parts"].append(b.text)
                if b.label not in cur["labels"]:
                    cur["labels"].append(b.label)
        flush()
        return count

    @staticmethod
    def _read_jsonl(path: Path) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        if not path.exists():
            return rows
        with path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
        return rows


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Phase 1 structural build over a single stitched markdown spec.")
    p.add_argument("--config", type=Path, default=None,
                   help="Project config.yaml. Auto-discovered from the cwd upward if "
                        "omitted. Precedence: CLI flag > config.yaml [phase1] > default.")
    # input/output default to None: supplied by config.yaml's [phase1] section
    # unless overridden here.
    p.add_argument("--input", type=Path, default=None, help="Path to the single stitched .md file.")
    p.add_argument("--output-root", type=Path, default=None, help="Directory for Phase 1 outputs.")
    p.add_argument("--kb-output", type=Path, default=None, help="Optional explicit knowledge_base.json path.")
    p.add_argument("--no-section-text", action="store_true", help="Skip reconstructed section_text in knowledge_base.json.")
    return p


def main(argv: Optional[Sequence[str]] = None) -> None:
    try:
        import grag_config as gc  # type: ignore
    except ImportError:  # running from outside the repo root
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
        import grag_config as gc  # type: ignore

    args = build_arg_parser().parse_args(argv)
    cfg = gc.load_config(args.config)
    p1 = gc.section(cfg, "phase1")

    # Paths: CLI value resolved against cwd; config value against the config dir.
    args.input = args.input.resolve() if args.input is not None else gc.resolve_path(cfg, p1.get("input"))
    args.output_root = (args.output_root.resolve() if args.output_root is not None
                        else gc.resolve_path(cfg, p1.get("output_root")))
    args.no_section_text = args.no_section_text or bool(p1.get("no_section_text"))

    missing = [n for n, v in (("input", args.input), ("output_root", args.output_root)) if v is None]
    if missing:
        raise SystemExit(f"[P1] missing required path(s): {', '.join(missing)} "
                         f"(set them in config.yaml [phase1] or pass --{missing[0].replace('_', '-')}).")

    manifest = MarkdownPhase1Builder(args).run()
    print(json.dumps(manifest["stats"], indent=2))
    print(f"Wrote outputs to {Path(args.output_root).resolve()}")


if __name__ == "__main__":
    main()
