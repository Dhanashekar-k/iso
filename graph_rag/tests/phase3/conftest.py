"""Fixtures for the Phase 3 suite.

Two fixture families, deliberately:

* **real** — the frozen Phase 1/2 corpus, built once per session.  Positive
  integration assertions run against the actual data, because a synthetic
  corpus cannot show that 13,753 unit ids were adopted or that 30,124 topology
  edges survived normalisation.
* **synthetic** — tiny hand-built inputs for the logical negatives.  A negative
  must be able to fail; planting a defect in the real corpus would mean
  mutating a frozen upstream, which the project forbids.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from phase3 import (  # noqa: E402
    bm25_index,
    config,
    detailed_graph,
    embeddings,
    exact_index,
    inputs,
    protocol_overview,
    units,
)


@pytest.fixture(scope="session")
def cfg():
    return config.load()


@pytest.fixture(scope="session")
def bundle(cfg):
    return inputs.load(cfg)


@pytest.fixture(scope="session")
def unit_build(cfg, bundle):
    return units.build(cfg, bundle)


@pytest.fixture(scope="session")
def unit_records(unit_build):
    return unit_build["units"]


@pytest.fixture(scope="session")
def graph_build(cfg, bundle, unit_records):
    return detailed_graph.build(cfg, bundle, unit_records)


@pytest.fixture(scope="session")
def overview_build(cfg, bundle):
    return protocol_overview.build(cfg, bundle)


@pytest.fixture(scope="session")
def exact_build(cfg, unit_records, overview_build):
    return exact_index.build(cfg, unit_records, overview_build["nodes"])


@pytest.fixture(scope="session")
def bm25_build(cfg, unit_records, overview_build):
    return bm25_index.build_corpus(cfg, unit_records, overview_build["nodes"])


@pytest.fixture(scope="session")
def embedding_documents(cfg, unit_records, overview_build):
    return embeddings.select_documents(cfg, unit_records, overview_build["nodes"])


@pytest.fixture(scope="session")
def installed_root(cfg):
    """The published tree, if one exists.  Tests that need it skip otherwise."""
    root = cfg.output_root
    if not (root / "units/units.jsonl").is_file():
        pytest.skip("no Phase 3 publication installed; run `python -m phase3 build-cpu`")
    return root


@pytest.fixture
def synthetic_tree(tmp_path, cfg, installed_root):
    """A writable copy of the publication, for planted-defect negatives."""
    target = tmp_path / "phase3_output"
    shutil.copytree(installed_root, target)
    return target
