#!/usr/bin/env python3
"""Phase 2 pipeline (v2): graph-aware semantic enrichment + formal fact extraction.

Loads Phase 1 outputs as an in-memory graph, builds evidence units with
neighborhood context, performs LLM enrichment, global entity canonicalization,
controlled relation validation, and writes unified graph outputs.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Optional, Sequence

try:
    from .llm_client import OpenAICompatClient, maybe_build_client
    from .prompts import (
        FORMAL_FACT_TYPES, GENERIC_BAD_NAMES,
        FIGURE_ENRICHMENT_PROMPT, TABLE_ENRICHMENT_PROMPT, TEXT_ENRICHMENT_PROMPT,
    )
except ImportError:
    from llm_client import OpenAICompatClient, maybe_build_client
    from prompts import (
        FORMAL_FACT_TYPES, GENERIC_BAD_NAMES,
        FIGURE_ENRICHMENT_PROMPT, TABLE_ENRICHMENT_PROMPT, TEXT_ENRICHMENT_PROMPT,
    )

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

JSONL_FILES = {
    "sections": "sections.jsonl",
    "pages": "pages.jsonl",
    "blocks": "blocks.jsonl",
    "text_units": "text_units.jsonl",
    "figures": "figures.jsonl",
    "tables": "tables.jsonl",
    "edges": "edges.jsonl",
}

WHITESPACE_RE = re.compile(r"\s+")
REQ_RE = re.compile(r"\bV2G20-(\d{3,5})\b", re.IGNORECASE)
PARTIAL_REQ_RES = [
    re.compile(r"\bV2G20-(\d{3,5})\]", re.IGNORECASE),
    re.compile(r"\bV2G0-(\d{3,5})\]", re.IGNORECASE),
    re.compile(r"\bV2G-(\d{3,5})\]", re.IGNORECASE),
    re.compile(r"\bV2-(\d{3,5})\]", re.IGNORECASE),
    re.compile(r"\bG20-(\d{3,5})\]", re.IGNORECASE),
    re.compile(r"\b20-(\d{3,5})\]", re.IGNORECASE),
    re.compile(r"0-(\d{3,5})\]", re.IGNORECASE),
    re.compile(r"(?<![\d-])(\d{4,5})\]"),
]
MESSAGE_NAME_RE = re.compile(r"\b([A-Za-z][A-Za-z0-9_]*(?:Req|Res))\b")
STATE_LIKE_RE = re.compile(
    r"\b([A-Z][A-Za-z0-9]+(?:_[A-Z][A-Za-z0-9]+)+|[A-Z][a-z]+(?:[A-Z][A-Za-z0-9]+)+)\b"
)
FIELD_TERM_RE = re.compile(
    r"\b([A-Z]{2,}[A-Z0-9_-]*ID|[A-Z]{2,}[A-Z0-9_-]*|[A-Za-z][A-Za-z0-9_]+ID)\b"
)
TIMER_TOKEN_RE = re.compile(
    r"\b(?:[A-Za-z0-9_]*Timer[A-Za-z0-9_]*|[A-Za-z0-9_]*Timeout[A-Za-z0-9_]*"
    r"|timer|timeout|performance time|message timer|sequence timer"
    r"|communication setup timer|t_[A-Za-z0-9_]+)\b",
    re.IGNORECASE,
)
RESPONSE_CODE_RE = re.compile(r"\bResponseCode\b|\b[A-Z_]*FAILED_[A-Z_]+\b|\b[A-Z_]*OK\b")
MUST_RE = re.compile(r"\b(?:shall|must|required to|shall not|must not)\b", re.IGNORECASE)
ERROR_RE = re.compile(
    r"\berror handling\b|\berror\b|\bfail(?:ed|ure)?\b|\babort\b|\bterminate\b|\bNACK\b",
    re.IGNORECASE,
)
RETRY_RE = re.compile(r"\bretry\b|\brepeat\b|\bre-send\b|\bretransmit\b|\bagain\b", re.IGNORECASE)
PROPERTY_RE = re.compile(
    r"\binvariant\b|\balways\b|\bnever\b|\buntil\b|\beventually\b|\bwhenever\b", re.IGNORECASE
)
STATE_FLOW_RE = re.compile(
    r"\bstate\b|\btransition\b|\bsequence diagram\b|\bmessage sequencing\b"
    r"|\bmessage flow\b|\bcall flow\b",
    re.IGNORECASE,
)
SECURITY_RE = re.compile(
    r"\bTLS\b|\bcertificate\b|\bOCSP\b|\bCRL\b|\bsignature\b|\bpublic key\b|\bprivate key\b"
    r"|\btrust anchor\b|\bX\.509\b|\bfirewall\b|\bauth(?:entication|orization)?\b|\bcredential\b",
    re.IGNORECASE,
)
TABLE_HEADER_KEY_RE = re.compile(
    r"\bfield\b|\btype\b|\bdescription\b|\bvalue\b|\bsemantics\b|\btimeout\b"
    r"|\bperformance\b|\bresponse\b|\bmessage\b",
    re.IGNORECASE,
)

SCENARIO_PATTERNS = {
    "AC": [
        re.compile(r"\bAC[_ -]"),
        re.compile(r"\balternating current\b", re.IGNORECASE),
        re.compile(r"\bfor AC and DC\b", re.IGNORECASE),
    ],
    "DC": [
        re.compile(r"\bDC[_ -]"),
        re.compile(r"\bdirect current\b", re.IGNORECASE),
        re.compile(r"\bfor AC and DC\b", re.IGNORECASE),
    ],
    "WPT": [
        re.compile(r"\bWPT\b"),
        re.compile(r"\bwireless power transfer\b", re.IGNORECASE),
        re.compile(r"\b61980\b"),
    ],
    "ACDP": [
        re.compile(r"\bACDP\b"),
        re.compile(r"\bautomatic connection device pantograph\b", re.IGNORECASE),
        re.compile(r"\bpantograph\b", re.IGNORECASE),
    ],
}

# Mod 5: STATE_NAMES removed -- LLM discovers protocol entities from evidence.
# FSM sequence diagrams provide authoritative state names instead (see FSMStore).

CAMEL_SPLIT_RE = re.compile(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
PAREN_ABBREV_RE = re.compile(r"^(.+?)\s*\(([A-Z][A-Z0-9]{1,10})\)$")


# ---------------------------------------------------------------------------
# FSM sequence diagram loader
# ---------------------------------------------------------------------------

@dataclass
class FSMState:
    state_id: str
    label: str
    fsm_id: str
    mode: str  # AC, DC, WPT, ACDP, common

@dataclass
class FSMTransition:
    transition_id: str
    from_state: str
    to_state: str
    evcc_refs: list[str]
    secc_refs: list[str]
    fsm_id: str
    mode: str
    is_self_loop: bool = False


class FSMStore:
    """Loads and indexes all FSM sequence diagram JSONs from a directory.

    Expected filename pattern: *_sequence.json (e.g. ac_sequence.json, dc_sequence.json).
    The mode (AC/DC/WPT/ACDP) is inferred from the filename or FSM title.
    """

    MODE_KEYWORDS = {"ac": "AC", "dc": "DC", "wpt": "WPT", "acdp": "ACDP"}

    def __init__(self, fsm_dir: Optional[Path] = None) -> None:
        self.fsms: list[dict[str, Any]] = []
        self.states: dict[str, FSMState] = {}          # label -> FSMState
        self.transitions: list[FSMTransition] = []
        self.state_labels: set[str] = set()            # fast membership check
        self.state_to_mode: dict[str, str] = {}         # label -> mode
        self.state_to_req_messages: dict[str, str] = {} # label -> "LabelReq"
        self.state_to_res_messages: dict[str, str] = {} # label -> "LabelRes"
        self._all_requirement_refs: set[str] = set()

        if fsm_dir and fsm_dir.is_dir():
            self._load_dir(fsm_dir)

    def _infer_mode(self, filename: str, fsm_data: dict[str, Any]) -> str:
        fn_lower = filename.lower()
        for keyword, mode in self.MODE_KEYWORDS.items():
            if keyword in fn_lower:
                return mode
        title = (fsm_data.get("title") or "").lower()
        for keyword, mode in self.MODE_KEYWORDS.items():
            if keyword in title:
                return mode
        return "common"

    def _load_dir(self, fsm_dir: Path) -> None:
        for path in sorted(fsm_dir.glob("*_sequence.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                self._load_one(data, path.name)
            except Exception as exc:
                print(f"[FSM] Warning: failed to load {path}: {exc}", flush=True)

    def _load_one(self, data: dict[str, Any], filename: str) -> None:
        mode = self._infer_mode(filename, data)
        fsm_id = data.get("fsm_id") or data.get("title") or filename
        self.fsms.append(data)

        # States
        id_to_label: dict[str, str] = {}
        for st in data.get("states", []):
            sid = st.get("id", "")
            label = st.get("label", "")
            if not label:
                continue
            id_to_label[sid] = label
            self.state_labels.add(label)
            self.state_to_mode.setdefault(label, mode)
            if label not in self.states:
                self.states[label] = FSMState(
                    state_id=sid, label=label, fsm_id=fsm_id, mode=mode,
                )
            # Derive Req/Res message names from state label
            # e.g. SessionSetup -> SessionSetupReq / SessionSetupRes
            self.state_to_req_messages[label] = f"{label}Req"
            self.state_to_res_messages[label] = f"{label}Res"

        # Transitions
        for tr in data.get("transitions", []):
            if isinstance(tr.get("id"), str) and tr.get("type"):
                # Skip non-standard transitions (e.g. optional_parallel_feature)
                continue
            from_id = tr.get("from", "")
            to_id = tr.get("to", "")
            from_label = id_to_label.get(from_id, from_id)
            to_label = id_to_label.get(to_id, to_id)
            evcc_refs = [r for r in tr.get("evcc_refs", []) if r]
            secc_refs = [r for r in tr.get("secc_refs", []) if r]
            self._all_requirement_refs.update(evcc_refs)
            self._all_requirement_refs.update(secc_refs)

            self.transitions.append(FSMTransition(
                transition_id=f"fsm_transition:{fsm_id}:{tr.get('id', '')}",
                from_state=from_label,
                to_state=to_label,
                evcc_refs=evcc_refs,
                secc_refs=secc_refs,
                fsm_id=fsm_id,
                mode=mode,
                is_self_loop=(from_label == to_label),
            ))

        # Entry/exit points
        entry = data.get("entry_point", {})
        if entry:
            for ref in entry.get("evcc_refs", []) + entry.get("secc_refs", []):
                self._all_requirement_refs.add(ref)
        exit_pt = data.get("exit_point", {})
        if exit_pt:
            for ref in exit_pt.get("evcc_refs", []) + exit_pt.get("secc_refs", []):
                self._all_requirement_refs.add(ref)

    @property
    def loaded(self) -> bool:
        return len(self.fsms) > 0

    def is_known_state(self, name: str) -> bool:
        return name in self.state_labels

    def get_mode_for_state(self, name: str) -> str:
        return self.state_to_mode.get(name, "unknown")

    def get_all_requirement_refs(self) -> set[str]:
        return set(self._all_requirement_refs)

    def generate_deterministic_facts(self) -> list[dict[str, Any]]:
        """Generate high-confidence deterministic facts from FSM data."""
        facts: list[dict[str, Any]] = []

        # State facts
        for label, st in self.states.items():
            facts.append({
                "fact_type": "state_candidate",
                "state": label,
                "name": label,
                "mode": st.mode,
                "fsm_id": st.fsm_id,
                "requirement_ids": [],
                "confidence": 0.98,
                "source_type": "fsm_diagram",
            })
            # Message pair from state
            req_msg = self.state_to_req_messages.get(label, "")
            res_msg = self.state_to_res_messages.get(label, "")
            if req_msg and res_msg:
                facts.append({
                    "fact_type": "message", "name": req_msg,
                    "mode": st.mode, "fsm_id": st.fsm_id,
                    "requirement_ids": [], "confidence": 0.95,
                    "source_type": "fsm_diagram",
                })
                facts.append({
                    "fact_type": "message", "name": res_msg,
                    "mode": st.mode, "fsm_id": st.fsm_id,
                    "requirement_ids": [], "confidence": 0.95,
                    "source_type": "fsm_diagram",
                })
                facts.append({
                    "fact_type": "message_pair",
                    "request": req_msg, "response": res_msg,
                    "mode": st.mode, "fsm_id": st.fsm_id,
                    "requirement_ids": [], "confidence": 0.95,
                    "source_type": "fsm_diagram",
                })

        # Transition facts
        for tr in self.transitions:
            all_refs = unique_keep_order(tr.evcc_refs + tr.secc_refs)
            facts.append({
                "fact_type": "transition_guard" if not tr.is_self_loop else "transition_hint",
                "source_state": tr.from_state,
                "target_state": tr.to_state,
                "name": f"{tr.from_state} -> {tr.to_state}",
                "mode": tr.mode,
                "fsm_id": tr.fsm_id,
                "evcc_refs": tr.evcc_refs,
                "secc_refs": tr.secc_refs,
                "requirement_ids": all_refs,
                "confidence": 0.97,
                "source_type": "fsm_diagram",
                "is_self_loop": tr.is_self_loop,
            })

        return facts

    def generate_concepts(self) -> list[dict[str, Any]]:
        """Generate concept entries for FSM states and messages."""
        concepts: list[dict[str, Any]] = []
        for label, st in self.states.items():
            concepts.append({
                "name": label, "type": "state",
                "aliases": [self.state_to_req_messages[label],
                            self.state_to_res_messages[label]],
                "is_definition": True, "confidence": 0.98,
                "source_type": "fsm_diagram",
            })
            concepts.append({
                "name": self.state_to_req_messages[label], "type": "message",
                "aliases": [], "is_definition": True, "confidence": 0.95,
                "source_type": "fsm_diagram",
            })
            concepts.append({
                "name": self.state_to_res_messages[label], "type": "message",
                "aliases": [], "is_definition": True, "confidence": 0.95,
                "source_type": "fsm_diagram",
            })
        return concepts

    def generate_relations(self) -> list[dict[str, Any]]:
        """Generate relation entries for FSM transitions."""
        relations: list[dict[str, Any]] = []
        for tr in self.transitions:
            relations.append({
                "source": tr.from_state, "target": tr.to_state,
                "relation": "transitions_to",
                "confidence": 0.97, "source_type": "fsm_diagram",
                "requirement_ids": unique_keep_order(tr.evcc_refs + tr.secc_refs),
            })
            # Also link state to its Req/Res messages
            req_msg = self.state_to_req_messages.get(tr.from_state, "")
            res_msg = self.state_to_res_messages.get(tr.from_state, "")
            if req_msg:
                relations.append({
                    "source": "EVCC", "target": req_msg,
                    "relation": "sent_by", "confidence": 0.90,
                    "source_type": "fsm_diagram",
                })
            if res_msg:
                relations.append({
                    "source": "SECC", "target": res_msg,
                    "relation": "sent_by", "confidence": 0.90,
                    "source_type": "fsm_diagram",
                })
        return relations

    def summary(self) -> str:
        modes = sorted({s.mode for s in self.states.values()})
        return (f"FSMStore: {len(self.fsms)} diagrams, {len(self.states)} states, "
                f"{len(self.transitions)} transitions, modes={modes}")

# ---------------------------------------------------------------------------
# Mod 7: Controlled relation ontology
# ---------------------------------------------------------------------------

ALLOWED_RELATIONS: set[str] = {
    # Occurrence
    "mentions_entity", "defines_entity", "describes_entity",
    # Actor / Message
    "sent_by", "received_by", "processed_by", "responds_with", "has_response",
    # Message structure
    "contains_field", "has_parameter", "has_payload_type", "has_response_code",
    # Requirement
    "governed_by_requirement", "constrains", "requires", "prohibits", "allows",
    "depends_on_requirement",
    # State / Sequence
    "transitions_to", "has_guard", "triggered_by", "precedes", "follows",
    "part_of_sequence",
    # Timer
    "uses_timer", "starts_timer", "stops_timer", "expires_after", "triggers_timeout",
    # Security
    "authenticates", "authorizes", "encrypts", "signs", "validates", "protects",
    "trusts", "requires_certificate", "uses_certificate", "checks_revocation",
    # Phase 1 structural
    "references_table", "references_figure", "references_clause",
    "references_requirement", "introduced_by", "explained_by",
    "supports_requirement", "continues_to", "continues_from",
    # Evidence links
    "co_describes", "complements", "same_topic_as", "same_sequence_as",
    # Legacy kept
    "applies_to_scenario", "mentions_concept", "defines_concept",
    "appears_in_section", "contains_evidence", "relates_to_timer",
    "returns_response_code",
    # Fallback
    "candidate_relation",
}


def _validate_relation_name(name: str) -> str:
    """Return the relation name if allowed, else map to candidate_relation."""
    cleaned = norm_text(name).lower().replace(" ", "_").replace("-", "_")
    if cleaned in ALLOWED_RELATIONS:
        return cleaned
    # Try the raw name too
    if name in ALLOWED_RELATIONS:
        return name
    return "candidate_relation"


# ---------------------------------------------------------------------------
# Core helpers (preserved from v1)
# ---------------------------------------------------------------------------

def norm_text(text: Any) -> str:
    return WHITESPACE_RE.sub(" ", str(text or "")).strip()


def exact_id_part(text: str) -> str:
    raw = norm_text(text)
    safe = re.sub(r"[^A-Za-z0-9_.:-]+", "-", raw)
    safe = re.sub(r"-+", "-", safe).strip("-")
    if not safe:
        return "unnamed-" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]
    if len(safe) > 140:
        safe = safe[:120] + "-" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]
    return safe


def canonical_slug(text: str) -> str:
    text = norm_text(text).lower()
    text = re.sub(r"[^a-z0-9._:-]+", "-", text)
    text = re.sub(r"-+", "-", text).strip("-")
    return text or "unknown"


def _normalize_key(text: str) -> str:
    """Normalize for entity matching: lowercase, collapse separators."""
    s = norm_text(text).lower()
    s = re.sub(r"[-_ ]+", "", s)
    return s


def _camel_split(text: str) -> list[str]:
    """Split CamelCase into tokens for fuzzy comparison."""
    return [t.lower() for t in CAMEL_SPLIT_RE.split(text) if t]


def unique_keep_order(values: Iterable[Any]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for value in values:
        value = norm_text(value)
        if value and value not in seen:
            seen.add(value)
            out.append(value)
    return out


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def build_lookup(rows: Iterable[dict[str, Any]], key: str) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        val = norm_text(row.get(key))
        if val:
            out[val] = row
    return out


def extract_requirement_refs(text: str) -> list[str]:
    found = [f"V2G20-{m.group(1)}" for m in REQ_RE.finditer(text or "")]
    for pat in PARTIAL_REQ_RES:
        for m in pat.finditer(text or ""):
            rid = f"V2G20-{m.group(1)}"
            if rid not in found:
                found.append(rid)
    return found


# ---------------------------------------------------------------------------
# Mod 1: Phase1Graph -- load all JSONL and build adjacency
# ---------------------------------------------------------------------------

class Phase1Graph:
    """In-memory graph over all Phase 1 JSONL artifacts."""

    def __init__(self, phase1_root: Path) -> None:
        self.phase1_root = phase1_root
        self._raw: dict[str, list[dict[str, Any]]] = {}
        for key, filename in JSONL_FILES.items():
            path = phase1_root / filename
            if not path.exists():
                raise FileNotFoundError(path)
            self._raw[key] = read_jsonl(path)

        # Build lookup dicts
        self.blocks_by_id = build_lookup(self._raw["blocks"], "block_id")
        self.text_units_by_id = build_lookup(self._raw["text_units"], "text_unit_id")
        self.tables_by_id = build_lookup(self._raw["tables"], "table_id")
        self.figures_by_id = build_lookup(self._raw["figures"], "figure_id")
        self.sections_by_id = build_lookup(self._raw["sections"], "section_id")

        # Build adjacency maps from edges.jsonl
        self.outgoing_adj: dict[str, list[tuple[str, str]]] = defaultdict(list)
        self.incoming_adj: dict[str, list[tuple[str, str]]] = defaultdict(list)
        for edge in self._raw["edges"]:
            src = norm_text(edge.get("src", ""))
            rel = norm_text(edge.get("rel", ""))
            dst = norm_text(edge.get("dst", ""))
            if src and dst:
                self.outgoing_adj[src].append((rel, dst))
                self.incoming_adj[dst].append((rel, src))

        # All known node IDs for quick membership check
        self._all_node_ids: set[str] = set()
        for d in (self.blocks_by_id, self.text_units_by_id, self.tables_by_id,
                  self.figures_by_id, self.sections_by_id):
            self._all_node_ids.update(d.keys())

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

    @property
    def edges(self) -> list[dict[str, Any]]:
        return self._raw["edges"]

    def get_outgoing(self, node_id: str) -> list[tuple[str, str]]:
        return self.outgoing_adj.get(node_id, [])

    def get_incoming(self, node_id: str) -> list[tuple[str, str]]:
        return self.incoming_adj.get(node_id, [])

    def get_neighbors(self, node_id: str, max_depth: int = 1) -> set[str]:
        visited: set[str] = set()
        frontier = {node_id}
        for _ in range(max_depth):
            next_frontier: set[str] = set()
            for nid in frontier:
                if nid in visited:
                    continue
                visited.add(nid)
                for _, dst in self.outgoing_adj.get(nid, []):
                    next_frontier.add(dst)
                for _, src in self.incoming_adj.get(nid, []):
                    next_frontier.add(src)
            frontier = next_frontier - visited
        visited.discard(node_id)
        return visited

    def get_node(self, node_id: str) -> Optional[dict[str, Any]]:
        for lookup in (self.blocks_by_id, self.text_units_by_id, self.tables_by_id,
                       self.figures_by_id, self.sections_by_id):
            if node_id in lookup:
                return lookup[node_id]
        return None

    def resolve_reference(self, ref_text: str) -> Optional[str]:
        """Try to resolve a reference string to a Phase 1 node ID."""
        ref = norm_text(ref_text)
        if ref in self._all_node_ids:
            return ref
        # Try common patterns
        for prefix in ("table:", "figure:", "section:", "block:", "text_unit:"):
            candidate = prefix + ref
            if candidate in self._all_node_ids:
                return candidate
        # Try requirement ref
        reqs = extract_requirement_refs(ref)
        if reqs:
            return reqs[0]  # Return the first matched requirement ID
        return None

    def get_block_text(self, block_id: str) -> str:
        blk = self.blocks_by_id.get(block_id)
        return norm_text(blk.get("text", "")) if blk else ""

    def get_section_title(self, section_id: Optional[str]) -> Optional[str]:
        if not section_id:
            return None
        rec = self.sections_by_id.get(section_id)
        return norm_text(rec.get("title")) if rec else None


# ---------------------------------------------------------------------------
# EvidenceUnit (Mod 2+3+11 expanded fields)
# ---------------------------------------------------------------------------

@dataclass
class EvidenceUnit:
    evidence_id: str
    evidence_type: str  # text | table | table_row | figure | image_description
    phase1_node_id: str
    main_content: str
    raw_text: str
    clean_text: str = ""
    normalized_text: str = ""
    section_id: Optional[str] = None
    section_title: Optional[str] = None
    page_indices: list[int] = field(default_factory=list)
    source_block_ids: list[str] = field(default_factory=list)
    previous_block_id: Optional[str] = None
    next_block_id: Optional[str] = None
    outgoing_references: list[dict[str, str]] = field(default_factory=list)
    incoming_references: list[dict[str, str]] = field(default_factory=list)
    direct_phase1_neighbors: list[str] = field(default_factory=list)
    captions: list[str] = field(default_factory=list)
    table_rows: list[dict[str, Any]] = field(default_factory=list)
    image_descriptions: list[str] = field(default_factory=list)
    continuation_context: str = ""
    requirement_refs: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    classification: Optional[str] = None
    scenario_tags: list[dict[str, Any]] = field(default_factory=list)
    formalization_tags: list[dict[str, Any]] = field(default_factory=list)
    concepts: list[dict[str, Any]] = field(default_factory=list)
    relations: list[dict[str, Any]] = field(default_factory=list)
    formal_facts_raw: list[dict[str, Any]] = field(default_factory=list)
    formal_facts_clean: list[dict[str, Any]] = field(default_factory=list)
    quarantined_facts: list[dict[str, Any]] = field(default_factory=list)
    llm_status: str = "not_run"
    llm_error: Optional[str] = None
    # Legacy compat
    image_path: Optional[str] = None
    caption: Optional[str] = None
    extra: dict[str, Any] = field(default_factory=dict)
    context_text: str = ""
    proxy_description: Optional[str] = None

    @property
    def modality(self) -> str:
        """Backward-compat alias for evidence_type."""
        _map = {"table_row": "table", "image_description": "figure"}
        return _map.get(self.evidence_type, self.evidence_type)


# ---------------------------------------------------------------------------
# JsonlWriter
# ---------------------------------------------------------------------------

class JsonlWriter:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.f = self.path.open("w", encoding="utf-8")
        self.count = 0
        self._seen: set[str] = set()

    def write(self, obj: dict[str, Any], unique_key: Optional[str] = None) -> bool:
        if unique_key:
            v = obj.get(unique_key)
            if v is None:
                raise ValueError(f"Missing unique key {unique_key} for {self.path}")
            if str(v) in self._seen:
                return False
            self._seen.add(str(v))
        self.f.write(json.dumps(obj, ensure_ascii=False) + "\n")
        self.count += 1
        return True

    def close(self) -> None:
        self.f.close()


# ---------------------------------------------------------------------------
# Scope / filtering helpers
# ---------------------------------------------------------------------------

def should_include_from_scope(section_id: Optional[str],
                              sections_by_id: dict[str, dict[str, Any]]) -> bool:
    if not section_id:
        return False
    rec = sections_by_id.get(section_id) or {}
    clause_id = norm_text(rec.get("clause_id", ""))
    title = norm_text(rec.get("title", ""))
    sid = norm_text(section_id)
    if clause_id:
        if clause_id.lower().startswith("annex"):
            return True
        m = re.match(r"^(\d+)(?:\.\d+)*$", clause_id)
        if m:
            return int(m.group(1)) >= 1
    return sid.startswith("section:1") or title.lower() == "scope"


def approx_sentence_count(text: str) -> int:
    value = str(text or "").strip()
    if not value:
        return 0
    return max(1, len([p for p in re.split(r"(?<=[.!?])\s+|\n+", value) if p.strip()]))


def text_unit_is_anchor(tu: dict[str, Any], section_title: Optional[str]) -> bool:
    text = norm_text(tu.get("text", ""))
    if not text:
        return False
    haystack = "\n".join(x for x in [text, section_title or ""] if x)
    return bool(
        tu.get("requirement_refs") or approx_sentence_count(text) >= 2
        or len(text) >= 240 or MESSAGE_NAME_RE.search(haystack)
        or TIMER_TOKEN_RE.search(haystack) or RESPONSE_CODE_RE.search(haystack)
        or SECURITY_RE.search(haystack) or STATE_FLOW_RE.search(haystack)
        or MUST_RE.search(haystack) or ERROR_RE.search(haystack)
        or RETRY_RE.search(haystack) or PROPERTY_RE.search(haystack)
    )


def merge_text_units(text_units: list[dict[str, Any]],
                     sections_by_id: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    groups: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    current_section: Optional[str] = None
    current_has_anchor = False

    def flush() -> None:
        nonlocal current, current_section, current_has_anchor
        if current:
            groups.append(current)
        current = []
        current_section = None
        current_has_anchor = False

    for tu in text_units:
        section_id = tu.get("section_id")
        stitle = None
        if section_id:
            rec = sections_by_id.get(section_id)
            stitle = norm_text(rec.get("title")) if rec else None
        is_anchor = text_unit_is_anchor(tu, stitle)
        if current and section_id != current_section:
            flush()
        if is_anchor:
            if current and current_section == section_id and not current_has_anchor:
                current.append(tu)
                current_has_anchor = True
            else:
                flush()
                current = [tu]
                current_section = section_id
                current_has_anchor = True
        else:
            if not current:
                current = [tu]
                current_section = section_id
                current_has_anchor = False
            else:
                current.append(tu)
    flush()

    merged: list[dict[str, Any]] = []
    for group in groups:
        if len(group) == 1:
            merged.append(group[0])
            continue
        first, last = group[0], group[-1]
        all_pages: list[int] = []
        all_blocks: list[str] = []
        all_labels: list[str] = []
        reqs: list[str] = []
        texts: list[str] = []
        for item in group:
            all_pages.extend(int(p) for p in item.get("page_indices", []) if p is not None)
            all_blocks.extend(item.get("block_ids", []))
            all_labels.extend(item.get("artifact_labels", []))
            reqs.extend(item.get("requirement_refs", []))
            txt = norm_text(item.get("text", ""))
            if txt:
                texts.append(txt)
        merged_unit = dict(first)
        merged_unit["text_unit_id"] = f"merged:{first.get('text_unit_id', '')}__{last.get('text_unit_id', '')}"
        merged_unit["page_indices"] = sorted(set(all_pages))
        merged_unit["start_page_index"] = min(all_pages) if all_pages else first.get("start_page_index")
        merged_unit["end_page_index"] = max(all_pages) if all_pages else last.get("end_page_index")
        merged_unit["block_ids"] = unique_keep_order(all_blocks)
        merged_unit["artifact_labels"] = unique_keep_order(all_labels)
        merged_unit["requirement_refs"] = unique_keep_order(reqs)
        merged_unit["text"] = " ".join(texts).strip()
        merged_unit["merged_from_text_unit_ids"] = [str(item.get("text_unit_id", "")) for item in group]
        merged_unit["was_merged"] = True
        merged.append(merged_unit)
    return merged


# ---------------------------------------------------------------------------
# Mod 2+3+11: build_evidence_units from graph neighborhoods
# ---------------------------------------------------------------------------

def _gather_neighborhood_context(graph: Phase1Graph, node_id: str,
                                 block_ids: list[str]) -> dict[str, Any]:
    """Gather graph neighborhood context for an evidence unit."""
    outgoing_refs: list[dict[str, str]] = []
    incoming_refs: list[dict[str, str]] = []
    for rel, dst in graph.get_outgoing(node_id):
        outgoing_refs.append({"relation": rel, "target_id": dst})
    for rel, src in graph.get_incoming(node_id):
        incoming_refs.append({"relation": rel, "source_id": src})
    # Also gather edges for block_ids
    for bid in block_ids:
        for rel, dst in graph.get_outgoing(bid):
            outgoing_refs.append({"relation": rel, "target_id": dst})
        for rel, src in graph.get_incoming(bid):
            incoming_refs.append({"relation": rel, "source_id": src})

    neighbors = graph.get_neighbors(node_id, max_depth=1)
    for bid in block_ids:
        neighbors |= graph.get_neighbors(bid, max_depth=1)

    # Find prev/next blocks via next_block edges
    prev_block_id = None
    next_block_id = None
    for bid in block_ids:
        for rel, src in graph.get_incoming(bid):
            if rel == "next_block":
                prev_block_id = src
                break
        for rel, dst in graph.get_outgoing(bid):
            if rel == "next_block":
                next_block_id = dst
                break

    # Continuation context from neighboring blocks
    continuation_parts: list[str] = []
    if prev_block_id:
        txt = graph.get_block_text(prev_block_id)
        if txt:
            continuation_parts.append(f"PREV_BLOCK: {txt[:800]}")
    if next_block_id:
        txt = graph.get_block_text(next_block_id)
        if txt:
            continuation_parts.append(f"NEXT_BLOCK: {txt[:800]}")

    return {
        "outgoing_references": outgoing_refs,
        "incoming_references": incoming_refs,
        "direct_phase1_neighbors": list(neighbors)[:50],
        "previous_block_id": prev_block_id,
        "next_block_id": next_block_id,
        "continuation_context": "\n".join(continuation_parts),
    }


def _gather_referenced_artifacts(graph: Phase1Graph, node_id: str,
                                 block_ids: list[str],
                                 raw_text: str) -> dict[str, Any]:
    """Gather referenced tables, figures, requirements from graph edges."""
    referenced_tables: list[str] = []
    referenced_figures: list[str] = []
    referenced_reqs: list[str] = []

    all_ids = [node_id] + block_ids
    for nid in all_ids:
        for rel, dst in graph.get_outgoing(nid):
            if rel in ("contains_table", "references_table") and dst not in referenced_tables:
                referenced_tables.append(dst)
            elif rel in ("contains_figure", "references_figure") and dst not in referenced_figures:
                referenced_figures.append(dst)
            elif rel == "mentions_requirement" and dst not in referenced_reqs:
                referenced_reqs.append(dst)

    # Build context snippets from referenced artifacts
    ctx_parts: list[str] = []
    for tid in referenced_tables[:3]:
        tbl = graph.tables_by_id.get(tid)
        if tbl and tbl.get("caption"):
            ctx_parts.append(f"REF_TABLE[{tid}]: {norm_text(tbl['caption'])}")
    for fid in referenced_figures[:3]:
        fig = graph.figures_by_id.get(fid)
        if fig and fig.get("caption"):
            ctx_parts.append(f"REF_FIGURE[{fid}]: {norm_text(fig['caption'])}")

    return {
        "referenced_tables": referenced_tables,
        "referenced_figures": referenced_figures,
        "referenced_reqs": referenced_reqs,
        "artifact_context": "\n".join(ctx_parts),
    }


def build_evidence_units(graph: Phase1Graph) -> list[EvidenceUnit]:
    """Build evidence units with graph neighborhood context (Mod 2+3+11)."""
    sections_by_id = graph.sections_by_id
    raw_text_units = sorted(
        graph.text_units,
        key=lambda x: (x.get("start_page_index", 10**9), x.get("text_unit_id", "")),
    )
    text_units = merge_text_units(raw_text_units, sections_by_id)
    figures = sorted(
        graph.figures,
        key=lambda x: (min(x.get("page_indices", [10**9])), x.get("figure_id", "")),
    )
    tables = sorted(
        graph.tables,
        key=lambda x: (min(x.get("page_indices", [10**9])), x.get("table_id", "")),
    )

    # Text-units by page index for local context
    text_units_by_page: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for tu in text_units:
        for p in tu.get("page_indices", []):
            text_units_by_page[int(p)].append(tu)

    evidence: list[EvidenceUnit] = []

    # --- Text evidence ---
    for idx, tu in enumerate(text_units):
        if not should_include_from_scope(tu.get("section_id"), sections_by_id):
            continue
        tu_id = tu.get("text_unit_id", "")
        section_title = graph.get_section_title(tu.get("section_id"))
        block_ids = list(tu.get("block_ids", []))
        raw = norm_text(tu.get("text", ""))

        # Neighborhood context
        nbr = _gather_neighborhood_context(graph, tu_id, block_ids)
        arts = _gather_referenced_artifacts(graph, tu_id, block_ids, raw)

        # Build context text
        ctx_parts: list[str] = []
        if section_title:
            ctx_parts.append(f"SECTION: {section_title}")
        # Gather text neighbors (prev/next text units)
        for offset in (1,):
            for label, i in (("PREV", idx - offset), ("NEXT", idx + offset)):
                if 0 <= i < len(text_units):
                    txt = norm_text(text_units[i].get("text", ""))[:1200]
                    if txt:
                        ctx_parts.append(f"{label}[{offset}]: {txt}")
        if arts["artifact_context"]:
            ctx_parts.append(arts["artifact_context"])
        if nbr["continuation_context"]:
            ctx_parts.append(nbr["continuation_context"])

        ev = EvidenceUnit(
            evidence_id=f"evidence:text:{tu_id}",
            evidence_type="text",
            phase1_node_id=tu_id,
            main_content=raw,
            raw_text=raw,
            clean_text=raw,
            normalized_text=canonical_slug(raw[:200]),
            section_id=tu.get("section_id"),
            section_title=section_title,
            page_indices=[int(p) for p in tu.get("page_indices", [])],
            source_block_ids=block_ids,
            previous_block_id=nbr["previous_block_id"],
            next_block_id=nbr["next_block_id"],
            outgoing_references=nbr["outgoing_references"],
            incoming_references=nbr["incoming_references"],
            direct_phase1_neighbors=nbr["direct_phase1_neighbors"],
            continuation_context=nbr["continuation_context"],
            requirement_refs=unique_keep_order(
                list(tu.get("requirement_refs", [])) + arts["referenced_reqs"]
            ),
            context_text="\n".join(ctx_parts),
            extra={
                "text_unit_id": tu_id,
                "section_title": section_title,
                "artifact_labels": list(tu.get("artifact_labels", [])),
                "was_merged": bool(tu.get("was_merged", False)),
                "merged_from_text_unit_ids": list(tu.get("merged_from_text_unit_ids", [])),
            },
        )
        evidence.append(ev)

    # --- Figure evidence ---
    for fig in figures:
        if not should_include_from_scope(fig.get("section_id"), sections_by_id):
            continue
        fig_id = fig.get("figure_id", "")
        pages = [int(p) for p in fig.get("page_indices", [])]
        first_page = min(pages) if pages else 0
        section_title = graph.get_section_title(fig.get("section_id"))
        block_ids = list(fig.get("source_block_ids", []))

        detailed_desc = norm_text(fig.get("detailed_description", ""))
        summary_short = norm_text(fig.get("summary_short", ""))
        fig_caption = norm_text(fig.get("caption", ""))
        raw = "\n".join(x for x in [detailed_desc, summary_short, fig_caption] if x)

        nbr = _gather_neighborhood_context(graph, fig_id, block_ids)
        arts = _gather_referenced_artifacts(graph, fig_id, block_ids, raw)

        ctx_parts = []
        if section_title:
            ctx_parts.append(f"SECTION: {section_title}")
        if fig_caption:
            ctx_parts.append(f"CAPTION: {fig_caption}")
        if fig.get("clause_context"):
            ctx_parts.append(f"CLAUSE_CONTEXT: {norm_text(fig['clause_context'])}")
        # Local page text
        local_tus = text_units_by_page.get(first_page, [])[:3]
        local_txt = "\n".join(
            norm_text(u.get("text", ""))[:1200] for u in local_tus if u.get("text")
        )
        if local_txt:
            ctx_parts.append(f"LOCAL_TEXT: {local_txt}")
        if nbr["continuation_context"]:
            ctx_parts.append(nbr["continuation_context"])

        image_descs: list[str] = []
        if detailed_desc:
            image_descs.append(detailed_desc)

        ev = EvidenceUnit(
            evidence_id=f"evidence:figure:{fig_id}",
            evidence_type="figure",
            phase1_node_id=fig_id,
            main_content=raw,
            raw_text=raw,
            clean_text=raw,
            normalized_text=canonical_slug(raw[:200]),
            section_id=fig.get("section_id"),
            section_title=section_title,
            page_indices=pages,
            source_block_ids=block_ids,
            previous_block_id=nbr["previous_block_id"],
            next_block_id=nbr["next_block_id"],
            outgoing_references=nbr["outgoing_references"],
            incoming_references=nbr["incoming_references"],
            direct_phase1_neighbors=nbr["direct_phase1_neighbors"],
            continuation_context=nbr["continuation_context"],
            captions=[fig_caption] if fig_caption else [],
            image_descriptions=image_descs,
            requirement_refs=extract_requirement_refs(raw + "\n" + fig_caption),
            context_text="\n".join(ctx_parts),
            caption=fig.get("caption"),
            image_path=fig.get("image_path"),
            extra={
                "figure_id": fig_id,
                "section_title": section_title,
                "summary_short": fig.get("summary_short"),
                "clause_context": fig.get("clause_context"),
                "from_image_description": bool(fig.get("from_image_description", False)),
            },
        )
        evidence.append(ev)

        # Mod 2: Create separate image_description evidence if there's a detailed description
        if detailed_desc and len(detailed_desc) > 80:
            ev_img = EvidenceUnit(
                evidence_id=f"evidence:image_description:{fig_id}",
                evidence_type="image_description",
                phase1_node_id=fig_id,
                main_content=detailed_desc,
                raw_text=detailed_desc,
                clean_text=detailed_desc,
                normalized_text=canonical_slug(detailed_desc[:200]),
                section_id=fig.get("section_id"),
                section_title=section_title,
                page_indices=pages,
                source_block_ids=block_ids,
                captions=[fig_caption] if fig_caption else [],
                image_descriptions=[detailed_desc],
                requirement_refs=extract_requirement_refs(detailed_desc),
                context_text="\n".join(ctx_parts),
                image_path=fig.get("image_path"),
                extra={"figure_id": fig_id, "section_title": section_title,
                       "is_image_description_unit": True},
            )
            evidence.append(ev_img)

    # --- Table evidence ---
    for tbl in tables:
        if not should_include_from_scope(tbl.get("section_id"), sections_by_id):
            continue
        tbl_id = tbl.get("table_id", "")
        pages = [int(p) for p in tbl.get("page_indices", [])]
        first_page = min(pages) if pages else 0
        section_title = graph.get_section_title(tbl.get("section_id"))
        block_ids = list(tbl.get("source_block_ids", []))

        header = [norm_text(x) for x in tbl.get("header", [])]
        rows = tbl.get("rows", [])
        row_lines = [" | ".join(norm_text(cell) for cell in row.get("cells", [])) for row in rows]
        raw_html_parts = [norm_text(x) for x in tbl.get("raw_html_parts", [])]

        raw_parts: list[str] = []
        if tbl.get("caption"):
            raw_parts.append(norm_text(tbl.get("caption")))
        if header:
            raw_parts.append("HEADER: " + " | ".join(header))
        raw_parts.extend(row_lines[:80])
        if raw_html_parts:
            raw_parts.append("RAW_TABLE_HTML: " + " ".join(raw_html_parts)[:8000])
        raw = "\n".join(x for x in raw_parts if x)

        nbr = _gather_neighborhood_context(graph, tbl_id, block_ids)
        arts = _gather_referenced_artifacts(graph, tbl_id, block_ids, raw)

        ctx_parts = []
        if section_title:
            ctx_parts.append(f"SECTION: {section_title}")
        if tbl.get("caption"):
            ctx_parts.append(f"CAPTION: {norm_text(tbl['caption'])}")
        # Introducing text from nearby text units
        local_tus = text_units_by_page.get(first_page, [])[:3]
        local_txt = "\n".join(
            norm_text(u.get("text", ""))[:1200] for u in local_tus if u.get("text")
        )
        if local_txt:
            ctx_parts.append(f"LOCAL_TEXT: {local_txt}")
        if nbr["continuation_context"]:
            ctx_parts.append(nbr["continuation_context"])

        # Governing requirements from graph neighbors
        gov_reqs = list(arts["referenced_reqs"])
        for rel, dst in graph.get_outgoing(tbl_id):
            if rel == "mentions_requirement" and dst not in gov_reqs:
                gov_reqs.append(dst)

        table_rows_data: list[dict[str, Any]] = []
        for ri, row in enumerate(rows):
            cells = [norm_text(c) for c in row.get("cells", [])]
            table_rows_data.append({"row_index": ri, "cells": cells})

        ev = EvidenceUnit(
            evidence_id=f"evidence:table:{tbl_id}",
            evidence_type="table",
            phase1_node_id=tbl_id,
            main_content=raw,
            raw_text=raw,
            clean_text=raw,
            normalized_text=canonical_slug(raw[:200]),
            section_id=tbl.get("section_id"),
            section_title=section_title,
            page_indices=pages,
            source_block_ids=block_ids,
            previous_block_id=nbr["previous_block_id"],
            next_block_id=nbr["next_block_id"],
            outgoing_references=nbr["outgoing_references"],
            incoming_references=nbr["incoming_references"],
            direct_phase1_neighbors=nbr["direct_phase1_neighbors"],
            continuation_context=nbr["continuation_context"],
            captions=[norm_text(tbl["caption"])] if tbl.get("caption") else [],
            table_rows=table_rows_data,
            requirement_refs=unique_keep_order(
                extract_requirement_refs(raw) + gov_reqs
            ),
            context_text="\n".join(ctx_parts),
            caption=tbl.get("caption"),
            extra={
                "table_id": tbl_id,
                "section_title": section_title,
                "header": header,
                "row_count": len(rows),
                "caption_block_id": tbl.get("caption_block_id"),
            },
        )
        evidence.append(ev)

        # Mod 11: Table rows as first-class evidence units
        if header and len(rows) >= 1:
            for ri, row in enumerate(rows):
                cells = [norm_text(c) for c in row.get("cells", [])]
                if not any(cells):
                    continue
                row_text_parts = []
                for hi, cell in enumerate(cells):
                    h = header[hi] if hi < len(header) else f"col_{hi}"
                    if cell:
                        row_text_parts.append(f"{h}: {cell}")
                row_text = " | ".join(row_text_parts)
                row_ev = EvidenceUnit(
                    evidence_id=f"evidence:table_row:{tbl_id}:row_{ri}",
                    evidence_type="table_row",
                    phase1_node_id=tbl_id,
                    main_content=row_text,
                    raw_text=row_text,
                    clean_text=row_text,
                    normalized_text=canonical_slug(row_text[:200]),
                    section_id=tbl.get("section_id"),
                    section_title=section_title,
                    page_indices=pages,
                    source_block_ids=block_ids,
                    captions=[norm_text(tbl["caption"])] if tbl.get("caption") else [],
                    table_rows=[{"row_index": ri, "cells": cells}],
                    requirement_refs=extract_requirement_refs(row_text),
                    context_text=f"TABLE: {tbl_id}\nHEADER: {' | '.join(header)}"
                                 + (f"\nCAPTION: {norm_text(tbl['caption'])}"
                                    if tbl.get("caption") else ""),
                    extra={
                        "table_id": tbl_id,
                        "row_index": ri,
                        "header": header,
                        "section_title": section_title,
                        "is_table_row_unit": True,
                    },
                )
                evidence.append(row_ev)

    return evidence


# ---------------------------------------------------------------------------
# Deterministic feature extraction (Mod 5: no STATE_NAMES)
# ---------------------------------------------------------------------------

def deterministic_scenario_tags(text: str, section_title: Optional[str]) -> list[dict[str, Any]]:
    haystack = "\n".join(x for x in [section_title or "", text or ""] if x)
    hits = [sc for sc, pats in SCENARIO_PATTERNS.items()
            if any(p.search(haystack) for p in pats)]
    if len(hits) > 1:
        return ([{"tag": h, "confidence": 0.78, "reason": "deterministic scenario keyword match",
                  "source_type": "deterministic"} for h in hits]
                + [{"tag": "multi", "confidence": 0.75,
                    "reason": "multiple scenario markers present",
                    "source_type": "deterministic"}])
    if len(hits) == 1:
        return [{"tag": hits[0], "confidence": 0.82,
                 "reason": "deterministic scenario keyword match",
                 "source_type": "deterministic"}]
    if re.search(r"\bcommon\b", haystack, re.IGNORECASE):
        return [{"tag": "common", "confidence": 0.82, "reason": "explicit common marker",
                 "source_type": "deterministic"}]
    return [{"tag": "common", "confidence": 0.55, "reason": "default shared/common fallback",
             "source_type": "deterministic"}]


def merge_concepts(existing: list[dict[str, Any]], incoming: list[dict[str, Any]],
                   *, source_type: str) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    for item in existing + incoming:
        if not isinstance(item, dict):
            continue
        name = norm_text(item.get("name", ""))
        if not name:
            continue
        key = canonical_slug(name)
        if key not in merged:
            row = dict(item)
            row["name"] = name
            row["aliases"] = unique_keep_order(row.get("aliases", []))
            row["source_type"] = row.get("source_type", source_type)
            merged[key] = row
        else:
            base = merged[key]
            base["aliases"] = unique_keep_order(
                list(base.get("aliases", [])) + list(item.get("aliases", []))
            )
            base["confidence"] = max(
                float(base.get("confidence", 0.0) or 0.0),
                float(item.get("confidence", 0.0) or 0.0),
            )
            base["is_definition"] = bool(base.get("is_definition")) or bool(item.get("is_definition"))
            if base.get("type") == "other" and item.get("type") not in {None, "", "other"}:
                base["type"] = item.get("type")
    return list(merged.values())


def merge_tags(existing: list[dict[str, Any]], incoming: list[dict[str, Any]],
               *, by_value: bool = False) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    for item in existing + incoming:
        if not isinstance(item, dict):
            continue
        tag = norm_text(item.get("tag", ""))
        if not tag:
            continue
        value = norm_text(item.get("value", "")) if by_value else ""
        key = f"{tag}|{value}" if by_value else tag
        if key not in merged:
            row = dict(item)
            row["tag"] = tag
            if by_value and value:
                row["value"] = value
            merged[key] = row
        else:
            merged[key]["confidence"] = max(
                float(merged[key].get("confidence", 0.0) or 0.0),
                float(item.get("confidence", 0.0) or 0.0),
            )
    return list(merged.values())


def extract_deterministic_features(
    text: str, section_title: Optional[str], modality: str, extra: dict[str, Any],
    fsm_store: Optional[FSMStore] = None,
) -> tuple[
    list[dict[str, Any]], list[dict[str, Any]], list[str], str,
    list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]],
]:
    """Extract deterministic features. Mod 5: no hard-coded STATE_NAMES.
    If fsm_store is provided, FSM-known states get boosted confidence."""
    haystack = "\n".join(x for x in [section_title or "", text or ""] if x)
    reqs = extract_requirement_refs(haystack)
    concepts: list[dict[str, Any]] = []
    relations: list[dict[str, Any]] = []
    keywords: list[str] = []
    formal_tags: list[dict[str, Any]] = []
    facts: list[dict[str, Any]] = []
    classification = "explanation"

    if section_title:
        concepts.append({
            "name": section_title, "type": "definition", "aliases": [],
            "is_definition": True, "confidence": 0.7, "source_type": "deterministic",
        })
    for req in reqs:
        concepts.append({
            "name": req, "type": "requirement_topic", "aliases": [],
            "is_definition": False, "confidence": 0.9, "source_type": "deterministic",
        })
        keywords.append(req)

    messages = unique_keep_order(MESSAGE_NAME_RE.findall(haystack))
    for msg in messages:
        concepts.append({
            "name": msg, "type": "message", "aliases": [],
            "is_definition": False, "confidence": 0.82, "source_type": "deterministic",
        })
        keywords.append(msg)
        formal_tags.append({
            "tag": "message_candidate", "value": msg,
            "confidence": 0.82, "source_type": "deterministic",
        })
        facts.append({
            "fact_type": "message", "name": msg, "mode": "unknown",
            "requirement_ids": reqs, "confidence": 0.72, "source_type": "deterministic",
        })

    req_msgs = [m for m in messages if m.endswith("Req")]
    res_msgs = [m for m in messages if m.endswith("Res")]
    for req in req_msgs:
        for res in [r for r in res_msgs if r[:-3] == req[:-3]][:2]:
            facts.append({
                "fact_type": "message_pair", "request": req, "response": res,
                "mode": "unknown", "requirement_ids": reqs,
                "confidence": 0.76, "source_type": "deterministic",
            })
            relations.append({
                "source": req, "target": res, "relation": "has_response",
                "confidence": 0.76, "source_type": "deterministic",
            })

    # Mod 5: discover state-like tokens via regex, boosted by FSM if available
    for term in STATE_LIKE_RE.findall(haystack):
        fsm_known = fsm_store is not None and fsm_store.is_known_state(term)
        is_state_like = (
            fsm_known
            or term.endswith(("Loop", "Setup", "Discovery", "Delivery", "Stop",
                              "Authorization", "Selection", "Exchange", "Check", "Charge"))
            or "_" in term
        )
        if is_state_like:
            # FSM-known states get high confidence; regex-only get lower
            concept_conf = 0.98 if fsm_known else 0.72
            tag_conf = 0.97 if fsm_known else 0.68
            fact_conf = 0.96 if fsm_known else 0.60
            concept_type = "state" if fsm_known else "protocol_object"
            fact_mode = fsm_store.get_mode_for_state(term) if fsm_known else "unknown"
            concepts.append({
                "name": term, "type": concept_type, "aliases": [],
                "is_definition": fsm_known, "confidence": concept_conf,
                "source_type": "fsm_diagram" if fsm_known else "deterministic",
            })
            keywords.append(term)
            formal_tags.append({
                "tag": "state_candidate", "value": term,
                "confidence": tag_conf,
                "source_type": "fsm_diagram" if fsm_known else "deterministic",
            })
            facts.append({
                "fact_type": "state_candidate", "state": term, "name": term,
                "mode": fact_mode, "requirement_ids": reqs,
                "confidence": fact_conf,
                "source_type": "fsm_diagram" if fsm_known else "deterministic",
            })

    for tok in FIELD_TERM_RE.findall(haystack):
        if len(tok) >= 3:
            concepts.append({
                "name": tok,
                "type": "identifier" if tok.endswith("ID") else "field",
                "aliases": [], "is_definition": False,
                "confidence": 0.64, "source_type": "deterministic",
            })

    if TIMER_TOKEN_RE.search(haystack):
        classification = "timing_rule"
        formal_tags.append({
            "tag": "timer_candidate", "value": "timer/timeout",
            "confidence": 0.8, "source_type": "deterministic",
        })
        for m in TIMER_TOKEN_RE.finditer(haystack):
            val = norm_text(m.group(0))
            keywords.append(val)
            concepts.append({
                "name": val, "type": "timer", "aliases": [],
                "is_definition": False, "confidence": 0.70, "source_type": "deterministic",
            })
            facts.append({
                "fact_type": "timer", "name": val, "timer": val, "mode": "unknown",
                "requirement_ids": reqs, "confidence": 0.55, "source_type": "deterministic",
            })

    if RESPONSE_CODE_RE.search(haystack):
        formal_tags.append({
            "tag": "response_code_candidate", "value": "ResponseCode",
            "confidence": 0.8, "source_type": "deterministic",
        })
        concepts.append({
            "name": "ResponseCode", "type": "response_code", "aliases": [],
            "is_definition": False, "confidence": 0.8, "source_type": "deterministic",
        })
        for m in RESPONSE_CODE_RE.finditer(haystack):
            val = norm_text(m.group(0))
            facts.append({
                "fact_type": "response_code_rule", "response_code": val, "name": val,
                "mode": "unknown", "requirement_ids": reqs,
                "confidence": 0.58, "source_type": "deterministic",
            })

    if SECURITY_RE.search(haystack):
        formal_tags.append({
            "tag": "security_rule_candidate", "value": "security constraint",
            "confidence": 0.74, "source_type": "deterministic",
        })
        classification = "security_note"

    if ERROR_RE.search(haystack):
        formal_tags.append({
            "tag": "error_rule_candidate", "value": "error handling",
            "confidence": 0.84, "source_type": "deterministic",
        })
        classification = "requirement"

    if RETRY_RE.search(haystack):
        formal_tags.append({
            "tag": "retry_rule_candidate", "value": "retry/retransmit",
            "confidence": 0.76, "source_type": "deterministic",
        })

    if PROPERTY_RE.search(haystack):
        formal_tags.append({
            "tag": "property_candidate", "value": "temporal/invariant cue",
            "confidence": 0.72, "source_type": "deterministic",
        })

    if STATE_FLOW_RE.search(haystack):
        formal_tags.append({
            "tag": "transition_candidate", "value": "state/sequence flow",
            "confidence": 0.72, "source_type": "deterministic",
        })
        classification = "state_flow"

    if modality == "table" and any(
        TABLE_HEADER_KEY_RE.search(str(h)) for h in extra.get("header", [])
    ):
        formal_tags.append({
            "tag": "field_constraint_candidate", "value": "table header semantics",
            "confidence": 0.77, "source_type": "deterministic",
        })
        classification = "table_description"

    if modality == "figure":
        classification = "figure_description"
    elif MUST_RE.search(haystack):
        classification = "requirement"

    return (
        merge_concepts([], concepts, source_type="deterministic"),
        relations,
        unique_keep_order(keywords),
        classification,
        deterministic_scenario_tags(text, section_title),
        formal_tags,
        facts,
    )


# ---------------------------------------------------------------------------
# Prompt / LLM helpers
# ---------------------------------------------------------------------------

def make_prompt_payload(ev: EvidenceUnit, max_input_chars: int) -> str:
    parts = [f"EVIDENCE_ID: {ev.evidence_id}", f"MODALITY: {ev.evidence_type}"]
    if ev.section_title:
        parts.append(f"SECTION_TITLE: {ev.section_title}")
    elif ev.extra.get("section_title"):
        parts.append(f"SECTION_TITLE: {ev.extra['section_title']}")
    if ev.caption:
        parts.append(f"CAPTION: {norm_text(ev.caption)}")
    if ev.requirement_refs:
        parts.append(f"REQUIREMENT_REFS: {', '.join(ev.requirement_refs)}")
    if ev.context_text:
        parts.append(f"CONTEXT:\n{ev.context_text}")
    # Neighborhood context
    if ev.outgoing_references:
        refs_txt = "; ".join(
            f"{r['relation']} -> {r['target_id']}" for r in ev.outgoing_references[:10]
        )
        parts.append(f"GRAPH_OUTGOING: {refs_txt}")
    if ev.incoming_references:
        refs_txt = "; ".join(
            f"{r['source_id']} -> {r['relation']}" for r in ev.incoming_references[:10]
        )
        parts.append(f"GRAPH_INCOMING: {refs_txt}")
    if ev.continuation_context:
        parts.append(f"CONTINUATION:\n{ev.continuation_context}")
    if ev.raw_text:
        parts.append(f"RAW_EVIDENCE:\n{ev.raw_text[:max_input_chars]}")
    return "\n\n".join(parts)


def apply_parsed_enrichment(ev: EvidenceUnit, parsed: dict[str, Any]) -> None:
    ev.proxy_description = norm_text(parsed.get("proxy_description", "")) or ev.proxy_description
    ev.classification = norm_text(parsed.get("classification", "")) or ev.classification
    ev.keywords = unique_keep_order(list(ev.keywords) + list(parsed.get("keywords", []) or []))
    ev.concepts = merge_concepts(
        ev.concepts, list(parsed.get("concepts", []) or []), source_type="llm"
    )
    for rel in list(parsed.get("relations", []) or []):
        if (isinstance(rel, dict) and norm_text(rel.get("source", ""))
                and norm_text(rel.get("target", "")) and norm_text(rel.get("relation", ""))):
            row = dict(rel)
            row["source_type"] = row.get("source_type", "llm")
            # Mod 7: validate relation name
            row["relation"] = _validate_relation_name(row["relation"])
            ev.relations.append(row)
    ev.scenario_tags = merge_tags(
        ev.scenario_tags, list(parsed.get("scenario_tags", []) or []), by_value=False
    )
    ev.formalization_tags = merge_tags(
        ev.formalization_tags, list(parsed.get("formalization_tags", []) or []), by_value=True
    )
    for fact in list(parsed.get("formal_facts", []) or []):
        if isinstance(fact, dict):
            row = dict(fact)
            row["source_type"] = row.get("source_type", "llm")
            ev.formal_facts_raw.append(row)


# ---------------------------------------------------------------------------
# Cache
# ---------------------------------------------------------------------------

def cache_key_for_evidence(ev: EvidenceUnit, prompt_version: str) -> str:
    blob = json.dumps({
        "prompt_version": prompt_version,
        "evidence_id": ev.evidence_id,
        "modality": ev.evidence_type,
        "raw_text": ev.raw_text,
        "caption": ev.caption,
        "context_text": ev.context_text,
        "requirement_refs": ev.requirement_refs,
    }, ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(blob.encode("utf-8")).hexdigest()


def load_cache(cache_dir: Path, key: str) -> Optional[dict[str, Any]]:
    path = cache_dir / f"{key}.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def save_cache(cache_dir: Path, key: str, payload: dict[str, Any]) -> None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / f"{key}.json"
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


# ---------------------------------------------------------------------------
# LLM call routing
# ---------------------------------------------------------------------------

def should_call_llm(
    ev: EvidenceUnit, *,
    use_llm_for_text: bool, use_llm_for_tables: bool, use_vlm_for_figures: bool,
    client: Optional[OpenAICompatClient],
) -> tuple[bool, str, list[str]]:
    if client is None:
        return False, TEXT_ENRICHMENT_PROMPT, []
    mod = ev.modality
    if mod == "text" and use_llm_for_text:
        return True, TEXT_ENRICHMENT_PROMPT, []
    if mod == "table" and use_llm_for_tables:
        return True, TABLE_ENRICHMENT_PROMPT, []
    if mod == "figure" and use_vlm_for_figures:
        return True, FIGURE_ENRICHMENT_PROMPT, ([ev.image_path] if ev.image_path else [])
    return False, TEXT_ENRICHMENT_PROMPT, []


def process_one_evidence(
    idx: int, total: int, ev: EvidenceUnit,
    client: Optional[OpenAICompatClient], *,
    use_llm_for_text: bool, use_llm_for_tables: bool, use_vlm_for_figures: bool,
    cache_dir: Path, resume: bool,
    max_output_tokens: int, max_input_chars: int,
    prompt_version: str,
    fsm_store: Optional[FSMStore] = None,
    graph: Optional[Phase1Graph] = None,
) -> EvidenceUnit:
    section_title = ev.section_title or ev.extra.get("section_title")
    det = extract_deterministic_features(
        ev.raw_text + "\n" + (ev.caption or ""),
        section_title, ev.modality, ev.extra,
        fsm_store=fsm_store,
    )
    det_concepts, det_relations, det_keywords, det_classification, det_scenarios, det_formal, det_facts = det

    ev.concepts = merge_concepts(ev.concepts, det_concepts, source_type="deterministic")
    ev.relations.extend(det_relations)
    ev.keywords = unique_keep_order(list(ev.keywords) + det_keywords + ev.requirement_refs)
    ev.classification = ev.classification or det_classification
    ev.scenario_tags = merge_tags(ev.scenario_tags, det_scenarios, by_value=False)
    ev.formalization_tags = merge_tags(ev.formalization_tags, det_formal, by_value=True)
    ev.formal_facts_raw.extend(det_facts)

    call, system_prompt, image_paths = should_call_llm(
        ev, use_llm_for_text=use_llm_for_text,
        use_llm_for_tables=use_llm_for_tables,
        use_vlm_for_figures=use_vlm_for_figures,
        client=client,
    )
    if not call:
        ev.llm_status = "skipped"
        return ev

    key = cache_key_for_evidence(ev, prompt_version)
    def _validate_and_apply(raw_parsed: dict[str, Any]) -> None:
        """Validate LLM output then apply enrichment; quarantine rejects."""
        if graph is not None:
            validated, quarantined = validate_llm_output(
                raw_parsed, ev, graph, ALLOWED_RELATIONS,
            )
            apply_parsed_enrichment(ev, validated)
            ev.quarantined_facts.extend(quarantined)
        else:
            # No graph available -- apply without validation (fallback)
            apply_parsed_enrichment(ev, raw_parsed)

    if resume:
        cached = load_cache(cache_dir, key)
        if cached and cached.get("status") == "ok":
            _validate_and_apply(cached.get("parsed", {}) or {})
            ev.llm_status = "cached"
            return ev

    try:
        parsed = (
            client.chat_json(
                system_prompt,
                make_prompt_payload(ev, max_input_chars),
                image_paths=image_paths,
                max_tokens=max_output_tokens,
            )
            if client else {}
        )
        _validate_and_apply(parsed)
        ev.llm_status = "ok"
        save_cache(cache_dir, key, {
            "status": "ok", "evidence_id": ev.evidence_id, "parsed": parsed,
        })
    except Exception as exc:
        ev.llm_status = "error"
        ev.llm_error = str(exc)
        save_cache(cache_dir, key, {
            "status": "error", "evidence_id": ev.evidence_id, "error": str(exc),
        })
    return ev


def enrich_evidence(
    evidence: list[EvidenceUnit],
    client: Optional[OpenAICompatClient], *,
    use_llm_for_text: bool, use_llm_for_tables: bool, use_vlm_for_figures: bool,
    concurrency: int, cache_dir: Path, resume: bool,
    max_output_tokens: int, max_input_chars: int,
    verbose: bool, failure_log_path: Path,
    fsm_store: Optional[FSMStore] = None,
    graph: Optional[Phase1Graph] = None,
) -> None:
    prompt_version = "phase2_graph_aware_v2_2026_05_01"
    total = len(evidence)
    failure_log_path.parent.mkdir(parents=True, exist_ok=True)
    if failure_log_path.exists():
        failure_log_path.unlink()

    kwargs = dict(
        use_llm_for_text=use_llm_for_text,
        use_llm_for_tables=use_llm_for_tables,
        use_vlm_for_figures=use_vlm_for_figures,
        cache_dir=cache_dir, resume=resume,
        max_output_tokens=max_output_tokens,
        max_input_chars=max_input_chars,
        prompt_version=prompt_version,
        fsm_store=fsm_store,
        graph=graph,
    )

    def _log_failure(idx: int, eid: str, error: str) -> None:
        with failure_log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"evidence_index": idx, "evidence_id": eid,
                                "error": error}, ensure_ascii=False) + "\n")

    if concurrency <= 1:
        for idx, ev in enumerate(evidence, start=1):
            evidence[idx - 1] = process_one_evidence(idx, total, ev, client, **kwargs)
            result = evidence[idx - 1]
            if verbose:
                msg = f"[Phase 2] {idx}/{total} {result.llm_status} | {result.evidence_id}"
                if result.llm_error:
                    msg += f" | {result.llm_error}"
                print(msg, flush=True)
            if result.llm_status == "error":
                _log_failure(idx, result.evidence_id, result.llm_error or "")
        return

    results: dict[int, EvidenceUnit] = {}
    with ThreadPoolExecutor(max_workers=max(1, concurrency)) as ex:
        futures = {
            ex.submit(process_one_evidence, idx, total, ev, client, **kwargs): idx
            for idx, ev in enumerate(evidence, start=1)
        }
        completed = 0
        for fut in as_completed(futures):
            idx = futures[fut]
            completed += 1
            try:
                ev = fut.result()
                results[idx] = ev
                if verbose:
                    msg = (f"[Phase 2] done {completed}/{total} | evidence {idx}/{total} "
                           f"{ev.llm_status} | {ev.evidence_id}")
                    if ev.llm_error:
                        msg += f" | {ev.llm_error}"
                    print(msg, flush=True)
                if ev.llm_status == "error":
                    _log_failure(idx, ev.evidence_id, ev.llm_error or "")
            except Exception as exc:
                _log_failure(idx, f"index:{idx}", str(exc))
    for idx in sorted(results):
        evidence[idx - 1] = results[idx]


# ---------------------------------------------------------------------------
# Fact cleaning / quarantine (Mod 10 integrated)
# ---------------------------------------------------------------------------

def normalize_fact_type(value: Any) -> str:
    ft = norm_text(value).lower().replace(" ", "_").replace("-", "_")
    return ft if ft in FORMAL_FACT_TYPES else "needs_review"


def fact_primary_name(fact: dict[str, Any]) -> str:
    for key in ("name", "message", "request", "response", "state",
                "source_state", "target_state", "timer", "response_code",
                "field", "value"):
        val = norm_text(fact.get(key, ""))
        if val:
            return val
    return ""


def is_generic_name(value: str) -> bool:
    return norm_text(value).lower() in GENERIC_BAD_NAMES


def infer_mode(fact: dict[str, Any], ev: EvidenceUnit) -> str:
    mode = norm_text(fact.get("mode", ""))
    if mode in {"common", "AC", "DC", "WPT", "ACDP", "multi"}:
        return mode
    tags = [norm_text(t.get("tag")) for t in ev.scenario_tags if isinstance(t, dict)]
    return "multi" if "multi" in tags else tags[0] if tags else "unknown"


def clean_one_fact(
    raw: dict[str, Any], ev: EvidenceUnit, ordinal: int
) -> tuple[Optional[dict[str, Any]], Optional[dict[str, Any]]]:
    fact = dict(raw)
    fact["fact_type"] = normalize_fact_type(fact.get("fact_type"))
    fact["mode"] = infer_mode(fact, ev)
    fact["source_evidence_ids"] = unique_keep_order(
        list(fact.get("source_evidence_ids", []) or []) + [ev.evidence_id]
    )
    fact["requirement_ids"] = unique_keep_order(
        list(fact.get("requirement_ids", []) or []) + ev.requirement_refs
    )
    fact["confidence"] = float(fact.get("confidence", 0.5) or 0.5)
    fact["source_type"] = fact.get("source_type", "unknown")

    reasons: list[str] = []
    ft = fact["fact_type"]
    primary = fact_primary_name(fact)

    if ft == "needs_review":
        reasons.append("unknown_fact_type")
    if ft == "irrelevant":
        reasons.append("marked_irrelevant")
    if primary and is_generic_name(primary):
        reasons.append("generic_primary_name")
    if ft == "message" and is_generic_name(
        norm_text(fact.get("name") or fact.get("message") or "")
    ):
        reasons.append("generic_message_name")
    if ft == "message_pair":
        req = norm_text(fact.get("request", ""))
        res = norm_text(fact.get("response", ""))
        if not req or not res:
            reasons.append("missing_request_or_response")
        if is_generic_name(req) or is_generic_name(res):
            reasons.append("generic_request_or_response")
    if ft in {"timer", "timeout_rule"}:
        timer = norm_text(fact.get("timer") or fact.get("name") or "")
        if not timer or is_generic_name(timer):
            reasons.append("generic_timer")
    if ft in {"field_constraint", "enum_value", "table_row_fact"}:
        fld = norm_text(fact.get("field") or fact.get("name") or "")
        if not fld or is_generic_name(fld):
            reasons.append("missing_or_generic_field")
    if ft == "response_code_rule":
        rc = norm_text(fact.get("response_code") or fact.get("name") or "")
        if not rc or is_generic_name(rc):
            reasons.append("missing_or_generic_response_code")
    if fact["confidence"] < 0.35:
        reasons.append("low_confidence")

    if reasons:
        q = dict(fact)
        q["quarantine_reasons"] = unique_keep_order(reasons)
        q["evidence_id"] = ev.evidence_id
        return None, q

    fid_blob = json.dumps(
        {"ev": ev.evidence_id, "ordinal": ordinal, "fact": fact},
        ensure_ascii=False, sort_keys=True,
    )
    fact["fact_id"] = "fact:" + hashlib.sha1(fid_blob.encode("utf-8")).hexdigest()[:16]
    return fact, None


def clean_formal_facts(
    evidence: list[EvidenceUnit],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    clean: list[dict[str, Any]] = []
    quarantined: list[dict[str, Any]] = []
    seen: set[str] = set()
    for ev in evidence:
        ev.formal_facts_clean = []
        ev.quarantined_facts = []
        for i, raw in enumerate(ev.formal_facts_raw, start=1):
            if not isinstance(raw, dict):
                continue
            f, q = clean_one_fact(raw, ev, i)
            if q is not None:
                ev.quarantined_facts.append(q)
                quarantined.append(q)
                continue
            assert f is not None
            dedup_key = json.dumps(
                {k: v for k, v in f.items() if k not in {"fact_id", "confidence", "evidence_quote"}},
                ensure_ascii=False, sort_keys=True,
            )
            if dedup_key in seen:
                continue
            seen.add(dedup_key)
            ev.formal_facts_clean.append(f)
            clean.append(f)
    return clean, quarantined


# ---------------------------------------------------------------------------
# Mod 10: Post-LLM validation + quarantine
# ---------------------------------------------------------------------------

def validate_llm_output(
    parsed: dict[str, Any], ev: EvidenceUnit,
    graph: Phase1Graph, allowed_relations: set[str],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Validate LLM output; return (validated_parsed, quarantined_items)."""
    validated = dict(parsed)
    quarantined: list[dict[str, Any]] = []

    # Validate relations
    valid_rels: list[dict[str, Any]] = []
    for rel in list(parsed.get("relations", []) or []):
        if not isinstance(rel, dict):
            continue
        rel_name = norm_text(rel.get("relation", ""))
        src_name = norm_text(rel.get("source", ""))
        tgt_name = norm_text(rel.get("target", ""))
        reasons: list[str] = []

        if not src_name or not tgt_name:
            reasons.append("missing_source_or_target")
        if rel_name and rel_name.lower().replace(" ", "_").replace("-", "_") not in allowed_relations:
            rel["original_relation"] = rel_name
            rel["relation"] = "candidate_relation"
            reasons.append("relation_not_in_ontology")

        conf = float(rel.get("confidence", 0.5) or 0.5)
        if conf < 0.35:
            reasons.append("low_confidence")

        if reasons:
            q = dict(rel)
            q["quarantine_reasons"] = reasons
            q["evidence_id"] = ev.evidence_id
            q["quarantine_type"] = "relation"
            quarantined.append(q)
        else:
            valid_rels.append(rel)
    validated["relations"] = valid_rels

    # Validate concepts -- check that entity names appear plausible
    valid_concepts: list[dict[str, Any]] = []
    for concept in list(parsed.get("concepts", []) or []):
        if not isinstance(concept, dict):
            continue
        name = norm_text(concept.get("name", ""))
        if not name:
            continue
        conf = float(concept.get("confidence", 0.5) or 0.5)
        if conf < 0.35:
            q = dict(concept)
            q["quarantine_reasons"] = ["low_confidence"]
            q["evidence_id"] = ev.evidence_id
            q["quarantine_type"] = "concept"
            quarantined.append(q)
        elif is_generic_name(name):
            q = dict(concept)
            q["quarantine_reasons"] = ["generic_name"]
            q["evidence_id"] = ev.evidence_id
            q["quarantine_type"] = "concept"
            quarantined.append(q)
        else:
            valid_concepts.append(concept)
    validated["concepts"] = valid_concepts

    # Validate formal facts
    valid_facts: list[dict[str, Any]] = []
    for fact in list(parsed.get("formal_facts", []) or []):
        if not isinstance(fact, dict):
            continue
        ft = norm_text(fact.get("fact_type", "")).lower().replace(" ", "_").replace("-", "_")
        reasons = []
        if ft and ft not in FORMAL_FACT_TYPES:
            reasons.append("unknown_fact_type")
        conf = float(fact.get("confidence", 0.5) or 0.5)
        if conf < 0.35:
            reasons.append("low_confidence")

        # Check that referenced requirement/table/figure/section IDs are resolvable
        for rid in list(fact.get("requirement_ids", []) or []):
            if rid and not REQ_RE.search(rid):
                reasons.append(f"unresolvable_requirement:{rid}")
                break

        if reasons:
            q = dict(fact)
            q["quarantine_reasons"] = reasons
            q["evidence_id"] = ev.evidence_id
            q["quarantine_type"] = "formal_fact"
            quarantined.append(q)
        else:
            valid_facts.append(fact)
    validated["formal_facts"] = valid_facts

    return validated, quarantined


