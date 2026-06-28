"""Enrichment (Stages D and F).

D  reify FSM transitions into nodes/edges (deterministic backbone, the order layer)
F  dependency edges:
     - deterministic REFERENCES edges from inline [V2G20-..] refs (always)
     - bounded LLM dependency classification (optional, when a client is given)
   The LLM never invents nodes/modes/confidence; acceptance is rule-based.
"""
from __future__ import annotations

import json
from collections import defaultdict
from typing import Any, Optional

from . import schemas as S
from .loaders import FSMStore, norm_text
from .extract import MESSAGE_NAME_RE, TIMER_RE


# ---------------------------------------------------------------------------
# Stage D: FSM -> reified transition graph
# ---------------------------------------------------------------------------

def build_fsm_graph(fsm: FSMStore) -> dict[str, list[dict[str, Any]]]:
    state_nodes: dict[str, dict[str, Any]] = {}
    transition_nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add_edge(e: dict[str, Any]) -> None:
        k = S.edge_key(e)
        if k not in seen:
            seen.add(k)
            edges.append(e)

    def state_node(mode: str, label: str) -> str:
        nid = S.state_id(mode, label)
        state_nodes.setdefault(nid, S.make_node(
            nid, "state", source_name=label, name=label,
            modes=[mode], mode_source=["fsm_membership"]))
        return nid

    for f in fsm.fsms:
        for order, tr in enumerate(f.transitions):
            frm = state_node(tr.mode, tr.from_label)
            to = state_node(tr.mode, tr.to_label)
            tnid = S.transition_node_id(tr.mode, tr.from_label, tr.to_label, tr.tid)
            transition_nodes.append(S.make_node(
                tnid, "transition", name=f"{tr.from_label}->{tr.to_label}",
                modes=[tr.mode], mode_source=["fsm_membership"],
                fsm_id=f.fsm_id, order_index=order,
                from_state=tr.from_label, to_state=tr.to_label,
                evcc_refs=tr.evcc_refs, secc_refs=tr.secc_refs,
                is_self_loop=tr.is_self_loop))
            add_edge(S.make_edge(frm, "OUT_TRANSITION", tnid, modes=[tr.mode],
                                 extraction_method="fsm"))
            add_edge(S.make_edge(tnid, "TO_STATE", to, modes=[tr.mode],
                                 extraction_method="fsm"))
            # messages exchanged that drive the transition into `to`
            req = S.message_id(f"{tr.to_label}Req")
            res = S.message_id(f"{tr.to_label}Res")
            add_edge(S.make_edge(tnid, "HAS_MESSAGE", req, modes=[tr.mode], extraction_method="fsm"))
            add_edge(S.make_edge(tnid, "HAS_RESPONSE", res, modes=[tr.mode], extraction_method="fsm"))
            # requirements that govern this transition (deterministic, from refs)
            for rid in tr.evcc_refs + tr.secc_refs:
                add_edge(S.make_edge(S.req_id(rid.replace("V2G20-", "")), "GOVERNS_TRANSITION",
                                     tnid, modes=[tr.mode], extraction_method="fsm",
                                     actor="EVCC" if rid in tr.evcc_refs else "SECC"))

    return {
        "state_nodes": list(state_nodes.values()),
        "transition_nodes": transition_nodes,
        "fsm_edges": edges,
    }


# ---------------------------------------------------------------------------
# Stage F: dependency edges
# ---------------------------------------------------------------------------

def deterministic_reference_edges(requirements: list[dict[str, Any]],
                                  node_ids: set[str]) -> list[dict[str, Any]]:
    edges: list[dict[str, Any]] = []
    seen: set[str] = set()

    def emit(src: str, dst: str, modes: list[str]) -> None:
        if dst not in node_ids:
            return  # don't create dangling refs
        e = S.make_edge(src, "REFERENCES", dst, modes=modes,
                        extraction_method="deterministic",
                        support="EXPLICIT", validation_status="ACCEPTED")
        k = S.edge_key(e)
        if k not in seen:
            seen.add(k)
            edges.append(e)

    for req in requirements:
        src = req["node_id"]
        modes = req.get("modes", ["COMMON"])
        for ref in req.get("inline_refs", []):
            emit(src, S.req_id(ref), modes)
        # requirement -> table / figure references (the body names "Table N"/"Figure N"
        # but the artifact is now a separate node, not absorbed text).
        for tref in req.get("table_refs", []):
            emit(src, f"table:{tref}", modes)
        for fref in req.get("figure_refs", []):
            emit(src, f"figure:{fref}", modes)
    return edges


def build_candidates(req: dict[str, Any], requirements_by_section: dict[str, list[str]],
                     node_ids: set[str], message_names: dict[str, str],
                     timer_names: dict[str, str], cap: int = 25) -> list[dict[str, Any]]:
    cands: list[dict[str, Any]] = []
    added: set[str] = set()

    def add(nid: str, name: str = "") -> None:
        if nid in node_ids and nid != req["node_id"] and nid not in added:
            added.add(nid)
            cands.append({"id": nid, "name": name})

    for ref in req.get("inline_refs", []):
        add(S.req_id(ref))
    for sib in requirements_by_section.get(req.get("section_id") or "", []):
        add(sib)
        if len(cands) >= cap:
            break
    text = req.get("full_body", "")
    for name in MESSAGE_NAME_RE.findall(text):
        if name in message_names:
            add(message_names[name], name)
    for tm in TIMER_RE.findall(text):
        if tm in timer_names:
            add(timer_names[tm], tm)
    return cands[:cap]


