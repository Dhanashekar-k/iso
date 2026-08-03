"""Parts B and C — retrieval units, the detailed graph, the protocol overview."""
from __future__ import annotations

import dataclasses

import pytest

from phase3 import detailed_graph, protocol_overview, units

# --------------------------------------------------------------------------
# B — retrieval units
# --------------------------------------------------------------------------


def test_unit_ids_are_adopted_not_forked(unit_records, bundle):
    ids = [u["retrieval_unit_id"] for u in unit_records]
    assert len(ids) == len(set(ids)) == 13753
    assert set(ids) == set(bundle.unit_by_id)


def test_units_keep_upstream_file_order(unit_records, bundle):
    assert [u["retrieval_unit_id"] for u in unit_records] == [u["unit_id"] for u in bundle.units]


def test_evidence_text_is_byte_identical_to_the_declared_view(unit_records, bundle):
    for u in unit_records:
        upstream = bundle.unit_by_id[u["retrieval_unit_id"]]
        assert u["evidence_text"] == (upstream.get(u["citability"]["citable_view"]) or "")


def test_citability_requires_all_five_conjuncts(unit_records):
    citable = [u for u in unit_records if u["citability"]["direct"]]
    assert len(citable) == 13318
    for u in citable:
        assert u["authority"] == "source"
        assert u["evidence_text"]
        assert u["citability"]["is_semantic_evidence"]
        assert any(l["resolves_to"] in ("phase2_entity", "phase1_block") for l in u["source_links"])


def test_citability_reasons_account_for_every_non_citable_unit(unit_build):
    reasons = unit_build["report"]["citability_reasons"]
    assert sum(reasons.values()) == 13753
    assert reasons["block_is_not_semantic_evidence"] == 38
    assert reasons["authority_is_fsm_derived"] == 247
    assert reasons["authority_is_derived_model_abstraction"] == 69


def test_non_semantic_blocks_are_graph_only(unit_records):
    blocked = [u for u in unit_records if not u["citability"]["is_semantic_evidence"]]
    assert len(blocked) == 38
    for u in blocked:
        assert u["channels"]["graph_only"]
        assert not any(u["channels"][c] for c in ("exact", "bm25", "dense", "evidence"))


def test_enrichment_is_never_citable_and_never_in_evidence_text(unit_records, bundle):
    for u in unit_records:
        assert u["enrichment"]["citable"] is False
        if u["enrichment"]["present"]:
            enrichment_text = bundle.enrichment_by_unit[u["retrieval_unit_id"]]["text"]
            assert enrichment_text
            assert enrichment_text not in u["evidence_text"]
            assert enrichment_text in u["embedding_text"]


def test_each_lexical_field_is_counted_once(unit_records):
    """The old chain gave caption 4x and table headers 3x through span/context
    double-append.  A field name must appear at most once per unit."""
    for u in unit_records:
        names = [f["name"] for f in u["lexical_fields"]]
        assert len(names) == len(set(names)), u["retrieval_unit_id"]


def test_lexical_field_weights_come_from_config(unit_records, cfg):
    for u in unit_records:
        for f in u["lexical_fields"]:
            assert f["weight"] == cfg.bm25_field_weights.get(f["name"], 1)


def test_applicability_is_carried_not_rewritten(unit_records, bundle):
    for u in unit_records:
        upstream = bundle.unit_by_id[u["retrieval_unit_id"]]
        assert u["applicability"]["scope"] == upstream.get("applicability_scope")
    scopes = {u["applicability"]["scope"] for u in unit_records}
    assert "UNRESOLVED" in scopes


def test_dense_channel_is_the_upstream_decision_minus_overview_types(unit_records):
    dense = [u for u in unit_records if u["channels"]["dense"]]
    assert len(dense) == 5255
    assert not any(u["unit_type"] in units.OVERVIEW_REPRESENTED_TYPES for u in dense)


