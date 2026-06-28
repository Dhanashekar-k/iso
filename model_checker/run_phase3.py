#!/usr/bin/env python3
"""Run Phase 3 — Reconciliation of FSM ground truth with Phase 2 formal facts.

Usage:
    python run_phase3.py \
        --fsm-dir ./fsm_jsons \
        --phase2-dir ./phase2_output \
        --output-dir ./phase3_output

    # Process a single mode:
    python run_phase3.py \
        --fsm-dir ./fsm_jsons \
        --phase2-dir ./phase2_output \
        --output-dir ./phase3_output \
        --modes AC
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Phase 3: Reconcile FSM ground truth with Phase 2 formal facts → IR JSON"
    )
    parser.add_argument(
        "--fsm-dir",
        type=Path,
        required=True,
        help="Directory containing {ac,dc,wpt,acdp}_sequence.json",
    )
    parser.add_argument(
        "--phase2-dir",
        type=Path,
        required=True,
        help="Directory containing formal_facts_clean.jsonl (Phase 2 output)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
        help="Directory to write {mode}_ir.json files",
    )
    parser.add_argument(
        "--modes",
        nargs="*",
        default=None,
        help="Modes to process (default: all). E.g. --modes AC DC",
    )
    parser.add_argument(
        "--timer-bound",
        type=int,
        default=3,
        help="Upper bound for abstract timer counters in NuSMV (0..N, default: 3)",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging level (default: INFO)",
    )

    args = parser.parse_args()

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
        datefmt="%H:%M:%S",
    )

    # Validate inputs
    if not args.fsm_dir.is_dir():
        print(f"ERROR: FSM directory not found: {args.fsm_dir}", file=sys.stderr)
        sys.exit(1)

    if not args.phase2_dir.is_dir():
        print(f"ERROR: Phase 2 output directory not found: {args.phase2_dir}", file=sys.stderr)
        sys.exit(1)

    clean_path = args.phase2_dir / "formal_facts_clean.jsonl"
    if not clean_path.exists():
        print(f"ERROR: formal_facts_clean.jsonl not found in {args.phase2_dir}", file=sys.stderr)
        sys.exit(1)

    # Check FSM files exist
    expected = ["ac_sequence.json", "dc_sequence.json", "wpt_sequence.json", "acdp_sequence.json"]
    found = [f for f in expected if (args.fsm_dir / f).exists()]
    if not found:
        print(f"ERROR: No FSM sequence JSONs found in {args.fsm_dir}", file=sys.stderr)
        print(f"  Expected: {', '.join(expected)}", file=sys.stderr)
        sys.exit(1)

    print(f"FSM files found: {', '.join(found)}")
    print(f"Phase 2 output: {clean_path}")
    print(f"Output dir: {args.output_dir}")
    print()

    # Run Phase 3
    from phase3.pipeline import run_phase3

    results = run_phase3(
        fsm_dir=args.fsm_dir,
        phase2_output_dir=args.phase2_dir,
        output_dir=args.output_dir,
        modes=args.modes,
        timer_abstract_bound=args.timer_bound,
    )

    # Print summary
    summary = results.get("summary", {})
    print()
    print("=" * 60)
    print("PHASE 3 RECONCILIATION SUMMARY")
    print("=" * 60)
    print(f"  Modes processed:       {summary.get('modes_processed', 0)}")
    print(f"  Total states:          {summary.get('total_states', 0)}")
    print(f"  Total transitions:     {summary.get('total_transitions', 0)}")
    print(f"  Transitions enriched:  {summary.get('total_enriched', 0)} "
          f"({summary.get('enrichment_percent', 0)}%)")
    print(f"  Phase 2 facts used:    {summary.get('phase2_facts_loaded', 0)}")
    print(f"  Safety properties:     {summary.get('total_safety_properties', 0)}")
    print(f"  Liveness properties:   {summary.get('total_liveness_properties', 0)}")
    print(f"  Fairness constraints:  {summary.get('total_fairness_constraints', 0)}")
    print("=" * 60)

    # Per-mode details
    for mode, info in results.get("modes", {}).items():
        report = info.get("report", {})
        props = info.get("property_counts", {})
        print(f"\n  {mode}:")
        print(f"    States: {report.get('fsm_states', 0)} | "
              f"Transitions: {report.get('fsm_transitions', 0)} | "
              f"Enriched: {report.get('transitions_enriched', 0)}")
        print(f"    Guards: {report.get('transitions_with_guards', 0)} | "
              f"Timers: {report.get('transitions_with_timers', 0)} | "
              f"V2G20 match: {report.get('ref_match_percent', 0)}%")
        print(f"    Properties: {props.get('safety', 0)} safety + "
              f"{props.get('liveness', 0)} liveness + "
              f"{props.get('fairness', 0)} fairness")
        print(f"    Output: {info.get('ir_path', '')}")

    print()


if __name__ == "__main__":
    main()
