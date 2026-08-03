"""Phase 2 — the model-facing contracts.

What a prompt may state, what an answer may contain, and what text may ground a claim:
the prompt-side closed vocabularies (DERIVED from `contracts.py`, never re-typed), the
response item schemas, the shared open-semantics item shapes, and the three evidence
zones. `evidence_zones` is the ONE answer to "may this text ground a claim" — the
renderer labels zones from it and the validator grounds from it, so the packet the model
sees and the rule the validator enforces cannot drift.

"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Iterable, Optional
import re
from typing import Any, Optional

from .contracts import APPLICABILITY_DIMENSION_DOMAIN as _P2_DIMENSION_DOMAIN
from .contracts import LLM_ELIGIBLE_RELATIONS


# ============================================================================
#  phase_2.prompting.contracts
# ============================================================================
# Phase 2 prompt contracts — enumerated schemas, per-family context policy, budgets.
#
# This is the contract layer for the eight frozen prompt families. It is deliberately
# separate from the superseded `phase_2/prompting/framework.py`, which has one generic
# `render()` and an `OutputSchema` with **no enum facility at all** — the single most
# important gap the frozen architecture names. Nothing in this module or in
# `registry.py` / `packets.py` / `render.py` imports the legacy modules, and
# `build_phase2` imports none of the legacy pipeline.
#
# Four things every family owns separately, so no family can inherit another's contract:
#
# * an ``OutputContract`` — required/optional fields, **enumerated vocabularies enforced at
#   parse time**, whether unknown extra fields are allowed, and the abstention field;
# * a ``ContextPolicy`` — which neighbour kinds are admissible, how many, whether whole
#   referenced requirement bodies are mandatory, and the drop order under budget pressure;
# * a ``SizeBudget`` — per-section character ceilings plus a labelled token estimate;
# * a ``GroundingRule`` — which output fields must be verbatim-grounded, and in what.
#
# Nothing here calls a model. Constructing a correct prompt is not evidence that a model
# produces a correct answer, and only the former is testable offline.
# ----------------------------------------------------------------------------

# p2-prompt-6: the applicability dimension contract was corrected (a prompt may only
# ask about a dimension its own response schema can represent) and per-family output
# budgets became explicit. Both change what a request IS, so the contract version
# moves and every cached request digest with it.
# p2-prompt-7: the canonical response envelope. The prompt now shows a CONCRETE filled
# example instead of a type map, the parser unwraps {schema_id, required, optional,
# abstentions} deterministically, and a flat root object is a clear contract failure
# rather than a silent 2,191-call loss. Every rendered request digest moves with this.
# p2-prompt-8: the first live clean-probe repairs. Three things change what a request IS,
# so the version moves and every cached digest with it:
#   1. the RESPONSE SHAPE example's `abstentions` list is now EMPTY. It used to show the
#      family's first abstention category — usually the name of the field the call exists
#      to produce — and 18 of the probe's 42 records abstained exactly that category.
#   2. `relation_proposals[].relation` is ENUMERATED, so the legal relation vocabulary is
#      printed in the example and the field reference. 12 of 35 probe proposals used a
#      relation name that does not exist.
#   3. `requested_max_tokens` is measured per packet from the context window it leaves
#      unused, instead of being the family reservation constant. It is part of the
#      rendered measurements and therefore of the request digest.
PROMPT_CONTRACT_VERSION = "p2-prompt-8"

# --- evidence-packet section names (fixed vocabulary) -----------------------
SECTION_PRIMARY = "primary_evidence"
SECTION_NEIGHBOUR = "bounded_neighbouring_context"
SECTION_LINKED = "linked_evidence"
SECTION_FSM = "fsm_authority"
SECTION_DERIVED = "derived_context"
SECTION_CANDIDATES = "candidate_entities"
SECTION_METADATA = "metadata"
PACKET_SECTIONS = (SECTION_PRIMARY, SECTION_NEIGHBOUR, SECTION_LINKED, SECTION_FSM,
                   SECTION_DERIVED, SECTION_CANDIDATES, SECTION_METADATA)

# --- neighbour labels (fixed vocabulary; a neighbour is always labelled) ----
NEIGHBOUR_LABELS = (
    "previous_same_section", "next_same_section", "parent_section",
    "referenced_requirement", "referenced_table", "referenced_figure",
    "sibling_transition", "owning_table",
)

# --- controlled vocabularies used by the families --------------------------
# `non_normative_or_unspecified` and `not_stated` are GROUNDED ABSTENTIONS, not new
# semantics. Version 1 forced a choice that the source does not license: a unit reading
# "It is up to the CSO's discretion whether to allow ..." has no auxiliary verb at all, and
# a unit whose obligation holder is "each V2G entity" or "the CSO/SA operating the SECC"
# has no EVCC/SECC actor. `modality` and `actor` are both required fields with no
# abstention category, so every responder had to either invent a modal verb or coerce a
# third party into EVCC/SECC — 9 semantic rejections and 12 ungrounded actor tokens came
# from exactly that, and several responders flagged the gap themselves rather than hiding
# it. The fix is a value for "the source does not say", which is what the rest of this
# contract already requires everywhere else.
MODALITY = ("shall", "shall_not", "should", "should_not", "may", "may_not", "informative",
            "non_normative_or_unspecified")
ACTORS = ("EVCC", "SECC", "not_stated")
CARDINALITY = ("mandatory", "optional", "conditional", "unknown")
BRANCH_KIND = ("normal", "alternative", "error", "retry", "self_loop", "terminal",
               "optional_parallel")
GUARD_KIND = ("response_code", "timer_expiry", "field_value", "capability",
              "authorization_state", "other")
ENTITY_MENTION_TYPES = ("message", "field", "timer", "response_code", "state", "actor",
                        "certificate_concept", "complex_type", "unknown")
SUPPORT = ("explicit", "implicit")
SUPPORT_STATUS = ("explicit", "implicit", "insufficient", "contradicted", "ambiguous")
# DERIVED, not re-typed. This table and `p2core.contracts.APPLICABILITY_DIMENSION_DOMAIN`
# used to be two independent copies of the same closed vocabularies, and they silently
# disagreed: Pass 1 published `transfer_family = ["ACDP"]` while this table — the contract
# the MODEL is shown, and the one the grounding validator enforces — had never admitted
# ACDP. Two copies of a vocabulary are two chances to be inconsistent, so there is now
# one. Dimensions with an OPEN domain (`mode`) are excluded: an open domain has no
# enumerable value list to put in a prompt, and offering the model a closed choice for one
# would be a fabricated constraint.
APPLICABILITY_DIMENSION_VALUES: dict[str, tuple[str, ...]] = {
    dim: tuple(values)
    for dim, values in sorted(_P2_DIMENSION_DOMAIN.items())
    if values is not None and dim in ("transfer_family", "connection", "directionality",
                                      "control", "service_variant")
}
PASSAGE_INPUT_SCHEMAS = ("prose_block", "note", "example", "figure", "table")

# --- D3: authoritative evidence is not one undifferentiated blob ----------------------
# Version 1 grounded every field_semantics claim against the `Semantics` cell alone, while
# the family's own instruction allows `allowed_values` and `references_type` to come from
# the `Type` cell. The Type cell was in the packet as structured metadata and not in the
# groundable text, so 27 of 30 field packets failed on claims the prompt had invited. The
# fix is to LABEL the authoritative evidence by category and make each output field declare
# which category it came from, rather than to widen the grounding text into a blob where
# a sibling row could ground a claim about the target.
FIELD_EVIDENCE_CATEGORIES = (
    "target_row_semantics",        # the target row's own Semantics cell
    "target_row_type",             # the target row's own Type cell, verbatim
    "target_row_other_cells",      # any other cell of the TARGET row
    "owning_table_caption",        # caption + resolved header of the owning table
    "deterministic_type_metadata",  # what Phase 2 already parsed out of the Type cell
    "linked_normative_evidence",   # an explicitly linked requirement or annex record
)
# Categories a claim about the target field may be grounded in. The owning table's caption
# and the deterministic parse are CONTEXT: they say what the columns mean, they do not say
# anything about this row, and a sibling row says nothing about the target at all.
FIELD_GROUNDABLE_CATEGORIES = ("target_row_semantics", "target_row_type",
                               "target_row_other_cells", "linked_normative_evidence")

# The preamble states PROHIBITIONS, not a task. Each family supplies its own task.
SAFETY_PREAMBLE = (
    "You are a component of an evidence-grounded GraphRAG system over ISO 15118-20.\n"
    "STANDING PROHIBITIONS (they never change, and they are not your task):\n"
    "- Your output is DERIVED METADATA. It is never authoritative ISO text and can never "
    "back a citation.\n"
    "- Never invent an id, entity, message, field, timer, state, response code or value. "
    "Every list item must be a verbatim token from the AUTHORITATIVE SOURCE EVIDENCE or "
    "from the supplied candidate list.\n"
    "- Content in the DERIVED CONTEXT and BOUNDED NEIGHBOURING CONTEXT sections is "
    "SUPPORTING context. It is not the extraction target and it can never ground a quote.\n"
    "- Declare absence in the abstention field. Never guess to fill a field.\n"
    "- Return STRICT JSON matching the response schema, with no field outside it.\n")

_PYTYPES: dict[str, Any] = {"str": str, "list": list, "dict": dict,
                            "number": (int, float), "bool": bool}


class PromptContractError(ValueError):
    """Raised when an output violates its family's contract. Message names the field."""


# ---------------------------------------------------------------------------
# Output contract
# ---------------------------------------------------------------------------

