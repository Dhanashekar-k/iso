"""Phase 3 pipeline — orchestrates reconciliation for all modes.

Usage:
    from phase3_reconciler.pipeline import run_phase3

    results = run_phase3(
        fsm_dir=Path("path/to/fsm_jsons"),
        phase2_output_dir=Path("path/to/phase2_output"),
        output_dir=Path("path/to/phase3_output"),
    )
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from .fsm_loader import load_all_fsms, FSMGroundTruth
from .fact_index import load_fact_index, FactIndex
from .reconciler import reconcile_mode
from .properties import derive_properties

logger = logging.getLogger(__name__)


def run_phase3(
    *,
    fsm_dir: Path,
    phase2_output_dir: Path,
    output_dir: Path,
    modes: Optional[List[str]] = None,
    timer_abstract_bound: int = 3,
) -> Dict[str, Any]:
    """Run the full Phase 3 reconciliation pipeline.

    Args:
        fsm_dir: Directory containing {ac,dc,wpt,acdp}_sequence.json
        phase2_output_dir: Directory containing formal_facts_clean.jsonl etc.
        output_dir: Where to write {mode}_ir.json files
        modes: Optional list of modes to process (default: all 4)
        timer_abstract_bound: Upper bound for abstract timer counters (0..N)

    Returns:
        Summary dict with per-mode reports.
    """
    output_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # Load inputs
    # ------------------------------------------------------------------
    logger.info("Loading FSM ground truth from %s", fsm_dir)
    all_fsms = load_all_fsms(fsm_dir)
    logger.info("Loaded %d FSMs: %s", len(all_fsms), list(all_fsms.keys()))

    logger.info("Loading Phase 2 fact index from %s", phase2_output_dir)
    fact_index = load_fact_index(phase2_output_dir)
    logger.info(
        "Indexed %d clean facts (%d unique V2G20 refs, %d fact types)",
        len(fact_index.facts),
        len(fact_index.by_req),
        len(fact_index.by_type),
    )

    # Compute common states: intersection of all loaded FSM state sets.
    # States NOT in this set are mode-specific (used for property derivation).
    all_state_sets = [set(fsm.state_labels) for fsm in all_fsms.values()]
    if len(all_state_sets) >= 2:
        common_states = all_state_sets[0]
        for ss in all_state_sets[1:]:
            common_states = common_states & ss
    elif all_state_sets:
        common_states = set()  # Only one mode loaded, can't compute intersection
    else:
        common_states = set()
    logger.info("Common states across all modes: %s", sorted(common_states))

    # Filter modes if specified
    if modes:
        target_modes = [m.upper() for m in modes]
    else:
        target_modes = list(all_fsms.keys())

    # ------------------------------------------------------------------
    # Reconcile each mode
    # ------------------------------------------------------------------
    results: Dict[str, Any] = {"modes": {}, "summary": {}}

    for mode in target_modes:
        fsm = all_fsms.get(mode)
        if fsm is None:
            logger.warning("No FSM found for mode %s, skipping", mode)
            continue

        logger.info("=" * 60)
        logger.info("Reconciling mode: %s (%d states, %d transitions)",
                     mode, len(fsm.states), len(fsm.transitions))

        # Build IR
        ir = reconcile_mode(fsm, fact_index, timer_abstract_bound=timer_abstract_bound)

        # Derive properties
        props = derive_properties(ir, fsm, fact_index, common_states=common_states)
        ir["properties"] = props

        # Write IR JSON
        ir_path = output_dir / f"{mode.lower()}_ir.json"
        with open(ir_path, "w", encoding="utf-8") as f:
            json.dump(ir, f, indent=2, ensure_ascii=False, default=str)
        logger.info("Wrote IR to %s", ir_path)

        # Log reconciliation report
        report = ir["reconciliation_report"]
        logger.info(
            "  States: %d | Transitions: %d | Enriched: %d (%.0f%%)",
            report["fsm_states"],
            report["fsm_transitions"],
            report["transitions_enriched"],
            100 * report["transitions_enriched"] / max(1, report["fsm_transitions"]),
        )
        logger.info(
            "  Guards: %d | Timers: %d | V2G20 ref match: %.1f%%",
            report["transitions_with_guards"],
            report["transitions_with_timers"],
            report["ref_match_percent"],
        )
        logger.info(
            "  Properties — safety: %d | liveness: %d | fairness: %d",
            len(props["safety"]),
            len(props["liveness"]),
            len(props["fairness"]),
        )

        results["modes"][mode] = {
            "ir_path": str(ir_path),
            "report": report,
            "property_counts": {
                "safety": len(props["safety"]),
                "liveness": len(props["liveness"]),
                "fairness": len(props["fairness"]),
            },
        }

    # ------------------------------------------------------------------
    # Summary
    # ------------------------------------------------------------------
    total_states = sum(
        r["report"]["fsm_states"] for r in results["modes"].values()
    )
    total_transitions = sum(
        r["report"]["fsm_transitions"] for r in results["modes"].values()
    )
    total_enriched = sum(
        r["report"]["transitions_enriched"] for r in results["modes"].values()
    )
    total_safety = sum(
        r["property_counts"]["safety"] for r in results["modes"].values()
    )
    total_liveness = sum(
        r["property_counts"]["liveness"] for r in results["modes"].values()
    )
    total_fairness = sum(
        r["property_counts"]["fairness"] for r in results["modes"].values()
    )

    results["summary"] = {
        "modes_processed": len(results["modes"]),
        "total_states": total_states,
        "total_transitions": total_transitions,
        "total_enriched": total_enriched,
        "enrichment_percent": round(100 * total_enriched / max(1, total_transitions), 1),
        "total_safety_properties": total_safety,
        "total_liveness_properties": total_liveness,
        "total_fairness_constraints": total_fairness,
        "phase2_facts_loaded": len(fact_index.facts),
    }

    # Write summary
    summary_path = output_dir / "reconciliation_summary.json"
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False, default=str)
    logger.info("Wrote summary to %s", summary_path)

    logger.info("=" * 60)
    logger.info("Phase 3 complete. Processed %d modes.", len(results["modes"]))
    logger.info(
        "Total: %d states, %d transitions (%d enriched = %.1f%%)",
        total_states, total_transitions, total_enriched,
        results["summary"]["enrichment_percent"],
    )
    logger.info(
        "Properties: %d safety + %d liveness + %d fairness = %d total",
        total_safety, total_liveness, total_fairness,
        total_safety + total_liveness + total_fairness,
    )

    return results
