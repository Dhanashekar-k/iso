"""Part A — the sole upstream reader.

No other Phase 3 module opens a path under ``phase1_output/`` or
``phase2_output/``.  The previous implementation had two readers: ``inputs.py``
and a hard-coded one inside the protocol builder, which meant two
interpretations of the same field and a config path override that governed only
half the build.  Gate ``P3-B2`` fails the build if a second reader appears.

What is loaded, and why each file earns its place
-------------------------------------------------

**Phase 2 is the spine.**  ``phase2_entities.jsonl`` republishes every useful
Phase 1 node identity together with richer metadata (measured: the Phase 1 node
set minus 1,624 ``normative_unit`` + 7 ``unresolved_reference`` + 1 synthetic
``page``, plus 1,465 protocol entities Phase 1 never had).  Its
``metadata_facets`` carry section hierarchy, clause paths, captions, table
headers, table-row cells and ``is_semantic_evidence``.  So Phase 3 does **not**
reload ``nodes.jsonl``, ``sections.jsonl``, ``tables.jsonl``, ``figures.jsonl``,
``definitions.jsonl``, ``source_units.jsonl``, ``requirements_index.jsonl`` or
``normative_units.jsonl``; every field it would want is already here, and
loading them twice creates two versions of one fact.

**Three Phase 1 files remain genuinely required**, each for something Phase 2
does not republish:

* ``manifest.json`` — Phase 1 identity, the source digest, and the declared
  hashes of the two files below.
* ``blocks.jsonl`` — ``source_line_no`` / ``line_no`` / ``physical_page``.
  Phase 2 carries block ids and text but no locator, and a citation that cannot
  say where in the source it came from is not traceable.
* ``edges.jsonl`` — the document topology (containment, order, ownership,
  references).  Phase 2 publishes protocol edges only.

**The four FSM sequence files remain an input**, against the recommendation in
``PHASE3_SIX_PART_REDESIGN.md`` §3.2.  Measured: their ``entry_point`` /
``exit_point`` blocks name five requirements (``V2G20-1463``, ``-1483``,
``-1632``, ``-1633``, ``-1746``) that appear in no ``stage.governing_requirement_ids``
list, no ``GOVERNS`` edge and no ``BELONGS_TO_STAGE`` edge.  Dropping the input
loses five real entry/exit facts.

Authority classes
-----------------

Six classes, and only the first four may reach a retrieval artifact:

``source_evidence``
    Phase 1 records and Phase 2 source-authority entities.  Quotable.
``deterministic_structure``
    Phase 1 topology, Phase 2 structural edges, stages, routes.  Not quotable;
    a projection, never an interpretation.
``verified_semantic``
    ``fgh_effective_relations``, ``fgh_atomic_assertions``,
    ``fgh_structured_conditions``.  Facts with support records.
``retrieval_enrichment``
    ``accepted_overlay`` fields and resolved mentions.  May enter search text.
    Never a citation, never a graph fact.
``lexicon``
    ``fgh_canonical_entities`` / ``fgh_canonical_aliases``.  Node **properties**
    only; creates zero nodes.
``audit_only`` / ``execution``
    Counted and reported, never read for content.
"""
from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping

from phase3.artifacts import (
    canonical_json,
    logical_path,
    normalise_path,
    read_json,
    read_jsonl,
    sha256_file,
    sha256_text,
)
from phase3.config import Phase3Config


class InputContractError(RuntimeError):
    """An approved input is missing, unreadable, or of an unaccepted schema."""


# --------------------------------------------------------------------------
# stream permissions — the project's rules in machine-readable form
# --------------------------------------------------------------------------

SOURCE_EVIDENCE = "source_evidence"
DETERMINISTIC_STRUCTURE = "deterministic_structure"
VERIFIED_SEMANTIC = "verified_semantic"
RETRIEVAL_ENRICHMENT = "retrieval_enrichment"
LEXICON = "lexicon"
AUDIT_ONLY = "audit_only"
EXECUTION = "execution"

