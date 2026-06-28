#!/usr/bin/env python3
"""Phase 4 - seed-vs-expansion diagnostic.

The decisive experiment. For each goldset question it:
  1. runs Phase 3 retrieval -> REAL seeds (not mined anchors),
  2. scores gov_req_recall / message_recall on the seeds alone (= the baseline),
  3. runs deterministic expansion + PageRank trim,
  4. re-scores on the expanded bundle.

Interpretation:
  - If recall jumps after expansion -> seeds were adequate; expansion was the gap.
    Proceed to build out the LLM loop.
  - If recall stays low -> the bottleneck is Phase 3 SEED QUALITY, not traversal.
    Fix retrieval first (candidate_k, pools, promotion, mode boosting) before
    investing further in Phase 4. (This is the guard against Phase 4 papering over
    weak seeds.)

Needs the live Phase 3 index (Qdrant + embedding/reranker models), so run it on
the server. Saves phase3_eval_results/results_p4_diag.json.

    python -m phase_4.diagnose
    python -m phase_4.diagnose --depth 2 --max-bundle-nodes 60
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Optional, Sequence

try:
    import grag_config as gc  # type: ignore
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import grag_config as gc  # type: ignore

from phase_3.build_graph import load_graph
from phase_4 import expand as EX
from phase_4 import rank as RK
from phase_4.pipeline import ANCHOR_ROLES, node_retrieve

ROOT = Path(__file__).resolve().parent.parent
GOLD = ROOT / "goldset_iso15118_phase3.json"
RESDIR = ROOT / "phase3_eval_results"


def _recall(reached: set[str], want: set[str]) -> Optional[float]:
    want = {w for w in want}
    if not want:
        return None
    return len(reached & want) / len(want)


def run(depth: int = 3, max_bundle: Optional[int] = None) -> dict[str, Any]:
    gc.load_env()
    cfg = gc.load_config(None)
    p4 = gc.section(cfg, "phase4")
    p3 = gc.section(cfg, "phase3")
    stores = gc.section(cfg, "stores")
    if max_bundle is None:
        max_bundle = int(p4.get("max_bundle_nodes", 60))
    layers = set(p4.get("expand_layers") or EX.EXPAND_LAYERS)

    G = load_graph(gc.resolve_path(cfg, p4.get("graph_path") or stores.get("graph_path")))
    units = EX.read_units(gc.resolve_path(cfg, p4.get("corpus_root") or p3.get("corpus_out")))
    gold = json.loads(GOLD.read_text())["questions"]

    rows = []
    for q in gold:
        seeds = node_retrieve(q["question"], cfg, q["mode"])
        anchor_ids = [s["node_id"] for s in seeds if s.get("seed_role") in ANCHOR_ROLES]
        seed_ids = {s["node_id"] for s in seeds}

        visited = EX.expand_seeds(G, anchor_ids, mode=q["mode"], depth=depth, layers=layers)
        visited = EX.attach_source_chunks(visited, units)
        ranked = RK.rank_and_trim(G, visited, anchor_ids, max_nodes=max_bundle)
        bundle_ids = {nid for nid, _ in ranked}

        gov = set(q.get("must_include_any_governing_req") or [])
        msg = set(q.get("must_include_messages") or [])
        rows.append({
            "id": q["id"], "mode": q["mode"],
            "n_anchors": len(anchor_ids), "bundle": len(bundle_ids),
            "gov_before": _recall(seed_ids, gov), "gov_after": _recall(bundle_ids, gov),
            "msg_before": _recall(seed_ids, msg), "msg_after": _recall(bundle_ids, msg),
        })

    def avg(key):
        vals = [r[key] for r in rows if r[key] is not None]
        return round(sum(vals) / len(vals), 3) if vals else None

    agg = {k: avg(k) for k in ["gov_before", "gov_after", "msg_before", "msg_after"]}
    agg["params"] = {"depth": depth, "max_bundle": max_bundle, "layers": sorted(layers)}
    RESDIR.mkdir(exist_ok=True)
    res = {"label": "p4_diag", "n": len(rows), "aggregate": agg, "per_question": rows}
    (RESDIR / "results_p4_diag.json").write_text(json.dumps(res, indent=2, ensure_ascii=False))

    print(f"\n=== Phase 4 seed-vs-expansion diagnostic (n={len(rows)}, "
          f"depth={depth}, bundle<={max_bundle}) ===")
    print(f"  gov_req_recall   before={agg['gov_before']}   after={agg['gov_after']}")
    print(f"  message_recall   before={agg['msg_before']}   after={agg['msg_after']}")
    print(f"  saved -> phase3_eval_results/results_p4_diag.json")
    return res


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Phase 4 seed-vs-expansion diagnostic.")
    p.add_argument("--depth", type=int, default=3)
    p.add_argument("--max-bundle-nodes", type=int, default=None)
    return p


def main(argv: Optional[Sequence[str]] = None) -> None:
    args = build_arg_parser().parse_args(argv)
    run(depth=args.depth, max_bundle=args.max_bundle_nodes)


if __name__ == "__main__":
    main()
