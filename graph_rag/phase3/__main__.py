"""The Phase 3 CLI.

::

    python -m phase3 analyze            # inspect inputs and config; builds nothing
    python -m phase3 build-cpu          # units, graphs, exact, BM25
    python -m phase3 build-embeddings   # the pinned model, the matrix, the row map
    python -m phase3 finalize           # validate, then write manifest + report
    python -m phase3 build              # build-cpu -> build-embeddings -> finalize
    python -m phase3 validate           # read-only; writes nothing
    python -m phase3 status             # what exists, what is missing

There is no ``query``, ``retrieve``, ``search`` or ``evaluate`` command, and gate
``P3-BND1`` fails the build if a module grows one.

One process, one build.  The previous CLI had 17 commands, five of which wrote
into a shared output tree from separate processes, which is why it needed a
build lock, per-target staging directories and a seven-manifest identity
hierarchy.  ``build-cpu`` writes a sibling ``.building`` tree and renames it, so
a killed build cannot leave a half-written publication behind.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import socket
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import phase3
from phase3 import (
    artifacts,
    bm25_index,
    config,
    detailed_graph,
    embeddings,
    exact_index,
    inputs,
    protocol_overview,
    units,
    validation,
)
from phase3.artifacts import OutputTree, artifact_set_digest, build_id, read_json, read_jsonl, sha256_file

#: The publication.  An explicit list, not a directory scan: the previous
#: implementation derived its artifact set by walking the tree and then needed
#: exclusion lists so a later stage would not move an earlier stage's digest.
CANONICAL_ARTIFACTS = (
    "units/units.jsonl",
    "detailed_graph/nodes.jsonl",
    "detailed_graph/edges.jsonl",
    "protocol_overview/nodes.jsonl",
    "protocol_overview/edges.jsonl",
    "protocol_overview/detail_links.jsonl",
    "exact/index.json",
    "bm25/corpus.jsonl",
    "bm25/params.json",
    "embeddings/embeddings.npy",
    "embeddings/rows.jsonl",
    "embeddings/model_contract.json",
    "validation_report.json",
)

#: Regenerated from the canonical artifacts; excluded from ``p3as1:``.
REBUILDABLE_PREFIXES = ("bm25/index/",)

#: Written by the build, never part of its identity.
NON_CANONICAL_ARTIFACTS = ("manifest.json", "build_report.json", "analysis_report.json")

CPU_ARTIFACTS = CANONICAL_ARTIFACTS[:9]
EMBEDDING_ARTIFACTS = CANONICAL_ARTIFACTS[9:12]


class Phase3Error(RuntimeError):
    """A controlled failure: a missing prerequisite or a broken contract."""


def _runtime_record(command: str, started: float) -> dict[str, Any]:
    """Non-canonical execution metadata.  Never enters an identity."""
    return {
        "command": command,
        "started_utc": datetime.fromtimestamp(started, tz=timezone.utc).isoformat(),
        "seconds": round(time.time() - started, 3),
        "host": socket.gethostname(),
        "platform": platform.platform(),
        "python": sys.version.split()[0],
        "cpu_count": os.cpu_count(),
    }


def _log(quiet: bool, message: str) -> None:
    if not quiet:
        print(message, flush=True)


# --------------------------------------------------------------------------
# build stages
# --------------------------------------------------------------------------


def _build_all_in_memory(cfg, quiet: bool) -> dict[str, Any]:
    _log(quiet, "A  loading and verifying upstream inputs")
    bundle = inputs.load(cfg)
    _log(quiet, f"   {bundle.census['units']} units, {bundle.census['entities']} entities, "
                f"{len(bundle.artifact_inventory)} upstream artifacts verified")

    _log(quiet, "B  building retrieval units")
    unit_out = units.build(cfg, bundle)

    _log(quiet, "C  building the detailed graph")
    graph_out = detailed_graph.build(cfg, bundle, unit_out["units"])
    _log(quiet, f"   {graph_out['report']['nodes']} nodes, {graph_out['report']['edges']} edges")

    _log(quiet, "C  building the protocol overview")
    overview_out = protocol_overview.build(cfg, bundle)
    _log(quiet, f"   {overview_out['report']['nodes']} nodes, "
                f"{overview_out['report']['internal_edges']} edges, "
                f"{overview_out['report']['detail_links']} detail links")

    _log(quiet, "D  building the exact index")
    exact_out = exact_index.build(cfg, unit_out["units"], overview_out["nodes"])
    _log(quiet, f"   {exact_out['report']['keys']} keys, {exact_out['report']['matches']} matches")

    _log(quiet, "D  building the BM25 corpus")
    bm25_out = bm25_index.build_corpus(cfg, unit_out["units"], overview_out["nodes"])
    _log(quiet, f"   {bm25_out['report']['documents']} documents, "
                f"{bm25_out['report']['weighted_terms']} weighted terms")

    problems = (
        [{"stage": "inputs", **p} for p in bundle.problems]
        + [{"stage": "units", **p} for p in unit_out["problems"]]
        + [{"stage": "detailed_graph", **p} for p in graph_out["problems"]]
        + [{"stage": "protocol_overview", **p} for p in overview_out["problems"]]
    )
    return {
        "bundle": bundle,
        "units": unit_out,
        "graph": graph_out,
        "overview": overview_out,
        "exact": exact_out,
        "bm25": bm25_out,
        "problems": problems,
    }


def cmd_analyze(cfg, args) -> int:
    started = time.time()
    built = _build_all_in_memory(cfg, args.quiet)
    bundle = built["bundle"]

    docs = embeddings.select_documents(cfg, built["units"]["units"], built["overview"]["nodes"])
    doc_report = embeddings.documents_report(docs)
    surrogate: dict[str, Any] = {"available": False}
    tokenizer_json = cfg.repo_root / "inputs/tokenizer/qwen3_next/tokenizer.json"
    if tokenizer_json.is_file():
        try:
            measurer = embeddings.SurrogateMeasurer(tokenizer_json)
            lengths = measurer.lengths([cfg.embedding.document_prefix + d["text"] for d in docs])
            surrogate = {
                "available": True,
                "warning": (
                    "SURROGATE measurement with the vendored Qwen BPE file. It is not the "
                    "embedding contract; build-embeddings measures with the loaded model's "
                    "own tokenizer at truncation=False and aborts on an oversized document."
                ),
                **measurer.identity,
                **embeddings.measure(lengths, cfg.embedding.max_tokens, [d["document_id"] for d in docs]),
            }
        except Exception as exc:  # pragma: no cover - optional dependency
            surrogate = {"available": False, "reason": str(exc)}

    report = {
        "kind": "phase3_analysis_report",
        "artifact_class": "non_canonical",
        "schema_version": phase3.SCHEMA_VERSION,
        "producer_version": phase3.PRODUCER_VERSION,
        "build_id": build_id(bundle.semantic_inputs(cfg)),
        "upstream_identities": bundle.identities,
        "upstream_artifact_inventory": bundle.artifact_inventory,
        "input_census": bundle.census,
        "phase1_topology_normalisation": bundle.topology_report,
        "enrichment": bundle.enrichment_report,
        "mentions": bundle.mention_report,
        "audit_only_streams": bundle.audit_counts,
        "units": built["units"]["report"],
        "detailed_graph": built["graph"]["report"],
        "protocol_overview": built["overview"]["report"],
        "exact_index": built["exact"]["report"],
        "bm25": built["bm25"]["report"],
        "embedding_documents": doc_report,
        "embedding_length_surrogate": surrogate,
        "problems": built["problems"],
        "runtime": _runtime_record("analyze", started),
    }
    target = Path(args.report) if args.report else cfg.output_root / "analysis_report.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(artifacts.pretty_json(report), encoding="utf-8")
    _log(args.quiet, f"\nanalysis written to {target}")
    _log(args.quiet, f"build id {report['build_id']}")
    if built["problems"]:
        _log(args.quiet, f"{len(built['problems'])} problem(s) reported")
    return 0


def cmd_build_cpu(cfg, args) -> int:
    started = time.time()
    built = _build_all_in_memory(cfg, args.quiet)
    bundle = built["bundle"]
    if built["problems"]:
        raise Phase3Error(
            f"refusing to publish with {len(built['problems'])} build problem(s): "
            f"{built['problems'][:5]}"
        )

    tree = OutputTree(cfg.output_root, cfg.repo_root).open()
    _log(args.quiet, "   writing artifacts")
    tree.write_jsonl("units/units.jsonl", built["units"]["units"])
    tree.write_jsonl("detailed_graph/nodes.jsonl", built["graph"]["nodes"])
    tree.write_jsonl("detailed_graph/edges.jsonl", built["graph"]["edges"])
    tree.write_jsonl("protocol_overview/nodes.jsonl", built["overview"]["nodes"])
    tree.write_jsonl("protocol_overview/edges.jsonl", built["overview"]["edges"])
    tree.write_jsonl("protocol_overview/detail_links.jsonl", built["overview"]["links"])
    tree.write_json("exact/index.json", built["exact"]["payload"])
    tree.write_jsonl("bm25/corpus.jsonl", built["bm25"]["corpus"])

    partitions = bm25_index.partitions_of(built["bm25"]["corpus"], cfg.bm25_separate_partitions)
    tree.write_json("bm25/params.json", bm25_index.params_payload(cfg, partitions))

    materialisation: dict[str, Any] = {}
    if cfg.bm25_materialise:
        for name, rows in partitions.items():
            target = tree.path(f"bm25/index/{name}")
            materialisation[name] = bm25_index.materialise(rows, target, cfg)
            tree.mark_rebuildable(f"bm25/index/{name}")
        _log(args.quiet, f"   bm25s cache: {materialisation}")

    build_report = {
        "kind": "phase3_build_report",
        "artifact_class": "non_canonical",
        "build_id": build_id(bundle.semantic_inputs(cfg)),
        "input_census": bundle.census,
        "phase1_topology_normalisation": bundle.topology_report,
        "enrichment": bundle.enrichment_report,
        "mentions": bundle.mention_report,
        "audit_only_streams": bundle.audit_counts,
        "units": built["units"]["report"],
        "detailed_graph": built["graph"]["report"],
        "protocol_overview": built["overview"]["report"],
        "exact_index": built["exact"]["report"],
        "bm25": {**built["bm25"]["report"], "materialisation": materialisation},
        "runtime": _runtime_record("build-cpu", started),
    }
    tree.write_json("build_report.json", build_report, canonical=False)
    root = tree.publish()
    _log(args.quiet, f"\npublished {root}")
    return 0


def cmd_build_embeddings(cfg, args) -> int:
    started = time.time()
    root = cfg.output_root
    for name in CPU_ARTIFACTS:
        if not (root / name).is_file():
            raise Phase3Error(f"missing prerequisite {name}; run `python -m phase3 build-cpu` first")

    unit_records = read_jsonl(root / "units/units.jsonl")
    overview_nodes = read_jsonl(root / "protocol_overview/nodes.jsonl")
    docs = embeddings.select_documents(cfg, unit_records, overview_nodes)
    _log(args.quiet, f"E  {len(docs)} embedding documents; loading "
                     f"{cfg.embedding.model_id}@{cfg.embedding.revision or '<unpinned>'}")

    encoder = embeddings.sentence_transformer_encoder(
        cfg, device=args.device, batch_size=args.batch_size
    )
    out = embeddings.build(cfg, docs, encoder=encoder, encoder_kind="model")

    staging = root / "embeddings.building"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    import numpy as np

    np.save(staging / "embeddings.npy", out["matrix"])
    (staging / "rows.jsonl").write_text(
        "".join(artifacts.canonical_json(r) + "\n" for r in out["rows"]), encoding="utf-8", newline="\n"
    )
    (staging / "model_contract.json").write_text(
        artifacts.pretty_json({**out["model_contract"], "runtime_execution": _runtime_record("build-embeddings", started)}),
        encoding="utf-8",
        newline="\n",
    )
    target = root / "embeddings"
    if target.exists():
        shutil.rmtree(target)
    staging.rename(target)
    _log(args.quiet, f"   wrote {out['matrix'].shape} float32 to {target}")
    return 0


def cmd_finalize(cfg, args) -> int:
    started = time.time()
    root = cfg.output_root
    missing = [n for n in CANONICAL_ARTIFACTS if n != "validation_report.json" and not (root / n).is_file()]
    if missing:
        raise Phase3Error(f"cannot finalize; missing canonical artifacts: {missing}")

    _log(args.quiet, "   re-verifying upstream and recomputing the build id")
    bundle = inputs.load(cfg)
    report = validation.validate_tree(
        cfg, root, source_dir=Path(__file__).resolve().parent, bundle=bundle
    )

    validation_report = {
        "kind": "phase3_validation_report",
        "schema_version": phase3.SCHEMA_VERSION,
        "producer_version": phase3.PRODUCER_VERSION,
        "build_id": build_id(bundle.semantic_inputs(cfg)),
        **report,
    }
    (root / "validation_report.json").write_text(
        artifacts.pretty_json(validation_report), encoding="utf-8", newline="\n"
    )

    digests = {name: sha256_file(root / name) for name in CANONICAL_ARTIFACTS}
    rebuildable = {}
    for prefix in REBUILDABLE_PREFIXES:
        base = root / prefix
        if base.exists():
            for path in sorted(base.rglob("*")):
                if path.is_file():
                    rebuildable[path.relative_to(root).as_posix()] = sha256_file(path)

    contract = read_json(root / "embeddings/model_contract.json")
    manifest = {
        "kind": "phase3_manifest",
        "schema_version": phase3.SCHEMA_VERSION,
        "producer_version": phase3.PRODUCER_VERSION,
        "build_id": validation_report["build_id"],
        "artifact_set_digest": artifact_set_digest(digests),
        "phase3_complete": report["phase3_complete"],
        "publishable": report["phase3_complete"] and contract["encoder_kind"] == "model",
        "upstream_identities": bundle.identities,
        "upstream_artifact_inventory": bundle.artifact_inventory,
        "semantic_config": cfg.semantic_payload(),
        "config_digest": cfg.config_digest(),
        "embedding_contract": contract["contract"],
        "embedding_runtime": contract.get("runtime"),
        "canonical_artifacts": {
            name: {
                "sha256": digests[name],
                "bytes": (root / name).stat().st_size,
                "records": sum(1 for _ in open(root / name, encoding="utf-8"))
                if name.endswith(".jsonl")
                else None,
            }
            for name in CANONICAL_ARTIFACTS
        },
        "rebuildable_artifacts": rebuildable,
        "non_canonical_artifacts": list(NON_CANONICAL_ARTIFACTS),
        "validation": {
            "gates": report["total"],
            "passed": report["passed"],
            "failed": report["failed"],
            "critical_failures": report["critical_failures"],
        },
        "runtime": _runtime_record("finalize", started),
    }
    (root / "manifest.json").write_text(artifacts.pretty_json(manifest), encoding="utf-8", newline="\n")

    _log(args.quiet, f"\n{report['passed']}/{report['total']} gates passed")
    if report["critical_failures"]:
        _log(args.quiet, f"CRITICAL FAILURES: {report['critical_failures']}")
    _log(args.quiet, f"build id            {manifest['build_id']}")
    _log(args.quiet, f"artifact set digest {manifest['artifact_set_digest']}")
    _log(args.quiet, f"phase3_complete     {manifest['phase3_complete']}")
    return 0 if report["phase3_complete"] else 1


def cmd_build(cfg, args) -> int:
    rc = cmd_build_cpu(cfg, args)
    if rc:
        return rc
    rc = cmd_build_embeddings(cfg, args)
    if rc:
        return rc
    return cmd_finalize(cfg, args)


def cmd_validate(cfg, args) -> int:
    """Read-only.  Writes nothing, so it can never bless what it inspects."""
    root = cfg.output_root
    if not (root / "units/units.jsonl").is_file():
        raise Phase3Error(f"no Phase 3 publication at {root}")
    report = validation.validate_tree(cfg, root, source_dir=Path(__file__).resolve().parent)
    for gate in report["gates"]:
        mark = "pass" if gate["passed"] else ("FAIL" if gate["critical"] else "warn")
        _log(args.quiet, f"  [{mark}] {gate['gate']:<10} {gate['description']}")
    _log(args.quiet, f"\n{report['passed']}/{report['total']} gates passed")
    if report["critical_failures"]:
        _log(args.quiet, f"critical failures: {report['critical_failures']}")
    if args.report:
        Path(args.report).write_text(artifacts.pretty_json(report), encoding="utf-8")
    return 0 if report["phase3_complete"] else 1


def cmd_status(cfg, args) -> int:
    root = cfg.output_root
    rows = []
    for name in CANONICAL_ARTIFACTS:
        path = root / name
        rows.append(
            {
                "artifact": name,
                "class": "canonical",
                "present": path.is_file(),
                "bytes": path.stat().st_size if path.is_file() else None,
            }
        )
    manifest_path = root / "manifest.json"
    manifest = read_json(manifest_path) if manifest_path.is_file() else None
    payload = {
        "output_root": artifacts.logical_path(root, cfg.repo_root),
        "artifacts": rows,
        "manifest_present": manifest is not None,
        "build_id": (manifest or {}).get("build_id"),
        "artifact_set_digest": (manifest or {}).get("artifact_set_digest"),
        "phase3_complete": (manifest or {}).get("phase3_complete"),
        "publishable": (manifest or {}).get("publishable"),
    }
    print(json.dumps(payload, indent=2))
    return 0


# --------------------------------------------------------------------------
# entry point
# --------------------------------------------------------------------------

COMMANDS = {
    "analyze": cmd_analyze,
    "build-cpu": cmd_build_cpu,
    "build-embeddings": cmd_build_embeddings,
    "finalize": cmd_finalize,
    "build": cmd_build,
    "validate": cmd_validate,
    "status": cmd_status,
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m phase3",
        description=(
            "Phase 3 builds and stores the retrieval substrate. It never answers a "
            "query: query understanding, traversal policy, fusion, ranking, reranking, "
            "evidence assembly and evaluation are Phase 4."
        ),
    )
    parser.add_argument("command", choices=sorted(COMMANDS))
    parser.add_argument("--config", default=None, help="path to config.yaml")
    parser.add_argument("--output-root", default=None, help="override phase3.output_root")
    parser.add_argument("--report", default=None, help="where to write a read-only report")
    parser.add_argument("--device", default=None, help="embedding device, e.g. cuda:0 (runtime only)")
    parser.add_argument("--batch-size", type=int, default=8, help="embedding batch size (runtime only)")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)

    try:
        cfg = config.load(args.config, output_root=args.output_root)
        return COMMANDS[args.command](cfg, args)
    except (
        config.ConfigError,
        inputs.InputContractError,
        embeddings.EmbeddingError,
        Phase3Error,
    ) as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
