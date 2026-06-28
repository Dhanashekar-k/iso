#!/usr/bin/env python3
"""Phase 2 orchestrator: .md + Phase 1 outputs + FSMs -> unified protocol graph.

Deterministic-first (Stages A-E, G structural), then bounded LLM dependency
edges (Stage F), then assemble + per-mode projections + validation (G/H).
Thin by design: real logic lives in schemas / loaders / extract / enrich / build.
"""
from __future__ import annotations

import argparse
import re
from collections import Counter
from pathlib import Path
from typing import Any, Optional, Sequence

try:
    import grag_config as gc  # type: ignore
except ImportError:  # running from outside the repo root
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import grag_config as gc  # type: ignore

try:
    from . import schemas as S
    from .loaders import Phase1Graph, FSMStore, write_jsonl, write_json
    from . import extract, enrich, build
    from .prompts import DEPENDENCY_PROMPT
    from .llm_client import build_client
except ImportError:  # allow running as a script
    import schemas as S  # type: ignore
    from loaders import Phase1Graph, FSMStore, write_jsonl, write_json  # type: ignore
    import extract, enrich, build  # type: ignore
    from prompts import DEPENDENCY_PROMPT  # type: ignore
    from llm_client import build_client  # type: ignore


def _log(quiet: bool, msg: str) -> None:
    if not quiet:
        print(msg, flush=True)


# Hardcoded fallbacks (lowest precedence). Everything else comes from, in order:
#   CLI flag  >  environment (.env)  >  config.yaml  >  these.
_LLM_DEFAULTS = {"provider": "server", "timeout": 240, "concurrency": 1}


