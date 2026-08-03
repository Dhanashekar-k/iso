"""Part C(2) — the protocol-overview graph.

A small, deliberately coarse routing projection: 5 routes, 64 stages, 27 state
families.  It answers "which part of the protocol is this question about?" so a
broad query has an entry point that atomic evidence units cannot provide, and
every overview node descends to detailed nodes that carry the citations.

Why this is a second physical artifact rather than a layer attribute
--------------------------------------------------------------------

Three measured reasons, not a preference:

1. **Different identity space.**  Every overview id is ``overview:`` + the
   detailed id it abstracts.  The retired protocol layer instead reused the
   structural id (``anchor_signature`` rows *were* ``stage:AC:...``), so a bare
   id was not a document identity and the descent gates had to collapse
   ``(node_type, node_id)`` to a bare id — which is why they could not detect a
   type-specific orphan.
2. **Different retrieval semantics.**  Overview nodes are never citable and are
   always broad anchors.  Keeping them in a separate file makes "no overview
   node is citable" checkable by file rather than by predicate.
3. **Different load pattern.**  A broad query needs 96 nodes and 309 edges;
   loading 18,743 nodes to reach them is the wrong default for Phase 4.

What was dropped from the retired protocol layer, and where it went
--------------------------------------------------------------------

=========================== ==================================================
retired material            new home
=========================== ==================================================
64 ``anchor_signature``     properties of the overview stage node
177 ``transition_property`` ``properties.derived`` of the detailed transition
275 ``enrichment_overlay``  ``properties.enrichment`` of the node they annotate
2 ``state_family_group``    off by default; a declared ablation
6,944 attachments           replaced by 1,507 typed, direct detail links plus
                            ordinary traversal of the detailed graph
2,988 residuals             a build-report census; every field of a residual row
                            is a pure function of the two Phase 2 files, so it
                            was never an independent artifact
``ANNOTATES`` links         unnecessary once annotation nodes do not exist
=========================== ==================================================

The 6,944 attachments were mostly transitive: ``stage -> message -> field`` was
materialised as ``stage -> field``.  The detailed graph already supports that
hop, so materialising it stores the same fact twice and invites Phase 4 to count
it twice.
"""
from __future__ import annotations

from collections import Counter
from typing import Any, Mapping, Sequence

from phase3.artifacts import canonical_json, sha256_text
from phase3.config import Phase3Config
from phase3.inputs import InputBundle
from phase3.units import _SurfaceSet

OVERVIEW_SCHEMA_VERSION = "p3-overview-2"

OVERVIEW_PREFIX = "overview:"

#: Stage field -> the role name of the link it produces.  Roles are kept because
#: they are not recoverable from the (stage, target) pair: measured, the 561
#: transition role-rows collapse to 318 distinct pairs, so dropping the role
#: loses 243 distinctions (``branch`` is a subset of ``exit``; ``self_loop`` is
#: a subset of entry ∩ exit ∩ branch).
STAGE_DETAIL_ROLES: tuple[tuple[str, str], ...] = (
    ("state_id", "detailed_state"),
    ("message_ids", "message"),
    ("governing_requirement_ids", "governing_requirement"),
    ("entry_transition_ids", "entry_transition"),
    ("exit_transition_ids", "exit_transition"),
    ("branch_transition_ids", "branch_transition"),
    ("self_loop_transition_ids", "self_loop_transition"),
)

#: Deliberately NOT linked from the overview: fields, timers, response codes,
#: complex types and datatypes.  ``stage -> message -> field`` is one traversal
#: in the detailed graph; materialising 2,351 transitive rows would store the
#: same fact twice.
NOT_MATERIALISED_TRANSITIVE = ("field_ids", "timer_ids", "response_code_ids")


def _link_id(overview_id: str, relation: str, detail_id: str, role: str) -> str:
    return "overview-link:" + sha256_text(f"{overview_id}|{relation}|{detail_id}|{role}")[:16]


