"""Phase 3 — construct and store the retrieval substrate.

Phase 3 reads frozen, validated Phase 1 and Phase 2 artifacts and writes:

  * one canonical retrieval-unit record per Phase 2 unit id;
  * one detailed evidence/protocol graph (nodes + directed multiedges);
  * one small protocol-overview graph (nodes + edges) and its links into the
    detailed graph;
  * one exact-surface index;
  * one BM25 corpus (+ a rebuildable ``bm25s`` cache);
  * one embedding matrix and its row map;
  * one manifest and one validation report.

Phase 3 does not answer queries.  It exposes no retriever, no fusion, no
reranker and no retrieval evaluation.  Those belong to Phase 4 and are refused
by the boundary gates in :mod:`phase3.validation`.

Identity model — deliberately flat.  There is one build id (semantic inputs)
and one artifact-set digest (produced bytes).  The previous ABC/DEF/aggregate
hierarchy is gone: seven manifests hashing each other proved nothing that two
identities do not.
"""
from __future__ import annotations

#: Bumped whenever a canonical record schema changes shape.
SCHEMA_VERSION = "phase3-v2"

#: Bumped whenever the producing code changes an output byte for fixed inputs.
PRODUCER_VERSION = "phase-3/2.0.0"

#: Prefix of the semantic build id (a function of inputs + config only).
BUILD_ID_PREFIX = "p3b1"

#: Prefix of the artifact-set digest (a function of the produced bytes only).
ARTIFACT_SET_PREFIX = "p3as1"

__all__ = [
    "SCHEMA_VERSION",
    "PRODUCER_VERSION",
    "BUILD_ID_PREFIX",
    "ARTIFACT_SET_PREFIX",
]
