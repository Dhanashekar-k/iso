#!/usr/bin/env python3
"""Phase 3 - Stage 3.0: corpus assembly.

The Phase 2 unified graph is *topology*, not a self-contained embedding corpus.
Only `requirement` (normative_text) and `table` (embed_text) carry rich text on
the node itself. `figure` and `chunk` nodes do NOT - their text lives in Phase 1
(`figures.jsonl.detailed_description`, `text_units.jsonl.clean_text`). Embedding
the P2 nodes as-is would collapse every figure to a one-line caption and drop all
chunk prose - silently destroying the "figures-as-text-descriptions" premise.

This stage joins each P2 node back to its Phase 1 text source and emits one
"retrieval unit" per node: the stable node_id, its type/modes/section, the
resolved text to embed + BM25, and an `embeddable` flag. Downstream index stages
(dense, BM25) consume only `embeddable=True` units; the rest stay graph-only,
reachable by Phase 4 traversal and exact-match.

Join keys (verified):
    figure  P2 node_id  == P1 figures.jsonl    figure_id      ("figure:1")
    chunk   P2 node_id  == P1 text_units.jsonl text_unit_id   ("text-unit:000001")
    table   text already on the P2 node (embed_text / summary)

Run (from repo root, settings from config.yaml [phase3]):
    python -m phase_3.corpus
    python -m phase_3.corpus --phase2-root phase2_full --corpus-out phase3_corpus
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any, Iterable, Optional, Sequence

try:
    import grag_config as gc  # type: ignore
except ImportError:  # running from outside the repo root
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import grag_config as gc  # type: ignore


# Node types whose materialized text is worth embedding / BM25-indexing.
# Everything else is graph-only (reachable by traversal + exact-match) so we do
# not pollute top-k with low-signal label nodes.
_EMBEDDABLE_TYPES = {"requirement", "table", "figure", "chunk"}


# ---------------------------------------------------------------------------
# IO helpers
# ---------------------------------------------------------------------------

def _read_jsonl(path: Path) -> Iterable[dict[str, Any]]:
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                yield json.loads(line)


def _index_by(path: Path, key: str) -> dict[str, dict[str, Any]]:
    """Load a jsonl into {row[key]: row}. Empty dict if the file is absent."""
    if not path.is_file():
        return {}
    out: dict[str, dict[str, Any]] = {}
    for row in _read_jsonl(path):
        k = row.get(key)
        if k:
            out[k] = row
    return out


def _first_nonempty(*vals: Any) -> str:
    for v in vals:
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


# ---------------------------------------------------------------------------
# Text resolution per node type
# ---------------------------------------------------------------------------

def _resolve_text(node: dict[str, Any],
                  figures: dict[str, dict[str, Any]],
                  chunks: dict[str, dict[str, Any]],
                  *, include_notes: bool) -> tuple[str, str]:
    """Return (text, text_kind) for one node.

    text_kind records WHERE the text came from, so the index build and any audit
    can tell a real description from a bare label.
    """
    nt = node["node_type"]
    nid = node["node_id"]

    if nt == "requirement":
        body = _first_nonempty(node.get("normative_text"), node.get("full_body"))
        if include_notes and node.get("informative_notes"):
            notes = " ".join(n for n in node["informative_notes"] if n)
            body = (body + ("\n\n" + notes if notes else "")).strip()
        return body, "requirement.normative_text"

    if nt == "table":
        # P2 table node already carries caption+summary as embed_text.
        return _first_nonempty(node.get("embed_text"), node.get("summary"),
                               node.get("name")), "table.embed_text"

    if nt == "figure":
        fig = figures.get(nid, {})
        text = _first_nonempty(fig.get("detailed_description"),
                               fig.get("summary_short"),
                               node.get("name"), fig.get("caption"))
        # Prefix the caption so the figure number is searchable in the text too.
        cap = _first_nonempty(node.get("name"), fig.get("caption"))
        if cap and not text.startswith(cap):
            text = f"{cap}. {text}"
        kind = "figure.detailed_description" if fig.get("detailed_description") else "figure.caption_only"
        return text, kind

    if nt == "chunk":
        ch = chunks.get(nid, {})
        return _first_nonempty(ch.get("clean_text"), ch.get("text"),
                               ch.get("raw_text")), "chunk.clean_text"

    if nt == "field":
        return _first_nonempty(node.get("caption"), node.get("name")), "field.label"

    # message / timer / state / transition / section / table_row: label only.
    return _first_nonempty(node.get("name"), node.get("source_name")), f"{nt}.label"


# ---------------------------------------------------------------------------
# Assembly
# ---------------------------------------------------------------------------

def assemble(phase1_root: Path, phase2_root: Path, *,
             include_notes: bool, embed_fields: bool) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    nodes_path = phase2_root / "phase2_unified_nodes.jsonl"
    if not nodes_path.is_file():
        raise SystemExit(f"[P3.0] missing {nodes_path} - run Phase 2 first.")

    figures = _index_by(phase1_root / "figures.jsonl", "figure_id")
    chunks = _index_by(phase1_root / "text_units.jsonl", "text_unit_id")

    units: list[dict[str, Any]] = []
    by_type: Counter[str] = Counter()
    embeddable_by_type: Counter[str] = Counter()
    empty_text: list[str] = []
    figure_caption_only: list[str] = []

    for node in _read_jsonl(nodes_path):
        nt = node["node_type"]
        by_type[nt] += 1
        text, kind = _resolve_text(node, figures, chunks, include_notes=include_notes)

        embeddable = nt in _EMBEDDABLE_TYPES
        if nt == "field":
            embeddable = embed_fields
        if not text:
            embeddable = False
            if nt in _EMBEDDABLE_TYPES:
                empty_text.append(node["node_id"])
        if kind == "figure.caption_only":
            figure_caption_only.append(node["node_id"])

        if embeddable:
            embeddable_by_type[nt] += 1

        units.append({
            "node_id": node["node_id"],
            "node_type": nt,
            "modes": node.get("modes", ["COMMON"]),
            "mode_scope": node.get("mode_scope", "COMMON"),
            "section_id": node.get("section_id"),
            "source_chunk_ids": node.get("source_chunk_ids", []),
            "text": text,
            "text_kind": kind,
            "embeddable": embeddable,
        })

    manifest = {
        "phase": "3.0",
        "stage": "corpus_assembly",
        "inputs": {"phase1_root": str(phase1_root), "phase2_root": str(phase2_root)},
        "settings": {"include_notes": include_notes, "embed_fields": embed_fields},
        "counts": {
            "total_nodes": len(units),
            "by_type": dict(by_type),
            "embeddable_total": sum(embeddable_by_type.values()),
            "embeddable_by_type": dict(embeddable_by_type),
        },
        "warnings": {
            "embeddable_with_empty_text": empty_text,
            "figures_caption_only_no_description": figure_caption_only,
        },
    }
    return units, manifest


def run(phase1_root: Path, phase2_root: Path, corpus_out: Path, *,
        include_notes: bool, embed_fields: bool) -> dict[str, Any]:
    corpus_out.mkdir(parents=True, exist_ok=True)
    units, manifest = assemble(phase1_root, phase2_root,
                               include_notes=include_notes, embed_fields=embed_fields)

    units_path = corpus_out / "retrieval_units.jsonl"
    with units_path.open("w", encoding="utf-8") as fh:
        for u in units:
            fh.write(json.dumps(u, ensure_ascii=False) + "\n")
    (corpus_out / "corpus_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    manifest["_output"] = str(units_path)
    return manifest


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Phase 3 Stage 3.0: assemble retrieval corpus.")
    p.add_argument("--config", type=Path, default=None)
    p.add_argument("--phase1-root", type=Path, default=None)
    p.add_argument("--phase2-root", type=Path, default=None,
                   help="Phase 2 output dir (e.g. phase2_full).")
    p.add_argument("--corpus-out", type=Path, default=None)
    p.add_argument("--include-notes", dest="include_notes", action="store_true", default=None)
    p.add_argument("--no-notes", dest="include_notes", action="store_false")
    p.add_argument("--embed-fields", dest="embed_fields", action="store_true", default=None)
    return p


def main(argv: Optional[Sequence[str]] = None) -> None:
    args = build_arg_parser().parse_args(argv)
    cfg = gc.load_config(args.config)
    p3 = gc.section(cfg, "phase3")

    def path_arg(cli_val: Optional[Path], cfg_key: str) -> Optional[Path]:
        if cli_val is not None:
            return cli_val.resolve()
        return gc.resolve_path(cfg, p3.get(cfg_key))

    phase1_root = path_arg(args.phase1_root, "phase1_root")
    phase2_root = path_arg(args.phase2_root, "phase2_root")
    corpus_out = path_arg(args.corpus_out, "corpus_out")
    include_notes = gc.pick(args.include_notes, None, p3.get("include_notes"), True)
    embed_fields = gc.pick(args.embed_fields, None, p3.get("embed_fields"), False)

    missing = [n for n, v in (("phase1_root", phase1_root), ("phase2_root", phase2_root),
                              ("corpus_out", corpus_out)) if v is None]
    if missing:
        raise SystemExit(f"[P3.0] missing required path(s): {', '.join(missing)} "
                         f"(set in config.yaml [phase3] or pass --{missing[0].replace('_', '-')}).")

    manifest = run(phase1_root, phase2_root, corpus_out,
                   include_notes=bool(include_notes), embed_fields=bool(embed_fields))
    print(json.dumps(manifest["counts"], indent=2))
    warn = manifest["warnings"]
    if warn["embeddable_with_empty_text"]:
        print(f"[P3.0] WARNING: {len(warn['embeddable_with_empty_text'])} embeddable "
              f"node(s) had empty text (excluded).", flush=True)
    if warn["figures_caption_only_no_description"]:
        print(f"[P3.0] NOTE: {len(warn['figures_caption_only_no_description'])} figure(s) "
              f"had only a caption, no detailed_description.", flush=True)
    print(f"[P3.0] Wrote {manifest['counts']['total_nodes']} units "
          f"({manifest['counts']['embeddable_total']} embeddable) to {manifest['_output']}")


if __name__ == "__main__":
    main()
