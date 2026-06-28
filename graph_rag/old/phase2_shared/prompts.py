from __future__ import annotations

FORMAL_FACT_TYPES = {
    "message", "message_pair", "message_sequence_step", "transition_hint", "transition_guard",
    "mode_membership", "timer", "timeout_rule", "response_code_rule", "security_rule",
    "authorization_rule", "certificate_rule", "session_rule", "service_rule",
    "field_constraint", "enum_value", "state_candidate", "property_candidate",
    "attacker_relevant_rule", "table_row_fact", "figure_step", "irrelevant", "needs_review",
}

GENERIC_BAD_NAMES = {
    "", "unknown", "n/a", "na", "none", "null", "not specified", "unspecified",
    "multiple messages", "request message", "response message", "message", "messages",
    "timer", "timeout", "message timer", "sequence timer", "performance time",
    "state", "transition", "field", "value", "response", "request",
}

NAME_PRESERVATION_RULE = """
CRITICAL NAME PRESERVATION RULE:
Preserve every protocol name exactly as it appears in the evidence.
Do not normalize case.
Do not expand abbreviations.
Do not convert CamelCase to snake_case.
Do not rewrite underscores, hyphens, digits, or capitalization.
If unsure, copy the exact substring from RAW_EVIDENCE / CAPTION / CONTEXT.
""".strip()

NO_HARDCODING_RULE = """
IMPORTANT — NO HARD-CODED ASSUMPTIONS:
Do not assume a fixed list of protocol messages, states, or entities.
Extract only what is directly supported by the provided evidence and context.
Use generic patterns to identify entities:
- [V2G20-xxxx] pattern indicates a requirement ID.
- Tokens ending in Req/Res are likely request/response messages.
- Table N / Figure N / Clause X.Y.Z are artifact references.
- CamelCase tokens may be protocol identifiers.
- Abbreviations in parentheses define aliases: "Something (ABBR)".
""".strip()

RELATION_CONTROL_RULE = """
RELATION CONTROL RULE:
Use only allowed relation types. Allowed relations include:
mentions_entity, defines_entity, describes_entity,
sent_by, received_by, processed_by, responds_with, has_response,
contains_field, has_parameter, has_payload_type, has_response_code,
governed_by_requirement, constrains, requires, prohibits, allows, depends_on_requirement,
transitions_to, has_guard, triggered_by, precedes, follows, part_of_sequence,
uses_timer, starts_timer, stops_timer, expires_after, triggers_timeout,
authenticates, authorizes, encrypts, signs, validates, protects, trusts,
requires_certificate, uses_certificate, checks_revocation.
If no allowed relation type fits, output "candidate_relation" with an explanation.
""".strip()

BASE_OUTPUT_SCHEMA = """
Output schema:
{
  "proxy_description": "short grounded summary",
  "concepts": [
    {
      "name": "exact name from evidence",
      "type": "actor|message|certificate|identifier|session|timer|state|response_code|field|scenario|security|authorization|metering|billing|protocol_object|requirement_topic|acronym|definition|other",
      "aliases": ["exact alias from evidence only"],
      "is_definition": false,
      "confidence": 0.0
    }
  ],
  "relations": [
    {
      "source": "exact concept name",
      "target": "exact concept name",
      "relation": "one of the allowed relation types",
      "confidence": 0.0
    }
  ],
  "keywords": ["exact important tokens"],
  "classification": "definition|requirement|explanation|message_semantics|security_note|timing_rule|table_description|figure_description|state_flow|other",
  "scenario_tags": [
    {"tag": "common|AC|DC|WPT|ACDP|multi", "confidence": 0.0, "reason": "brief grounded reason"}
  ],
  "formalization_tags": [
    {"tag": "state_candidate|transition_candidate|guard_candidate|action_candidate|timer_candidate|field_constraint_candidate|enum_domain_candidate|response_code_candidate|message_candidate|security_rule_candidate|error_rule_candidate|termination_rule_candidate|retry_rule_candidate|property_candidate", "value": "exact short value", "confidence": 0.0}
  ],
  "formal_facts": [
    {
      "fact_type": "one supported formal fact type",
      "mode": "common|AC|DC|WPT|ACDP|multi|unknown",
      "name": "exact name when applicable",
      "message": "exact message when applicable",
      "request": "exact request message when applicable",
      "response": "exact response message when applicable",
      "state": "exact state when applicable",
      "source_state": "exact source state when applicable",
      "target_state": "exact target state when applicable",
      "sender": "actor name from evidence",
      "receiver": "actor name from evidence",
      "guard": "grounded condition text when applicable",
      "action": "grounded action text when applicable",
      "timer": "exact timer name when applicable",
      "response_code": "exact response code when applicable",
      "field": "exact field name when applicable",
      "value": "exact value when applicable",
      "row_id": "row id when applicable",
      "requirement_ids": ["V2G20-xxxx"],
      "evidence_quote": "short exact or near-exact supporting phrase",
      "confidence": 0.0
    }
  ]
}
""".strip()

