"""P1-ART-* — Pass 3 artifact digest contract.

The manifest is a *claim* about the directory. These tests treat the bytes on disk as
the evidence: every digest is recomputed here, and every negative test corrupts the
directory in exactly one way and proves the contract notices.
"""
from __future__ import annotations

import json

import pytest

from phase1 import lineage as LG
from tests.phase1.conftest import build_phase1, run_builder, gate
from tests.phase1.fixtures import mini_spec as MS

pytestmark = [pytest.mark.phase1_contract]

SPEC = MS.two_numbered_tables_adjacent() + MS.continuation_fragment()


def _built(tmp_path, name="b"):
    return run_builder(SPEC, tmp_path / name)


# --- P1-ART-001: the table describes every canonical artifact -------------
def test_manifest_declares_every_required_artifact(tmp_path):
    root, manifest = _built(tmp_path)
    declared = manifest["artifacts"]
    assert set(LG.REQUIRED_ARTIFACTS) <= set(declared)
    # and nothing is declared that is not on disk
    for name in declared:
        assert (root / name).is_file(), name


def test_every_artifact_entry_is_complete(tmp_path):
    root, manifest = _built(tmp_path)
    for name, entry in manifest["artifacts"].items():
        for key in ("filename", "media_type", "record_type", "schema_id", "required",
                    "size_bytes", "sha256", "build_id"):
            assert key in entry, f"{name}.{key}"
        assert entry["filename"] == name
        assert entry["schema_id"].endswith(manifest["schema_version"])
        assert entry["build_id"] == manifest["lineage"]["build_id"]
        assert entry["sha256"].startswith("sha256:")


def test_declared_digests_and_sizes_match_the_bytes_on_disk(tmp_path):
    root, manifest = _built(tmp_path)
    for name, entry in manifest["artifacts"].items():
        assert LG.sha256_file(root / name) == entry["sha256"], name
        assert (root / name).stat().st_size == entry["size_bytes"], name


def test_declared_record_counts_match_the_actual_records(tmp_path):
    root, manifest = _built(tmp_path)
    for name, entry in manifest["artifacts"].items():
        if entry["record_count"] is None:
            continue
        if name.endswith(".jsonl"):
            actual = sum(1 for line in (root / name).read_text(encoding="utf-8").splitlines()
                         if line.strip())
        else:
            actual = len(json.loads((root / name).read_text(encoding="utf-8")))
        assert actual == entry["record_count"], name


def test_artifact_set_digest_is_a_function_of_the_declared_digests(tmp_path):
    root, manifest = _built(tmp_path)
    recomputed = LG.artifact_set_digest(
        {n: LG.sha256_file(root / n) for n in manifest["artifacts"]})
    assert recomputed == manifest["artifact_set_digest"]


def test_the_manifest_is_written_last_and_covers_the_validation_report(tmp_path):
    """The validation report is a digest-covered artifact, which is only possible if
    the manifest is written after it."""
    root, manifest = _built(tmp_path)
    assert "validation_report.json" in manifest["artifacts"]
    assert manifest["artifacts"]["validation_report.json"]["sha256"] == \
        LG.sha256_file(root / "validation_report.json")


# --- P1-ART-002: gate artifact_digests_match ------------------------------
@pytest.mark.phase1_gate
def test_gate_artifact_digests_match_passes(tmp_path):
    b = build_phase1(SPEC, tmp_path / "b")
    g = gate(b, "artifact_digests_match")
    assert g["passed"] and g["critical"]
    assert g["detail"]["recomputed_from"] == "disk"
    assert g["detail"]["count"] >= len(LG.REQUIRED_ARTIFACTS) - 1


@pytest.mark.phase1_gate
@pytest.mark.parametrize("target", ["edges.jsonl", "sections.jsonl",
                                    "knowledge_base.json", "validation_report.json"])
def test_one_byte_of_tamper_fails_the_contract(tmp_path, target):
    """Changing ONE byte in any artifact must make the input contract fail."""
    root, _ = run_builder(SPEC, tmp_path / f"b_{target.replace('.', '_')}")
    before = LG.verify_output_dir(root)
    assert before.ok
    data = (root / target).read_bytes()
    (root / target).write_bytes(data[:-1] + bytes([data[-1] ^ 0x01]))
    after = LG.verify_output_dir(root, require_validation_passed=False)
    assert not after.ok
    assert after.checks.get("artifact_digests_match") is False
    assert any(target in p for p in after.problems)


