#!/usr/bin/env python3
"""Phase 3 - retrieval model layer (LOCAL-FIRST).

Embedder and reranker, each with a `local` backend and an optional `server`
backend.

Local backends:
- Load models in-process using sentence-transformers.
- Require no endpoint, Docker, or TEI.
- Are the research default.

Server backends:
- Reuse the HTTP clients from phase_3.clients.
- Used only when config sets:
    retrieval.embedding_backend: server
    retrieval.reranker_backend: server

Heavy imports such as torch and sentence_transformers are lazy so CPU-only
stages do not pay model-loading cost.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Protocol


# --------------------------------------------------------------------------
# Interfaces
# --------------------------------------------------------------------------

class Embedder(Protocol):
    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...
    def dim(self) -> int: ...


class Reranker(Protocol):
    def rerank(self, query: str, texts: list[str]) -> list[float]: ...


# --------------------------------------------------------------------------
# Local backends: sentence-transformers, in-process
# --------------------------------------------------------------------------

@dataclass
class LocalEmbedder:
    model_name: str
    device: str = "cuda"

    # Safe default for Qwen/Qwen3-Embedding-4B on L40S.
    # Increase later only after the index build succeeds.
    batch_size: int = 1

    # Qwen3-Embedding is asymmetric: query embeddings should use query prompt.
    query_prompt_name: Optional[str] = "query"

    # Reduces activation memory. 512 is safer for L40S.
    max_seq_length: int = 512

    def __post_init__(self) -> None:
        from sentence_transformers import SentenceTransformer  # lazy import

        load_kwargs = {
            "device": self.device,
            "trust_remote_code": True,
        }

        # Use fp16 on CUDA to reduce memory. Do not force fp16 on CPU.
        if self.device.startswith("cuda"):
            import torch  # lazy import
            load_kwargs["model_kwargs"] = {"torch_dtype": torch.float16}

        self._m = SentenceTransformer(
            self.model_name,
            **load_kwargs,
        )

        # Limit token length to reduce GPU activation memory.
        if self.max_seq_length:
            self._m.max_seq_length = int(self.max_seq_length)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        vecs = self._m.encode(
            texts,
            batch_size=self.batch_size,
            normalize_embeddings=True,
            show_progress_bar=True,
            convert_to_numpy=True,
        )
        return [v.tolist() for v in vecs]

    def embed_query(self, text: str) -> list[float]:
        kw = {"prompt_name": self.query_prompt_name} if self.query_prompt_name else {}

        vec = self._m.encode(
            [text],
            batch_size=1,
            normalize_embeddings=True,
            show_progress_bar=False,
            convert_to_numpy=True,
            **kw,
        )[0]
        return vec.tolist()

    def dim(self) -> int:
        # sentence-transformers renamed this method in newer versions.
        if hasattr(self._m, "get_embedding_dimension"):
            return int(self._m.get_embedding_dimension())
        return int(self._m.get_sentence_embedding_dimension())


@dataclass
class LocalReranker:
    model_name: str
    device: str = "cuda"
    batch_size: int = 8

    def __post_init__(self) -> None:
        from sentence_transformers import CrossEncoder  # lazy import

        load_kwargs = {
            "device": self.device,
            "trust_remote_code": True,
        }

        if self.device.startswith("cuda"):
            import torch  # lazy import
            load_kwargs["model_kwargs"] = {"torch_dtype": torch.float16}

        self._ce = CrossEncoder(
            self.model_name,
            **load_kwargs,
        )

    def rerank(self, query: str, texts: list[str]) -> list[float]:
        if not texts:
            return []

        pairs = [(query, text) for text in texts]
        scores = self._ce.predict(
            pairs,
            batch_size=self.batch_size,
            convert_to_numpy=True,
        )
        return [float(s) for s in scores]


# --------------------------------------------------------------------------
# Server backends: optional HTTP clients
# --------------------------------------------------------------------------

def _server_embedder(rc: dict) -> Embedder:
    from phase_3.clients import embedding_from_cfg

    return embedding_from_cfg({
        "embedding_api_base": rc.get("embedding_api_base"),
        "embedding_model": rc.get("embedding_model"),
        "embedding_batch_size": rc.get("embedding_batch_size", 32),
    })


def _server_reranker(rc: dict) -> Reranker:
    from phase_3.clients import reranker_from_cfg

    return reranker_from_cfg({
        "reranker_api_base": rc.get("reranker_api_base"),
        "reranker_model": rc.get("reranker_model"),
    })


# --------------------------------------------------------------------------
# Factories
# --------------------------------------------------------------------------

def get_embedder(rc: dict) -> Embedder:
    backend = (rc.get("embedding_backend") or "local").lower()

    if backend == "server":
        return _server_embedder(rc)

    return LocalEmbedder(
        model_name=rc.get("embedding_model", "Qwen/Qwen3-Embedding-4B"),
        device=rc.get("embedding_device", "cuda"),
        batch_size=int(rc.get("embedding_batch_size", 1)),
        query_prompt_name=rc.get("query_prompt_name", "query"),
        max_seq_length=int(rc.get("embedding_max_seq_length", 512)),
    )


def get_reranker(rc: dict) -> Optional[Reranker]:
    if not rc.get("use_reranker", True):
        return None

    backend = (rc.get("reranker_backend") or "local").lower()

    if backend == "server":
        return _server_reranker(rc)

    return LocalReranker(
        model_name=rc.get("reranker_model", "BAAI/bge-reranker-v2-m3"),
        device=rc.get("reranker_device", rc.get("embedding_device", "cuda")),
        batch_size=int(rc.get("reranker_batch_size", 8)),
    )