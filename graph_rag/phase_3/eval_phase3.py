#!/usr/bin/env python3
"""Phase-3 retrieval harness: score retrieve_local against the gold set.

NO REBUILD. This only *queries* the existing phase3_index. Run it once now to
get the BEFORE baseline, patch retrieve_local.py, run it again for AFTER, and
compare the two result files.

Usage (from graph_rag/):
    python -m phase_3.eval_phase3 --label before
    # ... patch retrieve_local.py ...
    python -m phase_3.eval_phase3 --label after
    python -m phase_3.eval_phase3 --compare before after

Metrics (macro-averaged over questions):
  message_recall   : >=1 expected message family appeared          [hard label]
  req_recall_soft  : >=1 mined candidate requirement appeared       [soft label]
  anchor_present   : >=1 protocol anchor (requirement/message/timer/state/transition)
  chunk_present    : >=1 context chunk present
  wrong_mode_rate  : mean fraction of seeds neither in-mode nor COMMON  (lower=better)
"""
import argparse, json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
import grag_config as gc
from phase_3.retrieve_local import retrieve

GOLD = ROOT / "goldset_iso15118_phase3.json"
RESDIR = ROOT / "phase3_eval_results"
ANCHORS = {"requirement","message","timer","state","transition"}


def run(label: str, candidate_limit: int = None, anchor_k: int = None):
    gc.load_env()
    cfg = gc.load_config(None)
    p3 = gc.section(cfg, "phase3")
    top_seeds = int(gc.pick(None, None, p3.get("top_seeds"), 10))
    candidate_limit = candidate_limit or int(p3.get("candidate_limit", 40))
    anchor_k = anchor_k or int(gc.pick(None, None, p3.get("anchor_k"), 8))
    gold = json.loads(GOLD.read_text())["questions"]

    rows = []
    for g in gold:
        out = retrieve(g["question"], cfg, mode=g["mode"],
                       protocol_region=g["protocol_region"],
                       top_seeds=top_seeds, anchor_k=anchor_k,
                       candidate_limit=candidate_limit)
        seeds = out["seeds"]
        ids = {s["node_id"] for s in seeds}
        types = [s.get("node_type") for s in seeds]
        want_msgs = set(g["must_include_messages"])
        want_gov = set(g.get("must_include_any_governing_req", []))  # graph-derived, trusted
        mode = g["mode"]

        def in_mode(s):
            m = s.get("modes") or []
            return (mode in m) or ("COMMON" in m)
        wrong = [s for s in seeds if not in_mode(s)]

        rows.append({
            "id": g["id"], "mode": mode,
            "gov_req_recall": (int(bool(ids & want_gov)) if want_gov else None),
            "message_recall": int(bool(ids & want_msgs)),
            "anchor_present": int(any(t in ANCHORS for t in types)),
            "chunk_present": int("chunk" in types),
            "wrong_mode_rate": (len(wrong) / len(seeds)) if seeds else 0.0,
            "n_seeds": len(seeds),
            "hit_gov": sorted(ids & want_gov),
        })

    def avg(key):
        vals = [r[key] for r in rows if r[key] is not None]
        return round(sum(vals) / len(vals), 3) if vals else None

    agg = {k: avg(k) for k in ["gov_req_recall", "message_recall", "anchor_present",
                               "chunk_present", "wrong_mode_rate"]}
    agg["params"] = {"candidate_limit": candidate_limit, "anchor_k": anchor_k}
    RESDIR.mkdir(exist_ok=True)
    res = {"label": label, "n": len(rows), "aggregate": agg, "per_question": rows}
    (RESDIR / f"results_{label}.json").write_text(json.dumps(res, indent=2, ensure_ascii=False))

    print(f"\n=== {label}  (n={len(rows)}, candidate_limit={candidate_limit}, anchor_k={anchor_k}) ===")
    for k, v in agg.items():
        if k != "params":
            print(f"  {k:18} {v}")
    miss = [r["id"] for r in rows if r["gov_req_recall"] == 0]
    print(f"  gov-req-miss questions: {miss}")
    print(f"  saved -> phase3_eval_results/results_{label}.json")


def compare(a: str, b: str):
    ra = json.loads((RESDIR / f"results_{a}.json").read_text())["aggregate"]
    rb = json.loads((RESDIR / f"results_{b}.json").read_text())["aggregate"]
    print(f"\n{'metric':18} {a:>10} {b:>10} {'delta':>10}")
    for k in ra:
        if k == "params" or ra[k] is None or rb[k] is None:
            continue
        d = round(rb[k] - ra[k], 3)
        print(f"{k:18} {ra[k]:>10} {rb[k]:>10} {d:>+10}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", default=None)
    ap.add_argument("--compare", nargs=2, metavar=("A","B"))
    ap.add_argument("--candidate-limit", type=int, default=None, help="sweep retrieval breadth")
    ap.add_argument("--anchor-k", type=int, default=None, help="sweep anchor quota")
    a = ap.parse_args()
    if a.compare:
        compare(*a.compare)
    elif a.label:
        run(a.label, candidate_limit=a.candidate_limit, anchor_k=a.anchor_k)
    else:
        ap.error("pass --label <name> or --compare A B")


if __name__ == "__main__":
    main()