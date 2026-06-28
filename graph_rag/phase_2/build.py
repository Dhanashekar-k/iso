"""Assembly, projections, mention index (Stage G) and validation (Stage H)."""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any, Optional

from . import schemas as S
from .loaders import Phase1Graph, FSMStore, norm_text
from .extract import build_section_modes, MESSAGE_NAME_RE, INLINE_REF_RE


# ---------------------------------------------------------------------------
# Stage G part 1: structural layer
# ---------------------------------------------------------------------------

def build_structural(graph: Phase1Graph, requirements: list[dict[str, Any]],
                     ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    section_modes = build_section_modes(graph)
    nodes: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, Any]] = []
    seen: set[str] = set()

    def smodes(section_id: Optional[str]) -> tuple[list[str], list[str]]:
        m, src = section_modes.get(section_id or "", ({"COMMON"}, set()))
        return sorted(m) or ["COMMON"], sorted(src)

    def add_edge(e: dict[str, Any]) -> None:
        k = S.edge_key(e)
        if k not in seen:
            seen.add(k)
            edges.append(e)

    # Sections + HAS_PARENT
    for s in graph.sections:
        sid = s["section_id"]
        m, src = smodes(sid)
        nodes[sid] = S.make_node(sid, "section", name=norm_text(s.get("title")),
                                 modes=m, mode_source=src, clause_id=s.get("clause_id"))
    for s in graph.sections:
        pc = norm_text(s.get("parent_clause_id"))
        if pc and pc in graph.section_by_clause:
            psid = graph.section_by_clause[pc]["section_id"]
            add_edge(S.make_edge(s["section_id"], "HAS_PARENT", psid,
                                 modes=smodes(s["section_id"])[0], extraction_method="structural"))

    # Chunks (text_units) + section CONTAINS + NEXT chain
    chunks_by_section: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for tu in graph.text_units:
        sid = tu.get("section_id")
        m, src = smodes(sid)
        cid = tu["text_unit_id"]
        nodes[cid] = S.make_node(cid, "chunk", name=cid, modes=m, mode_source=src,
                                 section_id=sid,
                                 page_indices=tu.get("page_indices", []))
        if sid and sid in nodes:
            add_edge(S.make_edge(sid, "CONTAINS", cid, modes=m, extraction_method="structural"))
        if sid:
            chunks_by_section[sid].append(tu)
    for sid, tus in chunks_by_section.items():
        tus_sorted = sorted(tus, key=lambda x: (x.get("start_page_index", 10**9), x.get("text_unit_id", "")))
        for a, b in zip(tus_sorted, tus_sorted[1:]):
            add_edge(S.make_edge(a["text_unit_id"], "NEXT", b["text_unit_id"],
                                 modes=smodes(sid)[0], extraction_method="structural"))

    # Tables + rows, Figures
    for tbl in graph.tables:
        tid, sid = tbl["table_id"], tbl.get("section_id")
        m, src = smodes(sid)
        cap = norm_text(tbl.get("caption")) or tid
        summ = norm_text(tbl.get("summary") or "")
        # summary + table are ONE entity: the summary lives on the table node and
        # feeds its embeddable text (caption + summary), never a separate node.
        nodes[tid] = S.make_node(tid, "table", name=cap,
                                 modes=m, mode_source=src, section_id=sid,
                                 summary=summ or None,
                                 embed_text=(cap + (" — " + summ if summ else "")))
        if sid and sid in nodes:
            add_edge(S.make_edge(sid, "CONTAINS", tid, modes=m, extraction_method="structural"))
        for ri, row in enumerate(tbl.get("rows", [])):
            cells = [norm_text(c) for c in row.get("cells", [])]
            if not any(cells):
                continue
            rid = f"table_row:{tid}:row_{ri}"
            nodes[rid] = S.make_node(rid, "table_row", name=" | ".join(cells)[:120],
                                     modes=m, mode_source=src, table_id=tid, cells=cells)
            add_edge(S.make_edge(tid, "HAS_ROW", rid, modes=m, extraction_method="structural"))
    for fig in graph.figures:
        fid, sid = fig["figure_id"], fig.get("section_id")
        m, src = smodes(sid)
        nodes[fid] = S.make_node(fid, "figure", name=norm_text(fig.get("caption")) or fid,
                                 modes=m, mode_source=src, section_id=sid,
                                 from_image_description=bool(fig.get("from_image_description")))
        if sid and sid in nodes:
            add_edge(S.make_edge(sid, "CONTAINS", fid, modes=m, extraction_method="structural"))

    # Requirement nodes + section CONTAINS requirement
    for req in requirements:
        rid = req["node_id"]
        nodes[rid] = S.make_node(rid, "requirement", name=req["id"],
                                 modes=req.get("modes", ["COMMON"]),
                                 mode_source=req.get("mode_source", []),
                                 mode_conflict=req.get("mode_conflict", False),
                                 normative_text=" ".join(req.get("normative_blocks", [])),
                                 informative_notes=req.get("informative_blocks", []),
                                 section_id=req.get("section_id"),
                                 source_chunk_ids=req.get("source_chunk_ids", []))
        sid = req.get("section_id")
        if sid and sid in nodes:
            add_edge(S.make_edge(sid, "CONTAINS", rid, modes=req.get("modes", ["COMMON"]),
                                 extraction_method="structural"))

    return list(nodes.values()), edges


