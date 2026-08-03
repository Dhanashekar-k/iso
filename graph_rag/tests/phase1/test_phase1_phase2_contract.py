"""P1-P2-* — the frozen Phase 1 -> Phase 2 boundary.

There is ONE canonical edge schema (`source`/`relation`/`target`, version
`phase1.edge/v1`). The historical failure this pins is the src/rel/dst mismatch: a
consumer that read the wrong keys found nothing, built an EMPTY adjacency map, and
produced a Phase 2 graph with no traversal that nothing downstream could distinguish
from a sparse one. The boundary must now fail loudly instead.

These tests exercise the real Phase 2 boundary code against real Phase 1 output. They
touch no Phase 2 extraction, enrichment or graph semantics.
"""
from __future__ import annotations

import json

import pytest

from phase1 import lineage as LG
from phase2 import contracts as PC
from phase2.structural import (
    Phase1ContractError, normalize_phase1_edge, validate_phase1_input)
from tests.phase1.conftest import build_phase1, run_builder, gate
from tests.phase1.fixtures import mini_spec as MS
from tests.phase1.fixtures import pass2_spec as PS

pytestmark = [pytest.mark.phase1_contract]

SPEC = MS.two_numbered_tables_adjacent() + PS.clause_reference_recall()


# --- P1-P2-001: Phase 1 emits exactly one edge schema ---------------------
def test_phase1_emits_only_canonical_edge_keys(tmp_path):
    b = build_phase1(SPEC, tmp_path / "b")
    assert b["edges"]
    for e in b["edges"]:
        assert set(LG.EDGE_KEYS) <= set(e)
        assert not (set(LG.REJECTED_EDGE_KEY_ALIASES) & set(e))
        assert e["source"] and e["relation"] and e["target"]


def test_manifest_declares_the_versioned_edge_schema(tmp_path):
    b = build_phase1(SPEC, tmp_path / "b")
    es = b["manifest"]["edge_schema"]
    assert es["version"] == LG.PHASE1_EDGE_SCHEMA_VERSION
    assert tuple(es["keys"]) == LG.EDGE_KEYS
    assert tuple(es["required"]) == LG.EDGE_KEYS
    assert es["rejected_aliases"] == list(LG.REJECTED_EDGE_KEY_ALIASES)


@pytest.mark.phase1_gate
def test_gate_edge_schema_contract_passes(tmp_path):
    b = build_phase1(SPEC, tmp_path / "b")
    g = gate(b, "edge_schema_contract")
    assert g["passed"] and g["critical"]
    assert g["detail"]["edge_rows"] == len(b["edges"])
    assert g["detail"]["offenders"] == []


# --- P1-P2-002: every Phase 1 edge loads into the boundary ----------------
def test_every_phase1_edge_loads_through_the_boundary_adapter(tmp_path):
    b = build_phase1(SPEC, tmp_path / "b")
    for i, e in enumerate(b["edges"], 1):
        src, rel, dst = normalize_phase1_edge(e, where=f"edges.jsonl:{i}")
        assert src and rel and dst


def test_source_and_target_ids_resolve_to_emitted_nodes(tmp_path):
    b = build_phase1(SPEC, tmp_path / "b")
    node_ids = set(b["nodes_by_id"])
    for e in b["edges"]:
        src, _, dst = normalize_phase1_edge(e)
        assert src in node_ids, src
        assert dst in node_ids, dst


def test_every_relation_is_non_empty_and_named(tmp_path):
    b = build_phase1(SPEC, tmp_path / "b")
    rels = {e["relation"] for e in b["edges"]}
    assert rels and all(r and r.strip() == r for r in rels)
    # the vocabulary is open (Phase 1 may add relations) but never anonymous
    assert all(r.replace("_", "").isalnum() for r in rels), sorted(rels)


# --- P1-P2-003: legacy keys cannot silently produce an empty adjacency ----
@pytest.mark.phase1_unit
def test_legacy_field_names_raise_instead_of_yielding_nothing():
    with pytest.raises(Phase1ContractError) as exc:
        normalize_phase1_edge({"src": "a", "rel": "r", "dst": "b"})
    msg = str(exc.value)
    assert "src" in msg and "phase1-v4" in msg


@pytest.mark.phase1_unit
def test_a_missing_endpoint_raises():
    with pytest.raises(Phase1ContractError):
        normalize_phase1_edge({"source": "a", "relation": "r"})
    with pytest.raises(Phase1ContractError):
        normalize_phase1_edge({"source": "a", "relation": "r", "target": ""})


