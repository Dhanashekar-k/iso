"""Shared test fixture: build a minimal, valid (or deliberately broken) Phase-1 output dir.

Extracted from the input-contract tests so every Phase-2 test that needs a tiny Phase-1
directory imports ONE builder instead of duplicating it.

Phase 1 Pass 3 froze the output contract, so a *valid* directory now has to be
genuinely valid: a `phase1-v4` manifest with a deterministic `lineage` block, an
`artifacts` table whose SHA-256 digests match the bytes on disk, a versioned edge
schema, and per-row `build_id` lineage on the lineage-bearing files. The builder
computes all of that for real, and each failure knob breaks exactly one thing so a
negative test proves the check it names and nothing else.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

DIGEST = "sha256:deadbeef"
BUILD_ID = "b1:0000000000000000000000000000mini"
SCHEMA = "phase1-v4"
EDGE_SCHEMA_VERSION = "phase1.edge/v1"

_MEDIA = {".jsonl": "application/x-ndjson", ".json": "application/json"}


def _sha256_file(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def mini_phase1(root: Path, *, schema=SCHEMA, digest=DIGEST, build_id=BUILD_ID,
                edge_keys=("source", "relation", "target"),
                edge_schema_version=EDGE_SCHEMA_VERSION,
                mix_digest=None, mix_build_id=None, bad_edges=False, malformed=False,
                drop_lineage=False, drop_artifact_digests=False,
                tamper_after_digest=None, foreign_artifact_build_id=None,
                bad_section_source=False):
    """Write a Phase-1 output directory under ``root``.

    Failure knobs (each isolates ONE contract violation):
      ``mix_digest`` / ``mix_build_id``   a row from another run
      ``bad_edges``                       legacy src/rel/dst edge rows
      ``malformed``                       a non-JSON line
      ``drop_lineage``                    manifest without lineage.build_id
      ``drop_artifact_digests``           manifest without the artifacts table
      ``tamper_after_digest``             filename to modify AFTER digests are computed
      ``foreign_artifact_build_id``       an artifact entry claiming another build
      ``bad_section_source``              an unknown requirement section_source
    """
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)

    (root / "sections.jsonl").write_text(
        json.dumps({"section_id": "section:1", "clause_path": "1 Scope",
                    "source_digest": mix_digest or digest,
                    "build_id": mix_build_id or build_id}) + "\n")
    (root / "pages.jsonl").write_text(
        json.dumps({"page_id": "page:1", "page_index": 1,
                    "source_path": "spec.md", "source_digest": digest,
                    "build_id": build_id}) + "\n")
    (root / "normative_units.jsonl").write_text(
        json.dumps({"requirement_id": "V2G20-1", "node_id": "normative_unit:V2G20-1",
                    "completeness_status": "single_block", "source_digest": digest,
                    "build_id": build_id, "segments": [],
                    "owning_section_id": "section:1"}) + "\n")
    (root / "source_units.jsonl").write_text(json.dumps({"source_unit_id": "su:ordinary_prose:000000000001"}) + "\n")
    (root / "tables.jsonl").write_text(json.dumps({"table_id": "table:1"}) + "\n")
    (root / "figures.jsonl").write_text(json.dumps({"figure_id": "figure:1"}) + "\n")
    (root / "definitions.jsonl").write_text(json.dumps({"node_type": "definition"}) + "\n")

    req = {"requirement_id": "V2G20-1", "role_status": "defined",
           "section_id": "section:1",
           "section_source": ("made_up_source" if bad_section_source
                              else "phase1_normative_unit"),
           "ownership_status": "owned"}
    req_text = json.dumps(req) + "\n"
    if malformed:
        req_text += "{not json\n"
    (root / "requirements_index.jsonl").write_text(req_text)

    if bad_edges:
        (root / "edges.jsonl").write_text(json.dumps({"src": "a", "rel": "r", "dst": "b"}) + "\n")
    else:
        (root / "edges.jsonl").write_text(
            json.dumps({"source": "a", "relation": "r", "target": "b"}) + "\n")
    (root / "validation_report.json").write_text(json.dumps({"passed": True, "gates": []}))

    # --- digest the bytes we just wrote, exactly as a real build does -------
    artifacts = {}
    for p in sorted(root.iterdir()):
        if p.name == "manifest.json" or not p.is_file():
            continue
        artifacts[p.name] = {
            "filename": p.name,
            "media_type": _MEDIA.get(p.suffix, "application/octet-stream"),
            "record_type": p.stem,
            "schema_id": f"phase1.{p.stem}/{schema}",
            "required": True,
            "record_count": (sum(1 for line in p.read_text().splitlines() if line.strip())
                             if p.suffix == ".jsonl" else None),
            "size_bytes": p.stat().st_size,
            "sha256": _sha256_file(p),
            "build_id": build_id,
        }
    if foreign_artifact_build_id and "edges.jsonl" in artifacts:
        artifacts["edges.jsonl"]["build_id"] = foreign_artifact_build_id

    lineage = {"producer": "phase-1-md-pipeline",
               "producer_version": "phase-1-md-pipeline/3.0.0",
               "build_id": build_id, "content_build_id": build_id,
               "source_digest": digest, "source_path": "spec.md"}
    manifest = {"phase": 1, "schema_version": schema, "source_digest": digest,
                "build_id": build_id,
                "edge_schema": {"version": edge_schema_version, "keys": list(edge_keys),
                                "required": list(edge_keys)},
                "artifacts": artifacts}
    if not drop_lineage:
        manifest["lineage"] = lineage
    if drop_artifact_digests:
        manifest.pop("artifacts")
    (root / "manifest.json").write_text(json.dumps(manifest))

    # --- optional post-digest tamper: bytes no longer match the manifest ----
    if tamper_after_digest:
        p = root / tamper_after_digest
        p.write_text(p.read_text() + " ")
    return root


def recompute_digests(root: Path) -> Path:
    """Re-digest every artifact and rewrite the manifest's `artifacts` table.

    A negative test that MUTATES a file after ``mini_phase1`` has already digested it
    trips the artifact-digest gate first, so the check it actually names is never reached
    — the test passes for the wrong reason and proves nothing. Calling this after the
    mutation makes the directory internally consistent again, so the next gate in line is
    the one under test.

    This does NOT weaken the digest check: `validate_phase1_input` still recomputes every
    digest from the bytes on disk and still fails on a mismatch. The dedicated
    ``tamper_after_digest`` knob exists to test exactly that, and it is untouched.
    """
    root = Path(root)
    manifest_path = root / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    artifacts = manifest.get("artifacts")
    if artifacts is None:
        return root                       # drop_artifact_digests case: nothing to fix
    for name, entry in artifacts.items():
        p = root / name
        if not p.is_file():
            continue
        entry["sha256"] = _sha256_file(p)
        entry["size_bytes"] = p.stat().st_size
        if p.suffix == ".jsonl":
            entry["record_count"] = sum(1 for line in p.read_text().splitlines()
                                        if line.strip())
    manifest_path.write_text(json.dumps(manifest))
    return root


# backward-compatible alias (tests historically referenced `_mini_phase1`)
_mini_phase1 = mini_phase1
