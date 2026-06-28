import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional

from goal3.llm_client import LLMClient, LLMConfig
from goal3.protocol_config import load_protocol_context, get_valid_modes

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Protocol context: TOC pointers, state names, mode routing, attacker model.
# No attack-specific retrieval hints — the LLM decides what to retrieve.
# ---------------------------------------------------------------------------

def _build_planner_context() -> str:
    """Build the planner context string dynamically from protocol_context.json."""
    ctx = load_protocol_context()
    mode_paths = ctx.get("mode_state_paths", {})
    sections = ctx.get("major_sections", {})
    attacker = ctx.get("attacker_model", {})
    valid = ctx.get("valid_modes", [])

    # Build sections block
    sections_block = "\n".join(f"- {k}: {v}" for k, v in sections.items())

    # Build mode states block
    mode_block_parts = []
    for mode in valid:
        if mode in mode_paths:
            states_str = ", ".join(mode_paths[mode])
            mode_block_parts.append(f"{mode} states:\n{states_str}")
    mode_block = "\n\n".join(mode_block_parts)

    # Build attacker model block
    allowed_str = ", ".join(attacker.get("allowed", []))
    forbidden_str = ", ".join(attacker.get("forbidden", []))

    modes_str = ", ".join(valid)

    return f"""You are planning grounded attack hypotheses for ISO 15118-20.

The planner does NOT generate the final attack.
The planner decides:
1. what kind of attack may be relevant,
2. which ISO sections to retrieve,
3. which protocol states and messages matter,
4. which mode(s) are affected,
5. what evidence is needed before attack generation.

=== Major ISO 15118-20 sections (use these as retrieval anchors) ===
{sections_block}

=== ISO 15118-20 mode states ===

{mode_block}

=== Mode routing rules ===
- If the query explicitly names {modes_str}: use that mode only.
- WPT indicators: wireless, pairing, positioning, alignment.
- ACDP indicators: pantograph, automatic connection, connect/disconnect.
- If the query concerns common protocol concepts (TLS, certificates,
  Authorization, SessionSetup, timers, sequencing, PowerDelivery, privacy,
  general charging performance): apply to ALL modes.

=== Attacker model (Dolev-Yao network adversary) ===
Allowed capabilities:
  {allowed_str}.
Forbidden capabilities:
  {forbidden_str}.

=== Attack planning reasoning ===
For every query, reason through:
1. What bad effect does the user want?
2. What category does the bad effect fall into?
3. Which mode(s) are relevant?
4. What is the earliest plausible attack-entry state?
5. Which downstream state shows the bad effect?
6. What protocol rules might enable the bad effect under the attacker model?
7. What specific ISO sections and evidence must be retrieved to confirm
   or refute this hypothesis?

Important: do NOT pick the most obvious state. Look for upstream gates
that control downstream behavior. Think about what the standard says
vs. what it leaves unspecified.
"""


ISO15118_PLANNER_CONTEXT = _build_planner_context()


# ---------------------------------------------------------------------------
# System prompt: tells the LLM its role and the output schema.
# ---------------------------------------------------------------------------

