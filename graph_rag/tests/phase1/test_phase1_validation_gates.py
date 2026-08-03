"""P1-GATE-* — every new critical gate has BOTH a passing and a failing test.

A gate proved only on good input is not tested: the audited failure was six critical
gates passing on a build that had deleted 23% of its table rows. Each test below
constructs the defect the gate claims to detect and asserts the gate fails, is marked
critical, and names the offending record.
"""
from __future__ import annotations

import pytest

from phase1 import pipeline as MP
from tests.phase1.conftest import compute_gates, wrap_table
from tests.phase1.fixtures import mini_spec as MS

pytestmark = pytest.mark.phase1_gate

NEW_CRITICAL_GATES = (
    "table_source_row_conservation",
    "no_unexpected_zero_row_tables",
    "table_identity_conservation",
    "table_caption_clause_preservation",
    "table_header_integrity",
    "no_dangling_edge_endpoints",
)


def _table(*, table_id="table:1", caption="Table 1 — Example", caption_number="Table 1",
           header_keys=("Element name", "Type"), header_levels=1, header_only=False,
           rows=None, parsed=3, header=1, data=2, unresolved=0, ignored=0,
           section_id="section:8.1", raw_html=None, fragments=None):
    rows = [{"row_index": i} for i in range(data + unresolved)] if rows is None else rows
    html = raw_html if raw_html is not None else ["<tr>" * parsed]
    frags = fragments if fragments is not None else [
        {"fragment_id": "block:00001", "section_id": section_id, "width": len(header_keys)}]
    return wrap_table({
        "table_id": table_id, "caption": caption, "caption_number": caption_number,
        "section_id": section_id, "rows": rows, "header_keys": list(header_keys),
        "header_levels": header_levels, "header_only": header_only,
        "raw_html_parts": html, "fragments": frags,
        "row_accounting": {"parsed": parsed, "header": header, "data": data,
                           "unresolved": unresolved, "ignored": ignored,
                           "emitted": data + unresolved},
    })


GOOD_MD = "Table 1 — Example\n\n<table><tr><td>a</td></tr></table>\n"


def _good_gates():
    return compute_gates(tables=[_table()], md_text=GOOD_MD)


# ---------------------------------------------------------------------------
# every new gate is emitted, critical, and passes on a well-formed build
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("name", NEW_CRITICAL_GATES)
def test_new_gate_is_emitted_and_critical(name):
    g = _good_gates()
    assert name in g, f"{name} not emitted"
    assert g[name]["critical"] is True, f"{name} must be critical, not a warning"


@pytest.mark.parametrize("name", NEW_CRITICAL_GATES)
def test_new_gate_passes_on_a_well_formed_build(name):
    assert _good_gates()[name]["passed"] is True, _good_gates()[name]["detail"]


# ---------------------------------------------------------------------------
# A. P1-GATE-ROW-001 — source-row conservation
# ---------------------------------------------------------------------------
def test_row_conservation_fails_when_dispositions_do_not_sum():
    bad = _table(parsed=5, header=1, data=2)          # 1 + 2 != 5
    g = compute_gates(tables=[bad], md_text=GOOD_MD)["table_source_row_conservation"]
    assert g["passed"] is False and g["critical"] is True
    assert g["detail"]["count"] == 1
    assert g["detail"]["sample"][0]["table_id"] == "table:1"
    assert "disposition" in g["detail"]["sample"][0]["reason"]


def test_row_conservation_fails_when_parsed_disagrees_with_source_tr():
    """Independent <tr> census: the gate recounts the raw HTML itself."""
    bad = _table(parsed=3, header=1, data=2,
                 raw_html=["<tr><td>a</td></tr>" * 7])   # 7 real rows, 3 claimed
    g = compute_gates(tables=[bad], md_text=GOOD_MD)["table_source_row_conservation"]
    assert g["passed"] is False
    assert g["detail"]["sample"][0]["source_tr"] == 7


def test_row_conservation_fails_when_emitted_rows_disagree():
    bad = _table(parsed=3, header=1, data=2, rows=[{"row_index": 0}])   # emitted 1, data 2
    g = compute_gates(tables=[bad], md_text=GOOD_MD)["table_source_row_conservation"]
    assert g["passed"] is False
    assert any("emitted row nodes" in s["reason"] for s in g["detail"]["sample"])


# ---------------------------------------------------------------------------
# B. P1-GATE-ZERO-001 — unexpected zero-row tables
# ---------------------------------------------------------------------------
def test_zero_row_table_fails_the_gate():
    bad = _table(parsed=3, header=3, data=0, rows=[])
    g = compute_gates(tables=[bad], md_text=GOOD_MD)["no_unexpected_zero_row_tables"]
    assert g["passed"] is False and g["critical"] is True
    assert g["detail"]["sample"][0]["table_id"] == "table:1"


