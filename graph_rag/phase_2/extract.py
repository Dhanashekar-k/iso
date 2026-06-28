"""Deterministic extraction (Stages B, C, E).

B  requirement extraction from the .md (strict, line-leading, NOTE-separated)
C  mode tagging (section ancestry + name prefix + FSM refs)
E  protocol nodes (messages, fields, timers, response codes) with scoped IDs
"""
from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Optional

from . import schemas as S
from .loaders import Phase1Graph, FSMStore, norm_text

# ---------------------------------------------------------------------------
# Regexes
# ---------------------------------------------------------------------------

# A requirement starts the line (optional ws) with [V2G20-<1-4 digits>].
# Line-leading + digit form already excludes "EXAMPLE [V2G20-000]" and the
# "[V2G20-xxxx] ... where:" template. The leading "#*" recovers markers that OCR
# rendered as markdown headings ("## [V2G20-1978]") — they are requirements, not
# headings, and must be checked BEFORE HEADING_RE.
REQ_START_RE = re.compile(r"^\s*#*\s*\[V2G20-(\d{1,4})\]\s*(.*)$")
INLINE_REF_RE = re.compile(r"\[V2G20-(\d{1,4})\]")
HEADING_RE = re.compile(r"^(#+)\s+(.*)$")
CLAUSE_IN_TITLE_RE = re.compile(r"^([0-9]+(?:\.[0-9]+)*)\b\s*(.*)$")
NOTE_RE = re.compile(r"^\s*(NOTE\b|EXAMPLE\b)", re.IGNORECASE)
MESSAGE_NAME_RE = re.compile(r"\b([A-Za-z][A-Za-z0-9_]*(?:Req|Res))\b")
MODE_PREFIX_RE = re.compile(r"^(ACDP|WPT|AC|DC)[_A-Z]")
TIMER_RE = re.compile(r"\b([A-Za-z0-9_]*(?:Timer|Timeout)[A-Za-z0-9_]*|V2G_[A-Za-z0-9_]*Timeout)\b")
RESPONSE_CODE_RE = re.compile(r"\b(FAILED_[A-Z_]+|OK_[A-Z_]+|OK|FAILED)\b")
TABLE_REF_RE = re.compile(r"\bTable\s+([0-9]+[A-Za-z]?|[A-Z](?:\.[0-9]+)*)\b")
FIGURE_REF_RE = re.compile(r"\bFigure\s+([0-9]+[A-Za-z]?|[A-Z](?:\.[0-9]+)*)\b")
# Lines that begin a non-text element: a requirement body must STOP here so that
# tables/figures are never absorbed into normative text. Matches the table/figure
# HTML span OR a "Table N — ..." / "Figure N — ..." caption (optionally <div>-wrapped).
ARTIFACT_OPEN_RE = re.compile(r"^\s*<(?:table|figure)\b", re.IGNORECASE)
CAPTION_LINE_RE = re.compile(
    r"^\s*(?:<div[^>]*>\s*)?(?:Table|Figure)\s+[0-9A-Z][0-9A-Z.]*\s*[—–:-]", re.IGNORECASE)


def _is_artifact_start(line: str) -> bool:
    """True if the line opens a table/figure block or is a table/figure caption."""
    return bool(ARTIFACT_OPEN_RE.match(line) or CAPTION_LINE_RE.match(line))


def detect_modes_from_title(title: str) -> set[str]:
    t = title or ""
    modes: set[str] = set()
    low = t.lower()
    if re.search(r"\bACDP\b", t) or "pantograph" in low:
        modes.add("ACDP")
    if re.search(r"\bWPT\b", t) or "wireless" in low:
        modes.add("WPT")
    if re.search(r"\bAC\b", t) or "alternating current" in low:
        modes.add("AC")
    if re.search(r"\bDC\b", t) or "direct current" in low:
        modes.add("DC")
    return modes


def title_is_common(title: str) -> bool:
    return "common" in (title or "").lower()


# ---------------------------------------------------------------------------
# Stage C: section mode map (ancestry-aware)
# ---------------------------------------------------------------------------