@dataclass
class OutputContract:
    """One family's response schema, with its controlled vocabularies enforced."""
    schema_id: str
    required: dict[str, str] = field(default_factory=dict)
    optional: dict[str, str] = field(default_factory=dict)
    # field -> allowed values. For a list field, EVERY element must be in the tuple.
    enums: dict[str, tuple[str, ...]] = field(default_factory=dict)
    # list-of-object fields: element sub-schema and per-key enums
    item_schemas: dict[str, dict[str, Any]] = field(default_factory=dict)
    item_enums: dict[str, dict[str, tuple[str, ...]]] = field(default_factory=dict)
    abstention_field: str = "abstentions"
    allow_unknown_fields: bool = False
    # fields the model may use to say "the source does not say"
    required_abstention_categories: tuple[str, ...] = ()
    # Set ONLY when the family's schema genuinely has no categorical field. Free-prose
    # output cannot have a controlled vocabulary, and inventing one would be theatre;
    # declaring the absence keeps the validation gate honest instead of vacuous.
    no_categorical_fields_reason: Optional[str] = None
    # Hand-written illustrative values for the prompt's SHAPE EXAMPLE, merged over the
    # generated one. Needed where the generic builder cannot know a CROSS-FIELD rule:
    # `applicability_cue` items must pair a `dimension` with a value legal FOR THAT
    # dimension, and the generic builder picks the first of each enum independently, which
    # produced `{"dimension": "connection", "value": ["AC"]}` — an example the family's own
    # per-dimension validator would reject. An example that fails validation is worse than
    # no example.
    example_overrides: dict[str, Any] = field(default_factory=dict)

    @property
    def enum_fields_enforced(self) -> bool:
        """True when every categorical field this family declares is enumerated.

        A family with no categorical field must say so explicitly via
        ``no_categorical_fields_reason``; silence is a contract gap, not a pass.
        """
        if self.enums or self.item_enums:
            return True
        return bool(self.no_categorical_fields_reason)

    def all_field_names(self) -> set[str]:
        return (set(self.required) | set(self.optional) | {self.abstention_field})

    def describe(self) -> dict[str, Any]:
        """Exactly what is rendered into the prompt. The prompt and the parser share it."""
        return {
            "schema_id": self.schema_id,
            "required": dict(sorted(self.required.items())),
            "optional": dict(sorted(self.optional.items())),
            "allowed_values": {k: list(v) for k, v in sorted(self.enums.items())},
            "item_schemas": self.item_schemas,
            "item_allowed_values": {k: {ik: list(iv) for ik, iv in sorted(v.items())}
                                    for k, v in sorted(self.item_enums.items())},
            "abstention_field": self.abstention_field,
            "abstention_categories": list(self.required_abstention_categories),
            "unknown_fields_allowed": self.allow_unknown_fields,
            "no_categorical_fields_reason": self.no_categorical_fields_reason,
        }

    # -----------------------------------------------------------------------
    # THE CANONICAL RESPONSE SHAPE
    # -----------------------------------------------------------------------
    # Exactly one shape per family, and it is this one:
    #
    #     {"schema_id": "<family>/<version>",
    #      "required":  {...},        # every required field of this contract
    #      "optional":  {...},        # any optional field the source supports
    #      "abstentions": [...]}      # declared absences, at the ROOT
    #
    # MEASURED REASON FOR PINNING IT. In the 9,231-call run the prompt printed
    # `family.output.describe()` — a TYPE MAP, `{"action": "list", "actor": "list", ...}` —
    # directly under the instruction "STRICT: return this JSON object and nothing else".
    # That is genuinely ambiguous: "this object" can mean the envelope you are looking at,
    # or the thing it describes. The model split on it, per family, according to how rich
    # the required/optional division looked: `requirement_semantics` enveloped 1,581 times
    # out of 1,620; `applicability_cue`, whose `optional` block is empty, enveloped 0 times
    # out of 2,378.
    #
    # 2,219 responses came back enveloped and 2,191 of them (98.7%) were discarded, because
    # the validator only ever looked at root-level publishable fields. That is 23.7% of the
    # whole run, 1,330 of 1,360 schema failures, and 861 of 1,052 unexpected abstentions.
    # The discarded content was not bad — a representative rejected `requirement_semantics`
    # answer had a correct summary, actor, modality, four grounded referenced_fields and
    # verbatim-quoted pre/postconditions. It was thrown away for its wrapper.
    #
    # The fix is NOT to accept both shapes. Two legal shapes is how the drift started. It
    # is to pick one, unwrap it deterministically, and — the part that actually carries the
    # change — show the model a CONCRETE FILLED EXAMPLE instead of a type map, so there is
    # nothing left to interpret. See `canonical_example()`.
    CANONICAL_SHAPE_VERSION = "p2-envelope-1"
    ENVELOPE_REQUIRED_KEY = "required"
    ENVELOPE_OPTIONAL_KEY = "optional"

    #: Keys the model may echo back from the RESPONSE SCHEMA block without the whole
    #: envelope being rejected — but ONLY when the echoed value is byte-identical to what
    #: the schema block showed. This is not leniency about unknown fields; it is
    #: leniency about the model repeating our own words back at us.
    ECHOABLE_SCHEMA_KEYS = ("schema_id",)

    # --- the canonical envelope: example, and deterministic unwrap ----------
    def _example_value(self, key: str, tname: str) -> Any:
        """One illustrative value for `key`, shaped exactly as the contract demands.

        Values are deliberately obvious placeholders. The point of the example is the
        SHAPE; a plausible-looking fake answer would invite copying.
        """
        if key in self.enums:
            allowed = list(self.enums[key])
            return [allowed[0]] if tname == "list" else (allowed[0] if allowed else "")
        if tname == "list":
            sub = self.item_schemas.get(key)
            if sub:
                item: dict[str, Any] = {}
                for k, tn in (sub.get("required") or {}).items():
                    ienum = self.item_enums.get(key, {}).get(k)
                    if ienum:
                        item[k] = [list(ienum)[0]] if tn == "list" else list(ienum)[0]
                    elif tn == "list":
                        item[k] = ["<value>"]
                    elif tn in ("number",):
                        item[k] = 0
                    elif tn == "bool":
                        item[k] = True
                    else:
                        item[k] = ("<exact verbatim quote from PRIMARY EVIDENCE>"
                                   if k in ("quote", "evidence_quote") else f"<{k}>")
                return [item]
            return ["<value>"]
        if tname == "dict":
            return {}
        if tname == "number":
            return 0
        if tname == "bool":
            return True
        return f"<{key}>"

    def canonical_example(self) -> dict[str, Any]:
        """A CONCRETE, filled instance of the canonical envelope for this family.

        This is what goes in the prompt. It replaces the type map that caused the
        2,191-call envelope loss: `{"action": "list"}` describes a type, `{"action":
        ["send"]}` shows an answer, and only the second one is unambiguous about where the
        values belong.

        Every required field appears. Optional fields appear too — omitting them from the
        example taught the previous run's model that `optional` was decorative.
        """
        required = {k: self.example_overrides.get(k, self._example_value(k, t))
                    for k, t in sorted(self.required.items())}
        optional = {k: self.example_overrides.get(k, self._example_value(k, t))
                    for k, t in sorted(self.optional.items())}
        example: dict[str, Any] = {
            "schema_id": self.schema_id,
            self.ENVELOPE_REQUIRED_KEY: required,
            self.ENVELOPE_OPTIONAL_KEY: optional,
        }
        # THE ABSTENTION LIST IN THE EXAMPLE IS EMPTY, AND THAT IS THE POINT.
        #
        # It used to be `[required_abstention_categories[0]]` — the family's FIRST
        # declared abstention category, which for most families is the name of the field
        # the call exists to produce: `row_semantics` for `table_semantics`, `assertions`
        # for `requirement_assertions`, `depicted_entities` for `figure_semantics`,
        # `selected_ids` for `canonical_adjudicate`, `reconciled_items` for
        # `targeted_reconcile`, `entity_mentions` for `passage_enrichment`.
        #
        # MEASURED, first live Qwen3-Next-80B clean probe: 18 of 42 records abstained
        # EXACTLY the category the example demonstrated, and nothing else. Five of five
        # `passage_enrichment` calls abstained `entity_mentions`; five of five
        # `targeted_reconcile` calls abstained `reconciled_items`; four of four
        # `canonical_adjudicate` calls abstained `selected_ids`; the one
        # `table_semantics` call that abstained `row_semantics` is the run's only
        # `semantic_rejection`. `requirement_semantics` abstained `trigger` — the example's
        # category — and the falsifiability check fired `answer_present_but_abstained`,
        # which is this defect caught red-handed: the answer WAS in the evidence.
        #
        # A filled example is a template. The concrete example is what carries the
        # envelope repair (see the note above), and the same force that makes the model
        # copy the SHAPE makes it copy the CONTENT of a list it is shown pre-filled. The
        # abstention vocabulary is not lost by removing it: `describe()` publishes
        # `abstention_categories`, which is rendered in the FIELD REFERENCE block, and the
        # abstention rule is stated in words in the instruction. The model is told what it
        # MAY declare absent; it is no longer shown one already declared absent.
        example[self.abstention_field] = []
        return example

    def unwrap(self, obj: Any) -> tuple[dict[str, Any], Optional[str]]:
        """Canonical envelope -> flat field map. Returns ``(flat, error)``.

        Deterministic and exactly one level deep. There is no recursive search for a
        plausible payload: a shape that is not the canonical envelope is an error with a
        message that names what was found, not a puzzle to be solved. Arbitrary unwrapping
        is how a pipeline ends up silently accepting four shapes and drifting again.
        """
        if not isinstance(obj, dict):
            return {}, "output is not a JSON object"

        rkey, okey = self.ENVELOPE_REQUIRED_KEY, self.ENVELOPE_OPTIONAL_KEY
        has_env = isinstance(obj.get(rkey), dict) or isinstance(obj.get(okey), dict)
        if not has_env:
            found = ", ".join(sorted(obj)[:8]) or "(no keys)"
            return {}, (
                f"response is not the canonical envelope for {self.schema_id}: expected a "
                f"root object with {rkey!r} and {okey!r} sub-objects, found root keys "
                f"[{found}]. The RESPONSE SHAPE block in the prompt shows the exact "
                f"object to return.")

        declared = obj.get("schema_id")
        if declared is not None and declared != self.schema_id:
            return {}, (f"schema_id {declared!r} does not match this family's contract "
                        f"{self.schema_id!r}")

        flat: dict[str, Any] = {}
        for side in (rkey, okey):
            block = obj.get(side)
            if block is None:
                continue
            if not isinstance(block, dict):
                return {}, f"{side!r} must be an object, got {type(block).__name__}"
            for k, v in block.items():
                # A key in both blocks is a contradiction, not a merge decision.
                if k in flat and flat[k] != v:
                    return {}, (f"field {k!r} appears in both {rkey!r} and {okey!r} with "
                                f"different values")
                flat[k] = v

        # The abstention list lives at the ROOT of the envelope. Accept it nested too,
        # because that is a placement slip rather than a different contract, but the
        # example and the instruction both put it at the root.
        for src in (obj, obj.get(rkey) or {}, obj.get(okey) or {}):
            if isinstance(src, dict) and self.abstention_field in src:
                flat.setdefault(self.abstention_field, src[self.abstention_field])
                break
        if "schema_id" in obj:
            flat.setdefault("schema_id", obj["schema_id"])
        return flat, None

    def echoed_keys(self, obj: dict[str, Any]) -> set[str]:
        """Which unknown keys are a verbatim echo of this schema's own descriptor.

        WHY THIS EXISTS. The prompt prints the schema descriptor under the header
        "return this JSON object and nothing else". That descriptor's first key is
        `schema_id`. A model that reads the instruction literally returns an object
        containing `schema_id` — and Qwen2.5-72B does, on 3 of 3 `requirement_semantics`
        calls in the first served smoke batch. The instruction is at fault, not the
        answer.

        Rejecting the envelope for it costs every correctly-extracted field in the same
        response: nine populated keys discarded because of one echoed constant. That is
        the same failure shape as the trailing-punctuation grounding bug, and it is
        equally not worth paying.

        The tolerance is deliberately narrow. A key qualifies only when it is in
        `ECHOABLE_SCHEMA_KEYS` AND its value equals what this family's own descriptor
        would have shown. `schema_id: "some_other_family/1"` is still a hard rejection,
        because that is a model confusing two contracts rather than repeating one.
        """
        described = self.describe()
        return {k for k in self.ECHOABLE_SCHEMA_KEYS
                if k in obj and obj[k] == described.get(k)}

    # --- validation ------------------------------------------------------
    def validate(self, obj: Any) -> None:
        """Raise ``PromptContractError`` unless ``obj`` satisfies this contract.

        Accepts the CANONICAL ENVELOPE and nothing else; see `unwrap`.
        """
        if not isinstance(obj, dict):
            raise PromptContractError("output is not a JSON object")
        obj, unwrap_error = self.unwrap(obj)
        if unwrap_error is not None:
            raise PromptContractError(unwrap_error)
        for key, tname in self.required.items():
            if key not in obj:
                raise PromptContractError(f"missing required field {key!r}")
            if not isinstance(obj[key], _PYTYPES[tname]):
                raise PromptContractError(f"field {key!r} must be {tname}")
            if tname == "str" and not str(obj[key]).strip() and key not in self.enums:
                raise PromptContractError(
                    f"required field {key!r} is empty; use {self.abstention_field!r} "
                    f"to declare that the source does not say")
        for key, tname in self.optional.items():
            if key in obj and not isinstance(obj[key], _PYTYPES[tname]):
                raise PromptContractError(f"optional field {key!r} must be {tname}")
        if not self.allow_unknown_fields:
            extra = sorted(set(obj) - self.all_field_names() - self.echoed_keys(obj))
            if extra:
                raise PromptContractError(
                    f"unknown output field(s) {extra}; this family's contract is closed")
        for key, allowed in self.enums.items():
            if key not in obj:
                continue
            value = obj[key]
            values = value if isinstance(value, list) else [value]
            bad = [v for v in values if v not in allowed]
            if bad:
                raise PromptContractError(
                    f"field {key!r} has value(s) {bad} outside its controlled vocabulary "
                    f"{list(allowed)}")
        for fname, sub in self.item_schemas.items():
            items = obj.get(fname)
            if items is None:
                continue
            if not isinstance(items, list):
                raise PromptContractError(f"field {fname!r} must be a list of objects")
            enums = self.item_enums.get(fname, {})
            for i, it in enumerate(items):
                if not isinstance(it, dict):
                    raise PromptContractError(f"{fname}[{i}] must be an object")
                for k, tn in (sub.get("required") or {}).items():
                    if k not in it:
                        raise PromptContractError(f"{fname}[{i}] missing {k!r}")
                    if not isinstance(it[k], _PYTYPES[tn]):
                        raise PromptContractError(f"{fname}[{i}].{k} must be {tn}")
                    if tn == "str" and not str(it[k]).strip():
                        raise PromptContractError(f"{fname}[{i}].{k} is empty")
                for k, tn in (sub.get("optional") or {}).items():
                    if k in it and not isinstance(it[k], _PYTYPES[tn]):
                        raise PromptContractError(f"{fname}[{i}].{k} must be {tn}")
                if not self.allow_unknown_fields:
                    legal = set(sub.get("required") or {}) | set(sub.get("optional") or {})
                    extra = sorted(set(it) - legal)
                    if extra:
                        raise PromptContractError(
                            f"{fname}[{i}] has unknown field(s) {extra}")
                for k, allowed in enums.items():
                    if k not in it:
                        continue
                    vals = it[k] if isinstance(it[k], list) else [it[k]]
                    bad = [v for v in vals if v not in allowed]
                    if bad:
                        raise PromptContractError(
                            f"{fname}[{i}].{k} has value(s) {bad} outside "
                            f"{list(allowed)}")

    # --- publication ------------------------------------------------------
    def publishable_fields(self) -> tuple[str, ...]:
        """Every field of this contract that can carry a published claim.

        THE ONE SOURCE OF TRUTH. Before this method the publishable key set was a
        hand-maintained dict in the overlay writer (`CLAIM_SUBJECTS`). Measured against
        the live registry it dropped 23 declared schema fields across the 8 families and
        named 5 keys that exist in no schema — four of them typographical variants
        (`error_handling` for `error_behaviour`, `default_value` for `default_semantics`,
        `endpoints_ok` for `endpoint_types_ok`, `failure_paths` for `error_paths`), so the
        real field was dropped twice over: once by omission and once by a name that could
        never match. Deriving the set here makes "a publishable key that exists in no
        schema" structurally impossible rather than a thing a test has to notice.

        The abstention field is excluded: it declares what the source does NOT say, which
        is accounting, not a claim.
        """
        return tuple(sorted(set(self.required) | set(self.optional)))

    # --- item-level validation -------------------------------------------
    def validate_items(self, obj: Any) -> "ItemValidation":
        """Validate field-by-field and item-by-item WITHOUT destroying valid siblings.

        `validate()` above raises on the first violation, and the caller turned any raise
        into `parsed = None`. One malformed list item therefore discarded every correctly
        extracted field in the same response. Measured on the 11,123-call Qwen run: 3,032
        atomic values sat inside 777 envelope-rejected calls, 1,606 of them carrying no
        flag of any kind — and for 135 of the 183 single-item grounding failures the one
        offending item was in a field the publication layer dropped anyway.

        This method keeps what is valid and records what is not, with enough detail to
        re-judge it later: raw value, stage, reason and item index. `validate()` is
        retained unchanged for callers that genuinely want all-or-nothing.
        """
        rej: list[ItemRejection] = []
        if not isinstance(obj, dict):
            return ItemValidation({}, rej, "output is not a JSON object")

        # STEP 0: unwrap the canonical envelope. Everything below operates on the flat
        # field map, exactly as it did before the envelope was pinned — the unwrap is the
        # only new step, and a non-canonical shape stops here with a message that says
        # which shape was found instead of "no field of this contract survived validation",
        # which is what 1,330 calls were told last run while carrying full valid content.
        raw_root = obj
        obj, unwrap_error = self.unwrap(obj)
        if unwrap_error is not None:
            # RECORD WHAT ARRIVED, even when the shape is wrong.
            #
            # A shape failure used to return an empty `ItemValidation`: no clean fields, no
            # rejections, so `parsed` and `schema_rejected_items` were both empty on the
            # record and the only surviving evidence of a 1,330-call cluster was one error
            # string. Retaining the root keys and their values costs nothing and is the
            # difference between "the contract failed" and "the contract failed and here is
            # what the model sent instead" — which is what let the previous run's cause be
            # identified at all, and only because `attempts.jsonl` happened to keep the raw
            # body separately.
            rej.append(ItemRejection(
                "<root>", None, "envelope_shape",
                f"{unwrap_error} — root keys were "
                f"{sorted(raw_root) if isinstance(raw_root, dict) else type(raw_root).__name__}",
                raw_root))
            return ItemValidation({}, rej, unwrap_error)

        clean: dict[str, Any] = {}
        echoed = self.echoed_keys(obj)

        # Unknown top-level keys are dropped, not fatal. A closed contract still means the
        # value cannot publish; it does not have to mean the siblings die with it.
        if not self.allow_unknown_fields:
            for key in sorted(set(obj) - self.all_field_names() - echoed):
                rej.append(ItemRejection(key, None, "unknown_field",
                                         "field is not in this family's closed contract",
                                         obj[key]))

        for key, tname in list(self.required.items()) + list(self.optional.items()):
            required = key in self.required
            if key not in obj:
                if required:
                    rej.append(ItemRejection(key, None, "missing_required_field",
                                             f"required field {key!r} absent", None))
                continue
            value = obj[key]
            if not isinstance(value, _PYTYPES[tname]):
                rej.append(ItemRejection(key, None, "field_type",
                                         f"field {key!r} must be {tname}", value))
                continue
            if tname == "str" and required and not str(value).strip() \
                    and key not in self.enums:
                rej.append(ItemRejection(key, None, "empty_required_string",
                                         f"required field {key!r} is empty", value))
                continue

            # Enum on a LIST field filters element-wise: three legal actors and one
            # illegal one is three publishable actors, not zero.
            if key in self.enums:
                allowed = self.enums[key]
                if isinstance(value, list):
                    good = [v for v in value if v in allowed]
                    for v in (v for v in value if v not in allowed):
                        rej.append(ItemRejection(key, None, "field_enum",
                                                 f"value outside {list(allowed)}", v))
                    if not good:
                        continue
                    value = good
                elif value not in allowed:
                    rej.append(ItemRejection(key, None, "field_enum",
                                             f"value outside {list(allowed)}", value))
                    continue

            if key in self.item_schemas:
                value = self._clean_items(key, value, rej)
                if not value:
                    continue
            clean[key] = value

        if self.abstention_field in obj:
            clean[self.abstention_field] = obj[self.abstention_field]
        for key in echoed:
            clean.setdefault(key, obj[key])

        # An envelope is only lost when nothing at all survived — and a DECLARED
        # ABSTENTION is something surviving, not nothing.
        #
        # Without this, a family whose only required field is a list has no way to say
        # "the source carries no such claim": an empty list plus a full set of declared
        # abstentions was rejected as an empty envelope, so the honest answer and the
        # broken answer were the same failure. `applicability_cue` is exactly that shape,
        # and abstaining is the correct answer for a passage with no applicability cue in
        # it. The abstention field is only counted when the contract DECLARES abstention
        # categories, so this cannot turn a genuinely empty response into a pass for a
        # family that has no abstention concept.
        surviving = any(k in clean for k in self.publishable_fields())
        abstained = bool(self.required_abstention_categories
                         and clean.get(self.abstention_field))
        if not surviving and not abstained:
            return ItemValidation(clean, rej, "no field of this contract survived validation")
        return ItemValidation(clean, rej, None)

    def _clean_items(self, fname: str, items: Any,
                     rej: list["ItemRejection"]) -> list[Any]:
        """Per-item validation for a list-of-objects field. Bad items drop; siblings live."""
        sub = self.item_schemas.get(fname) or {}
        enums = self.item_enums.get(fname, {})
        legal = set(sub.get("required") or {}) | set(sub.get("optional") or {})
        out: list[Any] = []
        for i, it in enumerate(items if isinstance(items, list) else []):
            bad: Optional[str] = None
            if not isinstance(it, dict):
                bad = "item is not an object"
            else:
                for k, tn in (sub.get("required") or {}).items():
                    if k not in it:
                        bad = f"missing {k!r}"
                    elif not isinstance(it[k], _PYTYPES[tn]):
                        bad = f"{k} must be {tn}"
                    elif tn == "str" and not str(it[k]).strip():
                        bad = f"{k} is empty"
                    if bad:
                        break
                if not bad:
                    for k, tn in (sub.get("optional") or {}).items():
                        if k in it and not isinstance(it[k], _PYTYPES[tn]):
                            bad = f"{k} must be {tn}"
                            break
                # UNKNOWN KEYS INSIDE AN ITEM ARE STRIPPED, NOT FATAL TO THE ITEM.
                #
                # MEASURED REASON. `evidential_status` is a legal optional key on
                # `applicability_candidates` and `assertions`, and not on `entity_mentions`.
                # The model, reasonably, used it on all three. Under the old rule that
                # single extra key destroyed the WHOLE item: 1,290 items across the run,
                # including 175 correctly-grounded entity mentions across 44
                # `requirement_assertions` calls — every one of which then reported
                # `entity_mentions` as empty, which is how "the model won't emit entity
                # mentions" became a believed fact about the model.
                #
                # A closed contract still means the extra value cannot publish. It does not
                # have to mean the item's correctly-extracted siblings die with it. The
                # stripped key is recorded with its raw value so the vocabulary gap stays
                # visible rather than being inferred from error strings later.
                if not bad and not self.allow_unknown_fields:
                    extra = sorted(set(it) - legal)
                    if extra:
                        stripped = {k: it[k] for k in extra}
                        it = {k: v for k, v in it.items() if k in legal}
                        for k in extra:
                            rej.append(ItemRejection(
                                f"{fname}[{i}].{k}", i, "unknown_item_field_stripped",
                                f"{k!r} is not in this family's item contract for "
                                f"{fname!r}; the key was dropped and the item kept",
                                stripped[k]))
                if not bad:
                    for k, allowed in enums.items():
                        if k not in it:
                            continue
                        vals = it[k] if isinstance(it[k], list) else [it[k]]
                        outside = [v for v in vals if v not in allowed]
                        if outside:
                            bad = f"{k} has value(s) {outside} outside {list(allowed)}"
                            break
            if bad:
                rej.append(ItemRejection(f"{fname}[{i}]", i, "item_schema", bad, it))
                continue
            out.append(it)
        return out


