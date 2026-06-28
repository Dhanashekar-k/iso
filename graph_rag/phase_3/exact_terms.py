#!/usr/bin/env python3
"""Phase 3 - Stage 3.3: exact-term dictionaries.

Structured tokens (requirement IDs, message names, timer names, modes) must
resolve DETERMINISTICALLY, never through similarity. If the subquery names
`V2G20-2320` or `SessionSetupReq`, that node is a guaranteed seed regardless of
any embedding score. This stage harvests those tokens from the Phase 2 nodes and
writes plain lookup maps. It is a dictionary, not a ranker.

CPU-only, no external services. Run:
    python -m phase_3.exact_terms --phase2-root phase2_full
"""
from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable, Optional, Sequence

try:
    import grag_config as gc  # type: ignore
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import grag_config as gc  # type: ignore

REQ_ID_RE = re.compile(r"\bV2G20-\d{1,4}\b", re.IGNORECASE)
MODES = ("AC", "DC", "WPT", "ACDP", "COMMON")


def _read_jsonl(path: Path) -> Iterable[dict[str, Any]]:
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                yield json.loads(line)


def build(phase2_root: Path) -> dict[str, Any]:
    nodes_path = phase2_root / "phase2_unified_nodes.jsonl"
    if not nodes_path.is_file():
        raise SystemExit(f"[P3.3] missing {nodes_path} - run Phase 2 first.")

    requirement_id: dict[str, str] = {}            # "V2G20-2320" -> node_id
    message_name: dict[str, str] = {}              # "SessionSetupReq" -> node_id
    timer_name: dict[str, str] = {}                # "V2G_SECCSequenceTimeout" -> node_id
    state_name: dict[str, list[str]] = defaultdict(list)  # "SessionSetup" -> [state node_ids] (per mode)

    for n in _read_jsonl(nodes_path):
        t = n["node_type"]
        nid = n["node_id"]
        if t == "requirement":
            # name is the bare id "V2G20-2320"; node_id is "requirement:V2G20-2320"
            requirement_id[str(n.get("name", "")).upper()] = nid
        elif t == "message":
            sn = n.get("source_name") or n.get("name")
            if sn:
                message_name[sn] = nid
        elif t == "timer":
            sn = n.get("source_name") or n.get("name")
            if sn:
                timer_name[sn] = nid
        elif t == "state":
            sn = n.get("source_name") or n.get("name")
            if sn:
                state_name[sn].append(nid)

    return {
        "requirement_id": requirement_id,
        "message_name": message_name,
        "timer_name": timer_name,
        "state_name": {k: v for k, v in state_name.items()},
        "modes": list(MODES),
        "_counts": {
            "requirement_id": len(requirement_id),
            "message_name": len(message_name),
            "timer_name": len(timer_name),
            "state_name": len(state_name),
        },
    }


def extract_terms(query: str, terms: dict[str, Any]) -> dict[str, Any]:
    """Resolve structured tokens in a query to guaranteed-seed node_ids.

    Returns the matched ids/names and the resulting node_ids, plus any mode
    mentioned (used as a payload filter, not a seed).
    """
    seeds: list[str] = []
    matched: dict[str, list[str]] = {"requirement_id": [], "message_name": [],
                                     "timer_name": [], "state_name": []}

    for rid in REQ_ID_RE.findall(query):
        nid = terms["requirement_id"].get(rid.upper())
        if nid:
            seeds.append(nid); matched["requirement_id"].append(rid.upper())

    # message / timer names: whole-word match against the known vocabularies
    for name, nid in terms["message_name"].items():
        if re.search(rf"\b{re.escape(name)}\b", query):
            seeds.append(nid); matched["message_name"].append(name)
    for name, nid in terms["timer_name"].items():
        if re.search(rf"\b{re.escape(name)}\b", query):
            seeds.append(nid); matched["timer_name"].append(name)
    for name, nids in terms["state_name"].items():
        if re.search(rf"\b{re.escape(name)}\b", query):
            seeds.extend(nids); matched["state_name"].append(name)

    # mode (a filter, not a seed). Whole-word, case-sensitive on the canonical tag.
    mode = None
    for m in ("ACDP", "WPT", "AC", "DC"):   # ACDP/WPT before AC/DC to avoid partials
        if re.search(rf"\b{m}\b", query):
            mode = m; break

    # de-dup seeds, preserve order
    seen: set[str] = set()
    seeds = [s for s in seeds if not (s in seen or seen.add(s))]
    return {"seeds": seeds, "matched": matched, "mode": mode}


def run(phase2_root: Path, out_dir: Path) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    terms = build(phase2_root)
    (out_dir / "exact_terms.json").write_text(
        json.dumps(terms, indent=2, ensure_ascii=False), encoding="utf-8")
    return terms


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Phase 3 Stage 3.3: exact-term dictionaries.")
    p.add_argument("--config", type=Path, default=None)
    p.add_argument("--phase2-root", type=Path, default=None)
    p.add_argument("--out-dir", type=Path, default=None, help="defaults to phase3 corpus_out")
    return p


def main(argv: Optional[Sequence[str]] = None) -> None:
    args = build_arg_parser().parse_args(argv)
    cfg = gc.load_config(args.config)
    p3 = gc.section(cfg, "phase3")
    phase2_root = args.phase2_root.resolve() if args.phase2_root else gc.resolve_path(cfg, p3.get("phase2_root"))
    out_dir = args.out_dir.resolve() if args.out_dir else gc.resolve_path(cfg, p3.get("corpus_out"))
    if phase2_root is None or out_dir is None:
        raise SystemExit("[P3.3] need phase2_root and corpus_out (config.yaml [phase3] or CLI).")
    terms = run(phase2_root, out_dir)
    print(json.dumps(terms["_counts"], indent=2))
    print(f"[P3.3] Wrote exact_terms.json to {out_dir}")


if __name__ == "__main__":
    main()
