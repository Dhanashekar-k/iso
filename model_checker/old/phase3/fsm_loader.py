"""Load and clean FSM sequence diagram JSONs (ground truth).

Handles:
- V20G0 typo correction → V2G20
- Duplicate transition ID deduplication (merge refs)
- Optional/parallel feature exclusion
- State label resolution (ST1 → actual label)
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

_V20G0_RE = re.compile(r"\bV20G0-(\d+)\b")


def _fix_v20g0(refs: List[str]) -> List[str]:
    """Correct V20G0-XXXX typos → V2G20-XXXX."""
    return [_V20G0_RE.sub(r"V2G20-\1", r) for r in refs]


@dataclass
class FSMState:
    st_id: str          # e.g. "ST1"
    label: str          # e.g. "SupportedAppProtocol"
    is_initial: bool = False
    is_terminal: bool = False


@dataclass
class FSMTransition:
    tid: str                     # unique string id, e.g. "t1"
    from_st: str                 # state label (not ST-id)
    to_st: str                   # state label
    is_self_loop: bool = False
    evcc_refs: List[str] = field(default_factory=list)
    secc_refs: List[str] = field(default_factory=list)
    all_refs: Set[str] = field(default_factory=set)


@dataclass
class FSMGroundTruth:
    mode: str
    fsm_id: str
    title: str
    initial_state: str
    terminal_states: List[str]
    states: List[FSMState]
    transitions: List[FSMTransition]
    entry_evcc_refs: List[str] = field(default_factory=list)
    entry_secc_refs: List[str] = field(default_factory=list)
    exit_evcc_refs: List[str] = field(default_factory=list)
    exit_secc_refs: List[str] = field(default_factory=list)
    has_renegotiation: bool = False

    @property
    def state_labels(self) -> List[str]:
        return [s.label for s in self.states]

    def state_by_label(self, label: str) -> Optional[FSMState]:
        for s in self.states:
            if s.label == label:
                return s
        return None


def load_fsm_json(path: Path, mode: str) -> FSMGroundTruth:
    """Load a single FSM sequence diagram JSON and return cleaned ground truth."""
    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)

    # Build state ID → label map
    st_map: Dict[str, str] = {}
    states: List[FSMState] = []
    for s in raw.get("states", []):
        st_id = s["id"]
        label = s["label"]
        st_map[st_id] = label
        states.append(FSMState(st_id=st_id, label=label))

    # Identify initial and terminal states
    entry = raw.get("entry_point", {})
    exit_point = raw.get("exit_point", {})
    initial_label = st_map.get(entry.get("target_state", ""), entry.get("target_state", ""))
    terminal_label = st_map.get(exit_point.get("source_state", ""), exit_point.get("source_state", ""))

    for s in states:
        if s.label == initial_label:
            s.is_initial = True
        if s.label == terminal_label:
            s.is_terminal = True

    # Load transitions — skip optional_parallel_feature, fix typos, deduplicate
    seen_tids: Dict[str, FSMTransition] = {}
    tid_counter = 0

    for t in raw.get("transitions", []):
        # Skip optional parallel features
        if t.get("type") == "optional_parallel_feature":
            continue

        from_st = st_map.get(t.get("from", ""), t.get("from", ""))
        to_st = st_map.get(t.get("to", ""), t.get("to", ""))
        evcc_refs = _fix_v20g0(t.get("evcc_refs", []))
        secc_refs = _fix_v20g0(t.get("secc_refs", []))
        all_refs = set(evcc_refs + secc_refs)
        is_self_loop = (from_st == to_st)

        # Check for duplicate transition (same from→to with same or overlapping refs)
        dedup_key = f"{from_st}->{to_st}"
        original_id = str(t.get("id", ""))

        # If we've already seen this exact from→to, merge refs
        if dedup_key in seen_tids:
            existing = seen_tids[dedup_key]
            merged_evcc = sorted(set(existing.evcc_refs + evcc_refs))
            merged_secc = sorted(set(existing.secc_refs + secc_refs))
            existing.evcc_refs = merged_evcc
            existing.secc_refs = merged_secc
            existing.all_refs = set(merged_evcc + merged_secc)
            continue

        tid_counter += 1
        trans = FSMTransition(
            tid=f"t{tid_counter}",
            from_st=from_st,
            to_st=to_st,
            is_self_loop=is_self_loop,
            evcc_refs=evcc_refs,
            secc_refs=secc_refs,
            all_refs=all_refs,
        )
        seen_tids[dedup_key] = trans

    transitions = list(seen_tids.values())

    # Detect renegotiation loop (terminal → some earlier state)
    has_reneg = any(
        t.from_st == terminal_label and t.to_st != terminal_label
        for t in transitions
    )

    return FSMGroundTruth(
        mode=mode.upper(),
        fsm_id=raw.get("fsm_id", ""),
        title=raw.get("title", ""),
        initial_state=initial_label,
        terminal_states=[terminal_label],
        states=states,
        transitions=transitions,
        entry_evcc_refs=_fix_v20g0(entry.get("evcc_refs", [])),
        entry_secc_refs=_fix_v20g0(entry.get("secc_refs", [])),
        exit_evcc_refs=_fix_v20g0(exit_point.get("evcc_refs", [])),
        exit_secc_refs=_fix_v20g0(exit_point.get("secc_refs", [])),
        has_renegotiation=has_reneg,
    )


def load_all_fsms(fsm_dir: Path) -> Dict[str, FSMGroundTruth]:
    """Load all 4 FSM JSONs from a directory."""
    mode_files = {
        "AC": "ac_sequence.json",
        "DC": "dc_sequence.json",
        "WPT": "wpt_sequence.json",
        "ACDP": "acdp_sequence.json",
    }
    result: Dict[str, FSMGroundTruth] = {}
    for mode, filename in mode_files.items():
        path = fsm_dir / filename
        if path.exists():
            result[mode] = load_fsm_json(path, mode)
    return result