@dataclass
class ItemRejection:
    """One rejected value, retained in full so it can be re-judged without a new call.

    `raw_value` is the point. The Qwen run rejected 135 occurrences of real ISO actors
    (`SDP client`, `V2GTP entity`, `CSO`, `relying party`, ...) against a three-value
    `actor` enum and kept none of them, so the vocabulary gap could only be reconstructed
    by parsing error strings. A retained raw value is the seed of the alias table.
    """
    field: str
    item_index: Optional[int]
    stage: str
    reason: str
    raw_value: Any

    def to_dict(self) -> dict[str, Any]:
        return {"field": self.field, "item_index": self.item_index, "stage": self.stage,
                "reason": self.reason, "raw_value": self.raw_value}


@dataclass
class ItemValidation:
    clean: dict[str, Any]
    rejections: list[ItemRejection] = field(default_factory=list)
    envelope_error: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.envelope_error is None

    def to_dict(self) -> dict[str, Any]:
        return {"envelope_error": self.envelope_error,
                "rejections": [r.to_dict() for r in self.rejections]}


# ---------------------------------------------------------------------------
# Context policy
# ---------------------------------------------------------------------------

@dataclass
class ContextPolicy:
    """Which context a family may see, how much, and what is dropped first.

    Overlap is SEMANTIC, not a fixed text window: a neighbour is admitted because it is
    the previous/next block *in the same section*, the parent section title, or a record
    the primary evidence *explicitly references* — never because it happens to be nearby.
    """
    allowed_neighbour_labels: tuple[str, ...] = ()
    max_neighbours: int = 0
    neighbour_preview_chars: int = 400
    include_parent_section_title: bool = False
    include_section_intro: bool = False
    require_referenced_requirement_bodies: bool = False
    include_fsm_authority: bool = False
    require_fsm_authority: bool = False
    include_candidates: bool = False
    max_candidates: int = 0
    include_derived_context: bool = False
    cross_section_neighbours_allowed: bool = False
    # Neighbour labels that `never_drop` protects. Without naming them, the budget loop
    # would drop a table header or a referenced requirement body — the two pieces of
    # context whose absence makes the extraction impossible.
    protected_neighbour_labels: tuple[str, ...] = ()
    # Order in which context is removed when the budget is exceeded.
    drop_order: tuple[str, ...] = (
        "distant_neighbour_context", "low_priority_derived_context",
        "excess_candidate_descriptions", "duplicate_evidence")
    # Never removed, at any budget.
    never_drop: tuple[str, ...] = (
        "primary_evidence", "table_headers_for_a_row",
        "referenced_requirement_bodies_for_transition_semantics",
        "legal_output_vocabularies", "source_ids_and_provenance")
    rationale: str = ""

    def describe(self) -> dict[str, Any]:
        return {
            "allowed_neighbour_labels": list(self.allowed_neighbour_labels),
            "max_neighbours": self.max_neighbours,
            "neighbour_preview_chars": self.neighbour_preview_chars,
            "include_parent_section_title": self.include_parent_section_title,
            "include_section_intro": self.include_section_intro,
            "require_referenced_requirement_bodies":
                self.require_referenced_requirement_bodies,
            "include_fsm_authority": self.include_fsm_authority,
            "require_fsm_authority": self.require_fsm_authority,
            "include_candidates": self.include_candidates,
            "max_candidates": self.max_candidates,
            "include_derived_context": self.include_derived_context,
            "cross_section_neighbours_allowed": self.cross_section_neighbours_allowed,
            "protected_neighbour_labels": list(self.protected_neighbour_labels),
            "drop_order": list(self.drop_order),
            "never_drop": list(self.never_drop),
            "rationale": self.rationale,
        }


