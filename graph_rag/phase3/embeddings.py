"""Parts E and F — embedding documents, the matrix, and exact vector search.

Part F has no separate module because at this scale it has no separate content.
``embeddings.npy`` plus ``rows.jsonl`` **is** the vector store: with L2-normalised
rows, exact cosine ranking is ``matrix @ query``, which for 5,351 x 2,560 is
13.7 million multiply-adds over a 52 MiB array.  A vector database would add a
second copy of the vectors, a second copy of the metadata, a client dependency
and a rebuild step, in exchange for solving a latency problem that does not
exist here.  Optional backends are allowed as *rebuildable* experiments that
must agree with this reference; they are never the only copy.

The model contract
------------------

One model, pinned by immutable revision.  ``build_embeddings`` refuses to run
against an empty revision, because ``model_id`` alone resolves to whatever the
branch head is on the day of the run and a matrix that cannot be reproduced is
not a research artifact.

Length is measured with **the loaded model's own tokenizer**, at
``truncation=False``, before a single vector is computed.  The previous
implementation measured with a vendored surrogate tokenizer and let
SentenceTransformers truncate at its own boundary, so a document could be
silently cut and the manifest would still claim it fitted.  Here an oversized
document aborts the build and names itself.

There is no fixture tier.  A deterministic encoder exists for tests and is
reachable only by passing it in as an argument; it is not a configuration value
and no CLI path can select it.
"""
from __future__ import annotations

import platform
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from phase3.artifacts import canonical_json, sha256_text
from phase3.config import Phase3Config

EMBEDDINGS_SCHEMA_VERSION = "p3-embeddings-2"


class EmbeddingError(RuntimeError):
    """The embedding contract cannot be honoured."""


# --------------------------------------------------------------------------
# document selection
# --------------------------------------------------------------------------


