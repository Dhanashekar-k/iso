"""P1-SCHEMA-* — the frozen Phase 1 schema version.

Pass 1 and Pass 2 changed records Phase 2 consumes. Continuing to advertise
`phase1-v2` would let a consumer built against the old contract load the new
artifacts silently, so the version is bumped to `phase1-v4` and Phase 2 accepts
exactly that.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from phase1 import lineage as LG
from phase2 import contracts as PC
from tests.phase1.conftest import build_phase1, run_builder, gate
from tests.phase1.fixtures import mini_spec as MS

pytestmark = [pytest.mark.phase1_contract]

SPEC = MS.two_numbered_tables_adjacent()
REPO = Path(__file__).resolve().parents[2]


# --- P1-SCHEMA-001: the version is frozen and declared --------------------
@pytest.mark.phase1_unit
def test_the_frozen_version_is_v3_and_is_the_only_supported_one():
    assert LG.PHASE1_SCHEMA_VERSION == "phase1-v4"
    assert LG.SUPPORTED_SCHEMA_VERSIONS == ("phase1-v4",)
    assert "phase1-v2" not in LG.SUPPORTED_SCHEMA_VERSIONS


def test_the_manifest_declares_the_frozen_version(tmp_path):
    b = build_phase1(SPEC, tmp_path / "b")
    assert b["manifest"]["schema_version"] == LG.PHASE1_SCHEMA_VERSION
    assert b["manifest"]["schema_frozen"] is True
    assert b["manifest"]["schema_doc"] == "phase_1/SCHEMA.md"
    assert (REPO / "phase1" / "docs" / "SCHEMA.md").is_file(), \
        "the frozen schema must be documented with the code that implements it"


def test_every_artifact_declares_a_versioned_schema_id(tmp_path):
    b = build_phase1(SPEC, tmp_path / "b")
    for name, entry in b["manifest"]["artifacts"].items():
        assert re.fullmatch(r"phase1\.[a-z_]+/phase1-v4", entry["schema_id"]), \
            f"{name}: {entry['schema_id']}"


def test_the_knowledge_base_declares_its_own_version(tmp_path):
    root, _ = run_builder(SPEC, tmp_path / "b")
    kb = json.loads((root / "knowledge_base.json").read_text(encoding="utf-8"))
    assert kb["meta"]["schema_version"] == "phase1-shared-v2"
    assert kb["meta"]["phase1_schema_version"] == LG.PHASE1_SCHEMA_VERSION
    assert kb["meta"]["lineage"]["build_id"].startswith("b1:")


# --- P1-SCHEMA-002: gate schema_version_supported -------------------------
@pytest.mark.phase1_gate
def test_gate_schema_version_supported_passes(tmp_path):
    b = build_phase1(SPEC, tmp_path / "b")
    g = gate(b, "schema_version_supported")
    assert g["passed"] and g["critical"]
    assert g["detail"]["schema_version"] == LG.PHASE1_SCHEMA_VERSION
    assert g["detail"]["supported"] == list(LG.SUPPORTED_SCHEMA_VERSIONS)


@pytest.mark.phase1_gate
def test_an_unsupported_version_fails_verification(tmp_path):
    root, _ = run_builder(SPEC, tmp_path / "b")
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    manifest["schema_version"] = "phase1-v99"
    (root / "manifest.json").write_text(json.dumps(manifest))
    rep = LG.verify_output_dir(root, require_validation_passed=False)
    assert not rep.ok and rep.checks.get("schema_version_supported") is False


@pytest.mark.phase1_gate
def test_the_old_version_is_rejected_not_tolerated(tmp_path):
    root, _ = run_builder(SPEC, tmp_path / "b")
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    manifest["schema_version"] = "phase1-v2"
    (root / "manifest.json").write_text(json.dumps(manifest))
    rep = LG.verify_output_dir(root, require_validation_passed=False)
    assert not rep.ok and rep.checks.get("schema_version_supported") is False


# --- P1-SCHEMA-003: the consumer declares its acceptance ------------------
@pytest.mark.phase1_unit
def test_phase2_declares_its_accepted_versions_independently():
    """Phase 2 keeps its OWN list; it does not import Phase 1's constant. If the two
    ever drift, this test is the alarm."""
    import phase2.contracts as mod
    src = Path(mod.__file__).read_text(encoding="utf-8")
    assert "from phase1" not in src and "import phase1" not in src, \
        "Phase 2 must not follow Phase 1's declaration"
    assert PC.ACCEPTED_PHASE1_SCHEMA_VERSIONS == (LG.PHASE1_SCHEMA_VERSION,)


@pytest.mark.phase1_unit
def test_the_input_contract_version_was_bumped_with_the_schema():
    assert PC.PHASE2_INPUT_CONTRACT_VERSION == "p2-input-2"


# --- P1-SCHEMA-004: the schema doc covers what it must --------------------
@pytest.mark.phase1_unit
def test_schema_doc_covers_every_artifact_and_required_topic():
    doc = (REPO / "phase1" / "docs" / "SCHEMA.md").read_text(encoding="utf-8")
    for spec in LG.ARTIFACT_SPECS:
        assert spec.filename in doc, spec.filename
    for topic in ("node types", "edge fields", "row roles", "authority status",
                  "requirement occurrence roles", "NOTE", "boilerplate",
                  "unresolved_reference", "clause-reference occurrence", "abbreviation",
                  "lineage", "build identity", "artifact digests",
                  "compatibility policy", "backward compatible", "breaking"):
        assert topic.lower() in doc.lower(), topic