# ---------------------------------------------------------------------------
# Mod 6: Stronger entity canonicalization
# ---------------------------------------------------------------------------

@dataclass
class CanonicalEntity:
    entity_id: str
    canonical_name: str
    canonical_slug: str
    entity_type: str
    aliases: list[str] = field(default_factory=list)
    surface_forms: list[str] = field(default_factory=list)
    source_evidence_ids: list[str] = field(default_factory=list)
    confidence: float = 0.0


def _extract_paren_abbreviations(name: str) -> list[str]:
    """Extract parenthetical abbreviations: 'Power Delivery (PD)' -> ['PD']."""
    m = PAREN_ABBREV_RE.match(name.strip())
    if m:
        return [m.group(2)]
    return []


# ---------------------------------------------------------------------------
# Canonicalization safety helpers
# ---------------------------------------------------------------------------

# Entity type compatibility matrix for merging.
# Types in the same group can merge; cross-group merges are blocked.
_TYPE_COMPAT_GROUPS: dict[str, int] = {
    "message": 1, "actor": 2, "state": 3, "timer": 4,
    "response_code": 5, "field": 6, "certificate": 7,
    "identifier": 8, "session": 9, "scenario": 10,
    "security": 11, "authorization": 12,
    "protocol_object": 13, "requirement_topic": 14,
    "acronym": 0, "definition": 0, "other": 0,  # group 0 = compatible with anything
}

