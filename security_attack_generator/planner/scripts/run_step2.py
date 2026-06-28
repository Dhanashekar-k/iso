#!/usr/bin/env python3
"""
CLI entry point for Step 2 — Retrieval Evidence Bridge.

Takes a Step 1 planner JSON and the goal_rag Phase 3 index, then
produces a structured evidence bundle for the downstream attack generator.

Usage examples
--------------

# Using OpenAI API (reads OPENAI_API_KEY from .env):
python scripts/run_step2.py \
    --planner-json outputs/test.json \
    --phase3-script /path/to/goal_rag/run_phase3_shared.py \
    --index-root /path/to/goal_rag/phase3_index \
    --output-json outputs/step2_output.json \
    --verbose

# Using local vLLM server:
python scripts/run_step2.py \
    --planner-json outputs/test.json \
    --phase3-script /path/to/goal_rag/run_phase3_shared.py \
    --index-root /path/to/goal_rag/phase3_index \
    --api-base http://127.0.0.1:8000/v1 \
    --api-key EMPTY \
    --output-json outputs/step2_output.json \
    --verbose

# With custom protocol context:
python scripts/run_step2.py \
    --planner-json outputs/test.json \
    --phase3-script /path/to/goal_rag/run_phase3_shared.py \
    --index-root /path/to/goal_rag/phase3_index \
    --protocol-context /path/to/custom_protocol_context.json \
    --output-json outputs/step2_output.json \
    --verbose
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

# Allow running from the project root: `python scripts/run_step2.py ...`
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from goal3.llm_client import LLMClient, LLMConfig
from goal3.step2_evidence_bridge import Step2EvidenceBridge
from goal3.protocol_config import load_protocol_context


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Step 2: Retrieval Evidence Bridge — converts planner "
                    "output into graph-grounded evidence via Phase 3 Graph RAG."
    )

    # ── Required ──────────────────────────────────────────────────────
    p.add_argument(
        "--planner-json", required=True,
        help="Path to Step 1 planner JSON output.",
    )
    p.add_argument(
        "--phase3-script", required=True,
        help="Path to run_phase3_shared.py in the goal_rag codebase.",
    )
    p.add_argument(
        "--index-root", required=True,
        help="Path to the Phase 3 index directory (e.g. goal_rag/phase3_index).",
    )

    # ── LLM config (overrides .env) ───────────────────────────────────
    llm = p.add_argument_group("LLM configuration (overrides .env values)")
    llm.add_argument("--api-base", default=None,
                     help="OpenAI-compatible API base URL.")
    llm.add_argument("--api-key", default=None,
                     help="API key (or EMPTY for local vLLM).")
    llm.add_argument("--model", default=None,
                     help="Model name; auto-discovers for local servers.")
    llm.add_argument("--temperature", type=float, default=None)
    llm.add_argument("--max-tokens", type=int, default=None,
                     help="Default max tokens for LLM calls.")
    llm.add_argument("--json-mode", default=None, choices=["true", "false"],
                     help="Enable/disable JSON response format.")

    # ── Protocol context ──────────────────────────────────────────────
    p.add_argument(
        "--protocol-context", default=None,
        help="Path to a custom protocol_context.json. Uses the default if omitted.",
    )

    # ── Phase 3 search config ─────────────────────────────────────────
    p3 = p.add_argument_group("Phase 3 retrieval configuration")
    p3.add_argument("--python-executable", default=sys.executable,
                    help="Python interpreter for Phase 3 subprocess.")
    p3.add_argument("--device", default="cpu",
                    help="Device for Phase 3 embeddings (cpu/cuda).")
    p3.add_argument("--skip-dense", action="store_true",
                    help="Skip dense retrieval (BM25 + graph only).")
    p3.add_argument("--use-reranker", action="store_true",
                    help="Enable cross-encoder reranking.")
    p3.add_argument("--top-k", type=int, default=15,
                    help="Final results per Phase 3 search call.")
    p3.add_argument("--dense-k", type=int, default=40,
                    help="Dense retrieval depth.")
    p3.add_argument("--bm25-k", type=int, default=40,
                    help="BM25 retrieval depth.")
    p3.add_argument("--graph-seed-k", type=int, default=5,
                    help="Graph seed nodes for expansion.")

    # ── Reflection config ─────────────────────────────────────────────
    p.add_argument("--max-reflection-rounds", type=int, default=3,
                   help="Max self-reflection rounds for gap filling.")

    # ── Output config ─────────────────────────────────────────────────
    p.add_argument("--output-json", default=None,
                   help="Path to save the full evidence bundle JSON.")
    p.add_argument("--debug-dir", default=None,
                   help="Directory for per-component debug files.")
    p.add_argument("--verbose", action="store_true",
                   help="Print progress to stdout.")

    return p


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    # ── Logging ───────────────────────────────────────────────────────
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    )

    # ── Load planner JSON ─────────────────────────────────────────────
    planner_path = Path(args.planner_json).resolve()
    if not planner_path.exists():
        print(f"Error: planner JSON not found: {planner_path}", file=sys.stderr)
        sys.exit(1)

    with planner_path.open("r", encoding="utf-8") as f:
        planner_json = json.load(f)

    user_query = planner_json.get("raw_user_query", "")
    if not user_query:
        print("Error: planner JSON has no 'raw_user_query' field.", file=sys.stderr)
        sys.exit(1)

    # ── Build LLM config (CLI args override .env) ─────────────────────
    overrides = {}
    if args.api_base:
        overrides["base_url"] = args.api_base
    if args.api_key:
        overrides["api_key"] = args.api_key
    if args.model:
        overrides["model"] = args.model
    if args.temperature is not None:
        overrides["temperature"] = args.temperature
    if args.max_tokens is not None:
        overrides["max_tokens"] = args.max_tokens
    if args.json_mode is not None:
        overrides["json_mode"] = args.json_mode == "true"

    llm_config = LLMConfig.from_env(**overrides)
    llm = LLMClient(config=llm_config)

    # ── Load protocol context ─────────────────────────────────────────
    protocol_ctx = None
    if args.protocol_context:
        protocol_ctx = load_protocol_context(Path(args.protocol_context))

    # ── Build and run Step 2 ──────────────────────────────────────────
    debug_dir = Path(args.debug_dir).resolve() if args.debug_dir else None

    bridge = Step2EvidenceBridge(
        llm=llm,
        phase3_script=Path(args.phase3_script),
        index_root=Path(args.index_root),
        protocol_context=protocol_ctx,
        python=args.python_executable,
        top_k=args.top_k,
        dense_k=args.dense_k,
        bm25_k=args.bm25_k,
        graph_seed_k=args.graph_seed_k,
        skip_dense=args.skip_dense,
        use_reranker=args.use_reranker,
        device=args.device,
        max_reflection_rounds=args.max_reflection_rounds,
        verbose=args.verbose,
        debug_dir=debug_dir,
    )

    bundle = bridge.run(user_query=user_query, planner_json=planner_json)

    # ── Save output ───────────────────────────────────────────────────
    if args.output_json:
        out_path = Path(args.output_json).resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("w", encoding="utf-8") as f:
            json.dump(bundle, f, ensure_ascii=False, indent=2)
        print(f"\n[Step 2] Output saved to: {out_path}")
    else:
        # Print to stdout
        print(json.dumps(bundle, ensure_ascii=False, indent=2))

    # ── Summary ───────────────────────────────────────────────────────
    pool_info = bundle.get("evidence_pool", {})
    sufficiency = bundle.get("sufficiency_status", {})
    print(f"\n[Step 2] Summary:")
    print(f"  Evidence items: {pool_info.get('total', 0)}")
    print(f"  Requirement refs: {len(pool_info.get('requirement_refs', []))}")
    print(f"  Sufficient: {sufficiency.get('sufficient', False)}")
    print(f"  Confidence: {sufficiency.get('confidence', 0.0):.2f}")


if __name__ == "__main__":
    main()
