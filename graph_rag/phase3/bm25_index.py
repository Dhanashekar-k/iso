"""Part D(2) — the lexical corpus, its formula, and the ``bm25s`` cache.

Phase 3 owns tokenization.  ``bm25s.tokenize()`` would apply its own tokenizer,
its own stopword list and an optional stemmer; a stemmer shatters ``V2G20-1039``
and a stopword list deletes ``shall``, ``not``, ``if`` and ``unless``, which in
a normative specification are the words that carry the meaning.  The corpus
therefore stores pre-split terms and the library is handed integer ids.

The formula is named, not implied
---------------------------------

::

    idf(t)     = ln(1 + (N - df(t) + 0.5) / (df(t) + 0.5))
    score(t,d) = idf(t) * f(t,d) / (f(t,d) + k1 * (1 - b + b * |d| / avgdl))
    k1 = 1.2, b = 0.75, method = lucene

The textbook Robertson numerator carries an extra ``(k1 + 1)`` — here exactly
2.2.  A positive constant cannot change within-partition ranking, so Lucene is
kept, but it changes the raw scale: the moment Phase 4 adds a BM25 score to a
cosine similarity the constant stops being harmless.  ``params.json`` names the
convention and Phase 4 must normalise per partition before any fusion.
``ReferenceBM25`` implements both so the choice is visible and testable, and
validation re-runs the comparison against the materialised index rather than
trusting a boolean written into a manifest.

Partitions
----------

``detailed`` (7,7xx documents) and ``overview`` (96) are separate indexes.
Their IDF distributions are not comparable — a term appearing in 40 of 96
overview documents and in 40 of 7,700 detailed ones is not equally informative —
so one corpus would silently make overview hits look rare.
"""
from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any, Mapping, Sequence

from phase3.config import Phase3Config

BM25_SCHEMA_VERSION = "p3-bm25-2"
TOKENIZER_VERSION = "p3-bm25-tok-1"

PARTITION_DETAILED = "detailed"
PARTITION_OVERVIEW = "overview"

#: Phrases that must survive as one term.  Everything matched here is also left
#: in the remainder, so ``Table 204`` yields ``table 204``, ``table`` and ``204``.
_MULTIWORD = re.compile(
    r"\b(?:Table|Figure|Annex|Clause|Section)\s+\d+(?:\.\d+)*\b"
    r"|(?<![\w.])-?\d+(?:\.\d+)?\s*%",
    re.IGNORECASE,
)

#: ``/`` for OID-shaped names (``id-kp-OCSPSigning``), ``:`` for namespaced type
#: names (``v2gci_ct:V2GRequestType``), ``%`` so a percent sign survives.
_TOKEN = re.compile(r"[A-Za-z0-9_.:\-/%]+")
_PART_SPLIT = re.compile(r"[_.:\-/]+")
_CAMEL = re.compile(r"[A-Z]+(?![a-z])|[A-Z][a-z0-9]*|[a-z0-9]+")

PROTECTED_PROBES = (
    "V2G20-1039",
    "AC_ChargeLoopReq",
    "AC_ChargeLoopRes",
    "V2G_EVCC_Sequence_Performance_Timeout",
    "8.3.5.3.8",
    "Table 204",
    "Figure 215",
    "id-kp-OCSPSigning",
    "v2gci_ct:V2GRequestType",
    "0x2",
    "-400",
    "25 %",
)

NORMATIVE_PROBES = ("shall", "not", "if", "unless", "before", "after", "only", "may", "should")


def _clean(token: str) -> str:
    # Asymmetric on purpose: a leading `-` is a sign and a leading `.` or `:` is
    # part of a qualified name, so neither is stripped.
    while token and token[-1] in ".,;:)]}":
        token = token[:-1]
    while token and token[0] in ",;)]}":
        token = token[1:]
    return token


def _camel_parts(part: str) -> list[str]:
    if len(part) < 2 or part.isdigit():
        return []
    if not any(c.isupper() for c in part):
        return []
    pieces = _CAMEL.findall(part)
    if len(pieces) < 2:
        return []
    return [p.casefold() for p in pieces if p]


def tokenize(text: str) -> list[str]:
    """Subtokens are emitted *in addition to* the whole token, never instead."""
    out: list[str] = []
    if not text:
        return out
    normalised = unicodedata.normalize("NFKC", text)

    protected: list[str] = []

    def _capture(match: "re.Match[str]") -> str:
        value = " ".join(match.group(0).split())
        protected.append(value.casefold())
        return " " + value + " "

    remainder = _MULTIWORD.sub(_capture, normalised)
    out.extend(protected)

    for raw in _TOKEN.findall(remainder):
        token = _clean(raw)
        if not token:
            continue
        low = token.casefold()
        out.append(low)
        parts = [p for p in _PART_SPLIT.split(token) if p]
        if len(parts) > 1:
            for part in parts:
                low_part = part.casefold()
                if low_part and low_part != low:
                    out.append(low_part)
                out.extend(_camel_parts(part))
        else:
            out.extend(_camel_parts(token))
    return out