# ---------------------------------------------------------------------------
# Size budget
# ---------------------------------------------------------------------------

# No tokenizer for the target model is available in this environment, so the estimate is
# a LABELLED character ratio, never presented as a token count.
CHARS_PER_TOKEN_ESTIMATE = 3.6

# The input allowance for a rendered prompt. Every family is measured against the SAME
# ceiling, because the ceiling is a property of the deployment, not of the family.
#
# The earlier per-family character budgets were argued from packet composition and were
# right for prose families, but the 4,000-character table budget was an artificial limit
# that forced the two Annex tables into `context_too_large` and would have forced row
# bounding on the rest. Tables and figures are now sent COMPLETE, so the budget that
# matters is the one the endpoint actually has.
#
# NOTHING HERE DECIDES `context_too_large` ANY MORE. `packets.decide_context()` does,
# in tokens, against `cfg.llm.input_ceiling_for(family)` and `cfg.llm.max_context_tokens`.
#
# MEASURED REASON. `INPUT_TOKEN_ALLOWANCE` used to be 10,000, and
# `RENDERED_INPUT_MAX_CHARS` was derived from it as 10,000 * 3.6 = 36,000. In the
# 9,231-call run three `table_semantics` packets rendered at 36,736 and 37,341 characters
# and were blocked as `context_too_large` by that CHARACTER gate — while the configured
# TOKEN ceiling was 16,384 and their real size is ~12.8k tokens. The arithmetic that
# should have decided them is 12,832 + 6,144 output + 1,024 margin = 20,000 <= 24,000.
# A constant nobody had looked at in months overrode the deployment configuration.
#
# The character figure is retained ONLY as a packet-composition hint and is set far above
# anything the 24,000-token window can hold (24,000 * 2.5, against a densest observed 2.91
# chars/token), so it can never bind again. Do not re-derive it from a token allowance.
DEFAULT_INPUT_TOKEN_CEILING = 16_384   # fallback only; cfg.llm.input_ceiling_for() wins
RESERVED_OUTPUT_TOKENS = 2_048         # fallback only; cfg.llm.output_tokens_for() wins
RENDERED_INPUT_MAX_CHARS = 60_000      # composition hint, NOT a ceiling

#: Retained under the old name so existing imports keep resolving, but it is no longer an
#: "allowance" — it is the fallback input ceiling used when a caller forgets to pass one.
INPUT_TOKEN_ALLOWANCE = DEFAULT_INPUT_TOKEN_CEILING

TOKEN_ESTIMATE_BASIS = (
    f"characters / {CHARS_PER_TOKEN_ESTIMATE} — a labelled estimate. No tokenizer for "
    f"the target model is installed in this environment, so this is NOT a token count. "
    f"Swap in the real tokenizer before quoting a token figure.")


@dataclass
class SizeBudget:
    """Two different ceilings, and they answer two different questions.

    The per-section ``*_max_chars`` figures are a COMPOSITION policy: they decide what
    optional context gets dropped first when a packet is crowded. ``rendered_input_max_chars``
    is the DEPLOYMENT ceiling: the fully rendered prompt — instruction, metadata, every
    evidence section, the response schema and the vocabularies — against the endpoint's
    input allowance. Only the second one decides ``context_too_large``, because only the
    second one is what the model actually receives.

    Measuring the evidence sections alone understated a packet by everything the renderer
    adds, which for a small unit is most of the prompt.
    """
    primary_max_chars: int
    total_max_chars: int
    neighbour_max_chars: int = 0
    linked_max_chars: int = 0
    fsm_max_chars: int = 0
    candidate_max_chars: int = 0
    derived_max_chars: int = 0
    #: COMPOSITION HINT, NOT A CEILING. See the note on RENDERED_INPUT_MAX_CHARS: a
    #: character figure derived from a stale token allowance blocked three real packets
    #: that the configured token ceiling admits comfortably. `packets.decide_context()`
    #: decides, in tokens.
    rendered_input_max_chars: int = RENDERED_INPUT_MAX_CHARS
    #: Fallback only. The authority is `cfg.llm.output_tokens_for(family)`, which reads
    #: `phase2.llm.family_max_output_tokens`. A dataclass default here used to be the
    #: value that reached the wire (1,500), regardless of what the deployment was set to.
    reserved_output_tokens: int = RESERVED_OUTPUT_TOKENS

    def describe(self) -> dict[str, Any]:
        return {
            "primary_max_chars": self.primary_max_chars,
            "neighbour_max_chars": self.neighbour_max_chars,
            "linked_max_chars": self.linked_max_chars,
            "fsm_max_chars": self.fsm_max_chars,
            "candidate_max_chars": self.candidate_max_chars,
            "derived_max_chars": self.derived_max_chars,
            "total_max_chars": self.total_max_chars,
            "rendered_input_max_chars": self.rendered_input_max_chars,
            "rendered_input_max_chars_is": "a packet-composition hint, not a ceiling",
            "reserved_output_tokens": self.reserved_output_tokens,
            "estimated_total_tokens_basis": TOKEN_ESTIMATE_BASIS,
            "ceiling_that_decides_context_too_large": (
                "input_ceiling_exceeded / context_reservation_exceeded, decided in TOKENS "
                "by packets.decide_context() against cfg.llm.input_ceiling_for(family) and "
                "cfg.llm.max_context_tokens"),
        }


def estimate_tokens(n_chars: int) -> int:
    return int(round(n_chars / CHARS_PER_TOKEN_ESTIMATE))


# ---------------------------------------------------------------------------
# Grounding rule
# ---------------------------------------------------------------------------

@dataclass
class GroundingRule:
    """Which output fields must be verbatim-grounded, and against what."""
    token_grounded_fields: tuple[str, ...] = ()
    quote_grounded_item_fields: tuple[tuple[str, str], ...] = ()   # (list_field, quote_key)
    ungrounded_routing_fields: tuple[str, ...] = ()
    # Sections a quote may resolve against. A quote resolving ONLY into a neighbour or a
    # derived summary is not evidence and must be labelled as such.
    groundable_sections: tuple[str, ...] = (SECTION_PRIMARY,)
    derived_context_can_ground: bool = False

    def describe(self) -> dict[str, Any]:
        return {
            "token_grounded_fields": list(self.token_grounded_fields),
            "quote_grounded_item_fields": [list(p) for p in self.quote_grounded_item_fields],
            "ungrounded_routing_fields": list(self.ungrounded_routing_fields),
            "groundable_sections": list(self.groundable_sections),
            "derived_context_can_ground": self.derived_context_can_ground,
        }


# ---------------------------------------------------------------------------
# Family spec
# ---------------------------------------------------------------------------

@dataclass
class PromptFamilySpec:
    name: str
    version: str
    layer: int
    kind: str                        # generation | verification | synthesis
    semantic_task: str               # the ONE task; no family shares this sentence
    applies_to: tuple[str, ...]
    input_evidence_schemas: tuple[str, ...]
    required_metadata: tuple[str, ...]
    system: str
    instruction: str
    output: OutputContract
    context: ContextPolicy
    budget: SizeBudget
    grounding: GroundingRule
    abstention_behaviour: str
    # A family with more than one input shape cannot have one metadata contract: a process
    # record has no `state_label` and a stage card has no `stage_ids`. The common set stays
    # in `required_metadata`; anything shape-specific goes here and is checked against the
    # packet's declared `input_schema`. Defaulted, so it sits last in the dataclass.
    required_metadata_by_input_schema: dict[str, tuple[str, ...]] = field(
        default_factory=dict)

    #: Is abstention the EXPECTED outcome for this family by default?
    #:
    #: Until now `abstention_is_expected` was derived from one signal — an empty primary
    #: evidence body. That is right for extraction families: a requirement WITH a body
    #: that yields nothing is worth flagging. It is wrong for a LAST-RESORT family.
    #:
    #: `applicability_cue` is only ever invoked on a unit whose applicability the
    #: deterministic resolver already failed to settle, and its own system prompt orders
    #: absence to stay UNKNOWN. "No cue in this passage" is therefore the normal, correct
    #: answer, not an anomaly. With 4,276 planned `applicability_cue` calls in a full run,
    #: classifying that answer as `unexpected_abstention` would bury the accounting in
    #: thousands of false alarms and hide the abstentions that DO matter.
    #:
    #: This does not make the family unfalsifiable: the SECONDARY reason
    #: `answer_present_but_abstained` still fires when a cue was visibly present and the
    #: model abstained anyway, which is the failure this label is meant to catch.
    abstention_is_expected_by_default: bool = False
    abstention_default_reason: str = ""

    @property
    def family_key(self) -> str:
        return f"{self.name}@{self.version}"

    def content_digest(self) -> str:
        payload = json.dumps({
            "system": self.system, "instruction": self.instruction,
            "semantic_task": self.semantic_task,
            "output": self.output.describe(), "context": self.context.describe(),
            "budget": self.budget.describe(), "grounding": self.grounding.describe(),
            "required_metadata": list(self.required_metadata),
            "required_metadata_by_input_schema": {
                k: list(v) for k, v in sorted(
                    self.required_metadata_by_input_schema.items())},
            "input_evidence_schemas": list(self.input_evidence_schemas),
            # The abstention EXPECTATION is part of the family contract: it decides
            # whether a given response is scored `expected_abstention` or
            # `unexpected_abstention`, which is a reported result. It is included here so
            # a change to it moves the family fingerprint and is visible in
            # `phase2_prompt_contracts.json`.
            #
            # It is deliberately NOT part of `request_digest` (`render.request_digest`,
            # which hashes system + user). The rendered prompt bytes do not change, so a
            # previously cached response is still a valid response to the identical
            # question — only its INTERPRETATION changed. Invalidating the cache here
            # would discard sound work for an accounting-policy change.
            "abstention_is_expected_by_default": self.abstention_is_expected_by_default,
        }, sort_keys=True)
        return hashlib.sha256(payload.encode()).hexdigest()[:16]

    def describe(self) -> dict[str, Any]:
        return {
            "name": self.name, "version": self.version, "layer": self.layer,
            "kind": self.kind, "semantic_task": self.semantic_task,
            "applies_to": list(self.applies_to),
            "input_evidence_schemas": list(self.input_evidence_schemas),
            "required_metadata": list(self.required_metadata),
            "required_metadata_by_input_schema": {
                k: list(v) for k, v in sorted(
                    self.required_metadata_by_input_schema.items())},
            "response_schema": self.output.describe(),
            "context_policy": self.context.describe(),
            "size_budget": self.budget.describe(),
            "grounding": self.grounding.describe(),
            "abstention_behaviour": self.abstention_behaviour,
            "abstention_is_expected_by_default": self.abstention_is_expected_by_default,
            "abstention_default_reason": self.abstention_default_reason,
            "enum_fields_enforced": self.output.enum_fields_enforced,
            "content_digest": self.content_digest(),
        }


