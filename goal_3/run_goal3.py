#!/usr/bin/env python3
"""Goal 3 CLI — evidence-grounded textual Dolev-Yao candidate attack analysis.

One end-to-end run from EITHER a high-level attack query OR a CVE (ID or pasted
text) to a textual candidate-attack analysis for ISO 15118-20. No NuSMV.

Examples
--------
  # high-level query, all modes
  python run_goal3.py --query "downgrade attack during authentication"

  # high-level query, single mode
  python run_goal3.py --query "replay during authorization" --mode DC

  # CVE-seeded (web retrieval via Tavily; key from repo-root .env)
  python run_goal3.py --cve-id CVE-2025-12357 --mode AC

  # CVE-seeded from a pasted description (offline; no Tavily)
  python run_goal3.py --cve-text "$(cat some_cve.txt)" --query "session confusion"

Endpoint: set LLM_BASE_URL / LLM_API_KEY / LLM_MODEL in the environment. With no
endpoint set, the pipeline still runs (deterministic plan + graph-only retrieval
if the graph_rag index exists), but does not generate/evaluate hypotheses.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

# allow running as a script (python run_goal3.py) without installation
sys.path.insert(0, str(Path(__file__).resolve().parent))

from goal3 import config as CFG
from goal3.llm_client import LLMClient
from goal3.orchestrator import Orchestrator
from goal3.report import render_markdown


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Goal 3 — textual candidate attack analysis.")
    src = p.add_argument_group("input (provide --query and/or a CVE input)")
    src.add_argument("--query", default="", help="high-level attack query / objective")
    src.add_argument("--cve-id", default=None, help="CVE ID (web retrieval via Tavily)")
    src.add_argument("--cve-text", default=None, help="pasted CVE description (offline)")
    src.add_argument("--cve-file", default=None, help="path to a file with a CVE description")
    p.add_argument("--mode", default=None, choices=["AC", "DC", "WPT", "ACDP"],
                   help="restrict to a single mode (otherwise inferred / all modes)")
    p.add_argument("--config", default=None, type=Path, help="path to config.yaml")
    p.add_argument("--out-dir", default=None, help="override output directory")
    p.add_argument("--json", action="store_true", help="also print the raw JSON result")
    return p.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    CFG.load_env()
    cfg = CFG.load_config(args.config)

    cve_text = args.cve_text
    if args.cve_file:
        cve_text = Path(args.cve_file).read_text(encoding="utf-8")

    if not args.query and not args.cve_id and not cve_text:
        print("error: provide --query and/or --cve-id / --cve-text / --cve-file",
              file=sys.stderr)
        return 2

    settings = CFG.resolve_llm_settings(cfg)
    llm = LLMClient(settings)
    if not llm.configured:
        print("[warn] no LLM endpoint configured (LLM_BASE_URL/LLM_MODEL). Running "
              "plan + retrieval only; no hypotheses will be generated.", file=sys.stderr)

    orch = Orchestrator(cfg, llm)
    run = orch.run(user_query=args.query, cve_id=args.cve_id, cve_text=cve_text,
                   explicit_mode=args.mode)

    # outputs
    out_dir = Path(args.out_dir) if args.out_dir else CFG.resolve_path(
        cfg, CFG.section(cfg, "paths").get("output_dir", "outputs"))
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    label = (args.cve_id or (args.query[:40].strip() or "run")).replace(" ", "_")
    label = "".join(c for c in label if c.isalnum() or c in "._-") or "run"
    base = out_dir / f"{stamp}_{label}"

    md = render_markdown(run)
    md_path = base.with_suffix(".md")
    json_path = base.with_suffix(".json")
    md_path.write_text(md, encoding="utf-8")
    json_path.write_text(json.dumps(run.to_dict(), indent=2, ensure_ascii=False),
                         encoding="utf-8")

    print(md)
    print(f"\n[saved] {md_path}\n[saved] {json_path}")
    if args.json:
        print(json.dumps(run.to_dict(), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
