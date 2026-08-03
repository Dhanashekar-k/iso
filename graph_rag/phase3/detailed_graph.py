"""Part C(1) — the detailed evidence/protocol graph.

One node registry, one edge list, four logical layers distinguished by
``authority`` and ``layer`` rather than by being separate files:

===================  ===========================================================
layer                content
===================  ===========================================================
``source_topology``  Phase 1 containment / order / ownership / reference edges,
                     projected onto the Phase 2 identity space.
``protocol_structure`` Phase 2 deterministic edges: messages, fields, types,
                     stages, states, transitions, timers, response codes.
``semantic_fact``    Verified FGH relations, plus assertion and condition
                     statement nodes and their evidence edges.
``mention``          Deterministically resolved mentions.  Non-expanding.
===================  ===========================================================

The previous implementation split ``source_topology`` and ``protocol_structure``
from ``semantic_fact`` into "structural" and "semantic" registry layers with a
third cross-layer registry to join them.  They share one identity space and a
multi-hop query crosses them in a single traversal (``requirement --MENTIONS-->
message --SENT_BY--> actor``), so the split forced every consumer to union them
back together.  What actually distinguishes them is authority, and authority is
a field.

Duplicate facts are preserved, not collapsed.  ``edge_id`` includes the
authority, so a verified ``SENT_BY`` and a deterministic ``SENT_BY`` between the
same endpoints are two rows; ``logical_fact_key`` (``src|relation|dst``) is
equal on both so Phase 4 can deduplicate at fusion time without Phase 3
destroying the corroboration.  Measured: 37 of the 116 verified relations
duplicate a deterministic triple — that is a verification finding worth
keeping.
"""
from __future__ import annotations

from collections import Counter
from typing import Any, Iterable, Mapping, Sequence

from phase3.artifacts import canonical_json, sha256_text
from phase3.config import Phase3Config
from phase3.inputs import InputBundle

GRAPH_SCHEMA_VERSION = "p3-detailed-graph-2"

LAYER_SOURCE = "source_topology"
LAYER_PROTOCOL = "protocol_structure"
LAYER_SEMANTIC = "semantic_fact"
LAYER_MENTION = "mention"

#: The relation names Phase 3 itself creates.  Everything else is the upstream's
#: own relation name, carried through unchanged.
PHASE3_RELATIONS = ("ASSERTED_IN", "EVIDENCED_BY", "CONDITIONS", "MENTIONS")

#: Deterministic transition classification, recomputed from Phase 2 transition
#: facets.  This is the information the retired ``transition_property``
#: annotation rows carried; it is a property of the transition, so it lives on
#: the transition node instead of on 177 shadow nodes that reused its id.
_TERMINAL_STATE_LABEL = "SessionStop"


def _transition_derived(facets: Mapping[str, Any], mutual: set[str]) -> dict[str, Any]:
    if facets.get("is_self_loop"):
        transition_class = "self_loop"
    elif facets.get("to_state_label") == _TERMINAL_STATE_LABEL:
        transition_class = "terminal"
    else:
        transition_class = "forward"
    return {
        "transition_class": transition_class,
        "is_return_loop": facets.get("local_id") in mutual,
    }


def _mutual_transition_ids(entities: Iterable[Mapping[str, Any]]) -> set[str]:
    """Local ids of transitions A->B for which B->A also exists in the same FSM."""
    pairs: dict[tuple[Any, Any, Any], str] = {}
    for e in entities:
        if e.get("canonical_type") != "transition":
            continue
        f = e.get("metadata_facets") or {}
        pairs[(f.get("fsm_id"), f.get("from_state"), f.get("to_state"))] = f.get("local_id")
    mutual: set[str] = set()
    for (fsm, a, b), local in pairs.items():
        if (fsm, b, a) in pairs and a != b:
            if local:
                mutual.add(local)
    return mutual