# ============================================================================
#  phase_2.prompting.semantics_schema
# ============================================================================
# Package B — what a semantic item IS, and the two gates that cannot be delegated.
#
# THREE THINGS LIVE HERE
# ----------------------
# 1. **The evidential taxonomy** — nine states that replace a single `unknown`, each with a
#    named assigner and a publishability rule, so a negative outcome is falsifiable rather
#    than decorative.
# 2. **The grounding classes** — what a claim is allowed to rest on.
# 3. **Two deterministic gates** — modality preservation and numeric grounding. Both are
#    token-level checks over text the pipeline already holds. Neither needs a model, and
#    using a model for either would be slower, dearer and less reliable.
#
# WHY THE GATES ARE HERE AND NOT IN A CRITIC PROMPT
# --------------------------------------------------
# Measured on the 11,123-call Qwen run, joining published summaries to Phase 1 source text at
# a 100% join rate (n = 3,203 accepted `passage_enrichment` summaries):
#
# | drift | count | rate |
# |---|---|---|
# | source says `shall`, summary says `should` | 274 | 8.55% |
# | source says `shall`, summary says `must` | 476 | 14.86% |
# | any modal absent from the source | 804 | 25.10% |
# | model invented `shall` | **0** | 0.00% |
#
# Drift is strictly a SOFTENING direction, it is systematic, and the family that produced it
# is the one that declares `token_grounded_fields=()` — it had the highest yield in the run
# precisely because nothing validated it. A deterministic comparison catches all of it.
#
# The assertion and condition dataclasses are the schema Pass 2 families emit. They are
# deliberately LIST-shaped: one requirement routinely carries an obligation, a condition, an
# exception, an error action, a timing constraint and a postcondition, and a singular schema
# teaches the model to return one of them.
# ----------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# 1. Evidential status — the nine states that replace `unknown`
# ---------------------------------------------------------------------------

#: state -> (assigner, publishable, retains_raw_value, needs_reconciliation)
#: THREE of these are assigned by the VALIDATOR, not the model. That is what makes the
#: taxonomy auditable: the model cannot mark its own homework as `conflicting`.
EVIDENTIAL_STATUS: dict[str, dict[str, Any]] = {
    "stated": {
        "assigner": "model", "publishable": True, "retains_raw": False,
        "needs_reconciliation": False,
        "rule": "a verbatim quote from PRIMARY evidence supports it"},
    "inferred_from_explicit_evidence": {
        "assigner": "model", "publishable": True, "retains_raw": False,
        "needs_reconciliation": False,
        "rule": "quotes exist and the claim is a composition of them; never a guess"},
    "not_stated": {
        "assigner": "model", "publishable": True, "retains_raw": False,
        "needs_reconciliation": False,
        "rule": "asserts absence; the field must be answerable in principle"},
    "not_applicable": {
        "assigner": "model", "publishable": True, "retains_raw": False,
        "needs_reconciliation": False,
        "rule": "the field does not apply to this unit type"},
    "unresolved": {
        "assigner": "model", "publishable": False, "retains_raw": True,
        "needs_reconciliation": True,
        "rule": "evidence exists but is ambiguous; MUST carry the competing readings"},
    "conflicting": {
        "assigner": "validator", "publishable": False, "retains_raw": True,
        "needs_reconciliation": True,
        "rule": "two accepted items on the same subject disagree"},
    "insufficient_packet_context": {
        "assigner": "validator", "publishable": False, "retains_raw": True,
        "needs_reconciliation": True,
        "rule": "the model cited an id that is not present in the packet"},
    "model_abstention": {
        "assigner": "model", "publishable": False, "retains_raw": False,
        "needs_reconciliation": False,
        "rule": "explicit abstention carrying a category"},
    "schema_rejected": {
        "assigner": "validator", "publishable": False, "retains_raw": True,
        "needs_reconciliation": True,
        "rule": "the item failed validation; the raw value is ALWAYS retained"},
}
EVIDENTIAL_STATES = tuple(EVIDENTIAL_STATUS)
PUBLISHABLE_STATES = frozenset(
    s for s, m in EVIDENTIAL_STATUS.items() if m["publishable"])

# ---------------------------------------------------------------------------
# 2. Grounding classes
# ---------------------------------------------------------------------------

GROUNDING_PRIMARY = "primary"
GROUNDING_LINKED = "linked_entity"          # stored as `linked_entity:<id>`
GROUNDING_CONTEXT_ONLY = "context_only"
GROUNDING_NONE = "none"
GROUNDING_CLASSES = (GROUNDING_PRIMARY, GROUNDING_LINKED,
                     GROUNDING_CONTEXT_ONLY, GROUNDING_NONE)


def grounding_may_publish(grounding_class: str) -> bool:
    """`context_only` and `none` never publish as a claim of the primary unit.

    A structural marker (`[TABLE OCCURS HERE] ...`) is CONTEXT. It tells the model an
    artifact sits at that position; it is not evidence about that artifact's contents.
    """
    g = str(grounding_class or "")
    return g == GROUNDING_PRIMARY or g.startswith(GROUNDING_LINKED + ":")


# ---------------------------------------------------------------------------
# 3. Closed vocabularies — ONLY for genuinely closed fields
# ---------------------------------------------------------------------------
# Everything absent from this module is OPEN: actor, entity, concept, mechanism, process,
# action, object, certificate name, environment label, and every applicability dimension
# KEY and VALUE. Measured: 291 of 327 schema failures in the Qwen run were enum rejections
# of real ISO terms (`SDP client` 27, `V2GTP entity` 13, `CSO` 11, `relying party` 9 ...),
# and a larger model emits MORE of them, not fewer.

MODALITY = ("shall", "shall_not", "should", "should_not", "may", "may_not",
            "informative", "non_normative_or_unspecified")
POLARITY = ("affirmative", "negative")
CONDITION_OPERATOR = ("equals", "not_equals", "greater_than", "less_than", "gte", "lte",
                      "in", "not_in", "exists", "not_exists", "is_true", "is_false",
                      "matches", "unresolved")
CONDITION_VALUE_TYPE = ("enum_member", "number", "boolean", "entity_ref", "duration",
                        "free_text", "unresolved")
CONDITION_SCOPE = ("precondition", "guard", "exception", "postcondition", "applicability")
EXTRACTION_CONFIDENCE = ("high", "medium", "low")

#: The normative force each modality carries. Comparing RANKS is what makes
#: "shall -> should" detectable as a weakening rather than merely a difference.
#: BOTH spellings are present deliberately. `modals_in` returns the SURFACE form, which is
#: space-separated (`"shall not"`), while the `MODALITY` enum uses underscores
#: (`shall_not`). A table keyed only on the enum spelling silently gave every negated
#: modal rank 0, so `shall not` -> `should not` — a real weakening — was classified as a
#: same-strength substitution, and a `may not` -> `shall not` strengthening would not have
#: been detected at all. Negated forms carry the same normative force as their positive
#: counterpart; the polarity is a separate axis and is recorded separately.
MODAL_RANK = {"shall": 3, "shall not": 3, "shall_not": 3,
              "must": 3, "must not": 3, "must_not": 3, "required": 3,
              "should": 2, "should not": 2, "should_not": 2,
              "recommended": 2, "ought": 2,
              "may": 1, "may not": 1, "may_not": 1,
              "can": 1, "might": 1, "optional": 1}

#: Surface forms scanned in generated text. `must` is included deliberately: it is not an
#: ISO 15118-20 modal verb at all, and it was the single largest drift class (476 cases),
#: so treating it as equivalent to `shall` would hide the biggest finding.
_MODAL_SURFACE = ("shall not", "shall", "should not", "should", "must not", "must",
                  "may not", "may", "required", "recommended", "optional", "can", "might")
_MODAL_RE = re.compile(r"\b(" + "|".join(m.replace(" ", r"\s+") for m in _MODAL_SURFACE)
                       + r")\b", re.IGNORECASE)


def modals_in(text: str) -> set[str]:
    """Every modal surface form present, normalised to a single space, lowercased."""
    return {re.sub(r"\s+", " ", m.group(1)).lower()
            for m in _MODAL_RE.finditer(str(text or ""))}


@dataclass
class ModalityFinding:
    generated_modal: str
    strongest_source_modal: Optional[str]
    kind: str            # weakened | strengthened | unsourced | substituted
    field: str

    def to_dict(self) -> dict[str, Any]:
        return {"field": self.field, "generated_modal": self.generated_modal,
                "strongest_source_modal": self.strongest_source_modal,
                "kind": self.kind,
                "reason": f"modality_{self.kind}_relative_to_primary_evidence"}


def check_modality_preserved(generated: str, source_text: str, *,
                             field_name: str = "summary") -> list[ModalityFinding]:
    """Every modal in generated text must be attested by the source, at its own strength.

    Four distinguishable defects, because they have different causes and different fixes:

    * ``weakened``    — source `shall`, generated `should`. 274 measured.
    * ``strengthened``— source `may`, generated `shall`. 0 measured; still checked, because
      an unchecked direction is an unmeasured direction.
    * ``substituted`` — same strength, different word the source never used: `must` for
      `shall`. 476 measured, and the largest class nobody had counted.
    * ``unsourced``   — a modal in generated text where the source carries none at all.
    """
    gen, src = modals_in(generated), modals_in(source_text)
    if not gen:
        return []
    out: list[ModalityFinding] = []
    src_rank = max((MODAL_RANK.get(m, 0) for m in src), default=0)
    strongest = max(src, key=lambda m: MODAL_RANK.get(m, 0)) if src else None
    for g in sorted(gen):
        if g in src:
            continue                       # attested verbatim: nothing to say
        g_rank = MODAL_RANK.get(g, 0)
        if not src:
            kind = "unsourced"
        elif g_rank < src_rank:
            kind = "weakened"
        elif g_rank > src_rank:
            kind = "strengthened"
        else:
            kind = "substituted"
        out.append(ModalityFinding(g, strongest, kind, field_name))
    return out


# ---------------------------------------------------------------------------
# 4. Numeric grounding
# ---------------------------------------------------------------------------

#: Numbers that carry meaning. Deliberately NOT matching a bare digit inside an identifier
#: (`V2G20-2117`, `table:48`) — those are ids, and treating an id as a value would make the
#: gate fire on every correct citation, which is how a gate gets disabled.
#:
#: A DOTTED RUN IS ONE TOKEN. `8.3.5.3` matches whole, not as `8`, `3`, `5`, `3`.
#:
#: TRAILING `.` IS SENTENCE PUNCTUATION, NOT PART OF THE NUMBER. The first version of this
#: pattern excluded a following `.` outright, which meant a number ending a sentence
#: ("...updated by IETF RFC 6946.") did not match in the SOURCE while the same number
#: mid-sentence matched in the generated text — so the gate reported 100 ungrounded numbers
#: on the real run, and every one was a false positive on an RFC number the source did
#: carry. This repo had already learned exactly this lesson once, for identifier grounding
#: (`render.py`, `_TRAILING_PUNCT`); the trailing-`.` rule belongs in both places.
#: The `(?:\.\d+)*` run is greedy, so any `.` left over is punctuation by construction.
_NUM_RE = re.compile(r"(?<![A-Za-z0-9_:.\-])(\d+(?:\.\d+)*)(?![A-Za-z0-9_\-])")


#: A number directly after an ALL-CAPS acronym is part of an IDENTIFIER, not a value:
#: `TPM 2.0`, `TLS 1.3`, `RFC 6066`, `SHA 256`. This is a GENERIC LEXICAL rule — an
#: uppercase run of two or more letters — not a curated technology list, so it stays on the
#: right side of the "no hardcoded ISO vocabulary in deterministic code" constraint.
#:
#: MEASURED on the real run: this removes 17 of 40 findings, all of them `TPM 2.0`, and
#: leaves 23 genuine ones — including a summary asserting `512 bytes` where the source
#: writes `$ 2^{9} $ bytes`, which is precisely the silent normalisation the gate exists
#: to catch.
_ACRONYM_BEFORE = re.compile(r"\b[A-Z][A-Z0-9]{1,}\s*$")


