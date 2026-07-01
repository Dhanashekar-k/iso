"""Load Phase 3 IR JSONs and compute unified data structures for NuSMV codegen.

Builds a single ``UnifiedIR`` object that holds:
- Union of all states across the four charging modes
- Per-(mode, state, response_code) transition table for EVCC
- Per-(mode, state) valid response-code set for SECC
- Merged timer definitions with parsed applies_to_states
- Collected properties and the tracking flags they require
- Set of self-loop states (need FAIRNESS constraints)
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import logging

logger = logging.getLogger(__name__)

# ======================================================================
# Response-code & timer-name sanitization
# ======================================================================

# Canonical ISO 15118-20 response codes that NuSMV should model.
# Everything else from LLM extraction is noise.
_CANONICAL_RESPONSE_CODES = {
    "OK",
    "FAILED",
    "Ongoing",
    "OK_NewSessionEstablished",
    "OK_SuccessfulNegotiation",
    "WARNING",
    "WARNING_PowerToleranceNotConfirmed",
    "OK_CertificateExpiresSoon",
    "OK_OldSessionJoined",
}

# Patterns that flag a response-code value as LLM noise
_RC_NOISE_PATTERNS = [
    re.compile(r"^V2G20-", re.IGNORECASE),
    re.compile(r"ResponseCode\s+per", re.IGNORECASE),
    re.compile(r"\[V2G20-", re.IGNORECASE),
    re.compile(r"^\d"),  # starts with a digit
]


def _is_valid_response_code(rc: str) -> bool:
    """Return True if *rc* looks like a real ISO 15118-20 response code."""
    if rc in _CANONICAL_RESPONSE_CODES:
        return True
    # Reject obvious noise
    for pat in _RC_NOISE_PATTERNS:
        if pat.search(rc):
            return False
    # Reject values with brackets, quotes, or extremely long strings
    if len(rc) > 50 or "[" in rc or '"' in rc:
        return False
    return True


def _sanitize_identifier(name: str) -> str:
    """Convert an arbitrary string into a valid NuSMV identifier.

    Rules: starts with a letter or underscore, contains only
    [A-Za-z0-9_].  Spaces, parens, dots, etc. are replaced.
    """
    # Replace common separators with underscores
    s = re.sub(r"[\s\-\.\(\)\[\]\{\},;:/'\"]+", "_", name)
    # Remove any remaining non-alphanumeric characters (except underscore)
    s = re.sub(r"[^A-Za-z0-9_]", "", s)
    # Strip leading/trailing underscores and collapse runs
    s = re.sub(r"_+", "_", s).strip("_")
    # Ensure it starts with a letter or underscore
    if s and s[0].isdigit():
        s = "_" + s
    return s or "unnamed"


def _is_valid_timer_name(name: str) -> bool:
    """Return True if a timer name is plausibly a real protocol timer."""
    if not name or len(name) > 80:
        return False
    lower = name.lower()

    # Reject purely numeric strings like "3.61"
    stripped = name.strip()
    # Match "timer (3.61)" or bare numbers
    if re.match(r"^(timer\s*)?\(?\d+(\.\d+)?\)?$", stripped, re.IGNORECASE):
        return False

    # Reject known non-timer field names the LLM confuses with timers
    _NOT_TIMERS = {"timestamp", "ackdelay", "ackmaxdelay"}
    if lower.replace("_", "").replace(" ", "") in _NOT_TIMERS:
        return False

    # Reject entries with brackets/parens (generic parameterized forms)
    # e.g. "V2G_EVCC_Msg_Timeout(MessageType)" — keep the specific
    # instantiations like V2G_EVCC_Msg_Timeout_ACDP_ConnectReq instead
    if "(" in name or "[" in name:
        return False

    # Reject entries that don't look like timer identifiers at all
    noise_markers = ["per ", "see ", "refer", "table", "figure"]
    for marker in noise_markers:
        if marker in lower:
            return False

    return True


class UnifiedIR:
    """Unified representation of all charging modes for NuSMV codegen."""

    def __init__(self, mode_irs: Dict[str, Dict[str, Any]]) -> None:
        self.mode_irs = mode_irs
        self.modes = sorted(mode_irs.keys())

        self._compute_state_union()
        self._compute_response_codes()
        self._build_transition_tables()
        self._collect_timers()
        self._collect_properties()
        self._compute_tracking_flags()
        self._collect_self_loop_states()

    # ------------------------------------------------------------------
    # State union
    # ------------------------------------------------------------------

    def _compute_state_union(self) -> None:
        """Compute the union of all states across modes, preserving order."""
        self.all_states: List[str] = []
        seen: Set[str] = set()
        for mode in self.modes:
            for state in self.mode_irs[mode]["states"]:
                sid = state["id"]
                if sid not in seen:
                    seen.add(sid)
                    self.all_states.append(sid)

        self.initial_states: Dict[str, str] = {}
        self.terminal_states: Dict[str, List[str]] = {}
        self.renegotiation: Dict[str, bool] = {}
        self.mode_states: Dict[str, List[str]] = {}

        for mode in self.modes:
            ir = self.mode_irs[mode]
            self.initial_states[mode] = ir["initial_state"]
            self.terminal_states[mode] = ir["terminal_states"]
            self.renegotiation[mode] = ir.get("has_renegotiation", False)
            self.mode_states[mode] = [s["id"] for s in ir["states"]]

    # ------------------------------------------------------------------
    # Response codes
    # ------------------------------------------------------------------

    def _compute_response_codes(self) -> None:
        codes: Set[str] = set()
        rejected: Set[str] = set()
        for mode in self.modes:
            for trans in self.mode_irs[mode]["transitions"]:
                for rc in trans["response_code_behavior"]:
                    if _is_valid_response_code(rc):
                        codes.add(rc)
                    else:
                        rejected.add(rc)
        if rejected:
            logger.info("Filtered %d noisy response codes: %s",
                        len(rejected), sorted(rejected))
        self.all_response_codes = sorted(codes)
        self._rejected_rcs = rejected

    # ------------------------------------------------------------------
    # Transition tables
    # ------------------------------------------------------------------

    def _build_transition_tables(self) -> None:
        """Build lookup tables consumed by the EVCC and SECC modules.

        ``evcc_transitions[(mode, state, rc)]``  → set of target states
        ``secc_valid_codes[(mode, state)]``       → set of valid response codes
        ``transition_refs[(mode, state, rc, target)]`` → V2G20 ref list
        ``transition_guards[(mode, state, rc)]``  → guard description list
        """
        self.evcc_transitions: Dict[Tuple[str, str, str], Set[str]] = defaultdict(set)
        self.secc_valid_codes: Dict[Tuple[str, str], Set[str]] = defaultdict(set)
        self.transition_refs: Dict[Tuple[str, str, str, str], List[str]] = defaultdict(list)
        self.transition_guards: Dict[Tuple[str, str, str], List[str]] = defaultdict(list)

        for mode in self.modes:
            for trans in self.mode_irs[mode]["transitions"]:
                from_st = trans["from"]
                to_st = trans["to"]
                refs = trans.get("evcc_refs", []) + trans.get("secc_refs", [])

                for rc in trans["response_code_behavior"]:
                    # Skip LLM-noise response codes
                    if not _is_valid_response_code(rc):
                        continue

                    self.evcc_transitions[(mode, from_st, rc)].add(to_st)
                    self.secc_valid_codes[(mode, from_st)].add(rc)
                    self.transition_refs[(mode, from_st, rc, to_st)].extend(refs)

                    for g in trans.get("guard_conditions", []):
                        desc = g.get("description", "")
                        gkey = (mode, from_st, rc)
                        if desc and desc not in self.transition_guards[gkey]:
                            self.transition_guards[gkey].append(desc)

    # ------------------------------------------------------------------
    # Timers
    # ------------------------------------------------------------------

    def _collect_timers(self) -> None:
        """Merge timer definitions across modes, filtering noise."""
        self.all_timers: Dict[str, Dict[str, Any]] = {}
        self.timer_modes: Dict[str, Set[str]] = defaultdict(set)
        # Maps raw timer name → sanitized NuSMV-safe name
        self._timer_name_map: Dict[str, str] = {}
        rejected_timers: List[str] = []

        for mode in self.modes:
            for timer in self.mode_irs[mode].get("timers", []):
                raw_name = timer["name"]

                # Filter out LLM noise
                if not _is_valid_timer_name(raw_name):
                    rejected_timers.append(raw_name)
                    continue

                # Sanitize name for NuSMV
                safe_name = _sanitize_identifier(raw_name)
                self._timer_name_map[raw_name] = safe_name
                self.timer_modes[safe_name].add(mode)

                # Parse applies_to_states (Phase 3 may store them as
                # comma-separated strings inside a one-element list)
                applies: List[str] = []
                for item in timer.get("applies_to_states", []):
                    applies.extend(s.strip() for s in str(item).split(",") if s.strip())

                if safe_name not in self.all_timers:
                    self.all_timers[safe_name] = {
                        "name": safe_name,
                        "raw_name": raw_name,
                        "owner": timer.get("owner", "unknown"),
                        "applies_to_states": list(dict.fromkeys(applies)),
                        "on_expiry": timer.get("on_expiry", "session_stop"),
                        "abstract_bound": timer.get("abstract_bound", 3),
                        "requirement_ids": timer.get("requirement_ids", []),
                    }
                else:
                    existing = set(self.all_timers[safe_name]["applies_to_states"])
                    for s in applies:
                        if s not in existing:
                            existing.add(s)
                            self.all_timers[safe_name]["applies_to_states"].append(s)

        if rejected_timers:
            logger.info("Filtered %d noisy timer names: %s",
                        len(rejected_timers), rejected_timers)

        # Global bound (should be uniform, but take the max just in case)
        self.timer_bound = max(
            (t["abstract_bound"] for t in self.all_timers.values()),
            default=3,
        )

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    def _collect_properties(self) -> None:
        self.properties: List[Dict[str, Any]] = []
        for mode in self.modes:
            props = self.mode_irs[mode].get("properties", {})
            for prop_type in ("safety", "liveness", "fairness"):
                for prop in props.get(prop_type, []):
                    entry = dict(prop)
                    entry["_mode"] = mode
                    self.properties.append(entry)

    def _compute_tracking_flags(self) -> None:
        """Scan CTL templates to find which ``passed_X`` flags are needed."""
        self.tracking_flags: Set[str] = set()
        self.needs_error_exit = False

        all_states_set = set(self.all_states)
        for prop in self.properties:
            ctl = prop.get("ctl_template") or ""
            for m in re.finditer(r"passed_(\w+)", ctl):
                flag_state = m.group(1)
                if flag_state in all_states_set:
                    self.tracking_flags.add(flag_state)
            if "error_exit" in ctl:
                self.needs_error_exit = True

    # ------------------------------------------------------------------
    # Self-loop states
    # ------------------------------------------------------------------

    def _collect_self_loop_states(self) -> None:
        self.self_loop_states: Set[str] = set()
        for mode in self.modes:
            for trans in self.mode_irs[mode]["transitions"]:
                if trans["is_self_loop"]:
                    self.self_loop_states.add(trans["from"])


# ======================================================================
# Public loader
# ======================================================================

def load_unified_ir(
    ir_dir: Path,
    modes: Optional[List[str]] = None,
) -> UnifiedIR:
    """Load all ``*_ir.json`` files from *ir_dir* and return a ``UnifiedIR``."""
    mode_irs: Dict[str, Dict[str, Any]] = {}

    for path in sorted(ir_dir.glob("*_ir.json")):
        with open(path, "r", encoding="utf-8") as fh:
            ir = json.load(fh)
        mode = ir["mode"]
        if modes and mode not in [m.upper() for m in modes]:
            continue
        mode_irs[mode] = ir

    if not mode_irs:
        raise FileNotFoundError(f"No IR JSON files found in {ir_dir}")

    return UnifiedIR(mode_irs)
