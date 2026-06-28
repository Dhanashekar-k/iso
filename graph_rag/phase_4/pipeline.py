#!/usr/bin/env python3
"""Phase 4 - the agentic retrieval loop.

Wires the nodes into the diagram's pipeline:

    plan -> retrieve -> expand -> rank -> evaluate -> [loop | answer]

- plan      : decompose query into sub-questions + mode (LLM)
- retrieve  : Phase 3 hybrid -> seed node_ids (Qdrant + local models)
- expand    : deterministic depth-capped graph walk from accumulated seeds (local)
- rank      : personalized PageRank -> trim to budget (local)
- evaluate  : per-sub-question sufficiency -> gap query (LLM)
- decide    : sufficient OR round cap -> answer; else loop with the gap query
- answer    : grounded answer + citations (LLM)

Hard caps (config phase4): hard_max_rounds, max_bundle_nodes. The loop is bounded
by construction - it cannot expand the whole graph.

Two entry points:
  run_pipeline(...)  - plain Python orchestrator (always available; what the CLI
                       and the diagnostic use).
  build_app(...)     - the same nodes assembled as a LangGraph StateGraph (used if
                       `langgraph` is installed; gives LangSmith tracing).

`use_llm=False` runs retrieve+expand+rank only (no plan/evaluate/answer): a single
deterministic pass. Useful for the seed-vs-expansion diagnostic and for running
without an LLM endpoint.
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

# anchors we expand from (not explanatory chunks / side artifacts)
ANCHOR_ROLES = {"exact_seed", "target_branch_seed"}


# --------------------------------------------------------------------------
# Resources loaded once and shared across rounds
# --------------------------------------------------------------------------

class Resources:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        p4 = gc.section(cfg, "phase4")
        p3 = gc.section(cfg, "phase3")
        stores = gc.section(cfg, "stores")
        self.graph = load_graph(gc.resolve_path(cfg, p4.get("graph_path") or stores.get("graph_path")))
        self.units = EX.read_units(gc.resolve_path(cfg, p4.get("corpus_root") or p3.get("corpus_out")))
        self.max_bundle = int(p4.get("max_bundle_nodes", 60))
        self.max_rounds = int(p4.get("hard_max_rounds", 4))
        self.expand_depth = int(p4.get("expand_depth", 3))
        self.expand_layers = set(p4.get("expand_layers") or EX.EXPAND_LAYERS)


# --------------------------------------------------------------------------
# Node functions (pure-ish; operate on a state dict)
# --------------------------------------------------------------------------

def node_retrieve(query: str, cfg: dict, mode: Optional[str]) -> list[dict[str, Any]]:
    """Phase 3 hybrid retrieval -> tagged seeds. Imported lazily so the no-LLM /
    graph-only paths don't pull Qdrant + embedding models."""
    from phase_3.retrieve_local import retrieve as p3_retrieve
    p3 = gc.section(cfg, "phase3")
    out = p3_retrieve(query, cfg, mode=mode,
                      top_seeds=int(p3.get("top_seeds", 10)),
                      anchor_k=int(p3.get("anchor_k", 8)),
                      context_k=int(p3.get("context_k", 4)),
                      candidate_limit=int(p3.get("candidate_limit", 40)))
    return out["seeds"]


def node_expand_rank(res: Resources, seed_ids: list[str], mode: Optional[str]) -> dict[str, Any]:
    """Deterministic expansion + PageRank trim. Pure-local."""
    visited = EX.expand_seeds(res.graph, seed_ids, mode=mode,
                              depth=res.expand_depth, layers=res.expand_layers)
    visited = EX.attach_source_chunks(visited, res.units)
    ranked = RK.rank_and_trim(res.graph, visited, seed_ids, max_nodes=res.max_bundle)
    evidence = []
    for nid, score in ranked:
        u = res.units.get(nid, {})
        info = visited.get(nid, {})
        evidence.append({
            "node_id": nid,
            "node_type": u.get("node_type") or res.graph.nodes.get(nid, {}).get("node_type"),
            "score": round(float(score), 6),
            "depth": info.get("depth"),
            "via": info.get("via"),
            "from": info.get("frm"),
            "is_seed": info.get("seed", False),
            "modes": u.get("modes"),
            "text_preview": (u.get("text", "") or "")[:240],
        })
    return {"evidence": evidence, "reached": len(visited)}


# --------------------------------------------------------------------------
# Plain orchestrator (the reflective loop)
# --------------------------------------------------------------------------

