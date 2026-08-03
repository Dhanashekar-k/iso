"""Part A — the input contract."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from phase3 import config, inputs
from phase3.artifacts import build_id


def test_upstream_identities_are_complete(bundle):
    for name in ("phase1", "phase2_deterministic", "fgh"):
        ident = bundle.identities[name]
        assert ident["schema_version"]
        assert ident["build_id"], f"{name} build id missing"
        assert ident["artifact_set_digest"], f"{name} artifact-set digest missing"


def test_every_declared_upstream_artifact_verifies(bundle):
    statuses = {r["status"] for r in bundle.artifact_inventory}
    assert statuses <= {"verified", "present_no_declared_digest", "pinned"}, statuses
    assert not bundle.problems, bundle.problems[:5]
    assert len(bundle.artifact_inventory) >= 50


def test_accepted_overlay_is_pinned_not_manifest_verified(bundle):
    pinned = [r for r in bundle.artifact_inventory if r["status"] == "pinned"]
    assert len(pinned) == 1
    assert pinned[0]["logical_path"].endswith("accepted_overlay.jsonl")
    assert bundle.identities["accepted_overlay_sha256"]


def test_unit_spine_is_adopted_whole(bundle):
    assert len(bundle.units) == len(bundle.unit_by_id) == 13753


def test_phase1_topology_normalisation_is_accounted_for(bundle):
    r = bundle.topology_report
    assert r["input_edges"] == 31758
    assert r["dropped_has_normative_unit"] == 1624
    assert r["rewritten_normative_unit_endpoints"] == 1946
    assert r["dropped_unresolved_reference"] == 10
    assert r["dropped_unknown_endpoint"] == 0
    # every dropped edge is either counted as a normative-unit collapse or as an
    # unresolved pointer; nothing vanishes silently
    assert (
        r["output_edges"]
        == r["input_edges"] - r["dropped_has_normative_unit"] - r["dropped_unresolved_reference"]
    )


def test_unresolved_references_are_reported_not_invented(bundle):
    targets = bundle.topology_report["unresolved_reference_targets"]
    assert len(targets) == 10
    assert all(
        t["source"].startswith("unresolved:") or t["target"].startswith("unresolved:")
        for t in targets
    )
    # and no node was created for them
    assert not any(e["src"].startswith("unresolved:") for e in bundle.phase1_topology_edges)


def test_enrichment_filter_is_disposition_and_grounding_bound(bundle, cfg):
    r = bundle.enrichment_report
    assert r["enabled"]
    assert r["rows_considered"] == 36382
    assert r["rows_accepted"] == 4928
    assert r["units_with_enrichment"] == 2221
    assert r["orphan_rows_passing_filter"] == 0
    assert set(r["by_field"]) <= set(cfg.enrichment_fields)


def test_enrichment_never_renders_a_quote(bundle):
    """``quote`` is not a rendering key: a verbatim quote belongs to evidence."""
    assert inputs._render_value({"quote": "shall not apply", "text": "applies"}) == "applies"
    assert inputs._render_value({"quote": "shall not apply"}) == ""


def test_enrichment_render_handles_bool_before_number(bundle):
    assert inputs._render_value(True) == ""
    assert inputs._render_value(3) == "3"


def test_mentions_are_upstream_resolved_only(bundle):
    r = bundle.mention_report
    assert r["edges"] == 6932
    assert r["context_zone_retained_non_grounding"] == 75
    assert r["unresolved_upstream"] > 0
    assert all(m["zone"] in ("PRIMARY_EVIDENCE", "LINKED_EVIDENCE") for m in bundle.resolved_mentions)


def test_fsm_markers_carry_requirements_no_other_artifact_has(bundle):
    ids = bundle.census["fsm_marker_requirements"]
    assert ids == [
        "requirement:V2G20-1463",
        "requirement:V2G20-1483",
        "requirement:V2G20-1632",
        "requirement:V2G20-1633",
        "requirement:V2G20-1746",
    ]
    governed = {r for s in bundle.stages for r in (s.get("governing_requirement_ids") or [])}
    assert not (set(ids) & governed), "the point of reading the FSM files is that these are absent"


def test_audit_streams_are_counted_never_loaded(bundle):
    assert bundle.audit_counts["fgh_relation_proposals.jsonl"]["records"] == 6063
    assert bundle.audit_counts["fgh_source_family_semantics.jsonl"]["records"] == 8326
    assert "phase2_dependency_chains.jsonl" in bundle.audit_counts
    for name, entry in bundle.audit_counts.items():
        assert entry["treatment"], name
        assert name not in inputs.STREAM_PERMISSIONS


def test_lexicon_creates_no_node(bundle):
    assert bundle.census["lexicon_rows_without_entity"] == 0
    assert set(bundle.surfaces_by_entity) <= set(bundle.entity_by_id)


def test_build_id_excludes_runtime_and_location(cfg, bundle):
    a = build_id(bundle.semantic_inputs(cfg))
    payload = json.dumps(bundle.semantic_inputs(cfg))
    assert a.startswith("p3b1:")
    for leak in ("/home/", "/Users/", "/tmp/", "SLURM", "CUDA_VISIBLE"):
        assert leak not in payload


def test_build_id_moves_when_a_semantic_setting_moves(cfg, bundle):
    import dataclasses

    base = build_id(bundle.semantic_inputs(cfg))
    changed = dataclasses.replace(cfg, bm25_k1=1.5)
    assert build_id(bundle.semantic_inputs(changed)) != base
    # ...and does not move for a runtime-only difference: output_root is not in
    # the semantic payload
    moved_root = dataclasses.replace(cfg, output_root=Path("/tmp/elsewhere"))
    assert build_id(bundle.semantic_inputs(moved_root)) == base


# -- negatives -------------------------------------------------------------


def test_archive_paths_are_refused(cfg, tmp_path):
    import dataclasses

    fake = tmp_path / "archive" / "phase1_output"
    fake.mkdir(parents=True)
    bad = dataclasses.replace(cfg, phase1_output=fake)
    with pytest.raises(inputs.InputContractError, match="retired tree"):
        inputs.assert_approved_path(fake / "manifest.json", bad)


def test_unapproved_path_is_refused(cfg, tmp_path):
    with pytest.raises(inputs.InputContractError, match="not under an approved input root"):
        inputs.assert_approved_path(tmp_path / "somewhere.jsonl", cfg)


def test_unaccepted_schema_version_aborts(cfg, tmp_path, monkeypatch):
    import dataclasses

    bad = dataclasses.replace(cfg, accepted_versions={"phase1": ("phase1-v99",), "phase2": ("phase2-p1",), "fgh": ("fgh-1",)})
    with pytest.raises(inputs.InputContractError, match="schema"):
        inputs.load(bad)


def test_tampered_declared_digest_is_detected(cfg, tmp_path):
    """Copy the Phase 1 tree, corrupt one byte, and confirm the gate reports it."""
    import dataclasses
    import shutil

    src = cfg.phase1_output
    dst = tmp_path / "phase1_output"
    dst.mkdir()
    for name in ("manifest.json", "blocks.jsonl", "edges.jsonl"):
        shutil.copy(src / name, dst / name)
    (dst / "blocks.jsonl").write_bytes((dst / "blocks.jsonl").read_bytes() + b"\n")
    bad = dataclasses.replace(cfg, phase1_output=dst)
    b = inputs.InputBundle()
    manifest = json.loads((dst / "manifest.json").read_text())
    inputs._verify_declared_digests(dst, manifest, bad, "phase1", b)
    assert any("does not verify" in p["detail"] for p in b.problems)