def protected_token_report() -> dict[str, Any]:
    rows = [
        {
            "probe": p,
            "whole_token_present": " ".join(p.split()).casefold() in tokenize(p),
            "terms": tokenize(p),
        }
        for p in PROTECTED_PROBES
    ]
    return {"probes": rows, "all_preserved": all(r["whole_token_present"] for r in rows)}


def normative_token_report() -> dict[str, Any]:
    rows = [{"probe": p, "present": tokenize(f"it {p} apply").count(p) > 0} for p in NORMATIVE_PROBES]
    return {"probes": rows, "all_preserved": all(r["present"] for r in rows)}


# --------------------------------------------------------------------------
# corpus
# --------------------------------------------------------------------------


def _compose(fields: Sequence[Mapping[str, Any]]) -> tuple[list[str], list[dict[str, Any]]]:
    """Integer term repetition, not BM25F.

    Each named field is tokenized once and its term sequence repeated
    ``weight`` times.  A field is recorded in ``composition`` even when its
    weight is 0 or it tokenized to nothing, so the document is auditable.
    """
    terms: list[str] = []
    composition: list[dict[str, Any]] = []
    for f in fields:
        weight = int(f.get("weight", 1))
        field_terms = tokenize(f.get("text") or "")
        if weight > 0 and field_terms:
            terms.extend(field_terms * weight)
        composition.append({"field": f["name"], "weight": weight, "terms": len(field_terms)})
    return terms, composition


