#!/usr/bin/env python3
"""Phase 3 - Stages 3.1 + 3.2: local dense + BM25 hybrid index (Qdrant embedded).

LOCAL-FIRST. Qdrant runs in embedded mode - a folder on disk (like Chroma/FAISS),
no server, no Docker. Dense vectors come from a locally loaded Qwen3-Embedding-4B;
BM25 sparse vectors come from fastembed (in-process). Both live in one collection
so a single hybrid query fuses them.

Only `embeddable=True` units from Stage 3.0 are indexed.

Requires: pip install qdrant-client fastembed sentence-transformers
Run:
    python -m phase_3.build_index
"""
from __future__ import annotations

import argparse
import json
import uuid
from pathlib import Path
from typing import Any, Optional, Sequence

try:
    import grag_config as gc  # type: ignore
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import grag_config as gc  # type: ignore

from phase_3.models import get_embedder

_NS = uuid.UUID("00000000-0000-0000-0000-0000000150e8")


def point_id(node_id: str) -> str:
    return str(uuid.uuid5(_NS, node_id))


def _read_embeddable(units_path: Path) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    with units_path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            u = json.loads(line)
            if u.get("embeddable") and u.get("text"):
                out.append(u)
    return out


def _open_qdrant(stores: dict, index_root: Path):
    """Local (embedded path) by default; server only if vector_backend=qdrant_server."""
    from qdrant_client import QdrantClient  # lazy
    backend = (stores.get("vector_backend") or "qdrant_local").lower()
    if backend == "qdrant_server":
        return QdrantClient(url=stores.get("qdrant_url", "http://localhost:6333")), "server"
    qpath = stores.get("qdrant_path") or "phase3_index/qdrant"
    p = Path(qpath)
    if not p.is_absolute():
        p = index_root.parent / qpath if index_root else Path(qpath)
    p.parent.mkdir(parents=True, exist_ok=True)
    return QdrantClient(path=str(p)), str(p)


def run(corpus_out: Path, index_root: Path, *, stores: dict, retrieval: dict,
        collection: str) -> dict[str, Any]:
    from qdrant_client import models  # lazy
    from fastembed import SparseTextEmbedding  # lazy

    units = _read_embeddable(corpus_out / "retrieval_units.jsonl")
    if not units:
        raise SystemExit(f"[P3.1] no embeddable units in {corpus_out} - run Stage 3.0 first.")
    texts = [u["text"] for u in units]

    embedder = get_embedder(retrieval)          # local Qwen3-Embedding-4B by default
    dim = embedder.dim()
    dense = embedder.embed_documents(texts)

    bm25 = SparseTextEmbedding(model_name="Qdrant/bm25")
    sparse = list(bm25.embed(texts))

    client, where = _open_qdrant(stores, index_root)
    if client.collection_exists(collection):
        client.delete_collection(collection)
    client.create_collection(
        collection_name=collection,
        vectors_config={"dense": models.VectorParams(size=dim, distance=models.Distance.COSINE)},
        sparse_vectors_config={"bm25": models.SparseVectorParams(modifier=models.Modifier.IDF)},
    )
    # Payload indexes only matter (and only work) on a server Qdrant; in local
    # mode filtering still works, just unaccelerated, so skip them there.
    if where == "server":
        for field in ("node_type", "modes", "mode_scope", "node_id"):
            try:
                client.create_payload_index(collection, field_name=field,
                                            field_schema=models.PayloadSchemaType.KEYWORD)
            except Exception:
                pass

    points = []
    for u, dv, sv in zip(units, dense, sparse):
        points.append(models.PointStruct(
            id=point_id(u["node_id"]),
            vector={"dense": dv,
                    "bm25": models.SparseVector(indices=sv.indices.tolist(),
                                                values=sv.values.tolist())},
            payload={"node_id": u["node_id"], "node_type": u["node_type"],
                     "modes": u.get("modes", ["COMMON"]), "mode_scope": u.get("mode_scope"),
                     "section_id": u.get("section_id"), "text_kind": u.get("text_kind"),
                     "text": u["text"]},
        ))
    B = 256
    for i in range(0, len(points), B):
        client.upsert(collection_name=collection, points=points[i:i + B])

    return {"indexed": len(points), "dense_dim": dim, "collection": collection,
            "vector_backend": stores.get("vector_backend", "qdrant_local"),
            "store_location": where,
            "embedding_backend": retrieval.get("embedding_backend", "local"),
            "embedding_model": retrieval.get("embedding_model")}


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Phase 3 Stages 3.1+3.2: local dense+BM25 index.")
    p.add_argument("--config", type=Path, default=None)
    p.add_argument("--corpus-out", type=Path, default=None)
    return p


def main(argv: Optional[Sequence[str]] = None) -> None:
    args = build_arg_parser().parse_args(argv)
    gc.load_env()
    cfg = gc.load_config(args.config)
    p3 = gc.section(cfg, "phase3")
    retrieval = gc.section(cfg, "retrieval")
    stores = gc.section(cfg, "stores")

    corpus_out = args.corpus_out.resolve() if args.corpus_out else gc.resolve_path(cfg, p3.get("corpus_out"))
    index_root = gc.resolve_path(cfg, p3.get("index_root"))
    collection = stores.get("qdrant_collection", "iso15118_nodes")
    if corpus_out is None:
        raise SystemExit("[P3.1] need corpus_out (config.yaml [phase3] or --corpus-out).")

    info = run(corpus_out, index_root, stores=stores, retrieval=retrieval, collection=collection)
    print(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()