# Suffixes that distinguish distinct protocol entities.
_DISTINGUISHING_SUFFIXES = re.compile(
    r"(Req|Res|Entry|Setup|List|Schedule|Map|Loop|Table|Status|"
    r"Discovery|Installation|Update|Selection|Presentation|Processing)$"
)


def _types_compatible(type_a: str, type_b: str) -> bool:
    """Check if two entity types are safe to merge."""
    ga = _TYPE_COMPAT_GROUPS.get(type_a, 0)
    gb = _TYPE_COMPAT_GROUPS.get(type_b, 0)
    if ga == 0 or gb == 0:
        return True  # "other"/"acronym"/"definition" are flexible
    return ga == gb


def _dominant_type(entries: list[tuple[str, str, str, float]]) -> str:
    """Get the most common non-other entity type from surface form entries."""
    type_counts = Counter(etype for _, etype, _, _ in entries)
    for t, _ in type_counts.most_common():
        if t != "other":
            return t
    return "other"


def _has_distinguishing_suffix(name: str) -> Optional[str]:
    """Return the suffix if the name ends with a distinguishing protocol suffix."""
    m = _DISTINGUISHING_SUFFIXES.search(name)
    return m.group(1) if m else None


def canonicalize_entities(
    evidence: list[EvidenceUnit], graph: Phase1Graph,
) -> tuple[dict[str, CanonicalEntity], dict[str, str], list[dict[str, Any]]]:
    """Global entity canonicalization (Mod 6, conservative).

    Returns:
        canonical_map: entity_id -> CanonicalEntity
        alias_map: normalized_key -> entity_id
        audit_log: list of merge audit records for canonicalization_audit.jsonl
    """
    # Collect all surface forms from all evidence
    surface_forms: dict[str, list[tuple[str, str, str, float]]] = defaultdict(list)
    # key = normalized_key, value = list of (original_name, entity_type, evidence_id, confidence)

    for ev in evidence:
        for concept in ev.concepts:
            if not isinstance(concept, dict):
                continue
            name = norm_text(concept.get("name", ""))
            if not name or is_generic_name(name):
                continue
            nk = _normalize_key(name)
            etype = norm_text(concept.get("type", "other"))
            conf = float(concept.get("confidence", 0.5) or 0.5)
            surface_forms[nk].append((name, etype, ev.evidence_id, conf))
            # Also index aliases
            for alias in concept.get("aliases", []) or []:
                alias_t = norm_text(alias)
                if alias_t and not is_generic_name(alias_t):
                    ank = _normalize_key(alias_t)
                    surface_forms[ank].append((alias_t, etype, ev.evidence_id, conf))
            # Parenthetical abbreviation extraction
            for abbr in _extract_paren_abbreviations(name):
                ank = _normalize_key(abbr)
                surface_forms[ank].append((abbr, etype, ev.evidence_id, conf))

    # Build union-find for merging keys that should be the same entity
    parent: dict[str, str] = {}
    merge_reasons: dict[tuple[str, str], str] = {}  # (a, b) -> reason

    def find(x: str) -> str:
        while parent.get(x, x) != x:
            parent[x] = parent.get(parent[x], parent[x])
            x = parent[x]
        return x

    def _safe_union(a: str, b: str, reason: str) -> bool:
        """Union a and b only if their dominant entity types are compatible
        and their distinguishing suffixes match (or at least one has none)."""
        ra, rb = find(a), find(b)
        if ra == rb:
            return False  # already merged
        type_a = _dominant_type(surface_forms.get(a, []))
        type_b = _dominant_type(surface_forms.get(b, []))
        if not _types_compatible(type_a, type_b):
            return False  # cross-type merge blocked

        # Suffix guard: AuthorizationReq != Authorization
        rep_a = surface_forms[a][0][0] if surface_forms.get(a) else ""
        rep_b = surface_forms[b][0][0] if surface_forms.get(b) else ""
        suf_a = _has_distinguishing_suffix(rep_a)
        suf_b = _has_distinguishing_suffix(rep_b)
        if suf_a and suf_b and suf_a != suf_b:
            return False  # different distinguishing suffixes
        if (suf_a and not suf_b) or (suf_b and not suf_a):
            # One has suffix, other doesn't: e.g. Authorization vs AuthorizationReq
            # Block merge -- these are distinct protocol entities
            return False

        parent[rb] = ra
        merge_reasons[(a, b)] = reason
        return True

    all_keys = list(surface_forms.keys())
    for nk in all_keys:
        parent.setdefault(nk, nk)

    # CamelCase merge -- STRICTER: require identical sorted token tuples
    # AND same token count (so EVPowerSchedule won't merge with PowerSchedule)
    camel_index: dict[str, list[tuple[str, int]]] = defaultdict(list)
    for nk in all_keys:
        rep = surface_forms[nk][0][0]
        tokens = tuple(sorted(_camel_split(rep)))
        if len(tokens) >= 2:
            tk = "|".join(tokens)
            camel_index[tk].append((nk, len(tokens)))

    for _tk, group in camel_index.items():
        if len(group) > 1:
            # Only merge entries with the same token count
            by_count: dict[int, list[str]] = defaultdict(list)
            for nk, tc in group:
                by_count[tc].append(nk)
            for _tc, same_count_group in by_count.items():
                if len(same_count_group) > 1:
                    for g in same_count_group[1:]:
                        _safe_union(same_count_group[0], g, "camelcase")

    # Merge via parenthetical abbreviations (transitive closure)
    for nk, entries in surface_forms.items():
        for name, _, _, _ in entries:
            for abbr in _extract_paren_abbreviations(name):
                ank = _normalize_key(abbr)
                if ank in surface_forms:
                    _safe_union(nk, ank, "abbreviation")

    # Build canonical entities from groups
    groups: dict[str, list[str]] = defaultdict(list)
    for nk in all_keys:
        groups[find(nk)].append(nk)

    canonical_map: dict[str, CanonicalEntity] = {}
    alias_map: dict[str, str] = {}
    audit_log: list[dict[str, Any]] = []

    for root, members in groups.items():
        # Collect all surface forms for this group
        all_names: list[str] = []
        all_types: list[str] = []
        all_ev_ids: list[str] = []
        max_conf = 0.0
        for nk in members:
            for name, etype, eid, conf in surface_forms[nk]:
                all_names.append(name)
                all_types.append(etype)
                all_ev_ids.append(eid)
                max_conf = max(max_conf, conf)

        # Pick canonical name: prefer longest, most specific
        name_counts = Counter(all_names)
        canonical_name = max(name_counts.keys(), key=lambda n: (name_counts[n], len(n)))

        # Pick entity type: prefer non-"other"
        type_counts = Counter(all_types)
        entity_type = "other"
        for t, _ in type_counts.most_common():
            if t != "other":
                entity_type = t
                break
        if entity_type == "other" and type_counts:
            entity_type = type_counts.most_common(1)[0][0]

        slug = canonical_slug(canonical_name)
        entity_id = f"entity:{exact_id_part(canonical_name)}"

        aliases = unique_keep_order(
            [n for n in all_names if n != canonical_name]
        )

        # Determine merge reason(s) and risk level for audit
        reasons_for_group: list[str] = []
        for a, b in merge_reasons:
            if find(a) == root or find(b) == root:
                reasons_for_group.append(merge_reasons[(a, b)])
        unique_types = set(all_types) - {"other"}
        risk = "low"
        if len(unique_types) > 1:
            risk = "high"
        elif len(set(len(_camel_split(n)) for n in set(all_names))) > 1:
            risk = "medium"

        if len(members) > 1:
            audit_log.append({
                "canonical_entity": canonical_name,
                "entity_id": entity_id,
                "surface_forms": unique_keep_order(all_names),
                "member_count": len(members),
                "merge_reasons": unique_keep_order(reasons_for_group) or ["exact_normalization"],
                "entity_types_seen": unique_keep_order(all_types),
                "confidence": max_conf,
                "risk": risk,
            })

        ce = CanonicalEntity(
            entity_id=entity_id,
            canonical_name=canonical_name,
            canonical_slug=slug,
            entity_type=entity_type,
            aliases=aliases,
            surface_forms=unique_keep_order(all_names),
            source_evidence_ids=unique_keep_order(all_ev_ids),
            confidence=max_conf,
        )
        canonical_map[entity_id] = ce
        for nk in members:
            alias_map[nk] = entity_id

    return canonical_map, alias_map, audit_log


