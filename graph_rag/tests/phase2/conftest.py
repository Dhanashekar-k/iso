"""Shared Phase 2 Pass-1 fixtures.

The real corpus is loaded ONCE per session (Phase 1 is ~85 MB) and shared read-only.
Tests that need to mutate build their own copies.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]  # the graph_rag/ repository root
PHASE1_ROOT = REPO / "phase1_output"
# IN-REPO. This used to be `REPO.parent`, which meant the `corpus` marker below silently
# skipped every corpus-backed Phase 2 test whenever the sequence diagrams were not sitting
# beside the checkout — 113 tests reporting "skipped", never "failed". The mandatory input
# now lives under the repository with the code that reads it.
FSM_ROOT = REPO / "inputs" / "message_sequence_diagram"
OUTPUT_ROOT = REPO / "phase2_output" / "deterministic"
FIXTURE_DIR = Path(__file__).parent / "prompt_fixtures"
SNAPSHOT_DIR = Path(__file__).parent / "prompt_snapshots"

corpus = pytest.mark.skipif(
    not (PHASE1_ROOT.is_dir() and FSM_ROOT.is_dir()),
    reason="the real phase1_output/ and message_sequence_diagram/ are required")


@pytest.fixture(scope="session")
def fsm_docs():
    from phase2.structural import validate_fsm_input
    report, docs = validate_fsm_input(FSM_ROOT)
    return report, docs


@pytest.fixture(scope="session")
def phase1():
    from phase2.structural import load_phase1
    return load_phase1(PHASE1_ROOT)


@pytest.fixture(scope="session")
def pass1(phase1, fsm_docs):
    from phase2.structural import build_pass1
    _, docs = fsm_docs
    result = build_pass1(phase1, docs)
    from phase2.structural import resolve_fsm_refs
    resolved, _ = resolve_fsm_refs(docs, phase1.all_requirement_ids)
    result.stats["fsm_refs_resolved"] = len(resolved)
    return result


@pytest.fixture(scope="session")
def builder(phase1, pass1):
    from phase2.packets import PacketBuilder
    return PacketBuilder(phase1, pass1)


@pytest.fixture(scope="session")
def fixture_records():
    if not FIXTURE_DIR.is_dir():
        return []
    return [json.loads(p.read_text(encoding="utf-8"))
            for p in sorted(FIXTURE_DIR.glob("*.json"))
            if p.name != "_coverage.json"]


@pytest.fixture(scope="session")
def fixture_coverage():
    p = FIXTURE_DIR / "_coverage.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}


@pytest.fixture(scope="session")
def installed_output():
    return OUTPUT_ROOT
