"""One validation report over the installed artifacts.

Design rule, learned from the audit of the previous implementation: **a gate
must be able to fail for the reason it names.**  The gates that were removed
rather than ported were removed because they could not:

* ``P3I-1``/``P3I-2`` returned the literal ``True``;
* ``P3I-5`` compared ``len(set(dict_keys))`` with ``len(dict_keys)``;
* ``P3DEF-BM8`` read a boolean out of a manifest the same build had written;
* ``P3DEF-E5`` compared the matrix dimension with a manifest field copied from
  that matrix;
* ``P3DEF-R1/R2`` re-serialised existing JSON and called it two builds;
* the ABC aggregate gates re-read stored sub-reports instead of recomputing.

Every gate below reads artifacts (or recomputes a transformation) and returns a
pass/fail with the numbers it measured.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from phase3.artifacts import read_json, read_jsonl, scan_for_machine_values
from phase3.config import Phase3Config


@dataclass
class Gate:
    gate_id: str
    description: str
    passed: bool
    critical: bool = True
    detail: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "gate": self.gate_id,
            "description": self.description,
            "passed": self.passed,
            "critical": self.critical,
            "detail": self.detail,
        }


# --------------------------------------------------------------------------
# boundary scanning
# --------------------------------------------------------------------------

#: Names that would make Phase 3 a retriever.  The list is behavioural, not
#: cosmetic: each of these is an entry point that accepts or answers a question.
FORBIDDEN_DEFINITIONS = (
    "def retrieve",
    "def search_query",
    "def answer",
    "def evaluate_query",
    "def evaluate_queries",
    "def rerank",
    "def fuse",
    "def rrf",
    "def hybrid_search",
    "def expand_query",
    "def decompose_query",
    "def generate_answer",
    "def build_evidence_bundle",
)

FORBIDDEN_IMPORTS = (
    "sentence_transformers.cross_encoder",
    "rerankers",
    "flashrank",
    "langchain",
    "llama_index",
    "openai",
)

#: A *definition*, anchored at the start of a line.  Matching the bare substring
#: would make this module fail its own gate, because the marker list itself
#: contains the strings.
_FORBIDDEN_DEF_RE = re.compile(
    r"^\s*(?:async\s+)?def\s+(" + "|".join(m.split()[1] for m in FORBIDDEN_DEFINITIONS) + r")\b",
    re.MULTILINE,
)

#: The upstream roots.  Referencing one of these outside the reader is what
#: "a second input reader" actually means.  Scanning for the *string*
#: ``"phase2_output/..."`` would instead flag provenance fields, which are
#: supposed to name their upstream artifact.
#: Stored without the ``cfg.`` prefix and reassembled at scan time, so this
#: module does not match its own marker list.
_UPSTREAM_ROOT_ATTRS = (
    "phase1_output",
    "phase2_deterministic",
    "phase2_fgh",
    "accepted_overlay",
    "fsm_sequences",
)
_UPSTREAM_ATTR_RE = re.compile(r"cfg\.(" + "|".join(_UPSTREAM_ROOT_ATTRS) + r")\b")
READER_MODULES = ("inputs.py", "config.py")


def boundary_gates(source_dir: Path) -> list[Gate]:
    modules = sorted(p for p in source_dir.glob("*.py"))
    offending_defs: list[dict[str, str]] = []
    offending_imports: list[dict[str, str]] = []
    second_readers: list[dict[str, str]] = []

    for path in modules:
        text = path.read_text(encoding="utf-8")
        code_lines = [
            line
            for line in text.splitlines()
            if not line.lstrip().startswith("#")
        ]
        code = "\n".join(code_lines)
        for match in _FORBIDDEN_DEF_RE.finditer(code):
            offending_defs.append({"module": path.name, "definition": match.group(1)})
        for marker in FORBIDDEN_IMPORTS:
            if f"import {marker}" in code or f"from {marker}" in code:
                offending_imports.append({"module": path.name, "marker": marker})
        if path.name not in READER_MODULES:
            for match in _UPSTREAM_ATTR_RE.finditer(code):
                second_readers.append({"module": path.name, "reference": match.group(0)})

    return [
        Gate(
            "P3-BND1",
            "no Phase 3 module defines a query/retrieval/fusion/rerank/answer entry point",
            not offending_defs,
            detail={"modules_scanned": len(modules), "offending": offending_defs},
        ),
        Gate(
            "P3-BND2",
            "only the input layer reaches an upstream root: no second reader exists",
            not second_readers,
            detail={"offending": second_readers},
        ),
        Gate(
            "P3-BND3",
            "no reranker, agent framework or generation client is imported",
            not offending_imports,
            detail={"offending": offending_imports},
        ),
    ]


# --------------------------------------------------------------------------
# artifact gates
# --------------------------------------------------------------------------


def validate_tree(
    cfg: Phase3Config, root: Path, *, source_dir: Path, bundle: Any = None
) -> dict[str, Any]:
    """Read the installed artifacts and measure the research invariants.

    Upstream comparison goes through :func:`phase3.inputs.load`, not through a
    second set of path literals — otherwise the validator would itself be the
    second reader that gate ``P3-BND2`` forbids.
    """
    from phase3 import inputs as inputs_mod

    if bundle is None:
        bundle = inputs_mod.load(cfg)
    gates: list[Gate] = []

    units = read_jsonl(root / "units/units.jsonl")
    nodes = read_jsonl(root / "detailed_graph/nodes.jsonl")
    edges = read_jsonl(root / "detailed_graph/edges.jsonl")
    ov_nodes = read_jsonl(root / "protocol_overview/nodes.jsonl")
    ov_edges = read_jsonl(root / "protocol_overview/edges.jsonl")
    ov_links = read_jsonl(root / "protocol_overview/detail_links.jsonl")
    exact = read_json(root / "exact/index.json")
    corpus = read_jsonl(root / "bm25/corpus.jsonl")
    params = read_json(root / "bm25/params.json")

    unit_ids = [u["retrieval_unit_id"] for u in units]
    unit_id_set = set(unit_ids)
    node_ids = {n["node_id"] for n in nodes}
    ov_ids = {n["node_id"] for n in ov_nodes}

    # -- B: units ----------------------------------------------------------
    upstream_units = bundle.unit_by_id
    upstream_unit_ids = set(upstream_units)
    gates.append(
        Gate(
            "P3-B1",
            "the unit id set is exactly the Phase 2 unit id set: none forked, dropped or invented",
            unit_id_set == upstream_unit_ids and len(unit_ids) == len(unit_id_set),
            detail={
                "units": len(units),
                "upstream": len(upstream_unit_ids),
                "missing": sorted(upstream_unit_ids - unit_id_set)[:10],
                "invented": sorted(unit_id_set - upstream_unit_ids)[:10],
            },
        )
    )

    mismatched = [
        u["retrieval_unit_id"]
        for u in units
        if u["evidence_text"]
        != (
            upstream_units[u["retrieval_unit_id"]].get(u["citability"]["citable_view"]) or ""
        )
    ]
    gates.append(
        Gate(
            "P3-B2",
            "evidence_text is byte-identical to the declared Phase 2 citable view",
            not mismatched,
            detail={"mismatched": mismatched[:10], "count": len(mismatched)},
        )
    )

    bad_citable = [
        u["retrieval_unit_id"]
        for u in units
        if u["citability"]["direct"]
        and not (
            u["authority"] == "source"
            and u["evidence_text"]
            and u["citability"]["is_semantic_evidence"]
            and any(
                link["resolves_to"] in ("phase2_entity", "phase1_block")
                for link in u["source_links"]
            )
        )
    ]
    gates.append(
        Gate(
            "P3-B3",
            "every directly citable unit has source authority, evidence text, semantic-evidence "
            "status and at least one resolvable source link",
            not bad_citable,
            detail={"citable": sum(1 for u in units if u["citability"]["direct"]), "offending": bad_citable[:10]},
        )
    )

    leaked_blocks = [
        u["retrieval_unit_id"]
        for u in units
        if not u["citability"]["is_semantic_evidence"]
        and any(u["channels"][c] for c in ("exact", "bm25", "dense", "evidence"))
    ]
    gates.append(
        Gate(
            "P3-B4",
            "a block with is_semantic_evidence=false enters no search or evidence channel",
            not leaked_blocks,
            detail={
                "non_semantic_blocks": sum(1 for u in units if not u["citability"]["is_semantic_evidence"]),
                "offending": leaked_blocks[:10],
            },
        )
    )

    citable_enrichment = [u["retrieval_unit_id"] for u in units if u["enrichment"]["citable"]]
    auto_common = [
        u["retrieval_unit_id"]
        for u in units
        if u["applicability"]["scope"] == "COMMON"
        and upstream_units[u["retrieval_unit_id"]].get("applicability_scope") != "COMMON"
    ]
    gates.append(
        Gate(
            "P3-B5",
            "enrichment is never citable and applicability is never rewritten to COMMON",
            not citable_enrichment and not auto_common,
            detail={"citable_enrichment": citable_enrichment[:10], "auto_common": auto_common[:10]},
        )
    )

    # -- C: graphs ---------------------------------------------------------
    dup_nodes = len(nodes) - len(node_ids)
    dup_edges = len(edges) - len({e["edge_id"] for e in edges})
    dangling = [e["edge_id"] for e in edges if e["src"] not in node_ids or e["dst"] not in node_ids]
    gates.append(
        Gate(
            "P3-C1",
            "the detailed graph has unique node ids, unique edge ids and zero dangling edges",
            dup_nodes == 0 and dup_edges == 0 and not dangling,
            detail={
                "nodes": len(nodes),
                "edges": len(edges),
                "duplicate_nodes": dup_nodes,
                "duplicate_edges": dup_edges,
                "dangling": dangling[:10],
            },
        )
    )

    approved_streams = set(inputs_mod.STREAM_PERMISSIONS)
    contaminated = sorted(
        {
            e["provenance"]["origin_stream"]
            for e in edges
            if e["provenance"]["origin_stream"] not in approved_streams
        }
        | {
            n["provenance"]["origin_stream"]
            for n in nodes
            if n["provenance"]["origin_stream"] not in approved_streams
        }
    )
    gates.append(
        Gate(
            "P3-C2",
            "every node and edge originates in an approved stream: no proposal, rejected, "
            "unresolved, conflict or raw-response record became a fact",
            not contaminated,
            detail={"unapproved_origin_streams": contaminated},
        )
    )

    semantic_edges = [e for e in edges if e["authority"] == "verified_semantic"]
    untyped = [
        e["edge_id"]
        for e in semantic_edges
        if not e.get("directed") or not e.get("relation") or not e.get("evidence_refs") and e["relation"] not in ("ASSERTED_IN", "EVIDENCED_BY", "CONDITIONS")
    ]
    gates.append(
        Gate(
            "P3-C3",
            "verified semantic relations are typed, directed and carry their support evidence",
            not untyped,
            detail={"semantic_edges": len(semantic_edges), "offending": untyped[:10]},
        )
    )

    expandable_mentions = [
        e["edge_id"] for e in edges if e["relation"] in cfg.non_expandable_relations and e["expandable_by_default"]
    ]
    gates.append(
        Gate(
            "P3-C4",
            "co-occurrence relations are marked non-expanding",
            not expandable_mentions,
            detail={
                "non_expandable_relations": list(cfg.non_expandable_relations),
                "offending": expandable_mentions[:10],
            },
        )
    )

    shared = sorted(ov_ids & node_ids)
    gates.append(
        Gate(
            "P3-C5",
            "overview node ids are disjoint from detailed node ids",
            not shared,
            detail={"overview_nodes": len(ov_nodes), "shared": shared[:10]},
        )
    )

    bad_link_targets = [l["link_id"] for l in ov_links if l["detail_node_id"] not in node_ids]
    bad_link_sources = [l["link_id"] for l in ov_links if l["overview_node_id"] not in ov_ids]
    gates.append(
        Gate(
            "P3-C6",
            "every overview->detail link resolves at both ends",
            not bad_link_targets and not bad_link_sources,
            detail={
                "links": len(ov_links),
                "bad_targets": bad_link_targets[:10],
                "bad_sources": bad_link_sources[:10],
            },
        )
    )

    # Coarse-to-fine reachability: every overview node must reach a citable
    # retrieval unit, directly or through one internal overview hop.
    direct: dict[str, set[str]] = {}
    for l in ov_links:
        direct.setdefault(l["overview_node_id"], set()).add(l["detail_node_id"])
    internal: dict[str, set[str]] = {}
    for e in ov_edges:
        internal.setdefault(e["src"], set()).add(e["dst"])
    citable_units = {u["retrieval_unit_id"] for u in units if u["citability"]["direct"]}
    unreachable = []
    for n in ov_nodes:
        reach = set(direct.get(n["node_id"], ()))
        for nxt in internal.get(n["node_id"], ()):
            reach |= direct.get(nxt, set())
        if not (reach & citable_units):
            unreachable.append(n["node_id"])
    gates.append(
        Gate(
            "P3-C7",
            "every overview node reaches a directly citable retrieval unit within one internal hop",
            not unreachable,
            detail={"overview_nodes": len(ov_nodes), "unreachable": unreachable[:10]},
        )
    )

    fact_keys: dict[str, int] = {}
    for e in edges:
        fact_keys[e["logical_fact_key"]] = fact_keys.get(e["logical_fact_key"], 0) + 1
    corroborated = sum(1 for v in fact_keys.values() if v > 1)
    gates.append(
        Gate(
            "P3-C8",
            "duplicate logical facts are retained under separate authorities, not collapsed",
            corroborated > 0 and all(e.get("logical_fact_key") for e in edges),
            critical=False,
            detail={
                "distinct_logical_facts": len(fact_keys),
                "facts_with_two_or_more_authorities": corroborated,
            },
        )
    )

    # -- D: exact ----------------------------------------------------------
    index = exact["index"]
    all_targets = {m["document_id"] for v in index.values() for m in v}
    unresolvable = sorted(all_targets - unit_id_set - ov_ids)
    gates.append(
        Gate(
            "P3-D1",
            "every exact match resolves to a retrieval unit or an overview node",
            not unresolvable,
            detail={"keys": len(index), "targets": len(all_targets), "unresolvable": unresolvable[:10]},
        )
    )

    non_list = [k for k, v in index.items() if not isinstance(v, list)]
    ambiguous = {k: v for k, v in index.items() if len({m["document_id"] for m in v}) > 1}
    gates.append(
        Gate(
            "P3-D2",
            "ambiguity is retained: every key maps to a list and multi-target keys survive",
            not non_list and len(ambiguous) > 0,
            detail={"ambiguous_keys": len(ambiguous), "non_list_keys": non_list[:10]},
        )
    )

    # Round-trip: probe one surface per key class through the index's own
    # recorded normalisation policy.
    from phase3.exact_index import lookup

    probes: list[dict[str, Any]] = []
    seen_classes: set[str] = set()
    for u in units:
        for s in u["exact_surfaces"]:
            if s["key_class"] in seen_classes:
                continue
            seen_classes.add(s["key_class"])
            hits = lookup(exact, s["surface"], s["key_class"])
            probes.append(
                {
                    "key_class": s["key_class"],
                    "surface": s["surface"],
                    "found": any(m["document_id"] == u["retrieval_unit_id"] for m in hits),
                }
            )
    gates.append(
        Gate(
            "P3-D3",
            "one surface per key class round-trips through normalisation back to its own document",
            all(p["found"] for p in probes),
            detail={"probes": len(probes), "failures": [p for p in probes if not p["found"]]},
        )
    )

    # -- E: BM25 -----------------------------------------------------------
    from phase3 import bm25_index

    protected = bm25_index.protected_token_report()
    normative = bm25_index.normative_token_report()
    gates.append(
        Gate(
            "P3-E1",
            "technical identifiers survive tokenization as whole tokens",
            protected["all_preserved"],
            detail={"probes": [p["probe"] for p in protected["probes"] if not p["whole_token_present"]]},
        )
    )
    gates.append(
        Gate(
            "P3-E2",
            "normative operators are not removed as stopwords",
            normative["all_preserved"] and not params["stemming"] and not params["stopwords"],
            detail={"stemming": params["stemming"], "stopwords": params["stopwords"]},
        )
    )

    bad_lengths = [
        r["document_id"]
        for r in corpus
        if r["length"] != sum(c["weight"] * c["terms"] for c in r["composition"])
    ]
    gates.append(
        Gate(
            "P3-E3",
            "each corpus document's weighted length equals the sum of weight x field terms",
            not bad_lengths,
            detail={"documents": len(corpus), "offending": bad_lengths[:10]},
        )
    )

    corpus_targets = {r["document_id"] for r in corpus}
    gates.append(
        Gate(
            "P3-E4",
            "every BM25 document is a retrieval unit or an overview node, and partitions are separate",
            not (corpus_targets - unit_id_set - ov_ids)
            and set(params["partitions"]) == {r["partition"] for r in corpus},
            detail={
                "partitions": sorted(params["partitions"]),
                "unknown": sorted(corpus_targets - unit_id_set - ov_ids)[:10],
            },
        )
    )

    oracle_results: dict[str, Any] = {}
    if bm25_index.bm25s_available():
        for name in sorted(params["partitions"]):
            rows = [r for r in corpus if r["partition"] == name]
            oracle_results[name] = bm25_index.oracle_check(
                rows, root / f"bm25/index/{name}", cfg
            )
        agrees = all(v.get("agrees") for v in oracle_results.values())
    else:
        agrees = False
    gates.append(
        Gate(
            "P3-E5",
            "the materialised bm25s index reproduces the reference formula's scores "
            "(recomputed here, not read from a manifest)",
            agrees,
            critical=bm25_index.bm25s_available(),
            detail=oracle_results or {"reason": "bm25s is not installed"},
        )
    )

    # -- F: embeddings and vectors ----------------------------------------
    matrix_path = root / "embeddings/embeddings.npy"
    rows_path = root / "embeddings/rows.jsonl"
    contract_path = root / "embeddings/model_contract.json"
    if matrix_path.is_file() and rows_path.is_file() and contract_path.is_file():
        import numpy as np

        matrix = np.load(matrix_path)
        rows = read_jsonl(rows_path)
        contract = read_json(contract_path)
        row_ids = [r["document_id"] for r in rows]
        gates.append(
            Gate(
                "P3-F1",
                "embedding rows are unique, ordered by document id, and match the matrix shape",
                len(rows) == matrix.shape[0]
                and len(set(row_ids)) == len(row_ids)
                and row_ids == sorted(row_ids),
                detail={"rows": len(rows), "matrix": list(matrix.shape)},
            )
        )
        norms = np.linalg.norm(matrix, axis=1)
        gates.append(
            Gate(
                "P3-F2",
                "vectors are finite, L2-normalised, float32 and C-contiguous",
                bool(np.isfinite(matrix).all())
                and float(np.max(np.abs(norms - 1.0))) <= 1e-3
                and matrix.dtype == np.float32
                and matrix.flags["C_CONTIGUOUS"],
                detail={
                    "dtype": str(matrix.dtype),
                    "norm_min": float(norms.min()),
                    "norm_max": float(norms.max()),
                },
            )
        )
        gates.append(
            Gate(
                "P3-F3",
                "the matrix dimension equals the configured contract dimension "
                "(compared with config, not with a field copied from the matrix)",
                int(matrix.shape[1]) == cfg.embedding.dimension,
                detail={"matrix": int(matrix.shape[1]), "configured": cfg.embedding.dimension},
            )
        )
        gates.append(
            Gate(
                "P3-F4",
                "no document was truncated: the maximum measured length is within the ceiling",
                contract["measurement"]["over_limit"] == 0
                and contract["measurement"]["tokens_max"] <= cfg.embedding.max_tokens,
                detail=contract["measurement"],
            )
        )
        from phase3.embeddings import ExactVectorIndex

        probe = ExactVectorIndex(matrix, rows).self_neighbour_probe()
        gates.append(
            Gate(
                "P3-F5",
                "every probed row is its own nearest neighbour: the row map and the matrix agree",
                probe["all_self_top1"],
                detail=probe,
            )
        )
        gates.append(
            Gate(
                "P3-F6",
                "the matrix was produced by the pinned model, not by a test encoder, "
                "and the revision is pinned",
                contract["encoder_kind"] == "model" and bool(contract["contract"]["revision"]),
                detail={
                    "encoder_kind": contract["encoder_kind"],
                    "model_id": contract["contract"]["model_id"],
                    "revision": contract["contract"]["revision"],
                },
            )
        )
    else:
        gates.append(
            Gate(
                "P3-F1",
                "the embedding artifacts exist",
                False,
                detail={"reason": "embeddings/ has not been built"},
            )
        )

    # -- reproducibility ---------------------------------------------------
    leaks: list[dict[str, Any]] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix not in (".json", ".jsonl"):
            continue
        found = scan_for_machine_values(path.read_text(encoding="utf-8"), cfg.repo_root)
        if found:
            leaks.append({"artifact": path.relative_to(root).as_posix(), "found": found[:3]})
    gates.append(
        Gate(
            "P3-R1",
            "no canonical artifact records a home directory, temp path, host, SLURM variable "
            "or the repository root",
            not leaks,
            detail={"offending": leaks[:5]},
        )
    )

    gates.extend(boundary_gates(source_dir))

    critical_failures = [g.gate_id for g in gates if g.critical and not g.passed]
    return {
        "gates": [g.as_dict() for g in gates],
        "total": len(gates),
        "passed": sum(1 for g in gates if g.passed),
        "failed": sum(1 for g in gates if not g.passed),
        "critical_failures": critical_failures,
        "phase3_complete": not critical_failures,
    }
