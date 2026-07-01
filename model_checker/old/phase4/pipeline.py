"""Phase 4 pipeline — load IR JSONs, generate NuSMV, write output.

Usage:
    from phase4_codegen.pipeline import run_phase4

    result = run_phase4(
        ir_dir=Path("phase3_output"),
        output_path=Path("iso15118_20.smv"),
    )
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from .ir_loader import load_unified_ir
from .codegen import NuSMVGenerator

logger = logging.getLogger(__name__)


def run_phase4(
    *,
    ir_dir: Path,
    output_path: Path,
    modes: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Run the full Phase 4 code-generation pipeline.

    Args:
        ir_dir: Directory containing ``{mode}_ir.json`` files from Phase 3.
        output_path: Where to write the unified ``.smv`` model file.
        modes: Optional subset of modes to include (default: all found).

    Returns:
        Summary dict with statistics about the generated model.
    """
    # ------------------------------------------------------------------
    # 1. Load unified IR
    # ------------------------------------------------------------------
    logger.info("Loading IR JSONs from %s", ir_dir)
    uir = load_unified_ir(ir_dir, modes=modes)
    logger.info(
        "Loaded %d modes: %s  (%d unique states, %d response codes)",
        len(uir.modes),
        uir.modes,
        len(uir.all_states),
        len(uir.all_response_codes),
    )
    logger.info("Timers: %d  |  Tracking flags: %d  |  Self-loop states: %d",
                len(uir.all_timers), len(uir.tracking_flags), len(uir.self_loop_states))

    # ------------------------------------------------------------------
    # 2. Generate NuSMV code
    # ------------------------------------------------------------------
    logger.info("Generating NuSMV model …")
    gen = NuSMVGenerator(uir)
    smv_code = gen.generate()

    line_count = smv_code.count("\n") + 1
    logger.info("Generated %d lines of NuSMV code", line_count)

    # ------------------------------------------------------------------
    # 3. Write output
    # ------------------------------------------------------------------
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as fh:
        fh.write(smv_code)
    logger.info("Wrote model to %s", output_path)

    # ------------------------------------------------------------------
    # 4. Summary
    # ------------------------------------------------------------------
    n_specs = sum(1 for p in uir.properties if p.get("type") != "fairness")
    n_auto = sum(
        1 for p in uir.properties
        if p.get("type") != "fairness"
        and (p.get("ctl_template") or "")
        and not (p.get("ctl_template") or "").startswith("INIT")
        and "channel" not in (p.get("ctl_template") or "")
    )

    summary = {
        "modes": uir.modes,
        "total_states": len(uir.all_states),
        "response_codes": uir.all_response_codes,
        "timers": len(uir.all_timers),
        "timer_names": sorted(uir.all_timers.keys()),
        "tracking_flags": sorted(uir.tracking_flags),
        "self_loop_states": sorted(uir.self_loop_states),
        "total_properties": n_specs,
        "auto_ctl_specs": n_auto,
        "manual_specs": n_specs - n_auto,
        "fairness_constraints": len(uir.self_loop_states),
        "smv_lines": line_count,
        "output_path": str(output_path),
    }

    logger.info("=" * 60)
    logger.info("Phase 4 complete.")
    logger.info("  States:     %d", summary["total_states"])
    logger.info("  CTL specs:  %d auto + %d manual = %d",
                n_auto, n_specs - n_auto, n_specs)
    logger.info("  FAIRNESS:   %d", summary["fairness_constraints"])
    logger.info("  Model size: %d lines", line_count)
    logger.info("=" * 60)

    return summary
