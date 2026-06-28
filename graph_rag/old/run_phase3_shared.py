"""Phase 3 v2: Hybrid Multimodal Graph RAG Retrieval Layer.

Consumes ALL Phase 2 outputs and builds a full hybrid retrieval system:
- Multi-view dense + BM25 indexing over retrieval_units.jsonl
- Confidence-weighted graph adjacency from all edge sources
- Entity alias resolution from canonical_entity_map + entity_aliases
- Protocol identifier index from message/timer/field/state/response_code nodes
- Scenario soft boosting from scenario_tags
- Heuristic query classifier with adaptive pipeline routing
- Two-stage graph expansion (pre-rerank + post-rerank context)
- Cross-encoder reranking
- Per-query debug logging
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import os
import re
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

import numpy as np

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

TOKEN_RE = re.compile(r"[A-Za-z0-9_./:-]+")
WHITESPACE_RE = re.compile(r"\s+")

# Identifier detection patterns
REQ_ID_RE = re.compile(r"\bV2G20-(\d{3,5})\b", re.IGNORECASE)
TABLE_REF_RE = re.compile(r"\bTable\s+([A-Z]?\d+(?:\.\d+)*)\b", re.IGNORECASE)
FIGURE_REF_RE = re.compile(r"\b(?:Figure|Fig\.?)\s+([A-Z]?\d+(?:\.\d+)*)\b", re.IGNORECASE)
MESSAGE_NAME_RE = re.compile(r"\b([A-Z][A-Za-z0-9_]*(?:Req|Res))\b")
CLAUSE_REF_RE = re.compile(r"\b(?:clause|subclause|section)\s+([A-Z]?\d+(?:\.\d+)+)\b", re.IGNORECASE)

# Scenario detection patterns
SCENARIO_PATTERNS = {
    "AC": re.compile(r"\bAC\b(?!\s*(?:knowledge|power|current))", re.IGNORECASE),
    "DC": re.compile(r"\bDC\b(?!\s*(?:power|current|offset))", re.IGNORECASE),
    "WPT": re.compile(r"\b(?:WPT|wireless|inductive)\b", re.IGNORECASE),
    "ACDP": re.compile(r"\bACDP\b", re.IGNORECASE),
}

# Broad identifiers that should NOT bypass scoring
BROAD_IDENTIFIERS = frozenset({
    "evcc", "secc", "ac", "dc", "tls", "certificate", "message", "session",
    "service", "field", "state", "timer", "request", "response", "charging",
    "vehicle", "evse", "protocol", "iso", "15118",
})

# Edge type decay factors
EDGE_TYPE_DECAY = {
    "precedes": 0.92,
    "follows": 0.92,
    "structural": 0.85,
    "contains": 0.85,
    "belongs_to": 0.85,
    "references": 0.82,
    "protocol": 0.82,
    "co_describes": 0.80,
    "same_topic_as": 0.80,
    "semantic": 0.75,
}
DEFAULT_EDGE_DECAY = 0.78

# Scenario boost multipliers
SCENARIO_BOOST = {
    "exact": 1.25,
    "multi": 1.10,
    "common": 1.00,
    "unknown": 1.00,
    "mismatch": 0.90,
}

# Multi-view dedup bonus
MULTI_VIEW_BONUS = 0.05

DEFAULT_EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
DEFAULT_RERANKER_MODEL = "BAAI/bge-reranker-v2-m3"
DEFAULT_COLLECTION_NAME = "phase3v2_retrieval_units"


# ---------------------------------------------------------------------------
# Utility Functions
# ---------------------------------------------------------------------------

def norm_text(text: Any) -> str:
    return WHITESPACE_RE.sub(" ", str(text or "")).strip()


def tokenize(text: str) -> List[str]:
    return [tok.lower() for tok in TOKEN_RE.findall(norm_text(text))]


def truncate(text: Any, max_chars: int) -> str:
    text = norm_text(text)
    if max_chars <= 0 or len(text) <= max_chars:
        return text
    return text[:max_chars].rstrip() + " ... [truncated]"


def unique_keep_order(values: Iterable[Any]) -> List[str]:
    out: List[str] = []
    seen: set = set()
    for value in values:
        value = norm_text(value)
        if not value or value in seen:
            continue
        seen.add(value)
        out.append(value)
    return out


def batched(seq: Sequence, batch_size: int):
    for i in range(0, len(seq), batch_size):
        yield seq[i:i + batch_size]


def read_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def read_jsonl(path: Path) -> List[dict]:
    if not path.exists():
        return []
    rows = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def write_jsonl(path: Path, rows: Iterable[dict]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            count += 1
    return count


def read_gzip_json(path: Path) -> dict:
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def write_gzip_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)


def minmax_normalize(scores: Dict[str, float]) -> Dict[str, float]:
    if not scores:
        return {}
    vals = list(scores.values())
    lo, hi = min(vals), max(vals)
    if hi <= lo:
        return {k: 1.0 for k in scores}
    return {k: (v - lo) / (hi - lo) for k, v in scores.items()}


def query_hash(query: str) -> str:
    return hashlib.md5(query.encode()).hexdigest()[:12]


# ---------------------------------------------------------------------------
# Data Structures
# ---------------------------------------------------------------------------

@dataclass
class RetrievalUnit:
    """A single retrieval view of an evidence unit."""
    retrieval_id: str
    evidence_id: str
    view_type: str  # raw, summary, entity, context
    embedding_text: str
    bm25_text: str
    metadata: Dict[str, Any]

    def to_json(self) -> dict:
        return {
            "retrieval_id": self.retrieval_id,
            "evidence_id": self.evidence_id,
            "view_type": self.view_type,
            "embedding_text": self.embedding_text,
            "bm25_text": self.bm25_text,
            "metadata": self.metadata,
        }


@dataclass
class GraphEdge:
    """A deduplicated, confidence-weighted graph edge."""
    src: str
    dst: str
    rel: str
    edge_type: str  # flow, structural, protocol, semantic, evidence_link
    confidence: float
    decay: float
    source_files: List[str]


@dataclass
class QueryAnalysis:
    """Result of heuristic query classification."""
    raw_query: str
    detected_scenario: Optional[str] = None
    detected_identifiers: List[Dict[str, str]] = field(default_factory=list)
    query_type: str = "semantic"  # semantic, identifier_lookup, structural, sequence
    graph_hops: int = 1
    doc_type_preference: Optional[List[str]] = None
    expanded_query_terms: List[str] = field(default_factory=list)

    def to_json(self) -> dict:
        return {
            "raw_query": self.raw_query,
            "detected_scenario": self.detected_scenario,
            "detected_identifiers": self.detected_identifiers,
            "query_type": self.query_type,
            "graph_hops": self.graph_hops,
            "doc_type_preference": self.doc_type_preference,
            "expanded_query_terms": self.expanded_query_terms,
        }


# ---------------------------------------------------------------------------
# Phase 2 Bundle Loader
# ---------------------------------------------------------------------------

def validate_phase2_root(phase2_root: Path) -> None:
    """Validate that required Phase 2 files exist before building."""
    required_files = [
        "manifest.json",
        "evidence_units.jsonl",
        "retrieval_units.jsonl",
        "concept_nodes.jsonl",
        "semantic_edges.jsonl",
    ]
    important_files = [
        "paragraph_flow_edges.jsonl",
        "evidence_links.jsonl",
        "entity_aliases.jsonl",
        "canonical_entity_map.json",
        "scenario_tags.jsonl",
        "phase2_unified_edges.jsonl",
    ]
    missing_required = [f for f in required_files if not (phase2_root / f).exists()]
    missing_important = [f for f in important_files if not (phase2_root / f).exists()]

    if missing_required:
        raise FileNotFoundError(
            f"Phase 2 root is missing REQUIRED files: {missing_required}\n"
            f"Path: {phase2_root}\n"
            f"Cannot build Phase 3 index without these files."
        )
    if missing_important:
        print(f"[Phase 3] WARNING: Missing recommended files (will proceed with reduced capability): "
              f"{missing_important}")


def load_phase2_bundle(phase2_root: Path) -> Dict[str, Any]:
    """Load ALL Phase 2 outputs into a single bundle."""
    root = phase2_root.resolve()
    validate_phase2_root(root)

    # Core evidence and concepts
    evidence_units = read_jsonl(root / "evidence_units.jsonl")
    concept_nodes = read_jsonl(root / "concept_nodes.jsonl")
    semantic_edges = read_jsonl(root / "semantic_edges.jsonl")

    # Retrieval units (primary indexing source)
    retrieval_units = read_jsonl(root / "retrieval_units.jsonl")

    # Graph edges
    paragraph_flow_edges = read_jsonl(root / "paragraph_flow_edges.jsonl")
    evidence_links = read_jsonl(root / "evidence_links.jsonl")
    protocol_fact_edges = read_jsonl(root / "protocol_fact_edges.jsonl")
    unified_edges = read_jsonl(root / "phase2_unified_edges.jsonl")
    unified_nodes = read_jsonl(root / "phase2_unified_nodes.jsonl")

    # Entity resolution
    entity_aliases = read_jsonl(root / "entity_aliases.jsonl")
    canonical_map_path = root / "canonical_entity_map.json"
    canonical_entity_map = read_json(canonical_map_path) if canonical_map_path.exists() else {}

    # Scenario tags
    scenario_tags = read_jsonl(root / "scenario_tags.jsonl")

    # Protocol nodes
    message_nodes = read_jsonl(root / "message_nodes.jsonl")
    timer_nodes = read_jsonl(root / "timer_nodes.jsonl")
    field_nodes = read_jsonl(root / "field_nodes.jsonl")
    state_nodes = read_jsonl(root / "state_nodes.jsonl")
    response_code_nodes = read_jsonl(root / "response_code_nodes.jsonl")
    message_pair_nodes = read_jsonl(root / "message_pair_nodes.jsonl")
    property_nodes = read_jsonl(root / "property_nodes.jsonl")

    # Manifest
    manifest_path = root / "manifest.json"
    manifest = read_json(manifest_path) if manifest_path.exists() else {}

    bundle = {
        "phase2_root": str(root),
        "evidence_units": evidence_units,
        "concept_nodes": concept_nodes,
        "semantic_edges": semantic_edges,
        "retrieval_units": retrieval_units,
        "paragraph_flow_edges": paragraph_flow_edges,
        "evidence_links": evidence_links,
        "protocol_fact_edges": protocol_fact_edges,
        "unified_edges": unified_edges,
        "unified_nodes": unified_nodes,
        "entity_aliases": entity_aliases,
        "canonical_entity_map": canonical_entity_map,
        "scenario_tags": scenario_tags,
        "message_nodes": message_nodes,
        "timer_nodes": timer_nodes,
        "field_nodes": field_nodes,
        "state_nodes": state_nodes,
        "response_code_nodes": response_code_nodes,
        "message_pair_nodes": message_pair_nodes,
        "property_nodes": property_nodes,
        "manifest": manifest,
    }

    # Print loading stats
    print(f"[Phase 3] Loaded Phase 2 bundle from: {root}")
    print(f"  evidence_units: {len(evidence_units)}")
    print(f"  retrieval_units: {len(retrieval_units)}")
    print(f"  concept_nodes: {len(concept_nodes)}")
    print(f"  semantic_edges: {len(semantic_edges)}")
    print(f"  paragraph_flow_edges: {len(paragraph_flow_edges)}")
    print(f"  evidence_links: {len(evidence_links)}")
    print(f"  protocol_fact_edges: {len(protocol_fact_edges)}")
    print(f"  unified_edges: {len(unified_edges)}")
    print(f"  unified_nodes: {len(unified_nodes)}")
    print(f"  entity_aliases: {len(entity_aliases)}")
    print(f"  canonical_entity_map entries: {len(canonical_entity_map)}")
    print(f"  scenario_tags: {len(scenario_tags)}")
    print(f"  message_nodes: {len(message_nodes)}")
    print(f"  timer_nodes: {len(timer_nodes)}")
    print(f"  field_nodes: {len(field_nodes)}")
    print(f"  state_nodes: {len(state_nodes)}")
    print(f"  response_code_nodes: {len(response_code_nodes)}")
    print(f"  message_pair_nodes: {len(message_pair_nodes)}")
    print(f"  property_nodes: {len(property_nodes)}")

    return bundle


# ---------------------------------------------------------------------------
# BM25 Index
# ---------------------------------------------------------------------------

class BM25Index:
    """BM25 sparse keyword index over retrieval units."""

    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.retrieval_ids: List[str] = []
        self.evidence_ids: List[str] = []
        self.view_types: List[str] = []
        self.doc_lengths: List[int] = []
        self.avgdl: float = 0.0
        self.doc_freqs: Dict[str, int] = {}
        self.postings: Dict[str, List[Tuple[int, int]]] = {}

    @classmethod
    def build(cls, units: Sequence[RetrievalUnit], k1: float = 1.5, b: float = 0.75) -> "BM25Index":
        index = cls(k1=k1, b=b)
        index.retrieval_ids = [u.retrieval_id for u in units]
        index.evidence_ids = [u.evidence_id for u in units]
        index.view_types = [u.view_type for u in units]

        postings: Dict[str, List[Tuple[int, int]]] = defaultdict(list)
        doc_freqs: Counter = Counter()
        doc_lengths: List[int] = []

        for ix, unit in enumerate(units):
            toks = tokenize(unit.bm25_text)
            tf = Counter(toks)
            doc_lengths.append(len(toks))
            for term, freq in tf.items():
                postings[term].append((ix, freq))
            doc_freqs.update(tf.keys())

        index.postings = dict(postings)
        index.doc_freqs = dict(doc_freqs)
        index.doc_lengths = doc_lengths
        index.avgdl = (sum(doc_lengths) / len(doc_lengths)) if doc_lengths else 0.0
        return index

    def search(self, query_tokens: List[str], top_k: int = 40) -> List[Dict[str, Any]]:
        """Search with pre-tokenized query (allows alias-expanded tokens)."""
        if not self.retrieval_ids or not query_tokens:
            return []

        n_docs = len(self.retrieval_ids)
        avgdl = self.avgdl or 1.0
        scores: Dict[int, float] = defaultdict(float)

        for term in query_tokens:
            postings = self.postings.get(term)
            if not postings:
                continue
            df = self.doc_freqs.get(term, 0)
            idf = math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))
            for doc_ix, tf in postings:
                dl = self.doc_lengths[doc_ix]
                denom = tf + self.k1 * (1.0 - self.b + self.b * (dl / avgdl))
                scores[doc_ix] += idf * ((tf * (self.k1 + 1.0)) / denom)

        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:top_k]
        return [
            {
                "retrieval_id": self.retrieval_ids[ix],
                "evidence_id": self.evidence_ids[ix],
                "view_type": self.view_types[ix],
                "score": float(score),
                "rank": rank,
            }
            for rank, (ix, score) in enumerate(ranked, start=1)
        ]

    def to_dict(self) -> dict:
        return {
            "k1": self.k1, "b": self.b,
            "retrieval_ids": self.retrieval_ids,
            "evidence_ids": self.evidence_ids,
            "view_types": self.view_types,
            "doc_lengths": self.doc_lengths,
            "avgdl": self.avgdl,
            "doc_freqs": self.doc_freqs,
            "postings": self.postings,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "BM25Index":
        obj = cls(k1=d["k1"], b=d["b"])
        obj.retrieval_ids = d["retrieval_ids"]
        obj.evidence_ids = d["evidence_ids"]
        obj.view_types = d["view_types"]
        obj.doc_lengths = [int(x) for x in d["doc_lengths"]]
        obj.avgdl = float(d["avgdl"])
        obj.doc_freqs = {k: int(v) for k, v in d["doc_freqs"].items()}
        obj.postings = {
            term: [(int(ix), int(tf)) for ix, tf in posting]
            for term, posting in d["postings"].items()
        }
        return obj


# ---------------------------------------------------------------------------
# Dense Index (ChromaDB)
# ---------------------------------------------------------------------------

class DenseIndex:
    """Dense vector index using ChromaDB."""

    def __init__(self, index_root: Path, collection_name: str = DEFAULT_COLLECTION_NAME):
        self.index_root = index_root
        self.collection_name = collection_name
        self.chroma_path = index_root / "chroma"
        self.chroma_path.mkdir(parents=True, exist_ok=True)

        import chromadb
        self.client = chromadb.PersistentClient(path=str(self.chroma_path))

    def reset_collection(self):
        try:
            self.client.delete_collection(self.collection_name)
        except Exception:
            pass
        return self.client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def add_units(self, units: Sequence[RetrievalUnit], embeddings: np.ndarray,
                  batch_size: int = 256, reset: bool = True):
        collection = self.reset_collection() if reset else self.client.get_or_create_collection(
            name=self.collection_name, metadata={"hnsw:space": "cosine"})

        for batch_start in range(0, len(units), batch_size):
            batch_end = min(batch_start + batch_size, len(units))
            batch_units = units[batch_start:batch_end]
            batch_embeds = embeddings[batch_start:batch_end]

            metadatas = []
            for u in batch_units:
                meta = {
                    "evidence_id": u.evidence_id,
                    "view_type": u.view_type,
                }
                # Add richer metadata from retrieval unit (Chroma requires str values)
                um = u.metadata or {}
                if um.get("section_id"):
                    meta["section_id"] = str(um["section_id"])
                if um.get("evidence_type"):
                    meta["evidence_type"] = str(um["evidence_type"])
                if um.get("classification"):
                    meta["classification"] = str(um["classification"])
                if um.get("scenario_tags"):
                    meta["scenario_tags"] = ",".join(str(t) for t in um["scenario_tags"][:5])
                metadatas.append(meta)

            collection.add(
                ids=[u.retrieval_id for u in batch_units],
                embeddings=[e.tolist() for e in batch_embeds],
                metadatas=metadatas,
            )

    def search(self, query_embedding: np.ndarray, top_k: int = 40) -> List[Dict[str, Any]]:
        collection = self.client.get_or_create_collection(
            name=self.collection_name, metadata={"hnsw:space": "cosine"})

        results = collection.query(
            query_embeddings=[query_embedding.tolist()],
            n_results=min(top_k, collection.count()),
            include=["distances", "metadatas"],
        )

        hits = []
        if results and results["ids"] and results["ids"][0]:
            for rank, (rid, dist, meta) in enumerate(
                zip(results["ids"][0], results["distances"][0], results["metadatas"][0]), start=1
            ):
                hits.append({
                    "retrieval_id": rid,
                    "evidence_id": meta.get("evidence_id", ""),
                    "view_type": meta.get("view_type", ""),
                    "score": 1.0 - float(dist),  # cosine similarity
                    "rank": rank,
                })
        return hits


# ---------------------------------------------------------------------------
# Embedding Encoder
# ---------------------------------------------------------------------------

class EmbeddingEncoder:
    def __init__(self, model_name: str, device: str = "cpu", normalize: bool = True):
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(model_name, device=device)
        self.normalize = normalize

    def encode(self, texts: Sequence[str], batch_size: int = 64, show_progress: bool = True) -> np.ndarray:
        arr = self.model.encode(
            list(texts), batch_size=batch_size, show_progress_bar=show_progress,
            convert_to_numpy=True, normalize_embeddings=self.normalize,
        )
        return np.asarray(arr, dtype=np.float32)

    def encode_query(self, text: str) -> np.ndarray:
        vec = self.model.encode(
            [text], batch_size=1, show_progress_bar=False,
            convert_to_numpy=True, normalize_embeddings=self.normalize,
        )
        return np.asarray(vec[0], dtype=np.float32)


# ---------------------------------------------------------------------------
# Cross-Encoder Reranker
# ---------------------------------------------------------------------------

class CrossEncoderReranker:
    def __init__(self, model_name: str, device: str = "cpu"):
        from sentence_transformers import CrossEncoder
        self.model = CrossEncoder(model_name, device=device)

    def score_pairs(self, query: str, texts: Sequence[str], batch_size: int = 16) -> List[float]:
        pairs = [(query, t) for t in texts]
        scores = self.model.predict(pairs, batch_size=batch_size, show_progress_bar=False)
        return [float(s) for s in np.asarray(scores, dtype=np.float32).tolist()]


# ---------------------------------------------------------------------------
# Graph Adjacency Builder
# ---------------------------------------------------------------------------

def classify_edge_type(rel: str) -> str:
    """Map relation name to edge type category for decay."""
    rel_lower = rel.lower().strip()
    if rel_lower in ("precedes", "follows"):
        return "flow"
    if rel_lower in ("contains", "belongs_to", "part_of", "has_section", "child_of", "parent_of"):
        return "structural"
    if rel_lower in ("references", "mentions", "cites"):
        return "references"
    if rel_lower in ("co_describes", "same_topic_as"):
        return "evidence_link"
    if rel_lower in ("sends", "receives", "triggers", "transitions_to", "has_field",
                     "has_timer", "has_response_code", "paired_with"):
        return "protocol"
    return "semantic"


def get_edge_decay(rel: str) -> float:
    """Get decay factor for a given relation."""
    rel_lower = rel.lower().strip()
    if rel_lower in EDGE_TYPE_DECAY:
        return EDGE_TYPE_DECAY[rel_lower]
    edge_type = classify_edge_type(rel_lower)
    type_decays = {
        "flow": 0.92, "structural": 0.85, "references": 0.82,
        "protocol": 0.82, "evidence_link": 0.80, "semantic": 0.75,
    }
    return type_decays.get(edge_type, DEFAULT_EDGE_DECAY)


def build_graph_adjacency(bundle: Dict[str, Any]) -> Dict[str, List[Dict[str, Any]]]:
    """Build deduplicated, confidence-weighted graph adjacency from all edge sources.

    Deduplicates by (src, rel, dst), keeping highest confidence.
    """
    # Collect all edges from all sources
    raw_edges: List[Tuple[str, str, str, float, str]] = []  # (src, rel, dst, confidence, source_file)

    # 1. Unified edges (most comprehensive)
    for edge in bundle.get("unified_edges", []):
        src = norm_text(edge.get("src") or edge.get("source") or edge.get("source_id") or "")
        dst = norm_text(edge.get("dst") or edge.get("target") or edge.get("target_id") or "")
        rel = norm_text(edge.get("rel") or edge.get("relation") or edge.get("type") or "related_to")
        conf = float(edge.get("confidence", 0.70))
        if src and dst and src != dst:
            raw_edges.append((src, rel, dst, conf, "unified_edges"))

    # 2. Paragraph flow edges
    for edge in bundle.get("paragraph_flow_edges", []):
        src = norm_text(edge.get("src", ""))
        dst = norm_text(edge.get("dst", ""))
        rel = norm_text(edge.get("rel", "precedes"))
        conf = float(edge.get("confidence", 0.95))
        if src and dst and src != dst:
            raw_edges.append((src, rel, dst, conf, "paragraph_flow_edges"))

    # 3. Evidence links (co_describes, same_topic_as)
    for edge in bundle.get("evidence_links", []):
        src = norm_text(edge.get("src", ""))
        dst = norm_text(edge.get("dst", ""))
        rel = norm_text(edge.get("rel", "co_describes"))
        conf = float(edge.get("confidence", 0.60))
        if src and dst and src != dst:
            raw_edges.append((src, rel, dst, conf, "evidence_links"))

    # 4. Protocol fact edges
    for edge in bundle.get("protocol_fact_edges", []):
        src = norm_text(edge.get("src") or edge.get("source") or "")
        dst = norm_text(edge.get("dst") or edge.get("target") or "")
        rel = norm_text(edge.get("rel") or edge.get("relation") or "protocol_link")
        conf = float(edge.get("confidence", 0.85))
        if src and dst and src != dst:
            raw_edges.append((src, rel, dst, conf, "protocol_fact_edges"))

    # 5. Semantic edges
    for edge in bundle.get("semantic_edges", []):
        src = norm_text(
            edge.get("source_id") or edge.get("src_id") or
            edge.get("source") or edge.get("src") or edge.get("from") or ""
        )
        dst = norm_text(
            edge.get("target_id") or edge.get("dst_id") or
            edge.get("target") or edge.get("dst") or edge.get("to") or ""
        )
        rel = norm_text(edge.get("relation") or edge.get("rel") or "semantic_link")
        conf = float(edge.get("confidence", 0.65))
        if src and dst and src != dst:
            raw_edges.append((src, rel, dst, conf, "semantic_edges"))

    # Deduplicate by (src, rel, dst) — keep highest confidence, merge source_files
    edge_map: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    for src, rel, dst, conf, source_file in raw_edges:
        key = (src, rel, dst)
        if key not in edge_map:
            edge_map[key] = {"confidence": conf, "source_files": [source_file]}
        else:
            existing = edge_map[key]
            if conf > existing["confidence"]:
                existing["confidence"] = conf
            if source_file not in existing["source_files"]:
                existing["source_files"].append(source_file)

    # Build adjacency: node -> list of {dst, rel, edge_type, confidence, decay}
    adjacency: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

    for (src, rel, dst), meta in edge_map.items():
        edge_type = classify_edge_type(rel)
        decay = get_edge_decay(rel)
        entry = {
            "dst": dst,
            "rel": rel,
            "edge_type": edge_type,
            "confidence": meta["confidence"],
            "decay": decay,
            "source_files": meta["source_files"],
        }
        adjacency[src].append(entry)
        # Also add reverse for undirected traversal (except flow edges which are directional)
        if edge_type != "flow":
            rev_entry = {
                "dst": src,
                "rel": rel,
                "edge_type": edge_type,
                "confidence": meta["confidence"],
                "decay": decay,
                "source_files": meta["source_files"],
            }
            adjacency[dst].append(rev_entry)

    # Compute graph stats for monitoring
    degrees = [len(v) for v in adjacency.values()]
    avg_degree = sum(degrees) / len(degrees) if degrees else 0
    max_degree = max(degrees) if degrees else 0
    top_hubs = sorted(adjacency.items(), key=lambda x: len(x[1]), reverse=True)[:10]

    print(f"[Phase 3] Graph adjacency: {len(edge_map)} unique edges, {len(adjacency)} nodes")
    print(f"  Avg degree: {avg_degree:.1f} | Max degree: {max_degree}")
    print(f"  Top hubs: {[(k, len(v)) for k, v in top_hubs[:5]]}")

    # Warn about extremely dense nodes
    dense_nodes = [(k, len(v)) for k, v in adjacency.items() if len(v) > 100]
    if dense_nodes:
        print(f"  WARNING: {len(dense_nodes)} nodes with degree > 100 (may cause noisy expansion)")

    return dict(adjacency)


# ---------------------------------------------------------------------------
# Entity Alias Index
# ---------------------------------------------------------------------------

@dataclass
class AliasIndex:
    """Bidirectional entity alias resolution."""
    surface_to_canonical: Dict[str, str]  # normalized surface form -> canonical_id
    canonical_to_aliases: Dict[str, List[str]]  # canonical_id -> all surface forms
    canonical_to_evidence: Dict[str, List[str]]  # canonical_id -> evidence_ids

    def expand_query(self, query_tokens: List[str], raw_query: str = "",
                     max_aliases_per_entity: int = 6) -> List[str]:
        """Expand query tokens with aliases. Checks unigrams, bigrams, and trigrams.

        Returns additional tokens to add to BM25 query.
        """
        expanded = []
        seen_canonicals: Set[str] = set()

        # Build n-grams from raw query for multi-word matching
        ngrams_to_check: List[str] = []

        # Unigrams (from tokens)
        for token in query_tokens:
            if token.lower() not in BROAD_IDENTIFIERS:
                ngrams_to_check.append(token.lower())

        # Bigrams and trigrams from raw query
        if raw_query:
            words = raw_query.lower().split()
            for n in (2, 3, 4):
                for i in range(len(words) - n + 1):
                    ngram = " ".join(words[i:i + n])
                    ngrams_to_check.append(ngram)

        for ngram in ngrams_to_check:
            canonical_id = self.surface_to_canonical.get(ngram)
            if canonical_id and canonical_id not in seen_canonicals:
                seen_canonicals.add(canonical_id)
                aliases = self.canonical_to_aliases.get(canonical_id, [])
                for alias in aliases[:max_aliases_per_entity]:
                    alias_tokens = tokenize(alias)
                    expanded.extend(alias_tokens)

        return expanded

    def resolve_entity_evidence(self, query_tokens: List[str]) -> Dict[str, List[str]]:
        """Find evidence_ids for entities detected in query."""
        results: Dict[str, List[str]] = {}
        for token in query_tokens:
            if token.lower() in BROAD_IDENTIFIERS:
                continue
            canonical_id = self.surface_to_canonical.get(token.lower())
            if canonical_id and canonical_id not in results:
                ev_ids = self.canonical_to_evidence.get(canonical_id, [])
                if ev_ids:
                    results[canonical_id] = ev_ids
        return results


def build_alias_index(bundle: Dict[str, Any]) -> AliasIndex:
    """Build alias index from entity_aliases and canonical_entity_map."""
    canonical_map = bundle.get("canonical_entity_map", {})
    entity_aliases_list = bundle.get("entity_aliases", [])
    evidence_units = bundle.get("evidence_units", [])

    surface_to_canonical: Dict[str, str] = {}
    canonical_to_aliases: Dict[str, List[str]] = {}

    # From canonical_entity_map.json
    for entity_id, info in canonical_map.items():
        canonical_name = norm_text(info.get("canonical_name", ""))
        aliases = info.get("aliases", [])
        surface_forms = info.get("surface_forms", [])
        all_forms = unique_keep_order([canonical_name] + aliases + surface_forms)

        canonical_to_aliases[entity_id] = all_forms
        for form in all_forms:
            key = form.lower().strip()
            if key and key not in BROAD_IDENTIFIERS and len(key) > 2:
                surface_to_canonical[key] = entity_id

    # Initialize canonical_to_evidence early (used by both alias loops below)
    canonical_to_evidence: Dict[str, List[str]] = defaultdict(list)

    # From entity_aliases.jsonl
    # Phase 2 writes one row per canonical entity with fields:
    #   entity_id, canonical_name, aliases (list), surface_forms (list), source_evidence_ids (list)
    for entry in entity_aliases_list:
        canonical_id = norm_text(entry.get("entity_id") or entry.get("canonical_id") or "")
        if not canonical_id:
            continue

        canonical_name = norm_text(entry.get("canonical_name", ""))
        aliases = entry.get("aliases", [])
        surface_forms = entry.get("surface_forms", [])
        source_ev_ids = entry.get("source_evidence_ids", [])

        # Collect all forms for this entity
        all_forms = unique_keep_order([canonical_name] + aliases + surface_forms)

        if canonical_id not in canonical_to_aliases:
            canonical_to_aliases[canonical_id] = []

        for form in all_forms:
            key = form.lower().strip()
            if key and key not in BROAD_IDENTIFIERS and len(key) > 2:
                surface_to_canonical[key] = canonical_id
                if form not in canonical_to_aliases[canonical_id]:
                    canonical_to_aliases[canonical_id].append(form)

        # Also map source_evidence_ids from entity_aliases (Phase 2 provides these)
        for ev_id in source_ev_ids:
            ev_id = norm_text(ev_id)
            if ev_id:
                canonical_to_evidence[canonical_id].append(ev_id)

    # Also build canonical_id -> evidence_ids from evidence_units concepts
    for ev in evidence_units:
        ev_id = norm_text(ev.get("evidence_id", ""))
        if not ev_id:
            continue
        for concept in ev.get("concepts", []):
            name = norm_text(concept.get("name", ""))
            if name:
                key = name.lower().strip()
                cid = surface_to_canonical.get(key)
                if cid:
                    canonical_to_evidence[cid].append(ev_id)

    # Deduplicate evidence lists
    canonical_to_evidence = {k: list(dict.fromkeys(v)) for k, v in canonical_to_evidence.items()}

    print(f"[Phase 3] Alias index: {len(surface_to_canonical)} surface forms, "
          f"{len(canonical_to_aliases)} canonical entities, "
          f"{len(canonical_to_evidence)} entities with evidence links")

    return AliasIndex(
        surface_to_canonical=surface_to_canonical,
        canonical_to_aliases=canonical_to_aliases,
        canonical_to_evidence=dict(canonical_to_evidence),
    )


# ---------------------------------------------------------------------------
# Protocol Identifier Index
# ---------------------------------------------------------------------------

@dataclass
class IdentifierIndex:
    """Maps specific protocol identifiers to evidence_ids."""
    identifier_to_evidence: Dict[str, List[str]]  # identifier -> evidence_ids
    identifier_type: Dict[str, str]  # identifier -> type (message, timer, field, etc.)

    def lookup(self, identifiers: List[Dict[str, str]]) -> List[Dict[str, Any]]:
        """Resolve detected identifiers to evidence_ids."""
        hits = []
        for ident in identifiers:
            name = ident.get("name", "").lower()
            ev_ids = self.identifier_to_evidence.get(name, [])
            if ev_ids:
                hits.append({
                    "identifier": ident["name"],
                    "identifier_type": ident.get("type", self.identifier_type.get(name, "unknown")),
                    "evidence_ids": ev_ids[:20],  # cap
                })
        return hits


def build_identifier_index(bundle: Dict[str, Any]) -> IdentifierIndex:
    """Build protocol identifier index from all node types + evidence metadata."""
    id_to_evidence: Dict[str, List[str]] = defaultdict(list)
    id_type: Dict[str, str] = {}

    # Helper to extract evidence_ids from a node
    def extract_evidence_from_node(node: dict) -> List[str]:
        ev_ids = []
        for key in ("source_evidence_ids", "evidence_ids", "source_ids"):
            for eid in node.get(key, []):
                eid = norm_text(eid)
                if eid:
                    ev_ids.append(eid)
        return ev_ids

    # Message nodes
    for node in bundle.get("message_nodes", []):
        name = norm_text(node.get("name") or node.get("message_name") or "")
        if name and name.lower() not in BROAD_IDENTIFIERS:
            key = name.lower()
            id_to_evidence[key].extend(extract_evidence_from_node(node))
            id_type[key] = "message"

    # Timer nodes
    for node in bundle.get("timer_nodes", []):
        name = norm_text(node.get("name") or node.get("timer_name") or "")
        if name and name.lower() not in BROAD_IDENTIFIERS:
            key = name.lower()
            id_to_evidence[key].extend(extract_evidence_from_node(node))
            id_type[key] = "timer"

    # Field nodes
    for node in bundle.get("field_nodes", []):
        name = norm_text(node.get("name") or node.get("field_name") or "")
        if name and name.lower() not in BROAD_IDENTIFIERS:
            key = name.lower()
            id_to_evidence[key].extend(extract_evidence_from_node(node))
            id_type[key] = "field"

    # State nodes
    for node in bundle.get("state_nodes", []):
        name = norm_text(node.get("name") or node.get("state_name") or "")
        if name and name.lower() not in BROAD_IDENTIFIERS:
            key = name.lower()
            id_to_evidence[key].extend(extract_evidence_from_node(node))
            id_type[key] = "state"

    # Response code nodes
    for node in bundle.get("response_code_nodes", []):
        name = norm_text(node.get("name") or node.get("code") or "")
        if name and name.lower() not in BROAD_IDENTIFIERS:
            key = name.lower()
            id_to_evidence[key].extend(extract_evidence_from_node(node))
            id_type[key] = "response_code"

    # Message pair nodes
    for node in bundle.get("message_pair_nodes", []):
        name = norm_text(node.get("name") or node.get("pair_name") or "")
        if name and name.lower() not in BROAD_IDENTIFIERS:
            key = name.lower()
            id_to_evidence[key].extend(extract_evidence_from_node(node))
            id_type[key] = "message_pair"

    # Property nodes (same structure as field nodes)
    for node in bundle.get("property_nodes", []):
        name = norm_text(node.get("name") or node.get("property_name") or "")
        if name and name.lower() not in BROAD_IDENTIFIERS:
            key = name.lower()
            id_to_evidence[key].extend(extract_evidence_from_node(node))
            id_type[key] = "property"

    # Requirement IDs from evidence_units
    for ev in bundle.get("evidence_units", []):
        ev_id = norm_text(ev.get("evidence_id", ""))
        if not ev_id:
            continue
        for req_id in ev.get("requirement_refs", []):
            req_norm = norm_text(req_id).lower()
            if req_norm:
                id_to_evidence[req_norm].append(ev_id)
                id_type[req_norm] = "requirement"

    # Table and figure identifiers from evidence metadata
    for ev in bundle.get("evidence_units", []):
        ev_id = norm_text(ev.get("evidence_id", ""))
        if not ev_id:
            continue
        modality = norm_text(ev.get("modality", "")).lower()
        caption = norm_text(ev.get("caption", ""))
        extra = ev.get("extra", {}) or {}
        evidence_type = norm_text(ev.get("evidence_type", "")).lower()

        # Extract table/figure numbers from caption
        search_text = f"{caption} {ev_id} {norm_text(extra.get('phase1_node_id', ''))}"

        if modality in ("table", "table_row") or evidence_type in ("table", "table_row"):
            for m in TABLE_REF_RE.finditer(search_text):
                key = f"table {m.group(1)}".lower()
                id_to_evidence[key].append(ev_id)
                id_type[key] = "table"
            # Also check extra fields for explicit table ID
            table_id = norm_text(extra.get("table_id") or extra.get("table_number") or "")
            if table_id:
                key = f"table {table_id}".lower()
                id_to_evidence[key].append(ev_id)
                id_type[key] = "table"

        if modality == "figure" or evidence_type in ("figure", "image_description"):
            for m in FIGURE_REF_RE.finditer(search_text):
                key = f"figure {m.group(1)}".lower()
                id_to_evidence[key].append(ev_id)
                id_type[key] = "figure"
            # Also check extra fields for explicit figure ID
            figure_id = norm_text(extra.get("figure_id") or extra.get("figure_number") or "")
            if figure_id:
                key = f"figure {figure_id}".lower()
                id_to_evidence[key].append(ev_id)
                id_type[key] = "figure"

    # Deduplicate evidence lists
    id_to_evidence = {k: list(dict.fromkeys(v)) for k, v in id_to_evidence.items()}

    print(f"[Phase 3] Identifier index: {len(id_to_evidence)} identifiers "
          f"({sum(1 for t in id_type.values() if t == 'message')} messages, "
          f"{sum(1 for t in id_type.values() if t == 'requirement')} requirements, "
          f"{sum(1 for t in id_type.values() if t == 'timer')} timers, "
          f"{sum(1 for t in id_type.values() if t == 'field')} fields, "
          f"{sum(1 for t in id_type.values() if t == 'table')} tables, "
          f"{sum(1 for t in id_type.values() if t == 'figure')} figures)")

    return IdentifierIndex(
        identifier_to_evidence=dict(id_to_evidence),
        identifier_type=id_type,
    )


# ---------------------------------------------------------------------------
# Scenario Index
# ---------------------------------------------------------------------------

@dataclass
class ScenarioIndex:
    """Per-evidence scenario tags for soft boosting."""
    evidence_to_scenarios: Dict[str, List[str]]  # evidence_id -> scenario tags

    def get_boost(self, evidence_id: str, query_scenario: Optional[str]) -> float:
        """Get scenario boost multiplier for an evidence unit."""
        if not query_scenario:
            return 1.0

        tags = self.evidence_to_scenarios.get(evidence_id, [])
        if not tags:
            return SCENARIO_BOOST["unknown"]

        tags_lower = [t.lower() for t in tags]
        query_lower = query_scenario.lower()

        if query_lower in tags_lower:
            return SCENARIO_BOOST["exact"]
        if "multi" in tags_lower:
            return SCENARIO_BOOST["multi"]
        if any(t in ("common", "shared", "general") for t in tags_lower):
            return SCENARIO_BOOST["common"]
        return SCENARIO_BOOST["mismatch"]


def build_scenario_index(bundle: Dict[str, Any]) -> ScenarioIndex:
    """Build scenario index from scenario_tags.jsonl."""
    evidence_to_scenarios: Dict[str, List[str]] = {}

    for entry in bundle.get("scenario_tags", []):
        ev_id = norm_text(entry.get("evidence_id", ""))
        tags = entry.get("scenario_tags", [])
        if ev_id and tags:
            tag_list = []
            for t in tags:
                if isinstance(t, dict):
                    tag_list.append(norm_text(t.get("tag", "")))
                elif isinstance(t, str):
                    tag_list.append(norm_text(t))
            evidence_to_scenarios[ev_id] = [t for t in tag_list if t]

    print(f"[Phase 3] Scenario index: {len(evidence_to_scenarios)} evidence units with scenario tags")
    return ScenarioIndex(evidence_to_scenarios=evidence_to_scenarios)


# ---------------------------------------------------------------------------
# Query Classifier
# ---------------------------------------------------------------------------

def classify_query(query: str, alias_index: AliasIndex, identifier_index: IdentifierIndex) -> QueryAnalysis:
    """Heuristic query classification — no LLM, pure regex + keywords."""
    analysis = QueryAnalysis(raw_query=query)
    query_lower = query.lower()
    tokens = tokenize(query)

    # Detect scenario
    for scenario, pattern in SCENARIO_PATTERNS.items():
        if pattern.search(query):
            analysis.detected_scenario = scenario
            break

    # Detect specific identifiers
    # Requirement IDs
    for m in REQ_ID_RE.finditer(query):
        analysis.detected_identifiers.append({"name": f"v2g20-{m.group(1)}", "type": "requirement"})

    # Table references
    for m in TABLE_REF_RE.finditer(query):
        analysis.detected_identifiers.append({"name": f"table {m.group(1)}", "type": "table"})

    # Figure references
    for m in FIGURE_REF_RE.finditer(query):
        analysis.detected_identifiers.append({"name": f"figure {m.group(1)}", "type": "figure"})

    # Message names
    for m in MESSAGE_NAME_RE.finditer(query):
        name = m.group(1)
        if name.lower() not in BROAD_IDENTIFIERS:
            analysis.detected_identifiers.append({"name": name.lower(), "type": "message"})

    # Check tokens against identifier index for other protocol identifiers
    for token in tokens:
        if token in BROAD_IDENTIFIERS:
            continue
        if token in identifier_index.identifier_to_evidence:
            if not any(i["name"] == token for i in analysis.detected_identifiers):
                analysis.detected_identifiers.append({
                    "name": token,
                    "type": identifier_index.identifier_type.get(token, "unknown"),
                })

    # Determine query type
    if analysis.detected_identifiers:
        analysis.query_type = "identifier_lookup"
        analysis.graph_hops = 1  # Get context for the identifier
    elif any(kw in query_lower for kw in ("what section", "where is", "which clause", "which section")):
        analysis.query_type = "structural"
        analysis.graph_hops = 2
    elif any(kw in query_lower for kw in ("before", "after", "sequence", "flow", "next step", "previous")):
        analysis.query_type = "sequence"
        analysis.graph_hops = 2
    else:
        analysis.query_type = "semantic"
        analysis.graph_hops = 1

    # Expand query terms through aliases (unigrams + bigrams + trigrams)
    alias_expansion = alias_index.expand_query(tokens, raw_query=query)
    analysis.expanded_query_terms = alias_expansion

    return analysis


# ---------------------------------------------------------------------------
# RRF Fusion
# ---------------------------------------------------------------------------

def rrf_fuse(result_lists: Sequence[Sequence[Dict[str, Any]]], rrf_k: int = 60) -> Dict[str, float]:
    """Reciprocal Rank Fusion across multiple ranked lists. Returns retrieval_id -> score."""
    fused: Dict[str, float] = defaultdict(float)
    for results in result_lists:
        for rank, item in enumerate(results, start=1):
            rid = item.get("retrieval_id", item.get("evidence_id", ""))
            fused[rid] += 1.0 / (rrf_k + rank)
    return dict(fused)


def dedup_by_evidence_id(
    scores: Dict[str, float],
    retrieval_id_to_evidence: Dict[str, str],
    retrieval_id_to_view: Dict[str, str],
) -> Dict[str, float]:
    """Collapse retrieval_id scores to evidence_id scores.

    Uses max score + small bonus for multi-view matches.
    """
    ev_scores: Dict[str, float] = {}
    ev_view_count: Dict[str, int] = defaultdict(int)

    for rid, score in scores.items():
        ev_id = retrieval_id_to_evidence.get(rid, rid)
        ev_view_count[ev_id] += 1
        if ev_id not in ev_scores or score > ev_scores[ev_id]:
            ev_scores[ev_id] = score

    # Apply multi-view bonus
    for ev_id in ev_scores:
        if ev_view_count[ev_id] > 1:
            ev_scores[ev_id] *= (1.0 + MULTI_VIEW_BONUS)

    return ev_scores


# ---------------------------------------------------------------------------
# Graph Expansion
# ---------------------------------------------------------------------------

def graph_expand(
    seed_scores: Dict[str, float],
    adjacency: Dict[str, List[Dict[str, Any]]],
    hops: int = 1,
    max_neighbors_per_seed: int = 6,
    min_confidence: float = 0.55,
    prefer_edge_types: Optional[List[str]] = None,
    evidence_ids: Optional[Set[str]] = None,
) -> Dict[str, float]:
    """Expand from seeds through graph edges with confidence-weighted decay.

    Returns only NEW nodes (not in seeds) with their expansion scores.
    If evidence_ids is provided, non-evidence nodes are traversed but not returned
    (they can still propagate score to evidence neighbors).
    """
    expanded: Dict[str, float] = {}
    frontier = dict(seed_scores)

    for hop in range(1, hops + 1):
        next_frontier: Dict[str, float] = {}

        for node, node_score in frontier.items():
            neighbors = adjacency.get(node, [])

            # Filter by confidence
            valid_neighbors = [n for n in neighbors if n["confidence"] >= min_confidence]

            # Sort: prefer specified edge types, then by confidence
            if prefer_edge_types:
                valid_neighbors.sort(key=lambda n: (
                    0 if n["edge_type"] in prefer_edge_types else 1,
                    -n["confidence"],
                ))
            else:
                valid_neighbors.sort(key=lambda n: -n["confidence"])

            # Cap neighbors per seed
            for neighbor in valid_neighbors[:max_neighbors_per_seed]:
                dst = neighbor["dst"]
                if dst in seed_scores:
                    continue  # Don't expand back into seeds

                propagated = node_score * neighbor["confidence"] * neighbor["decay"]
                if dst in next_frontier:
                    next_frontier[dst] = max(next_frontier[dst], propagated)
                else:
                    next_frontier[dst] = propagated

        # Merge into expanded — only keep evidence nodes in final output
        for node, score in next_frontier.items():
            if node not in seed_scores:
                if evidence_ids is None or node in evidence_ids:
                    expanded[node] = max(expanded.get(node, 0.0), score)

        # But allow non-evidence nodes to continue propagating in next hop
        frontier = next_frontier

    return expanded


# ---------------------------------------------------------------------------
# Evidence Store
# ---------------------------------------------------------------------------

def build_evidence_store(bundle: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Build evidence_id -> full evidence metadata for context assembly."""
    store: Dict[str, Dict[str, Any]] = {}
    for ev in bundle.get("evidence_units", []):
        ev_id = norm_text(ev.get("evidence_id", ""))
        if ev_id:
            store[ev_id] = ev
    return store