def _routing_text_stage(stage: Mapping[str, Any], enrichment: Mapping[str, Any] | None) -> str:
    """Deterministic, non-citable.

    ``process_text`` is Phase 2's own composed description of the stage; Phase 3
    does not paraphrase it.  Accepted enrichment is appended under explicit
    field names so a reader can see which sentences are not source text.
    """
    lines = [str(stage.get("process_text") or "").strip()]
    if enrichment:
        fields = enrichment.get("fields") or {}
        for name in sorted(fields):
            rendered = _render(fields[name])
            if rendered:
                lines.append(f"{name}: {rendered}")
    return "\n".join(x for x in lines if x)


def _render(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, bool):
        return ""
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        return "; ".join(p for p in (_render(v) for v in value) if p)
    if isinstance(value, Mapping):
        for key in ("text", "meaning", "summary", "purpose", "explanation", "label", "name", "value"):
            if key in value:
                rendered = _render(value[key])
                if rendered:
                    return rendered
    return ""


def _surfaces(node_type: str, label: str, node_id: str, detail_id: str) -> list[dict[str, Any]]:
    key_class = {
        "mode_route": "mode_route",
        "stage": "protocol_stage",
        "state_family": "protocol_routing_concept",
        "state_family_group": "protocol_routing_concept",
    }[node_type]
    s = _SurfaceSet()
    for surface in sorted({label, node_id, detail_id} - {""}):
        s.add(surface, key_class=key_class, source="overview_label")
    return s.rows()