#: ``logical path -> authority class``.  Everything Phase 3 may see.
STREAM_PERMISSIONS: dict[str, str] = {
    "phase1_output/manifest.json": DETERMINISTIC_STRUCTURE,
    "phase1_output/blocks.jsonl": SOURCE_EVIDENCE,
    "phase1_output/edges.jsonl": DETERMINISTIC_STRUCTURE,
    "phase2_output/deterministic/phase2_manifest.json": DETERMINISTIC_STRUCTURE,
    "phase2_output/deterministic/phase2_validation_report.json": EXECUTION,
    "phase2_output/deterministic/phase2_retrieval_units.jsonl": SOURCE_EVIDENCE,
    "phase2_output/deterministic/phase2_entities.jsonl": DETERMINISTIC_STRUCTURE,
    "phase2_output/deterministic/phase2_structural_edges.jsonl": DETERMINISTIC_STRUCTURE,
    "phase2_output/deterministic/phase2_stages.jsonl": DETERMINISTIC_STRUCTURE,
    "phase2_output/deterministic/phase2_mode_routes.jsonl": DETERMINISTIC_STRUCTURE,
    "phase2_output/fgh/manifest.json": DETERMINISTIC_STRUCTURE,
    "phase2_output/fgh/fgh_effective_relations.jsonl": VERIFIED_SEMANTIC,
    "phase2_output/fgh/fgh_atomic_assertions.jsonl": VERIFIED_SEMANTIC,
    "phase2_output/fgh/fgh_structured_conditions.jsonl": VERIFIED_SEMANTIC,
    "phase2_output/fgh/fgh_canonical_entities.jsonl": LEXICON,
    "phase2_output/fgh/fgh_canonical_aliases.jsonl": LEXICON,
    "phase2_output/fgh/fgh_open_mentions.jsonl": RETRIEVAL_ENRICHMENT,
    "phase2_output/full_run/accepted_overlay.jsonl": RETRIEVAL_ENRICHMENT,
}

#: Counted, never opened for content.  The note on each is the reason it would
#: be a mistake to promote it, and the reason it is retained upstream.
AUDIT_STREAMS: dict[str, str] = {
    "fgh_relation_proposals.jsonl": (
        "6,063 candidates of which 116 publish; the rest are the audit trail of "
        "a rejection, not a fact"
    ),
    "fgh_verifier_verdicts.jsonl": (
        "join through fgh_effective_relations.supports[].verdict only; a "
        "standalone verdict is not an acceptance"
    ),
    "fgh_rejected_items.jsonl": "retention is not acceptance",
    "fgh_unresolved_records.jsonl": "retention is not acceptance",
    "fgh_unresolved_candidates.jsonl": "retention is not acceptance",
    "fgh_conflicts.jsonl": (
        "both sides are already carried by the effective relation record; "
        "first- or last-write-wins would erase the finding"
    ),
    "fgh_applicability_candidates.jsonl": (
        "a candidate scope is not a scope; absence of scope is UNRESOLVED, "
        "never COMMON"
    ),
    "fgh_hierarchy_candidates.jsonl": "candidates do not create hierarchy nodes",
    "fgh_parsed_items.jsonl": "pre-reconciliation parse",
    "fgh_reconciled_items.jsonl": "pre-acceptance reconciliation",
    "fgh_accepted_items.jsonl": (
        "already represented by the typed streams; loading it double-counts"
    ),
    "fgh_source_family_semantics.jsonl": (
        "PRE-acceptance parse: it still contains the summaries the pipeline "
        "withheld. Using it as enrichment imports withheld claims"
    ),
    "fgh_raw_responses.jsonl": "raw model output; never embedded",
}

#: Held for Phase 4 evaluation.  Never a graph edge.
EVALUATION_GOLD = {"phase2_dependency_chains.jsonl": "Phase 4 evaluation gold"}

_ARTICLE_RE = re.compile(r"^(the|a|an)\s+", re.IGNORECASE)


def normalise_surface(surface: str) -> str:
    """NFKC, collapse whitespace, casefold, strip at most one leading article.

    That is the whole of it.  No stemming, no fuzzy matching, no clustering and
    no model: the original surface is always retained beside the key.
    """
    text = unicodedata.normalize("NFKC", surface or "").strip()
    text = re.sub(r"\s+", " ", text).casefold()
    return _ARTICLE_RE.sub("", text).strip()


# --------------------------------------------------------------------------
# the bundle
# --------------------------------------------------------------------------