def test_header_only_table_is_waived_when_explicitly_classified():
    ok = _table(parsed=2, header=2, data=0, rows=[], header_only=True)
    g = compute_gates(tables=[ok], md_text=GOOD_MD)["no_unexpected_zero_row_tables"]
    assert g["passed"] is True, "an explicitly header-only table is a justified waiver"


def test_single_parsed_row_is_not_reported_as_a_zero_row_table():
    ok = _table(parsed=1, header=0, data=0, unresolved=1, rows=[{"row_index": 0}])
    assert compute_gates(tables=[ok], md_text=GOOD_MD)["no_unexpected_zero_row_tables"]["passed"]


# ---------------------------------------------------------------------------
# C. P1-GATE-ID-001 — logical-table identity conservation
# ---------------------------------------------------------------------------
LOST_MD = (
    "Table 131 — Dynamic\n\n<table><tr><td>a</td></tr></table>\n\n"
    "Table 132 — Scheduled\n\n<table><tr><td>b</td></tr></table>\n"
)


def test_identity_conservation_fails_when_a_numbered_table_vanishes():
    only131 = _table(table_id="table:131", caption="Table 131 — Dynamic",
                     caption_number="Table 131")
    g = compute_gates(tables=[only131], md_text=LOST_MD)["table_identity_conservation"]
    assert g["passed"] is False and g["critical"] is True
    assert g["detail"]["lost"] == ["132"]
    assert g["detail"]["source_identities"] == 2


def test_identity_conservation_passes_when_both_tables_exist():
    both = [_table(table_id="table:131", caption="Table 131 — Dynamic", caption_number="Table 131"),
            _table(table_id="table:132", caption="Table 132 — Scheduled", caption_number="Table 132")]
    g = compute_gates(tables=both, md_text=LOST_MD)["table_identity_conservation"]
    assert g["passed"] is True, g["detail"]


# ---------------------------------------------------------------------------
# D. P1-GATE-CLAUSE-001 — caption / clause preservation
# ---------------------------------------------------------------------------
def test_clause_preservation_fails_when_a_fragment_comes_from_another_clause():
    bad = _table(section_id="section:8.3.5.3.37", fragments=[
        {"fragment_id": "block:03405", "section_id": "section:8.3.5.3.37", "width": 2},
        {"fragment_id": "block:03417", "section_id": "section:8.3.5.3.38", "width": 2}])
    g = compute_gates(tables=[bad], md_text=GOOD_MD)["table_caption_clause_preservation"]
    assert g["passed"] is False and g["critical"] is True
    s = g["detail"]["sample"][0]
    assert s["fragment_id"] == "block:03417" and s["fragment_section"] == "section:8.3.5.3.38"


def test_clause_preservation_passes_for_same_clause_fragments():
    ok = _table(fragments=[{"fragment_id": "block:1", "section_id": "section:8.1", "width": 2},
                           {"fragment_id": "block:2", "section_id": "section:8.1", "width": 2}])
    assert compute_gates(tables=[ok], md_text=GOOD_MD)["table_caption_clause_preservation"]["passed"]


# ---------------------------------------------------------------------------
# E. P1-GATE-HEADER-001 — header integrity
# ---------------------------------------------------------------------------
def test_header_integrity_fails_on_a_data_value_used_as_a_column_name():
    bad = _table(header_keys=["Element Name", "Semantics | Contains general information, "
                              "used for all messages."])
    g = compute_gates(tables=[bad], md_text=GOOD_MD)["table_header_integrity"]
    assert g["passed"] is False and g["critical"] is True
    assert "data value" in g["detail"]["sample"][0]["reason"]


def test_header_integrity_fails_on_excessive_header_depth():
    bad = _table(header_levels=MP.HEADER_MAX_LEVELS + 1)
    g = compute_gates(tables=[bad], md_text=GOOD_MD)["table_header_integrity"]
    assert g["passed"] is False
    assert any("depth" in s["reason"] for s in g["detail"]["sample"])


def test_header_integrity_fails_when_the_band_consumed_every_row():
    bad = _table(parsed=3, header=3, data=0, rows=[], header_levels=3)
    g = compute_gates(tables=[bad], md_text=GOOD_MD)["table_header_integrity"]
    assert g["passed"] is False
    assert any("consumed every parsed row" in s["reason"] for s in g["detail"]["sample"])


