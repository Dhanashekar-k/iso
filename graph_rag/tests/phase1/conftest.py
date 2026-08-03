"""Shared fixtures and helpers for the Phase 1 suite.

Design rule: parser behaviour is tested with tiny synthetic specs. The real
568-page corpus is used ONLY by tests marked ``phase1_corpus``, which are excluded
from the fast run.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import pytest

from phase1 import validation as _V

ROOT = Path(__file__).resolve().parents[2]          # the repository root
# This package is `tests/phase_1`, which would shadow the top-level `phase_1`
# package if pytest put the tests directory ahead of the repo root on sys.path.
# Force the repo root first and drop the shadowing entry.
_TESTS_DIR = str(Path(__file__).resolve().parents[1])
sys.path[:] = [p for p in sys.path if p not in (_TESTS_DIR, str(Path(__file__).resolve().parent))]
if sys.path[:1] != [str(ROOT)]:
    sys.path.insert(0, str(ROOT))
sys.modules.pop("phase_1", None)

from phase1 import pipeline as MP               # noqa: E402

SPEC_MD = ROOT / "inputs" / "reference" / "iso_summaries.md"

ARTIFACTS = ("sections", "blocks", "source_units", "tables", "figures",
             "definitions", "requirements_index", "normative_units",
             "edges", "nodes", "pages")


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        "phase1_corpus: Phase 1 test that needs the real iso_summaries.md corpus "
        "(slow; excluded from the fast run).")
    config.addinivalue_line(
        "markers", "phase1_unit: pure parser unit test, no build, no corpus.")
    config.addinivalue_line(
        "markers", "phase1_regression: pins a specific audited Phase 1 failure.")
    config.addinivalue_line(
        "markers", "phase1_gate: exercises a validation gate (passing or failing).")
    config.addinivalue_line(
        "markers",
        "phase1_contract: Pass 3 output-contract test (lineage, artifact integrity, "
        "atomic install, schema freeze, Phase 1 -> Phase 2 boundary).")


# ---------------------------------------------------------------------------
# building
# ---------------------------------------------------------------------------

def build_phase1(md_text: str, out_dir: Path, *, no_gate: bool = True,
                 src_path: Path | None = None) -> dict[str, Any]:
    """Run the REAL Phase 1 builder over ``md_text`` and load every artifact.

    ``src_path`` pins the input file so two builds can be compared for determinism
    without the recorded source path itself differing between them."""
    src = Path(src_path) if src_path is not None else (out_dir / "spec.md")
    src.parent.mkdir(parents=True, exist_ok=True)
    if not src.exists() or src.read_text(encoding="utf-8") != md_text:
        src.write_text(md_text, encoding="utf-8")
    out_dir.mkdir(parents=True, exist_ok=True)
    root = out_dir / "out"
    args = argparse.Namespace(input=src, output_root=root, kb_output=None,
                              no_section_text=True, no_gate=no_gate)
    manifest = MP.MarkdownPhase1Builder(args).run()
    return load_build(root, manifest)


def run_builder(md_text: str, out_dir: Path, *, no_gate: bool = True,
                src_path: Path | None = None, root_name: str = "out",
                on_existing: str = "archive",
                no_section_text: bool = True) -> tuple[Path, dict[str, Any]]:
    """Run the builder and return ``(install_root, manifest)`` without loading rows.

    Pass 3 tests need the raw install path (to inspect what landed on disk, to install
    twice over the same directory, or to prove a failed build left it untouched), so
    this exposes the step ``build_phase1`` wraps.
    """
    src = Path(src_path) if src_path is not None else (out_dir / "spec.md")
    src.parent.mkdir(parents=True, exist_ok=True)
    if not src.exists() or src.read_text(encoding="utf-8") != md_text:
        src.write_text(md_text, encoding="utf-8")
    out_dir.mkdir(parents=True, exist_ok=True)
    root = out_dir / root_name
    args = argparse.Namespace(input=src, output_root=root, kb_output=None,
                              no_section_text=no_section_text, no_gate=no_gate,
                              on_existing=on_existing)
    return root, MP.MarkdownPhase1Builder(args).run()


def load_build(root: Path, manifest: dict[str, Any] | None = None) -> dict[str, Any]:
    def jl(name: str) -> list[dict[str, Any]]:
        p = root / f"{name}.jsonl"
        if not p.exists():
            return []
        return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]

    out: dict[str, Any] = {"root": root, "manifest": manifest or
                           json.loads((root / "manifest.json").read_text(encoding="utf-8"))}
    for name in ARTIFACTS:
        out[name] = jl(name)
    out["validation"] = json.loads((root / "validation_report.json").read_text(encoding="utf-8"))
    for side in ("reference_index", "clause_reference_index", "artifact_catalog"):
        p = root / f"{side}.json"
        out[side] = json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
    out["tables_by_id"] = {t["table_id"]: t for t in out["tables"]}
    out["nodes_by_id"] = {n["node_id"]: n for n in out["nodes"]}
    out["row_nodes"] = [n for n in out["nodes"] if n["node_type"] == "table_row"]
    out["gates"] = {g["name"]: g for g in out["validation"]["gates"]}
    return out


def gate(build: dict[str, Any], name: str) -> dict[str, Any]:
    assert name in build["gates"], f"gate {name!r} not emitted; have {sorted(build['gates'])}"
    return build["gates"][name]


def table_by_caption_number(build: dict[str, Any], number: str) -> dict[str, Any] | None:
    for t in build["tables"]:
        if (t.get("caption_number") or "").split()[-1:] == [number]:
            return t
    return None


# ---------------------------------------------------------------------------
# corpus (session-scoped: the real build runs at most once per session)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def corpus_build(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    if not SPEC_MD.exists():
        pytest.skip(f"corpus not available: {SPEC_MD}")
    root = tmp_path_factory.mktemp("phase1_corpus") / "out"
    args = argparse.Namespace(input=SPEC_MD, output_root=root, kb_output=None,
                              no_section_text=True, no_gate=True)
    manifest = MP.MarkdownPhase1Builder(args).run()
    return load_build(root, manifest)


@pytest.fixture
def mini_build(tmp_path: Path):
    """Factory: ``mini_build(md_text)`` -> loaded build of a synthetic spec."""
    counter = {"n": 0}

    def _build(md_text: str, *, no_gate: bool = True) -> dict[str, Any]:
        counter["n"] += 1
        return build_phase1(md_text, tmp_path / f"b{counter['n']}", no_gate=no_gate)

    return _build


# ---------------------------------------------------------------------------
# gate harness: call _compute_gates directly with crafted inputs
# ---------------------------------------------------------------------------

def compute_gates(*, tables=None, md_text="", edge_records=None, node_ids=None,
                  sections=None, section_lookup=None, chunk_stats=None,
                  placeholders=None,
                  # --- Pass 2 gate inputs ---
                  block_roles=None, semantic_block_ids=None, boilerplate_blocks=None,
                  normative_units=None, source_units=None, reference_index=None,
                  clause_occurrences=None, abbreviations=None, definitions=None,
                  definition_ids=None, role_records=None) -> dict[str, dict]:
    """Run the gate layer over crafted inputs. Used by the negative gate tests so a
    gate's failure path is proven, not assumed.

    ``definition_ids`` is a convenience for the abbreviation-link gate: it builds the
    minimal definition records the gate needs to judge a link target."""
    builder = MP.MarkdownPhase1Builder(argparse.Namespace(no_gate=True))
    edge_records = edge_records or []
    node_ids = node_ids if node_ids is not None else set()
    endpoints = {e for rec in edge_records for e in (rec[0], rec[2])}
    if definitions is None:
        definitions = [{"node_id": i, "clause_id": i.split(":", 1)[-1], "term": None,
                        "term_status": "ok", "definiens": "x",
                        "definiens_status": "ok", "definition_status": "ok",
                        "notes": [], "term_scope_conflict": False}
                       for i in sorted(definition_ids or [])]
    gates = _V.gate_all(builder, 
        sections or [], section_lookup or {},
        chunk_stats or {"oversize_units": 0, "max_chars": 0},
        [], [], definitions, node_ids, endpoints, len(edge_records),
        {}, [], [], tables=tables or [], md_text=md_text, edge_records=edge_records,
        placeholders=placeholders or [],
        block_roles=block_roles or {}, semantic_block_ids=semantic_block_ids,
        boilerplate_blocks=boilerplate_blocks or [],
        normative_units=normative_units or [], source_units=source_units or [],
        reference_index=reference_index or [],
        clause_occurrences=clause_occurrences or [],
        abbreviations=abbreviations or [], role_records=role_records or [])
    return {g["name"]: g for g in gates}


def wrap_table(row: dict[str, Any]) -> dict[str, Any]:
    """Wrap a table record in the ``{'row': ...}`` envelope the gate layer expects."""
    return {"row": row}