PLANNER_SYSTEM_PROMPT = """
You are the Step 1 planner for Goal 3 attack generation over ISO 15118-20.

Given a user query and the protocol context, produce a planner JSON.

Rules:
- Do NOT generate the final attack.
- Do NOT claim a vulnerability exists.
- Do NOT invent ISO requirements.
- Do NOT assume broken cryptography.
- You must reason from the protocol context to decide what to retrieve.

Return ONLY valid JSON with exactly these fields:

{
  "planner_version": "goal3_step1_v2",
  "raw_user_query": "<copy the user query verbatim>",
  "normalized_goal": "<one sentence: what the attacker wants to achieve>",
  "target_impact": "<security | privacy | availability | timing | service_degradation | physical_charging_impact | other>",
  "attack_family": "<short snake_case label you infer, e.g. timing_manipulation, session_hijack, energy_theft — choose what fits>",
  "mode_routing": {
    "explicit_mode_detected": <true|false>,
    "modes_to_run": ["<AC|DC|WPT|ACDP — one or more>"],
    "run_strategy": "<per_mode | common>",
    "why": "<one sentence>"
  },
  "relevant_states": {
    "attack_entry_state": "<state name>",
    "downstream_bad_effect_state": "<state name>",
    "supporting_states": ["<other states involved>"],
    "why_these_states": "<reasoning>"
  },
  "iso_sections_to_retrieve": ["<section numbers from the TOC, e.g. 8.5, 8.6.4>"],
  "retrieval_queries": [
    "<concrete Self-RAG query string to search the ISO corpus>",
    "<at least two queries required, more are encouraged>"
  ],
  "evidence_needed": [
    "<specific piece of evidence the retriever must find, e.g. 'exact timeout value for ScheduleExchange response'>"
  ],
  "attacker_model": {
    "allowed": ["<capabilities the attacker uses for THIS attack>"],
    "forbidden": ["<capabilities the attacker must NOT use>"]
  },
  "observable_or_quantitative_targets": [
    "<measurable effect if applicable, otherwise empty list>"
  ],
  "planner_assumptions": [
    "<assumptions you are making that the retriever should verify>"
  ],
  "next_stage_instruction": "<one-paragraph instruction for the next pipeline stage>"
}

CRITICAL RULES FOR retrieval_queries:
- You MUST include at least 2 concrete, specific queries.
- Each query should be a natural-language search string suitable for
  retrieving relevant ISO 15118-20 sections from a vector database.
- Do NOT leave this list empty.
- Think about what the retriever needs to find to support or refute
  the attack hypothesis.

CRITICAL RULES FOR attack_family:
- Infer the attack family from the query. Use a short snake_case label.
- Do NOT pick from a fixed list. Choose what best describes the attack.

CRITICAL RULES FOR attacker_model:
- The "allowed" list should contain only the capabilities relevant to THIS attack.
- The "forbidden" list must always include the Dolev-Yao exclusions from the context.
"""


# ---------------------------------------------------------------------------
# Repair prompt template
# ---------------------------------------------------------------------------

REPAIR_PROMPT_TEMPLATE = """
The planner JSON you produced for the following query failed validation.

USER QUERY:
{user_query}

YOUR PREVIOUS OUTPUT:
{previous_output}

VALIDATION ERROR:
{error_message}

Please fix the JSON so it passes validation. Return ONLY the corrected JSON.
Keep the same protocol context and reasoning, just fix the structural issue.
"""


# ---------------------------------------------------------------------------
# Planner class
# ---------------------------------------------------------------------------

VALID_MODES = set(get_valid_modes())