class _Builder:
    def __init__(self, cfg: Phase3Config, bundle: InputBundle) -> None:
        self.cfg = cfg
        self.bundle = bundle
        self.nodes: dict[str, dict[str, Any]] = {}
        self.edges: list[dict[str, Any]] = []
        self._edge_ids: set[str] = set()
        self.problems: list[dict[str, str]] = []
        self.non_expandable = set(cfg.non_expandable_relations)

    # -- primitives --------------------------------------------------------

    def add_node(
        self,
        node_id: str,
        node_type: str,
        layer: str,
        authority: str,
        properties: Mapping[str, Any],
        *,
        citable: bool,
        evidence: Sequence[Mapping[str, Any]] = (),
        origin_stream: str,
        surfaces: Sequence[Mapping[str, Any]] = (),
    ) -> None:
        if node_id in self.nodes:
            self.problems.append({"gate": "P3-C1", "detail": f"duplicate node id: {node_id}"})
            return
        self.nodes[node_id] = {
            "node_id": node_id,
            "node_type": node_type,
            "layer": layer,
            "authority": authority,
            "citable": citable,
            "retrieval_unit_id": node_id if node_id in self.bundle.unit_by_id else None,
            "properties": dict(properties),
            "surfaces": list(surfaces),
            "evidence_refs": list(evidence),
            "provenance": {"origin_stream": origin_stream},
        }

    def add_edge(
        self,
        src: str,
        relation: str,
        dst: str,
        *,
        layer: str,
        authority: str,
        traversal_class: str,
        origin_stream: str,
        evidence: Sequence[Mapping[str, Any]] = (),
        extra: Mapping[str, Any] | None = None,
    ) -> None:
        edge_id = f"{src}|{relation}|{dst}|{authority}"
        if edge_id in self._edge_ids:
            self.problems.append({"gate": "P3-C2", "detail": f"duplicate edge id: {edge_id}"})
            return
        if src not in self.nodes or dst not in self.nodes:
            self.problems.append(
                {"gate": "P3-C3", "detail": f"edge endpoint is not a node: {edge_id}"}
            )
            return
        self._edge_ids.add(edge_id)
        record: dict[str, Any] = {
            "edge_id": edge_id,
            "src": src,
            "relation": relation,
            "dst": dst,
            "directed": True,
            "layer": layer,
            "authority": authority,
            "traversal_class": traversal_class,
            "expandable_by_default": relation not in self.non_expandable,
            "logical_fact_key": f"{src}|{relation}|{dst}",
            "evidence_refs": list(evidence),
            "provenance": {"origin_stream": origin_stream},
        }
        if extra:
            record.update(extra)
        self.edges.append(record)

    # -- stages ------------------------------------------------------------

    def build_entity_nodes(self) -> None:
        b = self.bundle
        mutual = _mutual_transition_ids(b.entities)
        unit_citable = {
            u["retrieval_unit_id"]: u["citability"]["direct"] for u in self._unit_records
        }
        for e in b.entities:
            nid = e["node_id"]
            ctype = e["canonical_type"]
            authority = e.get("authority") or "deterministic_derived"
            facets = dict(e.get("metadata_facets") or {})
            properties: dict[str, Any] = {
                "name": e.get("name"),
                "canonical_type": ctype,
                "conflict_status": e.get("conflict_status"),
                "validation_status": e.get("validation_status"),
                "facets": facets,
            }
            if ctype == "transition":
                properties["derived"] = _transition_derived(facets, mutual)
            if ctype == "block":
                properties["locator"] = b.block_locator_by_id.get(nid)
                properties["is_semantic_evidence"] = nid not in b.non_semantic_block_ids
            enrichment = b.node_enrichment_by_id.get(nid)
            if enrichment:
                properties["enrichment"] = enrichment
            self.add_node(
                nid,
                ctype,
                LAYER_SOURCE if authority == "source" else LAYER_PROTOCOL,
                authority,
                properties,
                citable=bool(unit_citable.get(nid, False)),
                evidence=[{"retrieval_unit_id": nid}] if nid in b.unit_by_id else [],
                origin_stream="phase2_output/deterministic/phase2_entities.jsonl",
                surfaces=b.surfaces_by_entity.get(nid, []),
            )

    def build_topology_edges(self) -> None:
        for e in self.bundle.phase1_topology_edges:
            self.add_edge(
                e["src"],
                e["relation"],
                e["dst"],
                layer=LAYER_SOURCE,
                authority="source",
                traversal_class=e["traversal_class"],
                origin_stream="phase1_output/edges.jsonl",
                extra={"phase1_triple": e["phase1_triple"]},
            )

    def build_structural_edges(self) -> None:
        for e in self.bundle.phase2_structural_edges:
            self.add_edge(
                e["src"],
                e["relation"],
                e["dst"],
                layer=LAYER_PROTOCOL,
                authority=e.get("authority") or "deterministic_derived",
                traversal_class=e.get("traversal_class") or "protocol",
                origin_stream="phase2_output/deterministic/phase2_structural_edges.jsonl",
                evidence=e.get("evidence") or (),
                extra={
                    "support_status": e.get("support_status"),
                    "validation_status": e.get("validation_status"),
                    "upstream_edge_id": e.get("edge_id"),
                    "applicability": e.get("applicability") or [],
                    "conflicts": e.get("conflicts") or [],
                },
            )

    def build_effective_relations(self) -> dict[str, Any]:
        structural_triples = {
            (e["src"], e["relation"], e["dst"]) for e in self.bundle.phase2_structural_edges
        }
        by_relation: Counter[str] = Counter()
        novel = 0
        conflicting = 0
        for r in self.bundle.effective_relations:
            triple = (r["src"], r["relation"], r["dst"])
            duplicates = triple in structural_triples
            if not duplicates:
                novel += 1
            if r.get("has_conflicting_support"):
                conflicting += 1
            by_relation[r["relation"]] += 1
            evidence = [
                {
                    "source_unit_id": s.get("source_unit_id"),
                    "quote": s.get("quote"),
                    "evidence_digest": s.get("evidence_digest"),
                    "proposal_id": s.get("proposal_id"),
                    "family": s.get("family"),
                    "generator_family": s.get("generator_family"),
                    "grounding_class": s.get("grounding_class"),
                    "support_type": s.get("support_type"),
                    "final_disposition": s.get("final_disposition"),
                    "verdict": s.get("verdict"),
                    "edge_identity": s.get("edge_identity"),
                }
                for s in (r.get("supports") or [])
            ]
            self.add_edge(
                r["src"],
                r["relation"],
                r["dst"],
                layer=LAYER_SEMANTIC,
                authority="verified_semantic",
                traversal_class="semantic",
                origin_stream="phase2_output/fgh/fgh_effective_relations.jsonl",
                evidence=evidence,
                extra={
                    "support_status": "verified_published",
                    "direction": r.get("direction"),
                    "support_count": r.get("support_count"),
                    "distinct_source_units": list(r.get("distinct_source_units") or []),
                    "has_conflicting_support": bool(r.get("has_conflicting_support")),
                    "conflicting_supports": r.get("conflicting_supports") or [],
                    "unpublished_supports": r.get("unpublished_supports") or [],
                    "conflict_policy": r.get("conflict_policy"),
                    "pipeline_version": r.get("pipeline_version"),
                    "duplicates_structural_edge": duplicates,
                },
            )
        return {
            "relations": len(self.bundle.effective_relations),
            "by_relation": {k: by_relation[k] for k in sorted(by_relation)},
            "novel": novel,
            "duplicating_structural_triple": len(self.bundle.effective_relations) - novel,
            "with_conflicting_support": conflicting,
        }

    def _statement_ids(self, records: Sequence[Mapping[str, Any]], prefix: str) -> list[str]:
        """Content-addressed ids; a collision is broken by digest, never by row order."""
        counts = Counter(r["item_id"] for r in records)
        out: list[str] = []
        for r in records:
            item_id = r["item_id"]
            tail = item_id.split(":", 1)[-1]
            if counts[item_id] > 1:
                out.append(f"{prefix}:{tail}:{sha256_text(canonical_json(r))[:12]}")
            else:
                out.append(f"{prefix}:{tail}")
        return out

    def build_assertions(self) -> dict[str, Any]:
        records = self.bundle.atomic_assertions
        ids = self._statement_ids(records, "assertion")
        edges = 0
        for node_id, a in zip(ids, records):
            value = a.get("value") or {}
            self.add_node(
                node_id,
                "assertion",
                LAYER_SEMANTIC,
                "verified_semantic",
                {
                    "actor": value.get("actor"),
                    "modality": value.get("modality"),
                    "action": value.get("action"),
                    "object": value.get("object"),
                    "polarity": value.get("polarity"),
                    "family": a.get("family"),
                    "field_path": a.get("field_path"),
                    "source_position": a.get("source_position"),
                    "upstream_item_id": a.get("item_id"),
                    "grounding_class": a.get("grounding_class"),
                },
                citable=False,
                evidence=[
                    {
                        "source_unit_id": a.get("source_unit_id"),
                        "quote": value.get("quote"),
                        "evidence_ids": list(a.get("evidence_ids") or []),
                        "call_id": a.get("call_id"),
                    }
                ],
                origin_stream="phase2_output/fgh/fgh_atomic_assertions.jsonl",
            )
        for node_id, a in zip(ids, records):
            src_unit = a.get("source_unit_id")
            if src_unit in self.nodes:
                self.add_edge(
                    node_id,
                    "ASSERTED_IN",
                    src_unit,
                    layer=LAYER_SEMANTIC,
                    authority="verified_semantic",
                    traversal_class="semantic",
                    origin_stream="phase2_output/fgh/fgh_atomic_assertions.jsonl",
                )
                edges += 1
            for ev in sorted({e for e in (a.get("evidence_ids") or []) if e in self.nodes}):
                self.add_edge(
                    node_id,
                    "EVIDENCED_BY",
                    ev,
                    layer=LAYER_SEMANTIC,
                    authority="verified_semantic",
                    traversal_class="semantic",
                    origin_stream="phase2_output/fgh/fgh_atomic_assertions.jsonl",
                )
                edges += 1
        return {"assertions": len(records), "edges": edges, "id_collisions": len(records) - len(set(ids))}

    def build_conditions(self) -> dict[str, Any]:
        records = self.bundle.structured_conditions
        ids = self._statement_ids(records, "condition")
        edges = 0
        unlinked = 0
        for node_id, c in zip(ids, records):
            value = c.get("value") or {}
            self.add_node(
                node_id,
                "condition",
                LAYER_SEMANTIC,
                "verified_semantic",
                {
                    "kind": value.get("kind"),
                    "scope": value.get("scope"),
                    "subject": value.get("subject"),
                    "operator": value.get("operator"),
                    "value": value.get("value"),
                    "value_type": value.get("value_type"),
                    "original_text": value.get("original_text"),
                    "structure_status": value.get("structure_status"),
                    "family": c.get("family"),
                    "field_path": c.get("field_path"),
                    "upstream_item_id": c.get("item_id"),
                },
                citable=False,
                evidence=[
                    {
                        "source_unit_id": c.get("source_unit_id"),
                        "quote": value.get("quote"),
                        "evidence_ids": list(c.get("evidence_ids") or []),
                        "call_id": c.get("call_id"),
                    }
                ],
                origin_stream="phase2_output/fgh/fgh_structured_conditions.jsonl",
            )
        for node_id, c in zip(ids, records):
            src_unit = c.get("source_unit_id")
            if src_unit in self.nodes:
                self.add_edge(
                    node_id,
                    "CONDITIONS",
                    src_unit,
                    layer=LAYER_SEMANTIC,
                    authority="verified_semantic",
                    traversal_class="semantic",
                    origin_stream="phase2_output/fgh/fgh_structured_conditions.jsonl",
                )
                edges += 1
            else:
                # A condition whose target is not established stays unlinked.
                # Attaching it to a guess would invent a condition target, which
                # the permission map forbids outright.
                unlinked += 1
        return {
            "conditions": len(records),
            "edges": edges,
            "unlinked_no_established_target": unlinked,
            "id_collisions": len(records) - len(set(ids)),
        }

    def build_mentions(self) -> int:
        count = 0
        for m in self.bundle.resolved_mentions:
            self.add_edge(
                m["source_unit_id"],
                "MENTIONS",
                m["target_id"],
                layer=LAYER_MENTION,
                authority="deterministic_mention",
                traversal_class="mention",
                origin_stream="phase2_output/fgh/fgh_open_mentions.jsonl",
                evidence=[
                    {
                        "source_unit_id": m["source_unit_id"],
                        "surface": m["surface"],
                        "zone": m["zone"],
                        "mention_id": m["mention_id"],
                    }
                ],
                extra={
                    "resolution_method": "upstream_resolution",
                    "normalised_surface": m["normalised_surface"],
                    "upstream_status": m["status"],
                    "scope_key": m["scope_key"],
                },
            )
            count += 1
        return count


