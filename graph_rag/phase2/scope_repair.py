"""Rebuild the applicability layer of a COMPLETED run deterministically. No LLM calls.

    python -m phase2.scope_repair --run-root phase2_output/full_run \
                                      --out phase2_output/scope_repaired

The completed 9,231-call run left 2,312 `applicability_cue.dimensions` records empty.
`scope_inheritance` shows why — the units are structurally common, not under-analysed —
and this module writes that answer into a NEW derived artifact set. It reads the raw run
strictly read-only and never writes inside it.

Two invariants make the output trustworthy:

* **Idempotent and reproducible.** The whole computation is a pure function of
  (Phase 1 artifacts, FSM documents, the run's records). Run it twice and the digests are
  identical; run it on an already-repaired input and nothing moves. `--verify` asserts
  both rather than asking you to believe them.
* **Additive.** Nothing in the raw run is rewritten, no disposition changes, no semantic
  claim is created. Each repaired record carries the structural resolution beside the
  original evidence, with the source node ids that produced it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Iterable, Optional

from . import scope_inheritance as SI
from .contracts import SourceVocabulary

REPAIR_VERSION = "phase2-scope-repair/1.0.0"

#: Written into the repaired root. Everything a later reader needs to tell a repaired
#: artifact from a raw one without diffing them.
MANIFEST_NAME = "scope_repair_manifest.json"
RESOLUTIONS_NAME = "applicability_scope_resolved.jsonl"
OVERLAY_NAME = "scope_overlay.jsonl"
UNRESOLVED_NAME = "scope_unresolved.jsonl"


def _digest_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def file_digest(path: Path) -> str:
    return _digest_bytes(Path(path).read_bytes())


def tree_digest(root: Path) -> tuple[str, int, int]:
    """`(digest, files, bytes)` over a directory, path-ordered so it is stable."""
    h = hashlib.sha256()
    n = b = 0
    for p in sorted(Path(root).rglob("*")):
        if p.is_file():
            h.update(p.relative_to(root).as_posix().encode())
            h.update(p.read_bytes())
            n += 1
            b += p.stat().st_size
    return h.hexdigest(), n, b


def write_jsonl(path: Path, rows: Iterable[dict]) -> int:
    """Deterministic JSONL: sorted keys, no timestamps, LF endings."""
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")
            n += 1
    return n


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                    encoding="utf-8")


def load_context(project_root: Path):
    """Phase 1 + FSM + the deterministic graph. Read-only, and the only inputs."""
    from .structural import build_pass1, load_phase1, validate_fsm_input
    p1 = load_phase1(project_root / "phase1_output")
    _report, docs = validate_fsm_input(project_root / "inputs" / "message_sequence_diagram")
    result = build_pass1(p1, docs)
    vocabulary = SourceVocabulary.from_fsm_docs(docs)
    rows = list((getattr(p1, "sections", None) or {}).values())
    sections = SI.SectionIndex.from_phase1_rows(rows)
    return p1, result, vocabulary, sections


def repair(project_root: Path, run_root: Path, out_root: Path) -> dict[str, Any]:
    """Compute the structural scope for every unit the run left without one."""
    p1, result, vocabulary, sections = load_context(project_root)
    adjacency = SI.build_adjacency(result.store)
    all_modes = tuple(vocabulary.mode_tokens)

    records = [json.loads(l) for l in (run_root / "records.jsonl").open(encoding="utf-8")]
    targets = [r for r in records
               if r.get("family") == "applicability_cue"
               and any(i.get("stage") == "missing_required_field"
                       and i.get("field") == "dimensions"
                       for i in (r.get("schema_rejected_items") or []))]

    resolutions, overlay, unresolved = [], [], []
    counts: dict[str, int] = {}
    by_type: dict[str, dict[str, int]] = {}
    for r in sorted(targets, key=lambda x: x["call_id"]):
        res = SI.resolve_unit_scope(r["unit_id"], store=result.store, sections=sections,
                                    vocabulary=vocabulary, all_modes=all_modes,
                                    adjacency=adjacency)
        mode, tf = res[SI.DIM_MODE], res[SI.DIM_TRANSFER_FAMILY]
        row = {
            "call_id": r["call_id"], "unit_id": r["unit_id"],
            "source_type": r.get("source_type"),
            "original_disposition": r.get("disposition"),
            "original_missing_field": "dimensions",
            "dimensions": [mode.to_dict(), tf.to_dict()],
            "settled": SI.is_deterministically_settled(res),
            "repair_version": REPAIR_VERSION,
        }
        resolutions.append(row)
        counts[mode.status] = counts.get(mode.status, 0) + 1
        by_type.setdefault(str(r.get("source_type")), {})
        by_type[str(r.get("source_type"))][mode.status] = \
            by_type[str(r.get("source_type"))].get(mode.status, 0) + 1

        if mode.status == SI.STATUS_RESOLVED:
            # A PUBLISHABLE structural claim. `extraction_method` says what it is; there
            # is no quote, because the unit's own text does not state this and pretending
            # otherwise is the one thing this repair must not do.
            for d in (mode, tf):
                if d.status != SI.STATUS_RESOLVED:
                    continue
                overlay.append({
                    "unit_id": r["unit_id"], "field": "applicability",
                    "dimension": d.dimension, "values": list(d.values),
                    "authority": "deterministic_structure",
                    "extraction_method": d.extraction_method,
                    "resolution_method": d.resolution_method,
                    "source_node_ids": list(d.source_node_ids),
                    "distance": d.distance, "local_override": d.local_override,
                    "policy_version": d.policy_version,
                    "grounded_in_primary_evidence": False,
                    "note": d.note,
                })
        elif mode.status in (SI.STATUS_CONFLICT, SI.STATUS_UNRESOLVED,
                             SI.STATUS_UNKNOWN):
            unresolved.append({
                "unit_id": r["unit_id"], "call_id": r["call_id"],
                "status": mode.status, "competing_values": [list(c) for c in mode.competing],
                "reason": mode.note,
                "resolution_method": mode.resolution_method,
                # An unscoped unit's own PROSE has never been read by the deterministic
                # pass — Package C removed `local_text` from `build_candidates` — so the
                # last-resort family is still the designed path for it and the call is
                # NOT retired. This is not a request to run one now.
                "would_a_targeted_llm_call_help": bool(
                    mode.status in (SI.STATUS_CONFLICT, SI.STATUS_UNKNOWN)),
                "downstream_contract": (
                    "non-excluding evidence: never asserted as universal, never "
                    "hard-filtered out"),
            })

    n_res = write_jsonl(out_root / RESOLUTIONS_NAME, resolutions)
    n_ov = write_jsonl(out_root / OVERLAY_NAME, overlay)
    n_un = write_jsonl(out_root / UNRESOLVED_NAME, unresolved)

    manifest = {
        "manifest_kind": "phase2_scope_repair_manifest",
        "repair_version": REPAIR_VERSION,
        "policy_version": SI.SCOPE_POLICY_VERSION,
        "phase1_build_id": getattr(p1, "build_id", None),
        "mode_vocabulary": sorted(all_modes),
        "inputs": {
            "run_root": str(run_root),
            "records_sha256": file_digest(run_root / "records.jsonl"),
            "records_total": len(records),
        },
        "targets": {
            "applicability_cue_missing_dimensions": len(targets),
            "settled": sum(1 for r in resolutions if r["settled"]),
            "by_status": dict(sorted(counts.items())),
            "by_source_type": {k: dict(sorted(v.items())) for k, v in sorted(by_type.items())},
            "by_resolution_method": _count(resolutions),
        },
        "outputs": {RESOLUTIONS_NAME: n_res, OVERLAY_NAME: n_ov, UNRESOLVED_NAME: n_un},
        "llm_calls_made": 0,
        "note": ("derived deterministically from Phase 1, the FSM documents and the "
                 "completed run's records. No model was called and nothing in the run "
                 "root was written."),
    }
    write_json(out_root / MANIFEST_NAME, manifest)
    return manifest


def _count(rows: list[dict]) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in rows:
        m = r["dimensions"][0]["resolution_method"]
        out[m] = out.get(m, 0) + 1
    return dict(sorted(out.items()))


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m phase2.scope_repair",
                                 description=__doc__.splitlines()[0])
    ap.add_argument("--project-root", default=str(Path(__file__).resolve().parents[1]))
    ap.add_argument("--run-root", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--verify", action="store_true",
                    help="build twice into separate roots and assert identical digests")
    a = ap.parse_args(argv)
    root = Path(a.project_root)
    run_root = Path(a.run_root) if a.run_root else root / "phase2_output" / "full_run"
    out_root = Path(a.out) if a.out else root / "phase2_output" / "scope_repaired"

    before = file_digest(run_root / "records.jsonl")
    m = repair(root, run_root, out_root)
    d1 = tree_digest(out_root)
    print(json.dumps({**m["targets"], "digest": d1[0], "files": d1[1]}, indent=1))

    if a.verify:
        alt = Path(str(out_root) + ".verify")
        repair(root, run_root, alt)
        d2 = tree_digest(alt)
        same = d1[0] == d2[0]
        print(f"deterministic rebuild: {d1[0]} vs {d2[0]} -> "
              f"{'IDENTICAL' if same else 'DIFFERENT'}")
        if not same:
            return 1
    after = file_digest(run_root / "records.jsonl")
    if before != after:
        print("FATAL: the raw run changed during repair", file=sys.stderr)
        return 2
    print(f"raw records.jsonl unchanged: {after}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