def test_the_phase2_graph_loader_refuses_legacy_edges(tmp_path):
    """End to end: rewrite a real build's edges into the legacy spelling and prove the
    Phase 2 loader raises rather than returning an empty graph."""
    from phase2.structural import Phase1Graph
    root, _ = run_builder(SPEC, tmp_path / "b")
    rows = [json.loads(x) for x in
            (root / "edges.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    legacy = [{"src": r["source"], "rel": r["relation"], "dst": r["target"]} for r in rows]
    (root / "edges.jsonl").write_text(
        "\n".join(json.dumps(r) for r in legacy) + "\n", encoding="utf-8")
    with pytest.raises(Phase1ContractError):
        Phase1Graph(root)


def test_the_phase2_graph_loader_accepts_a_real_build(tmp_path):
    from phase2.structural import Phase1Graph
    root, _ = run_builder(SPEC, tmp_path / "b")
    g = Phase1Graph(root)
    assert g.outgoing_adj and g.incoming_adj
    total = sum(len(v) for v in g.outgoing_adj.values())
    assert total == sum(1 for _ in (root / "edges.jsonl")
                        .read_text(encoding="utf-8").splitlines() if _.strip())


# --- P1-P2-004: schema-version acceptance --------------------------------
@pytest.mark.phase1_unit
def test_phase2_accepts_exactly_the_frozen_phase1_version():
    assert PC.ACCEPTED_PHASE1_SCHEMA_VERSIONS == (LG.PHASE1_SCHEMA_VERSION,)
    assert "phase1-v2" not in PC.ACCEPTED_PHASE1_SCHEMA_VERSIONS
    assert PC.ACCEPTED_PHASE1_EDGE_SCHEMA_VERSIONS == (LG.PHASE1_EDGE_SCHEMA_VERSION,)


def test_phase2_accepts_a_complete_correct_build(tmp_path):
    root, _ = run_builder(SPEC, tmp_path / "b")
    rep = validate_phase1_input(root)
    assert rep.ok and rep.problems == []
    assert rep.schema_version == LG.PHASE1_SCHEMA_VERSION
    assert rep.gaps == [], "a phase1-v4 build leaves no contract gaps"


def test_phase2_rejects_an_unsupported_schema_version(tmp_path):
    root, _ = run_builder(SPEC, tmp_path / "b")
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    manifest["schema_version"] = "phase1-v2"
    (root / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(Phase1ContractError) as exc:
        validate_phase1_input(root)
    assert "schema_version" in str(exc.value)


def test_phase2_rejects_a_corrupted_build(tmp_path):
    root, _ = run_builder(SPEC, tmp_path / "b")
    data = (root / "sections.jsonl").read_bytes()
    (root / "sections.jsonl").write_bytes(data + b'{"section_id":"section:999"}\n')
    with pytest.raises(Phase1ContractError) as exc:
        validate_phase1_input(root)
    assert "digest mismatch" in str(exc.value)


def test_phase2_rejects_a_build_without_lineage(tmp_path):
    root, _ = run_builder(SPEC, tmp_path / "b")
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    manifest.pop("lineage")
    manifest.pop("build_id")
    (root / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(Phase1ContractError) as exc:
        validate_phase1_input(root)
    assert "build_id" in str(exc.value)


def test_phase2_rejects_a_build_without_artifact_digests(tmp_path):
    root, _ = run_builder(SPEC, tmp_path / "b")
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    manifest.pop("artifacts")
    (root / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(Phase1ContractError) as exc:
        validate_phase1_input(root)
    assert "digest" in str(exc.value)


def test_phase2_rejects_an_unknown_section_source(tmp_path):
    """An ownership-semantics change without a version bump must fail at the boundary."""
    root, _ = run_builder(SPEC, tmp_path / "b")
    p = root / "requirements_index.jsonl"
    lines = p.read_text(encoding="utf-8").splitlines()
    row = json.loads(lines[0])
    row["section_source"] = "whatever_seemed_right"
    lines[0] = json.dumps(row, ensure_ascii=False)
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    manifest["artifacts"][p.name]["sha256"] = LG.sha256_file(p)
    manifest["artifacts"][p.name]["size_bytes"] = p.stat().st_size
    (root / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(Phase1ContractError) as exc:
        validate_phase1_input(root)
    assert "section_source" in str(exc.value)