def build_section_modes(graph: Phase1Graph) -> dict[str, tuple[set[str], set[str]]]:
    by_clause = graph.section_by_clause
    cache: dict[str, tuple[set[str], set[str]]] = {}

    def resolve(row: dict[str, Any]) -> tuple[set[str], set[str]]:
        sid = row.get("section_id", "")
        if sid in cache:
            return cache[sid]
        cache[sid] = ({"COMMON"}, set())  # guard against cycles
        own = detect_modes_from_title(row.get("title", ""))
        parent_clause = norm_text(row.get("parent_clause_id"))
        parent_modes: set[str] = set()
        if parent_clause and parent_clause in by_clause:
            parent_modes = set(resolve(by_clause[parent_clause])[0])
        if own:
            modes, src = set(own), {"heading_scope"}
        elif title_is_common(row.get("title", "")):
            modes, src = {"COMMON"}, {"heading_scope"}
        elif parent_modes and parent_modes != {"COMMON"}:
            modes, src = set(parent_modes), {"heading_scope"}
        else:
            modes, src = {"COMMON"}, set()
        cache[sid] = (modes, src)
        return cache[sid]

    return {row["section_id"]: resolve(row) for row in graph.sections}


# ---------------------------------------------------------------------------
# Stage B: requirement extraction
# ---------------------------------------------------------------------------

def _current_clause(headings: list[tuple[int, str]]) -> Optional[str]:
    """Most recent heading clause id (deepest still-open)."""
    return headings[-1][1] if headings else None


def extract_requirements(md_path: Path, graph: Phase1Graph) -> list[dict[str, Any]]:
    lines = Path(md_path).read_text(encoding="utf-8").splitlines()
    # map requirement number -> a containing text_unit (provenance)
    req_to_chunk: dict[str, str] = {}
    for tu in graph.text_units:
        for m in INLINE_REF_RE.finditer(tu.get("text", "") or ""):
            req_to_chunk.setdefault(m.group(1), tu.get("text_unit_id", ""))

    requirements: list[dict[str, Any]] = []
    current_clause: Optional[str] = None

    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        # Requirement BEFORE heading: a "## [V2G20-..]" line is a requirement whose
        # marker OCR turned into a heading, not a real section heading.
        m = REQ_START_RE.match(line)
        if not m:
            h = HEADING_RE.match(line)
            if h:
                # Only a REAL clause heading (content starts with a clause id) updates
                # the section. OCR also '#'-prefixes prose — e.g. '## AP',
                # '## certificate' (clause-3 definition terms) — and those must NOT
                # wipe the current clause to None.
                cm = CLAUSE_IN_TITLE_RE.match(h.group(2).strip())
                if cm:
                    current_clause = cm.group(1)
            i += 1
            continue

        num, first = m.group(1), m.group(2).strip()
        body_lines: list[str] = [first] if first else []
        j = i + 1
        # consume body until the next element: a new requirement, a heading, or a
        # table/figure (so artifacts are never absorbed into the normative text).
        while j < n:
            if (REQ_START_RE.match(lines[j]) or HEADING_RE.match(lines[j])
                    or _is_artifact_start(lines[j])):
                break
            body_lines.append(lines[j])
            j += 1

        # split normative vs informative (NOTE/EXAMPLE) on blank-line blocks
        normative_blocks: list[str] = []
        informative_blocks: list[str] = []
        block: list[str] = []

        def flush(block: list[str]) -> None:
            text = norm_text(" ".join(block))
            if not text:
                return
            (informative_blocks if NOTE_RE.match(block[0]) else normative_blocks).append(text)

        for bl in body_lines:
            if bl.strip() == "":
                flush(block)
                block = []
            else:
                block.append(bl)
        flush(block)

        full_body = norm_text(" ".join(body_lines))
        inline_refs = [g for g in INLINE_REF_RE.findall(full_body) if g != num]
        table_refs = sorted(set(TABLE_REF_RE.findall(full_body)))
        figure_refs = sorted(set(FIGURE_REF_RE.findall(full_body)))
        clause = current_clause
        section_id = S.section_node_id(clause) if clause else None
        if not (section_id and section_id in graph.sections_by_id):
            section_id = None
        chunk_id = req_to_chunk.get(num)
        section_source = "md_heading" if section_id else "none"
        # Fallback: the containing chunk's section (Phase 1's sectionizer) is more
        # robust than re-parsed .md headings; recovers requirements whose heading
        # clause did not resolve to a known section.
        if section_id is None and chunk_id:
            tu = graph.text_units_by_id.get(chunk_id)
            if tu and tu.get("section_id") in graph.sections_by_id:
                section_id = tu["section_id"]
                section_source = "chunk_fallback"

        requirements.append({
            "id": f"V2G20-{num}",
            "node_id": S.req_id(num),
            "full_body": full_body,
            "normative_blocks": normative_blocks,
            "informative_blocks": informative_blocks,
            "section_clause": clause,
            "section_id": section_id,
            "section_source": section_source,
            "source_chunk_ids": [chunk_id] if chunk_id else [],
            "inline_refs": sorted(set(inline_refs)),
            "table_refs": table_refs,
            "figure_refs": figure_refs,
        })
        i = j

    return requirements


