#!/usr/bin/env python3
"""Run Phase 4 — Generate a unified NuSMV model from Phase 3 IR JSONs.

Usage:
    python run_phase4.py \\
        --ir-dir ./phase3_output \\
        --output  ./iso15118_20.smv

    # Include only specific modes:
    python run_phase4.py \\
        --ir-dir ./phase3_output \\
        --output  ./iso15118_20.smv \\
        --modes AC DC
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Phase 4: Generate unified NuSMV model from Phase 3 IR"
    )
    parser.add_argument(
        "--ir-dir",
        type=Path,
        required=True,
        help="Directory containing {mode}_ir.json files (Phase 3 output)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("iso15118_20.smv"),
        help="Output .smv file path (default: iso15118_20.smv)",
    )
    parser.add_argument(
        "--modes",
        nargs="*",
        default=None,
        help="Modes to include (default: all). E.g. --modes AC DC",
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
    if not args.ir_dir.is_dir():
        print(f"ERROR: IR directory not found: {args.ir_dir}", file=sys.stderr)
        sys.exit(1)

    ir_files = list(args.ir_dir.glob("*_ir.json"))
    if not ir_files:
        print(f"ERROR: No *_ir.json files found in {args.ir_dir}", file=sys.stderr)
        sys.exit(1)

    print(f"IR files found: {', '.join(f.name for f in ir_files)}")
    print(f"Output: {args.output}")
    print()

    # Run Phase 4
    from phase4.pipeline import run_phase4

    summary = run_phase4(
        ir_dir=args.ir_dir,
        output_path=args.output,
        modes=args.modes,
    )

    # Print summary
    print()
    print("=" * 60)
    print("PHASE 4 CODE GENERATION SUMMARY")
    print("=" * 60)
    print(f"  Modes:             {', '.join(summary['modes'])}")
    print(f"  Union states:      {summary['total_states']}")
    print(f"  Response codes:    {', '.join(summary['response_codes'])}")
    print(f"  Timers:            {summary['timers']} ({', '.join(summary['timer_names'])})")
    print(f"  Tracking flags:    {len(summary['tracking_flags'])}")
    print(f"  Self-loop states:  {len(summary['self_loop_states'])}")
    print(f"  CTL specs (auto):  {summary['auto_ctl_specs']}")
    print(f"  CTL specs (manual):{summary['manual_specs']}")
    print(f"  FAIRNESS:          {summary['fairness_constraints']}")
    print(f"  Model size:        {summary['smv_lines']} lines")
    print(f"  Output:            {summary['output_path']}")
    print("=" * 60)
    print()


if __name__ == "__main__":
    main()
