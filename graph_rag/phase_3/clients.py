#!/usr/bin/env python3
"""Phase 3 - shared HTTP clients for the served embedding + reranker models.

Both are served on their OWN OpenAI-compatible / TEI endpoints (config
`retrieval_models.*`), separate from the 72B reasoner. Kept dependency-light:
only `requests`. Imported by the index build (3.1) and the online retrieve path
(3.5/3.6).

Qwen3-Embedding is asymmetric: queries get an instruction prefix, documents do
not. We follow the model card convention:
    query doc text  -> "Instruct: {task}\nQuery: {text}"
    corpus doc text -> embedded as-is
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional

import requests

DEFAULT_TASK = ("Given a question about the ISO 15118-20 vehicle-to-grid "
                "communication protocol, retrieve the spec passages, requirements, "
                "tables, and figures that answer it.")


@dataclass
class EmbeddingClient:
    api_base: str
    model: str
    timeout: int = 120
    batch_size: int = 64
    api_key: str = "EMPTY"

    def _post(self, inputs: list[str]) -> list[list[float]]:
        url = f"{self.api_base.rstrip('/')}/embeddings"
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        resp = requests.post(url, headers=headers,
                             json={"model": self.model, "input": inputs}, timeout=self.timeout)
        resp.raise_for_status()
        data = sorted(resp.json()["data"], key=lambda d: d["index"])
        return [d["embedding"] for d in data]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), self.batch_size):
            out.extend(self._post(texts[i:i + self.batch_size]))
        return out

    def embed_query(self, text: str, task: str = DEFAULT_TASK) -> list[float]:
        return self._post([f"Instruct: {task}\nQuery: {text}"])[0]

    def dim(self) -> int:
        return len(self._post(["dimension probe"])[0])


@dataclass
class RerankerClient:
    """TEI-style reranker: POST {api_base}/rerank {query, texts:[...]} -> scores.

    Qwen3-Reranker is instruction-aware; TEI passes the instruction via the query
    when the model expects it, so we fold the instruction into the query string.
    """
    api_base: str
    model: Optional[str] = None
    timeout: int = 120
    instruction: str = ("Rank by normative/protocol relevance to the query for "
                        "ISO 15118-20; prefer the governing requirement over "
                        "lexically similar neighbours.")

    def rerank(self, query: str, texts: list[str]) -> list[float]:
        """Return a relevance score per input text (same order as `texts`)."""
        if not texts:
            return []
        url = f"{self.api_base.rstrip('/')}/rerank"
        payload = {"query": f"{self.instruction}\n\n{query}", "texts": texts,
                   "raw_scores": True}
        resp = requests.post(url, json=payload, timeout=self.timeout)
        resp.raise_for_status()
        # TEI returns [{"index": i, "score": s}, ...] unsorted.
        scored = resp.json()
        out = [0.0] * len(texts)
        for row in scored:
            out[row["index"]] = float(row["score"])
        return out


def embedding_from_cfg(rm: dict) -> EmbeddingClient:
    return EmbeddingClient(
        api_base=rm.get("embedding_api_base", "http://localhost:8001/v1"),
        model=rm.get("embedding_model", "Qwen/Qwen3-Embedding-8B"),
        batch_size=int(rm.get("embedding_batch_size", 64)),
        api_key=os.environ.get("OPENAI_API_KEY", "EMPTY"),
    )


def reranker_from_cfg(rm: dict) -> RerankerClient:
    return RerankerClient(
        api_base=rm.get("reranker_api_base", "http://localhost:8002"),
        model=rm.get("reranker_model"),
    )