def build(cfg: Phase3Config, bundle: InputBundle) -> dict[str, Any]:
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    links: list[dict[str, Any]] = []
    problems: list[dict[str, str]] = []

    detailed_ids = set(bundle.entity_by_id)
    stage_by_id = {s["stage_id"]: s for s in bundle.stages}

    # -- state families: exact state-label equality, nothing looser ---------
    # Measured: 64 state entities -> 27 distinct labels.  Case folding and
    # punctuation stripping merge nothing further, so a looser rule would only
    # risk merging two genuinely different states.
    families: dict[str, dict[str, Any]] = {}
    for entity in bundle.entities:
        if entity.get("canonical_type") != "state":
            continue
        facets = entity.get("metadata_facets") or {}
        label = facets.get("state_label")
        if not label:
            continue
        fam = families.setdefault(
            label, {"label": label, "state_ids": [], "stage_ids": [], "modes": []}
        )
        fam["state_ids"].append(entity["node_id"])
        fam["modes"].append(facets.get("mode"))
        stage_id = "stage:" + entity["node_id"].split(":", 1)[1]
        if stage_id in stage_by_id:
            fam["stage_ids"].append(stage_id)
        else:
            problems.append(
                {"gate": "P3-C6", "detail": f"state has no matching stage: {entity['node_id']}"}
            )

    # -- route nodes --------------------------------------------------------
    for route in sorted(bundle.routes, key=lambda r: r["route_id"]):
        rid = route["route_id"]
        oid = OVERVIEW_PREFIX + rid
        enrichment = bundle.node_enrichment_by_id.get(rid)
        text_parts = [str(route.get("route_text") or "").strip()]
        if enrichment:
            for name in sorted(enrichment.get("fields") or {}):
                rendered = _render(enrichment["fields"][name])
                if rendered:
                    text_parts.append(f"{name}: {rendered}")
        nodes.append(
            {
                "node_id": oid,
                "node_type": "mode_route",
                "label": str(route.get("title") or rid),
                "detail_node_id": rid,
                "modes": sorted({str(route.get("mode"))}) if route.get("mode") else [],
                "authority": "deterministic_derived",
                "citable": False,
                "routing_text": "\n".join(x for x in text_parts if x),
                "exact_surfaces": _surfaces("mode_route", str(route.get("title") or ""), oid, rid),
                "properties": {
                    "kind": route.get("kind"),
                    "fsm_id": route.get("fsm_id"),
                    "entry_stage": route.get("entry_stage"),
                    "exit_stage": route.get("exit_stage"),
                    "order_status": route.get("order_status"),
                    "sequence_order": list(route.get("sequence_order") or []),
                    "shared_labels": list(route.get("shared_labels") or []),
                    "actors": list(route.get("actors") or []),
                    "coverage_gaps": list(route.get("coverage_gaps") or []),
                    "stage_count": len(route.get("stage_ids") or []),
                    "enrichment": enrichment,
                },
                "provenance": {
                    "artifact": "phase2_output/deterministic/phase2_mode_routes.jsonl",
                    "upstream_id": rid,
                },
            }
        )

    # -- stage nodes --------------------------------------------------------
    for stage in sorted(bundle.stages, key=lambda s: s["stage_id"]):
        sid = stage["stage_id"]
        oid = OVERVIEW_PREFIX + sid
        enrichment = bundle.node_enrichment_by_id.get(sid)
        label = str(stage.get("state_label") or sid)
        # The retired `anchor_signature` node, verbatim, as properties.  Every
        # value is a re-sort of a phase2_stages field.
        signature = {
            key: list(stage.get(key) or [])
            for key in (
                "message_ids",
                "governing_requirement_ids",
                "entry_transition_ids",
                "exit_transition_ids",
                "branch_transition_ids",
                "self_loop_transition_ids",
                "predecessor_stage_ids",
                "successor_stage_ids",
                "timer_ids",
                "response_code_ids",
                "field_ids",
            )
        }
        nodes.append(
            {
                "node_id": oid,
                "node_type": "stage",
                "label": label,
                "detail_node_id": sid,
                "modes": [str(stage.get("mode"))] if stage.get("mode") else [],
                "authority": "deterministic_derived",
                "citable": False,
                "routing_text": _routing_text_stage(stage, enrichment),
                "exact_surfaces": _surfaces("stage", label, oid, sid),
                "properties": {
                    "fsm_id": stage.get("fsm_id"),
                    "state_id": stage.get("state_id"),
                    "is_entry": bool(stage.get("is_entry")),
                    "is_exit": bool(stage.get("is_exit")),
                    "actor_roles": list(stage.get("actor_roles") or []),
                    "governing_requirements_by_actor": stage.get("governing_requirements_by_actor") or {},
                    "coverage_gaps": list(stage.get("coverage_gaps") or []),
                    "parallel_features": list(stage.get("parallel_features") or []),
                    "narrative_status": stage.get("narrative_status"),
                    "applicability": stage.get("applicability"),
                    "signature": signature,
                    "not_materialised_transitive": {
                        k: len(stage.get(k) or []) for k in NOT_MATERIALISED_TRANSITIVE
                    },
                    "enrichment": enrichment,
                },
                "provenance": {
                    "artifact": "phase2_output/deterministic/phase2_stages.jsonl",
                    "upstream_id": sid,
                },
            }
        )

    # -- state-family nodes -------------------------------------------------
    for label in sorted(families):
        fam = families[label]
        oid = f"{OVERVIEW_PREFIX}state_family:{label}"
        modes = sorted({m for m in fam["modes"] if m})
        occurrences = sorted(set(fam["stage_ids"]))
        routing = "\n".join(
            x
            for x in (
                label,
                "protocol state family",
                "modes: " + ", ".join(modes) if modes else "",
                "occurrences: " + ", ".join(occurrences) if occurrences else "",
                "states: " + ", ".join(sorted(fam["state_ids"])),
                "grouping rule: exact_state_label_equality",
            )
            if x
        )
        nodes.append(
            {
                "node_id": oid,
                "node_type": "state_family",
                "label": label,
                "detail_node_id": None,
                "modes": modes,
                "authority": "deterministic_derived",
                "citable": False,
                "routing_text": routing,
                "exact_surfaces": _surfaces("state_family", label, oid, ""),
                "properties": {
                    "grouping_rule": "exact_state_label_equality",
                    "is_multi_mode": len(modes) > 1,
                    "state_ids": sorted(fam["state_ids"]),
                    "occurrence_stage_ids": occurrences,
                },
                "provenance": {
                    "artifact": "phase2_output/deterministic/phase2_entities.jsonl",
                    "upstream_id": None,
                },
            }
        )

    # -- optional second tier ----------------------------------------------
    groups: dict[str, list[str]] = {}
    if cfg.enable_state_family_groups:
        import re

        pattern = re.compile(r"^(AC|DC|WPT|ACDP)_(.+)$")
        for label in sorted(families):
            m = pattern.match(label)
            if m:
                groups.setdefault(m.group(2), []).append(label)
        groups = {k: v for k, v in groups.items() if len(v) >= 2}
        for residue in sorted(groups):
            members = sorted(groups[residue])
            oid = f"{OVERVIEW_PREFIX}state_family_group:{residue}"
            modes = sorted({m for lab in members for m in (families[lab]["modes"] or []) if m})
            nodes.append(
                {
                    "node_id": oid,
                    "node_type": "state_family_group",
                    "label": residue,
                    "detail_node_id": None,
                    "modes": modes,
                    "authority": "deterministic_derived",
                    "citable": False,
                    "routing_text": "\n".join(
                        [
                            residue,
                            "protocol state family group",
                            "modes: " + ", ".join(modes),
                            "member families: " + ", ".join(members),
                            "grouping rule: mode_prefix_residue",
                        ]
                    ),
                    "exact_surfaces": _surfaces("state_family_group", residue, oid, ""),
                    "properties": {
                        "grouping_rule": "mode_prefix_residue",
                        "member_family_labels": members,
                    },
                    "provenance": {
                        "artifact": "phase2_output/deterministic/phase2_entities.jsonl",
                        "upstream_id": None,
                    },
                }
            )

    node_ids = {n["node_id"] for n in nodes}

    def add_edge(src: str, relation: str, dst: str, basis: str) -> None:
        if src not in node_ids or dst not in node_ids:
            problems.append(
                {"gate": "P3-C7", "detail": f"overview edge endpoint missing: {src}|{relation}|{dst}"}
            )
            return
        edges.append(
            {
                "edge_id": f"{src}|{relation}|{dst}",
                "src": src,
                "relation": relation,
                "dst": dst,
                "directed": True,
                "authority": "deterministic_derived",
                "basis": basis,
            }
        )

    for route in sorted(bundle.routes, key=lambda r: r["route_id"]):
        for stage_id in sorted(route.get("stage_ids") or []):
            add_edge(
                OVERVIEW_PREFIX + route["route_id"],
                "HAS_STAGE",
                OVERVIEW_PREFIX + stage_id,
                "phase2_mode_routes.stage_ids",
            )
    for stage in sorted(bundle.stages, key=lambda s: s["stage_id"]):
        for succ in sorted(stage.get("successor_stage_ids") or []):
            add_edge(
                OVERVIEW_PREFIX + stage["stage_id"],
                "NEXT_STAGE",
                OVERVIEW_PREFIX + succ,
                "phase2_stages.successor_stage_ids",
            )
    for label in sorted(families):
        for stage_id in sorted(set(families[label]["stage_ids"])):
            add_edge(
                f"{OVERVIEW_PREFIX}state_family:{label}",
                "HAS_STAGE_OCCURRENCE",
                OVERVIEW_PREFIX + stage_id,
                "exact_state_label_equality",
            )
    if cfg.enable_state_family_groups:
        for residue in sorted(groups):
            for label in sorted(groups[residue]):
                add_edge(
                    f"{OVERVIEW_PREFIX}state_family_group:{residue}",
                    "HAS_MEMBER_FAMILY",
                    f"{OVERVIEW_PREFIX}state_family:{label}",
                    "mode_prefix_residue",
                )

    # -- overview -> detail links ------------------------------------------
    seen_links: set[tuple[str, str, str]] = set()

    def add_link(overview_id: str, detail_id: str, role: str, field_name: str) -> None:
        if detail_id not in detailed_ids:
            problems.append(
                {"gate": "P3-C8", "detail": f"detail link target is not a node: {detail_id}"}
            )
            return
        key = (overview_id, detail_id, role)
        if key in seen_links:
            return
        seen_links.add(key)
        links.append(
            {
                "link_id": _link_id(overview_id, "DESCENDS_TO_DETAIL", detail_id, role),
                "overview_node_id": overview_id,
                "relation": "DESCENDS_TO_DETAIL",
                "detail_node_id": detail_id,
                "detail_role": role,
                "authority": "deterministic_derived",
                "derivation": {
                    "artifact": "phase2_output/deterministic/phase2_stages.jsonl",
                    "field": field_name,
                },
            }
        )

    for stage in sorted(bundle.stages, key=lambda s: s["stage_id"]):
        oid = OVERVIEW_PREFIX + stage["stage_id"]
        add_link(oid, stage["stage_id"], "detailed_stage", "stage_id")
        for field_name, role in STAGE_DETAIL_ROLES:
            value = stage.get(field_name)
            targets = [value] if isinstance(value, str) else list(value or [])
            for target in sorted(targets):
                add_link(oid, target, role, field_name)

    fsm_link_report = {"markers": 0, "links": 0, "requirements": []}
    if cfg.include_fsm_marker_links:
        label_to_stage: dict[tuple[str, str], str] = {}
        for stage in bundle.stages:
            label_to_stage[(str(stage.get("fsm_id")), str(stage.get("state_label")))] = stage["stage_id"]
        requirements: set[str] = set()
        for marker in bundle.fsm_markers:
            fsm_link_report["markers"] += 1
            stage_id = label_to_stage.get((str(marker["fsm_id"]), str(marker["state_label"])))
            if stage_id is None:
                problems.append(
                    {
                        "gate": "P3-C9",
                        "detail": f"FSM marker state has no stage: {marker['fsm_id']}/{marker['state_label']}",
                    }
                )
                continue
            role = f"fsm_{marker['marker']}_requirement"
            before = len(links)
            add_link(
                OVERVIEW_PREFIX + stage_id,
                marker["requirement_id"],
                role,
                f"inputs/message_sequence_diagram/{marker['document']}",
            )
            if len(links) > before:
                fsm_link_report["links"] += 1
                requirements.add(marker["requirement_id"])
        fsm_link_report["requirements"] = sorted(requirements)

    nodes.sort(key=lambda n: n["node_id"])
    edges.sort(key=lambda e: e["edge_id"])
    links.sort(key=lambda l: (l["overview_node_id"], l["detail_role"], l["detail_node_id"]))

    by_type = Counter(n["node_type"] for n in nodes)
    by_relation = Counter(e["relation"] for e in edges)
    by_role = Counter(l["detail_role"] for l in links)
    reached = {l["detail_node_id"] for l in links}
    reached_units = {d for d in reached if d in bundle.unit_by_id}

    report = {
        "schema_version": OVERVIEW_SCHEMA_VERSION,
        "nodes": len(nodes),
        "nodes_by_type": {k: by_type[k] for k in sorted(by_type)},
        "internal_edges": len(edges),
        "edges_by_relation": {k: by_relation[k] for k in sorted(by_relation)},
        "detail_links": len(links),
        "links_by_role": {k: by_role[k] for k in sorted(by_role)},
        "distinct_detail_nodes_reached": len(reached),
        "distinct_retrieval_units_reached": len(reached_units),
        "distinct_overview_detail_pairs": len({(l["overview_node_id"], l["detail_node_id"]) for l in links}),
        "state_families": len(families),
        "multi_mode_families": sum(
            1 for f in families.values() if len({m for m in f["modes"] if m}) > 1
        ),
        "state_family_groups_enabled": cfg.enable_state_family_groups,
        "fsm_marker_links": fsm_link_report,
        "transitive_links_not_materialised": {
            k: sum(len(s.get(k) or []) for s in bundle.stages) for k in NOT_MATERIALISED_TRANSITIVE
        },
    }
    return {"nodes": nodes, "edges": edges, "links": links, "report": report, "problems": problems}