# ---------------------------------------------------------------------------
# Concept graph (semantic layer)
# ---------------------------------------------------------------------------

def build_concept_graph(
    evidence: list[EvidenceUnit],
    canonical_map: dict[str, CanonicalEntity],
    alias_map: dict[str, str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Build semantic concept graph with canonical entities."""
    concept_nodes: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, Any]] = []
    edge_seen: set[str] = set()

    def concept_id_for(name: str) -> str:
        nk = _normalize_key(name)
        eid = alias_map.get(nk)
        if eid:
            return eid
        return f"entity:{exact_id_part(name)}"

    def add_edge(src: str, rel: str, dst: str, **props: Any) -> None:
        key = json.dumps({"s": src, "r": rel, "d": dst}, sort_keys=True)
        if key in edge_seen:
            return
        edge_seen.add(key)
        row: dict[str, Any] = {"src": src, "rel": rel, "dst": dst}
        if props:
            row.update(props)
        edges.append(row)

    for ev in evidence:
        ev_node = ev.evidence_id

        if ev.section_id:
            add_edge(ev.section_id, "contains_evidence", ev_node,
                     source_type="derived")

        for st in ev.scenario_tags:
            tag = norm_text(st.get("tag", ""))
            if not tag:
                continue
            cid = f"entity:scenario:{tag}"
            concept_nodes.setdefault(cid, {
                "concept_id": cid, "name": tag, "type": "scenario",
                "aliases": [], "source_evidence_ids": [], "definition_evidence_ids": [],
            })
            concept_nodes[cid]["source_evidence_ids"].append(ev_node)
            add_edge(ev_node, "applies_to_scenario", cid,
                     confidence=float(st.get("confidence", 0.6) or 0.6),
                     source_type=st.get("source_type", "mixed"))

        for concept in ev.concepts:
            cname = norm_text(concept.get("name", ""))
            if not cname:
                continue
            cid = concept_id_for(cname)
            if cid not in concept_nodes:
                # Use canonical entity info if available
                ce = canonical_map.get(cid)
                concept_nodes[cid] = {
                    "concept_id": cid,
                    "name": ce.canonical_name if ce else cname,
                    "type": ce.entity_type if ce else concept.get("type", "other"),
                    "aliases": list(ce.aliases) if ce else unique_keep_order(concept.get("aliases", [])),
                    "source_evidence_ids": [],
                    "definition_evidence_ids": [],
                }
            concept_nodes[cid]["source_evidence_ids"].append(ev_node)
            if concept.get("is_definition"):
                concept_nodes[cid]["definition_evidence_ids"].append(ev_node)

            add_edge(ev_node, "mentions_concept", cid,
                     confidence=float(concept.get("confidence", 0.6) or 0.6),
                     source_type=concept.get("source_type", "deterministic"))
            if concept.get("is_definition"):
                add_edge(ev_node, "defines_concept", cid,
                         confidence=float(concept.get("confidence", 0.6) or 0.6),
                         source_type=concept.get("source_type", "deterministic"))
            if ev.section_id:
                add_edge(cid, "appears_in_section", ev.section_id,
                         confidence=float(concept.get("confidence", 0.6) or 0.6),
                         source_type="derived")

        for rel in ev.relations:
            src_name = norm_text(rel.get("source", ""))
            dst_name = norm_text(rel.get("target", ""))
            relation = norm_text(rel.get("relation", ""))
            if not src_name or not dst_name or not relation:
                continue
            src_cid = concept_id_for(src_name)
            dst_cid = concept_id_for(dst_name)
            concept_nodes.setdefault(src_cid, {
                "concept_id": src_cid, "name": src_name, "type": "other",
                "aliases": [], "source_evidence_ids": [], "definition_evidence_ids": [],
            })
            concept_nodes.setdefault(dst_cid, {
                "concept_id": dst_cid, "name": dst_name, "type": "other",
                "aliases": [], "source_evidence_ids": [], "definition_evidence_ids": [],
            })
            add_edge(src_cid, relation, dst_cid,
                     evidence_id=ev_node,
                     confidence=float(rel.get("confidence", 0.6) or 0.6),
                     source_type=rel.get("source_type", "llm"))

    for node in concept_nodes.values():
        node["source_evidence_ids"] = unique_keep_order(node.get("source_evidence_ids", []))
        node["definition_evidence_ids"] = unique_keep_order(node.get("definition_evidence_ids", []))
        node["aliases"] = unique_keep_order(node.get("aliases", []))

    return list(concept_nodes.values()), edges


# ---------------------------------------------------------------------------
# Formal protocol graph
# ---------------------------------------------------------------------------

def node_id(kind: str, name: str) -> str:
    return f"{kind}:{exact_id_part(name)}"


def add_protocol_edge(
    edges: list[dict[str, Any]], seen: set[str],
    src: str, rel: str, dst: str, fact: dict[str, Any],
) -> None:
    if not src or not dst or src == dst:
        return
    payload = {
        "edge_id": f"edge:{exact_id_part(src)}:{rel}:{exact_id_part(dst)}:{exact_id_part(fact.get('fact_id', 'fact'))}",
        "src": src, "rel": rel, "dst": dst,
        "mode": fact.get("mode", "unknown"),
        "source_fact_ids": [fact.get("fact_id")],
        "source_evidence_ids": fact.get("source_evidence_ids", []),
        "confidence": fact.get("confidence", 0.5),
        "extraction_method": fact.get("source_type", "unknown"),
    }
    key = json.dumps(
        {k: payload[k] for k in ["src", "rel", "dst", "mode", "source_fact_ids"]},
        ensure_ascii=False, sort_keys=True,
    )
    if key not in seen:
        seen.add(key)
        edges.append(payload)


def build_formal_outputs(
    clean_facts: list[dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    nodes: dict[str, dict[str, dict[str, Any]]] = {
        "message": {}, "state": {}, "message_pair": {}, "timer": {},
        "response_code": {}, "field": {}, "property": {},
    }
    edges: list[dict[str, Any]] = []
    edge_seen: set[str] = set()

    def upsert_node(kind: str, name: str, fact: dict[str, Any],
                    extra: Optional[dict[str, Any]] = None) -> str:
        exact = norm_text(name)
        if not exact:
            return ""
        nid = node_id(kind, exact)
        row = nodes[kind].setdefault(nid, {
            "node_id": nid, "name": exact, "name_original": exact,
            "kind": kind, "modes": [], "source_fact_ids": [],
            "source_evidence_ids": [], "confidence": 0.0,
        })
        row["modes"] = unique_keep_order(list(row.get("modes", [])) + [fact.get("mode", "unknown")])
        row["source_fact_ids"] = unique_keep_order(
            list(row.get("source_fact_ids", [])) + [fact.get("fact_id", "")]
        )
        row["source_evidence_ids"] = unique_keep_order(
            list(row.get("source_evidence_ids", [])) + list(fact.get("source_evidence_ids", []))
        )
        row["confidence"] = max(
            float(row.get("confidence", 0.0) or 0.0),
            float(fact.get("confidence", 0.5) or 0.5),
        )
        if extra:
            for k, v in extra.items():
                try:
                    is_empty = v in {None, "", ()}
                except TypeError:
                    # unhashable type (list, dict) -- keep it
                    is_empty = not v
                if not is_empty:
                    row[k] = v
        return nid

    for fact in clean_facts:
        ft = fact.get("fact_type")
        if ft == "message":
            upsert_node("message", fact.get("name") or fact.get("message") or "", fact)
        elif ft == "message_pair":
            req = norm_text(fact.get("request", ""))
            res = norm_text(fact.get("response", ""))
            req_id = upsert_node("message", req, fact)
            res_id = upsert_node("message", res, fact)
            pair_id = upsert_node("message_pair", f"{req}->{res}", fact,
                                  {"request": req, "response": res})
            add_protocol_edge(edges, edge_seen, req_id, "has_response", res_id, fact)
            add_protocol_edge(edges, edge_seen, pair_id, "has_request", req_id, fact)
            add_protocol_edge(edges, edge_seen, pair_id, "has_response", res_id, fact)
        elif ft in {"message_sequence_step", "figure_step"}:
            msg_id = upsert_node(
                "message",
                fact.get("message") or fact.get("request") or fact.get("name") or "",
                fact,
            )
            if fact.get("state"):
                st_id = upsert_node("state", fact.get("state"), fact)
                add_protocol_edge(edges, edge_seen, st_id, "sends_or_receives", msg_id, fact)
            if fact.get("response"):
                res_id = upsert_node("message", fact.get("response"), fact)
                add_protocol_edge(edges, edge_seen, msg_id, "has_response", res_id, fact)
        elif ft == "state_candidate":
            upsert_node("state", fact.get("state") or fact.get("name") or "", fact)
        elif ft in {"transition_hint", "transition_guard"}:
            src_id = upsert_node("state", fact.get("source_state", ""), fact) if fact.get("source_state") else ""
            dst_id = upsert_node("state", fact.get("target_state", ""), fact) if fact.get("target_state") else ""
            if src_id and dst_id:
                add_protocol_edge(edges, edge_seen, src_id, "transitions_to", dst_id, fact)
        elif ft in {"timer", "timeout_rule"}:
            tid = upsert_node("timer", fact.get("timer") or fact.get("name") or "", fact)
            msg = norm_text(fact.get("message") or fact.get("request") or fact.get("response") or "")
            if msg:
                add_protocol_edge(edges, edge_seen,
                                  upsert_node("message", msg, fact),
                                  "relates_to_timer", tid, fact)
        elif ft == "response_code_rule":
            rcid = upsert_node("response_code",
                               fact.get("response_code") or fact.get("name") or "", fact)
            msg = norm_text(fact.get("message") or fact.get("response") or "")
            if msg:
                add_protocol_edge(edges, edge_seen,
                                  upsert_node("message", msg, fact),
                                  "returns_response_code", rcid, fact)
        elif ft in {"field_constraint", "enum_value", "table_row_fact"}:
            fid = upsert_node("field",
                              fact.get("field") or fact.get("name") or "", fact,
                              {"value": fact.get("value")})
            msg = norm_text(
                fact.get("message") or fact.get("request") or fact.get("response")
                or fact.get("applies_to") or ""
            )
            if msg:
                add_protocol_edge(edges, edge_seen,
                                  upsert_node("message", msg, fact),
                                  "contains_field", fid, fact)
        elif ft == "property_candidate":
            upsert_node("property",
                        fact.get("name") or fact.get("property")
                        or fact.get("evidence_quote") or "property", fact)
        else:
            name = fact_primary_name(fact)
            if name:
                upsert_node("property", name, fact)

    return {
        "message_nodes": list(nodes["message"].values()),
        "state_nodes": list(nodes["state"].values()),
        "message_pair_nodes": list(nodes["message_pair"].values()),
        "timer_nodes": list(nodes["timer"].values()),
        "response_code_nodes": list(nodes["response_code"].values()),
        "field_nodes": list(nodes["field"].values()),
        "property_nodes": list(nodes["property"].values()),
        "protocol_fact_edges": edges,
    }


# ---------------------------------------------------------------------------
# Mod 12: Evidence-to-evidence semantic links
# ---------------------------------------------------------------------------

# Entity types that are too common across evidence to drive linking on their own.
# These remain fully searchable in concept_nodes, retrieval_units, metadata, etc.
# They just cannot be the *sole* reason two evidence chunks get co_describes edges.
_BROAD_ENTITY_TYPES: set[str] = {"actor", "scenario", "protocol_object", "acronym", "definition"}

_BROAD_ENTITY_NAMES: set[str] = {
    _normalize_key(n) for n in [
        # Protocol actors
        "EVCC", "SECC", "EV", "EVSE",
        # Transport / general
        "TLS", "TCP", "UDP", "V2G", "ISO", "ISO 15118", "ISO 15118-20",
        "message", "request", "response", "certificate", "ResponseCode",
        "Session", "Service", "Header",
        # Charging modes (scenarios)
        "AC", "DC", "WPT", "ACDP",
        # Parsing artifacts that should never link
        "NOTE", "RAW_TABLE_HTML", "RAW TABLE HTML", "Table", "Figure",
        # Common structural types
        "RationalNumberType", "uint8", "uint16", "uint32", "int8", "int16",
        "string", "boolean", "enum", "list", "array",
    ]
}

# Entity ID prefixes that should never be linking entities
_BROAD_ENTITY_ID_PREFIXES: tuple[str, ...] = (
    "entity:scenario:",   # scenario:common, scenario:DC, etc.
    "section:",           # section nodes should not drive co_describes
)

# IDF threshold: any entity appearing in more than this fraction of evidence
# is automatically excluded from linking.  10% of 5123 = ~512 evidence units.
_IDF_LINKING_THRESHOLD: float = 0.10


def _is_linking_entity(
    entity_id: str,
    canonical_map: dict[str, CanonicalEntity],
    ev_count: int,
    entity_doc_freq: dict[str, int],
) -> bool:
    """Return True if this entity is specific enough to justify evidence links.

    An entity is a *linking entity* when it is NOT a broad/high-frequency hub.
    Broad entities (EVCC, SECC, AC, DC, …) remain fully searchable everywhere
    but should not create co_describes edges by themselves.
    """
    # Check entity ID prefixes (scenario:, section:)
    for prefix in _BROAD_ENTITY_ID_PREFIXES:
        if entity_id.startswith(prefix):
            return False

    ce = canonical_map.get(entity_id)
    if ce:
        # Check by canonical name
        if _normalize_key(ce.canonical_name) in _BROAD_ENTITY_NAMES:
            return False
        # Check by entity type
        if ce.entity_type in _BROAD_ENTITY_TYPES:
            return False
        # IDF heuristic: if entity appears in >10% of evidence, it's too broad
        df = entity_doc_freq.get(entity_id, 0)
        if ev_count > 0 and df / ev_count > _IDF_LINKING_THRESHOLD:
            return False
        return True

    # Unknown entity ID — check if it's a section or scenario by prefix
    # (already handled above), otherwise check IDF
    df = entity_doc_freq.get(entity_id, 0)
    if ev_count > 0 and df / ev_count > _IDF_LINKING_THRESHOLD:
        return False
    return True


def build_evidence_links(
    evidence: list[EvidenceUnit],
    canonical_map: dict[str, CanonicalEntity],
    alias_map: dict[str, str],
) -> list[dict[str, Any]]:
    """Connect evidence units that share strong *specific* canonical entities.

    All entities remain searchable in concept_nodes, retrieval_units, and
    metadata.  Only *linking entities* (specific protocol concepts like exact
    message names, fields, timers, response codes, requirement IDs, table/
    figure IDs, states) can create co_describes edges.  Broad entities
    (EVCC, SECC, AC, DC, TLS …) are excluded from the link calculation so
    they do not produce a noisy, densely-connected hub graph.
    """
    # Build evidence_id -> set of ALL canonical entity_ids (searchable)
    ev_all_entities: dict[str, set[str]] = {}
    for ev in evidence:
        eids: set[str] = set()
        for concept in ev.concepts:
            name = norm_text(concept.get("name", ""))
            if not name:
                continue
            nk = _normalize_key(name)
            eid = alias_map.get(nk)
            if eid:
                eids.add(eid)
        ev_all_entities[ev.evidence_id] = eids

    # Compute document frequency per entity (for IDF heuristic)
    entity_doc_freq: dict[str, int] = Counter()
    for eids in ev_all_entities.values():
        for eid in eids:
            entity_doc_freq[eid] += 1

    ev_count = len(evidence)

    # Partition each evidence unit's entities into linking vs broad
    ev_linking: dict[str, set[str]] = {}
    for evid, eids in ev_all_entities.items():
        ev_linking[evid] = {
            eid for eid in eids
            if _is_linking_entity(eid, canonical_map, ev_count, entity_doc_freq)
        }

    # Build entity -> evidence index for linking entities only
    entity_to_ev: dict[str, list[str]] = defaultdict(list)
    for evid, linking_ents in ev_linking.items():
        for ent in linking_ents:
            entity_to_ev[ent].append(evid)

    # Build section lookup for same_topic_as
    ev_section: dict[str, Optional[str]] = {ev.evidence_id: ev.section_id for ev in evidence}

    links: list[dict[str, Any]] = []
    link_seen: set[str] = set()

    # Find pairs sharing >= 2 specific linking entities
    # (requiring 2+ prevents single-entity hubs from connecting everything)
    pair_shared: dict[tuple[str, str], set[str]] = defaultdict(set)
    for ent, ev_ids in entity_to_ev.items():
        # Skip entities that still have very high fan-out even after IDF filter
        if len(ev_ids) > 500:
            continue
        for i, a in enumerate(ev_ids):
            for b in ev_ids[i + 1:]:
                pair = (min(a, b), max(a, b))
                pair_shared[pair].add(ent)

    for (ev_a, ev_b), shared_linking in pair_shared.items():
        if len(shared_linking) < 2:
            continue
        # Also collect the broad shared entities for metadata (but they
        # did NOT drive the link decision)
        shared_all = ev_all_entities.get(ev_a, set()) & ev_all_entities.get(ev_b, set())
        shared_broad = shared_all - shared_linking

        n_specific = len(shared_linking)
        # Confidence: driven by specific shared count, small bonus for section overlap
        same_section = (ev_section.get(ev_a) and ev_section.get(ev_a) == ev_section.get(ev_b))
        confidence = min(0.95, 0.45 + 0.12 * n_specific + (0.08 if same_section else 0.0))

        key = f"{ev_a}|co_describes|{ev_b}"
        if key not in link_seen:
            link_seen.add(key)
            links.append({
                "src": ev_a,
                "rel": "co_describes",
                "dst": ev_b,
                "shared_linking_entities": sorted(shared_linking)[:10],
                "shared_broad_entities": sorted(shared_broad)[:10],
                "linking_count": n_specific,
                "total_shared_count": len(shared_all),
                "extraction_method": "deterministic",
                "confidence": confidence,
            })

        # same_topic_as: same section AND shared specific entities
        if same_section:
            key2 = f"{ev_a}|same_topic_as|{ev_b}"
            if key2 not in link_seen:
                link_seen.add(key2)
                links.append({
                    "src": ev_a,
                    "rel": "same_topic_as",
                    "dst": ev_b,
                    "shared_linking_entities": sorted(shared_linking)[:10],
                    "linking_count": n_specific,
                    "section_id": ev_section[ev_a],
                    "extraction_method": "deterministic",
                    "confidence": min(0.95, confidence + 0.05),
                })

    return links


# ---------------------------------------------------------------------------
# Mod 13: Explicit paragraph flow edges
# ---------------------------------------------------------------------------

def build_paragraph_flow_edges(
    evidence: list[EvidenceUnit],
) -> list[dict[str, Any]]:
    """Create precedes/follows edges between consecutive text evidence units
    within the same section.

    Only text-type evidence units participate.  Requirement-to-requirement
    edges are never created -- flow is strictly between evidence nodes.
    """
    # Filter to text evidence only and group by section
    text_evs_by_section: dict[str, list[EvidenceUnit]] = defaultdict(list)
    for ev in evidence:
        if ev.evidence_type != "text":
            continue
        sid = ev.section_id or "__no_section__"
        text_evs_by_section[sid].append(ev)

    edges: list[dict[str, Any]] = []

    for sid, evs in text_evs_by_section.items():
        if sid == "__no_section__" or len(evs) < 2:
            continue
        # Sort by first page index, then by evidence index (insertion order proxy)
        evs_sorted = sorted(evs, key=lambda e: (
            min(e.page_indices) if e.page_indices else 10**9,
            e.extra.get("evidence_index", 10**9),
        ))
        for i in range(len(evs_sorted) - 1):
            cur = evs_sorted[i]
            nxt = evs_sorted[i + 1]
            edges.append({
                "src": cur.evidence_id,
                "rel": "precedes",
                "dst": nxt.evidence_id,
                "section_id": sid,
                "extraction_method": "structural",
                "confidence": 0.95,
            })
            edges.append({
                "src": nxt.evidence_id,
                "rel": "follows",
                "dst": cur.evidence_id,
                "section_id": sid,
                "extraction_method": "structural",
                "confidence": 0.95,
            })

    return edges


# ---------------------------------------------------------------------------
# Mod 14: Retrieval units with multiple views
# ---------------------------------------------------------------------------

def build_retrieval_units(
    evidence: list[EvidenceUnit],
    canonical_map: dict[str, CanonicalEntity],
    alias_map: dict[str, str],
) -> list[dict[str, Any]]:
    """Generate dedicated retrieval units with multiple views per evidence.

    Each evidence unit gets 2-4 views optimized for different retrieval needs:
    - raw_view: original text as-is (BM25 keyword matching)
    - summary_view: proxy_description + section + scenario (semantic embedding)
    - entity_view: concept names + requirement refs + keywords (entity queries)
    - context_view: section + neighbors + artifact refs (expansion queries)
    """
    units: list[dict[str, Any]] = []

    for ev in evidence:
        base_meta = {
            "evidence_id": ev.evidence_id,
            "evidence_type": ev.evidence_type,
            "section_id": ev.section_id,
            "section_title": ev.section_title,
            "page_indices": ev.page_indices,
            "scenario_tags": [t.get("tag", "") for t in ev.scenario_tags if isinstance(t, dict)],
            "classification": ev.classification,
            "requirement_refs": ev.requirement_refs,
        }

        # --- raw_view: the full original text ---
        raw_text = ev.raw_text or ev.clean_text or ""
        if raw_text.strip():
            units.append({
                "retrieval_id": f"ret:{ev.evidence_id}:raw",
                "evidence_id": ev.evidence_id,
                "view_type": "raw",
                "embedding_text": raw_text,
                "bm25_text": raw_text,
                "metadata": base_meta,
            })

        # --- summary_view: grounded summary for semantic search ---
        summary_parts: list[str] = []
        if ev.section_title:
            summary_parts.append(ev.section_title)
        if ev.proxy_description:
            summary_parts.append(ev.proxy_description)
        tags = " ".join(
            t.get("tag", "") for t in ev.scenario_tags
            if isinstance(t, dict) and t.get("tag")
        )
        if tags:
            summary_parts.append(f"[{tags}]")
        if ev.classification:
            summary_parts.append(f"({ev.classification})")
        summary_text = " | ".join(summary_parts)
        if summary_text.strip():
            units.append({
                "retrieval_id": f"ret:{ev.evidence_id}:summary",
                "evidence_id": ev.evidence_id,
                "view_type": "summary",
                "embedding_text": summary_text,
                "bm25_text": summary_text,
                "metadata": base_meta,
            })

        # --- entity_view: concept names + keywords + requirement refs ---
        entity_parts: list[str] = []
        for concept in ev.concepts:
            cname = norm_text(concept.get("name", ""))
            if cname:
                entity_parts.append(cname)
                # Include canonical name if different
                nk = _normalize_key(cname)
                eid = alias_map.get(nk)
                if eid:
                    ce = canonical_map.get(eid)
                    if ce and ce.canonical_name != cname:
                        entity_parts.append(ce.canonical_name)
        entity_parts.extend(ev.requirement_refs)
        entity_parts.extend(ev.keywords[:20])
        entity_text = " ".join(unique_keep_order(entity_parts))
        if entity_text.strip():
            units.append({
                "retrieval_id": f"ret:{ev.evidence_id}:entity",
                "evidence_id": ev.evidence_id,
                "view_type": "entity",
                "embedding_text": entity_text,
                "bm25_text": entity_text,
                "metadata": base_meta,
            })

        # --- context_view: section + prev/next + artifacts ---
        ctx_text = ev.context_text or ""
        if ctx_text.strip():
            units.append({
                "retrieval_id": f"ret:{ev.evidence_id}:context",
                "evidence_id": ev.evidence_id,
                "view_type": "context",
                "embedding_text": ctx_text,
                "bm25_text": ctx_text,
                "metadata": base_meta,
            })

    return units


# ---------------------------------------------------------------------------
# Mod 15: Graph quality report
# ---------------------------------------------------------------------------

def build_graph_quality_report(
    evidence: list[EvidenceUnit],
    concepts: list[dict[str, Any]],
    semantic_edges: list[dict[str, Any]],
    evidence_links: list[dict[str, Any]],
    paragraph_flow_edges: list[dict[str, Any]],
    canonical_map: dict[str, CanonicalEntity],
    canon_audit: list[dict[str, Any]],
    unified_nodes: list[dict[str, Any]],
    unified_edges: list[dict[str, Any]],
) -> dict[str, Any]:
    """Produce a quality report for quick problem detection."""
    # Evidence counts by type
    ev_type_counts = Counter(ev.evidence_type for ev in evidence)
    ev_llm_status = Counter(ev.llm_status for ev in evidence)

    # Node counts by type
    node_type_counts = Counter(n.get("node_type", "unknown") for n in unified_nodes)

    # Edge counts by relation
    edge_rel_counts = Counter(e.get("rel", "unknown") for e in unified_edges)

    # Orphan evidence: evidence nodes with no edges at all
    evidence_ids = {ev.evidence_id for ev in evidence}
    connected_evidence: set[str] = set()
    for e in unified_edges:
        src, dst = e.get("src", ""), e.get("dst", "")
        if src in evidence_ids:
            connected_evidence.add(src)
        if dst in evidence_ids:
            connected_evidence.add(dst)
    for link in evidence_links:
        connected_evidence.add(link.get("src", ""))
        connected_evidence.add(link.get("dst", ""))
    for fe in paragraph_flow_edges:
        connected_evidence.add(fe.get("src", ""))
        connected_evidence.add(fe.get("dst", ""))
    orphan_evidence = evidence_ids - connected_evidence

    # Hub entity ranking: top entities by degree in semantic_edges
    entity_degree: Counter = Counter()
    for e in semantic_edges:
        entity_degree[e.get("src", "")] += 1
        entity_degree[e.get("dst", "")] += 1
    top_hub_entities = entity_degree.most_common(20)

    # Low-confidence edges
    low_conf_edges = sum(
        1 for e in unified_edges
        if float(e.get("confidence", 1.0) or 1.0) < 0.5
    )

    # co_describes density
    co_describes_count = sum(
        1 for link in evidence_links if link.get("rel") == "co_describes"
    )
    max_possible_links = len(evidence) * (len(evidence) - 1) // 2 if len(evidence) > 1 else 1
    co_describes_density = co_describes_count / max_possible_links

    # Scenario tag distribution
    scenario_counts: Counter = Counter()
    for ev in evidence:
        for tag in ev.scenario_tags:
            if isinstance(tag, dict):
                scenario_counts[tag.get("tag", "unknown")] += 1

    # Canonicalization risk
    canon_risk_counts = Counter(a.get("risk", "low") for a in canon_audit)

    # Average evidence degree (in unified edges)
    ev_degrees: dict[str, int] = defaultdict(int)
    for e in unified_edges:
        src, dst = e.get("src", ""), e.get("dst", "")
        if src in evidence_ids:
            ev_degrees[src] += 1
        if dst in evidence_ids:
            ev_degrees[dst] += 1
    avg_ev_degree = (
        sum(ev_degrees.values()) / len(ev_degrees) if ev_degrees else 0.0
    )

    return {
        "evidence_count": len(evidence),
        "evidence_by_type": dict(ev_type_counts),
        "evidence_llm_status": dict(ev_llm_status),
        "unified_node_count": len(unified_nodes),
        "unified_node_by_type": dict(node_type_counts),
        "unified_edge_count": len(unified_edges),
        "unified_edge_by_relation": dict(edge_rel_counts),
        "evidence_link_count": len(evidence_links),
        "paragraph_flow_edge_count": len(paragraph_flow_edges),
        "orphan_evidence_count": len(orphan_evidence),
        "orphan_evidence_ids": sorted(orphan_evidence)[:50],
        "top_hub_entities": [
            {"entity": eid, "degree": deg} for eid, deg in top_hub_entities
        ],
        "low_confidence_edge_count": low_conf_edges,
        "co_describes_count": co_describes_count,
        "co_describes_density": round(co_describes_density, 6),
        "scenario_tag_distribution": dict(scenario_counts),
        "canonicalization_merge_count": len(canon_audit),
        "canonicalization_risk": dict(canon_risk_counts),
        "canonical_entity_count": len(canonical_map),
        "average_evidence_degree": round(avg_ev_degree, 2),
    }


# ---------------------------------------------------------------------------
# Mod 8: Unified graph output
# ---------------------------------------------------------------------------

def build_unified_graph(
    evidence: list[EvidenceUnit],
    concepts: list[dict[str, Any]],
    semantic_edges: list[dict[str, Any]],
    formal_outputs: dict[str, list[dict[str, Any]]],
    canonical_map: dict[str, CanonicalEntity],
    evidence_links: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Merge all graph layers into unified nodes and edges."""
    unified_nodes: list[dict[str, Any]] = []
    unified_edges: list[dict[str, Any]] = []
    seen_nodes: set[str] = set()
    seen_edges: set[str] = set()

    def add_node(nid: str, node: dict[str, Any]) -> None:
        if nid in seen_nodes:
            return
        seen_nodes.add(nid)
        unified_nodes.append(node)

    def add_edge(edge: dict[str, Any]) -> None:
        key = f"{edge.get('src')}|{edge.get('rel')}|{edge.get('dst')}"
        if key in seen_edges:
            return
        seen_edges.add(key)
        unified_edges.append(edge)

    # Evidence nodes
    for ev in evidence:
        add_node(ev.evidence_id, {
            "node_id": ev.evidence_id,
            "node_type": "evidence",
            "evidence_type": ev.evidence_type,
            "section_id": ev.section_id,
            "page_indices": ev.page_indices,
            "phase1_node_id": ev.phase1_node_id,
        })

    # Concept/entity nodes
    for c in concepts:
        cid = c.get("concept_id", "")
        add_node(cid, {
            "node_id": cid,
            "node_type": "entity",
            "name": c.get("name"),
            "entity_type": c.get("type"),
            "aliases": c.get("aliases", []),
            "source_evidence_ids": c.get("source_evidence_ids", []),
        })

    # Canonical entity nodes (may overlap with concepts)
    for ce in canonical_map.values():
        add_node(ce.entity_id, {
            "node_id": ce.entity_id,
            "node_type": "entity",
            "name": ce.canonical_name,
            "entity_type": ce.entity_type,
            "aliases": ce.aliases,
            "surface_forms": ce.surface_forms,
            "source_evidence_ids": ce.source_evidence_ids,
            "confidence": ce.confidence,
        })

    # Formal protocol nodes
    for key, rows in formal_outputs.items():
        if not key.endswith("_nodes"):
            continue
        for row in rows:
            nid = row.get("node_id", "")
            add_node(nid, {
                "node_id": nid,
                "node_type": "protocol_element",
                "name": row.get("name"),
                "kind": row.get("kind"),
                "modes": row.get("modes", []),
                "source_evidence_ids": row.get("source_evidence_ids", []),
                "confidence": row.get("confidence", 0.0),
            })

    # Semantic edges
    for edge in semantic_edges:
        e = dict(edge)
        e.setdefault("extraction_method", "hybrid")
        e.setdefault("evidence_ids", [e.get("evidence_id")] if e.get("evidence_id") else [])
        add_edge(e)

    # Protocol fact edges (Mod 9: provenance on every edge)
    for edge in formal_outputs.get("protocol_fact_edges", []):
        e = dict(edge)
        e.setdefault("extraction_method", e.get("extraction_method", "hybrid"))
        e.setdefault("evidence_ids", e.get("source_evidence_ids", []))
        e.setdefault("source_pages", [])
        add_edge(e)

    # Evidence-to-evidence links
    for link in evidence_links:
        add_edge(link)

    return unified_nodes, unified_edges


# ---------------------------------------------------------------------------
# Evidence index helpers
# ---------------------------------------------------------------------------

def attach_evidence_indices(evidence: list[EvidenceUnit]) -> None:
    total = len(evidence)
    for idx, ev in enumerate(evidence, start=1):
        ev.extra["evidence_index"] = idx
        ev.extra["evidence_index_label"] = f"{idx}/{total}"


def parse_evidence_range(spec: Optional[str], total: int) -> Optional[tuple[int, int]]:
    if not spec:
        return None
    raw = str(spec).strip().split("/", 1)[0]
    m = re.fullmatch(r"\s*(\d+)\s*-\s*(\d+)\s*", raw)
    if m:
        start, end = int(m.group(1)), int(m.group(2))
    else:
        m = re.fullmatch(r"\s*(\d+)\s*", raw)
        if not m:
            raise ValueError(f"Invalid --evidence-range value: {spec}. Use 1-10, 1-10/4137, or 25")
        start = end = int(m.group(1))
    if start < 1 or end < 1 or end < start:
        raise ValueError(f"Invalid --evidence-range bounds: {spec}")
    if start > total:
        raise ValueError(f"--evidence-range starts at {start}, but only {total} evidence units exist")
    return start, min(end, total)


def subset_evidence_by_range(evidence: list[EvidenceUnit],
                             spec: Optional[str]) -> list[EvidenceUnit]:
    parsed = parse_evidence_range(spec, len(evidence))
    return evidence if parsed is None else evidence[parsed[0] - 1:parsed[1]]


# ---------------------------------------------------------------------------
# Mod 8: write_outputs (unified graph output format)
# ---------------------------------------------------------------------------

def write_outputs(
    output_root: Path,
    evidence: list[EvidenceUnit],
    concepts: list[dict[str, Any]],
    semantic_edges: list[dict[str, Any]],
    clean_facts: list[dict[str, Any]],
    quarantined_facts: list[dict[str, Any]],
    formal_outputs: dict[str, list[dict[str, Any]]],
    canonical_map: dict[str, CanonicalEntity],
    alias_map: dict[str, str],
    evidence_links: list[dict[str, Any]],
    unified_nodes: list[dict[str, Any]],
    unified_edges: list[dict[str, Any]],
    *,
    phase1_root: Path,
    llm_cfg: dict[str, Any],
    fsm_info: Optional[dict[str, Any]] = None,
    paragraph_flow_edges: Optional[list[dict[str, Any]]] = None,
    retrieval_units: Optional[list[dict[str, Any]]] = None,
    canon_audit: Optional[list[dict[str, Any]]] = None,
    quality_report: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    output_root.mkdir(parents=True, exist_ok=True)

    # Standard per-evidence writers
    writers = {
        name: JsonlWriter(output_root / filename)
        for name, filename in {
            "evidence_units": "evidence_units.jsonl",
            "concept_nodes": "concept_nodes.jsonl",
            "semantic_edges": "semantic_edges.jsonl",
            "scenario_tags": "scenario_tags.jsonl",
            "formalization_tags": "formalization_tags.jsonl",
            "evidence_index_map": "evidence_index_map.jsonl",
            "formal_facts_raw": "formal_facts_raw.jsonl",
            "formal_facts_clean": "formal_facts_clean.jsonl",
            "quarantined_facts": "quarantined_facts.jsonl",
            "evidence_links": "evidence_links.jsonl",
        }.items()
    }

    # Protocol node/edge writers
    for key in ["message_nodes", "state_nodes", "message_pair_nodes", "timer_nodes",
                "response_code_nodes", "field_nodes", "property_nodes", "protocol_fact_edges"]:
        writers[key] = JsonlWriter(output_root / f"{key}.jsonl")

    # Mod 8: unified graph writers
    writers["phase2_unified_nodes"] = JsonlWriter(output_root / "phase2_unified_nodes.jsonl")
    writers["phase2_unified_edges"] = JsonlWriter(output_root / "phase2_unified_edges.jsonl")
    writers["entity_aliases"] = JsonlWriter(output_root / "entity_aliases.jsonl")

    # Write evidence units
    for ev in evidence:
        writers["evidence_units"].write({
            "evidence_index": ev.extra.get("evidence_index"),
            "evidence_index_label": ev.extra.get("evidence_index_label"),
            "evidence_id": ev.evidence_id,
            "evidence_type": ev.evidence_type,
            "phase1_node_id": ev.phase1_node_id,
            "modality": ev.modality,
            "section_id": ev.section_id,
            "section_title": ev.section_title,
            "page_indices": ev.page_indices,
            "raw_text": ev.raw_text,
            "clean_text": ev.clean_text,
            "caption": ev.caption,
            "image_path": ev.image_path,
            "source_block_ids": ev.source_block_ids,
            "previous_block_id": ev.previous_block_id,
            "next_block_id": ev.next_block_id,
            "outgoing_references": ev.outgoing_references,
            "incoming_references": ev.incoming_references,
            "direct_phase1_neighbors": ev.direct_phase1_neighbors[:20],
            "continuation_context": ev.continuation_context,
            "captions": ev.captions,
            "table_rows": ev.table_rows,
            "image_descriptions": ev.image_descriptions,
            "extra": ev.extra,
            "context_text": ev.context_text,
            "requirement_refs": ev.requirement_refs,
            "proxy_description": ev.proxy_description,
            "keywords": ev.keywords,
            "classification": ev.classification,
            "scenario_tags": ev.scenario_tags,
            "formalization_tags": ev.formalization_tags,
            "concepts": ev.concepts,
            "relations": ev.relations,
            "formal_facts_clean_ids": [f.get("fact_id") for f in ev.formal_facts_clean],
            "quarantined_fact_count": len(ev.quarantined_facts),
            "llm_status": ev.llm_status,
            "llm_error": ev.llm_error,
        }, unique_key="evidence_id")

        writers["scenario_tags"].write({
            "evidence_id": ev.evidence_id,
            "evidence_index": ev.extra.get("evidence_index"),
            "scenario_tags": ev.scenario_tags,
        }, unique_key="evidence_id")

        writers["formalization_tags"].write({
            "evidence_id": ev.evidence_id,
            "evidence_index": ev.extra.get("evidence_index"),
            "formalization_tags": ev.formalization_tags,
        }, unique_key="evidence_id")

        writers["evidence_index_map"].write({
            "evidence_index": ev.extra.get("evidence_index"),
            "evidence_index_label": ev.extra.get("evidence_index_label"),
            "evidence_id": ev.evidence_id,
            "evidence_type": ev.evidence_type,
            "modality": ev.modality,
            "section_id": ev.section_id,
            "page_indices": ev.page_indices,
        }, unique_key="evidence_id")

        for raw in ev.formal_facts_raw:
            row = dict(raw)
            row["source_evidence_ids"] = unique_keep_order(
                list(row.get("source_evidence_ids", []) or []) + [ev.evidence_id]
            )
            writers["formal_facts_raw"].write(row)

    # Concept nodes
    for c in concepts:
        writers["concept_nodes"].write(c, unique_key="concept_id")

    # Semantic edges
    for edge in semantic_edges:
        writers["semantic_edges"].write(edge)

    # Clean/quarantined facts
    for f in clean_facts:
        writers["formal_facts_clean"].write(f, unique_key="fact_id")
    for q in quarantined_facts:
        writers["quarantined_facts"].write(q)

    # Protocol nodes/edges
    for key, rows in formal_outputs.items():
        unique = "node_id" if key.endswith("nodes") else "edge_id" if key.endswith("edges") else None
        for row in rows:
            writers[key].write(row, unique_key=unique)

    # Evidence links
    for link in evidence_links:
        writers["evidence_links"].write(link)

    # Unified graph (Mod 8)
    for node in unified_nodes:
        writers["phase2_unified_nodes"].write(node, unique_key="node_id")
    for edge in unified_edges:
        writers["phase2_unified_edges"].write(edge)

    # Entity aliases (Mod 6/8)
    for ce in canonical_map.values():
        writers["entity_aliases"].write({
            "entity_id": ce.entity_id,
            "canonical_name": ce.canonical_name,
            "canonical_slug": ce.canonical_slug,
            "entity_type": ce.entity_type,
            "aliases": ce.aliases,
            "surface_forms": ce.surface_forms,
            "source_evidence_ids": ce.source_evidence_ids,
            "confidence": ce.confidence,
        }, unique_key="entity_id")

    # Canonical entity map JSON (Mod 8)
    canonical_entity_map = {
        ce.entity_id: {
            "canonical_name": ce.canonical_name,
            "canonical_slug": ce.canonical_slug,
            "entity_type": ce.entity_type,
            "aliases": ce.aliases,
            "surface_forms": ce.surface_forms,
            "confidence": ce.confidence,
        }
        for ce in canonical_map.values()
    }
    (output_root / "canonical_entity_map.json").write_text(
        json.dumps(canonical_entity_map, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # --- New outputs from Fixes 2-6 ---

    # Paragraph flow edges
    if paragraph_flow_edges:
        writers["paragraph_flow_edges"] = JsonlWriter(output_root / "paragraph_flow_edges.jsonl")
        for fe in paragraph_flow_edges:
            writers["paragraph_flow_edges"].write(fe)

    # Retrieval units
    if retrieval_units:
        writers["retrieval_units"] = JsonlWriter(output_root / "retrieval_units.jsonl")
        for ru in retrieval_units:
            writers["retrieval_units"].write(ru, unique_key="retrieval_id")

    # Canonicalization audit
    if canon_audit:
        writers["canonicalization_audit"] = JsonlWriter(output_root / "canonicalization_audit.jsonl")
        for entry in canon_audit:
            writers["canonicalization_audit"].write(entry)

    # Graph quality report (JSON, not JSONL)
    if quality_report:
        (output_root / "phase2_graph_quality_report.json").write_text(
            json.dumps(quality_report, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    counts = {name: w.count for name, w in writers.items()}
    for w in writers.values():
        w.close()

    coverage = {
        "clean_fact_type_counts": dict(Counter(
            f.get("fact_type", "unknown") for f in clean_facts
        )),
        "quarantine_reason_counts": dict(Counter(
            reason for q in quarantined_facts
            for reason in q.get("quarantine_reasons", [])
        )),
        "formal_node_counts": {
            k: len(v) for k, v in formal_outputs.items() if k.endswith("nodes")
        },
        "protocol_fact_edge_count": len(formal_outputs.get("protocol_fact_edges", [])),
        "evidence_link_count": len(evidence_links),
        "canonical_entity_count": len(canonical_map),
        "unified_node_count": len(unified_nodes),
        "unified_edge_count": len(unified_edges),
        "by_modality": {
            m: {
                "evidence_count": sum(1 for e in evidence if e.modality == m),
                "clean_fact_count": sum(len(e.formal_facts_clean) for e in evidence if e.modality == m),
                "quarantined_fact_count": sum(len(e.quarantined_facts) for e in evidence if e.modality == m),
            }
            for m in sorted({e.modality for e in evidence})
        },
        "by_evidence_type": {
            t: sum(1 for e in evidence if e.evidence_type == t)
            for t in sorted({e.evidence_type for e in evidence})
        },
    }
    (output_root / "phase2_formal_coverage_report.json").write_text(
        json.dumps(coverage, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    manifest = {
        "phase": 2,
        "version": "graph_aware_v2_unified",
        "description": (
            "Phase 2 v2: graph-aware evidence building, global entity canonicalization, "
            "controlled relation ontology, unified graph output with provenance."
        ),
        "phase1_root": str(phase1_root.resolve()),
        "outputs": {
            name: str((output_root / (name + ".jsonl")).resolve())
            for name in counts if name not in {"evidence_index_map"}
        },
        "unified_graph_files": {
            "nodes": str((output_root / "phase2_unified_nodes.jsonl").resolve()),
            "edges": str((output_root / "phase2_unified_edges.jsonl").resolve()),
            "entity_aliases": str((output_root / "entity_aliases.jsonl").resolve()),
            "canonical_entity_map": str((output_root / "canonical_entity_map.json").resolve()),
        },
        "coverage_report": str((output_root / "phase2_formal_coverage_report.json").resolve()),
        "paragraph_flow_edges": str((output_root / "paragraph_flow_edges.jsonl").resolve()),
        "retrieval_units": str((output_root / "retrieval_units.jsonl").resolve()),
        "canonicalization_audit": str((output_root / "canonicalization_audit.jsonl").resolve()),
        "graph_quality_report": str((output_root / "phase2_graph_quality_report.json").resolve()),
        "fsm": fsm_info or {"loaded": False},
        "llm": llm_cfg,
        "stats": {
            **counts,
            "text_evidence_count": sum(1 for e in evidence if e.evidence_type == "text"),
            "figure_evidence_count": sum(1 for e in evidence if e.evidence_type == "figure"),
            "table_evidence_count": sum(1 for e in evidence if e.evidence_type == "table"),
            "table_row_evidence_count": sum(1 for e in evidence if e.evidence_type == "table_row"),
            "image_description_evidence_count": sum(
                1 for e in evidence if e.evidence_type == "image_description"
            ),
            "canonical_entity_count": len(canonical_map),
            "evidence_link_count": len(evidence_links),
            "paragraph_flow_edge_count": len(paragraph_flow_edges or []),
            "retrieval_unit_count": len(retrieval_units or []),
            "canonicalization_merge_count": len(canon_audit or []),
            "unified_node_count": len(unified_nodes),
            "unified_edge_count": len(unified_edges),
            "llm_ok_count": sum(1 for e in evidence if e.llm_status == "ok"),
            "llm_cached_count": sum(1 for e in evidence if e.llm_status == "cached"),
            "llm_error_count": sum(1 for e in evidence if e.llm_status == "error"),
            "llm_skipped_count": sum(1 for e in evidence if e.llm_status in {"skipped", "not_run"}),
        },
        "allowed_relations": sorted(ALLOWED_RELATIONS),
        "notes": [
            "Protocol-facing names are preserved exactly as extracted from evidence.",
            "Phase 1 graph neighborhoods provide structural context for each evidence unit.",
            "Entity canonicalization is conservative: type-guarded, suffix-guarded, with audit trail.",
            "All relations are validated against ALLOWED_RELATIONS; unknown ones become candidate_relation.",
            "LLM outputs pass through validate_llm_output() before enrichment; rejects are quarantined.",
            "Unified graph merges semantic, protocol, and evidence layers into single node/edge files.",
            "Every edge carries provenance: evidence_ids, source_pages, confidence, extraction_method.",
            "Table rows are first-class evidence units (type=table_row).",
            "Evidence-to-evidence links require specific linking entities; broad hubs (EVCC/SECC/...) preserved for search but excluded from co_describes linking.",
            "Paragraph flow edges (precedes/follows) connect consecutive text evidence within sections.",
            "Retrieval units provide multiple views (raw/summary/entity/context) per evidence for robust RAG.",
            "FSM sequence diagrams inject deterministic states/transitions at high confidence (0.96-0.98).",
            "Graph quality report provides stats, hub ranking, orphan detection, and co_describes density.",
        ],
    }
    (output_root / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Phase 2 v2: graph-aware semantic enrichment + formal fact extraction."
    )
    p.add_argument("--phase1-root", type=Path, required=True)
    p.add_argument("--output-root", type=Path, required=True)
    p.add_argument("--disable-llm", action="store_true")
    p.add_argument("--disable-text-llm", action="store_true")
    p.add_argument("--disable-table-llm", action="store_true")
    p.add_argument("--disable-figure-vlm", action="store_true")
    p.add_argument("--max-evidence", type=int, default=None)
    p.add_argument("--evidence-range", type=str, default=None)
    p.add_argument("--llm-api-base", type=str,
                   default=os.environ.get("OPENAI_API_BASE", "http://127.0.0.1:8000/v1"))
    p.add_argument("--llm-api-key", type=str,
                   default=os.environ.get("OPENAI_API_KEY", "EMPTY"))
    p.add_argument("--llm-timeout", type=int, default=240)
    p.add_argument("--llm-model", type=str, default=os.environ.get("OPENAI_MODEL"))
    p.add_argument("--llm-concurrency", type=int, default=1,
                   help="Number of evidence units to process at once.")
    p.add_argument("--llm-max-output-tokens", type=int, default=2200)
    p.add_argument("--llm-max-input-chars", type=int, default=16000)
    p.add_argument("--result-cache-dir", type=Path, default=None)
    p.add_argument("--no-resume", action="store_true")
    p.add_argument("--quiet", action="store_true")
    p.add_argument("--skip-table-rows", action="store_true",
                   help="Skip generating table_row evidence units.")
    p.add_argument("--min-confidence", type=float, default=0.35,
                   help="Minimum confidence threshold for quarantine.")
    p.add_argument("--fsm-dir", type=Path, default=None,
                   help="Directory containing *_sequence.json FSM diagrams for deterministic state/transition injection.")
    return p


def main(argv: Optional[Sequence[str]] = None) -> None:
    args = build_arg_parser().parse_args(argv)
    phase1_root = args.phase1_root.resolve()
    output_root = args.output_root.resolve()
    cache_dir = (args.result_cache_dir or (output_root / "llm_cache")).resolve()

    # Mod 1: Load Phase 1 as graph
    if not args.quiet:
        print("[Phase 2] Loading Phase 1 graph...", flush=True)
    graph = Phase1Graph(phase1_root)
    if not args.quiet:
        print(f"[Phase 2] Phase 1 graph: {len(graph.blocks)} blocks, "
              f"{len(graph.text_units)} text_units, {len(graph.tables)} tables, "
              f"{len(graph.figures)} figures, {len(graph.sections)} sections, "
              f"{len(graph.edges)} edges", flush=True)

    # FSM sequence diagram loader
    fsm_store = FSMStore(args.fsm_dir if args.fsm_dir else None)
    if fsm_store.loaded and not args.quiet:
        print(f"[Phase 2] {fsm_store.summary()}", flush=True)

    # Mod 2+3+11: Build evidence units with graph context
    if not args.quiet:
        print("[Phase 2] Building evidence units from graph neighborhoods...", flush=True)
    evidence = build_evidence_units(graph)

    # Filter table_row units if requested
    if args.skip_table_rows:
        evidence = [ev for ev in evidence if ev.evidence_type != "table_row"]

    attach_evidence_indices(evidence)
    if args.max_evidence is not None:
        evidence = evidence[:args.max_evidence]
        attach_evidence_indices(evidence)
    if args.evidence_range:
        evidence = subset_evidence_by_range(evidence, args.evidence_range)
    if not args.quiet:
        type_counts = Counter(ev.evidence_type for ev in evidence)
        print(f"[Phase 2] Built/selected {len(evidence)} evidence units: {dict(type_counts)}", flush=True)

    # LLM enrichment
    client = maybe_build_client(
        enabled=not args.disable_llm,
        api_base=args.llm_api_base,
        api_key=args.llm_api_key,
        model=args.llm_model,
        timeout=args.llm_timeout,
        concurrency=max(1, args.llm_concurrency),
    )
    if not args.quiet:
        print(f"[Phase 2] Enriching evidence with concurrency={max(1, args.llm_concurrency)}...",
              flush=True)
    enrich_evidence(
        evidence, client,
        use_llm_for_text=not args.disable_text_llm and not args.disable_llm,
        use_llm_for_tables=not args.disable_table_llm and not args.disable_llm,
        use_vlm_for_figures=not args.disable_figure_vlm and not args.disable_llm,
        concurrency=max(1, args.llm_concurrency),
        cache_dir=cache_dir,
        resume=not args.no_resume,
        max_output_tokens=args.llm_max_output_tokens,
        max_input_chars=args.llm_max_input_chars,
        verbose=not args.quiet,
        failure_log_path=output_root / "failed_evidence.jsonl",
        fsm_store=fsm_store,
        graph=graph,
    )

    # Inject FSM deterministic facts into every evidence unit's raw facts
    # so they flow through the same cleaning/quarantine/unified pipeline
    if fsm_store.loaded:
        fsm_facts = fsm_store.generate_deterministic_facts()
        fsm_concepts = fsm_store.generate_concepts()
        fsm_relations = fsm_store.generate_relations()
        if not args.quiet:
            print(f"[Phase 2] Injecting FSM deterministic outputs: "
                  f"{len(fsm_facts)} facts, {len(fsm_concepts)} concepts, "
                  f"{len(fsm_relations)} relations", flush=True)
        # Attach FSM facts to the first evidence unit as an anchor;
        # they are global facts not tied to a specific evidence chunk
        if evidence:
            evidence[0].formal_facts_raw.extend(fsm_facts)
            evidence[0].concepts = merge_concepts(evidence[0].concepts, fsm_concepts, source_type="fsm_diagram")
            evidence[0].relations.extend(fsm_relations)

    # Mod 10: Clean formal facts + quarantine
    if not args.quiet:
        print("[Phase 2] Cleaning formal facts and quarantining weak facts...", flush=True)
    clean_facts, quarantined = clean_formal_facts(evidence)

    # Mod 6: Global entity canonicalization
    if not args.quiet:
        print("[Phase 2] Canonicalizing entities...", flush=True)
    canonical_map, alias_map, canon_audit = canonicalize_entities(evidence, graph)
    if not args.quiet:
        high_risk = sum(1 for a in canon_audit if a.get("risk") == "high")
        print(f"[Phase 2] Canonical entities: {len(canonical_map)} "
              f"(merges: {len(canon_audit)}, high-risk: {high_risk})", flush=True)

    # Build semantic concept graph (uses canonical entities)
    if not args.quiet:
        print("[Phase 2] Building semantic graph...", flush=True)
    concepts, semantic_edges = build_concept_graph(evidence, canonical_map, alias_map)

    # Build formal protocol nodes/edges
    if not args.quiet:
        print("[Phase 2] Building formal protocol nodes/edges...", flush=True)
    formal_outputs = build_formal_outputs(clean_facts)

    # Mod 12: Evidence-to-evidence links (with hub-entity filtering)
    if not args.quiet:
        print("[Phase 2] Building evidence-to-evidence semantic links...", flush=True)
    evidence_links = build_evidence_links(evidence, canonical_map, alias_map)
    if not args.quiet:
        print(f"[Phase 2] Evidence links: {len(evidence_links)}", flush=True)

    # Mod 13: Paragraph flow edges
    if not args.quiet:
        print("[Phase 2] Building paragraph flow edges...", flush=True)
    paragraph_flow_edges = build_paragraph_flow_edges(evidence)
    if not args.quiet:
        print(f"[Phase 2] Paragraph flow edges: {len(paragraph_flow_edges)}", flush=True)

    # Mod 8: Build unified graph
    if not args.quiet:
        print("[Phase 2] Building unified graph...", flush=True)
    unified_nodes, unified_edges = build_unified_graph(
        evidence, concepts, semantic_edges, formal_outputs,
        canonical_map, evidence_links,
    )
    # Merge paragraph flow edges into unified edges
    for fe in paragraph_flow_edges:
        key = f"{fe['src']}|{fe['rel']}|{fe['dst']}"
        unified_edges.append(fe)
    if not args.quiet:
        print(f"[Phase 2] Unified graph: {len(unified_nodes)} nodes, "
              f"{len(unified_edges)} edges", flush=True)

    # Mod 14: Build retrieval units
    if not args.quiet:
        print("[Phase 2] Building retrieval units...", flush=True)
    retrieval_units = build_retrieval_units(evidence, canonical_map, alias_map)
    if not args.quiet:
        view_counts = Counter(ru["view_type"] for ru in retrieval_units)
        print(f"[Phase 2] Retrieval units: {len(retrieval_units)} {dict(view_counts)}", flush=True)

    # Mod 15: Graph quality report
    if not args.quiet:
        print("[Phase 2] Building graph quality report...", flush=True)
    quality_report = build_graph_quality_report(
        evidence, concepts, semantic_edges, evidence_links,
        paragraph_flow_edges, canonical_map, canon_audit,
        unified_nodes, unified_edges,
    )

    # Write all outputs
    if not args.quiet:
        print("[Phase 2] Writing outputs...", flush=True)
    fsm_info = {
        "loaded": fsm_store.loaded,
        "summary": fsm_store.summary() if fsm_store.loaded else None,
        "fsm_dir": str(args.fsm_dir) if args.fsm_dir else None,
        "state_count": len(fsm_store.states),
        "transition_count": len(fsm_store.transitions),
        "diagram_count": len(fsm_store.fsms),
    }

    manifest = write_outputs(
        output_root, evidence, concepts, semantic_edges,
        clean_facts, quarantined, formal_outputs,
        canonical_map, alias_map, evidence_links,
        unified_nodes, unified_edges,
        phase1_root=phase1_root,
        llm_cfg={
            "enabled": not args.disable_llm,
            "api_base": None if args.disable_llm else args.llm_api_base,
            "model": None if args.disable_llm else (None if client is None else client.model),
            "text_enabled": not args.disable_text_llm and not args.disable_llm,
            "table_enabled": not args.disable_table_llm and not args.disable_llm,
            "figure_enabled": not args.disable_figure_vlm and not args.disable_llm,
            "concurrency": max(1, args.llm_concurrency),
            "max_output_tokens": args.llm_max_output_tokens,
            "max_input_chars": args.llm_max_input_chars,
            "cache_dir": str(cache_dir),
            "resume": not args.no_resume,
            "evidence_range": args.evidence_range,
        },
        fsm_info=fsm_info,
        paragraph_flow_edges=paragraph_flow_edges,
        retrieval_units=retrieval_units,
        canon_audit=canon_audit,
        quality_report=quality_report,
    )

    print(json.dumps(manifest["stats"], indent=2), flush=True)
    print(f"Wrote manifest to {output_root / 'manifest.json'}", flush=True)


if __name__ == "__main__":
    main()