# ---------------------------------------------------------------------------
# BUILD INDEX
# ---------------------------------------------------------------------------

def build_index(args: argparse.Namespace) -> None:
    """Build all Phase 3 indices from Phase 2 outputs."""
    start = time.time()

    phase2_root = Path(args.phase2_root).resolve()
    index_root = Path(args.index_root).resolve()
    index_root.mkdir(parents=True, exist_ok=True)

    # Load everything
    bundle = load_phase2_bundle(phase2_root)

    # 1. Parse retrieval units
    raw_units = bundle["retrieval_units"]
    if not raw_units:
        print("[Phase 3] WARNING: No retrieval_units found. Falling back to evidence_units.")
        # Fallback: create basic retrieval units from evidence
        raw_units = []
        for ev in bundle["evidence_units"]:
            ev_id = norm_text(ev.get("evidence_id", ""))
            raw_text = ev.get("raw_text", "") or ev.get("clean_text", "")
            if ev_id and raw_text:
                raw_units.append({
                    "retrieval_id": f"ret:{ev_id}:raw",
                    "evidence_id": ev_id,
                    "view_type": "raw",
                    "embedding_text": raw_text,
                    "bm25_text": raw_text,
                    "metadata": {
                        "evidence_id": ev_id,
                        "section_id": ev.get("section_id"),
                        "page_indices": ev.get("page_indices", []),
                    },
                })

    units = [
        RetrievalUnit(
            retrieval_id=norm_text(u.get("retrieval_id", "")),
            evidence_id=norm_text(u.get("evidence_id", "")),
            view_type=norm_text(u.get("view_type", "raw")),
            embedding_text=norm_text(u.get("embedding_text", "")),
            bm25_text=norm_text(u.get("bm25_text", "")),
            metadata=u.get("metadata", {}),
        )
        for u in raw_units
        if norm_text(u.get("retrieval_id")) and norm_text(u.get("embedding_text"))
    ]
    print(f"[Phase 3] Parsed {len(units)} retrieval units "
          f"(views: {dict(Counter(u.view_type for u in units))})")

    # 2. Build BM25 index
    print("[Phase 3] Building BM25 index...")
    bm25 = BM25Index.build(units)
    write_gzip_json(index_root / "bm25_index.json.gz", bm25.to_dict())
    print(f"[Phase 3] BM25 index: {len(bm25.retrieval_ids)} entries, "
          f"{len(bm25.doc_freqs)} unique terms")

    # 3. Build dense index
    dense_enabled = not args.skip_dense
    if dense_enabled:
        print(f"[Phase 3] Building dense index with {args.embedding_model}...")
        encoder = EmbeddingEncoder(
            model_name=args.embedding_model,
            device=args.device,
            normalize=not args.no_normalize,
        )
        texts = [u.embedding_text for u in units]
        embeddings = encoder.encode(texts, batch_size=args.embedding_batch_size)
        dense = DenseIndex(index_root=index_root, collection_name=DEFAULT_COLLECTION_NAME)
        dense.add_units(units, embeddings, batch_size=args.chroma_batch_size, reset=True)
        print(f"[Phase 3] Dense index: {len(units)} vectors ({embeddings.shape[1]} dims)")

    # 4. Build graph adjacency
    print("[Phase 3] Building graph adjacency...")
    adjacency = build_graph_adjacency(bundle)
    write_gzip_json(index_root / "graph_adjacency.json.gz", adjacency)

    # 5. Build alias index
    print("[Phase 3] Building alias index...")
    alias_idx = build_alias_index(bundle)
    write_json(index_root / "alias_index.json", {
        "surface_to_canonical": alias_idx.surface_to_canonical,
        "canonical_to_aliases": alias_idx.canonical_to_aliases,
        "canonical_to_evidence": alias_idx.canonical_to_evidence,
    })

    # 6. Build identifier index
    print("[Phase 3] Building identifier index...")
    ident_idx = build_identifier_index(bundle)
    write_json(index_root / "identifier_index.json", {
        "identifier_to_evidence": ident_idx.identifier_to_evidence,
        "identifier_type": ident_idx.identifier_type,
    })

    # 7. Build scenario index
    print("[Phase 3] Building scenario index...")
    scenario_idx = build_scenario_index(bundle)
    write_json(index_root / "scenario_index.json", scenario_idx.evidence_to_scenarios)

    # 8. Save evidence store (for context assembly)
    print("[Phase 3] Saving evidence store...")
    evidence_store = build_evidence_store(bundle)
    write_jsonl(index_root / "evidence_store.jsonl",
                (v for v in evidence_store.values()))

    # 9. Save retrieval_id -> evidence_id and retrieval_id -> view_type mappings
    ret_to_ev = {u.retrieval_id: u.evidence_id for u in units}
    ret_to_view = {u.retrieval_id: u.view_type for u in units}
    write_json(index_root / "retrieval_id_to_evidence.json", ret_to_ev)
    write_json(index_root / "retrieval_id_to_view.json", ret_to_view)

    # 10. Save manifest
    manifest = {
        "phase": 3,
        "version": "v2_full_hybrid",
        "phase2_root": str(phase2_root),
        "index_root": str(index_root),
        "embedding_model": args.embedding_model,
        "device": args.device,
        "dense_enabled": dense_enabled,
        "collection_name": DEFAULT_COLLECTION_NAME,
        "retrieval_unit_count": len(units),
        "view_type_counts": dict(Counter(u.view_type for u in units)),
        "evidence_count": len(bundle["evidence_units"]),
        "graph_node_count": len(adjacency),
        "graph_edge_count": sum(len(v) for v in adjacency.values()),
        "graph_avg_degree": round(sum(len(v) for v in adjacency.values()) / max(len(adjacency), 1), 2),
        "graph_max_degree": max((len(v) for v in adjacency.values()), default=0),
        "graph_dense_nodes_gt100": sum(1 for v in adjacency.values() if len(v) > 100),
        "alias_surface_count": len(alias_idx.surface_to_canonical),
        "alias_canonical_count": len(alias_idx.canonical_to_aliases),
        "identifier_count": len(ident_idx.identifier_to_evidence),
        "scenario_tagged_count": len(scenario_idx.evidence_to_scenarios),
        "phase2_files_consumed": [
            "evidence_units.jsonl", "concept_nodes.jsonl", "semantic_edges.jsonl",
            "retrieval_units.jsonl", "paragraph_flow_edges.jsonl", "evidence_links.jsonl",
            "protocol_fact_edges.jsonl", "phase2_unified_edges.jsonl", "phase2_unified_nodes.jsonl",
            "entity_aliases.jsonl", "canonical_entity_map.json", "scenario_tags.jsonl",
            "message_nodes.jsonl", "timer_nodes.jsonl", "field_nodes.jsonl",
            "state_nodes.jsonl", "response_code_nodes.jsonl", "message_pair_nodes.jsonl",
            "property_nodes.jsonl", "manifest.json",
        ],
        "build_seconds": round(time.time() - start, 3),
        "built_at_epoch": time.time(),
    }
    write_json(index_root / "phase3_manifest.json", manifest)

    print(f"\n[Phase 3] Build complete in {manifest['build_seconds']:.1f}s")
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