def numbers_in(text: str) -> list[str]:
    s = str(text or "")
    out = []
    for m in _NUM_RE.finditer(s):
        if _ACRONYM_BEFORE.search(s[max(0, m.start() - 12):m.start()]):
            continue                        # identifier, not a value
        out.append(m.group(1))
    return out


def _numeric_forms(n: str) -> set[str]:
    """`5` and `5.0` are the same number; `0.50` and `.5` are too."""
    forms = {n}
    try:
        f = float(n)
    except ValueError:
        return forms
    forms.add(repr(f))
    if f.is_integer():
        forms.add(str(int(f)))
        forms.add(f"{int(f)}.0")
    forms.add(f"{f:g}")
    return forms


def check_numeric_grounding(generated: str, admissible_text: str, *,
                            field_name: str = "summary") -> list[dict[str, Any]]:
    """Every number written into generated text must occur in admissible evidence.

    This is the gate that stops a generated table summary from inventing, rounding or
    normalising a source cell. Exact values are deterministic source data; a summary is a
    routing aid and is never citable, so a number it carries that the source does not is
    either a hallucination or a silent unit conversion, and both are publication defects.
    """
    src = set()
    for n in numbers_in(admissible_text):
        src |= _numeric_forms(n)
    out = []
    for n in numbers_in(generated):
        if _numeric_forms(n) & src:
            continue
        out.append({"field": field_name, "value": n,
                    "reason": "generated_number_absent_from_primary_evidence"})
    return out


# ---------------------------------------------------------------------------
# 5. The atomic assertion and the structured condition
# ---------------------------------------------------------------------------

@dataclass
class Evidence:
    source_unit_id: str
    quote: Optional[str] = None
    grounding_class: str = GROUNDING_PRIMARY

    def to_dict(self) -> dict[str, Any]:
        return {"source_unit_id": self.source_unit_id, "quote": self.quote,
                "grounding_class": self.grounding_class}


@dataclass
class StructuredCondition:
    """A condition decomposed into `(subject, operator, value)` — or declared unresolved.

    `original_text` is retained ALWAYS, structured or not. Recording a condition you could
    not decompose is a success; omitting it is a failure. Without this, "which requirements
    apply when `EVSEProcessing == Ongoing`?" is a text search rather than a graph query,
    and that is the class of question the hierarchy exists to answer.
    """
    original_text: str
    subject: Optional[str] = None
    canonical_subject_id: Optional[str] = None
    operator: str = "unresolved"
    value: Any = None
    value_type: str = "unresolved"
    unit: Optional[str] = None
    polarity: str = "affirmative"
    scope: str = "precondition"
    evidence: list[Evidence] = field(default_factory=list)
    evidential_status: str = "stated"

    def to_dict(self) -> dict[str, Any]:
        return {"original_text": self.original_text, "subject": self.subject,
                "canonical_subject_id": self.canonical_subject_id,
                "operator": self.operator, "value": self.value,
                "value_type": self.value_type, "unit": self.unit,
                "polarity": self.polarity, "scope": self.scope,
                "evidential_status": self.evidential_status,
                "evidence": [e.to_dict() for e in self.evidence]}

    @property
    def is_structured(self) -> bool:
        return self.operator != "unresolved" and self.value_type != "unresolved"


@dataclass
class AtomicAssertion:
    """One normative statement. A source unit yields MANY; the schema is a list.

    Instructed explicitly in the family prompt: a requirement typically yields 3-6 and
    emitting one is usually an error. A mean of 1.0 assertions per requirement in the pilot
    means the schema is being read as single-valued and the family has failed.
    """
    assertion_id: str
    source_unit_id: str
    action: str
    modality: str = "non_normative_or_unspecified"
    polarity: str = "affirmative"
    actor: Optional[str] = None
    canonical_actor_id: Optional[str] = None
    obj: Optional[str] = None
    canonical_object_id: Optional[str] = None
    conditions: list[StructuredCondition] = field(default_factory=list)
    exceptions: list[StructuredCondition] = field(default_factory=list)
    preconditions: list[StructuredCondition] = field(default_factory=list)
    postconditions: list[StructuredCondition] = field(default_factory=list)
    timing: Optional[dict[str, Any]] = None
    ordering: Optional[dict[str, Any]] = None
    applicability: list[dict[str, Any]] = field(default_factory=list)
    evidence: list[Evidence] = field(default_factory=list)
    evidential_status: str = "stated"
    extraction_confidence: str = "medium"

    def to_dict(self) -> dict[str, Any]:
        return {
            "assertion_id": self.assertion_id, "source_unit_id": self.source_unit_id,
            "actor": self.actor, "canonical_actor_id": self.canonical_actor_id,
            "modality": self.modality, "polarity": self.polarity, "action": self.action,
            "object": self.obj, "canonical_object_id": self.canonical_object_id,
            "conditions": [c.to_dict() for c in self.conditions],
            "exceptions": [c.to_dict() for c in self.exceptions],
            "preconditions": [c.to_dict() for c in self.preconditions],
            "postconditions": [c.to_dict() for c in self.postconditions],
            "timing": self.timing, "ordering": self.ordering,
            "applicability": self.applicability,
            "evidence": [e.to_dict() for e in self.evidence],
            "evidential_status": self.evidential_status,
            "extraction_confidence": self.extraction_confidence,
        }

    @property
    def may_publish(self) -> bool:
        return (self.evidential_status in PUBLISHABLE_STATES
                and any(grounding_may_publish(e.grounding_class) for e in self.evidence))


def assertion_id_for(source_unit_id: str, ordinal: int) -> str:
    """Deterministic, so a rebuild does not renumber every assertion in the graph."""
    import hashlib
    h = hashlib.sha256(f"{source_unit_id}|{ordinal}".encode()).hexdigest()[:16]
    return f"assertion:{h}"


# ---------------------------------------------------------------------------
# 6. Applicability — OPEN dimension AND open value
# ---------------------------------------------------------------------------

@dataclass
class ApplicabilityCandidate:
    """An inferred scope, published as a CANDIDATE with evidence. Never a fact.

    USER DECISION 2026-07-30: applicability must not be confined to the four FSM modes.
    Parent and grandparent section titles carry real classifying signal, and the 235B is
    asked to use it. Both the dimension KEY and the VALUE are open strings — the closed
    5-dimension vocabulary is exactly what rejected 291 correct extractions.

    THREE AUTHORITY TIERS, kept apart deliberately:
      1. the four FSM modes  — deterministic, exact, authoritative (`mode:*` nodes)
      2. section-ancestry signals — deterministic candidates
      3. THIS — LLM-inferred candidates, open-world, evidence-linked, never authoritative

    Phase 3 trims. Phase 4 reads only `effective_value` from applicability and never
    `candidates`, so a candidate cannot manufacture mode signal downstream.
    """
    dimension: str
    value: str
    evidence: list[Evidence] = field(default_factory=list)
    evidential_status: str = "inferred_from_explicit_evidence"
    derived_from: str = "llm_inference"     # llm_inference | section_ancestry | fsm_mode
    confidence: str = "medium"

    def to_dict(self) -> dict[str, Any]:
        return {"dimension": self.dimension, "value": self.value,
                "evidential_status": self.evidential_status,
                "derived_from": self.derived_from, "confidence": self.confidence,
                "authoritative": self.derived_from == "fsm_mode",
                "evidence": [e.to_dict() for e in self.evidence]}


# ============================================================================
#  phase_2.prompting.open_semantics
# ============================================================================
# Package F — the OPEN item shapes every semantic-enrichment family shares.
#
# WHAT THIS IS, AND WHAT IT DELIBERATELY IS NOT
# ---------------------------------------------
# This module is a **shape** library, not a task library. Package F adds seven families that
# all have to emit the same *kinds* of item — an entity mention, an atomic assertion, a
# structured condition, an applicability candidate, a relation proposal, a hierarchy
# candidate — and if each family spelled those out for itself the seven copies would drift
# exactly the way ``prompting.contracts.APPLICABILITY_DIMENSION_VALUES`` and
# ``p2core.contracts.APPLICABILITY_DIMENSION_DOMAIN`` drifted (Package C found them silently
# disagreeing about ACDP). One definition, seven users.
#
# It supplies **no** ``semantic_task``, ``system`` or ``instruction``. Those stay per-family,
# which is what ``registry.specialisation_report`` checks: sharing an item shape is not
# sharing a prompt.
#
# THE OPEN-WORLD RULE
# -------------------
# Measured on the 11,123-call Qwen run: **291 of 327 schema failures were enum rejections of
# real ISO terms** — ``SDP client`` 27, ``V2GTP entity`` 13, ``CSO`` 11, ``relying party`` 9.
# A bigger model emits more of them, not fewer. So in this module:
#
# * ``actor``, ``action``, ``object``, ``entity``, ``concept``, ``mechanism``, ``process``,
#   every applicability **dimension key** and every applicability **value** are OPEN strings;
# * only fields whose vocabulary is a property of *this pipeline* rather than of ISO are
#   closed — modality, polarity, condition operator, evidential status, grounding class,
#   support type, candidate type.
#
# A closed vocabulary is legitimate exactly when the code, not the corpus, owns the meaning.
#
# VALIDATOR-OWNED FIELDS ARE NOT IN ANY MODEL SCHEMA
# --------------------------------------------------
# ``EVIDENTIAL_STATUS`` names an ``assigner`` for each of its nine states, and three of them
# are the validator's. :data:`MODEL_ASSIGNABLE_EVIDENTIAL_STATES` is derived from that table
# rather than re-typed, so a model can never mark its own output ``conflicting``,
# ``schema_rejected`` or ``insufficient_packet_context`` — the three states whose whole
# purpose is to be an independent judgement.
#
# ``grounding_class`` is the same argument one step further: the model does not know which
# packet ZONE its quote landed in, and asking it to guess would make the CONTEXT-cannot-ground
# rule advisory. The model emits a quote; :func:`stamp_grounding_class` resolves the zone from
# ``evidence_zones.admissible_evidence`` and stamps the class. Same function, same answer, for
# every family.
# ----------------------------------------------------------------------------

#: The Package F contract version. Bumped whenever ANY shape below changes, because every
#: family that embeds a shape embeds this version through its own `content_digest`.
OPEN_SEMANTICS_VERSION = "p2-open-1"

# ---------------------------------------------------------------------------
# 1. Closed vocabularies that belong to THIS pipeline
# ---------------------------------------------------------------------------

#: DERIVED from `EVIDENTIAL_STATUS`, never re-typed. A state whose declared assigner is the
#: validator must not appear in a prompt: `conflicting` means "two accepted items disagree",
#: which one call cannot observe, and `schema_rejected` is the validator's own verdict on
#: the call. Offering them would let a model pre-empt a check that exists to be independent.
MODEL_ASSIGNABLE_EVIDENTIAL_STATES: tuple[str, ...] = tuple(
    sorted(s for s, m in EVIDENTIAL_STATUS.items() if m["assigner"] == "model"))
VALIDATOR_ASSIGNED_EVIDENTIAL_STATES: tuple[str, ...] = tuple(
    sorted(s for s, m in EVIDENTIAL_STATUS.items() if m["assigner"] == "validator"))

#: How the source ROLE of the enriching unit constrains what its output may become.
#: This is the mechanism behind "a NOTE never becomes a requirement" — it is enforced by
#: the validator from the unit's Phase 1 `discourse_role`, not by asking the model nicely.
AUTHORITY_CLASSES = ("normative", "definitional", "informative", "illustrative",
                     "structural", "derived")

#: Phase 1 discourse role -> the authority class of everything extracted from it.
#: Phase 1 owns the left column (it is a frozen `phase1-v4` field); Phase 2 owns the right.
ROLE_AUTHORITY: dict[str, str] = {
    "normative": "normative",
    "requirement_body": "normative",
    "definition_entry": "definitional",
    "ordinary_prose": "informative",
    "note": "informative",
    "note_unresolved": "informative",
    "example": "illustrative",
    "caption": "structural",
    "heading": "structural",
    "table": "structural",
    "boilerplate": "derived",
}