@dataclass
class InputBundle:
    """Normalised upstream content.  Builders read only from here."""

    identities: dict[str, Any] = field(default_factory=dict)
    artifact_inventory: list[dict[str, Any]] = field(default_factory=list)
    problems: list[dict[str, str]] = field(default_factory=list)

    units: list[dict[str, Any]] = field(default_factory=list)
    unit_by_id: dict[str, dict[str, Any]] = field(default_factory=dict)
    entities: list[dict[str, Any]] = field(default_factory=list)
    entity_by_id: dict[str, dict[str, Any]] = field(default_factory=dict)

    block_locator_by_id: dict[str, dict[str, Any]] = field(default_factory=dict)
    non_semantic_block_ids: set[str] = field(default_factory=set)

    phase1_topology_edges: list[dict[str, Any]] = field(default_factory=list)
    phase2_structural_edges: list[dict[str, Any]] = field(default_factory=list)

    stages: list[dict[str, Any]] = field(default_factory=list)
    routes: list[dict[str, Any]] = field(default_factory=list)
    fsm_markers: list[dict[str, Any]] = field(default_factory=list)

    effective_relations: list[dict[str, Any]] = field(default_factory=list)
    atomic_assertions: list[dict[str, Any]] = field(default_factory=list)
    structured_conditions: list[dict[str, Any]] = field(default_factory=list)

    surfaces_by_entity: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    resolved_mentions: list[dict[str, Any]] = field(default_factory=list)
    mention_report: dict[str, Any] = field(default_factory=dict)

    enrichment_by_unit: dict[str, dict[str, Any]] = field(default_factory=dict)
    node_enrichment_by_id: dict[str, dict[str, Any]] = field(default_factory=dict)
    enrichment_report: dict[str, Any] = field(default_factory=dict)

    audit_counts: dict[str, dict[str, Any]] = field(default_factory=dict)
    census: dict[str, Any] = field(default_factory=dict)
    topology_report: dict[str, Any] = field(default_factory=dict)

    def semantic_inputs(self, cfg: Phase3Config) -> dict[str, Any]:
        """The identity-bearing view of the upstream, for ``p3b1:``."""
        return {
            "phase1": self.identities["phase1"],
            "phase2_deterministic": self.identities["phase2_deterministic"],
            "fgh": self.identities["fgh"],
            "accepted_overlay_sha256": self.identities["accepted_overlay_sha256"],
            "fsm_sequence_sha256": self.identities["fsm_sequence_sha256"],
            "config_digest": cfg.config_digest(),
        }


# --------------------------------------------------------------------------
# path approval
# --------------------------------------------------------------------------


def assert_approved_path(path: Path, cfg: Phase3Config) -> None:
    p = normalise_path(path)
    if cfg.reject_archive_paths:
        parts = set(p.parts)
        if "archive" in parts or "_to_delete" in parts:
            raise InputContractError(
                f"refusing to read a retired tree: {logical_path(p, cfg.repo_root)}"
            )
    for root in cfg.approved_input_paths.values():
        root_n = normalise_path(root)
        if p == root_n or root_n in p.parents:
            return
    raise InputContractError(
        f"path is not under an approved input root: {logical_path(p, cfg.repo_root)}"
    )


def _read_manifest(path: Path, cfg: Phase3Config) -> dict[str, Any]:
    assert_approved_path(path, cfg)
    if not path.is_file():
        raise InputContractError(f"missing upstream manifest: {logical_path(path, cfg.repo_root)}")
    data = read_json(path)
    if not isinstance(data, Mapping):
        raise InputContractError(f"manifest is not a mapping: {path}")
    return dict(data)


def _identity(manifest: Mapping[str, Any], keys: Iterable[str]) -> Any:
    for k in keys:
        if manifest.get(k):
            return manifest[k]
        nested = manifest.get("identity")
        if isinstance(nested, Mapping) and nested.get(k):
            return nested[k]
    return None


def _verify_declared_digests(
    root: Path, manifest: Mapping[str, Any], cfg: Phase3Config, label: str, bundle: InputBundle
) -> None:
    artifacts = manifest.get("artifacts") or {}
    if not isinstance(artifacts, Mapping):
        return
    for name in sorted(artifacts):
        entry = artifacts[name]
        if not isinstance(entry, Mapping):
            continue
        declared = entry.get("sha256")
        if isinstance(declared, str) and declared.startswith("sha256:"):
            declared = declared.split(":", 1)[1]
        path = root / name
        record: dict[str, Any] = {
            "upstream": label,
            "logical_path": logical_path(path, cfg.repo_root),
            "records": entry.get("records", entry.get("record_count")),
        }
        if not path.is_file():
            record["status"] = "missing"
            bundle.problems.append(
                {"gate": "P3-A1", "detail": f"{label}: declared artifact missing: {name}"}
            )
        else:
            actual = sha256_file(path)
            record["sha256"] = actual
            record["bytes"] = path.stat().st_size
            if declared and actual != declared:
                record["status"] = "digest_mismatch"
                bundle.problems.append(
                    {"gate": "P3-A1", "detail": f"{label}: declared sha256 does not verify: {name}"}
                )
            else:
                record["status"] = "verified" if declared else "present_no_declared_digest"
        bundle.artifact_inventory.append(record)


# --------------------------------------------------------------------------
# Phase 1 topology normalisation
# --------------------------------------------------------------------------