def run(phase1_root: Path, md_path: Path, fsm_dir: Optional[Path], output_root: Path,
        *, client: Any = None, quiet: bool = False, llm_limit: Optional[int] = None,
        llm_concurrency: int = 1) -> dict[str, Any]:
    output_root.mkdir(parents=True, exist_ok=True)

    _log(quiet, "[P2] Loading Phase 1 graph + FSMs...")
    graph = Phase1Graph(phase1_root)
    fsm = FSMStore(fsm_dir)
    _log(quiet, f"[P2] {fsm.summary() if fsm.loaded else 'no FSMs'}")

    # Stage B + C
    _log(quiet, "[P2] Extracting requirements (B) and tagging modes (C)...")
    requirements = extract.extract_requirements(md_path, graph)
    extract.assign_requirement_modes(requirements, graph, fsm)
    extracted_ids = {r["id"] for r in requirements}

    # Ensure FSM-referenced requirements exist as nodes (surface extraction gaps)
    fsm_req_modes = fsm.requirement_modes()
    for rid, modes in fsm_req_modes.items():
        if rid not in extracted_ids:
            num = rid.replace("V2G20-", "")
            requirements.append({
                "id": rid, "node_id": S.req_id(num), "full_body": "",
                "normative_blocks": [], "informative_blocks": [], "section_id": None,
                "source_chunk_ids": [], "inline_refs": [],
                **S.mode_block(modes, ["fsm_membership"], False),
                "fsm_ref_only": True,
            })
            extracted_ids.add(rid)

    # Stage E + D
    _log(quiet, "[P2] Extracting protocol nodes (E) and FSM transition graph (D)...")
    protocol = extract.extract_protocol_nodes(graph, fsm, requirements)
    fsm_graph = enrich.build_fsm_graph(fsm)

    # Stage G structural
    _log(quiet, "[P2] Building structural layer...")
    struct_nodes, struct_edges = build.build_structural(graph, requirements)

    # assemble nodes first so edge endpoints can be checked
    node_groups = [struct_nodes, fsm_graph["state_nodes"], fsm_graph["transition_nodes"],
                   protocol["message_nodes"], protocol["field_nodes"],
                   protocol["timer_nodes"], protocol["response_code_nodes"]]
    nodes, _ = build.assemble(node_groups, [])
    node_ids = {n["node_id"] for n in nodes}
    node_modes = {n["node_id"]: n.get("modes", ["COMMON"]) for n in nodes}
    message_names = {n["source_name"]: n["node_id"]
                     for n in protocol["message_nodes"] if n.get("source_name")}
    timer_names = {n["source_name"]: n["node_id"]
                   for n in protocol["timer_nodes"] if n.get("source_name")}

    # Stage F
    _log(quiet, "[P2] Building dependency edges (F)...")
    ref_edges = enrich.deterministic_reference_edges(requirements, node_ids)
    llm_accepted: list[dict[str, Any]] = []
    llm_quarantined: list[dict[str, Any]] = []
    if client is not None:
        llm_reqs = requirements if not llm_limit else requirements[:llm_limit]
        _log(quiet, f"[P2] Calling LLM for dependency classification "
                    f"({len(llm_reqs)}{' (LIMITED PILOT)' if llm_limit else ''} requirements, "
                    f"concurrency={llm_concurrency})...")
        llm_accepted, llm_quarantined = enrich.llm_dependency_edges(
            llm_reqs, node_ids, node_modes, message_names, timer_names,
            client, DEPENDENCY_PROMPT, verbose=not quiet, max_workers=llm_concurrency)
        _log(quiet, f"[P2] LLM edges: {len(llm_accepted)} accepted, {len(llm_quarantined)} quarantined")

    # assemble final
    edge_groups = [struct_edges, fsm_graph["fsm_edges"], protocol["protocol_edges"],
                   ref_edges, llm_accepted]
    nodes, edges = build.assemble(node_groups, edge_groups)

    # mention index (outside the graph)
    mention_index = build.build_mention_index(graph, set(message_names))

    # projections + validation
    _log(quiet, "[P2] Projecting per-mode graphs and validating...")
    md_text = Path(md_path).read_text(encoding="utf-8")
    expected = len([1 for ln in md_text.splitlines() if re.match(r"^\s*#*\s*\[V2G20-\d{1,4}\]", ln)])
    report = build.validate(nodes, edges, requirements, fsm, expected)

    # write outputs
    write_jsonl(output_root / "phase2_unified_nodes.jsonl", nodes, unique_key="node_id")
    write_jsonl(output_root / "phase2_unified_edges.jsonl", edges)
    write_jsonl(output_root / "requirements.jsonl", requirements, unique_key="node_id")
    write_jsonl(output_root / "quarantined_edges.jsonl", llm_quarantined)
    write_json(output_root / "mention_index.json", mention_index)
    write_json(output_root / "phase2_validation_report.json", report)
    for mode in S.MODE_MARKERS:
        pn, pe = build.project(nodes, edges, mode)
        write_jsonl(output_root / f"graph_{mode}_nodes.jsonl", pn, unique_key="node_id")
        write_jsonl(output_root / f"graph_{mode}_edges.jsonl", pe)

    manifest = {
        "phase": 2, "version": "graph_v3_layered",
        "inputs": {"phase1_root": str(phase1_root), "md": str(md_path),
                   "fsm_dir": str(fsm_dir) if fsm_dir else None},
        "fsm": fsm.summary() if fsm.loaded else None,
        "counts": {
            "requirements": len(requirements),
            "nodes": len(nodes), "edges": len(edges),
            "node_types": dict(Counter(n["node_type"] for n in nodes)),
            "edge_types": dict(Counter(e["type"] for e in edges)),
            "edges_by_layer": dict(Counter(e.get("layer") for e in edges)),
            "llm_accepted": len(llm_accepted), "llm_quarantined": len(llm_quarantined),
        },
        "validation_pass": report["_summary"]["all_pass"],
    }
    write_json(output_root / "manifest.json", manifest)
    return manifest


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Phase 2 v3: layered protocol graph construction.")
    p.add_argument("--config", type=Path, default=None,
                   help="Project config.yaml. Auto-discovered from the cwd upward if "
                        "omitted. Precedence: CLI flag > .env > config.yaml > default.")
    # Paths default to None: supplied by config.yaml's [phase2] section unless
    # overridden here. Resolved in main().
    p.add_argument("--phase1-root", type=Path, default=None)
    p.add_argument("--md", type=Path, default=None, help="stitched source .md")
    p.add_argument("--fsm-dir", type=Path, default=None, help="dir of *_sequence.json (4 modes)")
    p.add_argument("--output-root", type=Path, default=None)
    p.add_argument("--quiet", action="store_true")
    p.add_argument("--limit", type=int, default=None,
                   help="Pilot: only run the LLM on the first N requirements "
                        "(structural graph still built from all). Measure speed before the full run.")
    # LLM enrichment is ON by default. --disable-llm builds a deterministic-only
    # graph (escape hatch for an unavailable server or structural testing).
    # Configurable settings default to None so CLI > env > config > default
    # precedence can distinguish "user passed it" from "fell back". Resolved in main().
    p.add_argument("--disable-llm", action="store_true")
    p.add_argument("--llm-provider", choices=["server", "openai"], default=None)
    p.add_argument("--llm-api-base", type=str, default=None)
    p.add_argument("--llm-api-key", type=str, default=None,
                   help="Usually omitted; loaded from .env (OPENAI_API_KEY).")
    p.add_argument("--llm-model", type=str, default=None)
    p.add_argument("--llm-timeout", type=int, default=None)
    p.add_argument("--llm-concurrency", type=int, default=None,
                   help="Number of requirements classified concurrently (in-flight "
                        "requests for the server to batch). Sizes both the thread pool "
                        "and the HTTP connection pool. 1 = sequential. Try 16-64 on a "
                        "batching server (vLLM/TGI); tune to your GPU memory.")
    return p