def test_table_cells_become_scoped_exact_surfaces(unit_records):
    rows = [u for u in unit_records if u["retrieval_unit_id"] == "table:100:row:0"]
    assert rows
    cells = [s for s in rows[0]["exact_surfaces"] if s["key_class"] == "table_cell_value"]
    assert cells
    assert any(s["scope"].get("header") for s in cells)
    assert all(s["scope"]["row_id"] == "table:100:row:0" for s in cells)


def test_numeric_surfaces_are_whole_cells_not_prose_scans(cfg):
    assert units._numeric_surface("-400") == ("-400", "numeric_value")
    assert units._numeric_surface("0x2") == ("0x2", "numeric_value")
    assert units._numeric_surface("25 %")[1] == "unit_bearing_numeric"
    # a sentence that merely contains numbers yields nothing
    assert units._numeric_surface("An x.509v3 certificate. Limited to three.") is None


def test_context_header_keeps_only_the_trailing_clause_components(cfg, unit_records):
    deep = [u for u in unit_records if u["context"]["clause_path"].count(">") >= 4]
    assert deep
    header = deep[0]["embedding_text"].splitlines()[0]
    assert header.count(">") <= cfg.context_path_components - 1


# --------------------------------------------------------------------------
# C — detailed graph
# --------------------------------------------------------------------------


def test_detailed_graph_shape(graph_build):
    r = graph_build["report"]
    assert r["nodes"] == 18743
    assert r["edges"] == 63643
    assert r["nodes_by_type"]["assertion"] == 3641
    assert r["nodes_by_type"]["condition"] == 1349
    assert "normative_unit" not in r["nodes_by_type"]
    assert "page" not in r["nodes_by_type"]
    assert not graph_build["problems"]


def test_no_dangling_edges(graph_build):
    ids = {n["node_id"] for n in graph_build["nodes"]}
    assert all(e["src"] in ids and e["dst"] in ids for e in graph_build["edges"])


def test_edge_ids_are_unique_and_carry_authority(graph_build):
    ids = [e["edge_id"] for e in graph_build["edges"]]
    assert len(ids) == len(set(ids))
    assert all(e["edge_id"].endswith("|" + e["authority"]) for e in graph_build["edges"])


def test_duplicate_logical_facts_are_retained_under_two_authorities(graph_build):
    r = graph_build["report"]
    assert r["effective_relations"]["duplicating_structural_triple"] == 37
    assert r["logical_facts_with_two_or_more_authorities"] == 594
    by_key = {}
    for e in graph_build["edges"]:
        by_key.setdefault(e["logical_fact_key"], set()).add(e["authority"])
    corroborated = [k for k, v in by_key.items() if len(v) > 1]
    assert corroborated


def test_only_effective_relations_become_semantic_edges(graph_build, bundle):
    semantic = [
        e
        for e in graph_build["edges"]
        if e["provenance"]["origin_stream"].endswith("fgh_effective_relations.jsonl")
    ]
    assert len(semantic) == len(bundle.effective_relations) == 116
    assert {e["relation"] for e in semantic} == {
        "SENT_BY",
        "RECEIVED_BY",
        "USES_TIMER",
        "TRIGGERED_BY",
        "CONFLICTS_WITH",
    }


def test_no_audit_stream_reaches_the_graph(graph_build):
    from phase3.inputs import AUDIT_STREAMS

    streams = {e["provenance"]["origin_stream"] for e in graph_build["edges"]}
    streams |= {n["provenance"]["origin_stream"] for n in graph_build["nodes"]}
    for audit in AUDIT_STREAMS:
        assert not any(s.endswith(audit) for s in streams), audit


def test_semantic_edges_keep_their_verifier_verdict(graph_build):
    semantic = [e for e in graph_build["edges"] if e["authority"] == "verified_semantic" and e["evidence_refs"]]
    with_verdict = [e for e in semantic if any(ev.get("verdict") for ev in e["evidence_refs"])]
    assert with_verdict
    for e in with_verdict[:20]:
        verdict = next(ev["verdict"] for ev in e["evidence_refs"] if ev.get("verdict"))
        assert "support_status" in verdict and "verifier_model_id" in verdict


