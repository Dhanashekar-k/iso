"""P1-DET3-* — deterministic canonical artifacts (closes F13).

Two builds of the same source, same configuration and same producer must be
byte-identical in every canonical artifact, regardless of where they were built or
when. The one field that used to break this -- `knowledge_base.json:meta.generated_at`
-- is gone from canonical content, and so are the absolute paths that used to make
`pages.jsonl` machine-dependent.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from phase1 import lineage as LG
from tests.phase1.conftest import build_phase1, run_builder, gate
from tests.phase1.fixtures import mini_spec as MS
from tests.phase1.fixtures import pass2_spec as PS

pytestmark = [pytest.mark.phase1_contract]

REPO = Path(__file__).resolve().parents[2]
SPEC = (MS.two_numbered_tables_adjacent() + MS.continuation_fragment()
        + PS.definitions_and_abbreviations() + PS.clause_reference_recall())


def _canonical_digests(root: Path, manifest: dict) -> dict[str, str]:
    return {n: LG.sha256_file(root / n) for n in sorted(manifest["artifacts"])}


# --- P1-DET3-001: same input, two output directories ----------------------
def test_two_builds_into_different_directories_are_byte_identical(tmp_path):
    src = tmp_path / "spec.md"
    a_root, a = run_builder(SPEC, tmp_path / "a", src_path=src)
    b_root, b = run_builder(SPEC, tmp_path / "b", src_path=src)

    assert _canonical_digests(a_root, a) == _canonical_digests(b_root, b)
    assert a["artifact_set_digest"] == b["artifact_set_digest"]
    assert a["lineage"]["build_id"] == b["lineage"]["build_id"]
    # the manifest file itself, too
    assert LG.sha256_file(a_root / "manifest.json") == \
        LG.sha256_file(b_root / "manifest.json")


def test_the_knowledge_base_is_part_of_the_deterministic_set(tmp_path):
    """F13: the KB used to be the one artifact that could never match."""
    src = tmp_path / "spec.md"
    a_root, a = run_builder(SPEC, tmp_path / "a", src_path=src)
    b_root, _ = run_builder(SPEC, tmp_path / "b", src_path=src)
    assert "knowledge_base.json" in a["artifacts"]
    assert LG.sha256_file(a_root / "knowledge_base.json") == \
        LG.sha256_file(b_root / "knowledge_base.json")


def test_the_knowledge_base_carries_no_wall_clock(tmp_path):
    root, _ = run_builder(SPEC, tmp_path / "b")
    kb = json.loads((root / "knowledge_base.json").read_text(encoding="utf-8"))
    assert "generated_at" not in kb["meta"]
    assert "generated_at" not in json.dumps(kb["meta"])
    assert kb["meta"]["lineage"]["build_id"].startswith("b1:")


def test_only_the_execution_log_differs_between_two_builds(tmp_path):
    src = tmp_path / "spec.md"
    a_root, _ = run_builder(SPEC, tmp_path / "a", src_path=src)
    b_root, _ = run_builder(SPEC, tmp_path / "b", src_path=src)
    names = sorted({p.name for p in a_root.iterdir()} | {p.name for p in b_root.iterdir()})
    differing = [n for n in names
                 if LG.sha256_file(a_root / n) != LG.sha256_file(b_root / n)]
    assert differing == [LG.EXECUTION_LOG_NAME]


def test_the_execution_log_is_declared_non_canonical(tmp_path):
    root, manifest = run_builder(SPEC, tmp_path / "b")
    log = json.loads((root / LG.EXECUTION_LOG_NAME).read_text(encoding="utf-8"))
    assert log["non_canonical"] is True
    assert LG.EXECUTION_LOG_NAME not in manifest["artifacts"]
    assert LG.EXECUTION_LOG_NAME in manifest["non_canonical_outputs"]
    # it still names the build it belongs to, so it is traceable
    assert log["build_id"] == manifest["lineage"]["build_id"]


# --- P1-DET3-002: build-location independence -----------------------------
def test_no_canonical_artifact_contains_an_absolute_path(tmp_path):
    root, manifest = run_builder(SPEC, tmp_path / "b")
    probes = [str(root.resolve()), str(tmp_path.resolve()), str(REPO.resolve())]
    for name in manifest["artifacts"]:
        text = (root / name).read_text(encoding="utf-8")
        for probe in probes:
            assert probe not in text, f"{name} leaks {probe}"


def test_manifest_outputs_are_filenames_not_paths(tmp_path):
    _, manifest = run_builder(SPEC, tmp_path / "b")
    for name, value in manifest["outputs"].items():
        assert value == f"{name}.jsonl"
    assert not manifest["source"].startswith("/")


def test_the_same_source_built_from_two_repo_checkouts_matches(tmp_path):
    """The strongest form: a whole second copy of the package tree, so the repo root
    -- and therefore every path the builder could record -- is different."""
    alt = tmp_path / "alt_checkout"
    (alt / "phase1").mkdir(parents=True)
    # Every module the canonical build imports. `source_units.py` and `prose_repair.py`
    # joined the build in Package D; omitting one turns this determinism test into an
    # ImportError, which is a loud failure but for the wrong reason.
    for name in ("__init__.py", "pipeline.py", "parsing.py", "validation.py",
                 "lineage.py", "source_units.py"):
        p = REPO / "phase1" / name
        assert p.is_file(), f"missing {name}: this would fail as an ImportError instead"
        shutil.copyfile(p, alt / "phase1" / name)
    shutil.copyfile(REPO / "settings.py", alt / "settings.py")
    spec_here = tmp_path / "here" / "iso_summaries.md"
    spec_there = alt / "iso_summaries.md"
    spec_here.parent.mkdir(parents=True, exist_ok=True)
    spec_here.write_text(SPEC, encoding="utf-8")
    spec_there.write_text(SPEC, encoding="utf-8")

    # build 1: inside this repo
    here_src = REPO / "_det_probe_spec.md"
    here_src.write_text(SPEC, encoding="utf-8")
    try:
        a_root, a = run_builder(SPEC, tmp_path / "a", src_path=here_src)
        # build 2: inside the alternate checkout, via a subprocess so the alternate
        # `phase_1` package (and hence its repo root) is the one that runs
        out_b = alt / "out"
        code = (f"import sys; sys.path.insert(0, {str(alt)!r});"
                f"import argparse;"
                f"from phase1 import pipeline as MP;"
                f"MP.MarkdownPhase1Builder(argparse.Namespace("
                f"input={str(spec_there)!r}, output_root={str(out_b)!r}, kb_output=None,"
                f"no_section_text=True, no_gate=True, on_existing='archive')).run()")
        subprocess.run([sys.executable, "-c", code], check=True, cwd=str(alt))
        b_manifest = json.loads((Path(out_b) / "manifest.json").read_text(encoding="utf-8"))
        assert b_manifest["lineage"]["source_path"] == "iso_summaries.md"
        assert a["lineage"]["source_path"] == "_det_probe_spec.md"
        # the recorded logical source name differs (different filenames), so compare
        # everything that does NOT embed it
        skip = {"pages.jsonl", "manifest.json", "knowledge_base.json", "nodes.jsonl",
                "validation_report.json"}
        for name in sorted(set(a["artifacts"]) - skip):
            assert LG.sha256_file(a_root / name) == LG.sha256_file(Path(out_b) / name), name
    finally:
        here_src.unlink(missing_ok=True)


# --- P1-DET3-003: gate canonical_artifacts_deterministic ------------------
@pytest.mark.phase1_gate
def test_gate_canonical_artifacts_deterministic_passes(tmp_path):
    b = build_phase1(SPEC, tmp_path / "b")
    g = gate(b, "canonical_artifacts_deterministic")
    assert g["passed"] and g["critical"]
    assert g["detail"]["leaks"] == []
    assert g["detail"]["non_canonical"] == [LG.EXECUTION_LOG_NAME]


@pytest.mark.phase1_gate
def test_gate_catches_a_wall_clock_reintroduced_into_the_knowledge_base(
        tmp_path, monkeypatch):
    """Deliberate failure: put `generated_at` back and prove the build refuses."""
    from phase1 import lineage as KB

    real_build = KB.KnowledgeBaseWriter.build

    def with_clock(self, **kw):
        payload = real_build(self, **kw)
        payload["meta"]["generated_at"] = "2026-07-25T00:00:00+00:00"
        return payload

    monkeypatch.setattr(KB.KnowledgeBaseWriter, "build", with_clock)
    with pytest.raises(SystemExit) as exc:
        run_builder(SPEC, tmp_path / "b", no_gate=False)
    assert "canonical_artifacts_deterministic" in str(exc.value)


@pytest.mark.phase1_gate
def test_gate_catches_an_absolute_path_leaked_into_a_canonical_artifact(
        tmp_path, monkeypatch):
    """Deliberate failure: record the absolute source path the way Pass 2 used to."""
    from phase1 import lineage as _LG

    monkeypatch.setattr(_LG, "logical_path",
                        lambda path, root=None: str(Path(path).resolve()))
    with pytest.raises(SystemExit) as exc:
        run_builder(SPEC, tmp_path / "b", no_gate=False)
    assert "canonical_artifacts_deterministic" in str(exc.value)