@pytest.mark.phase1_gate
def test_a_truncated_artifact_fails(tmp_path):
    root, _ = run_builder(SPEC, tmp_path / "b")
    p = root / "source_units.jsonl"
    lines = p.read_text(encoding="utf-8").splitlines()
    p.write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
    rep = LG.verify_output_dir(root, require_validation_passed=False)
    assert not rep.ok and rep.checks.get("artifact_digests_match") is False


# --- P1-ART-003: missing / partial output ---------------------------------
@pytest.mark.phase1_gate
def test_a_missing_required_artifact_fails(tmp_path):
    root, _ = run_builder(SPEC, tmp_path / "b")
    (root / "normative_units.jsonl").unlink()
    rep = LG.verify_output_dir(root, require_validation_passed=False)
    assert not rep.ok
    assert rep.checks.get("required_artifacts_present") is False


@pytest.mark.phase1_gate
def test_a_directory_with_only_a_manifest_is_rejected(tmp_path):
    """The 'partially regenerated' shape: metadata present, records gone."""
    root, _ = run_builder(SPEC, tmp_path / "b")
    for p in root.iterdir():
        if p.name != "manifest.json":
            p.unlink()
    rep = LG.verify_output_dir(root, require_validation_passed=False)
    assert not rep.ok and rep.checks.get("required_artifacts_present") is False


@pytest.mark.phase1_gate
def test_a_directory_with_no_manifest_is_rejected(tmp_path):
    root, _ = run_builder(SPEC, tmp_path / "b")
    (root / "manifest.json").unlink()
    rep = LG.verify_output_dir(root, require_validation_passed=False)
    assert not rep.ok and rep.checks.get("manifest_present") is False


# --- P1-ART-004: undeclared and mixed-build artifacts ---------------------
@pytest.mark.phase1_gate
def test_gate_no_undeclared_or_mixed_build_artifacts_passes(tmp_path):
    b = build_phase1(SPEC, tmp_path / "b")
    g = gate(b, "no_undeclared_or_mixed_build_artifacts")
    assert g["passed"] and g["critical"]
    assert g["detail"]["undeclared"] == []
    assert g["detail"]["foreign_build_artifacts"] == []


@pytest.mark.phase1_gate
def test_an_extra_undeclared_file_fails(tmp_path):
    root, _ = run_builder(SPEC, tmp_path / "b")
    (root / "leftover_from_an_old_build.jsonl").write_text('{"x":1}\n')
    rep = LG.verify_output_dir(root, require_validation_passed=False)
    assert not rep.ok and rep.checks.get("no_undeclared_artifacts") is False


@pytest.mark.phase1_gate
def test_an_artifact_claiming_another_build_fails(tmp_path):
    root, _ = run_builder(SPEC, tmp_path / "b")
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    manifest["artifacts"]["edges.jsonl"]["build_id"] = "b1:" + "a" * 32
    (root / "manifest.json").write_text(json.dumps(manifest))
    rep = LG.verify_output_dir(root, require_validation_passed=False)
    assert not rep.ok and rep.checks.get("no_mixed_build_artifacts") is False


@pytest.mark.phase1_gate
def test_a_mixed_build_directory_fails(tmp_path):
    """Two real builds of DIFFERENT sources; one artifact copied across."""
    a_root, _ = run_builder(SPEC, tmp_path / "a")
    b_root, _ = run_builder(SPEC + "\n\n## 9 Extra clause\n\nMore prose.\n",
                            tmp_path / "b")
    assert LG.verify_output_dir(a_root).ok and LG.verify_output_dir(b_root).ok
    (a_root / "sections.jsonl").write_bytes((b_root / "sections.jsonl").read_bytes())
    rep = LG.verify_output_dir(a_root, require_validation_passed=False)
    assert not rep.ok
    # caught by the digest table AND by the row lineage -- two independent checks
    assert rep.checks.get("artifact_digests_match") is False
    assert rep.checks.get("row_lineage_consistent") is False


@pytest.mark.phase1_gate
def test_a_mixed_build_directory_with_a_swapped_manifest_still_fails(tmp_path):
    """Copying the *other* build's manifest in too does not rescue the directory:
    every remaining artifact now fails its digest."""
    a_root, _ = run_builder(SPEC, tmp_path / "a")
    b_root, _ = run_builder(SPEC + "\n\n## 9 Extra clause\n\nMore prose.\n",
                            tmp_path / "b")
    (a_root / "sections.jsonl").write_bytes((b_root / "sections.jsonl").read_bytes())
    (a_root / "manifest.json").write_bytes((b_root / "manifest.json").read_bytes())
    rep = LG.verify_output_dir(a_root, require_validation_passed=False)
    assert not rep.ok and rep.checks.get("artifact_digests_match") is False
