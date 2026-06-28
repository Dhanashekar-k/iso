#!/usr/bin/env python3
"""Phase 4 - Stage 4.1: local deterministic graph expansion.

Loads the precomputed NetworkX graph (phase3_index/graph.pkl) and expands a set
of Phase 3 seed node_ids into a bounded evidence subgraph by walking ONLY the
`dependency` and `sequence` layers - the edges that carry protocol meaning -
with mode isolation and a depth cap. NO LLM, NO server: deterministic and
reproducible.

Why this is the core recall fix
-------------------------------
Governing requirements and protocol messages sit 1-2 hops from the Phase 3 seeds
along these layers, but are invisible to vector search (messages/timers/states
are not even embeddable). Hybrid retrieval therefore floors at gov_req_recall
~0.05 and message_recall ~0.385. This walk recovers them.

Structure (CONTAINS / HAS_ROW / HAS_PARENT / NEXT) and reference (REFERENCES /
DEFINED_IN) layers are 72% of all edges; traversing them would flood the budget
with scaffolding, so they are EXCLUDED from the walk. Source chunks are still
attached separately (via each node's source_chunk_ids) for explanatory context.

Smoke test (no Qdrant / models needed - reads only graph.pkl + the corpus):
    python -m phase_4.expand --seeds requirement:V2G20-2320 --mode COMMON
    python -m phase_4.expand --seeds requirement:V2G20-2229,message:AuthorizationSetupRes --depth 2
"""
from __future__ import annotations

import argparse
import json
from collections import deque
from pathlib import Path
from typing import Any, Iterable, Optional, Sequence

try:
    import grag_config as gc  # type: ignore
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import grag_config as gc  # type: ignore

from phase_3.build_graph import load_graph

# Layers traversed during expansion. We filter on the edge's `layer` attribute
# (robust) rather than hardcoding type->layer. Measured on the goldset: adding
# `reference` lifts gov_req coverage at depth-2 from ~0.33 to ~0.41; `structure`
# adds mostly scaffolding and bundle bloat, so it is excluded from the walk (still
# used to attach source chunks). Tune via config phase4.expand_layers.
EXPAND_LAYERS = {"dependency", "sequence", "reference"}

_DEPENDENCY_TYPES = {"DEPENDS_ON", "REQUIRES_PRECONDITION", "CONSTRAINS",
                     "GOVERNS_TRANSITION", "GOVERNS_FIELD", "GOVERNS_MESSAGE",
                     "GOVERNS_TIMER", "TRIGGERS"}
_SEQUENCE_TYPES = {"OUT_TRANSITION", "TO_STATE", "HAS_MESSAGE", "HAS_RESPONSE"}


# --------------------------------------------------------------------------
# Corpus (for text + source-chunk attachment). Graph nodes don't store text.
# --------------------------------------------------------------------------

