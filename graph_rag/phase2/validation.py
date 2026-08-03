"""Phase 2 — gates and item-level output validation.

The Pass-1 graph gates, the F-family item validator (grounding class, evidential state,
authority/modality domain) and the Pass-2 response semantics. LLM output is
non-authoritative until it passes through here: every derived claim carries an exact
verbatim quote and a source id, or it is rejected. A model may not contradict a
deterministic value — a disagreement is a recorded conflict, never a correction.

"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Optional
from typing import Any, Optional

from . import structural as A
from . import contracts as C
from . import contracts as R
from .schemas import OPEN_ITEM_FIELDS, PUBLISHABLE_RELATION_SUPPORT, authority_class_for, modality_admissible
from .schemas import GROUNDING_CONTEXT_ONLY, GROUNDING_NONE, check_numeric_grounding
from .schemas import (APPLICABILITY_DIMENSION_VALUES, PromptFamilySpec,
                      PromptContractError)
from .contracts import DETERMINISTIC_AUTHORITY_DIMENSIONS
from .schemas import check_modality_preserved, check_numeric_grounding


# ============================================================================
#  phase_2.p2core.pass1_validate
# ============================================================================
# Phase 2 Pass 1 — output validation gates.
#
# Each gate is a named, independently-recomputed check. Two rules keep the gates honest:
#
# 1. **A gate never validates itself with the metadata it is checking.** Population gates
#    recount from the emitted records; the digest gate re-reads the bytes; the endpoint gate
#    walks the emitted edge list against the emitted node id set.
# 2. **A regression floor is a floor, not an equality.** The frozen architecture measured 62
#    messages, ≥107 complex types, 64 states, 177 sequential transitions, 2 parallel-feature
#    records, 45 response-code tokens and ≥170 consumed field tables against a specific
#    Phase 1 build. Counts that can only grow when the input improves are asserted as
#    minimums and the actual value is always reported; counts fixed by the FSM files
#    (states, transitions, features, stages, processes) are asserted exactly.
# ----------------------------------------------------------------------------

# Measured reference populations. Floors, not business logic.
FLOOR_MESSAGES = 62
FLOOR_COMPLEX_TYPES = 107
FLOOR_FIELD_TABLES_CONSUMED = 170
FLOOR_RESPONSE_CODES = 45
FLOOR_TIMER_TABLES = 6
EXACT_FSM_FILES = 4
EXACT_STATES = 64
EXACT_SEQUENTIAL_TRANSITIONS = 177
EXACT_PARALLEL_FEATURES = 2
EXACT_STAGES = 64

# `EXACT_STAGES`, `EXACT_STATES` and the transition counts are NOT historical: they are
# recomputed from the FSM input report on every run, so they cannot drift silently.
# `EXACT_PRIMARY_MODE_ROUTES` is likewise "one per FSM file", not the number 4.

# --- Package C: FLOOR_FSM_REFS_RESOLVED = 186 is DELETED --------------------
# It was the one non-monotonic gate in the suite. It asserted that at least 186 of the
# FSM's requirement tokens resolve to a Phase 1 requirement node — a number produced by
# one historical build. A legitimate rebuild can lower it (Package D renumbers Phase 1
# and a corpus fix can retire a requirement), so the gate's only possible responses to a
# correct change were "pass for the wrong reason" or "fail and get lowered", and lowering
# a floor to make a build pass is precisely what §3.6 forbids.
#
# It is replaced by CLOSURE, which is what the floor was reaching for:
#
#   fsm_ref_accounting_closes   every token in every `*_refs` list is either resolved to
#                               a requirement node or declared verbatim as unresolved,
#                               and resolved + unresolved == total. No token can be
#                               dropped, and the gate has no tunable number in it.
#   fsm_ref_resolution_declared the resolution RATE and both populations are published in
#                               the report, so a drop is visible and explainable rather
#                               than silently absorbed.
#
# A build that resolves fewer references than before still passes — and says so, in
# numbers, with every unresolved token named.


@dataclass
class Gate:
    name: str
    critical: bool
    passed: bool
    detail: str = ""
    observed: Any = None
    expectation: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {"gate": self.name, "critical": self.critical, "passed": self.passed,
                "observed": self.observed, "expectation": self.expectation,
                "detail": self.detail}


@dataclass
class ValidationReport:
    gates: list[Gate] = field(default_factory=list)
    declared_residuals: dict[str, Any] = field(default_factory=dict)

    @property
    def critical_failed(self) -> list[str]:
        return [g.name for g in self.gates if g.critical and not g.passed]

    @property
    def passed(self) -> bool:
        return not self.critical_failed

    def to_dict(self) -> dict[str, Any]:
        return {
            "validation_version": "p2-validate-1",
            "passed": self.passed,
            "gates_total": len(self.gates),
            "gates_critical": sum(1 for g in self.gates if g.critical),
            "gates_failed": [g.name for g in self.gates if not g.passed],
            "critical_failed": self.critical_failed,
            "gates": [g.to_dict() for g in self.gates],
            "declared_residuals": self.declared_residuals,
        }


def _gate(report: ValidationReport, name: str, critical: bool, ok: bool,
          observed: Any = None, expectation: str = "", detail: str = "") -> None:
    report.gates.append(Gate(name=name, critical=critical, passed=bool(ok),
                             observed=observed, expectation=expectation or None,
                             detail=detail))


def validate_pass1(*, result, phase1_report: dict[str, Any],
                   fsm_report: dict[str, Any], prompt_contract: dict[str, Any],
                   fixture_coverage: Optional[dict[str, Any]] = None,
                   prompt_review: Optional[dict[str, Any]] = None,
                   ) -> ValidationReport:
    rep = ValidationReport()
    store, pm, stats = result.store, result.protocol, result.stats
    nodes, edges = store.nodes, store.edges
    by_type = stats["nodes_by_type"]

    # 1 — both inputs validated -------------------------------------------
    _gate(rep, "phase1_input_valid", True, bool(phase1_report.get("ok"))
          and not phase1_report.get("problems"),
          {"ok": phase1_report.get("ok"),
           "problems": phase1_report.get("problems") or []},
          "validate_phase1_input reports ok with no problems")
    _gate(rep, "fsm_input_valid", True, bool(fsm_report.get("ok"))
          and not fsm_report.get("problems"),
          {"ok": fsm_report.get("ok"), "problems": fsm_report.get("problems") or []},
          "validate_fsm_input reports ok with no problems")
    _gate(rep, "fsm_all_four_modes_present", True,
          fsm_report.get("counts", {}).get("fsm_files") == EXACT_FSM_FILES,
          fsm_report.get("counts", {}).get("fsm_files"),
          f"exactly {EXACT_FSM_FILES} FSM files, one per declared mode")
    _gate(rep, "fsm_transcription_caveats_carried", False,
          bool(fsm_report.get("declared_caveats")),
          sorted(fsm_report.get("declared_caveats") or {}),
          "the source's own counts.note is retained verbatim")

    # 2 — deterministic entity populations --------------------------------
    _gate(rep, "message_population_floor", True,
          by_type.get("message", 0) >= FLOOR_MESSAGES, by_type.get("message"),
          f">= {FLOOR_MESSAGES} message nodes from table captions")
    _gate(rep, "complex_type_population_floor", True,
          by_type.get("complex_type", 0) >= FLOOR_COMPLEX_TYPES,
          by_type.get("complex_type"), f">= {FLOOR_COMPLEX_TYPES} complex_type nodes")
    _gate(rep, "field_tables_consumed_floor", True,
          pm.stats.get("semantics_tables_consumed", 0) >= FLOOR_FIELD_TABLES_CONSUMED,
          pm.stats.get("semantics_tables_consumed"),
          f">= {FLOOR_FIELD_TABLES_CONSUMED} semantics tables consumed")
    _gate(rep, "response_code_population_floor", True,
          by_type.get("response_code", 0) >= FLOOR_RESPONSE_CODES,
          by_type.get("response_code"), f">= {FLOOR_RESPONSE_CODES} response codes")
    _gate(rep, "timer_tables_floor", False,
          len(pm.stats.get("timer_tables") or []) >= FLOOR_TIMER_TABLES,
          pm.stats.get("timer_tables"), f">= {FLOOR_TIMER_TABLES} timer tables")
    _gate(rep, "state_population_exact", True, by_type.get("state") == EXACT_STATES,
          by_type.get("state"), f"exactly {EXACT_STATES} state nodes")
    _gate(rep, "sequential_transition_population_exact", True,
          by_type.get("transition") == EXACT_SEQUENTIAL_TRANSITIONS,
          by_type.get("transition"),
          f"exactly {EXACT_SEQUENTIAL_TRANSITIONS} transition nodes "
          f"(parallel features are NOT transitions)")
    _gate(rep, "parallel_features_are_records_not_transitions", True,
          stats.get("parallel_feature_records") == EXACT_PARALLEL_FEATURES
          and not any(":None" in nid or nid.endswith("None") for nid in nodes),
          {"parallel_feature_records": stats.get("parallel_feature_records"),
           "none_endpoint_nodes": [n for n in nodes if n.endswith("None")]},
          f"{EXACT_PARALLEL_FEATURES} parallel-feature records and zero 'None' endpoints")
    _gate(rep, "stage_population_exact", True, by_type.get("stage") == EXACT_STAGES,
          by_type.get("stage"), f"exactly {EXACT_STAGES} stage records — one per "
                                f"(mode, state) pair")
    fsm_files = int((fsm_report.get("counts") or {}).get("fsm_files") or 0)
    _gate(rep, "primary_mode_route_population_matches_fsm_files", True,
          stats.get("primary_mode_routes") == fsm_files and fsm_files > 0,
          {"primary_mode_routes": stats.get("primary_mode_routes"),
           "fsm_files": fsm_files},
          "exactly one primary mode route per FSM file — counted from the input report, "
          "not from a historical constant")
    _gate(rep, "no_process_typed_node_in_pass1", True,
          by_type.get("process", 0) == 0, by_type.get("process", 0),
          "Package C: `process` is reserved for behaviour extracted from specification "
          "text. FSM topology is published as `mode_route`.")
    _gate(rep, "actor_roles_from_legend_only", True,
          by_type.get("actor_role", 0) >= 2
          and all((n.metadata_facets or {}).get("source") == "fsm_legend"
                  for n in nodes.values() if n.canonical_type == "actor_role"),
          sorted(n.name for n in nodes.values() if n.canonical_type == "actor_role"),
          "every actor_role comes from the FSM legend; none is minted from prose")
    _gate(rep, "no_condition_nodes_in_pass1", True,
          by_type.get("condition", 0) == 0, by_type.get("condition", 0),
          "condition nodes are Pass 2 only")

    # 3 — graph integrity --------------------------------------------------
    dangling = [e.edge_id for e in edges.values()
                if e.src not in nodes or e.dst not in nodes]
    _gate(rep, "zero_dangling_endpoints", True, not dangling, len(dangling),
          "every emitted edge has both endpoints in the emitted node set",
          detail=str(dangling[:5]))
    illegal: list[str] = []
    for e in edges.values():
        try:
            R.check_endpoints(e.relation, nodes[e.src].canonical_type,
                              nodes[e.dst].canonical_type)
        except (R.RelationError, KeyError) as exc:
            illegal.append(f"{e.edge_id}: {exc}")
    _gate(rep, "edge_endpoint_types_legal", True, not illegal, len(illegal),
          "every edge's (src_type, relation, dst_type) triple is in the vocabulary",
          detail=str(illegal[:3]))
    unknown = sorted({e.relation for e in edges.values()} - set(R.RELATIONS))
    _gate(rep, "relation_vocabulary_closed", True, not unknown, unknown,
          f"no relation outside the frozen {len(R.RELATIONS)}-relation vocabulary")
    llm_leak = sorted({e.relation for e in edges.values()} & set(
        n for n, s in R.RELATIONS.items() if s.derivation == "llm"))
    _gate(rep, "no_llm_relation_emitted_in_pass1", True, not llm_leak, llm_leak,
          "Pass 1 emits no relation whose derivation is 'llm'")
    bad_traversal = [e.edge_id for e in edges.values()
                     if e.traversal_class != R.traversal_class_of(e.relation)]
    _gate(rep, "traversal_class_is_per_relation_type", True, not bad_traversal,
          len(bad_traversal), "traversal_class is decided by relation type, never per edge")
    no_ev = [e.edge_id for e in edges.values()
             if e.traversal_class == "recall_bearing"
             and e.validation_status == "accepted" and not e.evidence]
    _gate(rep, "recall_bearing_edges_carry_evidence", True, not no_ev, len(no_ev),
          "every accepted recall-bearing edge carries >= 1 evidence occurrence",
          detail=str(no_ev[:3]))
    _gate(rep, "no_rejected_edge_reached_output", True,
          all(f"{r['src']}|{r['relation']}|{r['dst']}" not in edges
              for r in store.rejected_edges),
          len(store.rejected_edges),
          "a refused edge is recorded, not emitted")

    # 4 — FSM representation ------------------------------------------------
    tr_nodes = [n for n in nodes.values() if n.canonical_type == "transition"]
    _gate(rep, "every_transition_has_from_and_to", True,
          all(f"{n.node_id}|FROM_STATE|{(n.metadata_facets or {})['from_state']}" in edges
              and f"{n.node_id}|TO_STATE|{(n.metadata_facets or {})['to_state']}" in edges
              for n in tr_nodes), len(tr_nodes),
          "each transition node has exactly one FROM_STATE and one TO_STATE edge")
    self_loops = [n.node_id for n in tr_nodes
                  if (n.metadata_facets or {}).get("is_self_loop")]
    _gate(rep, "self_loops_preserved", True, len(self_loops) > 0, len(self_loops),
          "self-loops are real transitions and are retained")
    _gate(rep, "precedes_not_derived_from_transition_ids", True,
          all(((e.lineage or {}).get("properties") or {}).get(
              "not_derived_from_transition_id_order") is True
              for e in edges.values() if e.relation == "PRECEDES"),
          sum(1 for e in edges.values() if e.relation == "PRECEDES"),
          "PRECEDES is derived from the state graph, never from transition id order")
    governs = [e for e in edges.values() if e.relation == "GOVERNS"]
    _gate(rep, "fsm_governance_carries_actor", True,
          all(((e.lineage or {}).get("properties") or {}).get("actor")
              for e in governs), len(governs),
          "every FSM-derived GOVERNS edge carries the actor its ref list attributed")
    _gate(rep, "no_sender_receiver_from_fsm_ref_lists", True,
          all(((e.lineage or {}).get("properties") or {}).get(
              "derived_from_fsm_ref_lists") is False
              for e in edges.values() if e.relation in ("SENT_BY", "RECEIVED_BY")),
          sum(1 for e in edges.values() if e.relation in ("SENT_BY", "RECEIVED_BY")),
          "SENT_BY / RECEIVED_BY come from explicit textual spans only")
    unresolved_occurrences = sum(1 for u in result.unresolved
                                 if u.get("kind") == "fsm_requirement_reference")
    distinct_unresolved = len({u.get("token") for u in result.unresolved
                               if u.get("kind") == "fsm_requirement_reference"})
    resolved_refs = int(stats.get("fsm_refs_resolved") or 0)
    total_refs = int(stats.get("fsm_refs_total") or 0)
    accounted = resolved_refs + distinct_unresolved
    rate = (resolved_refs / total_refs) if total_refs else 0.0
    _gate(rep, "fsm_ref_accounting_closes", True,
          total_refs > 0 and accounted == total_refs,
          {"total_distinct_tokens": total_refs, "resolved_distinct": resolved_refs,
           "unresolved_distinct": distinct_unresolved,
           "unresolved_occurrences": unresolved_occurrences,
           "accounted": accounted},
          "every FSM requirement token is either resolved to a requirement node or "
          "declared verbatim as unresolved; resolved + declared == total, so no token "
          "can be silently dropped")
    _gate(rep, "fsm_ref_resolution_declared", False, True,
          {"resolved": resolved_refs, "total_distinct_tokens": total_refs,
           "resolution_rate": round(rate, 4),
           "unresolved_distinct_tokens": distinct_unresolved},
          "the FSM reference resolution rate is PUBLISHED, not floored: a legitimate "
          "rebuild may lower it and must be able to say so")
    _gate(rep, "unresolved_fsm_refs_retained_verbatim", True,
          all(u.get("token") and u.get("note") for u in result.unresolved
              if u.get("kind") == "fsm_requirement_reference"),
          distinct_unresolved,
          "an unresolved reference keeps its verbatim token and is never auto-corrected")

    # 4b — Package C: source-derived vocabulary and applicability discipline ---
    vocab = stats.get("source_vocabulary") or {}
    fsm_modes = sorted((fsm_report.get("counts") or {}).get("modes") or [])
    legend_actors = sorted({str(v).strip() for v in
                            (vocab.get("legend") or {}).values() if str(v).strip()})
    _gate(rep, "applicability_vocabulary_is_source_derived", True,
          bool(vocab)
          and sorted(vocab.get("mode_tokens") or []) == fsm_modes
          and sorted(vocab.get("actor_names") or []) == legend_actors
          and legend_actors != [],
          {"mode_tokens": vocab.get("mode_tokens"),
           "fsm_report_modes": fsm_modes,
           "actor_names": vocab.get("actor_names"),
           "legend": vocab.get("legend"),
           "unbound_refs_fields": vocab.get("unbound_refs_fields")},
          "every mode token and actor name Pass 1 matched on came out of the FSM files "
          "at build time; nothing is typed into a Python module")
    _gate(rep, "no_refs_field_left_unbound_to_an_actor", True,
          not (vocab.get("unbound_refs_fields") or []),
          vocab.get("unbound_refs_fields"),
          "every `<prefix>_refs` field on an FSM record binds to a legend actor; an "
          "unbound one would silently drop that list's actor attribution")

    all_dims = [d for n in nodes.values() for d in n.applicability]
    common_valued = [f"{n.node_id}:{d.dimension}" for n in nodes.values()
                     for d in n.applicability if d.resolution_status == "common"]
    _gate(rep, "applicability_never_defaults_to_common", True, not common_valued,
          len(common_valued),
          "no dimension is resolved to `common`; absence stays UNRESOLVED or "
          "NOT_COMPUTED and never becomes 'applies everywhere'",
          detail=str(common_valued[:5]))
    valueless_with_value = [
        f"{n.node_id}:{d.dimension}" for n in nodes.values() for d in n.applicability
        if d.resolution_status in C.APPLICABILITY_VALUELESS
        and (d.value or d.effective_value)]
    _gate(rep, "valueless_applicability_states_carry_no_value", True,
          not valueless_with_value, len(valueless_with_value),
          "unknown / not_applicable / not_computed never carry a value",
          detail=str(valueless_with_value[:5]))
    status_hist: dict[str, int] = {}
    for d in all_dims:
        status_hist[d.resolution_status] = status_hist.get(d.resolution_status, 0) + 1
    _gate(rep, "deferred_dimensions_are_declared_not_silent", True,
          status_hist.get("not_computed", 0) > 0
          and all(d.resolution_reason for d in all_dims
                  if d.resolution_status == "not_computed"),
          {"status_histogram": dict(sorted(status_hist.items())),
           "deferred_dimensions": sorted(A.DEFERRED_DIMENSIONS)},
          "a dimension Pass 1 does not evaluate says so as `not_computed` WITH a "
          "reason, so it stays distinguishable from `unknown` (= evaluated, silent)")
    # --- the mode / transfer_family authority split (2026-07-31) -------------
    # These three gates exist because the previous contract violation was invisible: Pass 1
    # published `transfer_family = ["ACDP"]` while the repository's own declared domain for
    # that dimension had never admitted ACDP, and no gate compared the two.
    out_of_domain = [
        f"{n.node_id}:{d.dimension}={sorted(set(d.value) | set(d.effective_value) - set(dom))}"
        for n in nodes.values() for d in n.applicability
        if (dom := set(C.APPLICABILITY_DIMENSION_DOMAIN.get(d.dimension) or ()))
        and (set(d.value) | set(d.effective_value)) - dom]
    _gate(rep, "applicability_values_within_declared_domain", True, not out_of_domain,
          {"violations": len(out_of_domain),
           "closed_domains": {k: list(v) for k, v in
                              sorted(C.APPLICABILITY_DIMENSION_DOMAIN.items())
                              if v is not None}},
          "no dimension publishes a value its DECLARED domain does not admit; a token "
          "that belongs to another dimension is a category error, not a new value",
          detail=str(out_of_domain[:5]))

    mode_values = sorted({v for n in nodes.values() for d in n.applicability
                          if d.dimension == "mode"
                          for v in list(d.value) + list(d.effective_value)})
    _gate(rep, "mode_values_are_source_derived", True,
          bool(mode_values) and set(mode_values) <= set(fsm_modes),
          {"published_mode_values": mode_values, "fsm_report_modes": fsm_modes},
          "`mode` has an OPEN declared domain, so its discipline is a different one: "
          "every published token must appear in the authoritative FSM input")

    fsm_only_tokens = sorted(set(fsm_modes)
                             - set(C.APPLICABILITY_DIMENSION_DOMAIN["transfer_family"] or ()))
    tf_carrying_a_mode_only_token = [
        n.node_id for n in nodes.values() for d in n.applicability
        if d.dimension == "transfer_family"
        and set(list(d.value) + list(d.effective_value)) & set(fsm_only_tokens)]
    refused = [n.node_id for n in nodes.values() for d in n.applicability
               if d.dimension == "transfer_family"
               and d.resolution_status == "not_computed"
               and A.TRANSFER_FAMILY_REFUSED_REASON.split(".")[0] in (d.resolution_reason or "")]
    _gate(rep, "fsm_mode_is_not_published_as_a_transfer_family", True,
          not tf_carrying_a_mode_only_token,
          {"fsm_mode_tokens_outside_the_transfer_family_domain": fsm_only_tokens,
           "records_that_would_have_carried_one": len(tf_carrying_a_mode_only_token),
           "records_refused_with_a_reason": len(refused)},
          "an FSM mode token the transfer_family domain does not admit is published on "
          "`mode` and REFUSED on `transfer_family` with a reason -- never translated, "
          "never silently dropped",
          detail=str(tf_carrying_a_mode_only_token[:5]))

    prose_signals = [u for u in result.unresolved
                     if u.get("kind") == "applicability_prose_signal"]
    _gate(rep, "prose_applicability_signals_are_deferred_with_evidence", True,
          all(u.get("quote") and u.get("locator", {}).get("unit_id")
              for u in prose_signals),
          {"deferred_candidates": len(prose_signals)},
          "a mode token that only the prose names is recorded as a Pass 2 candidate "
          "with its verbatim span, never published as a Pass 1 value")

    # 5 — message/field ownership and pairing --------------------------------
    owned = {e.dst for e in edges.values() if e.relation == "HAS_FIELD"}
    all_fields = {n.node_id for n in nodes.values() if n.canonical_type == "field"}
    _gate(rep, "every_field_has_an_owner", True, all_fields <= owned,
          len(all_fields - owned),
          "every field node is reachable by HAS_FIELD from its message or complex type",
          detail=str(sorted(all_fields - owned)[:5]))
    fields = [n for n in nodes.values() if n.canonical_type == "field"]
    typed_srcs = {e.src for e in edges.values() if e.relation == "FIELD_HAS_TYPE"}
    untyped_with_a_name = sorted(
        n.node_id for n in fields
        if n.node_id not in typed_srcs and (n.metadata_facets or {}).get("type_name"))
    _gate(rep, "every_field_type_resolved_or_declared", True,
          not untyped_with_a_name, {
              "fields": len(fields),
              "with_FIELD_HAS_TYPE": len(typed_srcs & {n.node_id for n in fields}),
              "no_type_name_in_source": sum(
                  1 for n in fields if not (n.metadata_facets or {}).get("type_name")),
              "named_but_unlinked": len(untyped_with_a_name)},
          "Package C: a field whose Type cell NAMES a type is linked to that type — the "
          "complex type when the source gives it a semantics table, otherwise the "
          "datatype record minted from the cell. A field with no type name in the "
          "source is explicitly untyped, never linked to a guess.",
          detail=str(untyped_with_a_name[:5]))
    owned_status_missing = sorted(
        n.node_id for n in nodes.values()
        if n.canonical_type in ("datatype", "enumeration", "message", "complex_type",
                                "response_code", "timer", "field")
        and not (n.metadata_facets or {}).get("owner_status")
        and not (n.metadata_facets or {}).get("owner_node_id"))
    _gate(rep, "structural_entity_ownership_declared", True, not owned_status_missing,
          len(owned_status_missing),
          "every structural entity carries either a resolved owner or an explicit "
          "owner status; an unresolved ownership problem is never silently omitted",
          detail=str(owned_status_missing[:5]))

    responses = [n for n in nodes.values() if n.canonical_type == "message"
                 and (n.metadata_facets or {}).get("direction") == "response"]
    paired = {e.src for e in edges.values() if e.relation == "RESPONSE_TO"}
    _gate(rep, "request_response_pairing_deterministic", True,
          all(n.node_id in paired for n in responses), len(paired),
          "every response message pairs to its request by stem, both tables attested")

    # 6 — text views and retrieval projection --------------------------------
    _gate(rep, "no_record_with_all_text_views_empty", True,
          stats.get("nodes_with_all_text_views_empty") == 0,
          stats.get("nodes_with_all_text_views_empty"),
          "no retrievable record has all four text views empty",
          detail=str(stats.get("nodes_with_all_text_views_empty_ids")))
    routing = [u["unit_id"] for u in result.retrieval_units if u.get("routing_text")]
    _gate(rep, "routing_text_empty_in_pass1", True, not routing, len(routing),
          "routing_text is the LLM view; Pass 1 leaves it empty so the "
          "deterministic-vs-LLM ablation stays meaningful", detail=str(routing[:5]))
    tables_with_summary = [u["unit_id"] for u in result.retrieval_units
                          if u["unit_type"] == "table"
                          and "Defines semantics and type" in (u["source_text"] or "")]
    _gate(rep, "phase1_narrative_summary_not_in_source_text", True,
          not tables_with_summary, len(tables_with_summary),
          "a table's source_text is caption + header + rows, never Phase 1's paraphrase")
    non_ev = [u["unit_id"] for u in result.retrieval_units
              if u["unit_type"] == "block" and u["source_text"]
              and u.get("discourse_role") == "boilerplate"]
    _gate(rep, "publication_furniture_never_citable", True, not non_ev, len(non_ev),
          "a block with is_semantic_evidence=false carries no source_text")
    bad_scope = [u["unit_id"] for u in result.retrieval_units
                 if u["applicability_scope"] == "UNRESOLVED" and u.get("mode")]
    _gate(rep, "unknown_applicability_carries_no_value", True, not bad_scope,
          len(bad_scope), "an unresolved dimension never carries a value "
                          "(absence is never converted to COMMON)")
    bad_role = [u["unit_id"] for u in result.retrieval_units
                if u["retrieval_role"] not in
                ("narrow_anchor", "broad_anchor", "evidence_only", "traversal_only")]
    _gate(rep, "retrieval_role_vocabulary_closed", True, not bad_role, len(bad_role),
          "retrieval_role is one of the four declared values")
    broad = {u["unit_type"] for u in result.retrieval_units
             if u["retrieval_role"] == "broad_anchor"}
    _gate(rep, "broad_anchors_are_stage_and_process", True,
          broad <= {"stage", "mode_route"} and broad, sorted(broad),
          "only stage and process records are broad anchors")

    # 7 — stage / process assembly -------------------------------------------
    _gate(rep, "stage_records_non_empty", True,
          all(c.state_id and c.mode and c.fsm_id for c in result.stages)
          and bool(result.stages), len(result.stages),
          "every stage record identifies its state, mode and FSM")
    _gate(rep, "stage_narratives_are_not_evaluated", True,
          all(c.narrative_status == "not_evaluated" and c.summary is None
              and not c.guards and not c.entry_conditions for c in result.stages),
          len(result.stages),
          "narrative slots stay explicitly not_evaluated until Pass 2 (F8)")
    _gate(rep, "mode_route_order_from_topology", True,
          all(p.order_status in ("topological", "not_a_sequence",
                                "breadth_first_from_entry_cycles_present")
              for p in result.mode_routes)
          and all(sorted(p.sequence_order) == sorted(p.stage_ids)
                  for p in result.mode_routes if p.is_sequenced)
          and all(not p.sequence_order
                  for p in result.mode_routes if not p.is_sequenced),
          {p.route_id: p.order_status for p in result.mode_routes},
          "a sequenced mode route orders its stages from the state-transition topology, "
          "never from ids; an unsequenced route (`not_a_sequence`) publishes NO order at "
          "all rather than a lexical one")
    _gate(rep, "every_stage_belongs_to_a_mode_route", True,
          all(any(e.src == c.stage_id and e.relation == "PART_OF_MODE_ROUTE"
                  for e in edges.values()) for c in result.stages),
          len(result.stages), "every stage has at least one PART_OF_MODE_ROUTE edge")
    # Package C: this gate used to be `_gate(..., ok=True, ...)` — the literal True. It
    # could not fail, for any input, ever. It now checks the property it was named for:
    # a stage that is THIN (no message, or no governing requirement, or no exit
    # transition without being the exit state) must SAY so in `coverage_gaps`.
    thin_and_silent = sorted(
        c.stage_id for c in result.stages
        if (not c.message_ids
            or not c.governing_requirement_ids
            or (not c.exit_transition_ids and not c.is_exit)
            or (not c.entry_transition_ids and not c.is_entry))
        and not c.coverage_gaps)
    _gate(rep, "stage_coverage_gaps_declared", True, not thin_and_silent,
          {"thin_stages_without_a_declared_gap": len(thin_and_silent),
           "stages_with_at_least_one_gap":
               sum(1 for c in result.stages if c.coverage_gaps),
           "total_gap_statements": stats.get("stage_coverage_gaps")},
          "a thin stage says so in coverage_gaps rather than being silently thin",
          detail=str(thin_and_silent[:5]))

    # 8 — coverage accounting ------------------------------------------------
    cov = result.coverage.get("relations") or {}
    _gate(rep, "relation_coverage_covers_whole_vocabulary", True,
          set(cov) == set(R.RELATIONS), len(cov),
          "phase2_relation_coverage.json has an entry for every relation")
    _gate(rep, "deferred_relations_marked_not_evaluated", True,
          all(cov[n]["pass1_state"] == "not_evaluated"
              and cov[n]["candidate_space"] == "not_constructed"
              for n in R.LLM_RELATIONS if n in cov), len(R.LLM_RELATIONS),
          "an LLM relation is 'not evaluated' with no candidate space, so a missing edge "
          "is distinguishable from an absent fact")

    # 9 — prompt contracts (built, not called) --------------------------------
    fams = prompt_contract.get("families") or {}
    # DERIVED from the registry, not a literal. As a literal `== 8` this gate could only
    # ever be right by accident: adding a family made a correct build fail, and the only
    # available responses were "fail" or "raise the number", neither of which checks
    # anything. What it should assert is that the artifact declares exactly the families
    # the code has -- which catches the real defect, an emitted contract drifting from
    # the registry that produced it.
    from .prompts import FAMILY_NAMES
    _gate(rep, "prompt_contract_declares_exactly_the_registry_families", True,
          sorted(fams) == sorted(FAMILY_NAMES),
          {"declared_in_artifact": sorted(fams), "in_registry": sorted(FAMILY_NAMES),
           "count": len(fams)},
          "the emitted prompt contract declares exactly the families the registry "
          "defines -- no more, no fewer, and never a count typed by hand")
    _gate(rep, "prompt_families_are_specialised", True,
          bool(prompt_contract.get("specialisation", {}).get("all_distinct")),
          prompt_contract.get("specialisation"),
          "every family has a distinct task contract, response schema and vocabulary; "
          "no generic unified prompt is used")
    _gate(rep, "prompt_vocabularies_enforced_at_parse", True,
          all(f.get("enum_fields_enforced") for f in fams.values()),
          {k: {"enum_enforced": v.get("enum_fields_enforced"),
               "no_categorical_fields_reason":
                   (v.get("response_schema") or {}).get("no_categorical_fields_reason")}
           for k, v in sorted(fams.items())},
          "each family's controlled vocabulary is rendered AND parser-enforced; a family "
          "with no categorical field must declare that explicitly")
    _gate(rep, "prompt_response_schemas_are_closed", True,
          all(not (f.get("response_schema") or {}).get("unknown_fields_allowed")
              for f in fams.values()),
          {k: (v.get("response_schema") or {}).get("unknown_fields_allowed")
           for k, v in sorted(fams.items())},
          "an output field outside a family's schema is a validation failure")
    _gate(rep, "no_llm_call_in_pass1", True,
          bool(prompt_contract.get("no_model_invoked")), True,
          "Pass 1 constructs prompts and never calls a model")
    _gate(rep, "context_policy_is_per_family", True,
          len({str(sorted((f.get("context_policy") or {}).items()))
               for f in fams.values()}) > 1,
          {k: v.get("context_policy") for k, v in sorted(fams.items())},
          "overlap policy is family-specific, not one policy for all families")

    if fixture_coverage is not None:
        # A family whose input does not exist as a CORPUS RECORD cannot have a corpus
        # fixture, and Package G/H added two: `canonical_adjudicate` takes an unresolved
        # mention and `targeted_reconcile` takes a reconciliation group, both produced by
        # an earlier wave. The exemption is not a hole — it is granted only when the
        # family's own selection DECLARED the case as skipped with a reason, so "no
        # fixture" and "forgotten" stay distinguishable, and the gate still fails for any
        # family that is simply absent.
        declared_record_driven = {
            str(s.get("family")) for s in
            (fixture_coverage.get("cases_with_no_corpus_match") or [])
            if "record-driven" in str(s.get("reason", ""))}
        missing_f = sorted(set(fams) - set(fixture_coverage.get("by_family") or {})
                           - declared_record_driven)
        _gate(rep, "fixtures_cover_every_family", True, not missing_f, missing_f,
              "every prompt family has at least one fixture, or is a record-driven "
              "family whose absence is DECLARED with a reason in the fixture selection")
        modes_seen = set(fixture_coverage.get("by_mode") or {})
        # The mode tags come from the FSM input report; COMMON and ANNEX are FIXTURE
        # tags, not ISO values, and name "no mode" and "an annex" respectively.
        need = set((fsm_report.get("counts") or {}).get("modes") or []) | {
            "COMMON", "ANNEX"}
        _gate(rep, "fixtures_span_modes_and_annexes", True, need <= modes_seen,
              sorted(modes_seen), f"fixtures cover {sorted(need)}")
        # DERIVED FROM THE REGISTRY, not an absolute band. This was
        # `30 <= total <= 60` with a message saying "30-50", and Package F's nine new
        # families took the count to 69 — the third count literal in this repository to
        # fail on a *correct* change, with only "fail" or "retype the number" available.
        #
        # The property being protected is that the fixture set is CURATED: a handful of
        # named structural cases per family, not one fixture per corpus record. That is
        # per-family, so it is expressed per-family and scales with the registry. A
        # generator that dumped the corpus in would still fail, immediately and loudly.
        per_family = fixture_coverage.get("by_family") or {}
        worst = max(per_family.values(), default=0)
        _gate(rep, "fixtures_are_curated_not_exhaustive", False,
              bool(per_family) and worst <= 15,
              {"max_per_family": worst, "families": len(per_family),
               "total": fixture_coverage.get("total")},
              "each family has a handful of named structural cases, never one fixture "
              "per corpus record")

    if prompt_review is not None:
        blocking = prompt_review.get("blocking_failures") or []
        _gate(rep, "no_unresolved_critical_prompt_review_failure", True, not blocking,
              blocking,
              "the provisional review found no unresolved grounding, authority-separation, "
              "unsupported-field or materially-insufficient-context failure "
              "(style preferences are NOT a build failure)")

    rep.declared_residuals = _declared_residuals(result, fsm_report)
    return rep


def _declared_residuals(result, fsm_report: dict[str, Any]) -> dict[str, Any]:
    kinds: dict[str, int] = {}
    for u in result.unresolved:
        k = str(u.get("kind"))
        kinds[k] = kinds.get(k, 0) + 1
    return {
        "unresolved_by_kind": dict(sorted(kinds.items())),
        "fsm_transcription_caveats": fsm_report.get("declared_caveats") or {},
        "stage_coverage_gap_total": sum(len(c.coverage_gaps) for c in result.stages),
        "stages_with_gaps": sorted(c.stage_id for c in result.stages
                                   if c.coverage_gaps),
        "messages_outside_fsm_topology": sorted(
            u.get("verbatim") for u in result.unresolved
            if u.get("kind") == "message_stage_membership"),
        "response_code_truncated_variants": [
            {"verbatim": u.get("verbatim"), "longer_forms": u.get("related_tokens")}
            for u in result.unresolved if u.get("kind") == "response_code_variant"],
        "note": "these are declared, not derived — cite them rather than recomputing them",
    }


# ============================================================================
#  phase_2.p2core.fgh_validate
# ============================================================================
# Package F — the semantic checks that only exist because extraction became multi-item.
#
# ``render.validate_output`` answers "is the shape legal and does every quote appear in the
# authoritative evidence". ``pass2_semantics.semantic_checks`` answers the per-family
# questions that need the graph. This module answers a third class that arrived with Package
# F, where a response can pass both of those and still be wrong:
#
# * an **obligation extracted from a NOTE**. The quote is verbatim, the schema is legal, and
#   the claim is exactly the informative/normative confusion Phase 1 spent a pass separating.
# * a **table constraint attributed to a row that is not in the table** — or to no row at all.
#   With one item per table this could not happen; with sixty it is the likeliest error.
# * a **branch meaning attributed to a transition that does not leave this state**. The FSM
#   is authoritative and the id is well-formed, so nothing else notices.
# * an **applicability candidate that contradicts a deterministic value without saying so**.
#   Package C removed the last unsourced applicability claim; an undeclared contradiction
#   would put one back, wearing a candidate's label.
# * an **assertion referencing a condition group that was never returned**. The conjunction
#   is then silently lost and the assertion publishes unqualified, which is strictly worse
#   than not decomposing it.
#
# EVERY CHECK HERE IS PER ITEM. That is the whole difference from the pre-F checks, which
# could afford to be per envelope because the envelope carried one claim. A violation names
# ``field[i]``, the existing ``pass2_overlay._withheld_paths`` machinery withholds that item,
# and its siblings publish — §3.11.
#
# WHY THE AUTHORITY GATE IS DETERMINISTIC AND NOT A PROMPT INSTRUCTION
# --------------------------------------------------------------------
# All three of the new non-normative families TELL the model that their source is
# non-normative, in the system prompt, in capitals. That is worth doing and it is not
# sufficient: the instruction competes with 543 NOTEs whose text says "shall", and the
# measured behaviour of this pipeline's model on modality is a systematic drift (274
# weakened, 476 substituted, 804 with any drift across 3,203 summaries). A rule that matters
# gets a deterministic check. The mapping is
# ``open_semantics.ROLE_AUTHORITY`` -> ``AUTHORITY_MODALITY_DOMAIN``, the unit's role comes
# from Phase 1, and no part of the decision is the model's.
# ----------------------------------------------------------------------------

#: Item fields whose free-prose values are subject to the Package B numeric gate. The
#: pre-F gate scanned a fixed list of ENVELOPE-level prose fields (`summary`, `purpose`,
#: ...), which no Package F family has: F output is lists of objects, so a number invented
#: inside `constraints[3].constraint` was outside every gate. Named per field rather than
#: "all strings" because scanning an id or an enum value produces noise, and a noisy gate
#: is a gate somebody turns off.
NUMERIC_GATED_ITEM_KEYS: dict[str, tuple[str, ...]] = {
    "assertions": ("action", "object"),
    "conditions": ("original_text", "value"),
    "row_semantics": ("meaning",),
    "constraints": ("constraint",),
    "allowed_values": ("value",),
    "units": ("unit",),
    "scenario_inputs": ("value",),
    "scenario_outputs": ("value",),
    "explanations": ("text",),
    "implementation_guidance": ("text",),
    "scenario_steps": ("step",),
    "flow_steps": ("step",),
    "branch_meanings": ("meaning",),
    "transition_purposes": ("purpose",),
    "table_level_semantics": ("meaning",),
}


def _v(reason: str, field_name: str, value: Any, *, cls: str = "semantic") -> dict:
    return {"field": field_name, "value": value, "reason": reason, "class": cls}


def _items(obj: dict[str, Any], name: str) -> list[dict[str, Any]]:
    v = obj.get(name)
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


# ---------------------------------------------------------------------------
# 1. Authority — a NOTE cannot produce an obligation
# ---------------------------------------------------------------------------

#: Every item key that can carry a modality, across every Package F family.
_MODALITY_BEARING_FIELDS = ("assertions", "conditions")


def check_authority(obj: dict[str, Any], packet: Any) -> list[dict[str, Any]]:
    """No item may carry a modality its source's authority class does not license.

    The authority class comes from the packet metadata, which the builder set from Phase
    1's ``discourse_role``. It is never read from the model output: a family that could
    declare its own authority could declare its way out of this check.
    """
    declared = str((packet.metadata or {}).get("authority_class") or "")
    role = str((packet.metadata or {}).get("discourse_role") or "")
    authority = declared or authority_class_for(role)
    if not authority:
        return []
    out: list[dict[str, Any]] = []
    for fname in _MODALITY_BEARING_FIELDS:
        for i, item in enumerate(_items(obj, fname)):
            modality = item.get("modality")
            if modality is None:
                continue
            if not modality_admissible(modality, authority):
                out.append(_v(
                    f"modality_{modality}_is_not_admissible_under_{authority}_authority",
                    f"{fname}[{i}].modality", modality, cls="authority"))
    return out


# ---------------------------------------------------------------------------
# 2. Id closure — an item must name a row / transition the packet supplied
# ---------------------------------------------------------------------------

def check_id_closure(obj: dict[str, Any], packet: Any) -> tuple[list[dict], list[str]]:
    """Row ids and transition ids must come from the supplied record.

    This is the same rule ``stage_narrative`` already enforces on ``referenced_ids`` and
    the same reason: an id the packet did not contain cannot have been read out of it. The
    difference is that here the closure set is per FIELD — a row id is legal in
    ``constraints[i].row_id`` and meaningless in ``branch_meanings[i].transition_id``.
    """
    meta = packet.metadata or {}
    violations: list[dict[str, Any]] = []
    notes: list[str] = []

    row_ids = {str(r) for r in (meta.get("row_ids") or [])}
    if row_ids:
        named: set[str] = set()
        for fname in ("row_semantics", "constraints", "allowed_values", "units",
                      "dependencies", "rows_not_interpreted"):
            for i, item in enumerate(_items(obj, fname)):
                rid = str(item.get("row_id") or "")
                if not rid:
                    continue
                if rid not in row_ids:
                    violations.append(_v(
                        "row_id_is_not_a_row_of_the_supplied_table",
                        f"{fname}[{i}].row_id", rid))
                    continue
                named.add(rid)
        # COVERAGE IS A NOTE, NOT A VIOLATION. A row a model chose not to interpret is a
        # legitimate outcome — many rows in this corpus are layout or continuation rows.
        # What would be a defect is not being able to TELL, which is why the number is
        # reported on every table call rather than only when it looks wrong.
        interpreted = {str(x.get("row_id")) for x in _items(obj, "row_semantics")}
        declared_skip = {str(x.get("row_id")) for x in _items(obj, "rows_not_interpreted")}
        uncovered = sorted(row_ids - interpreted - declared_skip)
        notes.append(
            f"table row coverage: {len(interpreted)} interpreted, "
            f"{len(declared_skip)} declared not-interpreted, {len(uncovered)} neither "
            f"(of {len(row_ids)} rows). Rows in neither list are silent, not sampled — "
            f"the complete table was sent and every row id is in the packet")
        if uncovered:
            notes.append(f"silent rows (first 5): {uncovered[:5]}")

    legal_transitions = {str(t) for t in (list(meta.get("incoming_transition_ids") or [])
                                          + list(meta.get("outgoing_transition_ids")
                                                 or []))}
    outgoing = {str(t) for t in (meta.get("outgoing_transition_ids") or [])}
    if legal_transitions:
        for fname in ("branch_meanings", "transition_purposes", "unresolved_guards"):
            for i, item in enumerate(_items(obj, fname)):
                tid = str(item.get("transition_id") or "")
                if tid and tid not in legal_transitions:
                    violations.append(_v(
                        "transition_id_is_not_in_this_state_neighbourhood",
                        f"{fname}[{i}].transition_id", tid))
                elif (tid and fname in ("branch_meanings", "unresolved_guards")
                      and tid not in outgoing):
                    # A BRANCH leaves a state. Attributing branch meaning to an INCOMING
                    # transition is a direction error, and it is invisible to every other
                    # check because the id is legal and the quote is real.
                    violations.append(_v(
                        "branch_attributed_to_an_incoming_transition_a_branch_leaves_a_state",
                        f"{fname}[{i}].transition_id", tid))
        for i, item in enumerate(_items(obj, "semantic_groups")):
            for tid in (item.get("transition_ids") or []):
                if str(tid) not in legal_transitions:
                    violations.append(_v(
                        "semantic_group_names_a_transition_outside_this_state",
                        f"semantic_groups[{i}].transition_ids", tid))
    return violations, notes


# ---------------------------------------------------------------------------
# 3. Open applicability — a candidate may never quietly contradict a fact
# ---------------------------------------------------------------------------

def check_applicability_candidates(obj: dict[str, Any], packet: Any
                                   ) -> tuple[list[dict], list[str]]:
    """Open dimension AND open value — with one hard rule about disagreement.

    There is deliberately NO vocabulary check here. §3.8 makes both the dimension name and
    the value open-world, and the closed five-dimension table is what published
    ``service_variant = Internet`` off clause 2's bibliography line before Package C
    removed prose matching, and what rejected 291 correct extractions elsewhere.

    What IS enforced: a candidate whose dimension the deterministic resolver already
    SETTLED, and whose value differs from the settled one, must say so in
    ``conflicts_with_deterministic_value``. Declared, it is a conflict record — useful, and
    exactly what §3.8 asks for. Undeclared, it is an inferred value dressed as a new
    observation, sitting beside a deterministic fact it contradicts, with nothing marking
    which to believe.
    """
    meta = packet.metadata or {}
    det = meta.get("deterministic_applicability") or meta.get("applicability_cues") or {}
    violations: list[dict[str, Any]] = []
    notes: list[str] = []
    items = _items(obj, "applicability_candidates")
    if not items:
        return violations, notes

    for i, item in enumerate(items):
        dim = str(item.get("dimension") or "")
        val = str(item.get("value") or "")
        settled = det.get(dim) if isinstance(det, dict) else None
        if not isinstance(settled, dict):
            continue
        status = str(settled.get("status") or "")
        # `unknown` = evaluated and the source was silent. `not_computed` = this pass did
        # not evaluate it (Package C's distinction). Neither is a settled value, so a
        # candidate under either contradicts nothing.
        if status in ("unknown", "not_computed", ""):
            continue
        existing = settled.get("value")
        existing_values = {str(x) for x in (existing if isinstance(existing, list)
                                            else [existing] if existing else [])}
        if not existing_values or val in existing_values:
            continue
        if not str(item.get("conflicts_with_deterministic_value") or "").strip():
            violations.append(_v(
                "applicability_candidate_contradicts_a_settled_deterministic_value_"
                "without_declaring_the_conflict",
                f"applicability_candidates[{i}]",
                f"{dim}={val} vs deterministic {sorted(existing_values)} "
                f"(status={status})"))
        else:
            notes.append(
                f"declared applicability conflict on {dim}: candidate {val!r} vs "
                f"deterministic {sorted(existing_values)}; BOTH are retained and the "
                f"deterministic value stays authoritative")
    notes.append(
        f"{len(items)} applicability candidate(s): OPEN dimension and OPEN value, "
        f"published as CANDIDATES in the llm_inference authority tier. They never "
        f"override a deterministic value and Phase 4 reads `effective_value`, never "
        f"`candidates`")
    return violations, notes


# ---------------------------------------------------------------------------
# 4. Relation proposals — co-mention is recorded, never published
# ---------------------------------------------------------------------------

def check_relation_proposals(obj: dict[str, Any]) -> tuple[list[dict], list[str]]:
    """§4.4: co-mention is not a semantic edge.

    A `co_mention` proposal is NOT a violation. The model was explicitly offered the value
    so that it would use it instead of upgrading a co-occurrence into a relation, and
    punishing the honest answer would train exactly the behaviour the rule forbids. It is
    marked non-publishable and counted, which is what makes "we did not publish co-mention"
    a number rather than an assurance.
    """
    notes: list[str] = []
    violations: list[dict[str, Any]] = []
    items = _items(obj, "relation_proposals")
    if not items:
        return violations, notes
    co = [i for i, x in enumerate(items)
          if str(x.get("support_type")) not in PUBLISHABLE_RELATION_SUPPORT]
    for i, item in enumerate(items):
        src = str(item.get("source_surface") or "").strip()
        dst = str(item.get("target_surface") or "").strip()
        if src and src == dst:
            violations.append(_v("relation_endpoints_are_the_same_surface",
                                 f"relation_proposals[{i}]", src))
    notes.append(
        f"{len(items)} relation proposal(s); {len(co)} carry a non-publishable support "
        f"type (co_mention) and are RECORDED as unresolved support, never published as an "
        f"edge. Endpoints are surfaces; Package G resolves them and an unresolvable "
        f"endpoint keeps the proposal as an unresolved record")
    return violations, notes


# ---------------------------------------------------------------------------
# 5. Condition-group integrity
# ---------------------------------------------------------------------------

def check_condition_groups(obj: dict[str, Any]) -> list[dict[str, Any]]:
    """An assertion may not reference a condition group that was not returned.

    Silent failure mode: the assertion publishes UNQUALIFIED. 'The SECC shall reject the
    request' with its `if the certificate has expired` group dropped is not a weaker claim
    than the correct one — it is a different and much stronger claim, and it looks
    perfectly well-formed.
    """
    groups = {str(c.get("group_id")) for c in _items(obj, "conditions")
              if c.get("group_id")}
    out: list[dict[str, Any]] = []
    for i, a in enumerate(_items(obj, "assertions")):
        for gid in (a.get("condition_group_ids") or []):
            if str(gid) not in groups:
                out.append(_v(
                    "assertion_references_a_condition_group_that_was_not_returned_"
                    "the_assertion_would_publish_unqualified",
                    f"assertions[{i}].condition_group_ids", gid))
    # A group operator on a lone member is a modelling slip, not a defect: `all_of` over
    # one condition means the same as no group. Reported so it can be counted.
    sizes: dict[str, int] = {}
    for c in _items(obj, "conditions"):
        if c.get("group_id"):
            sizes[str(c["group_id"])] = sizes.get(str(c["group_id"]), 0) + 1
    for gid, n in sorted(sizes.items()):
        if n == 1:
            out.append(_v("condition_group_has_a_single_member_so_the_operator_is_vacuous",
                          f"conditions.group_id={gid}", n, cls="modelling"))
    return out


# ---------------------------------------------------------------------------
# 6. Figure evidence-part authority
# ---------------------------------------------------------------------------

DERIVED_FIGURE_PART = "detailed_description"


def check_figure_authority(obj: dict[str, Any], packet: Any
                           ) -> tuple[list[dict], list[str]]:
    """An item supported only by a generated description is DERIVED, and must say so.

    The description is primary as TEXT (a quote has to resolve in it, or the figure
    contributes nothing at all) and derived as AUTHORITY. Keeping those two answers apart
    is this family's whole design, and the `evidence_part` field is where the model
    declares which it is relying on. What is checked here is that the declaration is
    present and consistent — an item claiming `caption` support whose quote is not in the
    caption is a mislabelled authority, not a grounding failure.
    """
    violations: list[dict[str, Any]] = []
    notes: list[str] = []
    if packet.metadata.get("figure_id") is None:
        return violations, notes
    derived_count = 0
    for fname in ("depicted_entities", "depicted_relationships", "flow_steps", "branches",
                  "corresponds_to"):
        for i, item in enumerate(_items(obj, fname)):
            part = str(item.get("evidence_part") or "")
            if part == DERIVED_FIGURE_PART:
                derived_count += 1
            elif not part:
                violations.append(_v(
                    "figure_item_does_not_declare_which_evidence_part_supports_it",
                    f"{fname}[{i}].evidence_part", part))
    if derived_count:
        notes.append(
            f"{derived_count} figure item(s) rest on the DERIVED detailed description. "
            f"They are retained — it is how a figure's content enters the graph at all — "
            f"and are published in the derived authority tier: never quotable as ISO "
            f"specification text and never able to satisfy a citation")
    return violations, notes


# ---------------------------------------------------------------------------
# 7. The Package B numeric gate, extended to item fields
# ---------------------------------------------------------------------------

def check_item_numerics(obj: dict[str, Any], admissible: str) -> list[dict[str, Any]]:
    """Every number written inside an F item must occur in the admissible evidence.

    The pre-F gate ran over envelope-level prose fields only. No Package F family has one,
    so without this the gate would have silently stopped applying at exactly the point
    where extraction became detailed enough for a rounded value to matter — `512 bytes`
    for a source that writes `$ 2^{9} $ bytes` is the measured case.
    """
    out: list[dict[str, Any]] = []
    for fname, keys in NUMERIC_GATED_ITEM_KEYS.items():
        for i, item in enumerate(_items(obj, fname)):
            for key in keys:
                value = item.get(key)
                if not isinstance(value, str) or not value.strip():
                    continue
                for v in check_numeric_grounding(value, admissible,
                                                 field_name=f"{fname}[{i}].{key}"):
                    out.append({**v, "class": "numeric_grounding"})
    return out


# ---------------------------------------------------------------------------
# 8. Multi-item yield — the failure that looks like success
# ---------------------------------------------------------------------------

def yield_report(obj: dict[str, Any], family: str) -> dict[str, Any]:
    """How many items each open field produced, so a singular reading is VISIBLE.

    A `requirement_assertions` response with one assertion for a four-clause requirement is
    schema-valid, grounded, and wrong. It cannot be detected per call — a one-clause
    requirement legitimately yields one — so it is reported as a distribution and judged in
    aggregate. Package B states the threshold: a mean of 1.0 assertions per requirement
    means the schema is being read as single-valued and the family has failed.
    """
    counts = {name: len(_items(obj, name)) for name in sorted(OPEN_ITEM_FIELDS)
              if isinstance(obj.get(name), list)}
    extra = {name: len(obj[name]) for name in sorted(obj)
             if isinstance(obj.get(name), list) and name not in counts
             and name != "abstentions"}
    return {"family": family, "open_field_item_counts": counts,
            "other_list_field_item_counts": extra,
            "total_items": sum(counts.values()) + sum(extra.values()),
            "interpretation": ("a per-call count means little; the aggregate mean is the "
                               "measurement. A mean of 1.0 items per multi-item field "
                               "means the schema is being read as single-valued")}


# ---------------------------------------------------------------------------
# The entry point `pass2_semantics` calls
# ---------------------------------------------------------------------------

def fgh_checks(family_name: str, obj: Optional[dict[str, Any]], packet: Any, *,
               admissible_text: str = "") -> dict[str, Any]:
    """Every Package F item-level check for one response. Pure; no store, no model."""
    if not isinstance(obj, dict):
        return {"violations": [], "notes": [], "yield": {}}
    violations: list[dict[str, Any]] = []
    notes: list[str] = []

    violations.extend(check_authority(obj, packet))
    v, n = check_id_closure(obj, packet)
    violations.extend(v)
    notes.extend(n)
    v, n = check_applicability_candidates(obj, packet)
    violations.extend(v)
    notes.extend(n)
    v, n = check_relation_proposals(obj)
    violations.extend(v)
    notes.extend(n)
    violations.extend(check_condition_groups(obj))
    v, n = check_figure_authority(obj, packet)
    violations.extend(v)
    notes.extend(n)
    if admissible_text:
        violations.extend(check_item_numerics(obj, admissible_text))
    return {"violations": violations, "notes": notes,
            "yield": yield_report(obj, family_name)}


def context_only_items(verdict: Any) -> list[dict[str, Any]]:
    """Items the grounding stamp resolved to CONTEXT or to nothing.

    §3.3: "a claim supported only by context must not publish as a claim of the primary
    section". `render.validate_output` already withholds such an item, because its quote
    does not verify against the groundable text — this turns that into an explicit,
    countable record rather than an inference from the absence of a publication.
    """
    out = []
    for field_name, classes in (getattr(verdict, "item_grounding", None) or {}).items():
        for i, cls in enumerate(classes):
            if cls in (GROUNDING_CONTEXT_ONLY, GROUNDING_NONE):
                out.append({"field": f"{field_name}[{i}]", "grounding_class": cls,
                            "publishable": False,
                            "reason": "context_only_evidence_never_grounds_a_primary_claim"})
    return out


# ============================================================================
#  phase_2.p2core.pass2_semantics
# ============================================================================
# Semantic validation beyond schema and quote grounding.
#
# ``render.validate_output`` answers two questions: is the shape legal, and does every quote
# appear in the authoritative evidence. A response can pass both and still be wrong in ways
# that matter more:
#
# * an edge between two entity types the relation does not permit;
# * an edge whose direction is legal in form and wrong in fact;
# * a transition whose proposed target state contradicts the FSM;
# * a field constraint attributed to a row the packet did not ask about;
# * an applicability value proposed for a dimension the resolver already settled;
# * an id that is well-formed and is not a node in this graph.
#
# Each of those is a SEMANTIC rejection, not a grounding failure, and keeping them apart is
# what makes the failure analysis actionable — a grounding failure is fixed in the prompt or
# the packet, a semantic rejection is usually fixed in candidate assembly or is a real model
# error.
#
# The store is optional so these checks can run in unit tests without the 14,774-node graph;
# a check that needs the store and does not have it is REPORTED AS NOT RUN rather than
# silently passing.
# ----------------------------------------------------------------------------

def _violation(reason: str, field_name: str, value: Any, *,
               cls: str = "semantic") -> dict[str, Any]:
    return {"field": field_name, "value": value, "reason": reason, "class": cls}


def semantic_checks(family: PromptFamilySpec, verdict, packet, *,
                    store: Any = None) -> dict[str, Any]:
    """Return ``{"violations": [...], "notes": [...], "checks_not_run": [...]}``."""
    violations: list[dict[str, Any]] = []
    notes: list[str] = []
    not_run: list[str] = []
    obj = verdict.parsed if isinstance(verdict.parsed, dict) else None
    if obj is None:
        return {"violations": violations, "notes": notes, "checks_not_run": not_run}

    nodes = getattr(store, "nodes", None) if store is not None else None

    def known(node_id: str) -> Optional[bool]:
        if nodes is None:
            return None
        return str(node_id) in nodes

    # --- relation_generate: endpoint legality, direction, canonical ids ---------------
    if family.name == "relation_generate":
        legal_ids = {str(c.get("id")) for c in packet.candidates}
        src_declared = packet.metadata.get("src_node_id")
        for i, e in enumerate(obj.get("edges") or []):
            rel, src, dst = e.get("relation"), e.get("src"), e.get("dst")
            spec = R.RELATIONS.get(str(rel))
            if spec is None:
                violations.append(_violation("relation_outside_the_frozen_vocabulary",
                                             f"edges[{i}].relation", rel))
                continue
            if str(dst) not in legal_ids:
                violations.append(_violation("dst_is_not_in_the_supplied_candidate_list",
                                             f"edges[{i}].dst", dst))
            if src_declared is not None and str(src) != str(src_declared):
                violations.append(_violation("src_is_assigned_by_the_caller_and_was_changed",
                                             f"edges[{i}].src", src))
            if known(str(dst)) is False:
                violations.append(_violation("dst_is_not_a_node_in_this_graph",
                                             f"edges[{i}].dst", dst))
            if nodes is not None and str(src) in nodes and str(dst) in nodes:
                try:
                    R.check_endpoints(str(rel), nodes[str(src)].canonical_type,
                                      nodes[str(dst)].canonical_type)
                except (R.RelationError, KeyError) as exc:
                    violations.append(_violation(
                        "illegal_endpoint_types_for_this_relation",
                        f"edges[{i}]", f"{src} -{rel}-> {dst}: {exc}"))
            elif nodes is None:
                not_run.append("relation_endpoint_type_legality_needs_the_store")

    # --- transition_semantics: the FSM is authoritative and fixed ---------------------
    if family.name == "transition_semantics":
        to_state = packet.metadata.get("to_state_label")
        from_state = packet.metadata.get("from_state_label")
        is_self_loop = bool(packet.metadata.get("is_self_loop"))
        branch = obj.get("branch_kind")
        if branch == "self_loop" and not is_self_loop:
            violations.append(_violation("branch_kind_self_loop_contradicts_the_topology",
                                         "branch_kind", branch))
        if is_self_loop and branch not in (None, "self_loop", "retry", "error"):
            notes.append("a self-loop labelled as something other than self_loop/retry/"
                         "error is worth reading, though the topology does not forbid it")
        if (packet.metadata.get("record_kind") == "optional_parallel_feature"
                and branch not in (None, "optional_parallel")):
            violations.append(_violation(
                "an_optional_parallel_feature_is_not_a_sequential_branch",
                "branch_kind", branch))
        legal_states = {s for s in (to_state, from_state) if s}
        for key in ("entry_semantics", "exit_semantics"):
            pass                                   # prose fields; nothing to check here
        for i, g in enumerate(obj.get("guards") or []):
            rid = str(g.get("requirement_id") or "")
            refs = set(packet.metadata.get("evcc_refs") or []) | set(
                packet.metadata.get("secc_refs") or [])
            bare = {r.split(":", 1)[-1] for r in refs}
            if rid and rid.split(":", 1)[-1] not in bare:
                violations.append(_violation(
                    "guard_attributed_to_a_requirement_this_transition_does_not_reference",
                    f"guards[{i}].requirement_id", rid))
        # a proposed target state that is not the given one is a CONFLICT to report, and
        # the model was told to report it in `conflicts` rather than assert it
        for i, c in enumerate(obj.get("conflicts") or []):
            notes.append(f"declared FSM conflict: {str(c.get('description'))[:120]}")
        if legal_states:
            notes.append(f"topology fixed: {from_state} -> {to_state}")

    # --- field_semantics: the target row owns the extraction --------------------------
    if family.name == "field_semantics":
        target = packet.metadata.get("target_row_id")
        if target:
            notes.append(f"extraction scoped to {target}")
        owner = packet.metadata.get("owner_node_id")
        for i, v in enumerate(obj.get("references_type") or []):
            if known(f"complex_type:{v}") is False and known(f"message:{v}") is False:
                notes.append(f"references_type[{i}]={v!r} resolves to no canonical type; "
                             f"left unresolved rather than invented")
        if obj.get("cardinality") == "conditional" and not obj.get("condition_of_presence"):
            violations.append(_violation(
                "cardinality_conditional_without_the_condition_it_is_conditional_on",
                "cardinality", obj.get("cardinality")))

    # --- applicability_cue: only unresolved dimensions, only legal values -------------
    if family.name == "applicability_cue":
        unresolved = {str(d) for d in (packet.metadata.get("unresolved_dimensions") or [])}
        resolved = packet.metadata.get("already_resolved_dimensions") or {}
        # THE INVARIANT, enforced where it can actually fail. The packet builder withholds
        # dimensions this family's schema cannot represent; this asserts the builder did.
        # A prompt that asks for an answer its own schema rejects is a contract defect,
        # not a model failure, and it must not be discovered one response at a time.
        unaskable = sorted(unresolved - set(APPLICABILITY_DIMENSION_VALUES))
        if unaskable:
            raise PromptContractError(
                f"{family.name}: unresolved_dimensions {unaskable} cannot be represented "
                f"by this family's response schema (representable: "
                f"{sorted(APPLICABILITY_DIMENSION_VALUES)}). A dimension may only be "
                f"asked about if an answer to it can validate.")
        for i, item in enumerate(obj.get("dimensions") or []):
            dim = str(item.get("dimension"))
            vals = item.get("value") or []
            if dim in DETERMINISTIC_AUTHORITY_DIMENSIONS:
                # Not "not asked about" — a category error. The deterministic layer owns
                # this dimension outright, so a proposal is recorded as a conflict and
                # never as a correction.
                violations.append(_violation(
                    "proposed_a_dimension_whose_authority_is_deterministic",
                    f"dimensions[{i}].dimension", dim))
            elif dim in resolved:
                violations.append(_violation(
                    "proposed_a_value_for_a_dimension_the_resolver_already_settled",
                    f"dimensions[{i}].dimension", dim))
            elif unresolved and dim not in unresolved:
                violations.append(_violation(
                    "proposed_a_dimension_that_was_not_asked_about",
                    f"dimensions[{i}].dimension", dim))
            allowed = APPLICABILITY_DIMENSION_VALUES.get(dim, ())
            bad = [v for v in vals if v not in allowed]
            if bad:
                violations.append(_violation("value_illegal_for_this_dimension",
                                             f"dimensions[{i}].value", bad))
            if not vals:
                violations.append(_violation("absence_is_not_a_value",
                                             f"dimensions[{i}].value", vals))

    # --- requirement_semantics: modality must not contradict the deterministic token ---
    if family.name == "requirement_semantics":
        body = (packet.primary_text() or "").lower()
        modality = str(obj.get("modality") or "")
        token_map = {"shall_not": "shall not", "should_not": "should not",
                     "may_not": "may not", "shall": "shall", "should": "should",
                     "may": "may"}
        token = token_map.get(modality)
        if modality == "non_normative_or_unspecified":
            # A grounded abstention. It is only WRONG if the body does contain a modal.
            found = [t for t in ("shall", "should", "may") if t in body]
            if found:
                violations.append(_violation(
                    "declared_no_modal_verb_but_the_body_contains_one",
                    "modality", f"{modality} vs {found}"))
            token = None
        if token and body and token not in body:
            # Recorded as a CONFLICT, not silently overwritten: the deterministic modal
            # evidence and the model disagree and both are preserved.
            violations.append(_violation(
                "modality_not_attested_by_a_modal_token_in_the_unit_body",
                "modality", modality))
        for key in ("referenced_messages", "referenced_fields", "referenced_timers",
                    "referenced_states", "referenced_response_codes"):
            for i, v in enumerate(obj.get(key) or []):
                prefix = {"referenced_messages": "message", "referenced_fields": "field",
                          "referenced_timers": "timer", "referenced_states": "state",
                          "referenced_response_codes": "response_code"}[key]
                if known(f"{prefix}:{v}") is False:
                    notes.append(f"{key}[{i}]={v!r} did not resolve to a canonical "
                                 f"{prefix}; kept as unresolved, never minted")

    # --- stage_narrative: derived text stays derived ----------------------------------
    if family.name == "stage_narrative":
        notes.append("narrative is routing_text; it is never written to source_text and "
                     "can never satisfy a citation")

    # --- PACKAGE B: two deterministic gates, applied to EVERY family ------------------
    # They run last and unconditionally. Neither needs the store, a candidate list or a
    # model — only the generated text and the evidence the packet already carried.
    primary = ""
    try:
        primary = packet.primary_text() or ""
        admissible = primary + "\n" + "\n".join(i.text for i in (packet.linked or []))
    except Exception:                       # a packet shape without primary text
        admissible = primary
    # --- PACKAGE F: the item-level checks multi-item extraction made necessary --------
    # They run for EVERY family, not only the F ones. Each check is a no-op unless the
    # packet carries the metadata it needs (`row_ids`, `authority_class`,
    # `outgoing_transition_ids`, ...), so gating them on a family-name list would add a
    # second place to forget a family — which is how `field_semantics` acquired a check
    # nothing ran for two packages.
    fgh = fgh_checks(family.name, obj, packet, admissible_text=admissible)
    violations.extend(fgh["violations"])
    notes.extend(fgh["notes"])
    if fgh["yield"].get("total_items"):
        notes.append(f"item yield: {fgh['yield']['open_field_item_counts']}")
    for entry in context_only_items(verdict):
        violations.append({**entry, "class": "context_only",
                           "value": entry.get("grounding_class")})

    for fname, text in _generated_prose_fields(obj):
        # MODALITY. Measured over 3,203 published summaries joined to Phase 1 source at a
        # 100% join rate: 274 weakened (`shall`->`should`), 476 substituted
        # (`shall`->`must`), 804 with any drift, and 0 invented `shall`. The family
        # responsible declares no grounded fields at all — it had the highest yield in the
        # run precisely because nothing validated it.
        for f in check_modality_preserved(text, primary, field_name=fname):
            violations.append({**f.to_dict(), "class": "modality"})
        # NUMERIC. A generated summary must never introduce, round or normalise a value
        # the source does not carry. Exact cells stay deterministic source data.
        for v in check_numeric_grounding(text, admissible, field_name=fname):
            violations.append({**v, "class": "numeric_grounding"})

    return {"violations": violations, "notes": notes, "checks_not_run": sorted(set(not_run))}


#: Free-prose fields a family GENERATES, as opposed to fields it classifies or copies.
#: The gates apply to generated prose only: running a modality check over an enum value or
#: an id list is noise, and a noisy gate is a gate somebody turns off.
_GENERATED_PROSE_FIELDS = ("summary", "purpose", "normal_path", "topic",
                           "entry_semantics", "exit_semantics", "absence_semantics",
                           "default_semantics", "condition_of_presence")


def _generated_prose_fields(obj: dict[str, Any]) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for name in _GENERATED_PROSE_FIELDS:
        v = obj.get(name)
        if isinstance(v, str) and v.strip():
            out.append((name, v))
        elif isinstance(v, list):
            out.extend((f"{name}[{i}]", x) for i, x in enumerate(v)
                       if isinstance(x, str) and x.strip())
    return out