def build(cfg: Phase3Config, bundle: InputBundle, unit_records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    builder = _Builder(cfg, bundle)
    builder._unit_records = list(unit_records)  # citability is decided once, in units.py

    builder.build_entity_nodes()
    builder.build_topology_edges()
    builder.build_structural_edges()
    relation_report = builder.build_effective_relations()
    assertion_report = builder.build_assertions()
    condition_report = builder.build_conditions()
    mention_edges = builder.build_mentions()

    nodes = [builder.nodes[k] for k in sorted(builder.nodes)]
    edges = sorted(builder.edges, key=lambda e: e["edge_id"])

    node_types = Counter(n["node_type"] for n in nodes)
    node_layers = Counter(n["layer"] for n in nodes)
    edge_layers = Counter(e["layer"] for e in edges)
    edge_authorities = Counter(e["authority"] for e in edges)
    edge_relations = Counter(e["relation"] for e in edges)

    fact_keys = Counter(e["logical_fact_key"] for e in edges)
    corroborated = sum(1 for v in fact_keys.values() if v > 1)

    report = {
        "schema_version": GRAPH_SCHEMA_VERSION,
        "nodes": len(nodes),
        "edges": len(edges),
        "nodes_by_type": {k: node_types[k] for k in sorted(node_types)},
        "nodes_by_layer": {k: node_layers[k] for k in sorted(node_layers)},
        "citable_nodes": sum(1 for n in nodes if n["citable"]),
        "nodes_with_retrieval_unit": sum(1 for n in nodes if n["retrieval_unit_id"]),
        "nodes_with_enrichment": sum(1 for n in nodes if "enrichment" in n["properties"]),
        "edges_by_layer": {k: edge_layers[k] for k in sorted(edge_layers)},
        "edges_by_authority": {k: edge_authorities[k] for k in sorted(edge_authorities)},
        "edges_by_relation": {k: edge_relations[k] for k in sorted(edge_relations)},
        "distinct_logical_facts": len(fact_keys),
        "logical_facts_with_two_or_more_authorities": corroborated,
        "non_expandable_edges": sum(1 for e in edges if not e["expandable_by_default"]),
        "effective_relations": relation_report,
        "assertions": assertion_report,
        "conditions": condition_report,
        "mention_edges": mention_edges,
        "phase1_topology": bundle.topology_report,
    }
    return {"nodes": nodes, "edges": edges, "report": report, "problems": builder.problems}


def to_networkx(nodes: Sequence[Mapping[str, Any]], edges: Sequence[Mapping[str, Any]]):
    """A traversal-ready view.  The JSONL remains the source of truth.

    Kept in Phase 3 because the validator needs it and because Phase 4 should
    not have to guess the edge-key convention: parallel edges are keyed by
    ``edge_id``, which is what makes the two-authority rows addressable.
    """
    import networkx as nx  # local import: the build itself does not need it

    g = nx.MultiDiGraph()
    for n in nodes:
        g.add_node(n["node_id"], **{k: v for k, v in n.items() if k != "node_id"})
    for e in edges:
        g.add_edge(
            e["src"],
            e["dst"],
            key=e["edge_id"],
            **{k: v for k, v in e.items() if k not in ("src", "dst")},
        )
    return g