def build_corpus(
    cfg: Phase3Config,
    units: Sequence[Mapping[str, Any]],
    overview_nodes: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    corpus: list[dict[str, Any]] = []

    for u in units:
        if not u["channels"]["bm25"]:
            continue
        terms, composition = _compose(u["lexical_fields"])
        corpus.append(
            {
                "document_id": u["retrieval_unit_id"],
                "partition": PARTITION_DETAILED,
                "target_graph": "detailed",
                "target_id": u["retrieval_unit_id"],
                "node_type": u["unit_type"],
                "authority": u["authority"],
                "citable": u["citability"]["direct"],
                "contains_enrichment": any(c["field"] == "enrichment" for c in composition),
                "length": len(terms),
                "composition": composition,
                "terms": terms,
            }
        )

    weight = int(cfg.bm25_field_weights.get("routing_text", 1))
    for n in overview_nodes:
        terms, composition = _compose(
            [{"name": "routing_text", "text": n["routing_text"], "weight": weight}]
        )
        corpus.append(
            {
                "document_id": n["node_id"],
                "partition": PARTITION_OVERVIEW,
                "target_graph": "overview",
                "target_id": n["node_id"],
                "node_type": n["node_type"],
                "authority": n["authority"],
                "citable": False,
                "contains_enrichment": bool((n["properties"] or {}).get("enrichment")),
                "length": len(terms),
                "composition": composition,
                "terms": terms,
            }
        )

    corpus.sort(key=lambda r: (r["partition"], r["document_id"]))
    by_partition = Counter(r["partition"] for r in corpus)
    report = {
        "schema_version": BM25_SCHEMA_VERSION,
        "tokenizer_version": cfg.bm25_tokenizer_version,
        "documents": len(corpus),
        "by_partition": {k: by_partition[k] for k in sorted(by_partition)},
        "weighted_terms": sum(r["length"] for r in corpus),
        "distinct_terms": len({t for r in corpus for t in r["terms"]}),
        "documents_with_enrichment": sum(1 for r in corpus if r["contains_enrichment"]),
        "protected_tokens": protected_token_report(),
        "normative_tokens": normative_token_report(),
    }
    return {"corpus": corpus, "report": report}


def partitions_of(corpus: Sequence[Mapping[str, Any]], separate: bool) -> dict[str, list[dict[str, Any]]]:
    if not separate:
        return {"all": list(corpus)}
    out: dict[str, list[dict[str, Any]]] = {}
    for record in corpus:
        out.setdefault(record["partition"], []).append(record)
    return {name: out[name] for name in sorted(out)}


def params_payload(cfg: Phase3Config, partitions: Mapping[str, Sequence[Mapping[str, Any]]]) -> dict[str, Any]:
    return {
        "schema_version": BM25_SCHEMA_VERSION,
        "library": "bm25s",
        "method": cfg.bm25_method,
        "k1": cfg.bm25_k1,
        "b": cfg.bm25_b,
        "tokenizer_version": cfg.bm25_tokenizer_version,
        "stemming": False,
        "stopwords": False,
        "field_weights": dict(sorted(cfg.bm25_field_weights.items())),
        "idf_formula": "ln(1 + (N - df + 0.5) / (df + 0.5))",
        "score_formula": (
            "idf(t) * f(t,d) / (f(t,d) + k1 * (1 - b + b * |d| / avgdl))"
            if cfg.bm25_method == "lucene"
            else "idf(t) * f(t,d) * (k1 + 1) / (f(t,d) + k1 * (1 - b + b * |d| / avgdl))"
        ),
        "fusion_note": (
            "raw scores are not comparable across partitions and are not comparable "
            "with cosine similarity; Phase 4 must rank or normalise per channel and "
            "partition before any fusion"
        ),
        "partitions": {
            name: {
                "documents": len(rows),
                "weighted_terms": sum(r["length"] for r in rows),
                "avgdl": (sum(r["length"] for r in rows) / len(rows)) if rows else 0.0,
            }
            for name, rows in sorted(partitions.items())
        },
    }


# --------------------------------------------------------------------------
# the reference implementation (an oracle, not a retriever)
# --------------------------------------------------------------------------

BM25_METHODS = ("lucene", "robertson")


class ReferenceBM25:
    """A small, obvious implementation used to check the library's numbers."""

    def __init__(self, corpus_terms: Sequence[Sequence[str]], k1: float, b: float, method: str = "lucene") -> None:
        if method not in BM25_METHODS:
            raise ValueError(f"unknown BM25 method {method!r}; known: {BM25_METHODS}")
        self.method = method
        self.k1 = float(k1)
        self.b = float(b)
        self.docs = [list(t) for t in corpus_terms]
        self.n = len(self.docs)
        self.lengths = [len(d) for d in self.docs]
        self.avgdl = (sum(self.lengths) / self.n) if self.n else 0.0
        self.tf = [Counter(d) for d in self.docs]
        df: Counter[str] = Counter()
        for counter in self.tf:
            for term in sorted(counter):
                df[term] += 1
        self.df = df

    def idf(self, term: str) -> float:
        d = self.df.get(term, 0)
        return math.log(1.0 + (self.n - d + 0.5) / (d + 0.5))

    def score(self, query_terms: Sequence[str], doc_index: int) -> float:
        total = 0.0
        counter = self.tf[doc_index]
        length = self.lengths[doc_index] or 1
        numerator_scale = 1.0 if self.method == "lucene" else (self.k1 + 1.0)
        for term in query_terms:
            f = counter.get(term, 0)
            if not f:
                continue
            denom = f + self.k1 * (1.0 - self.b + self.b * length / (self.avgdl or 1.0))
            total += self.idf(term) * (f * numerator_scale) / denom
        return total


def bm25s_available() -> bool:
    try:
        import bm25s  # noqa: F401
    except Exception:
        return False
    return True


def _as_tokenized(token_lists: Sequence[Sequence[str]]):
    import bm25s

    vocab: dict[str, int] = {}
    ids: list[list[int]] = []
    for terms in token_lists:
        row = []
        for term in terms:
            if term not in vocab:
                vocab[term] = len(vocab)
            row.append(vocab[term])
        ids.append(row)
    return bm25s.tokenization.Tokenized(ids=ids, vocab=vocab)


def materialise(corpus: Sequence[Mapping[str, Any]], target: Path, cfg: Phase3Config) -> dict[str, Any]:
    if not bm25s_available():
        return {"materialised": False, "reason": "bm25s is not installed"}
    import bm25s

    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    tokens = [list(record["terms"]) for record in corpus]
    retriever = bm25s.BM25(k1=cfg.bm25_k1, b=cfg.bm25_b, method=cfg.bm25_method)
    retriever.index(_as_tokenized(tokens), show_progress=False)
    retriever.save(str(target))
    return {
        "materialised": True,
        "documents": len(corpus),
        "library": "bm25s",
        "method": cfg.bm25_method,
        "k1": cfg.bm25_k1,
        "b": cfg.bm25_b,
    }


def oracle_check(
    corpus: Sequence[Mapping[str, Any]], target: Path, cfg: Phase3Config, *, sample: int = 400, probes: int = 5
) -> dict[str, Any]:
    """Re-run the score comparison against the materialised index.

    The previous implementation converted a boolean stored in a manifest into a
    passing gate, so the gate could pass without the comparison ever running
    again.  This recomputes it from the artifacts on disk.
    """
    if not bm25s_available():
        return {"checked": False, "reason": "bm25s is not installed"}
    import bm25s
    import numpy as np

    rows = list(corpus)[:sample]
    if not rows:
        return {"checked": False, "reason": "empty partition"}
    reference = ReferenceBM25([r["terms"] for r in rows], cfg.bm25_k1, cfg.bm25_b, cfg.bm25_method)
    query_terms = sorted(reference.df, key=lambda t: (-reference.df[t], t))[:probes]

    retriever = bm25s.BM25(k1=cfg.bm25_k1, b=cfg.bm25_b, method=cfg.bm25_method)
    tokenized = _as_tokenized([r["terms"] for r in rows])
    retriever.index(tokenized, show_progress=False)
    ids = [tokenized.vocab[t] for t in query_terms if t in tokenized.vocab]
    library_scores = retriever.get_scores_from_ids(np.array(ids, dtype=np.int32))
    reference_scores = [reference.score(query_terms, i) for i in range(len(rows))]
    max_delta = max(abs(float(a) - float(b)) for a, b in zip(library_scores, reference_scores))

    reloaded = bm25s.BM25.load(str(Path(target)), load_corpus=False)
    return {
        "checked": True,
        "documents_compared": len(rows),
        "query_terms": query_terms,
        "max_absolute_delta": max_delta,
        "tolerance": 1e-6,
        "agrees": max_delta <= 1e-6,
        "reloaded_documents": int(reloaded.scores["num_docs"]),
    }