# ---------------------------------------------------------------------------
# SEARCH PIPELINE
# ---------------------------------------------------------------------------

def search_index(args: argparse.Namespace) -> None:
    """Full hybrid retrieval pipeline."""
    start = time.time()
    index_root = Path(args.index_root).resolve()
    query = args.query

    # Load manifest
    manifest = read_json(index_root / "phase3_manifest.json")

    # Load indices
    print(f"[Phase 3] Loading indices from {index_root}...")
    bm25 = BM25Index.from_dict(read_gzip_json(index_root / "bm25_index.json.gz"))
    adjacency = read_gzip_json(index_root / "graph_adjacency.json.gz")

    alias_data = read_json(index_root / "alias_index.json")
    alias_idx = AliasIndex(
        surface_to_canonical=alias_data["surface_to_canonical"],
        canonical_to_aliases=alias_data["canonical_to_aliases"],
        canonical_to_evidence=alias_data["canonical_to_evidence"],
    )

    ident_data = read_json(index_root / "identifier_index.json")
    ident_idx = IdentifierIndex(
        identifier_to_evidence=ident_data["identifier_to_evidence"],
        identifier_type=ident_data["identifier_type"],
    )

    scenario_data = read_json(index_root / "scenario_index.json")
    scenario_idx = ScenarioIndex(evidence_to_scenarios=scenario_data)

    ret_to_ev = read_json(index_root / "retrieval_id_to_evidence.json")
    ret_to_view = read_json(index_root / "retrieval_id_to_view.json") if (index_root / "retrieval_id_to_view.json").exists() else {}

    # Load evidence store
    evidence_store: Dict[str, dict] = {}
    for row in read_jsonl(index_root / "evidence_store.jsonl"):
        ev_id = norm_text(row.get("evidence_id", ""))
        if ev_id:
            evidence_store[ev_id] = row
    all_evidence_ids: Set[str] = set(evidence_store.keys())

    # ===== STEP 1: Query Classification =====
    print(f"\n[Phase 3] Query: {query}")
    analysis = classify_query(query, alias_idx, ident_idx)
    print(f"  Type: {analysis.query_type} | Scenario: {analysis.detected_scenario} | "
          f"Identifiers: {len(analysis.detected_identifiers)} | Hops: {analysis.graph_hops}")

    # ===== STEP 2: Alias Expansion =====
    base_tokens = tokenize(query)
    expanded_tokens = base_tokens + analysis.expanded_query_terms
    print(f"  Tokens: {len(base_tokens)} base + {len(analysis.expanded_query_terms)} expanded")

    # ===== STEP 3: Exact Identifier Lookup =====
    identifier_hits: List[Dict[str, Any]] = []
    identifier_evidence_ids: Set[str] = set()
    if analysis.detected_identifiers:
        identifier_hits = ident_idx.lookup(analysis.detected_identifiers)
        for hit in identifier_hits:
            identifier_evidence_ids.update(hit["evidence_ids"])
        print(f"  Identifier hits: {len(identifier_hits)} identifiers -> "
              f"{len(identifier_evidence_ids)} evidence units")

    # ===== STEP 4: Dense Retrieval =====
    dense_hits: List[Dict[str, Any]] = []
    if manifest.get("dense_enabled", False) and not args.skip_dense:
        encoder = EmbeddingEncoder(
            model_name=manifest.get("embedding_model", DEFAULT_EMBEDDING_MODEL),
            device=args.device,
        )
        qvec = encoder.encode_query(query)
        dense = DenseIndex(index_root=index_root, collection_name=manifest.get("collection_name", DEFAULT_COLLECTION_NAME))
        dense_hits = dense.search(qvec, top_k=args.dense_k)

    # ===== STEP 5: BM25 Retrieval (with expanded tokens) =====
    bm25_hits = bm25.search(expanded_tokens, top_k=args.bm25_k)

    # ===== STEP 6: RRF Fusion =====
    fused_raw = rrf_fuse([dense_hits, bm25_hits], rrf_k=args.rrf_k)

    # Deduplicate by evidence_id (multi-view collapse)
    evidence_scores = dedup_by_evidence_id(fused_raw, ret_to_ev, ret_to_view)

    # ===== STEP 7: Inject Identifier Hits =====
    # Identifier hits get injected with a high score
    if identifier_evidence_ids:
        max_fused = max(evidence_scores.values()) if evidence_scores else 1.0
        for ev_id in identifier_evidence_ids:
            # Only boost, don't demote existing high scores
            current = evidence_scores.get(ev_id, 0.0)
            evidence_scores[ev_id] = max(current, max_fused * 1.5)

    # ===== STEP 8: Scenario Soft Boost =====
    if analysis.detected_scenario:
        for ev_id in list(evidence_scores.keys()):
            boost = scenario_idx.get_boost(ev_id, analysis.detected_scenario)
            evidence_scores[ev_id] *= boost

    # ===== STEP 9: Small Pre-Rerank Graph Expansion =====
    # Take top seeds for small expansion
    sorted_pre = sorted(evidence_scores.items(), key=lambda x: x[1], reverse=True)
    seed_scores = {ev_id: score for ev_id, score in sorted_pre[:args.graph_seed_k]}

    # Determine preferred edge types based on query type
    prefer_edges = None
    if analysis.query_type == "sequence":
        prefer_edges = ["flow"]
    elif analysis.query_type == "structural":
        prefer_edges = ["structural", "flow"]

    pre_expansion = graph_expand(
        seed_scores=seed_scores,
        adjacency=adjacency,
        hops=1,  # Always 1 hop pre-rerank
        max_neighbors_per_seed=args.pre_expand_neighbors,
        min_confidence=args.min_edge_confidence,
        prefer_edge_types=prefer_edges,
        evidence_ids=all_evidence_ids,
    )

    # Merge pre-expansion into evidence_scores (with lower weight)
    for ev_id, exp_score in pre_expansion.items():
        current = evidence_scores.get(ev_id, 0.0)
        evidence_scores[ev_id] = max(current, exp_score * 0.6)

    # ===== STEP 10: Rerank =====
    # Sort and take top-N for reranking
    sorted_for_rerank = sorted(evidence_scores.items(), key=lambda x: x[1], reverse=True)
    rerank_candidates = sorted_for_rerank[:args.rerank_top_n]

    rerank_scores: Dict[str, float] = {}
    if args.use_reranker and rerank_candidates:
        reranker = CrossEncoderReranker(
            model_name=args.reranker_model,
            device=args.reranker_device or args.device,
        )
        # Build reranker texts from evidence store
        rerank_texts = []
        rerank_ev_ids = []
        for ev_id, _ in rerank_candidates:
            ev = evidence_store.get(ev_id, {})
            text_parts = []
            if ev.get("section_title"):
                text_parts.append(f"Section: {ev['section_title']}")
            if ev.get("proxy_description"):
                text_parts.append(ev["proxy_description"])
            elif ev.get("raw_text"):
                text_parts.append(truncate(ev["raw_text"], 2000))
            if ev.get("classification"):
                text_parts.append(f"[{ev['classification']}]")
            rerank_texts.append(" | ".join(text_parts) if text_parts else ev_id)
            rerank_ev_ids.append(ev_id)

        raw_scores = reranker.score_pairs(query, rerank_texts, batch_size=args.rerank_batch_size)
        for ev_id, score in zip(rerank_ev_ids, raw_scores):
            rerank_scores[ev_id] = score

        # Normalize rerank scores
        rerank_norm = minmax_normalize(rerank_scores)
    else:
        rerank_norm = {}

    # ===== STEP 11: Post-Rerank Context Expansion =====
    # Take top reranked results as seeds for context expansion
    if rerank_norm:
        final_seeds = dict(sorted(rerank_norm.items(), key=lambda x: x[1], reverse=True)[:args.graph_seed_k])
    else:
        final_seeds = {ev_id: score for ev_id, score in sorted_for_rerank[:args.graph_seed_k]}

    post_expansion = graph_expand(
        seed_scores=final_seeds,
        adjacency=adjacency,
        hops=analysis.graph_hops,
        max_neighbors_per_seed=args.post_expand_neighbors,
        min_confidence=args.min_edge_confidence,
        prefer_edge_types=prefer_edges,
        evidence_ids=all_evidence_ids,
    )

    # ===== STEP 12: Final Score Computation =====
    # Auto-adjust weights if reranker is disabled
    fused_weight = args.fused_weight
    reranker_weight = args.reranker_weight
    graph_weight = args.graph_weight
    if not args.use_reranker or not rerank_norm:
        # Redistribute reranker weight to fused and graph
        fused_weight = 0.70
        reranker_weight = 0.0
        graph_weight = 0.30

    fused_norm = minmax_normalize(evidence_scores)
    expanded_norm = minmax_normalize(post_expansion)

    combined: Dict[str, float] = {}
    score_breakdown: Dict[str, Dict[str, Any]] = {}
    universe = set(fused_norm) | set(rerank_norm) | set(expanded_norm)

    for ev_id in universe:
        fused_comp = fused_weight * fused_norm.get(ev_id, 0.0)
        rerank_comp = reranker_weight * rerank_norm.get(ev_id, 0.0)
        graph_comp = graph_weight * expanded_norm.get(ev_id, 0.0)
        total = fused_comp + rerank_comp + graph_comp

        # Extra boost for identifier hits
        if ev_id in identifier_evidence_ids:
            total = max(total, 0.95)  # Ensure identifier hits stay near top

        combined[ev_id] = total
        score_breakdown[ev_id] = {
            "fused": round(fused_comp, 4),
            "reranker": round(rerank_comp, 4),
            "graph": round(graph_comp, 4),
            "total": round(total, 4),
            "is_identifier_hit": ev_id in identifier_evidence_ids,
            "scenario_boost": scenario_idx.get_boost(ev_id, analysis.detected_scenario),
        }

    # Final ranking
    final_ranked = sorted(combined.items(), key=lambda x: x[1], reverse=True)[:args.top_k]

    # ===== STEP 13: Render Results =====
    results = []
    for rank, (ev_id, score) in enumerate(final_ranked, start=1):
        ev = evidence_store.get(ev_id, {})
        results.append({
            "rank": rank,
            "evidence_id": ev_id,
            "score": round(score, 6),
            "evidence_type": ev.get("evidence_type", "unknown"),
            "modality": ev.get("modality", "unknown"),
            "section_title": ev.get("section_title", ""),
            "classification": ev.get("classification", ""),
            "snippet": truncate(
                ev.get("proxy_description") or ev.get("raw_text") or "", args.max_snippet_chars),
            "page_indices": ev.get("page_indices", []),
            "requirement_refs": ev.get("requirement_refs", []),
            "score_breakdown": score_breakdown.get(ev_id, {}),
        })

    elapsed = time.time() - start

    # ===== OUTPUT =====
    output = {
        "query": query,
        "query_analysis": analysis.to_json(),
        "pipeline_config": {
            "dense_k": args.dense_k,
            "bm25_k": args.bm25_k,
            "rrf_k": args.rrf_k,
            "reranker_enabled": args.use_reranker,
            "reranker_model": args.reranker_model if args.use_reranker else None,
            "graph_hops": analysis.graph_hops,
            "fused_weight": args.fused_weight,
            "reranker_weight": args.reranker_weight,
            "graph_weight": args.graph_weight,
        },
        "stats": {
            "dense_hits": len(dense_hits),
            "bm25_hits": len(bm25_hits),
            "identifier_hits": len(identifier_evidence_ids),
            "pre_expansion_nodes": len(pre_expansion),
            "post_expansion_nodes": len(post_expansion),
            "total_candidates": len(universe),
            "elapsed_seconds": round(elapsed, 3),
        },
        "results": results,
    }

    # Debug logging
    if args.debug_dir:
        debug_dir = Path(args.debug_dir) / f"query_{query_hash(query)}"
        debug_dir.mkdir(parents=True, exist_ok=True)
        write_json(debug_dir / "query_analysis.json", analysis.to_json())
        write_jsonl(debug_dir / "dense_candidates.jsonl", dense_hits)
        write_jsonl(debug_dir / "bm25_candidates.jsonl", bm25_hits)
        write_jsonl(debug_dir / "identifier_hits.jsonl", identifier_hits)
        write_json(debug_dir / "pre_expansion.json", {k: round(v, 4) for k, v in pre_expansion.items()})
        write_json(debug_dir / "post_expansion.json", {k: round(v, 4) for k, v in post_expansion.items()})
        write_json(debug_dir / "final_context.json", output)
        print(f"\n[Phase 3] Debug logs saved to: {debug_dir}")

    # Print or return JSON
    if args.json:
        print(json.dumps(output, ensure_ascii=False, indent=2))
    else:
        print(f"\n{'='*70}")
        print(f"Query: {query}")
        print(f"Type: {analysis.query_type} | Scenario: {analysis.detected_scenario}")
        print(f"Identifiers: {[i['name'] for i in analysis.detected_identifiers]}")
        print(f"Stats: {output['stats']}")
        print(f"{'='*70}\n")

        for item in results:
            print(f"[{item['rank']}] {item['evidence_id']}")
            print(f"     Type: {item['evidence_type']} | Modality: {item['modality']}")
            print(f"     Section: {item['section_title']}")
            print(f"     Score: {item['score']:.4f} "
                  f"(fused={item['score_breakdown'].get('fused', 0):.3f}, "
                  f"rerank={item['score_breakdown'].get('reranker', 0):.3f}, "
                  f"graph={item['score_breakdown'].get('graph', 0):.3f})")
            if item['score_breakdown'].get('is_identifier_hit'):
                print(f"     ** IDENTIFIER HIT **")
            print(f"     {item['snippet'][:200]}")
            print()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Phase 3 v2: Hybrid Multimodal Graph RAG Retrieval (consumes all Phase 2 outputs)")
    sub = parser.add_subparsers(dest="command", required=True)

    # BUILD command
    p_build = sub.add_parser("build", help="Build Phase 3 indices from Phase 2 outputs")
    p_build.add_argument("--phase2-root", required=True,
                         help="Directory containing all Phase 2 output files")
    p_build.add_argument("--index-root", required=True,
                         help="Output directory for Phase 3 indices")
    p_build.add_argument("--embedding-model", default=DEFAULT_EMBEDDING_MODEL,
                         help="SentenceTransformer model for dense embeddings")
    p_build.add_argument("--device", default="cpu", help="Device (cpu/cuda)")
    p_build.add_argument("--embedding-batch-size", type=int, default=64)
    p_build.add_argument("--chroma-batch-size", type=int, default=256)
    p_build.add_argument("--skip-dense", action="store_true",
                         help="Skip dense index (BM25 + graph only)")
    p_build.add_argument("--no-normalize", action="store_true",
                         help="Disable embedding normalization")
    p_build.set_defaults(func=build_index)

    # SEARCH command
    p_search = sub.add_parser("search", help="Search Phase 3 index")
    p_search.add_argument("--index-root", required=True, help="Phase 3 index directory")
    p_search.add_argument("--query", required=True, help="Search query")
    p_search.add_argument("--device", default="cpu", help="Device for models")

    # Retrieval knobs
    p_search.add_argument("--dense-k", type=int, default=40, help="Dense retrieval depth")
    p_search.add_argument("--bm25-k", type=int, default=40, help="BM25 retrieval depth")
    p_search.add_argument("--rrf-k", type=int, default=60, help="RRF constant")
    p_search.add_argument("--skip-dense", action="store_true")

    # Reranker knobs
    p_search.add_argument("--use-reranker", action="store_true", help="Enable cross-encoder reranking")
    p_search.add_argument("--reranker-model", default=DEFAULT_RERANKER_MODEL)
    p_search.add_argument("--reranker-device", default=None)
    p_search.add_argument("--rerank-top-n", type=int, default=30,
                          help="How many candidates to rerank")
    p_search.add_argument("--rerank-batch-size", type=int, default=16)

    # Graph expansion knobs
    p_search.add_argument("--graph-seed-k", type=int, default=5,
                          help="Number of top docs to seed graph expansion")
    p_search.add_argument("--pre-expand-neighbors", type=int, default=5,
                          help="Max neighbors per seed in pre-rerank expansion")
    p_search.add_argument("--post-expand-neighbors", type=int, default=8,
                          help="Max neighbors per seed in post-rerank expansion")
    p_search.add_argument("--min-edge-confidence", type=float, default=0.55,
                          help="Minimum edge confidence for graph expansion")

    # Score weights
    p_search.add_argument("--fused-weight", type=float, default=0.20)
    p_search.add_argument("--reranker-weight", type=float, default=0.60)
    p_search.add_argument("--graph-weight", type=float, default=0.20)

    # Output
    p_search.add_argument("--top-k", type=int, default=15, help="Final results to return")
    p_search.add_argument("--max-snippet-chars", type=int, default=500)
    p_search.add_argument("--json", action="store_true", help="Output JSON")
    p_search.add_argument("--debug-dir", default=None,
                          help="Directory for per-query debug logs")
    p_search.set_defaults(func=search_index)

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()