#!/usr/bin/env python3
"""Phase 3 - Stage 3.4 (local): precompute the graph asset.

LOCAL-FIRST. Instead of loading the graph into a Neo4j server, build it once as
an in-process NetworkX MultiDiGraph and pickle it under the index dir. Phase 4
loads this file and traverses it directly - no server, no Bolt, no Docker.

The graph is a Phase 3 *asset*: Phase 3 only prepares it. Phase 4 uses it to
expand dependencies, attach the minimum COMMON spine, collect side evidence, etc.

Node attrs : node_type, name, modes, mode_scope, section_id
Edge attrs : type, layer, modes, mode_scope, extraction_method (key = edge type,
             so parallel edges of different types between the same pair coexist)

Requires: pip install networkx
Run:
    python -m phase_3.build_graph
"""
from __future__ import annotations

import argparse
import json
import pickle
from collections import Counter
from pathlib import Path
from typing import Any, Iterable, Optional, Sequence

try:
    import grag_config as gc  # type: ignore
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import grag_config as gc  # type: ignore


def _read_jsonl(path: Path) -> Iterable[dict[str, Any]]:
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                yield json.loads(line)


def build(phase2_root: Path):
    import networkx as nx  # lazy

    nodes_path = phase2_root / "phase2_unified_nodes.jsonl"
    edges_path = phase2_root / "phase2_unified_edges.jsonl"
    if not nodes_path.is_file():
        raise SystemExit(f"[P3.4] missing {nodes_path} - run Phase 2 first.")

    g = nx.MultiDiGraph()
    ntypes: Counter[str] = Counter()
    for n in _read_jsonl(nodes_path):
        ntypes[n["node_type"]] += 1
        g.add_node(n["node_id"], node_type=n["node_type"], name=n.get("name"),
                   modes=n.get("modes", ["COMMON"]), mode_scope=n.get("mode_scope"),
                   section_id=n.get("section_id"))

    etypes: Counter[str] = Counter()
    skipped = 0
    for e in _read_jsonl(edges_path):
        if e["src"] not in g or e["dst"] not in g:
            skipped += 1
            continue
        etypes[e["type"]] += 1
        g.add_edge(e["src"], e["dst"], key=e["type"], type=e["type"],
                   layer=e.get("layer"), modes=e.get("modes", ["COMMON"]),
                   mode_scope=e.get("mode_scope"), extraction_method=e.get("extraction_method"))

    meta = {"nodes": g.number_of_nodes(), "edges": g.number_of_edges(),
            "node_types": dict(ntypes), "edge_types": dict(etypes),
            "edges_skipped_dangling": skipped}
    return g, meta


def run(phase2_root: Path, graph_path: Path) -> dict[str, Any]:
    g, meta = build(phase2_root)
    graph_path.parent.mkdir(parents=True, exist_ok=True)
    with graph_path.open("wb") as fh:
        pickle.dump(g, fh, protocol=pickle.HIGHEST_PROTOCOL)
    meta["graph_path"] = str(graph_path)
    return meta


def load_graph(graph_path: Path):
    """Helper for Phase 4: load the precomputed NetworkX graph."""
    with Path(graph_path).open("rb") as fh:
        return pickle.load(fh)


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Phase 3 Stage 3.4 (local): precompute NetworkX graph.")
    p.add_argument("--config", type=Path, default=None)
    p.add_argument("--phase2-root", type=Path, default=None)
    p.add_argument("--graph-path", type=Path, default=None)
    return p


def main(argv: Optional[Sequence[str]] = None) -> None:
    args = build_arg_parser().parse_args(argv)
    cfg = gc.load_config(args.config)
    p3 = gc.section(cfg, "phase3")
    stores = gc.section(cfg, "stores")

    phase2_root = args.phase2_root.resolve() if args.phase2_root else gc.resolve_path(cfg, p3.get("phase2_root"))
    graph_path = (args.graph_path.resolve() if args.graph_path
                  else gc.resolve_path(cfg, stores.get("graph_path", "phase3_index/graph.pkl")))
    if phase2_root is None or graph_path is None:
        raise SystemExit("[P3.4] need phase2_root and graph_path (config.yaml or CLI).")

    meta = run(phase2_root, graph_path)
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
