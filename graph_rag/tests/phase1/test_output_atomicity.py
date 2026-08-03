"""P1-ATOM-* — Pass 3 stale / mixed / partial output prevention.

The contract: a Phase 1 build writes to a clean staging directory, validates the
complete result, and installs it with ONE directory-level rename. There is therefore
no reachable state in which the installed directory holds half a build, and a failed
build cannot damage the build that is already there.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from phase1 import lineage as LG
from tests.phase1.conftest import run_builder
from tests.phase1.fixtures import mini_spec as MS

pytestmark = [pytest.mark.phase1_contract]

SPEC = MS.two_numbered_tables_adjacent()
SPEC_B = SPEC + "\n\n## 9 Another clause\n\nDifferent prose entirely.\n"


# --- P1-ATOM-001: a completed install is clean ----------------------------
def test_install_leaves_no_staging_directory_behind(tmp_path):
    out = tmp_path / "b"
    root, manifest = run_builder(SPEC, out)
    assert root.is_dir()
    leftovers = [p.name for p in out.iterdir()
                 if p.is_dir() and p.name.startswith(f".{root.name}.staging-")]
    assert leftovers == [], leftovers
    assert LG.verify_output_dir(root).ok


def test_the_installed_directory_holds_exactly_one_build(tmp_path):
    root, manifest = run_builder(SPEC, tmp_path / "b")
    present = {p.name for p in root.iterdir() if p.is_file()}
    declared = set(manifest["artifacts"]) | {"manifest.json", LG.EXECUTION_LOG_NAME}
    assert present == declared


# --- P1-ATOM-002: rebuilding over an existing directory -------------------
def test_archive_mode_preserves_the_previous_build(tmp_path):
    out = tmp_path / "b"
    src = tmp_path / "spec.md"
    root, m1 = run_builder(SPEC, out, src_path=src)
    first_digest = m1["artifact_set_digest"]
    root2, m2 = run_builder(SPEC_B, out, src_path=src, on_existing="archive")
    assert root2 == root
    archived = Path(m2["execution"]["install"]["archived_to"])
    assert archived == root.with_name(root.name + ".previous") and archived.is_dir()
    # the superseded build is intact and still verifies on its own
    assert LG.verify_output_dir(archived).ok
    prev_manifest = json.loads((archived / "manifest.json").read_text(encoding="utf-8"))
    assert prev_manifest["artifact_set_digest"] == first_digest
    assert m2["artifact_set_digest"] != first_digest


def test_archive_never_overwrites_an_existing_archive(tmp_path):
    out = tmp_path / "b"
    src = tmp_path / "spec.md"
    root, _ = run_builder(SPEC, out, src_path=src)
    run_builder(SPEC_B, out, src_path=src)
    run_builder(SPEC, out, src_path=src)
    names = sorted(p.name for p in out.iterdir() if p.is_dir())
    assert "out.previous" in names and "out.previous.2" in names


def test_fail_mode_refuses_to_install_over_an_existing_build(tmp_path):
    out = tmp_path / "b"
    src = tmp_path / "spec.md"
    root, m1 = run_builder(SPEC, out, src_path=src)
    before = LG.sha256_file(root / "manifest.json")
    with pytest.raises(LG.OutputContractError):
        run_builder(SPEC_B, out, src_path=src, on_existing="fail")
    # the installed build is untouched
    assert LG.sha256_file(root / "manifest.json") == before
    assert LG.verify_output_dir(root).ok


def test_replace_mode_is_explicit_opt_in(tmp_path):
    out = tmp_path / "b"
    src = tmp_path / "spec.md"
    root, _ = run_builder(SPEC, out, src_path=src)
    root2, m2 = run_builder(SPEC_B, out, src_path=src, on_existing="replace")
    assert m2["execution"]["install"]["archived_to"] is None
    assert m2["execution"]["install"]["replaced"] is not None
    assert not root.with_name(root.name + ".previous").exists()
    assert LG.verify_output_dir(root2).ok


def test_the_replaced_build_is_identified_before_it_is_moved(tmp_path):
    out = tmp_path / "b"
    src = tmp_path / "spec.md"
    _, m1 = run_builder(SPEC, out, src_path=src)
    _, m2 = run_builder(SPEC_B, out, src_path=src)
    replaced = m2["execution"]["install"]["replaced"]
    assert replaced["build_id"] == m1["lineage"]["build_id"]
    assert replaced["source_digest"] == m1["lineage"]["source_digest"]
    assert replaced["schema_version"] == m1["schema_version"]


# --- P1-ATOM-003: a failed build never touches the installed directory ----
def test_a_failed_build_leaves_the_installed_directory_untouched(tmp_path, monkeypatch):
    """Simulate a build that fails validation: the good build must survive byte for
    byte and the failed attempt must be inspectable in its staging directory."""
    from phase1 import pipeline as MP
    from phase1 import validation as _V
    out = tmp_path / "b"
    src = tmp_path / "spec.md"
    root, m1 = run_builder(SPEC, out, src_path=src)
    good = {p.name: LG.sha256_file(p) for p in root.iterdir() if p.is_file()}

    real = _V.gate_lineage

    def broken(self, **kw):
        gates = real(self, **kw)
        gates.append({"name": "deliberately_failing_gate", "critical": True,
                      "passed": False, "detail": {}})
        return gates

    monkeypatch.setattr(_V, "gate_lineage", broken)
    with pytest.raises(SystemExit) as exc:
        run_builder(SPEC_B, out, src_path=src, no_gate=False)
    assert "deliberately_failing_gate" in str(exc.value) or "Staging" in str(exc.value)

    assert {p.name: LG.sha256_file(p) for p in root.iterdir() if p.is_file()} == good
    assert LG.verify_output_dir(root).ok
    assert not root.with_name(root.name + ".previous").exists()
    staging = [p for p in out.iterdir()
               if p.is_dir() and p.name.startswith(f".{root.name}.staging-")]
    assert len(staging) == 1, "the failed attempt must be kept for inspection"


def test_an_interrupted_build_cannot_produce_a_partial_install(tmp_path, monkeypatch):
    """Crash mid-write: nothing is installed at all, rather than half a build."""
    from phase1 import pipeline as MP
    out = tmp_path / "b"
    src = tmp_path / "spec.md"

    def boom(self, path, **kw):
        raise RuntimeError("simulated crash while writing the knowledge base")

    monkeypatch.setattr(MP.KnowledgeBaseWriter, "save", boom)
    with pytest.raises(RuntimeError):
        run_builder(SPEC, out, src_path=src)
    assert not (out / "out").exists(), "no directory may be installed"


# --- P1-ATOM-004: staging mechanics ---------------------------------------
@pytest.mark.phase1_unit
def test_staging_dir_is_a_sibling_so_install_is_a_same_filesystem_rename(tmp_path):
    dest = tmp_path / "nested" / "out"
    staging = LG.stage_dir(dest)
    assert staging.parent == dest.parent
    assert staging.is_dir() and not any(staging.iterdir())


@pytest.mark.phase1_unit
def test_next_archive_path_never_reuses_a_name(tmp_path):
    dest = tmp_path / "out"
    dest.mkdir()
    first = LG.next_archive_path(dest)
    assert first.name == "out.previous"
    first.mkdir()
    second = LG.next_archive_path(dest)
    assert second.name == "out.previous.2"


@pytest.mark.phase1_unit
def test_install_rejects_an_unknown_on_existing_mode(tmp_path):
    staging = LG.stage_dir(tmp_path / "out")
    with pytest.raises(ValueError):
        LG.install_output_dir(staging, tmp_path / "out", on_existing="clobber")
