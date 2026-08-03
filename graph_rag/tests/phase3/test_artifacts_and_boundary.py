"""Serialisation, identity, the phase boundary and end-to-end determinism."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from phase3 import artifacts, validation
from phase3.artifacts import (
    OutputTree,
    artifact_set_digest,
    canonical_json,
    pretty_json,
    scan_for_machine_values,
    sha256_file,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
PHASE3_SRC = REPO_ROOT / "phase3"


# --------------------------------------------------------------------------
# serialisation and identity
# --------------------------------------------------------------------------


def test_canonical_json_is_sorted_compact_and_utf8():
    payload = {"b": 1, "a": "em—dash"}
    assert canonical_json(payload) == '{"a":"em—dash","b":1}'


def test_pretty_json_has_exactly_one_trailing_newline():
    text = pretty_json({"a": 1})
    assert text.endswith("}\n")
    assert not text.endswith("}\n\n")


def test_jsonl_terminates_every_line_including_the_last(tmp_path):
    tree = OutputTree(tmp_path / "out", tmp_path).open()
    tree.write_jsonl("a/b.jsonl", [{"x": 1}, {"x": 2}])
    body = (tree.staging / "a/b.jsonl").read_bytes()
    assert body == b'{"x":1}\n{"x":2}\n'


def test_empty_jsonl_is_a_zero_byte_file(tmp_path):
    tree = OutputTree(tmp_path / "out", tmp_path).open()
    tree.write_jsonl("a/empty.jsonl", [])
    assert (tree.staging / "a/empty.jsonl").stat().st_size == 0


def test_digests_are_read_back_from_disk(tmp_path):
    tree = OutputTree(tmp_path / "out", tmp_path).open()
    digest = tree.write_json("m.json", {"a": 1})
    assert digest == sha256_file(tree.staging / "m.json")


def test_publish_is_atomic_and_keeps_the_previous_tree(tmp_path):
    root = tmp_path / "out"
    first = OutputTree(root, tmp_path).open()
    first.write_json("a.json", {"v": 1})
    first.publish()
    assert json.loads((root / "a.json").read_text())["v"] == 1

    second = OutputTree(root, tmp_path).open()
    second.write_json("a.json", {"v": 2})
    # the staging tree exists but the publication has not changed yet
    assert json.loads((root / "a.json").read_text())["v"] == 1
    second.publish()
    assert json.loads((root / "a.json").read_text())["v"] == 2
    assert (tmp_path / "out.previous" / "a.json").is_file()


def test_artifact_set_digest_is_order_independent():
    a = artifact_set_digest({"x": "1", "y": "2"})
    b = artifact_set_digest({"y": "2", "x": "1"})
    assert a == b and a.startswith("p3as1:")


def test_artifact_set_digest_moves_when_a_byte_moves():
    assert artifact_set_digest({"x": "1"}) != artifact_set_digest({"x": "2"})


def test_machine_value_scanner_is_anchored_not_substring():
    # a spec sentence, not a Windows path
    assert not scan_for_machine_values("applies for the SECC:\\n", REPO_ROOT)
    assert scan_for_machine_values("/home/researcher/data", REPO_ROOT)
    assert scan_for_machine_values("SLURM_JOB_ID", REPO_ROOT)


def test_logical_path_never_leaks_a_home_directory(tmp_path):
    assert artifacts.logical_path(tmp_path / "x.json", REPO_ROOT).startswith("<external>/")


# --------------------------------------------------------------------------
# the phase boundary
# --------------------------------------------------------------------------


def test_no_module_defines_a_retrieval_entry_point():
    gates = {g.gate_id: g for g in validation.boundary_gates(PHASE3_SRC)}
    assert gates["P3-BND1"].passed, gates["P3-BND1"].detail


def test_only_the_input_layer_reaches_an_upstream_root():
    gates = {g.gate_id: g for g in validation.boundary_gates(PHASE3_SRC)}
    assert gates["P3-BND2"].passed, gates["P3-BND2"].detail


def test_no_reranker_or_generation_client_is_imported():
    gates = {g.gate_id: g for g in validation.boundary_gates(PHASE3_SRC)}
    assert gates["P3-BND3"].passed, gates["P3-BND3"].detail


def test_the_boundary_scanner_can_actually_fail(tmp_path):
    """A planted violation must be detected — otherwise the gate proves nothing."""
    (tmp_path / "planted.py").write_text(
        "def retrieve(query):\n    return []\n", encoding="utf-8"
    )
    gates = {g.gate_id: g for g in validation.boundary_gates(tmp_path)}
    assert not gates["P3-BND1"].passed
    assert gates["P3-BND1"].detail["offending"][0]["definition"] == "retrieve"


def test_the_second_reader_scanner_can_actually_fail(tmp_path):
    (tmp_path / "planted.py").write_text(
        "def load(cfg):\n    return open(cfg.phase2_fgh / 'x.jsonl')\n", encoding="utf-8"
    )
    gates = {g.gate_id: g for g in validation.boundary_gates(tmp_path)}
    assert not gates["P3-BND2"].passed


def test_the_cli_exposes_no_query_command():
    from phase3.__main__ import COMMANDS

    assert set(COMMANDS) == {
        "analyze",
        "build-cpu",
        "build-embeddings",
        "finalize",
        "build",
        "validate",
        "status",
    }
    for banned in ("query", "retrieve", "search", "evaluate", "ask", "answer"):
        assert banned not in COMMANDS


def test_no_fixture_or_tier_is_selectable_from_configuration(cfg):
    payload = json.dumps(cfg.semantic_payload())
    for banned in ("fixture", "tier", "query_prefix", "development", "ceiling"):
        assert banned not in payload


# --------------------------------------------------------------------------
# end-to-end determinism
# --------------------------------------------------------------------------


@pytest.mark.slow
def test_two_builds_in_two_locations_agree(tmp_path):
    """The real reproducibility check: build twice, into different directories,
    and compare the canonical digests.  Re-serialising one build's output and
    calling it two builds — which the previous suite did — proves nothing."""
    from phase3.__main__ import CPU_ARTIFACTS

    digests = []
    for name in ("a", "b"):
        root = tmp_path / name
        result = subprocess.run(
            [sys.executable, "-m", "phase3", "build-cpu", "--output-root", str(root), "--quiet"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stderr[-2000:]
        digests.append({artifact: sha256_file(root / artifact) for artifact in CPU_ARTIFACTS})
    assert digests[0] == digests[1]