def test_header_integrity_fails_on_inconsistent_fragment_widths():
    bad = _table(fragments=[{"fragment_id": "b1", "section_id": "section:8.1", "width": 3},
                            {"fragment_id": "b2", "section_id": "section:8.1", "width": 5}])
    g = compute_gates(tables=[bad], md_text=GOOD_MD)["table_header_integrity"]
    assert g["passed"] is False
    assert any("column width" in s["reason"] for s in g["detail"]["sample"])


def test_header_integrity_accepts_a_genuine_two_level_header():
    ok = _table(header_keys=["ResponseCode", "V2G application layer messages | AC_ChargeLoopRes"],
                header_levels=2)
    assert compute_gates(tables=[ok], md_text=GOOD_MD)["table_header_integrity"]["passed"]


# ---------------------------------------------------------------------------
# F. P1-GATE-DANGLING-001 — dangling endpoints, EVERY namespace
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("bad_edge", [
    ("block:00001", "next_block", "block:99999"),
    ("section:8.1", "contains_table", "table:999"),
    ("table:1", "has_row", "table:1:row:9"),
    ("requirement:V2G20-1", "has_normative_unit", "normative_unit:V2G20-1"),
    ("su:ordinary_prose:000000000001", "has_block", "block:00002"),
    ("figure:1", "appears_in_section", "section:9.9"),
])
def test_dangling_endpoint_fails_in_every_namespace(bad_edge):
    g = compute_gates(tables=[], md_text="", edge_records=[bad_edge],
                      node_ids={bad_edge[0]})["no_dangling_edge_endpoints"]
    assert g["passed"] is False and g["critical"] is True
    d = g["detail"]["sample"][0]
    assert d["relation"] == bad_edge[1]
    assert d["source"] == bad_edge[0] and d["target"] == bad_edge[2]
    assert d["unresolved_endpoint"] == bad_edge[2]
    assert d["originating_artifact"] == "edges.jsonl"
    assert d["reason"]


def test_dangling_source_endpoint_also_fails():
    g = compute_gates(edge_records=[("block:404", "next_block", "block:1")],
                      node_ids={"block:1"})["no_dangling_edge_endpoints"]
    assert g["passed"] is False
    assert g["detail"]["sample"][0]["unresolved_endpoint"] == "block:404"


def test_dangling_gate_passes_when_all_endpoints_resolve():
    g = compute_gates(edge_records=[("block:1", "next_block", "block:2")],
                      node_ids={"block:1", "block:2"})["no_dangling_edge_endpoints"]
    assert g["passed"] is True
    assert g["detail"]["namespaces_checked"] == "all"


def test_dangling_gate_is_not_restricted_to_the_block_namespace():
    """The old gate only inspected `block:` endpoints - that blind spot is why the
    lost Table 132 produced four silent dangling references."""
    g = compute_gates(edge_records=[("block:1", "references_table", "table:132")],
                      node_ids={"block:1"})["no_dangling_edge_endpoints"]
    assert g["passed"] is False


# ---------------------------------------------------------------------------
# gate independence + end-to-end failure propagation
# ---------------------------------------------------------------------------
def test_gates_are_recomputed_from_raw_inputs_not_parser_state():
    """The row census reads raw HTML and the identity inventory reads raw markdown,
    so neither can be satisfied by the parser structure it is checking."""
    inflated = _table(parsed=99, header=1, data=98, raw_html=["<tr><td>x</td></tr>"])
    g = compute_gates(tables=[inflated], md_text=GOOD_MD)["table_source_row_conservation"]
    assert g["passed"] is False and g["detail"]["sample"][0]["source_tr"] == 1


def test_failing_critical_gate_fails_the_build(tmp_path, monkeypatch):
    """A critical gate failure must stop the build, not be downgraded to a warning."""
    import argparse
    from phase1 import pipeline as mp
    from phase1 import validation as _V

    real = _V.gate_all

    def broken(self, *a, **kw):
        gates = real(self, *a, **kw)
        for g in gates:
            if g["name"] == "no_unexpected_zero_row_tables":
                g["passed"] = False
                g["detail"] = {"count": 1, "sample": [{"table_id": "table:INJECTED"}]}
        return gates

    monkeypatch.setattr(_V, "gate_all", broken)
    src = tmp_path / "spec.md"
    src.write_text(MS.cipher_suite_spec(), encoding="utf-8")
    args = argparse.Namespace(input=src, output_root=tmp_path / "out", kb_output=None,
                              no_section_text=True, no_gate=False)
    with pytest.raises(SystemExit) as exc:
        mp.MarkdownPhase1Builder(args).run()
    assert "no_unexpected_zero_row_tables" in str(exc.value)
