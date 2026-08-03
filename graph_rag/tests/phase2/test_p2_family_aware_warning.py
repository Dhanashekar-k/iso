"""The systemic-failure banner must fire on a broken deployment, not on a quiet corpus.

REPRODUCED DEFECT. The completed 9,231-call run printed, at call 50:

    !! 50 of the last 50 calls returned `expected_abstention`.
    !! This looks systematic, not corpus-driven — the rest of the run will
    !! most likely fail the same way. Consider stopping now.

Nothing was wrong. The plan is ordered by family, `applicability_cue` runs first, and that
family abstains BY DESIGN (`abstention_is_expected_by_default=True`) — it is a last-resort
family reached only where the deterministic resolver was already silent. 2,329 of its
2,378 calls abstained, correctly. Two independent faults produced the false alarm:
`expected_abstention` was missing from `_OK`, and the window was judged across the run
rather than per family.
"""
from __future__ import annotations

import io

import pytest

from phase2 import progress as P


class _Rec:
    def __init__(self, disposition, family="applicability_cue"):
        self.disposition = disposition
        self.family = family


def _run(records, *, total=None, window=50):
    stream = io.StringIO()
    stream.isatty = lambda: False                      # force the log-line path
    bar = P.Progress(total=total or len(records), stream=stream, window=window,
                             line_every=10_000, line_seconds=1e9)
    for r in records:
        bar.update(r)
    return stream.getvalue()


# ---------------------------------------------------------------------------
# The exact case that cried wolf
# ---------------------------------------------------------------------------

def test_fifty_legitimate_abstentions_do_not_warn():
    out = _run([_Rec("expected_abstention") for _ in range(50)])
    assert "Consider stopping now" not in out
    assert "systematic" not in out.lower()


def test_the_full_first_2378_applicability_calls_do_not_warn():
    """The real shape: 2,329 abstentions, 33 accepted, 13 schema failures, mixed in."""
    recs = ([_Rec("expected_abstention")] * 2329 + [_Rec("accepted")] * 33
            + [_Rec("schema_failure")] * 13 + [_Rec("accepted_partial")] * 2
            + [_Rec("grounding_failure")] * 1)
    out = _run(recs)
    assert "Consider stopping now" not in out


def test_expected_abstention_is_a_correct_outcome():
    assert "expected_abstention" in P._OK
    assert "expected_abstention" not in P._SYSTEMIC


# ---------------------------------------------------------------------------
# ...and still fires on a real deployment fault
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("disp", ["parsing_failure", "schema_failure",
                                  "transport_failure"])
def test_a_real_failure_cluster_still_warns(disp):
    out = _run([_Rec(disp, family="table_semantics") for _ in range(50)])
    assert "Consider stopping now" in out
    assert "table_semantics" in out, "the banner must name the family"
    assert f"{disp}=50" in out, "the banner must give exact reason counts"


def test_the_banner_reports_mixed_reason_counts_exactly():
    recs = ([_Rec("parsing_failure", family="fsm_semantics")] * 30
            + [_Rec("transport_failure", family="fsm_semantics")] * 20)
    out = _run(recs)
    assert "Consider stopping now" in out
    assert "parsing_failure=30" in out and "transport_failure=20" in out


def test_a_failure_cluster_in_one_family_is_not_diluted_by_another_family():
    """Per-family is the point: 50 bad calls hidden among 50 good ones must still fire."""
    recs = []
    for i in range(50):
        recs.append(_Rec("parsing_failure", family="fsm_semantics"))
        recs.append(_Rec("accepted", family="requirement_assertions"))
    out = _run(recs, window=100)
    assert "Consider stopping now" in out
    assert "fsm_semantics" in out


def test_a_healthy_family_never_warns_however_long_it_runs():
    out = _run([_Rec("accepted", family="requirement_assertions") for _ in range(500)])
    assert "Consider stopping now" not in out


def test_semantic_rejection_is_not_a_deployment_fault():
    """The model answered and the validator refused. That is the pipeline working —
    `table_semantics` alone produced 139 legitimate ones in the completed run."""
    out = _run([_Rec("semantic_rejection", family="table_semantics") for _ in range(50)])
    assert "Consider stopping now" not in out


def test_the_banner_fires_at_most_once_per_family_and_reason():
    out = _run([_Rec("parsing_failure", family="fsm_semantics") for _ in range(200)])
    assert out.count("Consider stopping now") == 1


def test_a_partial_window_for_a_family_does_not_warn():
    """Ten bad calls from a family that has only just started is not yet a cluster."""
    recs = ([_Rec("accepted", family="requirement_assertions")] * 45
            + [_Rec("parsing_failure", family="fsm_semantics")] * 5)
    out = _run(recs)
    assert "Consider stopping now" not in out
