#!/usr/bin/env python3
"""Phase 3 - Stages 3.5 + 3.6: hybrid retrieval + reranking -> seed nodes.

Given ONE fixed subquery, return a small set of strong seed node_ids - the
starting points for Phase 4 graph expansion. This does NOT answer the query.

Pipeline:
  1. Exact terms (3.3) -> guaranteed seeds (deterministic; bypass the reranker).
  2. Hybrid search in Qdrant: dense (Qwen3-Embedding) + BM25 sparse, fused by RRF,
     with an optional mode payload filter (mode-specific evidence is kept from
     bleeding across modes; COMMON is always allowed through).
  3. Rerank the fuzzy hits with the instruction-aware reranker (orders; never
     prunes the guaranteed seeds).
  4. Return seeds tagged so Phase 4 can sort them into spine / branch / side.

Requires Qdrant + embedding (+ optional reranker) endpoints up, and the index
built (build_qdrant.py). Run as a smoke test:
    python -m phase_3.retrieve "How does AC charging authorization work?"
    python -m phase_3.retrieve "What does V2G20-2320 depend on?" --mode COMMON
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

from phase_3.clients import embedding_from_cfg, reranker_from_cfg
from phase_3 import exact_terms as ET


def hybrid_search(query: str, *, qdrant_url: str, collection: str, embed_cfg: dict,
                  mode: Optional[str], limit: int = 30) -> list[dict[str, Any]]:
    from qdrant_client import QdrantClient, models  # lazy
    from fastembed import SparseTextEmbedding  # lazy

    embedder = embedding_from_cfg(embed_cfg)
    qdense = embedder.embed_query(query)
    bm25 = SparseTextEmbedding(model_name="Qdrant/bm25")
    qsparse = next(iter(bm25.query_embed(query)))

    qfilter = None
    if mode:
        # allow the requested mode OR COMMON (the shared spine the mode inherits)
        qfilter = models.Filter(must=[models.FieldCondition(
            key="modes", match=models.MatchAny(any=[mode, "COMMON"]))])

    res = QdrantClient(url=qdrant_url).query_points(
        collection_name=collection,
        prefetch=[
            models.Prefetch(query=qdense, using="dense", limit=limit, filter=qfilter),
            models.Prefetch(query=models.SparseVector(indices=qsparse.indices.tolist(),
                                                      values=qsparse.values.tolist()),
                            using="bm25", limit=limit, filter=qfilter),
        ],
        query=models.FusionQuery(fusion=models.Fusion.RRF),
        limit=limit, with_payload=True,
    )
    return [{"node_id": p.payload["node_id"], "node_type": p.payload["node_type"],
             "modes": p.payload.get("modes"), "text": p.payload.get("text", ""),
             "score": p.score} for p in res.points]


def retrieve(query: str, cfg: dict, *, mode_override: Optional[str] = None,
             limit: int = 30, top_seeds: int = 8) -> dict[str, Any]:
    p3 = gc.section(cfg, "phase3")
    rm = gc.section(cfg, "retrieval_models")
    stores = gc.section(cfg, "stores")
    corpus_out = gc.resolve_path(cfg, p3.get("corpus_out"))

    terms = json.loads((corpus_out / "exact_terms.json").read_text(encoding="utf-8"))
    parsed = ET.extract_terms(query, terms)
    mode = mode_override or parsed["mode"]

    hits = hybrid_search(query, qdrant_url=stores.get("qdrant_url", "http://localhost:6333"),
                         collection=stores.get("qdrant_collection", "iso15118_nodes"),
                         embed_cfg=rm, mode=mode, limit=limit)

    # rerank the fuzzy hits (guaranteed seeds bypass and are always kept)
    if rm.get("use_reranker", True) and hits:
        reranker = reranker_from_cfg(rm)
        scores = reranker.rerank(query, [h["text"] for h in hits])
        for h, s in zip(hits, scores):
            h["rerank_score"] = s
        hits.sort(key=lambda h: h.get("rerank_score", 0.0), reverse=True)

    guaranteed = set(parsed["seeds"])
    fuzzy_seeds = [h["node_id"] for h in hits if h["node_id"] not in guaranteed][:top_seeds]

    return {
        "query": query, "mode_filter": mode,
        "guaranteed_seeds": parsed["seeds"], "matched_terms": parsed["matched"],
        "fuzzy_seeds": fuzzy_seeds,
        "hits": hits[:top_seeds],
        "all_seeds": parsed["seeds"] + fuzzy_seeds,
    }


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Phase 3 Stages 3.5+3.6: hybrid retrieve + rerank.")
    p.add_argument("query", type=str)
    p.add_argument("--config", type=Path, default=None)
    p.add_argument("--mode", type=str, default=None, choices=["AC", "DC", "WPT", "ACDP", "COMMON"])
    p.add_argument("--limit", type=int, default=30)
    p.add_argument("--top-seeds", type=int, default=8)
    return p


def main(argv: Optional[Sequence[str]] = None) -> None:
    args = build_arg_parser().parse_args(argv)
    gc.load_env()
    cfg = gc.load_config(args.config)
    out = retrieve(args.query, cfg, mode_override=args.mode, limit=args.limit, top_seeds=args.top_seeds)
    # compact print
    print(f"query: {out['query']}  (mode filter: {out['mode_filter']})")
    print(f"guaranteed seeds: {out['guaranteed_seeds']}")
    print("top seeds:")
    for h in out["hits"]:
        rr = h.get("rerank_score")
        rr = f" rr={rr:.3f}" if rr is not None else ""
        print(f"  {h['node_id']:40} [{h['node_type']}] rrf={h['score']:.4f}{rr}")


if __name__ == "__main__":
    main()
