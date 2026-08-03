"""Input-contract tests: valid dir passes; missing/stale/mixed/malformed/mismatch fail."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from phase2.structural import (
    validate_phase1_input, Phase1ContractError, REQUIRED_ARTIFACTS)
from tests.fixtures.phase1_mini import mini_phase1 as _mini_phase1, DIGEST


def test_valid_dir_passes_and_records_digests():
    with tempfile.TemporaryDirectory() as d:
        r = Path(d) / "p1"
        _mini_phase1(r)
        rep = validate_phase1_input(r)
        assert rep.ok and rep.source_digest == DIGEST
        assert set(rep.artifact_digests) >= set(REQUIRED_ARTIFACTS) - {"manifest.json"} or \
            "sections.jsonl" in rep.artifact_digests
        # Pass 3: build id + per-artifact digests are now HARD requirements, so a
        # valid v3 directory reports no gaps at all.
        assert rep.gaps == []


def test_missing_artifact_fails():
    with tempfile.TemporaryDirectory() as d:
        r = Path(d) / "p1"
        _mini_phase1(r)
        (r / "normative_units.jsonl").unlink()
        try:
            validate_phase1_input(r)
            raise AssertionError("missing artifact must fail")
        except Phase1ContractError as e:
            assert "normative_units" in str(e)


def test_bad_schema_version_fails():
    with tempfile.TemporaryDirectory() as d:
        r = Path(d) / "p1"
        _mini_phase1(r, schema="phase1-v1")
        try:
            validate_phase1_input(r)
            raise AssertionError("bad schema must fail")
        except Phase1ContractError as e:
            assert "schema_version" in str(e)


def test_mixed_artifacts_fail_lineage():
    with tempfile.TemporaryDirectory() as d:
        r = Path(d) / "p1"
        _mini_phase1(r, mix_digest="sha256:OTHER_RUN")
        try:
            validate_phase1_input(r)
            raise AssertionError("mixed source_digest must fail")
        except Phase1ContractError as e:
            assert "mixed artifacts" in str(e)


def test_edge_key_mismatch_fails():
    with tempfile.TemporaryDirectory() as d:
        r = Path(d) / "p1"
        _mini_phase1(r, edge_keys=("src", "rel", "dst"), bad_edges=True)
        try:
            validate_phase1_input(r)
            raise AssertionError("edge key mismatch must fail")
        except Phase1ContractError as e:
            assert "edge" in str(e).lower()


def test_malformed_json_fails():
    with tempfile.TemporaryDirectory() as d:
        r = Path(d) / "p1"
        _mini_phase1(r, malformed=True)
        try:
            validate_phase1_input(r)
            raise AssertionError("malformed json must fail")
        except Phase1ContractError:
            pass


def test_nonstrict_accumulates_problems():
    with tempfile.TemporaryDirectory() as d:
        r = Path(d) / "p1"
        _mini_phase1(r, schema="phase1-v1")
        rep = validate_phase1_input(r, strict=False)
        assert not rep.ok and rep.problems
