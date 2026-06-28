"""Schemas, validation, and cleanup for Goal 2 Phase 2 outputs."""
from __future__ import annotations

import hashlib
import re
from typing import Any, Dict, Iterable, List, Tuple

TAXONOMY = {
    "state",
    "message",
    "message_pair",
    "transition",
    "guard_condition",
    "timer",
    "response_code",
    "field_variable",
    "field_constraint",
    "security_requirement",
    "error_handling_rule",
    "safety_property_candidate",
    "liveness_property_candidate",
    "unsupported_or_irrelevant",
}

GENERIC_NAMES = {
    "message",
    "request",
    "response",
    "state",
    "timer",
    "timeout",
    "field",
    "variable",
    "condition",
    "code",
    "unknown",
    "n/a",
    "none",
    "null",
}

REQ_RE = re.compile(r"\bV2G20-\d{3,4}\b")


def stable_id(prefix: str, *parts: str) -> str:
    raw = "|".join(str(p) for p in parts if p is not None)
    digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]
    return f"{prefix}:{digest}"


def extract_requirement_ids(text: str) -> List[str]:
    return sorted(set(REQ_RE.findall(text or "")))


def normalize_list(value: Any) -> List[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def has_generic_name(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    return value.strip().lower() in GENERIC_NAMES


def validate_and_clean_fact(
    fact: Dict[str, Any],
    *,
    default_evidence_ids: List[str],
    default_requirement_ids: List[str],
    min_confidence: float,
) -> Tuple[bool, Dict[str, Any], str]:
    cleaned = dict(fact or {})
    fact_type = cleaned.get("fact_type")
    if fact_type not in TAXONOMY:
        cleaned["fact_type"] = fact_type or "unknown"
        return False, cleaned, "invalid_fact_type"

    src_ids = normalize_list(cleaned.get("source_evidence_ids")) or default_evidence_ids
    req_ids = normalize_list(cleaned.get("requirement_ids")) or default_requirement_ids
    cleaned["source_evidence_ids"] = [str(x) for x in src_ids]
    cleaned["requirement_ids"] = sorted(set(str(x) for x in req_ids if x))

    try:
        confidence = float(cleaned.get("confidence", 0.0))
    except Exception:
        confidence = 0.0
    cleaned["confidence"] = confidence

    if not cleaned["source_evidence_ids"]:
        return False, cleaned, "missing_source_evidence_ids"
    if confidence < min_confidence and fact_type != "unsupported_or_irrelevant":
        return False, cleaned, "low_confidence"

    if fact_type == "unsupported_or_irrelevant":
        return False, cleaned, "unsupported_or_irrelevant"

    for key, value in cleaned.items():
        if key in {"name", "state", "source_state", "target_state", "message", "request", "response", "timer_name", "field", "response_code"}:
            if has_generic_name(value):
                return False, cleaned, f"generic_{key}"

    if fact_type == "message_pair":
        required = ["request", "response", "sender", "receiver"]
        missing = [k for k in required if not cleaned.get(k)]
        if missing:
            return False, cleaned, "message_pair_missing_" + "_".join(missing)
        if str(cleaned.get("sender")).lower() not in {"evcc", "secc", "unknown"}:
            return False, cleaned, "invalid_message_pair_sender"
        if str(cleaned.get("receiver")).lower() not in {"evcc", "secc", "unknown"}:
            return False, cleaned, "invalid_message_pair_receiver"
        if cleaned.get("sender") == "unknown" or cleaned.get("receiver") == "unknown":
            return False, cleaned, "unknown_message_pair_owner"

    if fact_type == "timer":
        if not cleaned.get("timer_name") or has_generic_name(cleaned.get("timer_name")):
            return False, cleaned, "timer_missing_specific_timer_name"
        if str(cleaned.get("owner", "")).lower() not in {"evcc", "secc", "both", "unknown"}:
            return False, cleaned, "invalid_timer_owner"
        if cleaned.get("owner") == "unknown":
            return False, cleaned, "unknown_timer_owner"
        if not cleaned.get("applies_to"):
            return False, cleaned, "timer_missing_applies_to"

    if fact_type == "transition":
        if bool(cleaned.get("source_state")) ^ bool(cleaned.get("target_state")):
            return False, cleaned, "transition_partial_source_or_target"

    cleaned.setdefault("fact_id", stable_id("fact", fact_type, repr(cleaned)))
    return True, cleaned, "clean"


def derive_nodes_and_edges(clean_facts: Iterable[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    out: Dict[str, List[Dict[str, Any]]] = {
        "message_nodes": [],
        "state_nodes": [],
        "message_pair_nodes": [],
        "timer_nodes": [],
        "response_code_nodes": [],
        "field_nodes": [],
        "property_nodes": [],
        "protocol_fact_edges": [],
    }
    seen = {k: set() for k in out}

    def add(kind: str, key: str, obj: Dict[str, Any]) -> None:
        if not key or key in seen[kind]:
            return
        seen[kind].add(key)
        out[kind].append(obj)

    for fact in clean_facts:
        fid = fact.get("fact_id")
        ftype = fact.get("fact_type")
        reqs = fact.get("requirement_ids", [])
        srcs = fact.get("source_evidence_ids", [])

        for req in reqs:
            add(
                "protocol_fact_edges",
                f"{fid}->{req}",
                {"edge_type": "SUPPORTED_BY_REQUIREMENT", "from": fid, "to": req, "source_evidence_ids": srcs},
            )

        if ftype == "message":
            name = fact.get("name") or fact.get("message")
            add("message_nodes", str(name), {"node_id": f"message:{name}", "name": name, "facts": [fid], "requirement_ids": reqs})
        elif ftype == "message_pair":
            req = fact.get("request")
            res = fact.get("response")
            key = f"{req}->{res}"
            add(
                "message_pair_nodes",
                key,
                {
                    "node_id": f"message_pair:{key}",
                    "request": req,
                    "response": res,
                    "sender": fact.get("sender"),
                    "receiver": fact.get("receiver"),
                    "mode": fact.get("mode", "unknown"),
                    "facts": [fid],
                    "requirement_ids": reqs,
                },
            )
            for msg in [req, res]:
                add("message_nodes", str(msg), {"node_id": f"message:{msg}", "name": msg, "facts": [fid], "requirement_ids": reqs})
        elif ftype == "state":
            name = fact.get("name") or fact.get("state")
            add("state_nodes", str(name), {"node_id": f"state:{name}", "name": name, "facts": [fid], "requirement_ids": reqs})
        elif ftype == "transition":
            for state_key in ["source_state", "target_state"]:
                name = fact.get(state_key)
                if name:
                    add("state_nodes", str(name), {"node_id": f"state:{name}", "name": name, "facts": [fid], "requirement_ids": reqs})
        elif ftype == "timer":
            name = fact.get("timer_name")
            add(
                "timer_nodes",
                str(name),
                {
                    "node_id": f"timer:{name}",
                    "timer_name": name,
                    "owner": fact.get("owner"),
                    "applies_to": fact.get("applies_to"),
                    "facts": [fid],
                    "requirement_ids": reqs,
                },
            )
        elif ftype == "response_code":
            code = fact.get("response_code") or fact.get("name")
            add("response_code_nodes", str(code), {"node_id": f"response_code:{code}", "response_code": code, "facts": [fid], "requirement_ids": reqs})
        elif ftype in {"field_variable", "field_constraint", "guard_condition"}:
            field = fact.get("field") or fact.get("name")
            if field:
                add("field_nodes", str(field), {"node_id": f"field:{field}", "field": field, "facts": [fid], "requirement_ids": reqs})
        elif ftype in {"safety_property_candidate", "liveness_property_candidate", "security_requirement"}:
            pid = fact.get("property_id") or stable_id("property", fid or repr(fact))
            add("property_nodes", str(pid), {"node_id": pid, "property_type": ftype, "fact_id": fid, "requirement_ids": reqs, "source_evidence_ids": srcs})

    return out