def main(argv: Optional[Sequence[str]] = None) -> None:
    args = build_arg_parser().parse_args(argv)

    gc.load_env()                       # .env secrets (OPENAI_API_KEY) into os.environ
    cfg = gc.load_config(args.config)   # project config.yaml (auto-discovered)
    llm_cfg = gc.section(cfg, "llm")
    p2 = gc.section(cfg, "phase2")

    # LLM settings: CLI > .env (secret only) > config > default. Non-secret values
    # are NOT read from OPENAI_* env, so the project-wide .env (OPENAI_MODEL=gpt-4o-mini
    # for the LangChain side) cannot silently override this run's model/endpoint.
    provider = gc.pick(args.llm_provider, None, llm_cfg.get("provider"), _LLM_DEFAULTS["provider"])
    api_base = gc.pick(args.llm_api_base, None, llm_cfg.get("api_base"), None)
    api_key = gc.pick(args.llm_api_key, "OPENAI_API_KEY", None, "EMPTY")
    model = gc.pick(args.llm_model, None, llm_cfg.get("model"), None)
    timeout = int(gc.pick(args.llm_timeout, None, llm_cfg.get("timeout"), _LLM_DEFAULTS["timeout"]))
    concurrency = int(gc.pick(args.llm_concurrency, None, llm_cfg.get("concurrency"),
                              _LLM_DEFAULTS["concurrency"]))

    # Paths: CLI value resolved against cwd; config value against the config dir.
    def path_arg(cli_val: Optional[Path], cfg_key: str) -> Optional[Path]:
        if cli_val is not None:
            return cli_val.resolve()
        return gc.resolve_path(cfg, p2.get(cfg_key))

    phase1_root = path_arg(args.phase1_root, "phase1_root")
    md_path = path_arg(args.md, "md")
    fsm_dir = path_arg(args.fsm_dir, "fsm_dir")
    output_root = path_arg(args.output_root, "output_root")
    limit = args.limit if args.limit is not None else p2.get("limit")

    missing = [n for n, v in (("phase1_root", phase1_root), ("md", md_path),
                              ("output_root", output_root)) if v is None]
    if missing:
        raise SystemExit(f"[P2] missing required path(s): {', '.join(missing)} "
                         f"(set them in config.yaml [phase2] or pass --{missing[0].replace('_', '-')}).")

    client = None
    if args.disable_llm:
        print("[P2] WARNING: --disable-llm set; building deterministic graph only "
              "(no LLM dependency enrichment).", flush=True)
    else:
        # Mandatory by default. build_client (server provider) discovers the model
        # now, so an unreachable endpoint fails fast here rather than mid-run.
        client = build_client(provider, api_base=api_base, api_key=api_key,
                              model=model, timeout=timeout, concurrency=concurrency)
    manifest = run(phase1_root, md_path,
                   fsm_dir if fsm_dir else None,
                   output_root, client=client, quiet=args.quiet,
                   llm_limit=limit, llm_concurrency=concurrency)
    import json
    print(json.dumps(manifest, indent=2), flush=True)


if __name__ == "__main__":
    main()
