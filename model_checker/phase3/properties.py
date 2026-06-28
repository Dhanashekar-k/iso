"""Derive verification properties (safety, liveness, fairness) for the IR.

Properties come from three sources:
1. Phase 2 safety_property_candidate / liveness_property_candidate facts
2. Structural properties derived from the FSM topology
3. Fairness constraints for self-loops
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Set

from .fsm_loader import FSMGroundTruth
from .fact_index import FactIndex

logger = logging.getLogger(__name__)


def derive_properties(
    ir: Dict[str, Any],
    fsm: FSMGroundTruth,
    fact_index: FactIndex,
    common_states: Set[str] | None = None,
) -> Dict[str, List[Dict[str, Any]]]:
    """Derive all verification properties for a mode and attach to IR.

    Args:
        ir: The intermediate representation for this mode.
        fsm: FSM ground truth for this mode.
        fact_index: Indexed Phase 2 facts.
        common_states: Set of state labels shared across ALL modes.
            Used to identify mode-specific states (= this mode's states minus common).
            If None, all states are treated as potentially mode-specific.

    Returns {"safety": [...], "liveness": [...], "fairness": [...]}.
    """
    safety = []
    liveness = []
    fairness = []

    mode = fsm.mode
    terminal_set = set(fsm.terminal_states)
    terminal = fsm.terminal_states[0] if fsm.terminal_states else None
    state_labels = fsm.state_labels

    # Mode-specific states: states in this FSM but NOT in the common set
    if common_states:
        mode_specific_states = set(state_labels) - common_states
    else:
        mode_specific_states = set()

    # ------------------------------------------------------------------
    # 1. Structural safety properties
    # ------------------------------------------------------------------

    # S1: No charging without authorization.
    # Derived purely from FSM topology: find a "gateway" state that sits
    # between the common prefix and the mode-specific states. The last
    # common state before any mode-specific state is the authorization gate.
    # We find it by looking at which common states have outgoing transitions
    # to mode-specific states.
    gate_states = set()
    for t in fsm.transitions:
        if t.from_st not in mode_specific_states and t.to_st in mode_specific_states:
            if t.from_st not in terminal_set:
                gate_states.add(t.from_st)

    # For each gate → mode-specific path, the gate must be visited first
    for gate in sorted(gate_states):
        for cs in sorted(mode_specific_states - terminal_set):
            safety.append({
                "id": f"S_{mode}_{gate}_before_{cs}",
                "type": "safety",
                "source": "structural",
                "description": f"EVCC must pass through {gate} before reaching {cs}",
                "ctl_template": f"AG(evcc.state = {cs} -> evcc.passed_{gate})",
                "related_states": [gate, cs],
                "requirement_ids": [],
            })

    # S2: Deadlock freedom — every non-terminal state can reach SessionStop
    safety.append({
        "id": f"S_{mode}_deadlock_free",
        "type": "safety",
        "source": "structural",
        "description": f"From any reachable state, {terminal} is eventually reachable",
        "ctl_template": f"AG(EF(evcc.state = {terminal}))",
        "related_states": [terminal],
        "requirement_ids": [],
    })

    # S3: Request/response alternation
    safety.append({
        "id": f"S_{mode}_req_res_alternation",
        "type": "safety",
        "source": "structural",
        "description": "EVCC and SECC strictly alternate: no two consecutive requests without a response",
        "ctl_template": "AG(channel = req_sent -> AX(channel != req_sent))",
        "related_states": [],
        "requirement_ids": [],
    })

    # S4: Initial state correctness
    safety.append({
        "id": f"S_{mode}_initial_state",
        "type": "safety",
        "source": "structural",
        "description": f"EVCC always starts in {fsm.initial_state}",
        "ctl_template": f"INIT evcc.state = {fsm.initial_state}",
        "related_states": [fsm.initial_state],
        "requirement_ids": fsm.entry_evcc_refs + fsm.entry_secc_refs,
    })

    # S5: Auto-detect ordering constraints from FSM topology.
    # If state A has a transition to state B, and both are mode-specific
    # (non-common) states, then A must be visited before B.
    _derive_ordering_properties(safety, fsm, state_labels, mode, mode_specific_states)

    # S6: Auto-detect "must visit X before terminal" from FSM structure.
    # Any state that is the ONLY predecessor of the terminal (excluding
    # error-exit transitions) must be visited for normal termination.
    if terminal:
        _derive_pre_terminal_properties(safety, fsm, state_labels, terminal, mode)

    # ------------------------------------------------------------------
    # 2. Structural liveness properties
    # ------------------------------------------------------------------

    # L1: Every self-loop eventually exits
    self_loop_states = set()
    for t in fsm.transitions:
        if t.is_self_loop:
            self_loop_states.add(t.from_st)

    for sl_state in sorted(self_loop_states):
        liveness.append({
            "id": f"L_{mode}_exit_{sl_state}",
            "type": "liveness",
            "source": "structural",
            "description": f"Self-loop at {sl_state} must eventually exit",
            "ctl_template": f"AG(evcc.state = {sl_state} -> AF(evcc.state != {sl_state}))",
            "related_states": [sl_state],
            "requirement_ids": [],
        })

    # L2: Session eventually terminates
    if terminal:
        liveness.append({
            "id": f"L_{mode}_session_terminates",
            "type": "liveness",
            "source": "structural",
            "description": f"Every session eventually reaches {terminal}",
            "ctl_template": f"AF(evcc.state = {terminal})",
            "related_states": [terminal],
            "requirement_ids": [],
        })

    # Note: L1 already covers charge loops since they are self-loops.
    # No separate charge-loop property needed.

    # ------------------------------------------------------------------
    # 3. Fairness constraints
    # ------------------------------------------------------------------

    # FAIRNESS for every self-loop: prevent the model checker from
    # choosing to stay in the self-loop forever
    for sl_state in sorted(self_loop_states):
        fairness.append({
            "id": f"F_{mode}_{sl_state}",
            "type": "fairness",
            "source": "structural",
            "description": f"Fairness: self-loop at {sl_state} is not taken infinitely often",
            "nusmv_template": f"FAIRNESS !(evcc.state = {sl_state})",
            "related_states": [sl_state],
        })

    # ------------------------------------------------------------------
    # 4. Phase 2 property candidates
    # ------------------------------------------------------------------

    # Collect all V2G20 refs in this mode's FSM
    mode_refs: Set[str] = set()
    for t in fsm.transitions:
        mode_refs.update(t.all_refs)

    # Safety candidates from Phase 2
    for fact in fact_index.safety_candidates:
        fact_refs = set(fact.get("requirement_ids", []))
        # Include if fact refs overlap with mode refs, or if tagged for this mode
        tags = [t.upper() for t in fact.get("scenario_tags", [])]
        relevant = bool(fact_refs & mode_refs) or mode in tags or "COMMON" in tags

        if relevant:
            safety.append({
                "id": f"S_{mode}_p2_{fact.get('fact_id', 'unknown')}",
                "type": "safety",
                "source": "phase2",
                "description": fact.get("description") or fact.get("property") or fact.get("name", ""),
                "ctl_template": "",  # To be converted in Phase 4
                "related_states": [],
                "requirement_ids": fact.get("requirement_ids", []),
                "fact_id": fact.get("fact_id"),
            })

    # Liveness candidates from Phase 2
    for fact in fact_index.liveness_candidates:
        fact_refs = set(fact.get("requirement_ids", []))
        tags = [t.upper() for t in fact.get("scenario_tags", [])]
        relevant = bool(fact_refs & mode_refs) or mode in tags or "COMMON" in tags

        if relevant:
            liveness.append({
                "id": f"L_{mode}_p2_{fact.get('fact_id', 'unknown')}",
                "type": "liveness",
                "source": "phase2",
                "description": fact.get("description") or fact.get("property") or fact.get("name", ""),
                "ctl_template": "",
                "related_states": [],
                "requirement_ids": fact.get("requirement_ids", []),
                "fact_id": fact.get("fact_id"),
            })

    # Security requirements → safety properties
    for fact in fact_index.security_requirements:
        fact_refs = set(fact.get("requirement_ids", []))
        tags = [t.upper() for t in fact.get("scenario_tags", [])]
        relevant = bool(fact_refs & mode_refs) or mode in tags or "COMMON" in tags

        if relevant:
            safety.append({
                "id": f"S_{mode}_sec_{fact.get('fact_id', 'unknown')}",
                "type": "safety",
                "source": "phase2_security",
                "description": fact.get("description") or fact.get("requirement") or fact.get("name", ""),
                "ctl_template": "",
                "related_states": [],
                "requirement_ids": fact.get("requirement_ids", []),
                "fact_id": fact.get("fact_id"),
            })

    return {
        "safety": safety,
        "liveness": liveness,
        "fairness": fairness,
    }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _derive_ordering_properties(
    safety: List[Dict[str, Any]],
    fsm: FSMGroundTruth,
    state_labels: List[str],
    mode: str,
    mode_specific_states: Set[str],
) -> None:
    """Auto-derive ordering safety properties from FSM transitions.

    For each direct transition A→B where both A and B are mode-specific
    states (not in the common set), emit a property that A must be visited
    before B.  Fully data-driven — no hardcoded state names.
    """
    if not mode_specific_states:
        return

    terminal_set = set(fsm.terminal_states)
    seen_pairs: Set[str] = set()
    for t in fsm.transitions:
        if t.is_self_loop:
            continue
        pair_key = f"{t.from_st}->{t.to_st}"
        if pair_key in seen_pairs:
            continue
        if t.from_st in mode_specific_states and t.to_st in mode_specific_states:
            # Only for non-error-exit transitions (not going to terminal)
            if t.to_st not in terminal_set:
                seen_pairs.add(pair_key)
                safety.append({
                    "id": f"S_{mode}_{t.from_st}_before_{t.to_st}",
                    "type": "safety",
                    "source": "structural",
                    "description": f"{t.from_st} must be completed before {t.to_st}",
                    "ctl_template": f"AG(evcc.state = {t.to_st} -> evcc.passed_{t.from_st})",
                    "related_states": [t.from_st, t.to_st],
                    "requirement_ids": t.evcc_refs + t.secc_refs,
                })


def _derive_pre_terminal_properties(
    safety: List[Dict[str, Any]],
    fsm: FSMGroundTruth,
    state_labels: List[str],
    terminal: str,
    mode: str,
) -> None:
    """Auto-derive 'must visit X before terminal' properties.

    Finds states that are the only non-error path to the terminal state.
    E.g., WeldingDetection in DC, Disconnect in ACDP.
    """
    # Find all transitions to terminal that are NOT error exits
    # Error exits = transitions to terminal that exist from many states
    # (detected by ref frequency, same logic as reconciler)
    terminal_set = set(fsm.terminal_states)
    to_terminal = [
        t for t in fsm.transitions
        if t.to_st in terminal_set and t.from_st not in terminal_set and not t.is_self_loop
    ]

    # Count how many distinct source states have to-terminal transitions
    # with each ref — refs appearing on 3+ transitions are error-exit refs
    ref_counts: Dict[str, int] = {}
    for t in to_terminal:
        for ref in t.all_refs:
            ref_counts[ref] = ref_counts.get(ref, 0) + 1
    error_refs = {ref for ref, c in ref_counts.items() if c >= 3}

    # Non-error to-terminal transitions
    normal_to_terminal = [
        t for t in to_terminal
        if not (t.all_refs & error_refs)
    ]

    # States that are the source of normal-exit transitions
    for t in normal_to_terminal:
        source = t.from_st
        if source != terminal:
            safety.append({
                "id": f"S_{mode}_{source}_before_stop",
                "type": "safety",
                "source": "structural",
                "description": f"{source} should be visited before normal {terminal}",
                "ctl_template": f"AG(evcc.state = {terminal} & !error_exit -> evcc.passed_{source})",
                "related_states": [source, terminal],
                "requirement_ids": t.evcc_refs + t.secc_refs,
            })


    # (Helpers _find_state, _find_charging_states, _find_charge_loop_state removed —
    #  all property derivation is now fully data-driven via common_states set.)