def read_units(corpus_out: Path) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    with (corpus_out / "retrieval_units.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                u = json.loads(line)
                out[u["node_id"]] = u
    return out


# --------------------------------------------------------------------------
# Traversal primitives
# --------------------------------------------------------------------------

def _mode_ok(node_modes: Optional[list[str]], mode: Optional[str]) -> bool:
    """Mode isolation: keep a node only if it is in-mode or COMMON. Mirrors the
    Phase 3 hybrid filter so expansion never bleeds across charging modes."""
    if not mode:
        return True
    m = node_modes or []
    return (mode in m) or ("COMMON" in m)


def _neighbors(G, nid: str, layers: set[str]) -> Iterable[tuple[str, str, str]]:
    """Yield (neighbor_id, edge_type, direction) over allowed layers, BOTH
    directions. Dependency direction is informative but not reliable for recall
    (a governing req may point *into* the seed), so we walk undirected and record
    the direction for the log."""
    for nbr in G.successors(nid):
        for _k, d in G.get_edge_data(nid, nbr).items():
            if d.get("layer") in layers:
                yield nbr, d.get("type"), "out"
    for nbr in G.predecessors(nid):
        for _k, d in G.get_edge_data(nbr, nid).items():
            if d.get("layer") in layers:
                yield nbr, d.get("type"), "in"


# Per-EDGE-TYPE depth cap. The key distinction (measured on the goldset) is
# DEFINITIONAL edges vs FLOW edges:
#   - definitional ("what governs / defines / constrains this element") point to
#     the governing requirements we want -> follow them deep (3).
#   - flow / next-step edges (REQUIRES_PRECONDITION, GOVERNS_TIMER, transitions)
#     chain the ENTIRE linear protocol message sequence; following them deep just
#     drags in the whole "send X within timeout per Table 215" flow as noise ->
#     cap at 1 hop.
#   - cross-reference is a 1-hop hop-off only.
# Effect: gov_req coverage 0.276 -> 0.358 AND a smaller, cleaner bundle.
EDGE_DEPTH_CAP = {
    # definitional (deep)
    "DEPENDS_ON": 3, "GOVERNS_FIELD": 3, "GOVERNS_MESSAGE": 3, "CONSTRAINS": 3,
    # message structure (keep messages reachable)
    "HAS_MESSAGE": 2, "HAS_RESPONSE": 2,
    # flow / sequential next-step (shallow)
    "REQUIRES_PRECONDITION": 1, "GOVERNS_TIMER": 1, "TRIGGERS": 1,
    "OUT_TRANSITION": 1, "TO_STATE": 1, "NEXT": 1,
    # cross-reference (1-hop hop-off)
    "REFERENCES": 1, "DEFINED_IN": 1,
}
DEFAULT_EDGE_DEPTH = 1


def _edge_layer(G, u: str, v: str, etype: str, direction: str) -> Optional[str]:
    """Layer of the edge of type `etype` connecting u and v in `direction`."""
    a, b = (u, v) if direction == "out" else (v, u)
    data = G.get_edge_data(a, b) or {}
    for _k, d in data.items():
        if d.get("type") == etype:
            return d.get("layer")
    return None


def expand_seeds(G, seed_ids: Sequence[str], *, mode: Optional[str] = None,
                 depth: int = 3, layers: set[str] = EXPAND_LAYERS,
                 edge_depth_cap: Optional[dict[str, int]] = None,
                 default_edge_depth: int = DEFAULT_EDGE_DEPTH) -> dict[str, dict[str, Any]]:
    """BFS over allowed layers from the seeds, mode-filtered, with a PER-EDGE-TYPE
    depth cap: an edge of type T may be traversed only while the current depth is
    below min(depth, cap[T]). So definitional edges (DEPENDS_ON, GOVERNS_*) reach
    depth 3 while flow/next-step edges only attach 1 hop off the seeds, stopping the
    walk from chaining the whole protocol message sequence.

    Returns node_id -> {depth, via, direction, frm, seed}. Every non-seed node
    records the edge type and parent it was reached through (traversal log).
    """
    cap = edge_depth_cap or EDGE_DEPTH_CAP
    seeds = [s for s in seed_ids if s in G]
    visited: dict[str, dict[str, Any]] = {}
    q: deque[str] = deque()
    for s in seeds:
        visited[s] = {"depth": 0, "via": None, "direction": None, "frm": None, "seed": True}
        q.append(s)

    while q:
        cur = q.popleft()
        d0 = visited[cur]["depth"]
        if d0 >= depth:
            continue
        for nbr, etype, direction in _neighbors(G, cur, layers):
            if nbr in visited:
                continue
            if d0 >= min(depth, cap.get(etype, default_edge_depth)):
                continue
            if not _mode_ok(G.nodes[nbr].get("modes"), mode):
                continue
            visited[nbr] = {"depth": d0 + 1, "via": etype, "direction": direction,
                            "frm": cur, "seed": False}
            q.append(nbr)
    return visited


def attach_source_chunks(visited: dict[str, dict[str, Any]],
                         units: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Pull each collected node's source chunk(s) as explanatory context. Chunks
    are tagged via='source_chunk' so they are distinguishable from graph hops."""
    extra: dict[str, dict[str, Any]] = {}
    for nid, info in list(visited.items()):
        for cid in (units.get(nid, {}).get("source_chunk_ids") or []):
            if cid in visited or cid in extra:
                continue
            extra[cid] = {"depth": info["depth"] + 1, "via": "source_chunk",
                          "direction": "out", "frm": nid, "seed": False}
    visited.update(extra)
    return visited


# --------------------------------------------------------------------------
# High-level entry point
# --------------------------------------------------------------------------

def expand(seed_ids: Sequence[str], cfg: dict, *, mode: Optional[str] = None,
           depth: int = 3, max_bundle_nodes: Optional[int] = None,
           with_chunks: bool = True) -> dict[str, Any]:
    """Load the graph + corpus, expand the seeds, return a structured evidence
    bundle. `max_bundle_nodes` (config phase4.max_bundle_nodes) is a hard cap on
    the bundle size: nearest hops are kept first (depth, then seed-first). The
    smarter PageRank ranking is Stage 4.2; this is the deterministic baseline."""
    p4 = gc.section(cfg, "phase4")
    p3 = gc.section(cfg, "phase3")
    stores = gc.section(cfg, "stores")

    graph_path = gc.resolve_path(cfg, p4.get("graph_path") or stores.get("graph_path"))
    corpus_out = gc.resolve_path(cfg, p4.get("corpus_root") or p3.get("corpus_out"))
    if max_bundle_nodes is None:
        max_bundle_nodes = int(p4.get("max_bundle_nodes", 60))

    G = load_graph(graph_path)
    units = read_units(corpus_out)

    visited = expand_seeds(G, seed_ids, mode=mode, depth=depth)
    if with_chunks:
        visited = attach_source_chunks(visited, units)

    # order: seeds first, then by hop distance; cap to budget
    ordered = sorted(visited.items(), key=lambda kv: (not kv[1]["seed"], kv[1]["depth"]))
    if max_bundle_nodes and len(ordered) > max_bundle_nodes:
        ordered = ordered[:max_bundle_nodes]

    evidence = []
    for nid, info in ordered:
        u = units.get(nid, {})
        nattr = G.nodes.get(nid, {})
        evidence.append({
            "node_id": nid,
            "node_type": u.get("node_type") or nattr.get("node_type"),
            "depth": info["depth"],
            "via": info["via"],
            "direction": info["direction"],
            "from": info["frm"],
            "is_seed": info["seed"],
            "modes": u.get("modes") or nattr.get("modes"),
            "text_preview": (u.get("text", "") or "")[:200],
        })

    by_type: dict[str, int] = {}
    for e in evidence:
        by_type[e["node_type"]] = by_type.get(e["node_type"], 0) + 1

    return {
        "mode": mode, "depth": depth,
        "n_seeds_in_graph": sum(1 for s in seed_ids if s in G),
        "n_seeds_given": len(seed_ids),
        "bundle_size": len(evidence),
        "total_before_cap": len(visited),
        "by_type": by_type,
        "evidence": evidence,
    }


# --------------------------------------------------------------------------
# CLI smoke test
# --------------------------------------------------------------------------

def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Phase 4 Stage 4.1: local deterministic graph expansion.")
    p.add_argument("--seeds", type=str, required=True,
                   help="comma-separated seed node_ids (e.g. requirement:V2G20-2320)")
    p.add_argument("--config", type=Path, default=None)
    p.add_argument("--mode", type=str, default=None,
                   choices=["AC", "DC", "WPT", "ACDP", "COMMON"])
    p.add_argument("--depth", type=int, default=3)
    p.add_argument("--max-bundle-nodes", type=int, default=None)
    p.add_argument("--no-chunks", dest="with_chunks", action="store_false", default=True)
    p.add_argument("--json", action="store_true")
    return p


def main(argv: Optional[Sequence[str]] = None) -> None:
    args = build_arg_parser().parse_args(argv)
    gc.load_env()
    cfg = gc.load_config(args.config)
    seeds = [s.strip() for s in args.seeds.split(",") if s.strip()]
    out = expand(seeds, cfg, mode=args.mode, depth=args.depth,
                 max_bundle_nodes=args.max_bundle_nodes, with_chunks=args.with_chunks)
    if args.json:
        print(json.dumps(out, indent=2, ensure_ascii=False)); return
    print(f"seeds: {seeds}  mode={out['mode']} depth={out['depth']}")
    print(f"bundle: {out['bundle_size']} nodes (of {out['total_before_cap']} reached)  by_type={out['by_type']}")
    for e in out["evidence"]:
        tag = "SEED" if e["is_seed"] else f"d{e['depth']} via {e['via']}({e['direction']})"
        print(f"  [{tag:28}] {e['node_id']:34} {e['node_type'] or '':11} <- {e['from'] or ''}")


if __name__ == "__main__":
    main()