def run_pipeline(query: str, cfg: dict, *, mode: Optional[str] = None,
                 use_llm: bool = True, max_rounds: Optional[int] = None) -> dict[str, Any]:
    res = Resources(cfg)
    cap = max_rounds if max_rounds is not None else res.max_rounds
    trace: dict[str, Any] = {"query": query, "rounds": [], "use_llm": use_llm}

    # ----- graph-only single pass (no endpoint needed) -----
    if not use_llm:
        seeds = node_retrieve(query, cfg, mode)
        anchors = [s["node_id"] for s in seeds if s.get("seed_role") in ANCHOR_ROLES]
        er = node_expand_rank(res, anchors, mode)
        trace["mode"] = mode
        trace["seeds"] = anchors
        trace["evidence"] = er["evidence"]
        trace["bundle_size"] = len(er["evidence"])
        return trace

    # ----- full agentic loop -----
    from phase_4.llm import get_llm
    from phase_4 import planner as PL, evaluator as EV, answerer as AN
    client = get_llm(cfg)

    plan = PL.plan(query, client, mode_hint=mode)
    mode = plan["mode"]
    sub_questions = plan["sub_questions"]
    trace["plan"] = plan

    accumulated: dict[str, dict[str, Any]] = {}   # seed_id -> seed
    current_query = query
    final_evidence: list[dict[str, Any]] = []

    for rnd in range(1, cap + 1):
        seeds = node_retrieve(current_query, cfg, mode)
        for s in seeds:
            if s.get("seed_role") in ANCHOR_ROLES:
                accumulated.setdefault(s["node_id"], s)
        anchors = list(accumulated)
        er = node_expand_rank(res, anchors, mode)
        final_evidence = er["evidence"]
        ev = EV.evaluate(sub_questions, final_evidence, client)

        trace["rounds"].append({
            "round": rnd, "query": current_query, "n_anchors": len(anchors),
            "bundle_size": len(final_evidence), "reached": er["reached"],
            "sufficient": ev.get("sufficient"), "next_query": ev.get("next_query"),
            "per_sub_question": ev.get("per_sub_question"),
        })

        if ev.get("sufficient") or rnd >= cap or not ev.get("next_query"):
            break
        current_query = ev["next_query"]

    ans = AN.answer(query, final_evidence, client)
    trace["mode"] = mode
    trace["evidence"] = final_evidence
    trace["bundle_size"] = len(final_evidence)
    trace["answer"] = ans
    return trace


# --------------------------------------------------------------------------
# LangGraph assembly (optional - same nodes, with tracing)
# --------------------------------------------------------------------------

def build_app(cfg: dict):
    """Assemble the loop as a LangGraph StateGraph. Requires `pip install langgraph`.
    Returns a compiled app; invoke with {"query": ..., "mode": ...}."""
    from typing import TypedDict
    from langgraph.graph import StateGraph, END  # type: ignore
    from phase_4.llm import get_llm
    from phase_4 import planner as PL, evaluator as EV, answerer as AN

    res = Resources(cfg)
    client = get_llm(cfg)

    class State(TypedDict, total=False):
        query: str
        mode: Optional[str]
        sub_questions: list
        accumulated: dict
        current_query: str
        evidence: list
        round: int
        sufficient: bool
        next_query: str
        answer: dict

    def n_plan(s: State) -> State:
        p = PL.plan(s["query"], client, mode_hint=s.get("mode"))
        return {**s, "mode": p["mode"], "sub_questions": p["sub_questions"],
                "accumulated": {}, "current_query": s["query"], "round": 0}

    def n_retrieve_expand(s: State) -> State:
        seeds = node_retrieve(s["current_query"], cfg, s["mode"])
        acc = dict(s.get("accumulated") or {})
        for sd in seeds:
            if sd.get("seed_role") in ANCHOR_ROLES:
                acc.setdefault(sd["node_id"], sd)
        er = node_expand_rank(res, list(acc), s["mode"])
        return {**s, "accumulated": acc, "evidence": er["evidence"], "round": s.get("round", 0) + 1}

    def n_evaluate(s: State) -> State:
        ev = EV.evaluate(s["sub_questions"], s["evidence"], client)
        return {**s, "sufficient": bool(ev.get("sufficient")), "next_query": ev.get("next_query") or "",
                "current_query": ev.get("next_query") or s["current_query"]}

    def n_answer(s: State) -> State:
        return {**s, "answer": AN.answer(s["query"], s["evidence"], client)}

    def decide(s: State) -> str:
        if s.get("sufficient") or s.get("round", 0) >= res.max_rounds or not s.get("next_query"):
            return "answer"
        return "retrieve_expand"

    g = StateGraph(State)
    g.add_node("plan", n_plan)
    g.add_node("retrieve_expand", n_retrieve_expand)
    g.add_node("evaluate", n_evaluate)
    g.add_node("answer", n_answer)
    g.set_entry_point("plan")
    g.add_edge("plan", "retrieve_expand")
    g.add_edge("retrieve_expand", "evaluate")
    g.add_conditional_edges("evaluate", decide,
                            {"retrieve_expand": "retrieve_expand", "answer": "answer"})
    g.add_edge("answer", END)
    return g.compile()


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Phase 4 agentic retrieval loop.")
    p.add_argument("query", type=str)
    p.add_argument("--config", type=Path, default=None)
    p.add_argument("--mode", type=str, default=None,
                   choices=["AC", "DC", "WPT", "ACDP", "COMMON"])
    p.add_argument("--no-llm", dest="use_llm", action="store_false", default=True,
                   help="graph-only single pass (no plan/evaluate/answer)")
    p.add_argument("--max-rounds", type=int, default=None)
    p.add_argument("--json", action="store_true")
    return p


def main(argv: Optional[Sequence[str]] = None) -> None:
    args = build_arg_parser().parse_args(argv)
    gc.load_env()
    cfg = gc.load_config(args.config)
    out = run_pipeline(args.query, cfg, mode=args.mode, use_llm=args.use_llm,
                       max_rounds=args.max_rounds)
    if args.json:
        print(json.dumps(out, indent=2, ensure_ascii=False)); return
    print(f"query: {out['query']}  mode={out.get('mode')}  bundle={out.get('bundle_size')}")
    for r in out.get("rounds", []):
        print(f"  round {r['round']}: anchors={r['n_anchors']} bundle={r['bundle_size']} "
              f"sufficient={r['sufficient']} next={r['next_query']!r}")
    if out.get("answer"):
        a = out["answer"]
        print("\nANSWER:\n" + a.get("answer", ""))
        print("\ncitations:", a.get("citations"))
        if a.get("coverage_gaps"):
            print("gaps:", a["coverage_gaps"])


if __name__ == "__main__":
    main()
