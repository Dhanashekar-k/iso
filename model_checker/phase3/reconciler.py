"""Core reconciliation logic: merge FSM ground truth with Phase 2 facts → IR.

The FSM JSON is authoritative for structure (states, transitions).
Phase 2 facts enrich transitions with guards, timers, response codes, constraints.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Set

from .fsm_loader import FSMGroundTruth, FSMTransition
from .fact_index import FactIndex

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Message-pair mapping
# ---------------------------------------------------------------------------

# Special state labels that don't follow the simple "{Label}Req/{Label}Res" pattern
_MESSAGE_PAIR_OVERRIDES: Dict[str, Dict[str, str]] = {
    # SupportedAppProtocol uses its own naming in ISO 15118-20
    # but the pattern still works: SupportedAppProtocolReq / SupportedAppProtocolRes
}


def state_to_message_pair(state_label: str) -> Dict[str, Any]:
    """Map a state label to its request/response message pair.

    In ISO 15118-20, each state corresponds to a message exchange:
    state "X" → XReq (sent by EVCC) / XRes (sent by SECC).
    """
    if state_label in _MESSAGE_PAIR_OVERRIDES:
        return _MESSAGE_PAIR_OVERRIDES[state_label]
    return {
        "request": f"{state_label}Req",
        "response": f"{state_label}Res",
        "sender": "evcc",
        "receiver": "secc",
    }


# ---------------------------------------------------------------------------
# Response code behavior derivation
# ---------------------------------------------------------------------------

def _detect_error_exit_refs(fsm: FSMGroundTruth) -> Set[str]:
    """Auto-detect the V2G20 ref(s) used for error-exit transitions.

    Error exits share a common pattern: many states have a transition to
    the terminal state carrying the same ref(s). We find refs that appear
    on 3+ distinct "to-terminal" transitions — those are the error-exit refs.
    """
    terminal_labels = set(fsm.terminal_states)
    ref_counts: Dict[str, int] = {}
    for t in fsm.transitions:
        if t.to_st in terminal_labels and t.from_st not in terminal_labels and not t.is_self_loop:
            for ref in t.all_refs:
                ref_counts[ref] = ref_counts.get(ref, 0) + 1
    # Refs appearing on 3+ error-exit transitions are the "error pattern" refs
    return {ref for ref, count in ref_counts.items() if count >= 3}


def derive_response_code_behavior(
    transition: FSMTransition,
    fsm: FSMGroundTruth,
    fact_index: FactIndex,
    error_exit_refs: Optional[Set[str]] = None,
) -> Dict[str, str]:
    """Derive response code → outcome mapping from transition structure.

    Rules:
    - Self-loop → maps to "self_loop" (Ongoing/Processing response codes)
    - Forward to next state → "OK" response code
    - To terminal with error-exit refs → "FAILED" response code
    - To terminal without error-exit refs → normal exit "OK"
    - Renegotiation (terminal → earlier state) → special "renegotiation"
    """
    behavior: Dict[str, str] = {}
    terminal_labels = set(fsm.terminal_states)

    if transition.is_self_loop:
        behavior["Ongoing"] = "self_loop"
        # Check if Phase 2 response_code facts mention specific codes
        rc_facts = fact_index.response_codes_for_refs(transition.all_refs)
        for rc in rc_facts:
            code = rc.get("response_code") or rc.get("name", "")
            if code and code not in behavior:
                behavior[code] = "self_loop"
    elif transition.to_st in terminal_labels and transition.from_st not in terminal_labels:
        # Detect error exit structurally: does this transition carry the
        # common error-exit refs found across many states?
        if error_exit_refs and (transition.all_refs & error_exit_refs):
            behavior["FAILED"] = "error_to_session_stop"
        else:
            behavior["OK"] = "normal_to_session_stop"
    elif transition.from_st in terminal_labels and transition.to_st not in terminal_labels:
        # Renegotiation loop
        behavior["OK"] = "renegotiation"
    else:
        # Normal forward transition
        behavior["OK"] = "proceed"

    # Enrich with Phase 2 response_code facts
    rc_facts = fact_index.response_codes_for_refs(transition.all_refs)
    for rc in rc_facts:
        code = rc.get("response_code") or rc.get("name", "")
        if code and code not in behavior:
            behavior[code] = "from_phase2"

    return behavior


# ---------------------------------------------------------------------------
# Timer attachment
# ---------------------------------------------------------------------------

def find_timers_for_transition(
    transition: FSMTransition,
    fact_index: FactIndex,
) -> Dict[str, List[str]]:
    """Find timer starts and stops relevant to a transition.

    Returns {"timer_starts": [...], "timer_stops": [...]}.
    """
    timer_starts: List[str] = []
    timer_stops: List[str] = []

    timer_facts = fact_index.timers_for_refs(transition.all_refs)
    for tf in timer_facts:
        tname = tf.get("timer_name", "")
        if not tname:
            continue

        # Heuristic: if the timer's applies_to mentions the target state,
        # it likely starts when entering that state
        applies = str(tf.get("applies_to", "")).lower()
        if transition.to_st.lower() in applies:
            if tname not in timer_starts:
                timer_starts.append(tname)
        # If applies_to mentions the source state, might stop on exit
        if transition.from_st.lower() in applies and not transition.is_self_loop:
            if tname not in timer_stops:
                timer_stops.append(tname)

    return {"timer_starts": timer_starts, "timer_stops": timer_stops}


# ---------------------------------------------------------------------------
# Single-mode reconciliation
# ---------------------------------------------------------------------------

def reconcile_mode(
    fsm: FSMGroundTruth,
    fact_index: FactIndex,
    timer_abstract_bound: int = 3,
) -> Dict[str, Any]:
    """Build the Intermediate Representation for a single charging mode.

    Args:
        fsm: FSM ground truth for one mode.
        fact_index: Indexed Phase 2 formal facts.
        timer_abstract_bound: Upper bound for abstract timer counters in NuSMV (0..N).

    Steps:
    1. Map each state to its message pair
    2. Enrich each transition with guards, response codes, timers, constraints
    3. Collect timers relevant to the mode
    4. Report reconciliation coverage
    """
    mode = fsm.mode

    # Auto-detect error-exit refs from FSM structure (no hardcoded V2G20 IDs)
    error_exit_refs = _detect_error_exit_refs(fsm)
    if error_exit_refs:
        logger.info("  Detected error-exit refs: %s", sorted(error_exit_refs))

    # ------------------------------------------------------------------
    # 1. Build state entries
    # ------------------------------------------------------------------
    ir_states: List[Dict[str, Any]] = []
    for state in fsm.states:
        label = state.label

        # Message pair
        msg_pair = state_to_message_pair(label)

        # Check Phase 2 for matching message_pair facts
        phase2_pairs = fact_index.message_pair_for_state(label)
        if phase2_pairs:
            # Use Phase 2 info to confirm/override sender/receiver
            p2 = phase2_pairs[0]
            msg_pair["sender"] = p2.get("sender", msg_pair["sender"])
            msg_pair["receiver"] = p2.get("receiver", msg_pair["receiver"])
            msg_pair["phase2_confirmed"] = True
        else:
            msg_pair["phase2_confirmed"] = False

        # Find timers active in this state
        state_timers = fact_index.timers_for_state(label)
        timer_names = sorted(set(
            tf.get("timer_name") for tf in state_timers
            if tf.get("timer_name")
        ))

        # Compute incoming/outgoing transition IDs
        incoming = [t.tid for t in fsm.transitions if t.to_st == label and not t.is_self_loop]
        outgoing = [t.tid for t in fsm.transitions if t.from_st == label]
        self_loops = [t.tid for t in fsm.transitions if t.from_st == label and t.is_self_loop]

        ir_states.append({
            "id": label,
            "message_pair": msg_pair,
            "is_initial": state.is_initial,
            "is_terminal": state.is_terminal,
            "timers_active": timer_names,
            "incoming_transitions": incoming,
            "outgoing_transitions": outgoing,
            "self_loop_transitions": self_loops,
        })

    # ------------------------------------------------------------------
    # 2. Build transition entries
    # ------------------------------------------------------------------
    ir_transitions: List[Dict[str, Any]] = []
    enriched_count = 0
    guard_count = 0
    timer_count = 0

    for trans in fsm.transitions:
        # Guard conditions from Phase 2
        guards = fact_index.guard_conditions_for_refs(trans.all_refs)
        guard_descriptions = []
        for g in guards:
            desc = g.get("condition") or g.get("description") or g.get("name", "")
            if desc:
                guard_descriptions.append({
                    "description": desc,
                    "fact_id": g.get("fact_id"),
                    "requirement_ids": g.get("requirement_ids", []),
                })

        # Response code behavior
        rc_behavior = derive_response_code_behavior(trans, fsm, fact_index, error_exit_refs)

        # Timer starts/stops
        timer_info = find_timers_for_transition(trans, fact_index)

        # Field constraints
        constraints = fact_index.field_constraints_for_refs(trans.all_refs)
        constraint_descriptions = []
        for c in constraints:
            desc = c.get("constraint") or c.get("description") or c.get("name", "")
            field_name = c.get("field") or c.get("name", "")
            if desc or field_name:
                constraint_descriptions.append({
                    "field": field_name,
                    "description": desc,
                    "fact_id": c.get("fact_id"),
                    "requirement_ids": c.get("requirement_ids", []),
                })

        # Error handling rules
        error_rules = fact_index.error_rules_for_refs(trans.all_refs)
        error_descriptions = []
        for e in error_rules:
            desc = e.get("rule") or e.get("description") or e.get("name", "")
            if desc:
                error_descriptions.append({
                    "description": desc,
                    "fact_id": e.get("fact_id"),
                    "requirement_ids": e.get("requirement_ids", []),
                })

        # Track enrichment
        enriched_from = []
        all_matched = fact_index.facts_for_refs(trans.all_refs)
        for f in all_matched:
            fid = f.get("fact_id")
            if fid:
                enriched_from.append(fid)

        if enriched_from:
            enriched_count += 1
        if guard_descriptions:
            guard_count += 1
        if timer_info["timer_starts"] or timer_info["timer_stops"]:
            timer_count += 1

        ir_transitions.append({
            "id": trans.tid,
            "from": trans.from_st,
            "to": trans.to_st,
            "is_self_loop": trans.is_self_loop,
            "trigger": f"{trans.from_st}Res",
            "guard_conditions": guard_descriptions,
            "response_code_behavior": rc_behavior,
            "timer_starts": timer_info["timer_starts"],
            "timer_stops": timer_info["timer_stops"],
            "field_constraints": constraint_descriptions,
            "error_handling_rules": error_descriptions,
            "evcc_refs": trans.evcc_refs,
            "secc_refs": trans.secc_refs,
            "enriched_from_phase2": enriched_from,
        })

    # ------------------------------------------------------------------
    # 3. Collect mode-relevant timers
    # ------------------------------------------------------------------
    ir_timers = _collect_mode_timers(fsm, fact_index, timer_abstract_bound)

    # ------------------------------------------------------------------
    # 4. Reconciliation report
    # ------------------------------------------------------------------
    all_fsm_refs: Set[str] = set()
    for t in fsm.transitions:
        all_fsm_refs.update(t.all_refs)
    all_fsm_refs.update(fsm.entry_evcc_refs + fsm.entry_secc_refs)
    all_fsm_refs.update(fsm.exit_evcc_refs + fsm.exit_secc_refs)

    matched_refs = set()
    for ref in all_fsm_refs:
        if fact_index.by_req.get(ref):
            matched_refs.add(ref)

    report = {
        "mode": mode,
        "fsm_states": len(fsm.states),
        "fsm_transitions": len(fsm.transitions),
        "ir_transitions": len(ir_transitions),
        "transitions_enriched": enriched_count,
        "transitions_with_guards": guard_count,
        "transitions_with_timers": timer_count,
        "fsm_v2g20_refs": len(all_fsm_refs),
        "refs_matched_in_phase2": len(matched_refs),
        "ref_match_percent": round(100 * len(matched_refs) / max(1, len(all_fsm_refs)), 1),
        "unmatched_refs": sorted(all_fsm_refs - matched_refs),
    }

    return {
        "mode": mode,
        "fsm_id": fsm.fsm_id,
        "initial_state": fsm.initial_state,
        "terminal_states": fsm.terminal_states,
        "has_renegotiation": fsm.has_renegotiation,
        "states": ir_states,
        "transitions": ir_transitions,
        "timers": ir_timers,
        "properties": {},  # Populated by properties.py
        "reconciliation_report": report,
    }


def _collect_mode_timers(
    fsm: FSMGroundTruth,
    fact_index: FactIndex,
    timer_abstract_bound: int = 3,
) -> List[Dict[str, Any]]:
    """Collect all timers relevant to this mode from Phase 2 facts."""
    mode = fsm.mode
    state_labels = set(s.label for s in fsm.states)
    seen_timers: Dict[str, Dict[str, Any]] = {}

    # Approach 1: Find timers via V2G20 refs on transitions
    all_refs: Set[str] = set()
    for t in fsm.transitions:
        all_refs.update(t.all_refs)

    timer_facts = fact_index.timers_for_refs(all_refs)
    for tf in timer_facts:
        tname = tf.get("timer_name", "")
        if not tname or tname in seen_timers:
            continue

        # Determine which states this timer applies to
        applies_raw = tf.get("applies_to", "")
        if isinstance(applies_raw, list):
            applies_states = [str(x) for x in applies_raw]
        else:
            applies_states = [str(applies_raw)]

        # Determine on_expiry behavior
        on_expiry = "session_stop"  # default for most ISO 15118-20 timers
        error_rules = fact_index.error_rules_for_refs(
            set(tf.get("requirement_ids", []))
        )
        for rule in error_rules:
            desc = str(rule.get("description", "") or rule.get("rule", "")).lower()
            if "terminate" in desc or "stop" in desc:
                on_expiry = "session_stop"
            elif "retry" in desc or "repeat" in desc:
                on_expiry = "retry"

        seen_timers[tname] = {
            "name": tname,
            "owner": tf.get("owner", "unknown"),
            "applies_to_states": applies_states,
            "on_expiry": on_expiry,
            "abstract_bound": timer_abstract_bound,
            "requirement_ids": tf.get("requirement_ids", []),
            "fact_id": tf.get("fact_id"),
        }

    # Approach 2: Find timers by state label matching
    for state_label in state_labels:
        state_timers = fact_index.timers_for_state(state_label)
        for tf in state_timers:
            tname = tf.get("timer_name", "")
            if not tname or tname in seen_timers:
                continue
            seen_timers[tname] = {
                "name": tname,
                "owner": tf.get("owner", "unknown"),
                "applies_to_states": [state_label],
                "on_expiry": "session_stop",
                "abstract_bound": timer_abstract_bound,
                "requirement_ids": tf.get("requirement_ids", []),
                "fact_id": tf.get("fact_id"),
            }

    # Approach 3: scenario-tagged timers
    scenario_timers = fact_index.by_scenario.get(mode, [])
    for tf in scenario_timers:
        if tf.get("fact_type") != "timer":
            continue
        tname = tf.get("timer_name", "")
        if not tname or tname in seen_timers:
            continue
        seen_timers[tname] = {
            "name": tname,
            "owner": tf.get("owner", "unknown"),
            "applies_to_states": [],
            "on_expiry": "session_stop",
            "abstract_bound": timer_abstract_bound,
            "requirement_ids": tf.get("requirement_ids", []),
            "fact_id": tf.get("fact_id"),
        }

    return list(seen_timers.values())
