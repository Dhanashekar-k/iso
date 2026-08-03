"""Phase 1 — the build.

MarkdownPhase1Builder.run() is the whole pipeline: tokenise, assign sections,
build every typed record, compute the gates, write the streams and the knowledge
base, digest by reading back from disk, and install with one os.rename.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import platform
import re
import shutil
import sys
from datetime import datetime, timezone
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional, Sequence

from . import lineage as LG
from . import source_units as SU
from . import validation as _V
from .lineage import KnowledgeBaseWriter
from .parsing import *  # noqa: F401,F403  — the classification layer

class MarkdownPhase1Builder:
    PAGE_INDEX = 1  # single synthetic page for schema parity (NOT a physical page)

    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.gate_on = not getattr(args, "no_gate", False)

    def run(self) -> dict[str, Any]:
        input_path = Path(self.args.input)
        install_root = Path(self.args.output_root)
        external_kb_path = (Path(self.args.kb_output)
                            if getattr(self.args, "kb_output", None) else None)
        on_existing = getattr(self.args, "on_existing", "archive")

        # ---- Pass 3: build into a clean staging directory ------------------
        # Nothing is ever written into the installed output directory. The build
        # either completes, validates and is installed with a single rename, or the
        # installed directory is left exactly as it was. There is therefore no
        # reachable state in which `output_root` holds a partially regenerated or
        # mixed-build artifact set.
        output_root = LG.stage_dir(install_root)
        self._staging_root = output_root
        kb_path = output_root / "knowledge_base.json"

        md_bytes = input_path.read_bytes()
        source_digest = "sha256:" + hashlib.sha256(md_bytes).hexdigest()

        # ---- Pass 3: deterministic build identity --------------------------
        # Derived from semantic inputs ONLY: source bytes, build configuration,
        # schema version, producer version. No wall clock, host or output path.
        build_config = LG.semantic_build_config(self.args)
        build_config_digest = LG.config_digest(build_config)
        build_id = LG.content_build_id(
            schema_version=LG.PHASE1_SCHEMA_VERSION,
            producer_version=LG.PHASE1_PRODUCER_VERSION,
            source_digest=source_digest,
            build_config_digest=build_config_digest)
        # Canonical artifacts record the LOGICAL source path; the absolute path goes
        # only into the non-canonical execution log, so two builds of the same bytes
        # on different machines are byte-identical.
        source_path_logical = LG.logical_path(input_path)
        lineage_block = {
            "producer": LG.PHASE1_PRODUCER,
            "producer_version": LG.PHASE1_PRODUCER_VERSION,
            "build_id": build_id,
            "content_build_id": build_id,
            "source_digest": source_digest,
            "source_path": source_path_logical,
            "source_bytes": len(md_bytes),
            "build_config": build_config,
            "build_config_digest": build_config_digest,
        }
        md_text = md_bytes.decode("utf-8")
        blocks = tokenize(md_text)
        # Pass 2 / A: the informative-role pass runs inside `tokenize`; recount here
        # so the manifest can publish the census without re-deriving it.
        note_stats = {
            "markers": sum(1 for b in blocks if b.extras.get("note_role") == "marker"),
            "continuations": sum(1 for b in blocks
                                 if b.extras.get("note_role") == "continuation"),
            "unresolved": sum(1 for b in blocks
                              if b.discourse_role == "note_unresolved"),
        }
        sections = assign_sections(blocks)
        section_lookup = {s.section_id: s for s in sections}

        for i, b in enumerate(blocks):
            b.extras["previous_block_id"] = blocks[i - 1].node_id if i > 0 else None
            b.extras["next_block_id"] = blocks[i + 1].node_id if i + 1 < len(blocks) else None
        block_pos = {b.node_id: i for i, b in enumerate(blocks)}

        sections_w = JsonlWriter(output_root / "sections.jsonl")
        pages_w = JsonlWriter(output_root / "pages.jsonl")
        blocks_w = JsonlWriter(output_root / "blocks.jsonl")
        source_units_w = JsonlWriter(output_root / "source_units.jsonl")
        figures_w = JsonlWriter(output_root / "figures.jsonl")
        tables_w = JsonlWriter(output_root / "tables.jsonl")
        definitions_w = JsonlWriter(output_root / "definitions.jsonl")
        requirements_w = JsonlWriter(output_root / "requirements_index.jsonl")
        normative_units_w = JsonlWriter(output_root / "normative_units.jsonl")
        edges_w = JsonlWriter(output_root / "edges.jsonl")
        nodes_w = JsonlWriter(output_root / "nodes.jsonl")
        edge_seen: set[str] = set()
        edge_endpoints: set[str] = set()
        edge_records: list[tuple[str, str, str]] = []
        node_ids_emitted: set[str] = set()
        reference_index: list[dict[str, Any]] = []
        artifact_catalog: dict[str, list[str]] = {
            k: [] for k in (
                "section", "page", "block", "source_unit", "requirement",
                "table", "table_row", "figure", "caption", "image_description",
                "definition", "abbreviation", "normative_unit", "unresolved_reference",
            )
        }
        # requirement registry: id -> {definitions:[...], references:[...]}
        req_registry: dict[str, dict[str, Any]] = {}

        def _req_entry(rid: str) -> dict[str, Any]:
            return req_registry.setdefault(rid, {"definitions": [], "references": []})

        def edge(src: str, rel: str, dst: str, **props: Any) -> None:
            key = f"{src}|{rel}|{dst}"
            if key in edge_seen:
                return
            edge_seen.add(key)
            edge_endpoints.add(src)
            edge_endpoints.add(dst)
            # keep the canonical triple so the dangling-endpoint gate can name the
            # exact offending edge (relation + source + target), not just the id
            edge_records.append((src, rel, dst))
            edges_w.write({"source": src, "relation": rel, "target": dst, **props})

        def emit_node(payload: dict[str, Any]) -> None:
            nodes_w.write(payload, unique_key="node_id")
            node_ids_emitted.add(payload["node_id"])

        # ---- page (provenance-honest: page 1 is synthetic, not physical) ----
        page_id = f"page:{self.PAGE_INDEX}"
        page_record = {
            "page_index": self.PAGE_INDEX,
            "page_id": page_id,
            # Pass 3: repo-relative logical path, never the absolute build path.
            "source_path": source_path_logical,
            "source_digest": source_digest,
            "build_id": build_id,
            "physical_page": None,          # stitched md has no physical page map
            "synthetic": True,
            "block_count": len(blocks),
        }
        pages_w.write(page_record, unique_key="page_id")
        emit_node({"node_type": "page", "node_id": page_id, **page_record})
        artifact_catalog["page"].append(page_id)

        # ---- sections ---------------------------------------------------
        for sec in sections:
            anc_ids, anc_path = self._ancestors(sec, section_lookup)
            payload = {
                "section_id": sec.section_id,
                "clause_id": sec.clause_id,
                "title": sec.title,
                "level": sec.level,
                "parent_clause_id": sec.parent_clause_id,
                "ancestor_clause_ids": anc_ids,
                "ancestor_path": anc_path,
                "clause_path": anc_path,          # section-tree-derived (never chunk-derived)
                "pages": [self.PAGE_INDEX],
                "source_digest": source_digest,
                "build_id": build_id,
            }
            sections_w.write(payload, unique_key="section_id")
            emit_node({"node_type": "section", "node_id": sec.section_id, **payload})
            artifact_catalog["section"].append(sec.section_id)
            if sec.parent_clause_id:
                parent_sid = f"section:{sec.parent_clause_id}"
                if parent_sid in section_lookup:
                    edge(parent_sid, "has_subsection", sec.section_id)

        clause_path_by_section = {
            s.section_id: self._ancestors(s, section_lookup)[1] for s in sections
        }

        # ---- figures & tables (build first so references resolve) -------
        figures = self._build_figures(blocks)
        tables = self._build_tables(blocks)
        figure_numbers = {f["caption_number_num"] for f in figures if f["caption_number_num"]}
        table_numbers = {t["caption_number_num"] for t in tables if t["caption_number_num"]}

        # ---- blocks + cross-references ----------------------------------
        last_block_id: Optional[str] = None
        clause_occurrences: list[dict[str, Any]] = []
        boilerplate_blocks: list[dict[str, Any]] = []
        semantic_block_ids: set[str] = set()
        block_roles: dict[str, str] = {}
        # The Pass 2 gates run over the PUBLISHED payloads, collected here as they are
        # written, so a gate can never be satisfied by an intermediate structure.
        published_blocks: list[dict[str, Any]] = []
        published_rows: list[dict[str, Any]] = []
        published_nu: list[dict[str, Any]] = []
        for b in blocks:
            # --- Pass 2 / B: publication furniture is retained but withheld from
            # every semantic layer. It is never a citation source and never carries
            # a requirement, clause, table or figure reference.
            is_boilerplate = b.discourse_role == "boilerplate"
            block_roles[b.node_id] = b.discourse_role
            if is_boilerplate:
                boilerplate_blocks.append({
                    "block_id": b.node_id, "section_id": b.section_id,
                    "line_no": b.line_no,
                    "boilerplate_rule": b.extras.get("boilerplate_rule"),
                    "text": b.text,
                })
            else:
                semantic_block_ids.add(b.node_id)
            reqs = ([] if is_boilerplate else
                    extract_requirement_refs(b.text)
                    if b.label in {"text", "image_description", "table"} else [])
            fig_refs = [] if is_boilerplate else extract_figure_refs(b.text)
            tbl_refs = [] if is_boilerplate else extract_table_refs(b.text)
            annex_refs = [] if is_boilerplate else extract_annex_refs(b.text)
            clause_occ = ([] if is_boilerplate else
                          self._resolve_clause_occurrences(
                              extract_clause_reference_occurrences(b.text),
                              src=b.node_id, source_clause=(
                                  section_lookup[b.section_id].clause_id
                                  if b.section_id in section_lookup else None),
                              section_lookup=section_lookup))
            clause_occurrences.extend(clause_occ)
            clause_refs = [o["target_clause"] for o in clause_occ
                           if o["status"] == "accepted"]
            payload = {
                "block_id": b.node_id,
                "page_index": self.PAGE_INDEX,
                "physical_page": None,
                "line_no": b.line_no,
                "source_line_no": b.line_no,     # stable locator into the source md
                "source_block_id": b.block_id,
                "block_label": b.label,
                "discourse_role": b.discourse_role,
                "text": b.text,
                "raw_text": b.raw_text,
                "clean_text": b.text,
                "normalized_text": b.text.lower(),
                "section_id": b.section_id,
                "previous_block_id": b.extras.get("previous_block_id"),
                "next_block_id": b.extras.get("next_block_id"),
                # --- Pass 2 / B: one predicate for "may this text be cited" -------
                "is_semantic_evidence": not is_boilerplate,
                "boilerplate_rule": b.extras.get("boilerplate_rule"),
                # --- Pass 2 / A: informative role, with the rule that decided it --
                "note_role": b.extras.get("note_role"),
                "note_of_block_id": b.extras.get("note_of_block_id"),
                "note_marker": b.extras.get("note_marker"),
                "note_number": b.extras.get("note_number"),
                "note_boundary_evidence": b.extras.get("note_boundary_evidence"),
                "unresolved_note_association": b.extras.get("unresolved_note_association"),
                # --- Pass 2 / E: disjoint roles. `requirement_defs` OWNS the id;
                # `requirement_refs` only cites it. `requirement_ids_mentioned` is the
                # union and is NOT authoritative for ownership.
                "requirement_defs": b.requirement_defs,
                "requirement_refs": [r for r in reqs if r not in set(b.requirement_defs)],
                "requirement_ids_mentioned": list(
                    dict.fromkeys(list(b.requirement_defs) + list(reqs))),
                "figure_refs": fig_refs,
                "table_refs": tbl_refs,
                "clause_refs": clause_refs,
                "annex_refs": annex_refs,
                "extras": {k: v for k, v in b.extras.items() if k not in {"previous_block_id", "next_block_id"}},
            }
            blocks_w.write(payload, unique_key="block_id")
            published_blocks.append(payload)
            emit_node({"node_type": "block", "node_id": b.node_id, **payload})
            artifact_catalog["block"].append(b.node_id)
            if b.label == "image_description":
                artifact_catalog["image_description"].append(b.node_id)

            if b.section_id:
                edge(b.section_id, "contains_block", b.node_id)
            if last_block_id:
                edge(last_block_id, "next_block", b.node_id)
            last_block_id = b.node_id

            def_set = set(b.requirement_defs)
            for rid in def_set:
                _req_entry(rid)["definitions"].append({
                    "kind": "prose", "block_id": b.node_id, "section_id": b.section_id,
                    "line_no": b.line_no, "text": b.text, "char_len": len(b.text),
                })
                edge(b.node_id, "defines_requirement", f"requirement:{rid}", definition_kind="prose")
            for rid in reqs:
                if rid in def_set:
                    continue
                _req_entry(rid)["references"].append({
                    "kind": "prose", "block_id": b.node_id, "section_id": b.section_id,
                    "line_no": b.line_no,
                })
                edge(b.node_id, "references_requirement", f"requirement:{rid}")
                edge(f"requirement:{rid}", "referenced_by", b.node_id)
                reference_index.append({"source": b.node_id, "relation": "references_requirement",
                                        "target_raw": rid, "target_resolved": f"requirement:{rid}",
                                        "resolution_status": "resolved"})

            if b.extras.get("unresolved_note_association"):
                # the association survives as an explicit edge; the text stays in the
                # block layer and in NO normative body
                edge(b.extras["unresolved_note_association"]["note_block_id"],
                     "has_unresolved_continuation", b.node_id,
                     reason=b.extras["unresolved_note_association"]["reason"])

            self._emit_nonreq_refs(b.node_id, fig_refs, tbl_refs, clause_occ, annex_refs,
                                   section_lookup, figure_numbers, table_numbers,
                                   edge, reference_index, src_text=b.text)

        # ---- emit figures ----------------------------------------------
        for f in figures:
            figures_w.write(f["row"], unique_key="figure_id")
            emit_node({"node_type": "figure", "node_id": f["row"]["figure_id"], **f["row"]})
            artifact_catalog["figure"].append(f["row"]["figure_id"])
            if f["row"]["section_id"]:
                edge(f["row"]["section_id"], "contains_figure", f["row"]["figure_id"])
                edge(f["row"]["figure_id"], "appears_in_section", f["row"]["section_id"])
            edge(f["row"]["figure_id"], "has_source_block", f["block_id"])

        # ---- emit tables + self-describing rows -------------------------
        for t in tables:
            row = t["row"]
            tables_w.write(row, unique_key="table_id")
            emit_node({"node_type": "table", "node_id": row["table_id"], **row})
            artifact_catalog["table"].append(row["table_id"])
            if row["section_id"]:
                edge(row["section_id"], "contains_table", row["table_id"])
            for src_bid in row.get("source_block_ids", []):
                edge(row["table_id"], "has_source_block", src_bid)
            header = row.get("header") or []
            caption = row.get("caption")
            caption_number = row.get("caption_number")
            sec_id = row.get("section_id")
            clause_path = clause_path_by_section.get(sec_id or "", None)
            for trow in row.get("rows", []):
                r_idx = trow["row_index"]
                row_id = f"{row['table_id']}:row:{r_idx}"
                cells = trow.get("cells", [])
                joined = " | ".join(str(c) for c in cells)
                row_reqs = extract_requirement_refs(joined)
                row_defs = []
                for c in cells:
                    dn = requirement_definition_num(str(c))
                    if dn:
                        row_defs.append(f"V2G20-{dn}")
                row_defs = list(dict.fromkeys(row_defs))
                # header keys come ONLY from resolved header rows; never from a
                # neighbouring data row (P1-PASS1-001).
                cells_by_header = trow["cells_by_header"]
                row_payload = {
                    "node_type": "table_row",
                    "node_id": row_id,
                    "table_id": row["table_id"],
                    "row_index": r_idx,
                    "cells": cells,
                    "raw_cells": trow["raw_cells"],   # survives header-resolution failure
                    "cell_count": trow["cell_count"],
                    "header_width": trow["header_width"],
                    "header": header,                 # resolved column labels (self-describing)
                    "header_keys": row.get("header_keys") or [],
                    "cells_by_header": cells_by_header,
                    "header_resolution_status": trow["header_resolution_status"],
                    "row_role": trow["row_role"],
                    "row_role_reason": trow["row_role_reason"],
                    "source_row_index": trow["source_row_index"],
                    "fragment_id": trow["fragment_id"],
                    "caption": caption,
                    "caption_number": caption_number,
                    "section_id": sec_id,
                    "clause_path": clause_path,
                    "source_block_id": trow.get("source_block_id"),
                    "source_line_no": trow.get("source_line_no"),
                    # Pass 2 / E: disjoint roles on the table-row artifact too
                    "requirement_defs": row_defs,
                    "requirement_refs": [r for r in row_reqs if r not in set(row_defs)],
                    "requirement_ids_mentioned": list(
                        dict.fromkeys(list(row_defs) + list(row_reqs))),
                }
                emit_node(row_payload)
                published_rows.append(row_payload)
                artifact_catalog["table_row"].append(row_id)
                edge(row["table_id"], "has_row", row_id)
                for rid in row_defs:
                    _req_entry(rid)["definitions"].append({
                        "kind": "table_row", "block_id": row_id, "section_id": sec_id,
                        "line_no": trow.get("source_line_no"), "text": joined, "char_len": len(joined),
                    })
                    edge(row_id, "defines_requirement", f"requirement:{rid}")
                for rid in row_reqs:
                    if rid in row_defs:
                        continue
                    _req_entry(rid)["references"].append({
                        "kind": "table_row", "block_id": row_id, "section_id": sec_id,
                        "line_no": trow.get("source_line_no"),
                    })
                    edge(row_id, "table_row_references_requirement", f"requirement:{rid}")

        # ---- reconcile requirement entities (definition-authoritative) ---
        # ---- prose ownership spans (single deterministic document-order pass) --
        prose_spans = assemble_prose_spans(blocks)
        spans_by_rid: dict[str, list[dict[str, Any]]] = {}
        for _sp in prose_spans:
            spans_by_rid.setdefault(_sp["requirement_id"], []).append(_sp)

        # ---- reconcile requirement entities (ownership-window authoritative) --
        duplicate_definitions: list[dict[str, Any]] = []
        duplicate_conflicts: list[dict[str, Any]] = []
        reference_only: list[str] = []
        incomplete_normative_units: list[str] = []
        unresolved_segment_refs: list[str] = []
        normative_status_counts: dict[str, int] = {}
        # Pass 3: section-association contract. Package D deleted the `block_section_of`
        # map with the unreachable precedence tier it fed; see the module header.
        requirement_associations: dict[str, dict[str, Any]] = {}

        def _seg_ids(seglist: list[dict[str, Any]]) -> list[str]:
            return [s["block_id"] for s in seglist]

        for rid in sorted(req_registry, key=lambda x: (len(x), x)):
            entry = req_registry[rid]
            refs = entry["references"]
            req_node = f"requirement:{rid}"
            spans = spans_by_rid.get(rid, [])
            row_defs = [d for d in entry["definitions"] if d.get("kind") == "table_row"]

            # candidate authoritative definitions (prose spans + table-row cells),
            # ordered by source position.
            candidates: list[dict[str, Any]] = []
            for sp in spans:
                candidates.append({"kind": "prose", "body": _span_body(sp),
                                   "line_no": sp["anchor_line_no"] or 0,
                                   "block_id": sp["anchor_block_id"],
                                   "section_id": sp["section_id"], "span": sp})
            for d in row_defs:
                candidates.append({"kind": "table_row", "body": norm_text(d["text"]),
                                   "line_no": d.get("line_no") or 0,
                                   "block_id": d["block_id"], "section_id": d["section_id"],
                                   "row_occ": d})
            candidates.sort(key=lambda c: (c["line_no"], str(c["block_id"])))

            role_status = "defined" if candidates else "reference_only"
            if not candidates:
                reference_only.append(rid)

            # ---- duplicate classification on ASSEMBLED bodies ---------------
            dclass = "none"
            chosen: Optional[dict[str, Any]] = candidates[0] if candidates else None
            if len(candidates) > 1:
                dclass = classify_duplicate_bodies([c["body"] for c in candidates])
                if dclass == "materially_conflicting":
                    chosen = None                       # NO silent authoritative body
                elif dclass == "truncated_vs_complete":
                    chosen = max(candidates, key=lambda c: len(_norm_body(c["body"])))
                else:                                   # identical -> earliest occurrence
                    chosen = candidates[0]
                dup_rec = {
                    "requirement_id": rid, "definition_count": len(candidates),
                    "classification": dclass,
                    "auto_reconciled": dclass in ("identical", "truncated_vs_complete"),
                    "authoritative_block_id": chosen["block_id"] if chosen else None,
                    "occurrences": [{"block_id": c["block_id"], "section_id": c["section_id"],
                                     "line_no": c["line_no"], "kind": c["kind"],
                                     "body_char_len": len(_norm_body(c["body"]))}
                                    for c in candidates],
                }
                duplicate_definitions.append(dup_rec)
                if dclass == "materially_conflicting":
                    duplicate_conflicts.append(dup_rec)

            # ---- build the normative unit from the chosen definition --------
            segments: list[dict[str, Any]] = []
            note_ids: list[str] = []
            example_ids: list[str] = []
            note_segments: list[dict[str, Any]] = []
            unresolved_note_ids: list[str] = []
            boilerplate_ids: list[str] = []
            artifacts: list[dict[str, Any]] = []
            boundary_reason: Optional[str] = None
            normative_text: Optional[str] = None
            auth_kind = auth_block = auth_section = auth_line = None
            anchor_marker_only = False
            completeness: Optional[str] = None

            if chosen is None and role_status == "defined":
                completeness = "duplicate_conflict"         # explicit, no auth body
            elif chosen is None:
                completeness = None                         # reference_only -> no unit
            elif chosen["kind"] == "prose":
                sp = chosen["span"]
                segments = sp["segments"]; note_ids = sp["note_ids"]
                example_ids = sp["example_ids"]; artifacts = sp["encountered_artifacts"]
                note_segments = sp["note_segments"]
                unresolved_note_ids = sp["unresolved_note_ids"]
                boilerplate_ids = sp["boilerplate_ids"]
                boundary_reason = sp["boundary_reason"]
                anchor_marker_only = sp["anchor_marker_only"]
                normative_text = _span_body(sp)
                auth_kind = "prose"; auth_block = sp["anchor_block_id"]
                auth_section = sp["section_id"]; auth_line = sp["anchor_line_no"]
                if not _strip_leading_marker(normative_text):
                    completeness = "marker_only_unresolved"
                elif len(segments) > 1:
                    completeness = "assembled"
                else:
                    completeness = "single_block"
            else:                                           # table_row
                d = chosen["row_occ"]
                normative_text = norm_text(d["text"])
                segments = [{"order": 0, "block_id": d["block_id"], "role": "anchor",
                             "line_no": d.get("line_no"), "text": normative_text}]
                auth_kind = "table_row"; auth_block = d["block_id"]
                auth_section = d["section_id"]; auth_line = d.get("line_no")
                completeness = "table_row"

            if role_status == "defined":
                normative_status_counts[completeness] = \
                    normative_status_counts.get(completeness, 0) + 1
                if completeness == "marker_only_unresolved":
                    incomplete_normative_units.append(rid)

            # every stored segment / note / example id must resolve to a real block
            for _bid in _seg_ids(segments) + note_ids + example_ids:
                if _bid not in node_ids_emitted:
                    unresolved_segment_refs.append(_bid)

            # ---- Pass 2 / E: name the selected definition occurrence explicitly ---
            selected = ({"block_id": auth_block, "section_id": auth_section,
                         "line_no": auth_line, "kind": auth_kind}
                        if chosen is not None else None)
            if role_status == "reference_only":
                ownership = "no_definition"
            elif chosen is None:
                ownership = "unresolved_conflict"
            elif len(candidates) > 1:
                ownership = "reconciled_duplicate"
            else:
                ownership = "single_definition"
            # ---- Pass 3: declared section-association precedence -------------
            assoc = resolve_requirement_section(
                role_status=role_status, chosen=chosen, candidates=candidates)
            requirement_associations[rid] = assoc
            node = {
                "node_type": "requirement", "node_id": req_node, "requirement_id": rid,
                "role_status": role_status,
                "definition_count": len(candidates), "reference_count": len(refs),
                "is_duplicate_definition": len(candidates) > 1,
                "duplicate_class": dclass,
                "definition_kind": auth_kind,
                "definition_block_id": auth_block,
                "definition_section_id": auth_section,
                "definition_line_no": auth_line,
                "definition_text": (segments[0]["text"] if segments else None),
                "definition_ownership": ownership,
                "selected_definition_occurrence": selected,
                # --- Pass 3 section-association contract (see SECTION_SOURCE_*) ---
                "section_id": assoc["section_id"],
                "section_source": assoc["section_source"],
                "section_association_rule": assoc["section_association_rule"],
                "section_association_reason": assoc["section_association_reason"],
                "source_artifact_id": assoc["source_artifact_id"],
                "source_artifact_kind": assoc["source_artifact_kind"],
                "ownership_status": assoc["ownership_status"],
                "definition_occurrence_ids": [c["block_id"] for c in candidates],
                "conflicting_definition_occurrence_ids": (
                    [c["block_id"] for c in candidates] if chosen is None
                    and role_status == "defined" else []),
                "reference_occurrence_ids": [r["block_id"] for r in refs],
                "normative_text": normative_text,
                "normative_completeness": completeness,
                "segment_block_ids": _seg_ids(segments),
                "segment_count": len(segments),
                "note_ids": note_ids, "example_ids": example_ids,
                "note_segments": note_segments,
                "note_continuation_count": sum(
                    max(0, len(s["block_ids"]) - 1) for s in note_segments),
                "unresolved_note_association_ids": unresolved_note_ids,
                "excluded_boilerplate_block_ids": boilerplate_ids,
                "encountered_artifact_ids": [a["block_id"] for a in artifacts],
                "boundary_reason": boundary_reason,
                "anchor_marker_only": anchor_marker_only,
            }
            emit_node(node)
            requirements_w.write(node, unique_key="node_id")
            artifact_catalog["requirement"].append(req_node)
            if auth_section:
                edge(auth_section, "section_defines_requirement", req_node)

            # ---- emit the normative_unit node + provenance edges ------------
            if role_status == "defined":
                nu_id = f"normative_unit:{rid}"
                nu_payload = {
                    "node_type": "normative_unit", "node_id": nu_id, "requirement_id": rid,
                    "definition_kind": auth_kind, "owning_section_id": auth_section,
                    "authoritative": ({"block_id": auth_block, "section_id": auth_section,
                                       "line_no": auth_line, "kind": auth_kind}
                                      if chosen is not None else None),
                    "normative_text": normative_text,
                    "char_len": len(normative_text) if normative_text else 0,
                    "segments": segments, "segment_block_ids": _seg_ids(segments),
                    "note_ids": note_ids, "example_ids": example_ids,
                    "note_segments": note_segments,
                    "note_continuation_count": sum(
                        max(0, len(s["block_ids"]) - 1) for s in note_segments),
                    "unresolved_note_association_ids": unresolved_note_ids,
                    "excluded_boilerplate_block_ids": boilerplate_ids,
                    "definition_ownership": ownership,
                    "selected_definition_occurrence": selected,
                    # --- Pass 3 section-association contract -----------------
                    "section_id": assoc["section_id"],
                    "section_source": assoc["section_source"],
                    "section_association_rule": assoc["section_association_rule"],
                    "source_artifact_id": assoc["source_artifact_id"],
                    "source_artifact_kind": assoc["source_artifact_kind"],
                    "ownership_status": assoc["ownership_status"],
                    "encountered_artifacts": artifacts,
                    "boundary_reason": boundary_reason,
                    "completeness_status": completeness,
                    "duplicate_class": dclass,
                    "is_duplicate_definition": len(candidates) > 1,
                    "definition_count": len(candidates),
                    "conflicting_definitions": ([{"block_id": c["block_id"],
                                                  "section_id": c["section_id"],
                                                  "line_no": c["line_no"], "kind": c["kind"]}
                                                 for c in candidates]
                                                if completeness == "duplicate_conflict" else []),
                    "anchor_marker_only": anchor_marker_only,
                    "source_digest": source_digest,
                    "build_id": build_id,
                }
                normative_units_w.write(nu_payload, unique_key="node_id")
                published_nu.append(nu_payload)
                emit_node(nu_payload)
                artifact_catalog["normative_unit"].append(nu_id)
                edge(req_node, "has_normative_unit", nu_id)
                for seg in segments:
                    if seg["role"] == "continuation":
                        edge(nu_id, "has_segment", seg["block_id"])
                        edge(seg["block_id"], "continues_requirement", req_node)
                for _nid in note_ids:
                    edge(nu_id, "has_note", _nid)
                for _uid in unresolved_note_ids:
                    edge(nu_id, "has_unresolved_association", _uid)
                for _eid in example_ids:
                    edge(nu_id, "has_example", _eid)
                for art in artifacts:
                    edge(nu_id, "encountered_artifact", art["block_id"])
                if completeness == "duplicate_conflict":
                    for c in candidates:
                        edge(nu_id, "conflicting_definition", c["block_id"])
        # ---- definitions & abbreviations (clause 3 / 4) ------------------
        definitions, abbreviations = self._build_definitions(sections)
        for d in definitions:
            definitions_w.write(d, unique_key="node_id")
            emit_node(d)
            artifact_catalog["definition"].append(d["node_id"])
            if d.get("section_id"):
                edge(d["section_id"], "contains_definition", d["node_id"])
        definition_ids = {d["node_id"] for d in definitions}
        for a in abbreviations:
            definitions_w.write(a, unique_key="node_id")
            emit_node(a)
            artifact_catalog["abbreviation"].append(a["node_id"])
            if a.get("section_id"):
                edge(a["section_id"], "contains_abbreviation", a["node_id"])
            # Pass 2 / D: a link is emitted ONLY when the key resolved to exactly one
            # definition, and the reverse alias edge makes the pair traversable both
            # ways ("what does ACDP stand for?" and "what is ACDP called?").
            if a.get("link_status") == "resolved" and a["defines_definition_id"] in definition_ids:
                edge(a["node_id"], "expands_to_definition", a["defines_definition_id"])
                edge(a["defines_definition_id"], "has_alias_abbreviation", a["node_id"])

        # ---- canonical source units (Package D) -------------------------
        # Ordered AFTER normative units and definitions on purpose: the source ROLE of a
        # block is derived from Phase 1's own typed records, never from its text, so the
        # records have to exist first.
        chunk_stats = self._build_source_units(
            blocks, published_blocks, source_units_w, emit_node, edge, artifact_catalog,
            reference_index, section_lookup, clause_path_by_section, figure_numbers,
            table_numbers, page_id, published_nu, definitions + abbreviations,
        )
        clause_occurrences.extend(chunk_stats["clause_occurrences"])

        # ---- unresolved external reference targets ----------------------
        # A citation whose target is genuinely absent from the source (an OCR gap
        # or an outbound reference) gets an EXPLICIT placeholder node. The graph
        # therefore stays closed, the unresolved-ness is a first-class fact, and
        # `no_dangling_edge_endpoints` can be strict over every namespace.
        annex_roots = {s.section_id for s in sections
                       if (s.clause_id or "").lower().startswith("annex")}
        by_target: dict[str, list[dict[str, Any]]] = {}
        for rec in reference_index:
            if rec.get("resolution_status") == "unresolved" and rec.get("placeholder_id"):
                by_target.setdefault(rec["expected_target_id"], []).append(rec)

        unresolved_placeholders: list[dict[str, Any]] = []
        for expected in sorted(by_target):
            recs = by_target[expected]
            namespace = recs[0]["target_namespace"]
            status, reason, evidence = self._classify_unresolved_target(
                namespace, expected, recs, MAX_TOP_LEVEL_CLAUSE, annex_roots)
            payload = {
                "node_type": "unresolved_reference",
                "semantic_type": "unresolved_reference_placeholder",
                "node_id": f"{UNRESOLVED_ID_PREFIX}{expected}",
                # --- non-authoritative by construction -------------------
                "authority_status": "unresolved",
                "resolution_status": status,
                "is_source_derived": False,
                "traversable": False,
                "citable": False,
                # --- what was cited and by whom --------------------------
                "expected_target_id": expected,
                "target_namespace": namespace,
                "relation": recs[0]["relation"],
                "target_raw": recs[0]["target_raw"],
                "reason": reason,
                "classification_evidence": evidence,
                "external_standard_context": sorted(
                    {r["external_standard_context"] for r in recs
                     if r.get("external_standard_context")}) or None,
                "citation_context_sample": next(
                    (r["citation_context"] for r in recs if r.get("citation_context")), None),
                "source_occurrence_ids": sorted({r["source"] for r in recs}),
                "reference_count": len(recs),
            }
            for rec in recs:
                rec["classified_resolution_status"] = status
            assert expected not in node_ids_emitted, (
                f"placeholder would shadow the genuine node {expected}")
            emit_node(payload)
            artifact_catalog["unresolved_reference"].append(payload["node_id"])
            unresolved_placeholders.append(payload)

        # ---- validation gates -------------------------------------------
        # Pass 2 gates read the PUBLISHED records, so they cannot be satisfied by the
        # intermediate structures whose failure they exist to detect.
        published_units = chunk_stats["published_units"]
        role_records = ([("block", b) for b in published_blocks]
                        + [("source_unit", t) for t in published_units]
                        + [("table_row", r) for r in published_rows])
        gates = _V.gate_all(self, sections, section_lookup, chunk_stats,
                                    duplicate_definitions, reference_only, definitions,
                                    node_ids_emitted, edge_endpoints, edges_w.count,
                                    normative_status_counts, unresolved_segment_refs,
                                    duplicate_conflicts,
                                    tables=tables, md_text=md_text, edge_records=edge_records,
                                    placeholders=unresolved_placeholders,
                                    block_roles={b["block_id"]: b["discourse_role"]
                                                 for b in published_blocks},
                                    semantic_block_ids={b["block_id"] for b in published_blocks
                                                        if b["is_semantic_evidence"]},
                                    boilerplate_blocks=boilerplate_blocks,
                                    normative_units=published_nu,
                                    source_units=published_units,
                                    reference_index=reference_index,
                                    clause_occurrences=clause_occurrences,
                                    abbreviations=abbreviations,
                                    role_records=role_records,
                                    source_digest=source_digest)

        clause_class_counts: dict[str, int] = {}
        for _o in clause_occurrences:
            clause_class_counts[_o["reference_class"]] = \
                clause_class_counts.get(_o["reference_class"], 0) + 1
        abbr_link_counts: dict[str, int] = {}
        for _a in abbreviations:
            abbr_link_counts[_a["link_status"]] = abbr_link_counts.get(_a["link_status"], 0) + 1
        definition_status_counts: dict[str, int] = {}
        for _d in definitions:
            definition_status_counts[_d["definition_status"]] = \
                definition_status_counts.get(_d["definition_status"], 0) + 1

        section_source_counts: dict[str, int] = {}
        ownership_status_counts: dict[str, int] = {}
        for _a in requirement_associations.values():
            section_source_counts[_a["section_source"]] = \
                section_source_counts.get(_a["section_source"], 0) + 1
            ownership_status_counts[_a["ownership_status"]] = \
                ownership_status_counts.get(_a["ownership_status"], 0) + 1

        manifest = {
            "phase": 1,
            "format": "single-stitched-markdown",
            # Pass 3: FROZEN. Pass 1 + Pass 2 made breaking record-level changes; the
            # version is bumped so a Phase 2 built against phase1-v2 cannot silently
            # consume phase1-v3 artifacts.
            "schema_version": LG.PHASE1_SCHEMA_VERSION,
            "schema_frozen": True,
            "schema_doc": "phase_1/SCHEMA.md",
            # Pass 3: deterministic build identity + normalised source path.
            "lineage": lineage_block,
            # kept at the top level for consumers that read them directly
            "source": source_path_logical,
            "source_digest": source_digest,
            "build_id": build_id,
            "producer_version": LG.PHASE1_PRODUCER_VERSION,
            "edge_schema": {
                "version": LG.PHASE1_EDGE_SCHEMA_VERSION,
                "keys": list(LG.EDGE_KEYS),
                "required": list(LG.EDGE_KEYS),
                "rejected_aliases": list(LG.REJECTED_EDGE_KEY_ALIASES),
                "note": "One canonical edge schema. Phase 1 never emits src/rel/dst "
                        "and the Phase 2 boundary never accepts them.",
            },
            # file NAMES only: an absolute path here would make the manifest
            # build-location dependent and break the determinism contract
            "outputs": {name: f"{name}.jsonl"
                        for name in ("sections", "pages", "blocks", "source_units", "figures",
                                     "tables", "definitions", "requirements_index",
                                     "normative_units", "edges", "nodes")},
            "side_outputs": [f"{name}.json" for name in
                             ("artifact_catalog", "reference_index",
                              "clause_reference_index", "validation_report")],
            "non_canonical_outputs": [LG.EXECUTION_LOG_NAME],
            "stats": {
                "section_count": sections_w.count,
                "block_count": blocks_w.count,
                "source_unit_count": source_units_w.count,
                "figure_count": figures_w.count,
                "table_count": tables_w.count,
                "definition_count": len(definitions),
                "abbreviation_count": len(abbreviations),
                "requirement_count": len(req_registry),
                "requirement_defined_count": sum(1 for r in req_registry.values() if r["definitions"]),
                "requirement_reference_only_count": len(reference_only),
                "duplicate_definition_count": len(duplicate_definitions),
                "edge_count": edges_w.count,
                "node_count": nodes_w.count,
                "reference_count": len(reference_index),
                "max_source_unit_chars": chunk_stats["max_chars"],
                "source_unit_role_counts": chunk_stats["role_counts"],
                "source_unit_external_carrier_counts":
                    chunk_stats["external_carrier_counts"],
                "source_unit_runs": chunk_stats["runs"],
                "source_unit_split_parts": chunk_stats["split_units"],
                "source_unit_ocr_repairs": len(chunk_stats["merges"]),
                "source_unit_layer_version": chunk_stats["layer_version"],
                "source_unit_structural_split_chars":
                    chunk_stats["structural_split_chars"],
                "oversize_unit_count": chunk_stats["oversize_units"],
                "normative_unit_count": normative_units_w.count,
                "normative_status_counts": normative_status_counts,
                "normative_incomplete_count": len(incomplete_normative_units),
                "duplicate_conflict_count": len(duplicate_conflicts),
                # --- Pass 2 -------------------------------------------------
                "boilerplate_block_count": len(boilerplate_blocks),
                "semantic_block_count": len(semantic_block_ids),
                "note_marker_count": note_stats["markers"],
                "note_continuation_count": note_stats["continuations"],
                "unresolved_note_association_count": note_stats["unresolved"],
                "clause_reference_occurrence_count": len(clause_occurrences),
                "clause_reference_class_counts": clause_class_counts,
                "abbreviation_link_counts": abbr_link_counts,
                "definition_status_counts": definition_status_counts,
                # --- Pass 3 ---------------------------------------------------
                "requirement_section_source_counts": section_source_counts,
                "requirement_ownership_status_counts": ownership_status_counts,
            },
            "field_semantics": {
                "requirement_defs":
                    "AUTHORITATIVE: the occurrence that DEFINES the requirement.",
                "requirement_refs":
                    "AUTHORITATIVE: citation occurrences only; disjoint from "
                    "requirement_defs on every artifact.",
                "requirement_ids_mentioned":
                    "Compatibility union of defs and refs. This field is "
                    "NON-AUTHORITATIVE for ownership -- use requirement_defs to "
                    "decide who owns a requirement and requirement_refs to decide "
                    "who cites it.",
                "is_semantic_evidence":
                    "False for publication boilerplate: the block is retained "
                    "losslessly but must not be quoted, cited or retrieved.",
                "note_role":
                    "marker | continuation | null. A continuation was attached to a "
                    "NOTE by the evidence rule in note_boundary_evidence.",
                "unresolved_note_association":
                    "An undecidable NOTE boundary. The block belongs to NEITHER the "
                    "normative body nor the NOTE text.",
                "reference_class":
                    "Disposition of a clause-reference candidate; see "
                    "clause_reference_index.json for every occurrence.",
                "section_source":
                    "AUTHORITATIVE: which declared precedence step resolved the "
                    "requirement's section. One of "
                    + " | ".join(SECTION_SOURCE_VALUES) + ". Never derived from a "
                    "referencing occurrence.",
                "ownership_status":
                    "owned | unresolved_conflict | no_definition. Whether a canonical "
                    "DEFINING occurrence was selected at all, independent of whether "
                    "that occurrence resolved to a section.",
                "build_id":
                    "Deterministic content build identity. Rows carrying it belong to "
                    "the build whose manifest declares the same value; a row with a "
                    "different value is an artifact from another run.",
            },
            "notes": [
                "Requirement occurrences are typed: definition (line-leading id, prose or table row) vs reference.",
                "Ownership binds to the authoritative defining occurrence; duplicates recorded, not silently dropped.",
                "Retrieval units are bounded and split at requirement/paragraph boundaries; blocks are lossless containment.",
                "page_index is a synthetic schema-parity page; physical_page is null (stitched md has no page map).",
                "Publication boilerplate is retained in blocks.jsonl and excluded from every semantic layer (is_semantic_evidence=false).",
                "NOTE / EXAMPLE bodies never enter normative_text; an undecidable boundary is recorded as an unresolved association.",
                "Every clause-reference candidate is recorded in clause_reference_index.json with its extraction rule and disposition.",
                "Pass 3: manifest.json is written LAST and indexes every artifact with its SHA-256; build_execution.json is NON-canonical (wall clock, host, absolute paths) and is excluded from every digest and determinism comparison.",
                "Pass 3: a requirement's section comes from the declared section-association precedence recorded in section_source / section_association_rule -- never from a citation.",
            ],
        }
        (output_root / "artifact_catalog.json").write_text(json.dumps(artifact_catalog, ensure_ascii=False, indent=2), encoding="utf-8")
        (output_root / "reference_index.json").write_text(json.dumps(reference_index, ensure_ascii=False, indent=2), encoding="utf-8")
        # Pass 2 / C: the full candidate ledger -- accepted AND rejected -- so
        # precision is auditable and edge count is never the only evidence.
        (output_root / "clause_reference_index.json").write_text(
            json.dumps(clause_occurrences, ensure_ascii=False, indent=2), encoding="utf-8")

        unresolved = [r for r in reference_index if r.get("resolution_status") == "unresolved"]

        # --- reference accounting, split by AUTHORITY (A2) -----------------
        _PH_KEYS = ("node_id", "expected_target_id", "target_namespace", "relation",
                    "resolution_status", "authority_status", "is_source_derived", "reason",
                    "classification_evidence", "external_standard_context",
                    "citation_context_sample", "source_occurrence_ids", "reference_count",
                    "traversable", "citable")

        def _ph(status):
            return [{k: p[k] for k in _PH_KEYS}
                    for p in unresolved_placeholders if p["resolution_status"] == status]

        dangling_internal = next(g for g in gates
                                 if g["name"] == "no_dangling_edge_endpoints")["detail"]["sample"]
        resolved_targets = sorted({r["expected_target_id"] for r in reference_index
                                   if r.get("resolution_status") == "resolved"
                                   and r.get("expected_target_id")})

        # --- unresolved rows (A3) and positional header mappings (A4) ------
        unresolved_rows = [
            {"row_id": f"{t['row']['table_id']}:row:{r['row_index']}",
             "table_id": t["row"]["table_id"], "caption": t["row"]["caption"],
             "fragment_id": r["fragment_id"], "section_id": t["row"]["section_id"],
             "clause_path": clause_path_by_section.get(t["row"]["section_id"] or "", None),
             "source_row_index": r["source_row_index"], "raw_cells": r["raw_cells"],
             "row_role": r["row_role"], "row_role_reason": r["row_role_reason"],
             "header_resolution_status": r["header_resolution_status"],
             "cell_count": len(r["raw_cells"]),
             "header_width": len(t["row"]["header_keys"])}
            for t in tables for r in t["row"]["rows"]
            if r["row_role"] == ROW_ROLE_UNRESOLVED]
        positional_summary = [
            {"table_id": t["row"]["table_id"], "caption": t["row"]["caption"],
             "section_id": t["row"]["section_id"],
             "header_confidence": t["row"]["header_confidence"],
             "header_resolution_status": t["row"]["header_resolution_status"],
             "header_width": len(t["row"]["header_keys"]),
             "row_count": t["row"]["row_count"],
             "positional_rows": sum(1 for r in t["row"]["rows"]
                                    if r["header_resolution_status"] == HEADER_MAP_POSITIONAL),
             "first_row_cells_sample": (t["row"]["rows"][0]["raw_cells"][:4]
                                        if t["row"]["rows"] else [])}
            for t in tables
            if any(r["header_resolution_status"] == HEADER_MAP_POSITIONAL
                   for r in t["row"]["rows"])]

        validation = {
            "stats": manifest["stats"],
            "gates": gates,
            "passed": all(g["passed"] for g in gates if g["critical"]),
            "sections_without_title": [s.section_id for s in sections if not s.title],
            # ---- reference resolution, by authority ----
            "dangling_internal_endpoints": dangling_internal,
            "dangling_internal_endpoint_count": len(dangling_internal),
            "resolved_reference_targets": resolved_targets,
            "resolved_reference_target_count": len(resolved_targets),
            "unresolved_reference_placeholders": _ph(RESOLUTION_UNRESOLVED),
            "unresolved_reference_placeholder_count": len(_ph(RESOLUTION_UNRESOLVED)),
            "waived_source_absences": _ph(RESOLUTION_WAIVED),
            "waived_source_absence_count": len(_ph(RESOLUTION_WAIVED)),
            "invalid_reference_candidates": _ph(RESOLUTION_INVALID),
            "invalid_reference_candidate_count": len(_ph(RESOLUTION_INVALID)),
            # ---- table row classification ----
            "unresolved_table_rows": unresolved_rows,
            "unresolved_table_row_count": len(unresolved_rows),
            "positional_header_tables": positional_summary,
            "positional_header_row_count": sum(p["positional_rows"] for p in positional_summary),
            "unresolved_reference_count": len(unresolved),
            "unresolved_sample": unresolved[:25],
            "duplicate_definitions": duplicate_definitions,
            "reference_only_requirements": reference_only[:100],
            "incomplete_normative_units": incomplete_normative_units[:100],
            "incomplete_normative_unit_count": len(incomplete_normative_units),
            "duplicate_conflicts": duplicate_conflicts[:100],
            "duplicate_conflict_count": len(duplicate_conflicts),
            "figures_without_number": [f["row"]["figure_id"] for f in figures if not f["row"]["caption_number"]],
            "tables_without_number": [t["row"]["table_id"] for t in tables if not t["row"]["caption_number"]],
            # ---- Pass 2 residuals, enumerated so they can be cited ----
            "boilerplate_blocks": boilerplate_blocks,
            "boilerplate_block_count": len(boilerplate_blocks),
            "note_continuations": [
                {"block_id": b["block_id"], "note_of_block_id": b["note_of_block_id"],
                 "evidence": b["note_boundary_evidence"], "section_id": b["section_id"]}
                for b in published_blocks if b.get("note_role") == "continuation"],
            "unresolved_note_associations": [
                {"block_id": b["block_id"], "section_id": b["section_id"],
                 **b["unresolved_note_association"]}
                for b in published_blocks if b.get("unresolved_note_association")],
            "clause_reference_class_counts": clause_class_counts,
            "clause_reference_rejected": [
                {k: o[k] for k in ("occurrence_id", "source", "matched_text",
                                   "target_clause", "rule", "reference_class")}
                for o in clause_occurrences if o["status"] == "rejected"][:200],
            "clause_reference_absent_targets": sorted(
                {o["target_clause"] for o in clause_occurrences
                 if o["reference_class"] == "internal_absent"}),
            "clause_reference_external_targets": sorted(
                {o["target_clause"] for o in clause_occurrences
                 if o["reference_class"] == "external_standard"}),
            "abbreviation_link_counts": abbr_link_counts,
            "abbreviations_unlinked": [
                {"node_id": a["node_id"], "abbreviation": a["abbreviation"],
                 "expansion": a.get("expansion"), "link_status": a["link_status"],
                 "candidate_definition_ids": a["candidate_definition_ids"]}
                for a in abbreviations if a["link_status"] != "resolved"],
            "definition_status_counts": definition_status_counts,
            "definition_anomalies": [
                {"clause_id": d["clause_id"], "term": d["term"],
                 "term_status": d["term_status"],
                 "definiens_status": d["definiens_status"],
                 "definition_status": d["definition_status"],
                 "term_scope_conflict": d["term_scope_conflict"]}
                for d in definitions if d["definition_status"] != "ok"
                or d["term_scope_conflict"]],
        }

        # ==================================================================
        # Pass 3 -- write order, digests, gates, manifest, atomic install
        # ==================================================================
        # Order matters and is the whole point:
        #   1. close every record stream so the bytes on disk are final
        #   2. derive the KB from those bytes
        #   3. digest every artifact BY READING IT BACK from disk
        #   4. run the Pass 3 gates over the recomputed digests
        #   5. write validation_report.json, then digest IT
        #   6. write manifest.json LAST -- it indexes everything, including the
        #      validation report, so it can carry a complete digest table
        #   7. write the NON-canonical execution log
        #   8. re-verify the staged directory from scratch
        #   9. install it over `install_root` in one rename
        for w in (sections_w, pages_w, blocks_w, source_units_w, figures_w, tables_w,
                  definitions_w, requirements_w, normative_units_w, edges_w, nodes_w):
            w.close()

        kb = KnowledgeBaseWriter(
            sections=self._read_jsonl(output_root / "sections.jsonl"),
            pages=self._read_jsonl(output_root / "pages.jsonl"),
            blocks=self._read_jsonl(output_root / "blocks.jsonl"),
            source_units=self._read_jsonl(output_root / "source_units.jsonl"),
            figures=self._read_jsonl(output_root / "figures.jsonl"),
            tables=self._read_jsonl(output_root / "tables.jsonl"),
            # F13: the KB gets the LINEAGE block, not the whole manifest. Embedding
            # the manifest would embed the artifact digest table -- including the
            # KB's own -- which cannot be computed before the KB exists.
            manifest={"schema_version": manifest["schema_version"],
                      "lineage": lineage_block, "stats": manifest["stats"]},
            requirements=self._read_jsonl(output_root / "requirements_index.jsonl"),
        )
        kb.save(kb_path, include_section_text=not self.args.no_section_text)

        # ---- digests of everything except validation_report + manifest -----
        pre_names = tuple(n for n in LG.DIGEST_ORDER if n != "validation_report.json")
        artifact_table = LG.build_artifact_table(output_root, build_id=build_id,
                                                 names=pre_names)
        pass3 = _V.gate_lineage(self, 
            output_root=output_root, input_path=input_path, manifest=manifest,
            lineage_block=lineage_block, artifact_table=artifact_table,
            requirement_associations=requirement_associations,
            requirements_defined=[rid for rid, a in requirement_associations.items()
                                  if a["ownership_status"] != OWNERSHIP_NO_DEFINITION],
            edge_records=edge_records)
        gates.extend(pass3)
        validation["gates"] = gates
        validation["passed"] = all(g["passed"] for g in gates if g["critical"])
        validation["lineage"] = lineage_block
        validation["artifact_digests"] = {n: e["sha256"] for n, e in artifact_table.items()}
        validation["requirement_section_association"] = {
            "precedence": list(SECTION_SOURCE_VALUES),
            "section_source_counts": section_source_counts,
            "ownership_status_counts": ownership_status_counts,
            "table_row_requirements": sorted(
                rid for rid, a in requirement_associations.items()
                if a["section_source"] == SECTION_SOURCE_TABLE_ROW),
            "unresolved_requirements": sorted(
                rid for rid, a in requirement_associations.items()
                if a["section_source"] == SECTION_SOURCE_UNRESOLVED),
        }
        (output_root / "validation_report.json").write_text(
            json.dumps(validation, ensure_ascii=False, indent=2), encoding="utf-8")

        # ---- the validation report is itself a digest-covered artifact ------
        artifact_table.update(LG.build_artifact_table(
            output_root, build_id=build_id, names=("validation_report.json",)))
        manifest["artifacts"] = artifact_table
        manifest["artifact_set_digest"] = LG.artifact_set_digest(
            {n: e["sha256"] for n, e in artifact_table.items()})
        manifest["validation_passed"] = validation["passed"]
        (output_root / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

        # ---- NON-canonical execution log ------------------------------------
        # Everything irreproducible lives here and ONLY here: it is excluded from the
        # digest table, from `artifact_set_digest` and from every determinism check.
        # Nothing downstream may read it for semantics.
        LG_now = _execution_timestamp()
        (output_root / LG.EXECUTION_LOG_NAME).write_text(json.dumps({
            "non_canonical": True,
            "note": "Operational metadata only. Not digest-covered, not part of the "
                    "build identity, never a semantic input.",
            "build_id": build_id,
            "artifact_set_digest": manifest["artifact_set_digest"],
            "generated_at": LG_now,
            "source_path_absolute": str(input_path.resolve()),
            "install_root_absolute": str(install_root.resolve()),
            "staging_root_absolute": str(output_root.resolve()),
            "python_version": sys.version.split()[0],
            "platform": platform.platform(),
            "existing_build_at_install_root": LG.read_existing_identity(install_root),
        }, ensure_ascii=False, indent=2), encoding="utf-8")

        # ---- independent re-verification of the staged directory ------------
        verify = LG.verify_output_dir(output_root, source_path=input_path,
                                      require_validation_passed=self.gate_on)
        # `execution` is attached to the RETURNED manifest only -- manifest.json on
        # disk was already written and stays free of build-location metadata.
        manifest["execution"] = {"non_canonical": True,
                                 "staged_verification": verify.to_dict()}
        if not verify.ok and self.gate_on:
            raise SystemExit(
                f"[P1] staged output failed the output contract: {verify.problems}. "
                f"Staging directory kept for inspection: {output_root}")

        if self.gate_on and not validation["passed"]:
            failed = [g["name"] for g in gates if g["critical"] and not g["passed"]]
            raise SystemExit(f"[P1] CRITICAL validation gates failed: {failed}. "
                             f"See {output_root/'validation_report.json'}. "
                             f"Staging directory kept: {output_root}. "
                             f"Re-run with --no-gate to force output.")

        # ---- install: one directory-level rename ----------------------------
        install = LG.install_output_dir(output_root, install_root,
                                        on_existing=on_existing)
        manifest["execution"]["install"] = install
        self._staging_root = None
        if external_kb_path is not None:
            external_kb_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(install_root / "knowledge_base.json", external_kb_path)
        return manifest

    # ------------------------------------------------------------------
    @staticmethod
    def _ancestors(sec, section_lookup) -> tuple[list[str], str]:
        chain: list = []
        cur = sec
        seen: set[str] = set()
        while cur is not None and cur.parent_clause_id and cur.parent_clause_id not in seen:
            seen.add(cur.parent_clause_id)
            parent = section_lookup.get(f"section:{cur.parent_clause_id}")
            if parent is None:
                break
            chain.append(parent)
            cur = parent
        chain.reverse()
        anc_ids = [c.clause_id for c in chain]
        parts = [f"{c.clause_id} {c.title}".strip() for c in chain] + [f"{sec.clause_id} {sec.title}".strip()]
        return anc_ids, " > ".join(p for p in parts if p)

    # ------------------------------------------------------------------
    @staticmethod
    def _resolve_clause_occurrences(occurrences, *, src, source_clause, section_lookup):
        """Attach identity, provenance and target existence to text-level clause
        candidates. ``internal_candidate`` becomes ``internal_resolved`` /
        ``internal_absent`` once the section table is known; a rejected candidate
        keeps its named reason and produces no edge."""
        out = []
        for i, o in enumerate(occurrences, start=1):
            exists = f"section:{o['target_clause']}" in section_lookup
            cls = o["reference_class"]
            if cls == "internal_candidate":
                cls = "internal_resolved" if exists else "internal_absent"
            out.append({
                "occurrence_id": f"{src}#clauseref:{i:03d}",
                "source": src,
                "source_clause": source_clause,
                "rule": o["rule"],
                "matched_text": o["matched_text"],
                "char_offset": o["char_offset"],
                "target_raw": o["target_raw"],
                "target_clause": o["target_clause"],
                "target_section_id": f"section:{o['target_clause']}",
                "target_exists": exists,
                "reference_class": cls,
                "external_standard_context": o["external_standard_context"],
                "status": o["status"],
            })
        return out

    def _emit_nonreq_refs(self, src, fig_refs, tbl_refs, clause_occ, annex_refs,
                          section_lookup, figure_numbers, table_numbers, edge, reference_index,
                          src_text=""):
        """Emit reference edges. A citation whose target exists points at the genuine
        node. A citation whose target does NOT exist points at an
        ``unresolved:<target>`` placeholder - never at the authoritative id - so the
        graph stays closed without inventing a source entity."""

        def _emit(relation: str, target: str, raw: str, resolved: bool, namespace: str,
                  extra: Optional[dict[str, Any]] = None) -> None:
            dst = target if resolved else f"{UNRESOLVED_ID_PREFIX}{target}"
            edge(src, relation, dst)
            rec = {"source": src, "relation": relation, "target_raw": raw,
                   "expected_target_id": target, "target_namespace": namespace,
                   "target_resolved": target if resolved else None,
                   "edge_target": dst,
                   "resolution_status": "resolved" if resolved else "unresolved"}
            if extra:
                rec.update(extra)
            if not resolved:
                rec["placeholder_id"] = dst
                ctx = self._citation_context(src_text, raw)
                if ctx:
                    rec["citation_context"] = ctx
                    m = EXTERNAL_STANDARD_RE.search(ctx.split(raw)[0] if raw in ctx else ctx)
                    if m:
                        rec.setdefault("external_standard_context", m.group(1))
            reference_index.append(rec)

        for fref in fig_refs:
            _emit("references_figure", f"figure:{fref}", f"Figure {fref}",
                  fref in figure_numbers, "figure")
        for tref in tbl_refs:
            _emit("references_table", f"table:{tref}", f"Table {tref}",
                  tref in table_numbers, "table")
        # Pass 2 / C: an INTERNAL clause citation becomes a `references_clause` edge
        # (to the genuine section, or to an explicit placeholder when the target is
        # absent from this document). An EXTERNAL-standard section reference is a
        # distinct category: it is not a reference to this document at all, so it
        # gets NO edge and NO internal placeholder -- it would otherwise resolve to
        # this document's like-numbered clause (the "ISO 15118-2, Clause 3" ->
        # `section:3` false positive). It stays queryable in the reference index and
        # in `clause_reference_index.json`.
        for o in clause_occ:
            if o["status"] != "accepted":
                continue
            common = {"occurrence_id": o["occurrence_id"],
                      "extraction_rule": o["rule"],
                      "matched_text": o["matched_text"],
                      "source_clause": o["source_clause"],
                      "reference_class": o["reference_class"],
                      **({"external_standard_context": o["external_standard_context"]}
                         if o["external_standard_context"] else {})}
            if o["reference_class"] in CLAUSE_REF_RESOLVED_CLASSES:
                _emit("references_clause", o["target_section_id"], o["matched_text"],
                      o["target_exists"], "section", extra=common)
            else:
                reference_index.append({
                    "source": src, "relation": "references_clause",
                    "target_raw": o["matched_text"],
                    "expected_target_id": o["target_section_id"],
                    "target_namespace": "section", "target_resolved": None,
                    "edge_target": None,
                    "resolution_status": "external_or_out_of_scope",
                    "citation_context": self._citation_context(src_text, o["matched_text"]),
                    **common})
        for aref in annex_refs:
            _emit("references_annex", f"section:Annex {aref}", f"Annex {aref}",
                  f"section:Annex {aref}" in section_lookup, "section")

    @staticmethod
    def _citation_context(text: str, raw: str, before: int = 90, after: int = 40) -> Optional[str]:
        """The verbatim window around a citation, kept as the evidence for its
        classification."""
        if not text or not raw:
            return None
        i = text.find(raw)
        if i < 0:
            return None
        return text[max(0, i - before): i + len(raw) + after]

    @staticmethod
    def _classify_unresolved_target(namespace: str, expected: str, records: list[dict[str, Any]],
                                    max_top_clause: int, annex_roots: set[str]) -> tuple[str, str, list[str]]:
        """Classify an unresolved citation target deterministically.

        Returns ``(resolution_status, reason, evidence)``.

        * ``invalid``    - the citation is not a reference to THIS document: its id lies
          outside the document's own numbering space, or an external standard designator
          immediately precedes it.
        * ``waived``     - a declared, evidenced source absence.
        * ``unresolved`` - inside this document's namespace but absent from the source.
        """
        evidence: list[str] = []
        if expected in DECLARED_SOURCE_ABSENCE_WAIVERS:
            return (RESOLUTION_WAIVED, DECLARED_SOURCE_ABSENCE_WAIVERS[expected],
                    ["declared_waiver"])
        designators = sorted({r["external_standard_context"] for r in records
                              if r.get("external_standard_context")})
        if designators:
            evidence.append("external_standard_designator=" + ",".join(designators))
        if namespace == "section":
            ident = expected.split(":", 1)[1]
            if ident.lower().startswith("annex"):
                if expected not in annex_roots:
                    evidence.append(f"annex_letter_outside_document_annexes({sorted(annex_roots)[:1]}..)")
                    return (RESOLUTION_INVALID,
                            "annex letter is not one of this document's annexes", evidence)
            else:
                head = ident.split(".")[0]
                if head.isdigit() and int(head) > max_top_clause:
                    evidence.append(f"clause_head_{head}_exceeds_max_top_level_clause_{max_top_clause}")
                    return (RESOLUTION_INVALID,
                            "clause number lies outside this document's clause space", evidence)
        if designators:
            return (RESOLUTION_INVALID,
                    "citation is qualified by an external standard designator", evidence)
        return (RESOLUTION_UNRESOLVED,
                "target is inside this document's namespace but absent from the source", evidence)

    # ------------------------------------------------------------------
    def _build_figures(self, blocks: list[MdBlock]) -> list[dict[str, Any]]:
        figures: list[dict[str, Any]] = []
        seen: set[str] = set()
        for b in blocks:
            if b.label != "image_description":
                continue
            caption = b.extras.get("caption", "")
            caption_number = b.extras.get("caption_number")
            num = _num_only(caption_number)
            figure_id = f"figure:{num}" if num else f"figure:{b.node_id}"
            if figure_id in seen:
                figure_id = f"figure:{b.node_id}"
            seen.add(figure_id)
            figures.append({
                "block_id": b.node_id,
                "caption_number_num": num,
                "row": {
                    "figure_id": figure_id,
                    "caption": caption,
                    "caption_number": caption_number,
                    "page_indices": [self.PAGE_INDEX],
                    "physical_page": None,
                    "start_page_index": self.PAGE_INDEX,
                    "end_page_index": self.PAGE_INDEX,
                    "section_id": b.section_id,
                    "source_line_no": b.line_no,
                    "image_path": "",
                    "source_block_ids": [b.node_id],
                    "caption_block_id": b.node_id,
                    "image_block_id": b.node_id,
                    "bbox": None,
                    "clause_context": b.section_id,
                    "from_image_description": True,
                    "summary_short": None,
                    "detailed_description": b.extras.get("detailed_description", b.text),
                },
            })
        return figures

    def _find_caption_block(self, blocks: list[MdBlock], idx: int,
                            consumed: set[str]) -> Optional[MdBlock]:
        """Nearest preceding ``table_title`` for the table block at ``idx``.

        Scans back up to ``MAX_CAPTION_LOOKBACK`` blocks and steps over inline OCR
        boilerplate (the ISO copyright lines the scan otherwise stops on - the root
        cause of the Table 132 caption loss). Any other content, another table, a
        figure, or a section heading ends the scan. A caption already claimed by an
        earlier table is never reused."""
        for j in range(idx - 1, max(-1, idx - 1 - MAX_CAPTION_LOOKBACK), -1):
            b = blocks[j]
            if b.label == "table_title":
                return None if b.node_id in consumed else b
            if b.label == "text" and BOILERPLATE_RE.search(b.text or ""):
                continue                     # OCR page furniture: keep looking
            return None                      # real content / another artifact: stop
        return None

    def _build_tables(self, blocks: list[MdBlock]) -> list[dict[str, Any]]:
        """Build logical tables from physical ``<table>`` fragments.

        Each fragment is fully accounted (``analyze_table_fragment``); fragments are
        merged into one logical table only on positive continuation evidence
        (``_merge_table_fragments``)."""
        block_index = {b.node_id: i for i, b in enumerate(blocks)}
        # independent structural inventory used by the merge blockers
        title_orders = sorted(b.block_id for b in blocks if b.label == "table_title")
        heading_orders = sorted(b.block_id for b in blocks if b.label == "paragraph_title")

        raw_tables: list[dict[str, Any]] = []
        consumed_captions: set[str] = set()
        for idx, b in enumerate(blocks):
            if b.label != "table":
                continue
            analysis = analyze_table_fragment(b.raw_text)
            caption = caption_number = caption_block_id = None
            cap_block = self._find_caption_block(blocks, idx, consumed_captions)
            if cap_block is not None:
                caption = cap_block.extras.get("caption")
                caption_number = cap_block.extras.get("caption_number")
                caption_block_id = cap_block.node_id
                consumed_captions.add(cap_block.node_id)
            num = _num_only(caption_number)
            open_tag = ""
            mt = TABLE_OPEN_TAG_RE.search(b.raw_text)
            if mt:
                open_tag = mt.group(0)
            ms = TABLE_ATTR_SUMMARY_RE.search(open_tag)
            summary = html.unescape(ms.group(1)) if ms else None
            mc = TABLE_ATTR_CAPTION_RE.search(open_tag)
            if mc and mc.group(1).strip():
                caption = html.unescape(mc.group(1).strip())
                caption_number = parse_caption_number(caption, "table") or caption_number
                num = _num_only(caption_number) or num
            raw_tables.append({
                "block_id": b.node_id,
                "block_order": b.block_id,
                "caption_number_num": num,
                "header": analysis["header"],
                "header_keys": analysis["header_keys"],
                "analysis": analysis,
                "line_no": b.line_no,
                "section_id": b.section_id,
                "caption": caption,
                "caption_number": caption_number,
                "summary": summary,
                "caption_block_id": caption_block_id,
                "raw_text": b.raw_text,
            })

        merged = self._merge_table_fragments(raw_tables, title_orders, heading_orders)

        out: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        for t in merged:
            table_id = t["table_id"]
            if table_id in seen_ids:
                table_id = f"table:{t['block_id']}"
            seen_ids.add(table_id)
            header_keys = t["header_keys"]
            rows_out: list[dict[str, Any]] = []
            for i, r in enumerate(t["rows"]):
                cells = r["cells"]
                mapped, status = map_cells_by_header(cells, header_keys, r["row_role"])
                rows_out.append({
                    "row_index": i,
                    "cells": cells,
                    "raw_cells": list(cells),
                    "cell_count": len(cells),
                    "header_width": len(header_keys),
                    "cells_by_header": mapped,
                    "header_resolution_status": status,
                    "row_role": r["row_role"],
                    "row_role_reason": r["row_role_reason"],
                    "source_row_index": r["source_row_index"],
                    "fragment_id": r["fragment_id"],
                    "source_block_id": r["source_block_id"],
                    "source_line_no": r["source_line_no"],
                })
            acc = {k: sum(f["accounting"][k] for f in t["fragments"])
                   for k in ("parsed", *ROW_ROLES)}
            acc["emitted"] = len(rows_out)
            out.append({
                "block_id": t["block_id"],
                "caption_number_num": t["caption_number_num"],
                "row": {
                    "table_id": table_id,
                    "caption": t["caption"],
                    "caption_number": t["caption_number"],
                    "summary": t["summary"],
                    "header": t["header"],
                    "header_keys": header_keys,
                    "header_levels": t["header_levels"],
                    "header_confidence": t["header_confidence"],
                    "header_only": t["header_only"],
                    "header_width": len(header_keys),
                    # table-level roll-up: `positional` means NO header band was
                    # resolved, so column semantics are a positional fallback and must
                    # not be read as ISO column names.
                    "header_resolution_status": (
                        HEADER_MAP_POSITIONAL if not header_keys
                        else (HEADER_MAP_PARTIAL
                              if any(r["header_resolution_status"] == HEADER_MAP_PARTIAL
                                     for r in rows_out)
                              else HEADER_MAP_RESOLVED)),
                    "rows": rows_out,
                    "row_count": len(rows_out),
                    "row_accounting": acc,
                    "header_rows_raw": t["header_rows_raw"],
                    "ignored_rows_raw": t["ignored_rows_raw"],
                    "merge_status": t["merge_status"],
                    "fragments": t["fragments"],
                    "page_indices": [self.PAGE_INDEX],
                    "physical_page": None,
                    "section_id": t["section_id"],
                    "source_line_no": t["line_no"],
                    "source_block_ids": t["source_block_ids"],
                    "fragment_block_ids": t["fragment_block_ids"],
                    "is_multi_fragment": len(t["fragment_block_ids"]) > 1,
                    "caption_block_id": t["caption_block_id"],
                    "raw_html_parts": t["raw_html_parts"],
                },
            })
        return out

    @staticmethod
    def _merge_evidence(t: dict[str, Any], parent: Optional[dict[str, Any]],
                        title_orders: Sequence[int],
                        heading_orders: Sequence[int]) -> tuple[list[str], list[str]]:
        """Decide whether fragment ``t`` continues logical table ``parent``.

        Returns ``(evidence, blockers)``. A merge happens ONLY when there is at
        least one positive continuation signal and NO blocker. Proximity alone is
        never sufficient - the P1-PASS1-002 defect was merging on width similarity
        with no adjacency, caption, or clause check at all."""
        evidence: list[str] = []
        blockers: list[str] = []
        if parent is None:
            return evidence, ["no_open_table"]
        # --- blockers: positive evidence that this is a NEW logical table ---
        if t["caption_number_num"] or t["caption"]:
            blockers.append("explicit_table_identity")
        if t["section_id"] != parent["section_id"]:
            blockers.append("clause_change")
        lo, hi = parent["last_fragment_order"], t["block_order"]
        if hi - lo > MAX_FRAGMENT_BLOCK_GAP:
            blockers.append("not_adjacent")
        if any(lo < o < hi for o in title_orders):
            blockers.append("new_table_caption_between")
        if any(lo < o < hi for o in heading_orders):
            blockers.append("section_heading_between")
        # --- structural compatibility -------------------------------------
        if t["analysis"]["width"] and parent["width"] and t["analysis"]["width"] == parent["width"]:
            evidence.append("column_width_match")
        else:
            blockers.append("column_width_mismatch")
        if t["header"] and parent["header"] and t["header"] == parent["header"]:
            evidence.append("repeated_header")
        elif not t["header"]:
            evidence.append("continuation_without_own_header")
        elif parent["header"] and len(t["header"]) == len(parent["header"]):
            evidence.append("compatible_header_width")
        else:
            blockers.append("header_mismatch")
        if hi - lo <= MAX_FRAGMENT_BLOCK_GAP:
            evidence.append("block_adjacent")
        return evidence, blockers

    def _merge_table_fragments(self, raw_tables: list[dict[str, Any]],
                               title_orders: Sequence[int],
                               heading_orders: Sequence[int]) -> list[dict[str, Any]]:
        """Group physical fragments into logical tables on positive continuation
        evidence only, preserving per-fragment provenance and accounting."""
        merged: list[dict[str, Any]] = []
        for t in raw_tables:
            a = t["analysis"]
            parent = merged[-1] if merged else None
            evidence, blockers = self._merge_evidence(t, parent, title_orders, heading_orders)
            do_merge = bool(evidence) and not blockers
            frag = {
                "fragment_id": t["block_id"],
                "block_id": t["block_id"],
                "block_order": t["block_order"],
                "section_id": t["section_id"],
                "source_line_no": t["line_no"],
                "accounting": a["accounting"],
                "header": a["header"],
                "header_confidence": a["header_confidence"],
                "width": a["width"],
                "merge_status": "merged" if do_merge else (
                    "standalone" if blockers != ["no_open_table"] else "first_fragment"),
                "merge_evidence": evidence,
                "merge_blockers": blockers,
            }
            # A merged fragment's own header band is only a REPEATED header if it
            # actually repeats the parent's. If it does not, those rows are data that
            # would otherwise disappear into the header bucket - re-emit them.
            parent_header_row = (parent["header_rows_raw"][0]
                                 if do_merge and parent["header_rows_raw"] else None)
            emit_roles = set(EMITTED_ROW_ROLES)
            promoted: set[int] = set()
            if do_merge:
                for pr in a["parsed_rows"]:
                    if (pr["row_role"] == ROW_ROLE_HEADER
                            and pr["row_role_reason"] != "repeated_header_row"
                            and pr["cells"] != parent_header_row):
                        promoted.add(pr["source_row_index"])
            rows = [{"cells": p["cells"],
                     "row_role": (ROW_ROLE_DATA if p["source_row_index"] in promoted
                                  else p["row_role"]),
                     "row_role_reason": ("fragment_header_not_repeated_reclassified_as_data"
                                         if p["source_row_index"] in promoted
                                         else p["row_role_reason"]),
                     "source_row_index": p["source_row_index"],
                     "fragment_id": t["block_id"],
                     "source_block_id": t["block_id"],
                     "source_line_no": t["line_no"]}
                    for p in a["parsed_rows"]
                    if p["row_role"] in emit_roles or p["source_row_index"] in promoted]
            if promoted:
                frag["accounting"][ROW_ROLE_HEADER] -= len(promoted)
                frag["accounting"][ROW_ROLE_DATA] += len(promoted)
            hdr_raw = [p["cells"] for p in a["parsed_rows"]
                       if p["row_role"] == ROW_ROLE_HEADER
                       and p["source_row_index"] not in promoted]
            ign_raw = [p["cells"] for p in a["parsed_rows"] if p["row_role"] == ROW_ROLE_IGNORED]
            if do_merge:
                # A single-row continuation fragment is only "undecidable" in
                # isolation. Once it is merged, the parent's resolved header band
                # settles the question, so the row is reclassified to `data` - with
                # the reason recorded. Reclassification requires a resolved parent
                # header of matching width, and never applies to a row that repeats
                # the parent's header.
                parent_hdr = parent["header_keys"]
                parent_hdr_row = (parent["header_rows_raw"][0]
                                  if parent["header_rows_raw"] else None)
                for r in rows:
                    if (r["row_role"] == ROW_ROLE_UNRESOLVED
                            and r["row_role_reason"] == "single_row_table_role_ambiguous"
                            and parent_hdr and len(r["cells"]) == len(parent_hdr)
                            and r["cells"] != parent_hdr_row):
                        r["row_role"] = ROW_ROLE_DATA
                        r["row_role_reason"] = "resolved_by_parent_table_header"
                        frag["accounting"][ROW_ROLE_UNRESOLVED] -= 1
                        frag["accounting"][ROW_ROLE_DATA] += 1
                parent["rows"].extend(rows)
                parent["source_block_ids"].append(t["block_id"])
                parent["fragment_block_ids"].append(t["block_id"])
                parent["raw_html_parts"].append(t["raw_text"])
                parent["header_rows_raw"].extend(hdr_raw)
                parent["ignored_rows_raw"].extend(ign_raw)
                parent["fragments"].append(frag)
                parent["last_fragment_order"] = t["block_order"]
                parent["merge_status"] = "merged"
                continue
            merged.append({
                "table_id": (f"table:{t['caption_number_num']}" if t["caption_number_num"]
                             else f"table:{t['block_id']}"),
                "block_id": t["block_id"],
                "caption_number_num": t["caption_number_num"],
                "header": a["header"],
                "header_keys": a["header_keys"],
                "header_levels": a["header_levels"],
                "header_confidence": a["header_confidence"],
                "header_only": a["header_only"],
                "width": a["width"],
                "caption": t["caption"],
                "caption_number": t["caption_number"],
                "summary": t["summary"],
                "section_id": t["section_id"],
                "line_no": t["line_no"],
                "caption_block_id": t["caption_block_id"],
                "rows": rows,
                "header_rows_raw": hdr_raw,
                "ignored_rows_raw": ign_raw,
                "fragments": [frag],
                "last_fragment_order": t["block_order"],
                "merge_status": ("ambiguous_fragment"
                                 if (blockers and blockers != ["no_open_table"]
                                     and not t["caption_number_num"] and not t["caption"]
                                     and "not_adjacent" not in blockers
                                     and "section_heading_between" not in blockers
                                     and "new_table_caption_between" not in blockers)
                                 else "single_fragment"),
                "source_block_ids": [t["block_id"]],
                "fragment_block_ids": [t["block_id"]],
                "raw_html_parts": [t["raw_text"]],
            })
        return merged

    def _build_definitions(self, sections) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Reconstruct clause-3 definition units and clause-4 abbreviations.

        A clause-3 entry is (number, canonical term, alias/abbreviation(s), definiens,
        notes, source occurrence). The term is the section title (the line after the
        number); a short ALL-CAPS block is an alias; NOTE/EXAMPLE blocks are notes;
        the remaining prose is the definiens. Publication furniture is excluded.

        Pass 2 / D changes the LINKING, not the parsing:
        * ``term_status`` no longer punishes the lowercase ISO convention;
        * ``definiens_status`` declares the OCR residual instead of hiding it;
        * an abbreviation resolves to a definition by EXACT match on a normalised
          key -- and an ambiguous key is FLAGGED, never linked to an arbitrary one;
        * clause-3 aliases become abbreviation nodes too, so an abbreviation
          declared only inside clause 3 (e.g. ``MC``) is still traversable.
        """
        definitions: list[dict[str, Any]] = []
        # normalised key -> [definition node ids]; ambiguity is preserved, not lost
        key_to_defs: dict[str, list[str]] = {}
        # clause-3 declared aliases: abbreviation -> (definition id, source block)
        clause3_aliases: list[tuple[str, str, Optional[str], Optional[int]]] = []

        for sec in sections:
            cid = sec.clause_id or ""
            if not re.fullmatch(r"3\.\d+", cid):
                continue
            term = (sec.title or "").strip()
            abbrs: list[str] = []
            notes: list[str] = []
            definiens_parts: list[str] = []
            anchor: Optional[MdBlock] = None
            alias_follows_prose = False
            for b in sec.blocks:
                if b.label == "paragraph_title":
                    continue
                if b.discourse_role == "boilerplate":
                    continue                       # B: furniture is never definiens
                txt = b.text.strip()
                if not txt or txt == term:
                    if anchor is None and txt:
                        anchor = b
                    continue
                if anchor is None:
                    anchor = b
                if NOTE_EXAMPLE_RE.match(txt) or b.discourse_role in {"note", "example"}:
                    notes.append(txt)
                elif looks_like_alias_token(txt):
                    if definiens_parts:
                        # an alias AFTER definiens prose: the entry boundary is wrong
                        alias_follows_prose = True
                    abbrs.append(txt)
                else:
                    definiens_parts.append(txt)
            definiens = " ".join(definiens_parts).strip() or None
            term_status = classify_term_status(term)
            definiens_status = classify_definiens_status(
                definiens, alias_follows_prose=alias_follows_prose)
            entry_boundary = classify_entry_boundary(term, definiens_parts,
                                                    alias_follows_prose)
            node_id = f"definition:{cid}"
            definitions.append({
                "node_type": "definition",
                "node_id": node_id,
                "clause_id": cid,
                "section_id": sec.section_id,
                "term": term or None,
                "term_status": term_status,
                "term_normalised": normalise_definition_key(term) if term else None,
                "abbreviations": abbrs,
                "aliases": abbrs,
                "abbreviation_ids": [f"abbreviation:{a}" for a in abbrs],
                "definiens": definiens,
                "definiens_status": definiens_status,
                "entry_boundary_status": entry_boundary,
                "definition_status": _definition_status(term_status, definiens_status,
                                                       entry_boundary),
                "notes": notes,
                "term_scope_conflict": False,
                "term_scope_conflict_with": [],
                "source_occurrence": {
                    "block_id": anchor.node_id if anchor is not None else None,
                    "section_id": sec.section_id,
                    "line_no": anchor.line_no if anchor is not None else (
                        sec.blocks[0].line_no if sec.blocks else None),
                },
                "source_line_no": sec.blocks[0].line_no if sec.blocks else None,
            })
            if term and term_status != "missing":
                key_to_defs.setdefault(normalise_definition_key(term), []).append(node_id)
            for a in abbrs:
                key_to_defs.setdefault(normalise_definition_key(a), []).append(node_id)
                clause3_aliases.append(
                    (a, node_id, sec.section_id,
                     anchor.line_no if anchor is not None else None))

        # ---- scoped duplicate terms: recorded on BOTH entries, never resolved silently
        by_key: dict[str, list[dict[str, Any]]] = {}
        for d in definitions:
            if d["term_normalised"]:
                by_key.setdefault(d["term_normalised"], []).append(d)
        for group in by_key.values():
            if len(group) > 1:
                ids = sorted(d["node_id"] for d in group)
                for d in group:
                    d["term_scope_conflict"] = True
                    d["term_scope_conflict_with"] = [i for i in ids if i != d["node_id"]]

        abbreviations = self._build_abbreviations(sections, key_to_defs, clause3_aliases)
        # publish the resolved alias ids back onto the definitions
        by_def: dict[str, list[str]] = {}
        for a in abbreviations:
            if a["defines_definition_id"]:
                by_def.setdefault(a["defines_definition_id"], []).append(a["node_id"])
        for d in definitions:
            linked = sorted(set(d["abbreviation_ids"]) | set(by_def.get(d["node_id"], [])))
            d["abbreviation_ids"] = [i for i in linked
                                     if i in {a["node_id"] for a in abbreviations}]
        return definitions, abbreviations

    # ------------------------------------------------------------------
    def _build_abbreviations(self, sections, key_to_defs, clause3_aliases
                             ) -> list[dict[str, Any]]:
        """Clause-4 abbreviations from BOTH source shapes (plain lines and the
        lookup ``<table>``), plus the clause-3 declared aliases, reconciled into one
        node per abbreviation with explicit link status."""
        records: dict[str, dict[str, Any]] = {}

        def _put(abbr: str, expansion: Optional[str], shape: str,
                 section_id: Optional[str], line_no: Optional[int]) -> None:
            node_id = f"abbreviation:{abbr}"
            rec = records.get(node_id)
            if rec is None:
                records[node_id] = {
                    "node_type": "abbreviation", "node_id": node_id,
                    "abbreviation": abbr, "expansion": expansion,
                    "expansion_normalised": (normalise_definition_key(expansion)
                                             if expansion else None),
                    "source_shape": shape, "section_id": section_id,
                    "source_line_no": line_no, "declared_in": [shape],
                }
                return
            if shape not in rec["declared_in"]:
                rec["declared_in"].append(shape)
            if rec["expansion"] is None and expansion:
                rec["expansion"] = expansion
                rec["expansion_normalised"] = normalise_definition_key(expansion)
            elif expansion and normalise_definition_key(expansion) != rec["expansion_normalised"]:
                rec["expansion_conflict"] = sorted(
                    {rec["expansion"], expansion})          # recorded, never merged

        abbr_sec = next((s for s in sections if (s.clause_id or "") == "4"), None)
        if abbr_sec is not None:
            for b in abbr_sec.blocks:
                if b.label == "paragraph_title" or b.discourse_role == "boilerplate":
                    continue
                if b.label == "table":
                    # An abbreviation lookup table has NO header band -- every row is
                    # an (abbreviation, expansion) pair. The raw <tr> rows are read
                    # directly so the header-inference layer cannot consume row 0.
                    rows, _flags = _expand_html_rows(
                        _parse_html_rows(b.raw_text or b.text))
                    for cells in rows:
                        if len(cells) < 2:
                            continue
                        parsed = parse_abbreviation_pair(str(cells[0]), str(cells[1]))
                        if parsed:
                            _put(parsed[0], parsed[1], "clause4_table",
                                 abbr_sec.section_id, b.line_no)
                    continue
                for line in b.raw_text.splitlines():
                    parsed = parse_abbreviation_line(strip_hashes(line).strip())
                    if parsed:
                        _put(parsed[0], parsed[1], "clause4_line",
                             abbr_sec.section_id, b.line_no)
        for abbr, def_id, section_id, line_no in clause3_aliases:
            _put(abbr, None, "clause3_alias", section_id, line_no)
            records[f"abbreviation:{abbr}"].setdefault("clause3_definition_ids", [])
            ids = records[f"abbreviation:{abbr}"]["clause3_definition_ids"]
            if def_id not in ids:
                ids.append(def_id)

        # ---- deterministic linking with explicit ambiguity -------------------
        out: list[dict[str, Any]] = []
        for node_id in sorted(records):
            rec = records[node_id]
            candidates = list(rec.get("clause3_definition_ids") or [])
            if not candidates and rec["expansion_normalised"]:
                candidates = list(key_to_defs.get(rec["expansion_normalised"], []))
            if not candidates:
                candidates = list(key_to_defs.get(
                    normalise_definition_key(rec["abbreviation"]), []))
            candidates = sorted(dict.fromkeys(candidates))
            if len(candidates) == 1:
                rec["defines_definition_id"] = candidates[0]
                rec["link_status"] = "resolved"
            elif len(candidates) > 1:
                rec["defines_definition_id"] = None
                rec["link_status"] = "ambiguous"
            else:
                rec["defines_definition_id"] = None
                rec["link_status"] = "no_matching_definition"
            rec["candidate_definition_ids"] = candidates
            rec.setdefault("clause3_definition_ids", [])
            out.append(rec)
        return out

    # ------------------------------------------------------------------
    # Table validation gates (P1-PASS1-003 A-E). Gate independence: the row
    # census and the table-identity inventory are recomputed from the RAW HTML
    # and the RAW markdown with their own simple regexes, NOT from the parser
    # structures whose failure they exist to detect.
    # ------------------------------------------------------------------
    SOURCE_TR_RE = re.compile(r"<tr\b", re.IGNORECASE)
    SOURCE_TABLE_CAPTION_LINE_RE = re.compile(
        r"^\s*#*\s*(?:<div[^>]*>\s*)?Table\s+([A-Z]?\d+(?:\.\d+)*)\s*[—–:-]", re.IGNORECASE)
    SOURCE_TABLE_CAPTION_ATTR_RE = re.compile(
        r'<table\b[^>]*\bcaption="Table\s+([A-Z]?\d+(?:\.\d+)*)\s*[—–:-]', re.IGNORECASE)

    @classmethod
    def _source_table_identities(cls, md_text: str) -> list[str]:
        """Independent inventory of EXPLICIT table identities in the source markdown.
        Only identities whose caption is actually followed by a ``<table`` are counted,
        so a stray textual mention is not treated as a missing table."""
        lines = (md_text or "").splitlines()
        found: list[str] = []
        seen: set[str] = set()

        def _add(num: str) -> None:
            if num not in seen:
                seen.add(num)
                found.append(num)

        for i, line in enumerate(lines):
            for m in cls.SOURCE_TABLE_CAPTION_ATTR_RE.finditer(line):
                _add(m.group(1))
            m = cls.SOURCE_TABLE_CAPTION_LINE_RE.match(line.strip())
            if m and any("<table" in lines[j].lower()
                         for j in range(i + 1, min(len(lines), i + 9))):
                _add(m.group(1))
        return found


    def _build_source_units(self, blocks, published_blocks, source_units_w, emit_node,
                            edge, artifact_catalog, reference_index, section_lookup,
                            clause_path_by_section, figure_numbers, table_numbers,
                            page_id, normative_units, definitions) -> dict[str, Any]:
        """Package D — the canonical SOURCE-UNIT layer.

        This replaced ``_build_text_units``, a character-budget chunker whose units
        overlapped `normative_units.jsonl` (a unit starting at a requirement definition
        contained that requirement's body blocks, which the normative unit also owns in
        full) and whose boundaries were arithmetic rather than discourse.

        What a source unit is now: **one discourse role, whole runs, no overlap with any
        typed record.** A block whose text already has a complete typed carrier is not
        published here a second time; its carrier is recorded so the coverage gate has
        something real to check. See `phase_1/source_units.py` for the partition and for
        why the identity is a content digest instead of a counter.
        """
        req_block_ids = [b for n in normative_units
                         for b in (n.get("segment_block_ids") or [])]
        # BOTH definitions and abbreviations: a clause-4 abbreviation entry has exactly
        # the term/definiens block shape that the merge rule must refuse, and passing only
        # `definitions` reclassified 2 clause-4 units as ordinary prose and let the OCR
        # repair accept 4 extra pairs -- 20 instead of the 16 the calibration read by hand.
        def_section_ids = [d.get("section_id") for d in definitions
                           if d.get("section_id")]
        roles = SU.classify_roles(published_blocks,
                                  requirement_block_ids=req_block_ids,
                                  definition_section_ids=def_section_ids)
        built = SU.build_source_units(published_blocks, roles=roles)

        clause_occurrences: list[dict[str, Any]] = []
        published_units: list[dict[str, Any]] = []
        prev_by_section: dict[Optional[str], Optional[str]] = {}
        max_chars = 0
        for unit in built["units"]:
            uid = unit["source_unit_id"]
            text = unit["text"]
            sec_id = unit["section_id"]
            reqs = sorted(set(extract_requirement_refs(text)))
            fig_refs = extract_figure_refs(text)
            tbl_refs = extract_table_refs(text)
            annex_refs = extract_annex_refs(text)
            clause_occ = self._resolve_clause_occurrences(
                extract_clause_reference_occurrences(text), src=uid,
                source_clause=(section_lookup[sec_id].clause_id
                               if sec_id in section_lookup else None),
                section_lookup=section_lookup)
            clause_occurrences.extend(clause_occ)
            clause_refs = [o["target_clause"] for o in clause_occ
                           if o["status"] == "accepted"]
            sec_rec = section_lookup.get(sec_id) if sec_id else None
            max_chars = max(max_chars, unit["char_len"])
            payload = {
                **unit,
                "page_indices": [self.PAGE_INDEX],
                "physical_page": None,
                "start_page_index": self.PAGE_INDEX,
                "end_page_index": self.PAGE_INDEX,
                "section_title": (sec_rec.title if sec_rec else None),
                "clause_path": clause_path_by_section.get(sec_id or "", None),
                "raw_text": text,
                "clean_text": text,
                "normalized_text": text.lower(),
                # A canonical source unit NEVER owns a requirement definition: a
                # requirement body is a typed record and is excluded from this layer by
                # construction. The field stays, and stays empty, because a consumer that
                # reads it must see "this layer owns none" rather than a missing key.
                "defines_requirements": [],
                "requirement_refs": reqs,
                "requirement_ids_mentioned": reqs,
                "figure_refs": fig_refs,
                "table_refs": tbl_refs,
                "clause_refs": clause_refs,
                "annex_refs": annex_refs,
            }
            source_units_w.write(payload, unique_key="source_unit_id")
            published_units.append(payload)
            emit_node({"node_type": "source_unit", "node_id": uid, **payload})
            artifact_catalog["source_unit"].append(uid)
            for bid in unit["block_ids"]:
                edge(uid, "has_block", bid)
            if sec_id:
                edge(sec_id, "contains_source_unit", uid)
            # `next_source_unit` chains WITHIN a section and per role, because the old
            # global chain crossed section boundaries and made "the next unit" mean two
            # different things depending on where you entered the chain.
            key = (sec_id, unit["discourse_role"])
            prev = prev_by_section.get(key)
            if prev:
                edge(prev, "next_source_unit", uid)
            prev_by_section[key] = uid
            self._emit_nonreq_refs(uid, fig_refs, tbl_refs, clause_occ, annex_refs,
                                   section_lookup, figure_numbers, table_numbers, edge,
                                   reference_index, src_text=text)

        role_counts: dict[str, int] = {}
        for u in published_units:
            role_counts[u["discourse_role"]] = role_counts.get(u["discourse_role"], 0) + 1
        carrier_counts: dict[str, int] = {}
        for d in built["dispositions"].values():
            if d["disposition"] == "external_carrier":
                carrier_counts[d["carrier"]] = carrier_counts.get(d["carrier"], 0) + 1
        return {
            "count": len(published_units), "max_chars": max_chars,
            "oversize_units": sum(1 for u in published_units
                                  if u["char_len"] > MAX_UNIT_CHARS),
            "clause_occurrences": clause_occurrences,
            "published_units": published_units,
            "runs": built["runs"],
            "roles": roles,
            "dispositions": built["dispositions"],
            "merges": built["merges"],
            "merge_decisions": built["merge_decisions"],
            "role_counts": dict(sorted(role_counts.items())),
            "external_carrier_counts": dict(sorted(carrier_counts.items())),
            "split_units": sum(1 for u in published_units if u["part_count"] > 1),
            "layer_version": SU.SOURCE_UNIT_LAYER_VERSION,
            "structural_split_chars": SU.STRUCTURAL_SPLIT_CHARS,
            "skipped_boilerplate_blocks": carrier_counts.get(
                "none_publication_furniture", 0),
        }


    # ------------------------------------------------------------------
    # Pass 3 output-contract gates.
    #
    # Rule: a gate never validates itself using the metadata it exists to check.
    # Every digest here is recomputed by reading the file back off the staging disk,
    # the build identity is recomputed from its declared inputs, and the source
    # digest is recomputed from the actual input file. The manifest is the claim;
    # these gates are the evidence.
    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # Pass 2 semantic-correctness gates. Each one is computed from the PUBLISHED
    # records (blocks / units / occurrences), not from the intermediate structures
    # whose failure it exists to detect.
    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    # Package D (2026-07-31) -- the canonical source-unit layer.
    # Every gate here reads the PUBLISHED units, not the intermediate structures,
    # so none of them can be satisfied by the code path whose failure it detects.
    # ------------------------------------------------------------------


    @staticmethod
    def _read_jsonl(path: Path) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        if not path.exists():
            return rows
        with path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
        return rows