OWNERSHIP_RELATIONS = frozenset(
    {
        "defines_requirement",
        "section_defines_requirement",
        "contains_block",
        "contains_source_unit",
        "contains_table",
        "contains_figure",
        "contains_definition",
        "contains_abbreviation",
        "has_block",
        "has_row",
        "has_segment",
        "has_source_block",
        "has_note",
        "has_example",
        "has_subsection",
    }
)

REFERENCE_RELATIONS = frozenset(
    {
        "references_requirement",
        "referenced_by",
        "references_clause",
        "references_table",
        "references_figure",
        "references_annex",
        "table_row_references_requirement",
        "encountered_artifact",
        "conflicting_definition",
        "expands_to_definition",
        "has_alias_abbreviation",
        "has_unresolved_continuation",
        "has_unresolved_association",
        "continues_requirement",
    }
)

ORDER_RELATIONS = frozenset({"next_block", "next_source_unit", "appears_in_section"})


def _traversal_class(relation: str) -> str:
    if relation in OWNERSHIP_RELATIONS:
        return "ownership"
    if relation in REFERENCE_RELATIONS:
        return "reference"
    if relation in ORDER_RELATIONS:
        return "order"
    return "containment"


def _normalise_phase1_edges(
    raw_edges: list[dict[str, Any]], known: set[str], cfg: Phase3Config
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Project Phase 1 edges onto the Phase 2 identity space.

    Three deterministic transformations, all reversible from the retained
    provenance:

    1. ``requirement --has_normative_unit--> normative_unit`` is dropped: the
       normative unit is a 1:1 body layer for 1,624 of 1,631 requirements and
       carrying it doubles the requirement node population for no traversal.
    2. an endpoint ``normative_unit:<REQ>`` becomes ``requirement:<REQ>``, so
       the 1,946 ``has_note`` / ``has_segment`` / ``has_example`` /
       ``encountered_artifact`` / ``conflicting_definition`` /
       ``has_unresolved_association`` edges survive with their evidence.
    3. an edge whose endpoint is an ``unresolved_reference`` is dropped and
       counted.  An unresolved clause pointer is a validation finding, not a
       node; inventing one would create a graph object the source never named.
    """
    report = {
        "input_edges": len(raw_edges),
        "dropped_has_normative_unit": 0,
        "rewritten_normative_unit_endpoints": 0,
        "dropped_unresolved_reference": 0,
        "dropped_unknown_endpoint": 0,
        "unresolved_reference_targets": [],
        "collapsed_duplicates": 0,
    }
    out: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for e in raw_edges:
        src, relation, dst = e.get("source"), e.get("relation"), e.get("target")
        if not (isinstance(src, str) and isinstance(relation, str) and isinstance(dst, str)):
            continue
        original = (src, relation, dst)
        if cfg.collapse_normative_units and relation == "has_normative_unit":
            report["dropped_has_normative_unit"] += 1
            continue
        rewritten = False
        if cfg.collapse_normative_units:
            if src.startswith("normative_unit:"):
                src = "requirement:" + src.split(":", 1)[1]
                rewritten = True
            if dst.startswith("normative_unit:"):
                dst = "requirement:" + dst.split(":", 1)[1]
                rewritten = True
        if rewritten:
            report["rewritten_normative_unit_endpoints"] += 1
        # Phase 1 emits these as `unresolved:<kind>:<label>` (measured: 7 nodes,
        # 10 incident edges — 5 clause pointers, 4 figure pointers, 1 annex).
        if src.startswith("unresolved:") or dst.startswith("unresolved:"):
            report["dropped_unresolved_reference"] += 1
            report["unresolved_reference_targets"].append(
                {"source": original[0], "relation": original[1], "target": original[2]}
            )
            continue
        if src not in known or dst not in known:
            report["dropped_unknown_endpoint"] += 1
            continue
        key = (src, relation, dst)
        if key in seen:
            report["collapsed_duplicates"] += 1
            continue
        seen.add(key)
        out.append(
            {
                "src": src,
                "relation": relation,
                "dst": dst,
                "traversal_class": _traversal_class(relation),
                "phase1_triple": list(original),
            }
        )
    report["output_edges"] = len(out)
    report["unresolved_reference_targets"].sort(key=lambda r: (r["source"], r["relation"], r["target"]))
    return out, report


# --------------------------------------------------------------------------
# enrichment
# --------------------------------------------------------------------------

_ENRICHMENT_TEXT_KEYS = (
    "text",
    "meaning",
    "summary",
    "purpose",
    "explanation",
    "guidance",
    "function",
    "label",
    "name",
    "value",
)


def _render_value(value: Any) -> str:
    """Render an accepted overlay value as retrieval text.

    ``quote`` is deliberately absent from the key list.  A verbatim source
    quote belongs to ``evidence_text``; copying it into a non-citable view is
    precisely the confusion the evidence/enrichment split exists to prevent.
    """
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, bool):  # before the numeric branch: bool is an int
        return ""
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        return "; ".join(p for p in (_render_value(v) for v in value) if p)
    if isinstance(value, Mapping):
        for key in _ENRICHMENT_TEXT_KEYS:
            if key in value:
                rendered = _render_value(value[key])
                if rendered:
                    return rendered
        return ""
    return ""


def _collect_enrichment(
    overlay_path: Path, unit_ids: set[str], cfg: Phase3Config
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    if not cfg.use_accepted_overlay:
        return {}, {
            "enabled": False,
            "rows_considered": 0,
            "rows_accepted": 0,
            "units_with_enrichment": 0,
            "orphan_rows": 0,
            "orphan_unit_ids": 0,
            "orphan_rows_passing_filter": 0,
            "by_field": {},
        }

    allow = set(cfg.enrichment_fields)
    dispositions = set(cfg.enrichment_dispositions)
    grouped: dict[str, list[dict[str, Any]]] = {}
    considered = accepted_rows = orphan_rows = orphan_passing = 0
    orphan_ids: set[str] = set()
    by_field: Counter[str] = Counter()

    with open(overlay_path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            considered += 1
            uid = row.get("unit_id")
            resolved = uid in unit_ids
            if not resolved:
                orphan_rows += 1
                orphan_ids.add(uid)
            if row.get("field") not in allow:
                continue
            if row.get("disposition") not in dispositions:
                continue
            if (
                cfg.enrichment_require_primary_grounding
                and row.get("grounded_in_primary_evidence") is not True
            ):
                continue
            if not resolved:
                orphan_passing += 1
                continue
            accepted_rows += 1
            by_field[str(row.get("field"))] += 1
            grouped.setdefault(uid, []).append(row)

    enrichment: dict[str, dict[str, Any]] = {}
    for uid in sorted(grouped):
        rows = sorted(
            grouped[uid],
            key=lambda r: (
                r.get("field") or "",
                r.get("part_index") if isinstance(r.get("part_index"), int) else -1,
                r.get("call_id") or "",
                canonical_json(r.get("value")),
            ),
        )
        fields: dict[str, list[str]] = {}
        claims: list[dict[str, Any]] = []
        for r in rows:
            rendered = _render_value(r.get("value"))
            if rendered:
                fields.setdefault(str(r["field"]), []).append(rendered)
            claims.append(
                {
                    "field": r.get("field"),
                    "family": r.get("family"),
                    "disposition": r.get("disposition"),
                    "grounded_in_primary_evidence": bool(r.get("grounded_in_primary_evidence")),
                    "source_unit_id": r.get("source_unit_id"),
                    "call_id": r.get("call_id"),
                    "value_digest": sha256_text(canonical_json(r.get("value")))[:16],
                    "rendered": bool(rendered),
                }
            )
        enrichment[uid] = {
            "citable": False,
            "origin": "accepted_overlay",
            "fields": {k: fields[k] for k in sorted(fields)},
            "text": "\n".join(f"{name}: {' '.join(fields[name])}" for name in sorted(fields)),
            "claims": claims,
        }

    report = {
        "enabled": True,
        "rows_considered": considered,
        "rows_accepted": accepted_rows,
        "units_with_enrichment": len(enrichment),
        "orphan_rows": orphan_rows,
        "orphan_unit_ids": len(orphan_ids),
        "orphan_rows_passing_filter": orphan_passing,
        "by_field": {k: by_field[k] for k in sorted(by_field)},
    }
    return enrichment, report


def _collect_node_enrichment(
    overlay_path: Path, node_ids: set[str], cfg: Phase3Config
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Accepted overlay fields that become structured, non-citable properties.

    Distinct from :func:`_collect_enrichment` in what it produces, not in how it
    filters: same dispositions, same primary-grounding requirement.  These
    values are *not* rendered into retrieval text — transitions and states have
    no source text of their own, so an accepted ``guards`` list is the only
    description of them that exists, and it belongs on the node as a property
    marked ``citable: false``, exactly where the retired protocol layer's 275
    ``enrichment_overlay`` rows pointed.
    """
    allow = set(cfg.node_enrichment_fields)
    dispositions = set(cfg.enrichment_dispositions)
    if not allow or not cfg.use_accepted_overlay:
        return {}, {"enabled": False, "rows_accepted": 0, "nodes": 0, "by_field": {}}

    grouped: dict[str, dict[str, list[Any]]] = {}
    accepted = 0
    by_field: Counter[str] = Counter()
    by_node_type: Counter[str] = Counter()
    with open(overlay_path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            field_name = row.get("field")
            if field_name not in allow:
                continue
            if row.get("disposition") not in dispositions:
                continue
            if (
                cfg.enrichment_require_primary_grounding
                and row.get("grounded_in_primary_evidence") is not True
            ):
                continue
            nid = row.get("unit_id")
            if nid not in node_ids:
                continue
            accepted += 1
            by_field[str(field_name)] += 1
            by_node_type[str(nid).split(":", 1)[0]] += 1
            grouped.setdefault(nid, {}).setdefault(str(field_name), []).append(row.get("value"))

    out: dict[str, dict[str, Any]] = {}
    for nid in sorted(grouped):
        fields = grouped[nid]
        out[nid] = {
            "citable": False,
            "origin": "accepted_overlay",
            "fields": {
                k: sorted(fields[k], key=canonical_json) if len(fields[k]) > 1 else fields[k][0]
                for k in sorted(fields)
            },
        }
    report = {
        "enabled": True,
        "rows_accepted": accepted,
        "nodes": len(out),
        "by_field": {k: by_field[k] for k in sorted(by_field)},
        "by_node_type": {k: by_node_type[k] for k in sorted(by_node_type)},
    }
    return out, report


# --------------------------------------------------------------------------
# mentions
# --------------------------------------------------------------------------


def _collect_mentions(
    path: Path, node_ids: set[str], cfg: Phase3Config
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Keep only mentions the upstream already resolved, in an evidence zone.

    Phase 3 runs no second surface-resolution pass.  The previous builder
    re-normalised every open surface and resolved singletons itself, which is a
    Phase 3 reinterpretation of a Phase 2 decision.  Everything it would have
    added is retained here as a counted, non-grounding statistic.
    """
    allowed_zones = set(cfg.mention_zones)
    blocklist = {normalise_surface(s) for s in cfg.deictic_blocklist}
    stats: Counter[str] = Counter()
    pairs: dict[tuple[str, str], dict[str, Any]] = {}

    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            m = json.loads(line)
            stats["rows"] += 1
            zone = (m.get("provenance") or {}).get("zone")
            if zone == "CONTEXT":
                stats["context_zone_retained_non_grounding"] += 1
                continue
            if zone not in allowed_zones:
                stats["zone_not_allowed"] += 1
                continue
            stats["grounding_zone_allowed"] += 1
            source_unit = m.get("source_unit_id")
            resolved_id = m.get("resolved_id")
            surface = m.get("surface") or ""
            normalised = normalise_surface(surface)
            if not resolved_id:
                stats["unresolved_upstream"] += 1
                continue
            if normalised in blocklist:
                stats["excluded_deictic"] += 1
                continue
            if resolved_id not in node_ids:
                stats["resolved_target_absent"] += 1
                continue
            if source_unit not in node_ids:
                stats["source_unit_absent"] += 1
                continue
            key = (source_unit, resolved_id)
            if key in pairs:
                stats["duplicate_pair"] += 1
                continue
            pairs[key] = {
                "source_unit_id": source_unit,
                "target_id": resolved_id,
                "surface": surface,
                "normalised_surface": normalised,
                "zone": zone,
                "status": m.get("status"),
                "matched_via": m.get("matched_via"),
                "scope_key": m.get("scope_key") or "global",
                "mention_id": m.get("mention_id"),
            }

    mentions = [pairs[k] for k in sorted(pairs)]
    report = {k: stats[k] for k in sorted(stats)}
    report["edges"] = len(mentions)
    return mentions, report


# --------------------------------------------------------------------------
# FSM markers
# --------------------------------------------------------------------------


def _collect_fsm_markers(root: Path, cfg: Phase3Config) -> tuple[list[dict[str, Any]], str]:
    """Entry/exit requirement references, which exist only in these files."""
    markers: list[dict[str, Any]] = []
    digests: dict[str, str] = {}
    for path in sorted(root.glob("*_sequence.json")):
        assert_approved_path(path, cfg)
        digests[path.name] = sha256_file(path)
        doc = read_json(path)
        fsm_id = doc.get("fsm_id")
        for kind, key in (("entry", "entry_point"), ("exit", "exit_point")):
            block = doc.get(key) or {}
            label = block.get("target_state") if kind == "entry" else block.get("source_state")
            for actor, refs_key in (("EVCC", "evcc_refs"), ("SECC", "secc_refs")):
                for ref in block.get(refs_key) or []:
                    markers.append(
                        {
                            "fsm_id": fsm_id,
                            "document": path.name,
                            "marker": kind,
                            "state_label": label,
                            "actor": actor,
                            "requirement_id": f"requirement:{ref}",
                        }
                    )
    markers.sort(
        key=lambda r: (r["fsm_id"] or "", r["marker"], r["actor"], r["requirement_id"])
    )
    return markers, sha256_text(canonical_json({k: digests[k] for k in sorted(digests)}))


# --------------------------------------------------------------------------
# load
# --------------------------------------------------------------------------


def load(cfg: Phase3Config) -> InputBundle:
    b = InputBundle()

    p1_manifest = _read_manifest(cfg.phase1_output / "manifest.json", cfg)
    p2_manifest = _read_manifest(cfg.phase2_deterministic / "phase2_manifest.json", cfg)
    fgh_manifest = _read_manifest(cfg.phase2_fgh / "manifest.json", cfg)

    b.identities = {
        "phase1": {
            "schema_version": _identity(p1_manifest, ("schema_version",)),
            "build_id": _identity(p1_manifest, ("build_id",)),
            "artifact_set_digest": _identity(p1_manifest, ("artifact_set_digest",)),
            "source_digest": _identity(p1_manifest, ("source_digest",)),
        },
        "phase2_deterministic": {
            "schema_version": _identity(p2_manifest, ("schema_version",)),
            "build_id": _identity(p2_manifest, ("build_id",)),
            "artifact_set_digest": _identity(p2_manifest, ("artifact_set_digest",)),
        },
        # FGH names its identity fields differently from Phase 1/2: the build id
        # lives under `lineage.fgh_build_id` and the set digest at the top level
        # as `fgh_artifact_set_digest`.  Reading them by the Phase 1/2 names
        # silently yields null, which would let two different FGH publications
        # share one `p3b1:`.
        "fgh": {
            "schema_version": fgh_manifest.get("schema_version"),
            "build_id": (fgh_manifest.get("lineage") or {}).get("fgh_build_id"),
            "artifact_set_digest": fgh_manifest.get("fgh_artifact_set_digest"),
        },
    }
    for name, ident in b.identities.items():
        if not ident.get("build_id") or not ident.get("artifact_set_digest"):
            raise InputContractError(
                f"{name} manifest does not expose both a build id and an artifact-set "
                f"digest; the Phase 3 build id would not identify its inputs: {ident}"
            )

    # Schema gate, before any build work.
    for key, accepted_key in (
        ("phase1", "phase1"),
        ("phase2_deterministic", "phase2"),
        ("fgh", "fgh"),
    ):
        version = b.identities[key]["schema_version"]
        accepted = cfg.accepted_versions.get(accepted_key, ())
        if version not in accepted:
            raise InputContractError(
                f"{key} schema {version!r} is not accepted (accepted: {list(accepted)})"
            )

    _verify_declared_digests(cfg.phase1_output, p1_manifest, cfg, "phase1", b)
    _verify_declared_digests(cfg.phase2_deterministic, p2_manifest, cfg, "phase2_deterministic", b)
    _verify_declared_digests(cfg.phase2_fgh, fgh_manifest, cfg, "fgh", b)

    # The overlay carries no upstream-declared digest, so Phase 3 pins it.
    if not cfg.accepted_overlay.is_file():
        raise InputContractError("accepted_overlay.jsonl is missing")
    assert_approved_path(cfg.accepted_overlay, cfg)
    overlay_sha = sha256_file(cfg.accepted_overlay)
    b.identities["accepted_overlay_sha256"] = overlay_sha
    b.artifact_inventory.append(
        {
            "upstream": "run_store",
            "logical_path": logical_path(cfg.accepted_overlay, cfg.repo_root),
            "sha256": overlay_sha,
            "bytes": cfg.accepted_overlay.stat().st_size,
            "status": "pinned",
        }
    )

    def load_stream(path: Path) -> list[dict[str, Any]]:
        assert_approved_path(path, cfg)
        if not path.is_file():
            raise InputContractError(f"missing approved input: {logical_path(path, cfg.repo_root)}")
        return read_jsonl(path)

    det = cfg.phase2_deterministic
    fgh = cfg.phase2_fgh

    b.units = load_stream(det / "phase2_retrieval_units.jsonl")
    b.unit_by_id = {u["unit_id"]: u for u in b.units}
    b.entities = load_stream(det / "phase2_entities.jsonl")
    b.entity_by_id = {e["node_id"]: e for e in b.entities}
    b.phase2_structural_edges = load_stream(det / "phase2_structural_edges.jsonl")
    b.stages = load_stream(det / "phase2_stages.jsonl")
    b.routes = load_stream(det / "phase2_mode_routes.jsonl")

    b.effective_relations = load_stream(fgh / "fgh_effective_relations.jsonl")
    b.atomic_assertions = load_stream(fgh / "fgh_atomic_assertions.jsonl")
    b.structured_conditions = load_stream(fgh / "fgh_structured_conditions.jsonl")

    canonical_entities = load_stream(fgh / "fgh_canonical_entities.jsonl")
    canonical_aliases = load_stream(fgh / "fgh_canonical_aliases.jsonl")

    # Phase 1: locators and topology only.
    blocks = load_stream(cfg.phase1_output / "blocks.jsonl")
    for blk in blocks:
        bid = blk.get("block_id")
        if not bid:
            continue
        b.block_locator_by_id[bid] = {
            "source_line_no": blk.get("source_line_no"),
            "line_no": blk.get("line_no"),
            "physical_page": blk.get("physical_page"),
            "page_index": blk.get("page_index"),
            "source_block_id": blk.get("source_block_id"),
        }
        if blk.get("is_semantic_evidence") is False:
            b.non_semantic_block_ids.add(bid)

    raw_p1_edges = load_stream(cfg.phase1_output / "edges.jsonl")
    b.phase1_topology_edges, b.topology_report = _normalise_phase1_edges(
        raw_p1_edges, set(b.entity_by_id), cfg
    )

    # Lexicon: properties only, zero nodes.
    surfaces: dict[str, list[dict[str, Any]]] = {}
    lexicon_unresolved: list[dict[str, Any]] = []
    for row, default_source in (
        *((r, "canonical") for r in canonical_entities),
        *((r, "attested_alias") for r in canonical_aliases),
    ):
        entity_id = row.get("entity_id")
        if entity_id not in b.entity_by_id:
            lexicon_unresolved.append({"entity_id": entity_id, "surface": row.get("surface")})
            continue
        surfaces.setdefault(entity_id, []).append(
            {
                "surface": row.get("surface", ""),
                "normalised": normalise_surface(row.get("surface", "")),
                "scope_key": row.get("scope_key") or "global",
                "source": row.get("source") or default_source,
                "alias_of": row.get("alias_of") or "",
            }
        )
    b.surfaces_by_entity = {
        k: sorted(v, key=lambda r: (r["surface"], r["scope_key"], r["source"]))
        for k, v in sorted(surfaces.items())
    }

    b.enrichment_by_unit, b.enrichment_report = _collect_enrichment(
        cfg.accepted_overlay, set(b.unit_by_id), cfg
    )
    b.node_enrichment_by_id, node_enrichment_report = _collect_node_enrichment(
        cfg.accepted_overlay, set(b.entity_by_id), cfg
    )
    b.enrichment_report["node_properties"] = node_enrichment_report

    if cfg.include_mentions:
        b.resolved_mentions, b.mention_report = _collect_mentions(
            fgh / "fgh_open_mentions.jsonl", set(b.entity_by_id), cfg
        )
    else:
        b.mention_report = {"edges": 0, "enabled": False}

    b.fsm_markers, fsm_digest = _collect_fsm_markers(cfg.fsm_sequences, cfg)
    b.identities["fsm_sequence_sha256"] = fsm_digest

    # Audit streams: counted, never read for content.
    for name, note in {**AUDIT_STREAMS, **EVALUATION_GOLD}.items():
        path = fgh / name if name.startswith("fgh_") else det / name
        rows = 0
        if path.is_file():
            with open(path, "r", encoding="utf-8") as fh:
                rows = sum(1 for line in fh if line.strip())
        b.audit_counts[name] = {"records": rows, "treatment": note}

    unit_types = Counter(u["unit_type"] for u in b.units)
    entity_types = Counter(e["canonical_type"] for e in b.entities)
    b.census = {
        "units": len(b.units),
        "unit_types": {k: unit_types[k] for k in sorted(unit_types)},
        "entities": len(b.entities),
        "entity_types": {k: entity_types[k] for k in sorted(entity_types)},
        "phase2_structural_edges": len(b.phase2_structural_edges),
        "phase1_topology_edges": len(b.phase1_topology_edges),
        "stages": len(b.stages),
        "routes": len(b.routes),
        "effective_relations": len(b.effective_relations),
        "atomic_assertions": len(b.atomic_assertions),
        "structured_conditions": len(b.structured_conditions),
        "entities_with_surfaces": len(b.surfaces_by_entity),
        "lexicon_rows_without_entity": len(lexicon_unresolved),
        "non_semantic_blocks": len(b.non_semantic_block_ids),
        "block_locators": len(b.block_locator_by_id),
        "fsm_markers": len(b.fsm_markers),
        "fsm_marker_requirements": sorted({m["requirement_id"] for m in b.fsm_markers}),
    }
    return b