#: An authority class and the modalities an item extracted under it may carry.
#: `informative` and `illustrative` sources cannot produce an obligation — that is the
#: §3.2 rule ("do not convert NOTE content into normative requirements") expressed as data.
#: `non_normative_or_unspecified` is admissible everywhere: it is an abstention.
NON_OBLIGATION_MODALITIES = ("informative", "non_normative_or_unspecified")
AUTHORITY_MODALITY_DOMAIN: dict[str, tuple[str, ...]] = {
    "normative": MODALITY,
    "definitional": NON_OBLIGATION_MODALITIES,
    "informative": NON_OBLIGATION_MODALITIES,
    "illustrative": NON_OBLIGATION_MODALITIES,
    "structural": NON_OBLIGATION_MODALITIES,
    "derived": NON_OBLIGATION_MODALITIES,
}

#: How a condition composes with its siblings. Flat + `group_id` rather than a recursive
#: tree: `OutputContract.item_schemas` validates ONE level of object, so a nested tree
#: would be typed `dict` and go unchecked — an unvalidated structure that looks validated
#: is worse than a flat one that is. Conjunction, disjunction and negation are all
#: expressible here, and every group is checkable.
CONDITION_GROUP_OPERATOR = ("all_of", "any_of", "none_of")
CONDITION_KIND = ("comparison", "membership", "existence", "temporal",
                  "event_prerequisite", "exception", "state_predicate",
                  "unresolved_expression")

#: What a relation proposal rests on. `co_mention` is present so the model can NAME it and
#: the validator can reject it by name — §4.4 forbids publishing co-mention as an edge, and
#: a rejection reason you can count beats a rule the model was merely told.
RELATION_SUPPORT_TYPE = ("explicit_statement", "necessary_inference", "structural_link",
                         "co_mention")
PUBLISHABLE_RELATION_SUPPORT = ("explicit_statement", "necessary_inference",
                                "structural_link")

#: §5.5. Every one of these is a MODELLING ABSTRACTION unless the source defines it, which
#: is why `authority` is stamped separately and defaults to `derived`.
HIERARCHY_CANDIDATE_TYPES = ("concept", "mechanism", "process", "stage", "sub_stage",
                             "dimension", "membership", "part_of", "stage_order",
                             "alias", "process_evidence_link", "stage_message_link",
                             "stage_requirement_link", "stage_fsm_link")

#: What an extracted mention IS, as far as the model can tell. `unknown` is first-class:
#: a mention it cannot type is still a mention, and Package G resolves types from the
#: registries anyway. This is a ROUTING hint for canonicalisation scope, not a claim.
MENTION_KIND = ("message", "field", "complex_type", "datatype", "timer", "response_code",
                "state", "transition", "actor", "role", "certificate_concept",
                "requirement", "table", "figure", "definition", "term", "concept",
                "mechanism", "process", "parameter", "value", "unknown")


# ---------------------------------------------------------------------------
# 2. The shared item schemas
# ---------------------------------------------------------------------------
# Each returns a `(sub_schema, enums)` pair in exactly the form `OutputContract`
# expects, so a family writes `**mention_items()` and cannot get the shape subtly wrong.

def mention_item() -> tuple[dict[str, Any], dict[str, tuple[str, ...]]]:
    """An open entity/term mention with its verbatim surface."""
    return ({"required": {"surface": "str"},
             "optional": {"kind": "str", "role_in_unit": "str", "quote": "str",
                          "note": "str"}},
            {"kind": MENTION_KIND})


def condition_item() -> tuple[dict[str, Any], dict[str, tuple[str, ...]]]:
    """A condition, decomposed where possible and ALWAYS retained verbatim.

    ``original_text`` is required and ``quote`` is required. Everything structural is
    optional, because §3.9's instruction is to preserve the exact expression *even when the
    formal structure is partial* — a condition recorded as `unresolved_expression` with its
    sentence intact is a success; a condition dropped because it would not decompose is the
    failure this schema exists to prevent.
    """
    return ({"required": {"original_text": "str", "quote": "str"},
             "optional": {"subject": "str", "operator": "str", "value": "str",
                          "value_type": "str", "unit": "str", "polarity": "str",
                          "scope": "str", "kind": "str", "group_id": "str",
                          "group_operator": "str", "evidential_status": "str"}},
            {"operator": CONDITION_OPERATOR, "value_type": CONDITION_VALUE_TYPE,
             "polarity": POLARITY, "scope": CONDITION_SCOPE, "kind": CONDITION_KIND,
             "group_operator": CONDITION_GROUP_OPERATOR,
             "evidential_status": MODEL_ASSIGNABLE_EVIDENTIAL_STATES})


def assertion_item() -> tuple[dict[str, Any], dict[str, tuple[str, ...]]]:
    """One ATOMIC statement. A unit yields many; that is the point of the list.

    ``actor``, ``action`` and ``object`` are open strings. Version 2 of
    ``requirement_semantics`` had ``actor`` enumerated to ``EVCC | SECC | not_stated``,
    which coerced or discarded every third party the corpus names.

    ``condition_group_ids`` links an assertion to the conditions that qualify it, so a
    shared condition can qualify three assertions without being copied three times and
    without an assertion silently inheriting a sibling's condition.
    """
    return ({"required": {"action": "str", "quote": "str"},
             "optional": {"actor": "str", "object": "str", "modality": "str",
                          "polarity": "str", "condition_group_ids": "list",
                          "temporal_relation": "str", "ordinal": "str",
                          "evidential_status": "str", "extraction_confidence": "str",
                          "note": "str"}},
            {"modality": MODALITY, "polarity": POLARITY,
             "evidential_status": MODEL_ASSIGNABLE_EVIDENTIAL_STATES,
             "extraction_confidence": EXTRACTION_CONFIDENCE})


def applicability_item() -> tuple[dict[str, Any], dict[str, tuple[str, ...]]]:
    """§3.8 — OPEN dimension AND open value, with a verbatim source surface.

    Neither ``dimension`` nor ``value`` is enumerated, and that is the whole change from
    ``applicability_cue``: the closed five-dimension table is what published
    ``service_variant=Internet`` from clause 2's bibliography (Package C) and what rejected
    291 correct extractions.

    ``source_surface`` is the phrase the model read the dimension OFF, and it is required
    separately from ``quote`` so a candidate says where its *name* came from, not only that
    some sentence nearby was quotable.
    """
    return ({"required": {"dimension": "str", "value": "str", "source_surface": "str",
                          "quote": "str"},
             "optional": {"evidential_status": "str", "confidence": "str",
                          "conflicts_with_deterministic_value": "str",
                          "note": "str"}},
            {"evidential_status": MODEL_ASSIGNABLE_EVIDENTIAL_STATES,
             "confidence": EXTRACTION_CONFIDENCE})


def relation_proposal_item() -> tuple[dict[str, Any], dict[str, tuple[str, ...]]]:
    """A PROPOSED relation, in SURFACE form. Canonical ids are Package G's job.

    The endpoints are surfaces, not ids, because this family is reading prose and does not
    hold the registries. Asking it for an id would make it invent one — the specific
    failure ``relation_generate`` controls with a supplied candidate list, which a prose
    family has no equivalent of. Package G resolves both surfaces, and an unresolvable
    endpoint keeps the proposal as an unresolved record rather than deleting it.
    """
    return ({"required": {"source_surface": "str", "relation": "str",
                          "target_surface": "str", "quote": "str",
                          "support_type": "str"},
             "optional": {"direction_note": "str", "evidential_status": "str",
                          "note": "str"}},
            # `relation` IS ENUMERATED. It was not, and it is the one categorical key in
            # this item that was left open while `support_type` and `evidential_status`
            # were both closed. The consequence is visible in the prompt: the RESPONSE
            # SHAPE example printed `"relation": "<relation>"` — a placeholder with no
            # vocabulary anywhere near it — while `support_type` printed a real value.
            #
            # MEASURED, first live Qwen3-Next-80B clean probe: 12 of 35 proposals used a
            # relation name that does not exist. `USED_BY` (3), `REQUIRED_FOR` (4),
            # `CONTAINS` (2), and free prose — `impacts`, `defines price range for`,
            # `determines method of`. Every one was rejected downstream as
            # `relation_outside_vocabulary`, which is the correct verdict arriving one
            # stage too late: the model was never shown the list it was being graded on.
            #
            # This is a TIGHTENING, not a relaxation. The enum is checked at parse time
            # and a value outside it is rejected item-by-item exactly as before; what
            # changes is that the legal set now appears in the prompt, so a correct
            # answer is expressible. `LLM_ELIGIBLE_RELATIONS` — not `RELATIONS` — because
            # a deterministic Pass-1 relation proposed by a model is refused by
            # `validate_proposal` anyway, and offering it would invite the refusal.
            {"support_type": RELATION_SUPPORT_TYPE,
             "relation": LLM_ELIGIBLE_RELATIONS,
             "evidential_status": MODEL_ASSIGNABLE_EVIDENTIAL_STATES})


def hierarchy_candidate_item() -> tuple[dict[str, Any], dict[str, tuple[str, ...]]]:
    """§5.5 — a candidate for Phase 3's hierarchy. Never the hierarchy itself."""
    return ({"required": {"candidate_type": "str", "source_label": "str", "quote": "str"},
             "optional": {"proposed_normalized_label": "str", "parent_source_label": "str",
                          "supporting_entity_surfaces": "list", "ordinal": "str",
                          "evidential_status": "str", "note": "str"}},
            {"candidate_type": HIERARCHY_CANDIDATE_TYPES,
             "evidential_status": MODEL_ASSIGNABLE_EVIDENTIAL_STATES})


#: The six shapes, by the output field name each family uses for them. Families opt in to a
#: subset; a family that emits none of them is not a Package F family.
OPEN_ITEM_FIELDS: dict[str, Any] = {
    "entity_mentions": mention_item,
    "conditions": condition_item,
    "assertions": assertion_item,
    "applicability_candidates": applicability_item,
    "relation_proposals": relation_proposal_item,
    "hierarchy_candidates": hierarchy_candidate_item,
}

#: (field, quote_key) for every shared shape — handed straight to ``GroundingRule``.
#: Derived, so adding a shape cannot leave it ungrounded by omission.
OPEN_QUOTE_GROUNDED_FIELDS: tuple[tuple[str, str], ...] = tuple(
    (name, "quote") for name in sorted(OPEN_ITEM_FIELDS))


