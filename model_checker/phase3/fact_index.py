"""Index Phase 2 formal facts for efficient reconciliation lookups.

Builds indexes by:
- V2G20 requirement ID → list of facts
- fact_type → list of facts
- message name → message_pair facts
- timer name → timer facts
- state name → state/transition facts
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Set


def read_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    if not path.exists():
        return rows
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return rows


def _safe_str(value: Any) -> str | None:
    """Coerce a value to a string key, or return None if not usable.

    LLM facts sometimes have dicts or lists where a plain string is expected.
    This prevents unhashable-type errors when using values as dict keys.
    """
    if value is None:
        return None
    if isinstance(value, str):
        return value if value.strip() else None
    if isinstance(value, (int, float, bool)):
        return str(value)
    # dict / list / other complex type → skip
    return None


class FactIndex:
    """Indexed collection of Phase 2 formal facts for fast reconciliation."""

    def __init__(self, facts: List[Dict[str, Any]]) -> None:
        self.facts = facts

        # Primary indexes
        self.by_req: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        self.by_type: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        self.by_message: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        self.by_timer: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        self.by_state: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

        # Scenario tag index
        self.by_scenario: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

        for fact in facts:
            ft = fact.get("fact_type", "")
            self.by_type[ft].append(fact)

            # Index by V2G20 requirement IDs
            for req_id in fact.get("requirement_ids", []):
                rid = _safe_str(req_id)
                if rid:
                    self.by_req[rid].append(fact)

            # Index by message names
            if ft == "message_pair":
                for key in ("request", "response"):
                    msg = _safe_str(fact.get(key))
                    if msg:
                        self.by_message[msg].append(fact)
            elif ft == "message":
                name = _safe_str(fact.get("name")) or _safe_str(fact.get("message"))
                if name:
                    self.by_message[name].append(fact)

            # Index by timer name
            if ft == "timer":
                tname = _safe_str(fact.get("timer_name"))
                if tname:
                    self.by_timer[tname].append(fact)

            # Index by state names
            if ft == "state":
                name = _safe_str(fact.get("name")) or _safe_str(fact.get("state"))
                if name:
                    self.by_state[name].append(fact)
            elif ft == "transition":
                for key in ("source_state", "target_state"):
                    sname = _safe_str(fact.get(key))
                    if sname:
                        self.by_state[sname].append(fact)

            # Index by scenario tags
            for tag in fact.get("scenario_tags", []):
                stag = _safe_str(tag)
                if stag:
                    self.by_scenario[stag.upper()].append(fact)

    def facts_for_refs(self, refs: Set[str]) -> List[Dict[str, Any]]:
        """Find all facts that share at least one V2G20 requirement ID with the given set."""
        matched: Dict[str, Dict[str, Any]] = {}
        for ref in refs:
            for fact in self.by_req.get(ref, []):
                fid = fact.get("fact_id", id(fact))
                matched[fid] = fact
        return list(matched.values())

    def facts_for_refs_typed(self, refs: Set[str], fact_type: str) -> List[Dict[str, Any]]:
        """Find facts matching refs AND a specific fact_type."""
        return [f for f in self.facts_for_refs(refs) if f.get("fact_type") == fact_type]

    def guard_conditions_for_refs(self, refs: Set[str]) -> List[Dict[str, Any]]:
        return self.facts_for_refs_typed(refs, "guard_condition")

    def response_codes_for_refs(self, refs: Set[str]) -> List[Dict[str, Any]]:
        return self.facts_for_refs_typed(refs, "response_code")

    def timers_for_refs(self, refs: Set[str]) -> List[Dict[str, Any]]:
        return self.facts_for_refs_typed(refs, "timer")

    def field_constraints_for_refs(self, refs: Set[str]) -> List[Dict[str, Any]]:
        return [
            f for f in self.facts_for_refs(refs)
            if f.get("fact_type") in ("field_constraint", "field_variable")
        ]

    def error_rules_for_refs(self, refs: Set[str]) -> List[Dict[str, Any]]:
        return self.facts_for_refs_typed(refs, "error_handling_rule")

    def message_pair_for_state(self, state_label: str) -> List[Dict[str, Any]]:
        """Find message_pair facts whose request matches {state_label}Req."""
        req_name = f"{state_label}Req"
        return [
            f for f in self.by_message.get(req_name, [])
            if f.get("fact_type") == "message_pair"
        ]

    def timers_for_state(self, state_label: str) -> List[Dict[str, Any]]:
        """Find timer facts whose applies_to mentions this state."""
        result = []
        for facts in self.by_timer.values():
            for fact in facts:
                applies = fact.get("applies_to", "")
                if isinstance(applies, list):
                    applies = " ".join(str(x) for x in applies)
                applies_str = str(applies).lower()
                if state_label.lower() in applies_str:
                    result.append(fact)
        return result

    @property
    def safety_candidates(self) -> List[Dict[str, Any]]:
        return self.by_type.get("safety_property_candidate", [])

    @property
    def liveness_candidates(self) -> List[Dict[str, Any]]:
        return self.by_type.get("liveness_property_candidate", [])

    @property
    def security_requirements(self) -> List[Dict[str, Any]]:
        return self.by_type.get("security_requirement", [])

    @property
    def all_timers(self) -> List[Dict[str, Any]]:
        return self.by_type.get("timer", [])


def load_fact_index(phase2_output_dir: Path) -> FactIndex:
    """Load formal_facts_clean.jsonl and build the index."""
    clean_path = phase2_output_dir / "formal_facts_clean.jsonl"
    facts = read_jsonl(clean_path)
    return FactIndex(facts)