# ---------------------------------------------------------------------------
# Stage C applied to requirements
# ---------------------------------------------------------------------------

def assign_requirement_modes(requirements: list[dict[str, Any]], graph: Phase1Graph,
                             fsm: FSMStore) -> None:
    section_modes = build_section_modes(graph)
    fsm_req_modes = fsm.requirement_modes()  # "V2G20-1577" -> {"AC", ...}
    for req in requirements:
        modes: set[str] = set()
        sources: set[str] = set()
        sm = section_modes.get(req.get("section_id") or "", (set(), set()))
        if sm[0]:
            modes |= sm[0]
            sources |= sm[1]
        fm = fsm_req_modes.get(req["id"], set())
        if fm:
            modes |= fm
            sources.add("fsm_membership")
        # conflict = deterministic signals disagree on the specific mode set
        specific_section = {m for m in sm[0] if m != "COMMON"}
        conflict = bool(specific_section and fm and specific_section != fm)
        req.update(S.mode_block(modes or {"COMMON"}, sources, conflict))


# ---------------------------------------------------------------------------
# Stage E: protocol nodes
# ---------------------------------------------------------------------------

def _mode_for_name(name: str, default: list[str]) -> list[str]:
    m = MODE_PREFIX_RE.match(name)
    return [m.group(1)] if m else default


def extract_protocol_nodes(graph: Phase1Graph, fsm: FSMStore,
                           requirements: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    messages: dict[str, dict[str, Any]] = {}
    fields: dict[str, dict[str, Any]] = {}
    timers: dict[str, dict[str, Any]] = {}
    response_codes: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, Any]] = []
    edge_seen: set[str] = set()

    def add_edge(e: dict[str, Any]) -> None:
        k = S.edge_key(e)
        if k not in edge_seen:
            edge_seen.add(k)
            edges.append(e)

    state_modes = fsm.state_modes()

    # Messages from FSM state labels (StateReq / StateRes) + their modes
    for label, modes in state_modes.items():
        for suffix in ("Req", "Res"):
            name = f"{label}{suffix}"
            mid = S.message_id(name)
            messages.setdefault(mid, S.make_node(
                mid, "message", source_name=name, name=name,
                modes=sorted(modes), mode_source=["fsm_membership"]))

    # Messages from message-definition headings and chunk text
    for sec in graph.sections:
        for name in MESSAGE_NAME_RE.findall(sec.get("title", "") or ""):
            mid = S.message_id(name)
            messages.setdefault(mid, S.make_node(
                mid, "message", source_name=name, name=name,
                modes=_mode_for_name(name, ["COMMON"]), mode_source=["name_prefix"]))

    # Fields from table rows (scoped by table id), timers/response codes from cells
    for tbl in graph.tables:
        tid = tbl.get("table_id", "")
        header = [norm_text(h) for h in tbl.get("header", [])]
        sec_id = tbl.get("section_id")
        caption = norm_text(tbl.get("caption", ""))
        looks_like_fields = bool(header) and any(
            re.search(r"field|parameter|name|element", h, re.I) for h in header)
        for ri, row in enumerate(tbl.get("rows", [])):
            cells = [norm_text(c) for c in row.get("cells", [])]
            if not any(cells):
                continue
            row_node = f"table_row:{tid}:row_{ri}"
            if looks_like_fields and cells[0]:
                fid = S.field_id(tid, cells[0])
                fields.setdefault(fid, S.make_node(
                    fid, "field", source_name=cells[0], name=cells[0],
                    modes=["COMMON"], mode_source=[], table_id=tid,
                    section_id=sec_id, caption=caption))
                add_edge(S.make_edge(fid, "DEFINED_IN", row_node, modes=["COMMON"]))
            joined = " ".join(cells)
            for tm in TIMER_RE.findall(joined):
                tnid = S.timer_id(tm)
                timers.setdefault(tnid, S.make_node(
                    tnid, "timer", source_name=tm, name=tm, modes=["COMMON"],
                    section_id=sec_id))

    return {
        "message_nodes": list(messages.values()),
        "field_nodes": list(fields.values()),
        "timer_nodes": list(timers.values()),
        "response_code_nodes": list(response_codes.values()),
        "protocol_edges": edges,
    }