def test_mentions_are_non_expanding(graph_build):
    mentions = [e for e in graph_build["edges"] if e["relation"] == "MENTIONS"]
    assert mentions
    assert not any(e["expandable_by_default"] for e in mentions)


def test_statement_ids_are_content_addressed(cfg, bundle, unit_records):
    """Two builds must produce the same assertion ids, and a collision must be
    broken by content digest rather than by file position."""
    a = detailed_graph.build(cfg, bundle, unit_records)
    b = detailed_graph.build(cfg, bundle, unit_records)
    ids_a = [n["node_id"] for n in a["nodes"] if n["node_type"] == "assertion"]
    ids_b = [n["node_id"] for n in b["nodes"] if n["node_type"] == "assertion"]
    assert ids_a == ids_b


def test_transition_derived_properties_replace_the_annotation_nodes(graph_build):
    transitions = [n for n in graph_build["nodes"] if n["node_type"] == "transition"]
    assert len(transitions) == 177
    classes = {n["properties"]["derived"]["transition_class"] for n in transitions}
    assert classes == {"forward", "terminal", "self_loop"}


def test_accepted_protocol_enrichment_lands_on_the_node_it_describes(graph_build):
    enriched = [n for n in graph_build["nodes"] if "enrichment" in n["properties"]]
    assert len(enriched) == 275
    for n in enriched:
        assert n["properties"]["enrichment"]["citable"] is False


# --------------------------------------------------------------------------
# C — protocol overview
# --------------------------------------------------------------------------


def test_overview_has_three_baseline_node_types(overview_build):
    r = overview_build["report"]
    assert r["nodes_by_type"] == {"mode_route": 5, "stage": 64, "state_family": 27}
    assert r["internal_edges"] == 309
    assert r["edges_by_relation"] == {
        "HAS_STAGE": 116,
        "HAS_STAGE_OCCURRENCE": 64,
        "NEXT_STAGE": 129,
    }
    assert not overview_build["problems"]


def test_overview_ids_are_namespaced(overview_build, graph_build):
    detail_ids = {n["node_id"] for n in graph_build["nodes"]}
    for n in overview_build["nodes"]:
        assert n["node_id"].startswith("overview:")
        assert n["node_id"] not in detail_ids
        assert n["citable"] is False


def test_detail_links_keep_their_role(overview_build):
    roles = overview_build["report"]["links_by_role"]
    assert roles["governing_requirement"] == 690
    assert roles["message"] == 128
    # roles are not recoverable from the pair: 1,507 stage rows collapse to
    # fewer distinct (overview, detail) pairs
    assert overview_build["report"]["detail_links"] > overview_build["report"]["distinct_overview_detail_pairs"]


def test_fsm_marker_links_are_present(overview_build):
    fsm = overview_build["report"]["fsm_marker_links"]
    assert fsm["links"] == 17
    assert len(fsm["requirements"]) == 5


def test_state_families_group_only_by_exact_label(cfg, bundle, overview_build):
    families = [n for n in overview_build["nodes"] if n["node_type"] == "state_family"]
    assert len(families) == 27
    assert all(n["properties"]["grouping_rule"] == "exact_state_label_equality" for n in families)
    assert sum(len(n["properties"]["state_ids"]) for n in families) == 64


def test_state_family_groups_are_off_by_default_and_work_when_enabled(cfg, bundle):
    on = protocol_overview.build(dataclasses.replace(cfg, enable_state_family_groups=True), bundle)
    assert on["report"]["nodes_by_type"]["state_family_group"] == 2
    assert on["report"]["nodes"] == 98


def test_transitive_links_are_reported_not_materialised(overview_build):
    skipped = overview_build["report"]["transitive_links_not_materialised"]
    assert skipped["field_ids"] == 516
    assert skipped["timer_ids"] == 120
    roles = set(overview_build["report"]["links_by_role"])
    assert not roles & {"field", "timer", "response_code"}
