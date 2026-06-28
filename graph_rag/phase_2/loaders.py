"""Loaders & IO: Phase 1 graph, FSM sequence diagrams, JSONL helpers."""
from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Optional

WHITESPACE_RE = re.compile(r"\s+")

JSONL_FILES = {
    "sections": "sections.jsonl",
    "pages": "pages.jsonl",
    "blocks": "blocks.jsonl",
    "text_units": "text_units.jsonl",
    "figures": "figures.jsonl",
    "tables": "tables.jsonl",
    "edges": "edges.jsonl",
}


def norm_text(text: Any) -> str:
    return WHITESPACE_RE.sub(" ", str(text or "")).strip()


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with Path(path).open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]], *, unique_key: Optional[str] = None) -> int:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    seen: set[str] = set()
    count = 0
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            if unique_key:
                v = row.get(unique_key)
                if v is None or str(v) in seen:
                    continue
                seen.add(str(v))
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            count += 1
    return count


def write_json(path: Path, obj: Any) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def build_lookup(rows: Iterable[dict[str, Any]], key: str) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        val = norm_text(row.get(key))
        if val:
            out[val] = row
    return out


# ---------------------------------------------------------------------------
# Phase 1 graph
# ---------------------------------------------------------------------------

class Phase1Graph:
    def __init__(self, phase1_root: Path) -> None:
        self.phase1_root = Path(phase1_root)
        self._raw: dict[str, list[dict[str, Any]]] = {}
        for key, filename in JSONL_FILES.items():
            path = self.phase1_root / filename
            if not path.exists():
                raise FileNotFoundError(path)
            self._raw[key] = read_jsonl(path)

        self.blocks_by_id = build_lookup(self._raw["blocks"], "block_id")
        self.text_units_by_id = build_lookup(self._raw["text_units"], "text_unit_id")
        self.tables_by_id = build_lookup(self._raw["tables"], "table_id")
        self.figures_by_id = build_lookup(self._raw["figures"], "figure_id")
        self.sections_by_id = build_lookup(self._raw["sections"], "section_id")

        # clause_id -> section row
        self.section_by_clause: dict[str, dict[str, Any]] = {}
        for s in self._raw["sections"]:
            cid = norm_text(s.get("clause_id"))
            if cid:
                self.section_by_clause[cid] = s

        self.outgoing_adj: dict[str, list[tuple[str, str]]] = defaultdict(list)
        self.incoming_adj: dict[str, list[tuple[str, str]]] = defaultdict(list)
        for edge in self._raw["edges"]:
            src = norm_text(edge.get("src"))
            rel = norm_text(edge.get("rel"))
            dst = norm_text(edge.get("dst"))
            if src and dst:
                self.outgoing_adj[src].append((rel, dst))
                self.incoming_adj[dst].append((rel, src))

    @property
    def sections(self) -> list[dict[str, Any]]:
        return self._raw["sections"]

    @property
    def blocks(self) -> list[dict[str, Any]]:
        return self._raw["blocks"]

    @property
    def text_units(self) -> list[dict[str, Any]]:
        return self._raw["text_units"]

    @property
    def figures(self) -> list[dict[str, Any]]:
        return self._raw["figures"]

    @property
    def tables(self) -> list[dict[str, Any]]:
        return self._raw["tables"]

    def section_title(self, section_id: Optional[str]) -> Optional[str]:
        rec = self.sections_by_id.get(section_id or "")
        return norm_text(rec.get("title")) if rec else None


# ---------------------------------------------------------------------------
# FSM sequence diagrams (all four modes)
# ---------------------------------------------------------------------------

@dataclass
class FSMTransition:
    fsm_id: str
    mode: str
    tid: Any
    from_label: str
    to_label: str
    evcc_refs: list[str] = field(default_factory=list)
    secc_refs: list[str] = field(default_factory=list)
    is_self_loop: bool = False


@dataclass
class FSM:
    mode: str
    fsm_id: str
    title: str
    states: dict[str, str] = field(default_factory=dict)        # id -> label
    transitions: list[FSMTransition] = field(default_factory=list)
    entry_state: Optional[str] = None
    exit_state: Optional[str] = None


class FSMStore:
    MODE_KEYWORDS = {"acdp": "ACDP", "wpt": "WPT", "ac": "AC", "dc": "DC"}  # acdp before ac

    def __init__(self, fsm_dir: Optional[Path] = None) -> None:
        self.fsms: list[FSM] = []
        if fsm_dir and Path(fsm_dir).is_dir():
            for path in sorted(Path(fsm_dir).glob("*_sequence.json")):
                try:
                    self._load(json.loads(path.read_text(encoding="utf-8")), path.name)
                except Exception as exc:  # noqa: BLE001
                    print(f"[FSM] failed to load {path}: {exc}", flush=True)

    @property
    def loaded(self) -> bool:
        return bool(self.fsms)

    def _infer_mode(self, filename: str, data: dict[str, Any]) -> str:
        hay = (filename + " " + str(data.get("title", ""))).lower()
        for kw, mode in self.MODE_KEYWORDS.items():
            if kw in hay:
                return mode
        return "COMMON"

    def _load(self, data: dict[str, Any], filename: str) -> None:
        mode = self._infer_mode(filename, data)
        fsm = FSM(mode=mode, fsm_id=str(data.get("fsm_id") or data.get("title") or filename),
                  title=str(data.get("title", "")))
        for st in data.get("states", []):
            sid, label = st.get("id", ""), st.get("label", "")
            if label:
                fsm.states[sid] = label
        for tr in data.get("transitions", []):
            # skip non-standard typed transitions (e.g. optional_parallel_feature)
            if isinstance(tr.get("id"), str) and tr.get("type"):
                continue
            frm = fsm.states.get(tr.get("from", ""), tr.get("from", ""))
            to = fsm.states.get(tr.get("to", ""), tr.get("to", ""))
            fsm.transitions.append(FSMTransition(
                fsm_id=fsm.fsm_id, mode=mode, tid=tr.get("id", ""),
                from_label=frm, to_label=to,
                evcc_refs=[r for r in tr.get("evcc_refs", []) if r],
                secc_refs=[r for r in tr.get("secc_refs", []) if r],
                is_self_loop=(frm == to),
            ))
        entry = data.get("entry_point", {}) or {}
        exit_pt = data.get("exit_point", {}) or {}
        fsm.entry_state = entry.get("target_state")
        fsm.exit_state = exit_pt.get("source_state")
        self.fsms.append(fsm)

    def requirement_modes(self) -> dict[str, set[str]]:
        """requirement_id -> set of modes it participates in (from evcc/secc refs)."""
        out: dict[str, set[str]] = defaultdict(set)
        for fsm in self.fsms:
            for tr in fsm.transitions:
                for rid in tr.evcc_refs + tr.secc_refs:
                    out[rid].add(fsm.mode)
        return out

    def state_modes(self) -> dict[str, set[str]]:
        out: dict[str, set[str]] = defaultdict(set)
        for fsm in self.fsms:
            for label in fsm.states.values():
                out[label].add(fsm.mode)
        return out

    def summary(self) -> str:
        return ("FSMStore: " + ", ".join(
            f"{f.mode}({len(f.states)}s/{len(f.transitions)}t)" for f in self.fsms))