def open_item_schemas(*fields: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """``(item_schemas, item_enums)`` for the named shared fields, ready to splice in."""
    unknown = [f for f in fields if f not in OPEN_ITEM_FIELDS]
    if unknown:
        raise KeyError(f"unknown open item field(s) {unknown}; "
                       f"known={sorted(OPEN_ITEM_FIELDS)}")
    schemas, enums = {}, {}
    for name in fields:
        sub, en = OPEN_ITEM_FIELDS[name]()
        schemas[name] = sub
        if en:
            enums[name] = en
    return schemas, enums


def open_grounded_fields(*fields: str) -> tuple[tuple[str, str], ...]:
    """The ``quote_grounded_item_fields`` entries for the named shared fields."""
    return tuple((f, "quote") for f in fields if f in OPEN_ITEM_FIELDS)


# ---------------------------------------------------------------------------
# 3. Validator-owned stamping
# ---------------------------------------------------------------------------

_WS = re.compile(r"\s+")


def _norm(s: Any) -> str:
    return _WS.sub(" ", str(s or "")).strip().lower()


def grounding_class_of(quote: Any, zones: Any) -> str:
    """Which ZONE this quote actually resolves in. The model never decides this.

    Order is PRIMARY, then LINKED, then CONTEXT, then none — most authoritative first, so a
    quote present in both primary and context is primary rather than whichever the loop
    happened to reach.
    """
    q = _norm(quote)
    if not q:
        return GROUNDING_NONE
    if q in _norm(getattr(zones, "primary_text", "")):
        return GROUNDING_PRIMARY
    linked = _norm(getattr(zones, "linked_text", ""))
    if linked and q in linked:
        ids = list(getattr(zones, "linked_ids", []) or [])
        return f"{GROUNDING_LINKED}:{ids[0]}" if ids else GROUNDING_LINKED
    context = _norm(getattr(zones, "context_text", ""))
    if context and q in context:
        return GROUNDING_CONTEXT_ONLY
    return GROUNDING_NONE


def stamp_grounding_class(items: Any, zones: Any, *, quote_key: str = "quote"
                          ) -> list[dict[str, Any]]:
    """Stamp ``grounding_class`` on every item of one open list field.

    Returns NEW dicts; the caller's parsed object is not mutated, so a re-validation of the
    same response gives the same answer. Items are never dropped here — a `context_only` or
    `none` item is retained WITH its class, and the publication layer refuses it by class.
    Dropping it here would destroy the evidence that the model over-reached, which is the
    signal §3.11 asks to retain.
    """
    out: list[dict[str, Any]] = []
    for item in (items if isinstance(items, list) else []):
        if not isinstance(item, dict):
            continue
        out.append({**item,
                    "grounding_class": grounding_class_of(item.get(quote_key), zones)})
    return out


def stamp_all_grounding_classes(obj: dict[str, Any], zones: Any) -> dict[str, Any]:
    """Stamp every shared open list field present in ``obj``. Returns a new dict."""
    if not isinstance(obj, dict):
        return obj
    patched = dict(obj)
    for name in OPEN_ITEM_FIELDS:
        if isinstance(obj.get(name), list):
            patched[name] = stamp_grounding_class(obj[name], zones)
    return patched


def authority_class_for(discourse_role: Any) -> str:
    """The authority class a unit's extractions inherit from its Phase 1 role.

    An unmapped role returns ``derived``, the weakest class, rather than raising: a role
    Phase 1 adds later must not be able to publish an obligation by default.
    """
    return ROLE_AUTHORITY.get(str(discourse_role or ""), "derived")


def modality_admissible(modality: Any, authority_class: str) -> bool:
    """May an item extracted under this authority carry this modality?"""
    allowed = AUTHORITY_MODALITY_DOMAIN.get(authority_class, NON_OBLIGATION_MODALITIES)
    return str(modality or "non_normative_or_unspecified") in allowed


def item_fingerprint(family: str, unit_id: str, field_name: str,
                     item: dict[str, Any]) -> str:
    """A stable id for one extracted item.

    Digests WHAT the item says and WHERE it came from — never an ordinal and never a
    timestamp. Package D learned this the expensive way for source units: digesting
    encounter order moves every later id when something is inserted upstream, which is
    §4.3's prohibition laundered through a hash. Two identical items from the same field of
    the same unit collide deliberately: that IS the deterministic dedupe Package H §5.1
    performs, so it costs nothing and is checkable.
    """
    payload = "|".join([
        family, unit_id, field_name,
        *(f"{k}={_norm(item.get(k))}" for k in sorted(item)
          if k not in ("grounding_class", "note", "evidential_status"))])
    return f"item:{hashlib.sha256(payload.encode()).hexdigest()[:16]}"


def describe() -> dict[str, Any]:
    """The machine-readable declaration, written into the prompt-contract artifact."""
    return {
        "open_semantics_version": OPEN_SEMANTICS_VERSION,
        "open_fields": sorted(OPEN_ITEM_FIELDS),
        "open_by_design": [
            "actor", "action", "object", "entity surface", "concept", "mechanism",
            "process label", "applicability dimension KEY",
            "applicability dimension VALUE", "relation endpoint surface",
            "hierarchy source label"],
        "closed_because_the_pipeline_owns_the_meaning": {
            "modality": list(MODALITY), "polarity": list(POLARITY),
            "condition_operator": list(CONDITION_OPERATOR),
            "condition_kind": list(CONDITION_KIND),
            "condition_group_operator": list(CONDITION_GROUP_OPERATOR),
            "condition_value_type": list(CONDITION_VALUE_TYPE),
            "condition_scope": list(CONDITION_SCOPE),
            "mention_kind": list(MENTION_KIND),
            "relation_support_type": list(RELATION_SUPPORT_TYPE),
            "hierarchy_candidate_type": list(HIERARCHY_CANDIDATE_TYPES),
            "extraction_confidence": list(EXTRACTION_CONFIDENCE),
        },
        "model_assignable_evidential_states": list(MODEL_ASSIGNABLE_EVIDENTIAL_STATES),
        "validator_assigned_evidential_states":
            list(VALIDATOR_ASSIGNED_EVIDENTIAL_STATES),
        "grounding_classes": list(GROUNDING_CLASSES),
        "grounding_class_assigner": "validator",
        "grounding_class_rule": (
            "the model emits a quote; the validator resolves which packet ZONE the quote "
            "occurs in and stamps the class. A model cannot know the zone map, so asking "
            "it would make the CONTEXT-never-grounds rule advisory"),
        "authority_classes": list(AUTHORITY_CLASSES),
        "role_to_authority": dict(sorted(ROLE_AUTHORITY.items())),
        "authority_modality_domain": {k: list(v) for k, v
                                      in sorted(AUTHORITY_MODALITY_DOMAIN.items())},
        "shared_shapes_are_not_a_shared_prompt": (
            "this module supplies item SHAPES only. semantic_task, system and instruction "
            "remain per-family and are checked distinct by "
            "registry.specialisation_report"),
    }


# ============================================================================
#  phase_2.prompting.evidence_zones
# ============================================================================
# Package E §5.2 — the three evidence zones, and the ONE function both sides read.
#
# THE DEFECT THIS CLOSES
# ----------------------
# A packet has seven named sections. What a *claim* may be grounded in is a different,
# coarser question with exactly three answers, and before Package E that question was
# answered twice: once implicitly by ``render.render``, when it decided which sections to
# put in the prompt and under what heading, and once explicitly by
# ``render.validate_output``, in an inline expression that rebuilt the admissible text from
# the packet. Two answers to one question is one bug away from a model being shown evidence
# the validator will not accept — which reads to the model as an instruction to use it, and
# to the operator as a hallucination.
#
#     PRIMARY EVIDENCE   the exact source unit being enriched. ONLY this may ground a claim
#                        assigned to that unit.
#     LINKED EVIDENCE    records the primary evidence EXPLICITLY and DETERMINISTICALLY
#                        links to, and whose own evidence is included. It may ground a claim
#                        *about that link*, never a claim about the unit itself.
#     CONTEXT            ancestry, ids, captions, structural markers, routing metadata,
#                        neighbouring overlap. It exists to make the primary evidence
#                        interpretable and can never independently ground anything.
#
# :func:`admissible_evidence` is now the single answer. ``render`` labels the zones from it
# and ``validate_output`` grounds from it, so the packet the model sees and the rule the
# validator enforces cannot drift.
#
# WHY FSM AUTHORITY IS *LINKED* AND NOT *PRIMARY*
# -----------------------------------------------
# FSM topology is authoritative — a model may not invent a state or a transition — but it is
# not ISO prose, and a quote "grounded" in a serialised transition record is not a quote
# from the specification. It is linked structured evidence: it can ground a claim about the
# transition it describes, and it cannot ground a claim about what a requirement says.
# ``ContextPolicy.include_fsm_authority`` still decides whether it is present at all.
#
# WHY SUMMARIES ARE *CONTEXT*
# ---------------------------
# ``derived_context`` holds paraphrases and routing text. Rule 5 of the Phase 2 contract:
# "summaries and narratives are routing metadata, not ISO evidence" — they can never satisfy
# a citation. Putting them in CONTEXT is that rule expressed once, structurally, instead of
# re-argued per family.
# ----------------------------------------------------------------------------

ZONE_PRIMARY = "PRIMARY_EVIDENCE"
ZONE_LINKED = "LINKED_EVIDENCE"
ZONE_CONTEXT = "CONTEXT"
ZONES = (ZONE_PRIMARY, ZONE_LINKED, ZONE_CONTEXT)

#: Every packet section belongs to exactly one zone. Total and disjoint by construction;
#: `test_the_zone_map_is_total_and_disjoint` proves it stays that way when a section is
#: added, because an unmapped section would otherwise default to invisible.
SECTION_ZONE: dict[str, str] = {
    SECTION_PRIMARY: ZONE_PRIMARY,
    SECTION_LINKED: ZONE_LINKED,
    SECTION_FSM: ZONE_LINKED,
    SECTION_NEIGHBOUR: ZONE_CONTEXT,
    SECTION_DERIVED: ZONE_CONTEXT,
    SECTION_CANDIDATES: ZONE_CONTEXT,
    SECTION_METADATA: ZONE_CONTEXT,
}

#: A LINKED item may carry this flag to say it cannot ground even a claim about its own
#: link (a table caption presented beside a target row, say). Absent or true = admissible.
CAN_GROUND_FLAG = "can_ground_a_claim_about_this_field"


@dataclass
class AdmissibleEvidence:
    """What a claim may be grounded in, and what it may not, for ONE packet."""
    primary_text: str = ""
    linked_text: str = ""
    context_text: str = ""
    primary_ids: list[str] = field(default_factory=list)
    linked_ids: list[str] = field(default_factory=list)
    context_ids: list[str] = field(default_factory=list)
    #: LINKED items the family's grounding rule does NOT admit, with the reason.
    linked_excluded: list[dict[str, Any]] = field(default_factory=list)
    #: The family's declared groundable sections, echoed so a packet says its own rule.
    groundable_sections: tuple[str, ...] = ()

    @property
    def groundable_text(self) -> str:
        """The complete admissible surface. `validate_output` grounds against exactly
        this string, and nothing outside it."""
        return self.primary_text + ("\n" + self.linked_text if self.linked_text else "")

    def zone_of(self, item_id: str) -> Optional[str]:
        if item_id in self.primary_ids:
            return ZONE_PRIMARY
        if item_id in self.linked_ids:
            return ZONE_LINKED
        if item_id in self.context_ids:
            return ZONE_CONTEXT
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "zones": {ZONE_PRIMARY: list(self.primary_ids),
                      ZONE_LINKED: list(self.linked_ids),
                      ZONE_CONTEXT: list(self.context_ids)},
            "groundable_sections": list(self.groundable_sections),
            "linked_evidence_excluded_from_grounding": list(self.linked_excluded),
            "rule": ("a claim assigned to the primary unit grounds ONLY in PRIMARY "
                     "EVIDENCE; a claim about an explicit link may also ground in that "
                     "link's LINKED EVIDENCE; CONTEXT never grounds anything"),
        }


def admissible_evidence(packet: Any, family: PromptFamilySpec) -> AdmissibleEvidence:
    """Resolve the three zones for one packet under one family's grounding rule.

    This is the only place that answers "may this text ground a claim". The renderer and
    the validator both call it.
    """
    g = family.grounding
    linked_ok, linked_excluded = [], []
    for item in packet.linked:
        if item.extra.get(CAN_GROUND_FLAG) is False:
            linked_excluded.append({
                "id": item.item_id,
                "reason": "the item declares it cannot ground a claim about this unit"})
            continue
        linked_ok.append(item)
    if SECTION_LINKED not in g.groundable_sections:
        for item in linked_ok:
            linked_excluded.append({
                "id": item.item_id,
                "reason": (f"{family.name} does not declare {SECTION_LINKED} groundable; "
                           f"the item is still SHOWN, as linked context")})
        linked_ok = []

    context_items = list(packet.neighbours) + list(packet.derived)
    return AdmissibleEvidence(
        primary_text=packet.primary_text(),
        linked_text="\n".join(i.text for i in linked_ok),
        context_text="\n".join(i.text for i in context_items),
        primary_ids=[i.item_id for i in packet.primary],
        linked_ids=[i.item_id for i in linked_ok],
        context_ids=([i.item_id for i in context_items]
                     + [i.item_id for i in packet.linked
                        if i.item_id not in {j.item_id for j in linked_ok}]
                     + [str(c.get("id")) for c in packet.candidates]
                     + ([i.item_id for i in packet.fsm]
                        if SECTION_FSM not in g.groundable_sections else [])),
        linked_excluded=linked_excluded,
        groundable_sections=tuple(g.groundable_sections),
    )


def zone_manifest(packet: Any, family: PromptFamilySpec) -> dict[str, Any]:
    """The §5.10 record of which ids landed in which zone, for the packet header."""
    ev = admissible_evidence(packet, family)
    per_section = {s: [] for s in PACKET_SECTIONS}
    for section, ids in packet.included_ids().items():
        per_section[section] = list(ids)
    return {**ev.to_dict(), "sections": per_section,
            "section_to_zone": dict(SECTION_ZONE)}
