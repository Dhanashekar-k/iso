#!/usr/bin/env python3
"""Phase 3 - Stages 3.5 + 3.6 (LOCAL): hybrid retrieval -> tagged seed nodes.

Given ONE fixed subquery (+ caller-provided mode, optional protocol_region),
return seed node_ids for Phase 4. Fully local: embedded Qdrant, local embedder,
local reranker. Does NOT answer the query, expand the graph, attach the COMMON
spine, or judge sufficiency - those are Phase 4.

Pipeline:
  1. exact-term resolution        -> exact_seed (deterministic; never pruned)
  2. dense search  (local Qwen3)  } both mode-filtered to {mode, COMMON}
  3. BM25 search   (local)        }
  4. manual RRF fusion            -> keeps per-retriever source provenance
  5. local rerank (small CE)      -> reorders fuzzy candidates only
  6. optional protocol_region     -> soft score bias (never a hard filter)
  7. role tagging + COMMON cap    -> exact / target_branch / common_candidate / side_evidence
  8. structured seed output for Phase 4

Run:
    python -m phase_3.retrieve_local "How does AC charging authorization work?" --mode AC
    python -m phase_3.retrieve_local "..." --mode AC --protocol-region authorization
    python -m phase_3.retrieve_local "What does V2G20-2320 depend on?" --mode COMMON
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

from phase_3 import exact_terms as ET
from phase_3.models import get_embedder, get_reranker

# Soft region lexicon: a hint for ranking bias only. Missing/imperfect region
# must NOT remove evidence - it just nudges matching candidates up slightly.
REGION_KEYWORDS = {
    "setup": ["session setup", "sessionsetup", "setup"],
    "service_selection": ["service discovery", "servicediscovery", "service selection",
                          "serviceselection", "service detail", "offered service"],
    "authorization": ["authorization", "authorisation", "authorize", "pnc", "eim", "identification mode"],
    "certificate": ["certificate", "x.509", "x509", "pki", "cert chain", "contract certificate"],
    "power_transfer": ["power delivery", "powerdelivery", "power transfer", "energy transfer"],
    "charge_loop": ["charge loop", "charging loop", "charging status", "current demand",
                    "currentdemand", "charging status"],
    "schedule_exchange": ["schedule exchange", "scheduleexchange", "tariff", "price", "pricing"],
    "timing": ["timer", "timeout", "timing", "sequence timeout", "performance time"],
    "error_handling": ["error", "failed", "fault", "abort", "negative response", "responsecode"],
    "session_stop": ["session stop", "sessionstop", "terminate", "stop charging"],
}
REGION_BONUS = 0.15   # additive nudge on the normalized rank score


def _read_units_map(corpus_out: Path) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    with (corpus_out / "retrieval_units.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                u = json.loads(line)
                out[u["node_id"]] = u
    return out


def _open_qdrant(stores: dict, index_root: Path):
    from qdrant_client import QdrantClient
    backend = (stores.get("vector_backend") or "qdrant_local").lower()
    if backend == "qdrant_server":
        return QdrantClient(url=stores.get("qdrant_url", "http://localhost:6333"))
    qpath = stores.get("qdrant_path") or "phase3_index/qdrant"
    p = Path(qpath)
    if not p.is_absolute():
        p = index_root.parent / qpath if index_root else Path(qpath)
    return QdrantClient(path=str(p))


def _mode_filter(mode: Optional[str]):
    from qdrant_client import models
    if not mode:
        return None
    allowed = list({mode, "COMMON"})
    return models.Filter(must=[models.FieldCondition(
        key="modes", match=models.MatchAny(any=allowed))])


def _rrf(rank_lists: list[list[str]], k: int = 60) -> dict[str, float]:
    scores: dict[str, float] = {}
    for ranked in rank_lists:
        for rank, nid in enumerate(ranked):
            scores[nid] = scores.get(nid, 0.0) + 1.0 / (k + rank + 1)
    return scores


# Node-type families used for pooled selection and role tagging. Purely
# structural - no query text, no mode keywords - so this is general across the
# whole spec, not tuned to any single question.
ANCHOR_TYPES = {"requirement", "message", "timer", "state", "transition"}
CONTEXT_TYPES = {"chunk", "table", "figure"}


def _role(node_type: Optional[str]) -> str:
    """Seed role from node_type only. Protocol anchors are what Phase 4 expands
    from; chunks are explanatory context; tables/figures are side artifacts.
    COMMON vs mode-specific is left to Phase 4 (we keep mode_scope on each seed),
    so COMMON is never down-weighted or capped here."""
    if node_type in ("table", "figure"):
        return "side_evidence_seed"
    if node_type == "chunk":
        return "context_seed"
    return "target_branch_seed"


def _region_match(text: str, section_id: Optional[str], region: Optional[str]) -> bool:
    if not region or region == "unknown":
        return False
    hay = f"{text or ''} {section_id or ''}".lower()
    return any(kw in hay for kw in REGION_KEYWORDS.get(region, []))


def retrieve(query: str, cfg: dict, *, mode: Optional[str] = None,
             protocol_region: Optional[str] = None,
             top_seeds: int = 10, max_common: int = 4,
             anchor_k: int = 8, context_k: int = 4,
             candidate_limit: int = 40) -> dict[str, Any]:
    from qdrant_client import models
    from fastembed import SparseTextEmbedding

    p3 = gc.section(cfg, "phase3")
    retrieval = gc.section(cfg, "retrieval")
    stores = gc.section(cfg, "stores")
    corpus_out = gc.resolve_path(cfg, p3.get("corpus_out"))
    index_root = gc.resolve_path(cfg, p3.get("index_root"))
    collection = stores.get("qdrant_collection", "iso15118_nodes")
    region = protocol_region or "unknown"

    units = _read_units_map(corpus_out)
    terms = json.loads((corpus_out / "exact_terms.json").read_text(encoding="utf-8"))

    # 1. exact seeds (deterministic) ---------------------------------------
    parsed = ET.extract_terms(query, terms)
    exact_ids = parsed["seeds"]
    inferred_mode = mode or parsed["mode"]   # caller mode wins; parse only as fallback

    # 2-3. dense + BM25 (mode-filtered) ------------------------------------
    embedder = get_embedder(retrieval)
    qvec = embedder.embed_query(query)
    bm25 = SparseTextEmbedding(model_name="Qdrant/bm25")
    qsp = next(iter(bm25.query_embed(query)))

    client = _open_qdrant(stores, index_root)
    qfilter = _mode_filter(inferred_mode)

    dense_hits = client.query_points(collection, query=qvec, using="dense",
                                     query_filter=qfilter, limit=candidate_limit,
                                     with_payload=True).points
    sparse_hits = client.query_points(
        collection, using="bm25", query_filter=qfilter, limit=candidate_limit,
        query=models.SparseVector(indices=qsp.indices.tolist(), values=qsp.values.tolist()),
        with_payload=True).points

    payload: dict[str, dict[str, Any]] = {}
    dense_rank = [h.payload["node_id"] for h in dense_hits]
    sparse_rank = [h.payload["node_id"] for h in sparse_hits]
    sources: dict[str, set] = {}
    for h in dense_hits:
        payload[h.payload["node_id"]] = h.payload
        sources.setdefault(h.payload["node_id"], set()).add("dense")
    for h in sparse_hits:
        payload[h.payload["node_id"]] = h.payload
        sources.setdefault(h.payload["node_id"], set()).add("bm25")

    # 4. manual RRF fusion (keeps source provenance) -----------------------
    fused = _rrf([dense_rank, sparse_rank])
    exact_set = set(exact_ids)
    cand_ids = [nid for nid in fused if nid not in exact_set]

    # 5. local rerank (fuzzy candidates only) -> base relevance ------------
    reranker = get_reranker(retrieval)
    rr_map: dict[str, float] = {}
    if reranker and cand_ids:
        texts = [payload[n].get("text", "") for n in cand_ids]
        rr = reranker.rerank(query, texts)
        rr_map = {nid: float(rr[i]) for i, nid in enumerate(cand_ids)}

    def _base(nid: str) -> float:
        return rr_map[nid] if nid in rr_map else fused.get(nid, 0.0)

    # 6. unified normalized score map (+ optional region soft bias) --------
    score_map: dict[str, float] = {}
    if cand_ids:
        vals = [_base(n) for n in cand_ids]
        lo, hi = min(vals), max(vals)
        rng = (hi - lo) or 1.0
        for n in cand_ids:
            b = (_base(n) - lo) / rng
            if region != "unknown" and _region_match(
                    payload[n].get("text", ""), payload[n].get("section_id"), region):
                b += REGION_BONUS
            score_map[n] = b

    # 6b. structural promotion via source_chunk_ids (no keywords) ----------
    #   chunk -> requirements it contains   (recovers buried governing reqs)
    #   requirement -> its source chunk     (keeps explanatory provenance)
    # Links derive only from node_type + source_chunk_ids, so this is fully
    # general across the spec - nothing query- or mode-specific.
    req_to_chunks = {nid: (u.get("source_chunk_ids") or [])
                     for nid, u in units.items() if u.get("node_type") == "requirement"}
    chunk_to_reqs: dict[str, list[str]] = {}
    for rid, chs in req_to_chunks.items():
        for c in chs:
            chunk_to_reqs.setdefault(c, []).append(rid)

    def _ntype(nid: str) -> Optional[str]:
        return (payload.get(nid) or units.get(nid, {})).get("node_type")

    def _mode_ok(nid: str) -> bool:
        m = units.get(nid, {}).get("modes") or []
        return (not inferred_mode) or (inferred_mode in m) or ("COMMON" in m)

    promoted: dict[str, tuple] = {}
    for nid in list(score_map):
        t = _ntype(nid)
        if t == "chunk":
            for rid in chunk_to_reqs.get(nid, []):
                if rid in exact_set or rid in score_map or not _mode_ok(rid):
                    continue
                s = score_map[nid] - 1e-6
                if rid not in promoted or promoted[rid][0] < s:
                    promoted[rid] = (s, "promoted:chunk->req")
        elif t == "requirement":
            for cid in req_to_chunks.get(nid, []):
                if cid in exact_set or cid in score_map:
                    continue
                s = score_map[nid] - 1e-6
                if cid not in promoted or promoted[cid][0] < s:
                    promoted[cid] = (s, "promoted:req->chunk")
    for nid, (s, src) in promoted.items():
        score_map[nid] = s
        sources.setdefault(nid, set()).add(src)

    # 7. pooled selection: protocol anchors vs context (type quotas) -------
    # Stops verbose chunks from crowding out atomic requirements. Quotas are
    # config knobs, applied to every query identically.
    ranked = sorted(score_map, key=lambda n: score_map[n], reverse=True)
    anchor_sel: list[str] = []
    context_sel: list[str] = []
    for nid in ranked:
        t = _ntype(nid)
        if t in ANCHOR_TYPES and len(anchor_sel) < anchor_k:
            anchor_sel.append(nid)
        elif t in CONTEXT_TYPES and len(context_sel) < context_k:
            context_sel.append(nid)
        if len(anchor_sel) >= anchor_k and len(context_sel) >= context_k:
            break

    # 8. role tagging + structured output ----------------------------------
    def make_seed(nid: str, src: str) -> dict[str, Any]:
        pl = payload.get(nid) or units.get(nid, {})
        t = pl.get("node_type")
        return {
            "node_id": nid, "node_type": t,
            "modes": pl.get("modes"), "mode_scope": pl.get("mode_scope"),
            "protocol_region": region,
            "region_match": _region_match(pl.get("text", ""), pl.get("section_id"), region),
            "retrieval_source": src,
            "score": score_map.get(nid),
            "seed_role": _role(t),
            "text_preview": (pl.get("text", "") or "")[:200],
            "metadata": {"section_id": pl.get("section_id"), "text_kind": pl.get("text_kind")},
        }

    seeds: list[dict[str, Any]] = []
    for nid in exact_ids:
        u = units.get(nid, {})
        seeds.append({
            "node_id": nid, "node_type": u.get("node_type"),
            "modes": u.get("modes"), "mode_scope": u.get("mode_scope"),
            "protocol_region": region, "region_match": False,
            "retrieval_source": "exact", "score": None, "seed_role": "exact_seed",
            "text_preview": (u.get("text", "") or "")[:200],
            "metadata": {"section_id": u.get("section_id"), "text_kind": u.get("text_kind")},
        })
    for nid in anchor_sel + context_sel:
        seeds.append(make_seed(nid, "+".join(sorted(sources.get(nid, {"hybrid"})))))

    return {
        "query": query, "mode": inferred_mode, "protocol_region": region,
        "counts": {"exact": len(exact_ids), "anchors": len(anchor_sel),
                   "context": len(context_sel), "promoted": len(promoted)},
        "seeds": seeds,
    }


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Phase 3 local hybrid retrieve -> seed nodes.")
    p.add_argument("query", type=str)
    p.add_argument("--config", type=Path, default=None)
    p.add_argument("--mode", type=str, default=None, choices=["AC", "DC", "WPT", "ACDP", "COMMON"])
    p.add_argument("--protocol-region", type=str, default=None)
    p.add_argument("--top-seeds", type=int, default=None)
    p.add_argument("--max-common", type=int, default=None)
    p.add_argument("--anchor-k", type=int, default=None, help="protocol anchor quota")
    p.add_argument("--context-k", type=int, default=None, help="context (chunk/table/figure) quota")
    p.add_argument("--json", action="store_true", help="print full JSON instead of a table")
    return p


def main(argv: Optional[Sequence[str]] = None) -> None:
    args = build_arg_parser().parse_args(argv)
    gc.load_env()
    cfg = gc.load_config(args.config)
    p3 = gc.section(cfg, "phase3")
    top_seeds = gc.pick(args.top_seeds, None, p3.get("top_seeds"), 10)
    max_common = gc.pick(args.max_common, None, p3.get("max_common_seeds"), 4)
    anchor_k = gc.pick(args.anchor_k, None, p3.get("anchor_k"), 8)
    context_k = gc.pick(args.context_k, None, p3.get("context_k"), 4)
    candidate_limit = int(p3.get("candidate_limit", 40))

    out = retrieve(args.query, cfg, mode=args.mode, protocol_region=args.protocol_region,
                   top_seeds=int(top_seeds), max_common=int(max_common),
                   anchor_k=int(anchor_k), context_k=int(context_k),
                   candidate_limit=candidate_limit)
    if args.json:
        print(json.dumps(out, indent=2, ensure_ascii=False)); return
    print(f"query: {out['query']}  | mode={out['mode']}  region={out['protocol_region']}")
    print(f"seeds: {out['counts']}")
    for s in out["seeds"]:
        sc = f"{s['score']:.3f}" if isinstance(s["score"], float) else "  -  "
        rm = "*" if s["region_match"] else " "
        print(f"  [{s['seed_role']:20}] {s['node_id']:34} {s['node_type'] or '':11} "
              f"src={s['retrieval_source']:11} score={sc} {rm}")


if __name__ == "__main__":
    main()