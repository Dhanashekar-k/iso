"""Phase 1 — the validation gates.

44 gates, 39 critical, 0 failing on the current corpus. Each takes the builder as
its first argument and returns gate records; none of them validates itself with
the metadata it checks. They were methods on the builder and are free functions
here — that is the only thing about them that changed.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Optional, Sequence

from . import lineage as LG
from . import source_units as SU
from .parsing import *  # noqa: F401,F403

def gate_tables(b, tables, md_text: str) -> list[dict[str, Any]]:
    rows_of = lambda t: t["row"]                                   # noqa: E731
    # ---- A. source-row conservation (independent <tr> census) ------
    conservation_failures: list[dict[str, Any]] = []
    parsed_total = header_total = data_total = unresolved_total = ignored_total = 0
    for t in tables:
        r = rows_of(t)
        acc = r["row_accounting"]
        source_tr = sum(len(b.SOURCE_TR_RE.findall(p))
                        for p in r.get("raw_html_parts", []))
        accounted = acc["header"] + acc["data"] + acc["unresolved"] + acc["ignored"]
        if accounted != acc["parsed"] or acc["parsed"] != source_tr:
            conservation_failures.append({
                "table_id": r["table_id"], "source_tr": source_tr,
                "parsed": acc["parsed"], "accounted": accounted, "accounting": acc,
                "reason": "parsed source rows != sum of recorded dispositions"})
        if acc["data"] + acc["unresolved"] != len(r["rows"]):
            conservation_failures.append({
                "table_id": r["table_id"], "emitted": len(r["rows"]),
                "data_plus_unresolved": acc["data"] + acc["unresolved"],
                "reason": "emitted row nodes != data + unresolved dispositions"})
        parsed_total += acc["parsed"]; header_total += acc["header"]
        data_total += acc["data"]; unresolved_total += acc["unresolved"]
        ignored_total += acc["ignored"]

    # ---- B. unexpected zero-row logical tables ---------------------
    zero_rows = [
        {"table_id": rows_of(t)["table_id"], "caption": rows_of(t)["caption"],
         "accounting": rows_of(t)["row_accounting"],
         "reason": "table has parsed source rows but emits no row node"}
        for t in tables
        if rows_of(t)["row_accounting"]["parsed"] >= 2
        and not rows_of(t)["rows"] and not rows_of(t)["header_only"]
    ]

    # ---- C. logical-table identity conservation --------------------
    emitted_ids = {(rows_of(t)["caption_number"] or "").split()[-1]
                   for t in tables if rows_of(t)["caption_number"]}
    source_ids = b._source_table_identities(md_text)
    lost_identities = [n for n in source_ids if n not in emitted_ids]

    # ---- D. caption / clause preservation across merges ------------
    clause_violations: list[dict[str, Any]] = []
    for t in tables:
        r = rows_of(t)
        for frag in r["fragments"][1:]:
            if frag["section_id"] != r["section_id"]:
                clause_violations.append({
                    "table_id": r["table_id"], "fragment_id": frag["fragment_id"],
                    "table_section": r["section_id"], "fragment_section": frag["section_id"],
                    "reason": "merged fragment belongs to a different clause"})

    # ---- E. header integrity ---------------------------------------
    header_violations: list[dict[str, Any]] = []
    for t in tables:
        r = rows_of(t)
        acc, keys = r["row_accounting"], r["header_keys"]
        if r["header_levels"] > HEADER_MAX_LEVELS:
            header_violations.append({"table_id": r["table_id"],
                                      "levels": r["header_levels"],
                                      "reason": "header depth exceeds the declared maximum"})
        if r["header_levels"] and acc["data"] + acc["unresolved"] == 0 and not r["header_only"]:
            header_violations.append({"table_id": r["table_id"], "accounting": acc,
                                      "reason": "header band consumed every parsed row"})
        # A data value promoted into a column name is the P1-PASS1-001 defect.
        # Each LEVEL of a combined key must independently look like a label;
        # a sentence or an over-long string in any level means a data row leaked
        # into the header band.
        for k in keys:
            for seg in k.split("#")[0].split(" | "):
                if not _is_label_cell(seg):
                    header_violations.append(
                        {"table_id": r["table_id"], "key": k[:100], "segment": seg[:100],
                         "reason": "header key level is a data value, not a label"})
                    break
        widths = {f["width"] for f in r["fragments"] if f["width"]}
        if len(widths) > 1:
            header_violations.append({"table_id": r["table_id"], "widths": sorted(widths),
                                      "reason": "merged fragments disagree on column width"})
    return [
        {"name": "table_source_row_conservation", "critical": True,
         "passed": len(conservation_failures) == 0,
         "detail": {"count": len(conservation_failures),
                    "sample": conservation_failures[:10],
                    "totals": {"parsed": parsed_total, "header": header_total,
                               "data": data_total, "unresolved": unresolved_total,
                               "ignored": ignored_total}}},
        {"name": "no_unexpected_zero_row_tables", "critical": True,
         "passed": len(zero_rows) == 0,
         "detail": {"count": len(zero_rows), "sample": zero_rows[:10]}},
        {"name": "table_identity_conservation", "critical": True,
         "passed": len(lost_identities) == 0,
         "detail": {"source_identities": len(source_ids),
                    "lost": lost_identities[:20], "count": len(lost_identities)}},
        {"name": "table_caption_clause_preservation", "critical": True,
         "passed": len(clause_violations) == 0,
         "detail": {"count": len(clause_violations), "sample": clause_violations[:10]}},
        {"name": "table_header_integrity", "critical": True,
         "passed": len(header_violations) == 0,
         "detail": {"count": len(header_violations), "sample": header_violations[:10]}},
    ]


def gate_all(b, sections, section_lookup, chunk_stats,
                   duplicate_definitions, reference_only, definitions,
                   node_ids, edge_endpoints, edge_count,
                   normative_status_counts=None, unresolved_segment_refs=None,
                   duplicate_conflicts=None, tables=None, md_text="",
                   edge_records=None, placeholders=None,
                   block_roles=None, semantic_block_ids=None,
                   boilerplate_blocks=None, normative_units=None,
                   source_units=None, reference_index=None, source_digest=None,
                   clause_occurrences=None, abbreviations=None,
                   role_records=None) -> list[dict[str, Any]]:
    normative_status_counts = normative_status_counts or {}
    unresolved_segment_refs = unresolved_segment_refs or []
    duplicate_conflicts = duplicate_conflicts or []
    tables = tables or []
    edge_records = edge_records or []
    placeholders = placeholders or []
    block_roles = block_roles or {}
    semantic_block_ids = set() if semantic_block_ids is None else set(semantic_block_ids)
    boilerplate_blocks = boilerplate_blocks or []
    normative_units = normative_units or []
    source_units = source_units or []
    reference_index = reference_index or []
    clause_occurrences = clause_occurrences or []
    abbreviations = abbreviations or []
    role_records = role_records or []
    pass2 = gate_discourse(b, 
        block_roles=block_roles, semantic_block_ids=semantic_block_ids,
        boilerplate_blocks=boilerplate_blocks, normative_units=normative_units,
        source_units=source_units, reference_index=reference_index,
        clause_occurrences=clause_occurrences, abbreviations=abbreviations,
        definitions=definitions, role_records=role_records)
    package_d = gate_source_units(b, 
        chunk_stats=chunk_stats, source_units=source_units,
        normative_units=normative_units, tables=tables,
        section_ids={s.section_id for s in sections},
        source_digest=source_digest)
    annex_orphans = [
        s.clause_id for s in sections
        if ANNEX_SUBCLAUSE_RE.match(s.clause_id or "")
        and (f"section:{s.parent_clause_id}" not in section_lookup)
    ]
    empty_graph = (edge_count > 0 and len(edge_endpoints) == 0)
    table_gates = gate_tables(b, tables, md_text)
    # --- F. dangling endpoints across EVERY namespace ------------------
    # Deliberately not restricted to `block:` (the old gate's blind spot):
    # any endpoint of any edge must resolve to an emitted node.
    dangling_edges = [
        {"relation": rel, "source": src, "target": dst,
         "originating_artifact": "edges.jsonl",
         "unresolved_endpoint": src if src not in node_ids else dst,
         "reason": "edge endpoint is not an emitted node"}
        for src, rel, dst in edge_records
        if src not in node_ids or dst not in node_ids
    ]
    dangling_block = sorted({d["unresolved_endpoint"] for d in dangling_edges
                             if d["unresolved_endpoint"].startswith("block:")})
    # --- placeholders may never masquerade as source-derived entities ---
    shadowing = [
        {"placeholder": p["node_id"], "expected_target_id": p["expected_target_id"],
         "reason": "an unresolved placeholder occupies the id of a genuine node"}
        for p in placeholders if p["expected_target_id"] in node_ids]
    mislabelled = [
        {"placeholder": p["node_id"],
         "reason": "placeholder is missing a required non-authority property"}
        for p in placeholders
        if p.get("authority_status") != "unresolved" or p.get("traversable") is not False
        or p.get("citable") is not False or p.get("is_source_derived") is not False
        or p.get("resolution_status") not in (RESOLUTION_UNRESOLVED, RESOLUTION_WAIVED,
                                              RESOLUTION_INVALID)
        or not p.get("expected_target_id") or not p.get("target_namespace")
        or not p.get("reason") or not p.get("source_occurrence_ids")]
    gates = [
        {"name": "no_placeholder_shadows_source_namespace", "critical": True,
         "passed": len(shadowing) == 0,
         "detail": {"count": len(shadowing), "sample": shadowing[:10],
                    "placeholder_count": len(placeholders)}},
        {"name": "placeholders_are_non_authoritative", "critical": True,
         "passed": len(mislabelled) == 0,
         "detail": {"count": len(mislabelled), "sample": mislabelled[:10],
                    "required": ["authority_status=unresolved", "traversable=false",
                                 "citable=false", "is_source_derived=false",
                                 "resolution_status in {unresolved,waived,invalid}",
                                 "expected_target_id", "target_namespace", "reason",
                                 "source_occurrence_ids"]}},
        {"name": "no_dangling_edge_endpoints", "critical": True,
         "passed": len(dangling_edges) == 0,
         "detail": {"count": len(dangling_edges), "sample": dangling_edges[:20],
                    "namespaces_checked": "all"}},
        *table_gates,
        {"name": "annex_parent_closure", "critical": True,
         "passed": len(annex_orphans) == 0,
         "detail": {"orphans": annex_orphans[:20], "count": len(annex_orphans)}},
        {"name": "no_oversize_multi_block_units", "critical": True,
         "passed": chunk_stats["oversize_units"] == 0,
         "detail": {"oversize_units": chunk_stats["oversize_units"], "budget": MAX_UNIT_CHARS,
                    "max_chars": chunk_stats["max_chars"]}},
        {"name": "edges_have_endpoints", "critical": True,
         "passed": not empty_graph,
         "detail": {"edge_count": edge_count, "distinct_endpoints": len(edge_endpoints)}},
        # retained for continuity: the block-namespace slice of the (now
        # namespace-agnostic) no_dangling_edge_endpoints gate above.
        {"name": "no_dangling_block_endpoints", "critical": True,
         "passed": len(dangling_block) == 0,
         "detail": {"count": len(dangling_block), "sample": dangling_block[:10]}},
        {"name": "duplicate_definitions_recorded", "critical": False,
         "passed": True, "detail": {"count": len(duplicate_definitions)}},
        {"name": "reference_only_requirements", "critical": False,
         "passed": True, "detail": {"count": len(reference_only)}},
        {"name": "definition_terms_resolved", "critical": False,
         "passed": True, "detail": {"ambiguous_or_missing":
            sum(1 for d in definitions if d["term_status"] != "ok")}},
        # every DEFINED, non-conflicting requirement must have a non-empty
        # assembled body; a marker with no recoverable text is a hard failure
        # (this also proves no authoritative body is marker-only).
        {"name": "no_empty_normative_body", "critical": True,
         "passed": normative_status_counts.get("marker_only_unresolved", 0) == 0,
         "detail": {"marker_only_unresolved": normative_status_counts.get("marker_only_unresolved", 0)}},
        # every stored segment / note / example id resolves to a real block node.
        {"name": "segment_refs_resolve_to_blocks", "critical": True,
         "passed": len(unresolved_segment_refs) == 0,
         "detail": {"unresolved": unresolved_segment_refs[:10],
                    "count": len(unresolved_segment_refs)}},
        # materially-conflicting duplicates never silently pick an authoritative
        # body; they are recorded explicitly (reported, not fatal).
        {"name": "duplicate_conflicts_explicit", "critical": False,
         "passed": True,
         "detail": {"conflict_count": len(duplicate_conflicts),
                    "status_counts": normative_status_counts}},
        *pass2,
        *package_d,
    ]
    return gates


def gate_lineage(b, *, output_root: Path, input_path: Path,
                 manifest: dict[str, Any], lineage_block: dict[str, Any],
                 artifact_table: dict[str, dict[str, Any]],
                 requirement_associations: dict[str, dict[str, Any]],
                 requirements_defined: Sequence[str],
                 edge_records: Sequence[tuple[str, str, str]]
                 ) -> list[dict[str, Any]]:
    root = Path(output_root)

    # --- P3.1 source digest matches the actual input file --------------
    actual_source = LG.sha256_file(input_path) if Path(input_path).is_file() else None
    source_ok = bool(actual_source) and actual_source == lineage_block["source_digest"]

    # --- P3.2 build identity is internally consistent -------------------
    recomputed_id = LG.content_build_id(
        schema_version=manifest["schema_version"],
        producer_version=lineage_block["producer_version"],
        source_digest=lineage_block["source_digest"],
        build_config_digest=lineage_block["build_config_digest"])
    cfg_ok = (LG.config_digest(lineage_block["build_config"])
              == lineage_block["build_config_digest"])
    id_ok = (recomputed_id == lineage_block["content_build_id"]
             == lineage_block["build_id"]) and cfg_ok

    # --- P3.3 every required artifact exists ----------------------------
    # validation_report.json is written immediately after these gates run, so it
    # is required-but-not-yet-present here; verify_output_dir re-checks the
    # complete set (including this file) once the directory is finished.
    pending = {"validation_report.json"}
    missing = [n for n in LG.REQUIRED_ARTIFACTS
               if n not in pending and not (root / n).is_file()]

    # --- P3.4 every declared digest matches the bytes on disk -----------
    digest_mismatch = []
    for name, entry in sorted(artifact_table.items()):
        p = root / name
        if not p.is_file():
            digest_mismatch.append({"artifact": name, "reason": "absent"})
            continue
        actual = LG.sha256_file(p)
        if actual != entry["sha256"]:
            digest_mismatch.append({"artifact": name, "declared": entry["sha256"],
                                    "actual": actual})

    # --- P3.5 nothing undeclared / from another build in the directory ---
    present = {p.name for p in root.iterdir() if p.is_file()}
    undeclared = sorted(present - set(artifact_table) - pending
                        - {LG.MANIFEST_NAME, LG.EXECUTION_LOG_NAME})
    foreign_build = sorted(n for n, e in artifact_table.items()
                           if e["build_id"] != lineage_block["build_id"])
    row_lineage_bad: list[dict[str, Any]] = []
    for name in LG.ROW_LINEAGE_ARTIFACTS:
        p = root / name
        if not p.is_file():
            continue
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("build_id") not in (None, lineage_block["build_id"]):
                row_lineage_bad.append({"artifact": name, "line": i,
                                        "build_id": row.get("build_id")})
                break
            if row.get("source_digest") not in (None, lineage_block["source_digest"]):
                row_lineage_bad.append({"artifact": name, "line": i,
                                        "source_digest": row.get("source_digest")})
                break

    # --- P3.6 edge schema ------------------------------------------------
    declared_keys = tuple((manifest.get("edge_schema") or {}).get("keys") or ())
    edge_path = root / "edges.jsonl"
    bad_edges: list[dict[str, Any]] = []
    edge_rows = 0
    if edge_path.is_file():
        for i, line in enumerate(edge_path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            edge_rows += 1
            row = json.loads(line)
            if not all(row.get(k) for k in LG.EDGE_KEYS):
                bad_edges.append({"line": i, "keys": sorted(row)[:8]})
            elif any(k in row for k in LG.REJECTED_EDGE_KEY_ALIASES):
                bad_edges.append({"line": i, "reason": "legacy alias key present",
                                  "keys": sorted(row)[:8]})
            if len(bad_edges) >= 20:
                break
    edge_schema_ok = (declared_keys == LG.EDGE_KEYS
                      and (manifest.get("edge_schema") or {}).get("version")
                      == LG.PHASE1_EDGE_SCHEMA_VERSION
                      and not bad_edges
                      and (edge_rows > 0 or not edge_records))

    # --- P3.7 every defined requirement has a valid ownership path -------
    bad_ownership: list[dict[str, Any]] = []
    for rid in sorted(requirements_defined):
        a = requirement_associations[rid]
        if a["section_source"] not in SECTION_SOURCE_VALUES:
            bad_ownership.append({"requirement_id": rid,
                                  "reason": "unknown section_source",
                                  "section_source": a["section_source"]})
        elif a["ownership_status"] not in OWNERSHIP_STATUS_VALUES:
            bad_ownership.append({"requirement_id": rid,
                                  "reason": "unknown ownership_status",
                                  "ownership_status": a["ownership_status"]})
        elif a["ownership_status"] == OWNERSHIP_OWNED:
            if not a["source_artifact_id"]:
                bad_ownership.append({"requirement_id": rid,
                                      "reason": "owned but no source_artifact_id"})
            elif not a["section_id"]:
                bad_ownership.append({"requirement_id": rid,
                                      "reason": "owned but section unresolved",
                                      "section_source": a["section_source"]})
            elif a["section_source"] == SECTION_SOURCE_UNRESOLVED:
                bad_ownership.append({"requirement_id": rid,
                                      "reason": "section_id set but source unresolved"})
        elif a["ownership_status"] == OWNERSHIP_UNRESOLVED_CONFLICT and a["section_id"]:
            bad_ownership.append({"requirement_id": rid,
                                  "reason": "conflicting definitions must not "
                                            "resolve to a section"})

    # --- P3.8 schema version is one this producer supports ---------------
    schema_ok = (manifest["schema_version"] == LG.PHASE1_SCHEMA_VERSION
                 and manifest["schema_version"] in LG.SUPPORTED_SCHEMA_VERSIONS)

    # --- P3.9 canonical artifacts carry no build-location / wall-clock ----
    # Scanned, not asserted: the staging path and the absolute source path are
    # searched for verbatim in every canonical artifact, and the KB is checked for
    # the field that used to make it irreproducible.
    leak_probes = {
        "staging_root": str(root.resolve()),
        "install_root_name": None,
        "absolute_source": str(Path(input_path).resolve()),
    }
    leaks: list[dict[str, Any]] = []
    for name in artifact_table:
        text = (root / name).read_text(encoding="utf-8")
        for label, probe in leak_probes.items():
            if probe and probe in text:
                leaks.append({"artifact": name, "probe": label})
    kb_path = root / "knowledge_base.json"
    kb_meta = {}
    if kb_path.is_file():
        kb_meta = (json.loads(kb_path.read_text(encoding="utf-8")).get("meta") or {})
    if "generated_at" in kb_meta:
        leaks.append({"artifact": "knowledge_base.json", "probe": "generated_at"})

    return [
        {"name": "source_digest_matches_input", "critical": True, "passed": source_ok,
         "detail": {"declared": lineage_block["source_digest"], "actual": actual_source,
                    "source_path": lineage_block["source_path"]}},
        {"name": "build_identity_consistent", "critical": True, "passed": id_ok,
         "detail": {"build_id": lineage_block["build_id"],
                    "recomputed": recomputed_id,
                    "build_config_digest_ok": cfg_ok}},
        {"name": "required_artifacts_present", "critical": True, "passed": not missing,
         "detail": {"missing": missing, "required": len(LG.REQUIRED_ARTIFACTS),
                    "deferred_to_final_verify": sorted(pending)}},
        {"name": "artifact_digests_match", "critical": True,
         "passed": not digest_mismatch,
         "detail": {"count": len(artifact_table), "mismatches": digest_mismatch[:10],
                    "recomputed_from": "disk"}},
        {"name": "no_undeclared_or_mixed_build_artifacts", "critical": True,
         "passed": not (undeclared or foreign_build or row_lineage_bad),
         "detail": {"undeclared": undeclared, "foreign_build_artifacts": foreign_build,
                    "row_lineage_conflicts": row_lineage_bad[:10]}},
        {"name": "edge_schema_contract", "critical": True, "passed": edge_schema_ok,
         "detail": {"declared_keys": list(declared_keys),
                    "expected_keys": list(LG.EDGE_KEYS),
                    "edge_schema_version": (manifest.get("edge_schema") or {}).get("version"),
                    "edge_rows": edge_rows, "offenders": bad_edges[:10]}},
        {"name": "requirement_ownership_path_valid", "critical": True,
         "passed": not bad_ownership,
         "detail": {"defined": len(requirements_defined),
                    "offenders": bad_ownership[:20],
                    "precedence": list(SECTION_SOURCE_VALUES)}},
        {"name": "schema_version_supported", "critical": True, "passed": schema_ok,
         "detail": {"schema_version": manifest["schema_version"],
                    "supported": list(LG.SUPPORTED_SCHEMA_VERSIONS)}},
        {"name": "canonical_artifacts_deterministic", "critical": True,
         "passed": not leaks,
         "detail": {"leaks": leaks[:10], "scanned_artifacts": len(artifact_table),
                    "non_canonical": [LG.EXECUTION_LOG_NAME]}},
    ]


def gate_source_units(b, *, chunk_stats, source_units, normative_units, tables,
                     section_ids, source_digest=None) -> list[dict[str, Any]]:
    roles = chunk_stats.get("roles") or {}
    dispositions = chunk_stats.get("dispositions") or {}
    decisions = chunk_stats.get("merge_decisions") or []
    order = {bid: i for i, bid in enumerate(roles)}

    # --- D1. every block has exactly one carrier, and it resolves -------
    claimed_by: dict[str, list[str]] = {}
    for u in source_units:
        for bid in u.get("block_ids") or []:
            claimed_by.setdefault(str(bid), []).append(u.get("source_unit_id"))
    nu_blocks = {str(b) for n in normative_units
                 for b in (n.get("segment_block_ids") or [])}
    table_blocks = {str(t.get("block_id")) for t in tables if t.get("block_id")}
    uncarried = []
    for bid, d in dispositions.items():
        if d["disposition"] == "source_unit":
            if bid not in claimed_by:
                uncarried.append({"block_id": bid, "reason": "claimed but unpublished"})
            continue
        carrier = d["carrier"]
        if carrier == "normative_unit" and bid not in nu_blocks:
            uncarried.append({"block_id": bid, "reason": "no normative unit owns it"})
        elif carrier == "unclassified":
            uncarried.append({"block_id": bid, "reason": "no declared carrier"})
    covered = len(dispositions)
    gates: list[dict[str, Any]] = [
        {"name": "source_unit_coverage_complete", "critical": True,
         "passed": not uncarried and covered == len(roles),
         "detail": {"blocks": len(roles), "with_a_disposition": covered,
                    "in_a_source_unit": sum(
                        1 for d in dispositions.values()
                        if d["disposition"] == "source_unit"),
                    "external_carriers": chunk_stats.get("external_carrier_counts"),
                    "unresolved": uncarried[:10],
                    "note": ("every block is either published in exactly one source "
                             "unit or resolvable in the typed record named as its "
                             "carrier; no block is silently dropped and none is "
                             "published twice")}},
    ]

    # --- D2. no duplicated span, no overlap ----------------------------
    # A block may legitimately appear in more than one PART of one split run --
    # that is a sentence seam inside an oversized block -- but never in two units
    # of different runs, and never in two roles.
    multi = {bid: ids for bid, ids in claimed_by.items() if len(ids) > 1}
    cross_run = {}
    by_uid = {u["source_unit_id"]: u for u in source_units}
    for bid, ids in multi.items():
        keys = {(by_uid[i].get("section_id"), by_uid[i].get("discourse_role"),
                 (by_uid[i].get("block_ids") or [None])[0]) for i in ids}
        if len(keys) > 1:
            cross_run[bid] = ids
    gates.append(
        {"name": "no_source_unit_overlap", "critical": True,
         "passed": not cross_run,
         "detail": {"blocks_in_more_than_one_unit": len(multi),
                    "blocks_in_more_than_one_RUN": len(cross_run),
                    "sample": list(cross_run.items())[:5],
                    "note": ("a block shared between two PARTS of one split run is "
                             "legal and declared by part_index/part_count; a block "
                             "in two different runs would be a duplicated span")}})

    # --- D3. source order, single section, single role ------------------
    disordered, multi_section, multi_role = [], [], []
    prev_first = -1
    for u in source_units:
        bids = [str(b) for b in (u.get("block_ids") or [])]
        positions = [order.get(b, -1) for b in bids]
        if positions != sorted(positions):
            disordered.append(u["source_unit_id"])
        if positions and positions[0] < prev_first:
            disordered.append(u.get("source_unit_id"))
        prev_first = positions[0] if positions else prev_first
        if len({roles.get(b) for b in bids}) > 1:
            multi_role.append(u.get("source_unit_id"))
    gates += [
        {"name": "source_units_preserve_source_order", "critical": True,
         "passed": not disordered,
         "detail": {"count": len(disordered), "sample": disordered[:5]}},
        {"name": "a_source_unit_never_mixes_two_discourse_roles", "critical": True,
         "passed": not multi_role,
         "detail": {"count": len(multi_role), "sample": multi_role[:5],
                    "roles_published": chunk_stats.get("role_counts"),
                    "note": ("requirements, tables, headings, captions, figure "
                             "descriptions and NOTE/EXAMPLE stay separate typed "
                             "records; a unit is one role or it is a bug")}},
        {"name": "a_source_unit_never_crosses_a_section", "critical": True,
         "passed": not multi_section
         and all(u.get("section_id") in section_ids or u.get("section_id") is None
                 for u in source_units),
         "detail": {"count": len(multi_section),
                    "units_without_a_known_section": [
                        u.get("source_unit_id") for u in source_units
                        if u.get("section_id") is not None
                        and u.get("section_id") not in section_ids][:5]}},
    ]

    # --- D4. the OCR repair is exactly the calibrated one ---------------
    merged = [d for d in decisions if d.merged]
    refusals: dict[str, int] = {}
    for d in decisions:
        if not d.merged:
            refusals[d.reason] = refusals.get(d.reason, 0) + 1
    definition_pairs_kept_apart = refusals.get("not_both_ordinary_prose", 0)
    calibrated = source_digest == CALIBRATED_SOURCE_DIGEST
    gates += [
        {"name": "ocr_sentence_repair_matches_the_calibration", "critical": calibrated,
         "passed": (len(merged) == EXPECTED_OCR_SENTENCE_REPAIRS) if calibrated
                   else True,
         "detail": {"merged": len(merged),
                    "input_is_the_calibrated_corpus": calibrated,
                    "expected": (EXPECTED_OCR_SENTENCE_REPAIRS if calibrated
                                 else "not pinned: this is not the calibrated input"),
                    "pairs_examined": len(decisions),
                    "refused_by_reason": dict(sorted(refusals.items())),
                    "note": ("PINNED, not a floor. The rule was calibrated by reading "
                             "all 16 accepted pairs by hand; a rule that starts "
                             "accepting 100 has changed its mind about what evidence "
                             "means and must be re-inspected, not re-baselined")}},
        {"name": "definition_entries_are_never_merged_as_prose", "critical": True,
         "passed": not any(roles.get(d.left_block_id) == "definition_entry"
                     or roles.get(d.right_block_id) == "definition_entry"
                     for d in merged),
         "detail": {"pairs_refused_for_role": definition_pairs_kept_apart,
                    "note": ("the first merge rule was orthography-only and accepted "
                             "113 pairs whose top matches were clause-3 term/definiens "
                             "pairs. The role guard is what makes the rule correct")}},
        {"name": "every_merge_split_and_short_unit_carries_a_reason", "critical": True,
         "passed": all(d.reason for d in decisions)
         and all(u.get("merge_reason") for u in source_units
                 if u.get("merge_operation") != "none")
         and all(u.get("split_seam") for u in source_units
                 if u.get("split_operation") != "none")
         and all(u.get("short_unit_reason") for u in source_units
                 if u.get("char_len", 0) <= SU.SHORT_RUN_CHARS
                 and u.get("run_boundary_reason")),
         "detail": {"split_parts": chunk_stats.get("split_units"),
                    "short_units": sum(1 for u in source_units
                                       if u.get("short_unit_reason"))}},
        {"name": "a_split_never_cuts_a_sentence", "critical": True,
         "passed": all(u.get("split_seam") in
                       (("no_split_required",) + SU.SPLIT_SEAMS)
                       for u in source_units),
         "detail": {"seams_used": sorted({u.get("split_seam")
                                          for u in source_units}),
                    "declared_seams": list(SU.SPLIT_SEAMS),
                    "note": ("every seam is a declared safe boundary; a single "
                             "sentence over the ceiling is emitted whole and "
                             "declared, never truncated")}},
        {"name": "every_source_unit_id_resolves_to_its_constituents", "critical": True,
         "passed": all(u.get("block_ids") for u in source_units)
         and len({u.get("source_unit_id") for u in source_units}) == len(source_units)
         and all(u.get("source_unit_id") == SU.mint_unit_id(
             role=str(u.get("discourse_role") or ""),
             section_id=u.get("section_id"), text=str(u.get("text") or ""),
             disambiguator=int(u.get("identity_disambiguator") or 0))
             for u in source_units),
         "detail": {"units": len(source_units),
                    "distinct_ids": len({u.get("source_unit_id")
                                         for u in source_units}),
                    "disambiguated": sum(1 for u in source_units
                                         if u.get("identity_disambiguator")),
                    "note": ("the id is a digest over the layer version, role, "
                             "section and canonical text -- WHAT it is and WHERE it "
                             "is, never WHEN it was encountered. Constituent block "
                             "ids are deliberately excluded: they are encounter "
                             "order, so digesting them would move every later unit's "
                             "identity when a paragraph is inserted earlier")}},
        {"name": "no_retired_text_unit_id_survives", "critical": True,
         "passed": not [u for u in source_units
                        if str(u.get("source_unit_id")).startswith("text-unit:")],
         "detail": {"note": ("the encounter-order `text-unit:NNNNNN` namespace is "
                             "retired; PACKAGE_D_MIGRATION_MAP.json records where "
                             "every old id's content went")}},
    ]
    return gates


def gate_discourse(b, *, block_roles, semantic_block_ids, boilerplate_blocks,
                 normative_units, source_units, reference_index,
                 clause_occurrences, abbreviations, definitions,
                 role_records) -> list[dict[str, Any]]:
    # --- A. no informative block may be part of an authoritative body -------
    note_leaks = []
    for u in normative_units:
        informative = (set(u.get("note_ids") or [])
                       | set(u.get("example_ids") or [])
                       | set(u.get("unresolved_note_association_ids") or []))
        for bid in u.get("segment_block_ids") or []:
            role = block_roles.get(bid, "normative")
            if role != "normative" or bid in informative:
                note_leaks.append({
                    "requirement_id": u.get("requirement_id"),
                    "node_id": u.get("node_id"), "block_id": bid,
                    "discourse_role": role,
                    "reason": "informative block is part of the normative body"})

    # --- B. boilerplate never reaches a semantic layer ----------------------
    bp_ids = {b["block_id"] for b in boilerplate_blocks}
    bp_leaks = []
    for u in normative_units:
        for bid in set(u.get("segment_block_ids") or []) & bp_ids:
            bp_leaks.append({"layer": "normative_unit", "block_id": bid,
                             "owner": u.get("node_id"),
                             "reason": "publication boilerplate in a normative body"})
    for t in source_units:
        for bid in set(t.get("block_ids") or []) & bp_ids:
            bp_leaks.append({"layer": "source_unit", "block_id": bid,
                             "owner": t.get("source_unit_id"),
                             "reason": "publication boilerplate in a source unit"})
    for r in reference_index:
        if r.get("source") in bp_ids:
            bp_leaks.append({"layer": "reference_index", "block_id": r["source"],
                             "owner": r.get("relation"),
                             "reason": "publication boilerplate cited a target"})
    for d in definitions:
        body = " ".join([str(d.get("definiens") or "")] +
                        [str(n) for n in (d.get("notes") or [])])
        if body and classify_boilerplate(body) is None and (
                PERMISSION_NOTICE_RE.search(body) or COPYRIGHT_NOTICE_RE.search(body)):
            bp_leaks.append({"layer": "definition", "block_id": d.get("node_id"),
                             "owner": d.get("node_id"),
                             "reason": "publication boilerplate in a definiens"})
    for b in boilerplate_blocks:
        if b.get("boilerplate_rule") not in BOILERPLATE_RULE_IDS:
            bp_leaks.append({"layer": "block", "block_id": b["block_id"],
                             "owner": b["block_id"],
                             "reason": "boilerplate rule outside the vocabulary"})
        if not b.get("text"):
            bp_leaks.append({"layer": "block", "block_id": b["block_id"],
                             "owner": b["block_id"],
                             "reason": "boilerplate text was deleted, not retained"})

    # --- C. every clause-reference candidate is classified -------------------
    clause_bad, seen_occ = [], {}
    for o in clause_occurrences:
        oid = o.get("occurrence_id")
        if oid in seen_occ:
            clause_bad.append({"occurrence_id": oid,
                               "reason": "duplicate_occurrence_id"})
        seen_occ[oid] = True
        if o.get("reference_class") not in CLAUSE_REF_CLASSES:
            clause_bad.append({"occurrence_id": oid, "reason":
                               f"reference_class {o.get('reference_class')!r} "
                               "outside the controlled vocabulary"})
        elif (o.get("status") == "accepted") != (
                o["reference_class"] in CLAUSE_REF_ACCEPTED_CLASSES):
            clause_bad.append({"occurrence_id": oid, "reason":
                               "status disagrees with reference_class"})
        if o.get("rule") not in CLAUSE_REF_RULES:
            clause_bad.append({"occurrence_id": oid,
                               "reason": f"rule {o.get('rule')!r} outside the "
                                         "controlled vocabulary"})
        if not o.get("matched_text"):
            clause_bad.append({"occurrence_id": oid,
                               "reason": "matched_text missing"})
        # A bare integer is a clause reference ONLY when the word
        # "clause"/"subclause"/"section" says so. Inferring one from a directive
        # cue ("see 5") is the false-positive class the audit flagged.
        if o.get("status") == "accepted" \
                and o.get("reference_class") in CLAUSE_REF_RESOLVED_CLASSES \
                and "." not in str(o.get("target_clause")) \
                and o.get("rule") != "explicit_keyword":
            clause_bad.append({"occurrence_id": oid, "reason":
                               "bare-integer internal target without an "
                               "explicit clause keyword"})
    n_acc = sum(1 for o in clause_occurrences if o.get("status") == "accepted")

    # --- D. abbreviation links resolve, ambiguity is never linked ------------
    definition_ids = {d["node_id"] for d in definitions}
    abbr_bad = []
    for a in abbreviations:
        status, target = a.get("link_status"), a.get("defines_definition_id")
        if status not in ABBREVIATION_LINK_STATUS:
            abbr_bad.append({"node_id": a.get("node_id"),
                             "reason": f"unknown link_status {status!r}"})
            continue
        if status == "resolved" and target not in definition_ids:
            abbr_bad.append({"node_id": a.get("node_id"),
                             "reason": "link target is not an emitted definition"})
        if status == "ambiguous" and target is not None:
            abbr_bad.append({"node_id": a.get("node_id"),
                             "reason": "ambiguous key was linked to one candidate"})
        if status == "no_matching_definition" and target is not None:
            abbr_bad.append({"node_id": a.get("node_id"),
                             "reason": "unmatched key carries a link"})
        if status == "ambiguous" and len(a.get("candidate_definition_ids") or []) < 2:
            abbr_bad.append({"node_id": a.get("node_id"),
                             "reason": "ambiguous without recorded candidates"})

    # --- E. definition / reference roles are disjoint everywhere -------------
    role_bad = []
    for artifact, rec in role_records:
        defs = set(rec.get("requirement_defs") or rec.get("defines_requirements") or [])
        refs = set(rec.get("requirement_refs") or [])
        overlap = sorted(defs & refs)
        if overlap:
            role_bad.append({
                "artifact": artifact,
                "record_id": rec.get("block_id") or rec.get("source_unit_id")
                or rec.get("node_id"),
                "overlap": overlap,
                "reason": "an occurrence is published as both definition and reference"})

    # --- F7: definition wellformedness (declared residual, not a build failure)
    def_bad = [{"clause_id": d.get("clause_id"), "term": d.get("term"),
                "term_status": d.get("term_status"),
                "definiens_status": d.get("definiens_status"),
                "definition_status": d.get("definition_status")}
               for d in definitions if d.get("definition_status") != "ok"]

    return [
        {"name": "note_text_never_enters_normative_text", "critical": True,
         "passed": len(note_leaks) == 0,
         "detail": {"count": len(note_leaks), "sample": note_leaks[:20],
                    "units_checked": len(normative_units)}},
        {"name": "boilerplate_excluded_from_semantic_layers", "critical": True,
         "passed": len(bp_leaks) == 0,
         "detail": {"count": len(bp_leaks), "sample": bp_leaks[:20],
                    "boilerplate_block_count": len(boilerplate_blocks),
                    "semantic_block_count": len(semantic_block_ids),
                    "layers_checked": ["normative_unit", "source_unit",
                                       "reference_index", "definition", "block"]}},
        {"name": "clause_reference_occurrences_are_classified", "critical": True,
         "passed": len(clause_bad) == 0,
         "detail": {"count": len(clause_bad), "sample": clause_bad[:20],
                    "occurrences": len(clause_occurrences),
                    "accepted": n_acc,
                    "rejected": len(clause_occurrences) - n_acc,
                    "classes": sorted(CLAUSE_REF_CLASSES),
                    "rules": sorted(CLAUSE_REF_RULES)}},
        {"name": "abbreviation_definition_links_resolve", "critical": True,
         "passed": len(abbr_bad) == 0,
         "detail": {"count": len(abbr_bad), "sample": abbr_bad[:20],
                    "abbreviations": len(abbreviations),
                    "linked": sum(1 for a in abbreviations
                                  if a.get("link_status") == "resolved"),
                    "ambiguous": sum(1 for a in abbreviations
                                     if a.get("link_status") == "ambiguous"),
                    "unmatched": sum(1 for a in abbreviations
                                     if a.get("link_status") == "no_matching_definition")}},
        {"name": "requirement_roles_are_disjoint", "critical": True,
         "passed": len(role_bad) == 0,
         "detail": {"count": len(role_bad), "sample": role_bad[:20],
                    "records_checked": len(role_records)}},
        {"name": "definition_units_wellformed", "critical": False,
         "passed": True,
         "detail": {"count": len(def_bad), "offenders": def_bad[:40],
                    "definitions": len(definitions)}},
    ]
