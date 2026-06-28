#!/usr/bin/env python3
"""Phase 3 - Stage 3.4: load the Phase 2 graph into Neo4j.

Topology lives in Neo4j; node text lives in Qdrant; the shared `node_id` joins
them. Phase 4 traverses this graph. The four layers (structure / sequence /
dependency / reference) are kept as a `layer` property on each relationship (NOT
four separate graphs), so a cross-layer walk - requirement -> transition ->
message - is a single Cypher query.

Node labels = node_type (capitalised); relationship types = edge `type`. Both
carry `modes` so Phase 4 can enforce mode isolation while always allowing COMMON.

Requires: a running Neo4j, NEO4J_PASSWORD in .env, and
    pip install neo4j

Run:
    python -m phase_3.build_neo4j
"""
from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
from typing import Any, Iterable, Optional, Sequence

try:
    import grag_config as gc  # type: ignore
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import grag_config as gc  # type: ignore

_LABEL_RE = re.compile(r"[^A-Za-z0-9_]")
_REL_RE = re.compile(r"[^A-Za-z0-9_]")


def _read_jsonl(path: Path) -> Iterable[dict[str, Any]]:
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                yield json.loads(line)


def _label(node_type: str) -> str:
    parts = [p.capitalize() for p in _LABEL_RE.sub("_", node_type).split("_") if p]
    return "".join(parts) or "Node"


def _rel(edge_type: str) -> str:
    return _REL_RE.sub("_", edge_type).upper() or "REL"


def run(phase2_root: Path, *, uri: str, user: str, password: str,
        batch: int = 1000, wipe: bool = True) -> dict[str, Any]:
    from neo4j import GraphDatabase  # lazy

    nodes = list(_read_jsonl(phase2_root / "phase2_unified_nodes.jsonl"))
    edges = list(_read_jsonl(phase2_root / "phase2_unified_edges.jsonl"))

    driver = GraphDatabase.driver(uri, auth=(user, password))
    try:
        with driver.session() as s:
            if wipe:
                s.run("MATCH (n) DETACH DELETE n")
            s.run("CREATE CONSTRAINT node_id_unique IF NOT EXISTS "
                  "FOR (n:GraphNode) REQUIRE n.node_id IS UNIQUE")

            # --- nodes: one :GraphNode label (for the constraint/index) + a typed label ---
            by_label: dict[str, list[dict[str, Any]]] = {}
            for n in nodes:
                by_label.setdefault(_label(n["node_type"]), []).append({
                    "node_id": n["node_id"], "name": n.get("name"),
                    "node_type": n["node_type"], "modes": n.get("modes", ["COMMON"]),
                    "mode_scope": n.get("mode_scope"), "section_id": n.get("section_id"),
                })
            for label, rows in by_label.items():
                for i in range(0, len(rows), batch):
                    s.run(
                        f"UNWIND $rows AS r MERGE (n:GraphNode {{node_id: r.node_id}}) "
                        f"SET n += r SET n:{label}",
                        rows=rows[i:i + batch])

            # --- edges ---
            by_rel: dict[str, list[dict[str, Any]]] = {}
            for e in edges:
                by_rel.setdefault(_rel(e["type"]), []).append({
                    "src": e["src"], "dst": e["dst"], "layer": e.get("layer"),
                    "modes": e.get("modes", ["COMMON"]), "mode_scope": e.get("mode_scope"),
                    "extraction_method": e.get("extraction_method"),
                })
            edge_total = 0
            for rel, rows in by_rel.items():
                for i in range(0, len(rows), batch):
                    chunk = rows[i:i + batch]
                    s.run(
                        f"UNWIND $rows AS r "
                        f"MATCH (a:GraphNode {{node_id: r.src}}) "
                        f"MATCH (b:GraphNode {{node_id: r.dst}}) "
                        f"MERGE (a)-[x:{rel}]->(b) "
                        f"SET x.layer = r.layer, x.modes = r.modes, "
                        f"x.mode_scope = r.mode_scope, x.extraction_method = r.extraction_method",
                        rows=chunk)
                    edge_total += len(chunk)
        return {"nodes": len(nodes), "edges": edge_total,
                "labels": sorted(by_label), "rel_types": sorted(by_rel), "uri": uri}
    finally:
        driver.close()


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Phase 3 Stage 3.4: load graph into Neo4j.")
    p.add_argument("--config", type=Path, default=None)
    p.add_argument("--phase2-root", type=Path, default=None)
    p.add_argument("--uri", type=str, default=None)
    p.add_argument("--user", type=str, default=None)
    p.add_argument("--no-wipe", dest="wipe", action="store_false", default=True)
    return p


def main(argv: Optional[Sequence[str]] = None) -> None:
    args = build_arg_parser().parse_args(argv)
    gc.load_env()
    cfg = gc.load_config(args.config)
    p3 = gc.section(cfg, "phase3")
    stores = gc.section(cfg, "stores")

    phase2_root = args.phase2_root.resolve() if args.phase2_root else gc.resolve_path(cfg, p3.get("phase2_root"))
    uri = gc.pick(args.uri, None, stores.get("neo4j_uri"), "bolt://localhost:7687")
    user = gc.pick(args.user, None, stores.get("neo4j_user"), "neo4j")
    password = os.environ.get("NEO4J_PASSWORD")
    if not password:
        raise SystemExit("[P3.4] NEO4J_PASSWORD not set (put it in .env).")
    if phase2_root is None:
        raise SystemExit("[P3.4] need phase2_root (config.yaml [phase3] or --phase2-root).")

    info = run(phase2_root, uri=uri, user=user, password=password, wipe=args.wipe)
    print(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()