class Goal3Planner:
    def __init__(
        self,
        output_dir: str = "outputs",
        llm_config: Optional[LLMConfig] = None,
        llm_client: Optional[LLMClient] = None,
    ) -> None:
        if llm_client is not None:
            self.llm = llm_client
        else:
            self.llm = LLMClient(config=llm_config)
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def create_plan(
        self,
        user_query: str,
        save: bool = True,
    ) -> Dict[str, Any]:
        if not user_query or not user_query.strip():
            raise ValueError("user_query cannot be empty.")

        user_prompt = self._build_user_prompt(user_query)

        # --- First attempt ---
        plan = self.llm.chat_json(
            system_prompt=PLANNER_SYSTEM_PROMPT,
            user_prompt=user_prompt,
        )

        # --- Validate; if it fails, try one repair pass ---
        try:
            self._validate_plan(plan)
        except ValueError as first_error:
            logger.warning(
                "First planner attempt failed validation: %s — attempting repair.",
                first_error,
            )
            plan = self._repair_plan(user_query, plan, str(first_error))
            self._validate_plan(plan)  # if this raises, we let it propagate

        if save:
            saved_path = self.save_plan(plan)
            plan["_saved_path"] = str(saved_path)

        return plan

    # ----- prompt builders -----

    def _build_user_prompt(self, user_query: str) -> str:
        return f"""USER QUERY:
{user_query.strip()}

PROTOCOL CONTEXT:
{ISO15118_PLANNER_CONTEXT}"""

    def _build_repair_prompt(
        self,
        user_query: str,
        previous_output: Dict[str, Any],
        error_message: str,
    ) -> str:
        return REPAIR_PROMPT_TEMPLATE.format(
            user_query=user_query.strip(),
            previous_output=json.dumps(previous_output, indent=2, ensure_ascii=False),
            error_message=error_message,
        )

    # ----- repair pass -----

    def _repair_plan(
        self,
        user_query: str,
        bad_plan: Dict[str, Any],
        error_message: str,
    ) -> Dict[str, Any]:
        repair_prompt = self._build_repair_prompt(user_query, bad_plan, error_message)
        return self.llm.chat_json(
            system_prompt=PLANNER_SYSTEM_PROMPT,
            user_prompt=repair_prompt,
        )

    # ----- persistence -----

    def save_plan(self, plan: Dict[str, Any]) -> Path:
        file_path = self.output_dir / "test.json"
        with file_path.open("w", encoding="utf-8") as f:
            json.dump(plan, f, indent=2, ensure_ascii=False)
        return file_path

    # ----- validation (structure only, no content policing) -----

    @staticmethod
    def _validate_plan(plan: Dict[str, Any]) -> None:
        required_keys = [
            "planner_version",
            "raw_user_query",
            "normalized_goal",
            "target_impact",
            "attack_family",
            "mode_routing",
            "relevant_states",
            "iso_sections_to_retrieve",
            "retrieval_queries",
            "evidence_needed",
            "attacker_model",
            "observable_or_quantitative_targets",
            "planner_assumptions",
            "next_stage_instruction",
        ]

        missing = [k for k in required_keys if k not in plan]
        if missing:
            raise ValueError(f"Planner JSON missing required keys: {missing}")

        # --- mode_routing ---
        mode_routing = plan.get("mode_routing")
        if not isinstance(mode_routing, dict):
            raise ValueError("mode_routing must be an object.")

        modes = mode_routing.get("modes_to_run")
        if not isinstance(modes, list) or not modes:
            raise ValueError("mode_routing.modes_to_run must be a non-empty list.")

        invalid = [m for m in modes if m not in VALID_MODES]
        if invalid:
            raise ValueError(f"Invalid mode(s): {invalid}. Must be from {VALID_MODES}.")

        # --- relevant_states ---
        rs = plan.get("relevant_states")
        if not isinstance(rs, dict):
            raise ValueError("relevant_states must be an object.")

        for key in ["attack_entry_state", "downstream_bad_effect_state",
                     "supporting_states", "why_these_states"]:
            if key not in rs:
                raise ValueError(f"relevant_states missing key: {key}")

        # --- list fields: must be non-empty lists ---
        _require_nonempty_list(plan, "iso_sections_to_retrieve")
        _require_nonempty_list(plan, "evidence_needed")

        # retrieval_queries needs at least 2
        rq = plan.get("retrieval_queries")
        if not isinstance(rq, list) or len(rq) < 2:
            raise ValueError(
                "retrieval_queries must be a list with at least 2 entries."
            )

        # --- attacker_model ---
        am = plan.get("attacker_model")
        if not isinstance(am, dict):
            raise ValueError("attacker_model must be an object.")

        if not isinstance(am.get("allowed"), list) or not am["allowed"]:
            raise ValueError("attacker_model.allowed must be a non-empty list.")

        if not isinstance(am.get("forbidden"), list) or not am["forbidden"]:
            raise ValueError("attacker_model.forbidden must be a non-empty list.")

        # --- string fields: must be non-empty strings ---
        for key in ["normalized_goal", "target_impact", "attack_family",
                     "next_stage_instruction"]:
            val = plan.get(key)
            if not isinstance(val, str) or not val.strip():
                raise ValueError(f"{key} must be a non-empty string.")


def _require_nonempty_list(plan: Dict[str, Any], key: str) -> None:
    val = plan.get(key)
    if not isinstance(val, list) or not val:
        raise ValueError(f"{key} must be a non-empty list.")