def select_documents(
    cfg: Phase3Config,
    units: Sequence[Mapping[str, Any]],
    overview_nodes: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """The dense corpus: dense-eligible units plus overview routing nodes.

    Not every graph node is embedded, and the exclusions are reasoned:

    * 5,960 blocks — their text is contained in the source unit above them, and
      a source unit is the better retrieval granularity;
    * 2,318 table rows — exact and BM25 already resolve a row, and the whole
      table carries the context a vector needs (a declared ablation switch);
    * 81 abbreviations, 2 actor roles, 4 FSM records, 64 states — two-token
      strings, for which exact and BM25 are more reliable than cosine;
    * 3,641 assertions and 1,349 conditions — embedding them duplicates the
      evidence of the source unit they were extracted from; traverse instead;
    * 116 effective relations — an edge is not a document.
    """
    docs: list[dict[str, Any]] = []
    for u in units:
        if not u["channels"]["dense"]:
            continue
        docs.append(
            {
                "document_id": u["retrieval_unit_id"],
                "target_graph": "detailed",
                "target_id": u["retrieval_unit_id"],
                "node_type": u["unit_type"],
                "citable": u["citability"]["direct"],
                "text": u["embedding_text"],
            }
        )
    if cfg.embedding.include_overview_documents:
        for n in overview_nodes:
            docs.append(
                {
                    "document_id": n["node_id"],
                    "target_graph": "overview",
                    "target_id": n["node_id"],
                    "node_type": n["node_type"],
                    "citable": False,
                    "text": n["routing_text"],
                }
            )
    docs.sort(key=lambda d: d["document_id"])
    return docs


def documents_report(docs: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    by_graph = Counter(d["target_graph"] for d in docs)
    by_type = Counter(d["node_type"] for d in docs)
    lengths = sorted(len(d["text"]) for d in docs)
    text_counts = Counter(d["text"] for d in docs)
    duplicate_groups = {k: v for k, v in text_counts.items() if v > 1}
    return {
        "documents": len(docs),
        "duplicate_text_groups": len(duplicate_groups),
        "documents_sharing_text": sum(duplicate_groups.values()),
        "largest_duplicate_group": max(duplicate_groups.values(), default=0),
        "by_target_graph": {k: by_graph[k] for k in sorted(by_graph)},
        "by_node_type": {k: by_type[k] for k in sorted(by_type)},
        "chars_total": sum(lengths),
        "chars_max": lengths[-1] if lengths else 0,
        "chars_median": lengths[len(lengths) // 2] if lengths else 0,
        "empty_documents": sum(1 for d in docs if not d["text"].strip()),
        "document_id_digest": sha256_text(canonical_json([d["document_id"] for d in docs])),
    }


# --------------------------------------------------------------------------
# length measurement
# --------------------------------------------------------------------------


class SurrogateMeasurer:
    """The vendored Qwen BPE file, for ``analyze`` only.

    It is explicitly *not* the contract.  It exists so a researcher can size the
    corpus without a GPU or a model download; every report it produces is
    labelled ``surrogate``, and the build itself measures with the real
    tokenizer.
    """

    def __init__(self, tokenizer_json: Path) -> None:
        from tokenizers import Tokenizer

        self._tok = Tokenizer.from_file(str(tokenizer_json))
        self.identity = {"kind": "surrogate", "file": tokenizer_json.name}

    def lengths(self, texts: Sequence[str]) -> list[int]:
        out: list[int] = []
        for i in range(0, len(texts), 256):
            batch = self._tok.encode_batch(list(texts[i : i + 256]))
            out.extend(len(e.ids) for e in batch)
        return out


def measure(lengths: Sequence[int], max_tokens: int, document_ids: Sequence[str]) -> dict[str, Any]:
    ordered = sorted(lengths)
    over = [
        {"document_id": d, "tokens": n}
        for d, n in zip(document_ids, lengths)
        if n > max_tokens
    ]
    return {
        "documents": len(ordered),
        "tokens_total": sum(ordered),
        "tokens_max": ordered[-1] if ordered else 0,
        "tokens_median": ordered[len(ordered) // 2] if ordered else 0,
        "tokens_p99": ordered[int(0.99 * (len(ordered) - 1))] if ordered else 0,
        "max_tokens_allowed": max_tokens,
        "over_limit": len(over),
        "over_limit_documents": sorted(over, key=lambda r: -r["tokens"])[:20],
    }


# --------------------------------------------------------------------------
# encoders
# --------------------------------------------------------------------------


def sentence_transformer_encoder(cfg: Phase3Config, *, device: str | None, batch_size: int):
    """The production encoder.  Import is local; the CPU build never needs it."""
    contract = cfg.embedding
    if not contract.revision:
        raise EmbeddingError(
            "phase3.embeddings.revision is empty. Pin the immutable Hub commit "
            "before building: an unpinned model id resolves to whatever the "
            "branch head is on the day of the run, and the matrix could not be "
            "reproduced."
        )
    try:
        from sentence_transformers import SentenceTransformer
    except Exception as exc:  # pragma: no cover - environment dependent
        raise EmbeddingError(
            f"sentence-transformers is required to build embeddings: {exc}"
        ) from exc

    model = SentenceTransformer(
        contract.model_id, revision=contract.revision, device=device
    )
    model.max_seq_length = contract.max_tokens

    def lengths(texts: Sequence[str]) -> list[int]:
        tok = model.tokenizer
        out: list[int] = []
        for i in range(0, len(texts), 64):
            enc = tok(list(texts[i : i + 64]), truncation=False, padding=False)
            out.extend(len(ids) for ids in enc["input_ids"])
        return out

    def encode(texts: Sequence[str]):
        return model.encode(
            list(texts),
            batch_size=batch_size,
            normalize_embeddings=contract.normalize,
            convert_to_numpy=True,
            show_progress_bar=False,
        )

    def identity() -> dict[str, Any]:
        import numpy
        import transformers

        try:
            import torch

            torch_version = torch.__version__
            cuda_version = getattr(torch.version, "cuda", None)
        except Exception:  # pragma: no cover
            torch_version, cuda_version = None, None
        return {
            "model_id": contract.model_id,
            "revision": contract.revision,
            "tokenizer_name": getattr(model.tokenizer, "name_or_path", None),
            "max_seq_length": model.max_seq_length,
            "modules": [m.__class__.__name__ for m in model],
            "device": str(model.device),
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "numpy": numpy.__version__,
            "transformers": transformers.__version__,
            "torch": torch_version,
            "cuda": cuda_version,
        }

    return lengths, encode, identity


def deterministic_test_encoder(dimension: int):
    """A hashed-n-gram encoder for tests only.

    Never selectable from configuration or the CLI.  It exists so the D-E-F
    chain can be exercised in a temporary directory without a model, and
    :func:`build` records ``encoder_kind = "test"`` so such a matrix can never
    be mistaken for a research artifact.
    """
    import hashlib

    import numpy as np

    def lengths(texts: Sequence[str]) -> list[int]:
        return [max(1, len(t) // 4) for t in texts]

    def encode(texts: Sequence[str]):
        out = np.zeros((len(texts), dimension), dtype="float32")
        for row, text in enumerate(texts):
            for token in text.split():
                h = int.from_bytes(hashlib.sha256(token.encode("utf-8")).digest()[:8], "big")
                out[row, h % dimension] += 1.0
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        return out / norms

    def identity() -> dict[str, Any]:
        return {"model_id": "test-deterministic-hashed-ngram", "revision": "n/a"}

    return lengths, encode, identity


# --------------------------------------------------------------------------
# build
# --------------------------------------------------------------------------


def build(
    cfg: Phase3Config,
    documents: Sequence[Mapping[str, Any]],
    *,
    encoder: tuple[Callable, Callable, Callable] | None = None,
    encoder_kind: str = "model",
) -> dict[str, Any]:
    import numpy as np

    contract = cfg.embedding
    if encoder is None:
        raise EmbeddingError("an encoder must be supplied")
    length_fn, encode_fn, identity_fn = encoder

    texts = [contract.document_prefix + d["text"] for d in documents]
    ids = [d["document_id"] for d in documents]
    if len(set(ids)) != len(ids):
        raise EmbeddingError("document ids are not unique")
    if ids != sorted(ids):
        raise EmbeddingError("documents are not in ascending document_id order")

    lengths = length_fn(texts)
    measurement = measure(lengths, contract.max_tokens, ids)
    if measurement["over_limit"]:
        raise EmbeddingError(
            f"{measurement['over_limit']} document(s) exceed the configured "
            f"{contract.max_tokens}-token ceiling measured with the model's own "
            f"tokenizer at truncation=False: {measurement['over_limit_documents'][:5]}. "
            "Truncation is forbidden; either raise the ceiling for a model that "
            "supports it, or add a measured type-aware split contract."
        )

    matrix = np.asarray(encode_fn(texts), dtype="float32")
    if matrix.ndim != 2 or matrix.shape[0] != len(documents):
        raise EmbeddingError(f"encoder returned shape {matrix.shape} for {len(documents)} documents")
    if matrix.shape[1] != contract.dimension:
        raise EmbeddingError(
            f"encoder returned dimension {matrix.shape[1]}, configuration declares "
            f"{contract.dimension}"
        )
    if not np.isfinite(matrix).all():
        raise EmbeddingError("encoder returned non-finite values")
    matrix = np.ascontiguousarray(matrix, dtype="float32")

    norms = np.linalg.norm(matrix, axis=1)
    if contract.normalize:
        drift = float(np.max(np.abs(norms - 1.0)))
        if drift > 1e-3:
            raise EmbeddingError(f"rows are not L2-normalised; max |‖v‖-1| = {drift}")

    rows = [
        {
            "row": i,
            "document_id": d["document_id"],
            "target_graph": d["target_graph"],
            "target_id": d["target_id"],
            "node_type": d["node_type"],
            "citable": d["citable"],
            "tokens": int(lengths[i]),
        }
        for i, d in enumerate(documents)
    ]

    model_contract = {
        "schema_version": EMBEDDINGS_SCHEMA_VERSION,
        "encoder_kind": encoder_kind,
        "contract": contract.payload(),
        "runtime": identity_fn(),
        "rows": len(rows),
        "dimension": int(matrix.shape[1]),
        "dtype": str(matrix.dtype),
        "c_contiguous": bool(matrix.flags["C_CONTIGUOUS"]),
        "row_order": "ascending document_id",
        "document_id_digest": sha256_text(canonical_json(ids)),
        "norm_min": float(norms.min()),
        "norm_max": float(norms.max()),
        "measurement": measurement,
    }
    return {"matrix": matrix, "rows": rows, "model_contract": model_contract}


# --------------------------------------------------------------------------
# exact vector search — the reference, and the only canonical backend
# --------------------------------------------------------------------------


class ExactVectorIndex:
    """Exact cosine over L2-normalised rows: one matrix product."""

    def __init__(self, matrix, rows: Sequence[Mapping[str, Any]]) -> None:
        self.matrix = matrix
        self.rows = list(rows)

    @classmethod
    def load(cls, matrix_path: Path, rows_path: Path) -> "ExactVectorIndex":
        import numpy as np

        from phase3.artifacts import read_jsonl

        return cls(np.load(matrix_path), read_jsonl(rows_path))

    def search(self, vector, k: int = 5) -> list[dict[str, Any]]:
        import numpy as np

        scores = self.matrix @ np.asarray(vector, dtype="float32")
        # Deterministic ordering: descending score, then ascending document id.
        order = sorted(range(len(scores)), key=lambda i: (-float(scores[i]), self.rows[i]["document_id"]))
        return [
            {"row": i, "document_id": self.rows[i]["document_id"], "score": float(scores[i])}
            for i in order[:k]
        ]

    def self_neighbour_probe(self, sample: int = 25, *, tolerance: float = 1e-5) -> dict[str, Any]:
        """A fixed artifact smoke test, not a retriever.

        Every probe vector is a row of the matrix itself, so a row must score at
        the maximum against itself; if it does not, the row map and the matrix
        disagree.  The check is on the *score*, not on the returned row index:
        two documents with byte-identical text have identical vectors, and
        insisting the tie break toward the probe would fail on a duplicate that
        is a property of the corpus rather than a defect of the mapping.  Exact
        ties are counted separately.
        """
        import numpy as np

        n = len(self.rows)
        if n == 0:
            return {"probes": 0, "all_self_top1": True, "failures": [], "exact_ties": 0}
        step = max(1, n // sample)
        failures = []
        ties = 0
        probes = 0
        for i in range(0, n, step):
            probes += 1
            top = self.search(self.matrix[i], k=1)
            self_score = float(np.dot(self.matrix[i], self.matrix[i]))
            if not top or abs(top[0]["score"] - self_score) > tolerance:
                failures.append({"row": i, "document_id": self.rows[i]["document_id"], "got": top})
            elif top[0]["row"] != i:
                ties += 1
        return {
            "probes": probes,
            "all_self_top1": not failures,
            "failures": failures,
            "exact_ties": ties,
        }