_COMMON_RULES = "\n\n".join([NAME_PRESERVATION_RULE, NO_HARDCODING_RULE, RELATION_CONTROL_RULE])

TEXT_ENRICHMENT_PROMPT = """You are enriching technical protocol evidence for a shared retrieval + formalization pipeline.
Return strict JSON only.

{rules}

The evidence includes graph neighborhood context from the structural document graph.
Use GRAPH_OUTGOING, GRAPH_INCOMING, and CONTINUATION context to understand how this
evidence relates to tables, figures, requirements, and other document sections.

Goals:
1. Produce semantic enrichment for Graph-RAG.
2. Extract formal facts for later model-checker construction.
3. Stay fully grounded in the provided evidence. Do not invent hidden rules.

Use scenario tags: common, AC, DC, WPT, ACDP, multi.
Formal fact types: message, message_pair, message_sequence_step, transition_hint, transition_guard,
mode_membership, timer, timeout_rule, response_code_rule, security_rule, authorization_rule,
certificate_rule, session_rule, service_rule, field_constraint, enum_value, state_candidate,
property_candidate, attacker_relevant_rule, irrelevant, needs_review.

{schema}
""".format(rules=_COMMON_RULES, schema=BASE_OUTPUT_SCHEMA)

TABLE_ENRICHMENT_PROMPT = """You are enriching table-derived protocol evidence for Graph-RAG and formal model construction.
Return strict JSON only.

{rules}

The evidence includes graph neighborhood context showing which requirements govern this table,
which text introduces it, and how it connects to the document structure.

Tables often define fields, identifiers, enums, response codes, timing constraints,
certificate properties, or message rules. Extract row-level facts where possible.
Do not hallucinate unlisted rows or semantics.

Use field_constraint for message-field rows, enum_value for allowed values, response_code_rule for
ResponseCode rows, timer/timeout_rule for timing rows, and certificate_rule for certificate-profile rows.
If possible, include row_id such as "row_7".

{schema}
""".format(rules=_COMMON_RULES, schema=BASE_OUTPUT_SCHEMA)

FIGURE_ENRICHMENT_PROMPT = """You are enriching figure-derived protocol evidence for Graph-RAG and formal model construction.
Return strict JSON only.

{rules}

The evidence includes graph neighborhood context showing section context, caption, and
how this figure relates to the document structure.

The figure may already have been converted into text (image description) in an earlier stage.
Use caption, local context, textified figure description, and image if available.

For sequence diagrams, extract: actors, messages, message order, states, transitions,
guards, entry/exit points, request-response pairs, error paths.

Prioritize message_sequence_step, figure_step, transition_hint, transition_guard, state_candidate,
message_pair, certificate_rule, and field_constraint facts depending on the figure type.

{schema}
""".format(rules=_COMMON_RULES, schema=BASE_OUTPUT_SCHEMA)