def validate_edge(edge: dict[str, Any], node_ids: set[str], source_text: str,
                  node_modes: dict[str, list[str]]) -> dict[str, Any]:
    checks = {
        "quote_is_substring": bool(edge.get("evidence_quote"))
        and norm_text(edge["evidence_quote"]).lower() in norm_text(source_text).lower(),
        "src_exists": edge.get("src") in node_ids,
        "dst_exists": edge.get("dst") in node_ids,
        "edge_type_allowed": edge.get("type") in S.LLM_EDGE_TYPES,
    }
    src_modes = set(node_modes.get(edge.get("src", ""), ["COMMON"]))
    dst_modes = set(node_modes.get(edge.get("dst", ""), ["COMMON"]))
    compatible = ("COMMON" in src_modes or "COMMON" in dst_modes or bool(src_modes & dst_modes))
    checks["mode_compatible"] = compatible
    support = str(edge.get("support", "")).upper()
    if all(checks.values()) and support in {"EXPLICIT", "IMPLICIT"}:
        status = "ACCEPTED"
    elif checks["src_exists"] and checks["dst_exists"] and checks["edge_type_allowed"]:
        status = "QUARANTINED"  # weak support or failed grounding -> quarantine, don't drop
    else:
        status = "REJECTED"
    # mode assigned by pipeline, not LLM
    assigned = sorted((src_modes & dst_modes) or (src_modes | dst_modes))
    return {"validation_status": status, "validator_checks": checks, "assigned_modes": assigned}


def _classify_requirement(req: dict[str, Any], by_section: dict[str, list[str]],
                          node_ids: set[str], node_modes: dict[str, list[str]],
                          message_names: dict[str, str], timer_names: dict[str, str],
                          client: Any, prompt: str, *, verbose: bool = False,
                          ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Classify dependency edges for ONE requirement. Pure: touches only
    read-only shared structures, so it is safe to run concurrently across
    requirements. Returns (accepted, quarantined) for this requirement."""
    accepted: list[dict[str, Any]] = []
    quarantined: list[dict[str, Any]] = []
    if not req.get("normative_blocks"):
        return accepted, quarantined
    cands = build_candidates(req, by_section, node_ids, message_names, timer_names)
    if not cands:
        return accepted, quarantined
    payload = {
        "requirement": {"id": req["id"], "normative_text": " ".join(req["normative_blocks"]),
                        "section_id": req.get("section_id"),
                        "source_chunk": (req.get("source_chunk_ids") or [None])[0]},
        "candidates": cands,
        "allowed_types": sorted(S.LLM_EDGE_TYPES) + ["NO_EDGE"],
    }
    try:
        out = client.chat_json(prompt, json.dumps(payload, ensure_ascii=False))
    except Exception as exc:  # noqa: BLE001
        if verbose:
            print(f"[F] LLM error on {req['id']}: {exc}", flush=True)
        return accepted, quarantined
    for raw in (out.get("edges") or []):
        if not isinstance(raw, dict) or raw.get("type") in (None, "NO_EDGE"):
            continue
        # src is ALWAYS this requirement's node_id. We never trust the LLM's
        # "src": the prompt feeds it the bare requirement id (req["id"],
        # e.g. "V2G20-2320"), which lacks the "requirement:" prefix that node_ids
        # use, so trusting it made every edge fail src_exists -> all quarantined.
        edge = S.make_edge(
            req["node_id"], str(raw.get("type", "")), raw.get("dst", ""),
            extraction_method="llm",
            evidence_quote=norm_text(raw.get("evidence_quote", "")),
            source_chunk=raw.get("source_chunk") or (req.get("source_chunk_ids") or [None])[0],
            support=str(raw.get("support", "WEAK")).upper(),
            llm_confidence=raw.get("confidence"))  # debug only, never acceptance
        v = validate_edge(edge, node_ids, " ".join(req["normative_blocks"]), node_modes)
        edge["validation_status"] = v["validation_status"]
        edge["validator_checks"] = v["validator_checks"]
        edge["modes"] = v["assigned_modes"]
        edge["mode_scope"] = S.derive_mode_scope(v["assigned_modes"])
        (accepted if v["validation_status"] == "ACCEPTED" else quarantined).append(edge)
    return accepted, quarantined


def llm_dependency_edges(requirements: list[dict[str, Any]], node_ids: set[str],
                         node_modes: dict[str, list[str]], message_names: dict[str, str],
                         timer_names: dict[str, str], client: Any, prompt: str,
                         *, verbose: bool = False, max_workers: int = 1,
                         ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Classify dependency edges for all requirements.

    Requirements are independent, so when max_workers > 1 they are dispatched
    concurrently via a thread pool (each call is blocking network I/O, so threads
    keep many requests in flight for the server to batch). Results are collected
    in submission order, so the output is identical to the sequential path
    regardless of completion order (assembly dedups on edge_key anyway).
    """
    by_section: dict[str, list[str]] = defaultdict(list)
    for r in requirements:
        if r.get("section_id"):
            by_section[r["section_id"]].append(r["node_id"])

    accepted: list[dict[str, Any]] = []
    quarantined: list[dict[str, Any]] = []

    def work(req: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        return _classify_requirement(req, by_section, node_ids, node_modes,
                                     message_names, timer_names, client, prompt,
                                     verbose=verbose)

    if max_workers and max_workers > 1:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            # map preserves input order -> deterministic, order-stable output
            for acc, quar in pool.map(work, requirements):
                accepted.extend(acc)
                quarantined.extend(quar)
    else:
        for req in requirements:
            acc, quar = work(req)
            accepted.extend(acc)
            quarantined.extend(quar)
    return accepted, quarantined