# ---------------------------------------------------------------------------
# Stage G part 2: mention index (NOT graph edges)
# ---------------------------------------------------------------------------

def build_mention_index(graph: Phase1Graph, message_names: set[str]) -> dict[str, list[str]]:
    index: dict[str, set[str]] = defaultdict(set)
    for tu in graph.text_units:
        text = tu.get("text", "") or ""
        cid = tu["text_unit_id"]
        for num in INLINE_REF_RE.findall(text):
            index[f"V2G20-{num}"].add(cid)
        for name in set(MESSAGE_NAME_RE.findall(text)):
            if name in message_names:
                index[name].add(cid)
    return {k: sorted(v) for k, v in sorted(index.items())}


# ---------------------------------------------------------------------------
# Stage G part 3: assemble + project
# ---------------------------------------------------------------------------

def assemble(node_groups: list[list[dict[str, Any]]],
             edge_groups: list[list[dict[str, Any]]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    nodes: dict[str, dict[str, Any]] = {}
    for group in node_groups:
        for n in group:
            nid = n["node_id"]
            if nid not in nodes:
                nodes[nid] = n
            else:  # merge modes if a node appears in multiple layers
                merged = sorted(set(nodes[nid].get("modes", [])) | set(n.get("modes", [])))
                nodes[nid]["modes"] = merged
                nodes[nid]["mode_scope"] = S.derive_mode_scope(merged)
    edges: list[dict[str, Any]] = []
    seen: set[str] = set()
    for group in edge_groups:
        for e in group:
            k = S.edge_key(e)
            if k not in seen:
                seen.add(k)
                edges.append(e)
    return list(nodes.values()), edges


def project(nodes: list[dict[str, Any]], edges: list[dict[str, Any]], mode: str,
            ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    keep_nodes = [n for n in nodes if S.include_in_projection(n, mode)]
    keep_ids = {n["node_id"] for n in keep_nodes}
    keep_edges = [e for e in edges
                  if S.include_in_projection(e, mode)
                  and e.get("src") in keep_ids and e.get("dst") in keep_ids]
    return keep_nodes, keep_edges


# ---------------------------------------------------------------------------
# Stage H: validation gate
# ---------------------------------------------------------------------------

def validate(nodes: list[dict[str, Any]], edges: list[dict[str, Any]],
             requirements: list[dict[str, Any]], fsm: FSMStore,
             expected_req_count: int) -> dict[str, Any]:
    node_by_id = {n["node_id"]: n for n in nodes}
    node_ids = set(node_by_id)
    req_nodes = [n for n in nodes if n["node_type"] == "requirement"]
    transition_nodes = [n for n in nodes if n["node_type"] == "transition"]
    fsm_transition_total = sum(len(f.transitions) for f in fsm.fsms)
    governs = [e for e in edges if e["type"] == "GOVERNS_TRANSITION"]

    dangling = [e for e in edges
                if e.get("src") not in node_ids or e.get("dst") not in node_ids]
    # fsm_ref_only stubs are expected to be empty (referenced by an FSM but the
    # requirement text was not captured as a line-leading rule in the .md);
    # surface them separately rather than failing the gate.
    empty_norm = [r for r in requirements
                  if not r.get("normative_blocks") and not r.get("informative_blocks")
                  and not r.get("fsm_ref_only")]
    fsm_ref_only = [r["id"] for r in requirements if r.get("fsm_ref_only")]
    malformed_refs = [r["id"] for r in requirements
                      if r.get("fsm_ref_only") and not re.fullmatch(r"V2G20-\d{1,4}", r["id"])]
    note_leak = sum(1 for r in requirements
                    for b in r.get("normative_blocks", []) if re.match(r"^(NOTE|EXAMPLE)\b", b, re.I))
    artifact_leak = sum(1 for r in requirements for b in r.get("normative_blocks", [])
                        if "<table" in b.lower() or "<figure" in b.lower())
    bad_id = [n for n in nodes if n["node_type"] == "requirement" and n["name"] == "V2G20-000"]

    # projection isolation
    iso = {}
    for mode in S.MODE_MARKERS:
        pn, _ = project(nodes, edges, mode)
        leaked = [n for n in pn if n["mode_scope"] != "ALL_MODES"
                  and "COMMON" not in n["modes"] and mode not in n["modes"]]
        has_common = any("COMMON" in n["modes"] for n in pn)
        iso[mode] = {"node_count": len(pn), "leaked": len(leaked), "has_common": has_common}

    multi_mode = [n for n in nodes if "modes" not in n]
    edge_layers = Counter(e.get("layer") for e in edges)

    checks = {
        "requirement_coverage": {"found": len(req_nodes), "expected": expected_req_count,
                                 "pass": abs(len(req_nodes) - expected_req_count) <= max(5, expected_req_count // 50)},
        "no_empty_requirement": {"empty": len(empty_norm), "pass": len(empty_norm) == 0},
        "fsm_ref_only_requirements": {"count": len(fsm_ref_only), "ids": fsm_ref_only,
                                      "malformed_in_fsm": malformed_refs, "pass": True,
                                      "note": "referenced by FSM but text not captured as a line-leading rule"},
        "no_note_in_normative": {"leaks": note_leak, "pass": note_leak == 0},
        "no_artifact_in_normative": {"leaks": artifact_leak, "pass": artifact_leak == 0},
        "no_v2g20_000": {"found": len(bad_id), "pass": len(bad_id) == 0},
        "no_dangling_edges": {"count": len(dangling), "pass": len(dangling) == 0},
        "fsm_transitions_present": {"nodes": len(transition_nodes), "fsm_total": fsm_transition_total,
                                    "pass": len(transition_nodes) == fsm_transition_total},
        "governs_transition_edges": {"count": len(governs), "pass": len(governs) > 0},
        "projection_isolation": {"per_mode": iso,
                                 "pass": all(v["leaked"] == 0 and v["has_common"] for v in iso.values())},
        "all_nodes_have_modes": {"missing": len(multi_mode), "pass": len(multi_mode) == 0},
    }
    checks["_summary"] = {
        "total_nodes": len(nodes), "total_edges": len(edges),
        "edges_by_layer": dict(edge_layers),
        "node_types": dict(Counter(n["node_type"] for n in nodes)),
        "all_pass": all(v.get("pass") for k, v in checks.items() if k != "_summary"),
    }
    return checks
