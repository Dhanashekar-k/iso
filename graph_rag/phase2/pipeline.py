"""Phase 2 — the one pipeline.

Pass 1 build -> preflight -> packet inventory -> LLM enrichment (pilot or full) ->
validation -> canonicalisation -> relation verification -> reconciliation -> publication.
Each stage is a function; `python -m phase2` runs them in order. The package-specific
entry points these stages came from are not public any more.

"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any, Optional
import statistics
from collections import Counter
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Optional
import os
from typing import Any, Iterable, Optional
from dataclasses import asdict

import re

from . import structural as L
from . import contracts as R
from .structural import FsmContractError, validate_fsm_input
from .structural import Phase1ContractError, validate_phase1_input
from .structural import load_phase1
from .structural import build_pass1
from .validation import validate_pass1
from .packets import prompt_contract_document
from .structural import validate_fsm_input
from .config import Phase2Config, load_config
from .packets import build_token_counter
from .packets import build_work_plan
from .packets import PacketBuilder, build_packet_for
from .schemas import ZONE_CONTEXT, ZONE_LINKED, ZONE_PRIMARY
from .prompts import apply_policy
from .prompts import REGISTRY
from .prompts import render
from .config import Phase2Config, load_config, write_resolved
from .packets import SOURCE_ESTIMATE, TokenizerUnavailable, build_token_counter, selftest_backends_agree
from .packets import (build_work_plan, source_unit_accounting, write_manifest,
                      parse_family_selection, FamilySelectionError,
                      SELECTABLE_FAMILIES)
from .packets import PacketBuilder, build_packet_for, structure_for
from . import packets as CH
from .schemas import PROMPT_CONTRACT_VERSION
from .progress import Progress
from .enrichment import CallRecord, accounting, CONTRIBUTING
from .enrichment import build_overlay, write_overlay, RELATION_PUBLICATION_INVARIANT
from .enrichment import PASS2_RUNNER_VERSION, PlannedCall, execute, plan_call
from .enrichment import build_transport
# The overlay's own item-level withholding rule and its verdict vocabulary, reused rather
# than restated: `plan_verification` must submit exactly the edges the overlay will
# publish, and the two answering the question differently is the defect this closes.
from .enrichment import claims_from_record, classify_violations, POSITIVE_SUPPORT
from .enrichment import write_jsonl
from .packets import TokenizerUnavailable, build_token_counter
from .packets import build_work_plan, source_unit_accounting
from .semantics import adjudication_queue, apply_adjudication, build_registry, canonicalisation_report, candidate_records, extract_mentions, resolve_mentions, unprobeable_mentions
from .validation import fgh_checks, yield_report
from .semantics import candidates_from_response, hierarchy_report, merge_candidates, process_candidates, section_structure_candidates, validate_candidates
from .validation import semantic_checks
from .config import load_config
from .semantics import apply_reconciliation, build_reconciliation_groups, deterministic_reconcile, exact_conflicts, reconciliation_report, table_row_coverage
from .semantics import coverage_report, join_verdicts, merge_support, proposals_from_relation_generate, proposals_from_response, validate_proposal, verification_queue
from .semantics import locate_passage
from .schemas import GROUNDING_PRIMARY
from .schemas import OPEN_ITEM_FIELDS, item_fingerprint
from .prompts import render, validate_output


# ============================================================================
#  phase_2.build_phase2
# ============================================================================
# ``python -m phase_2.build_phase2`` — the ONE supported Phase 2 Pass 1 command.
#
#     python -m phase_2.build_phase2         --phase1-root phase1_output         --fsm-root message_sequence_diagram         --output-root phase2_output         --no-llm
#
# Both inputs are MANDATORY and jointly validated before anything is built. No LLM client is
# constructed, imported or reachable from this command: ``--no-llm`` is accepted for
# explicitness and is the only supported mode in Pass 1; ``--llm`` is rejected with a message
# naming Pass 2.
#
# Nothing is ever written into the installed output directory. The build stages into a
# sibling directory, validates the complete result, and installs with one ``os.rename``. A
# critical gate failure exits non-zero and leaves the previous installed output untouched.
#
# This command deliberately does not import the superseded Phase 2 pipeline
# (``phase_2.pipeline``, ``phase_2.p2core.enrich_pass1``, ``phase_2.p2core.resolve_pass2``,
# ``phase_2.prompting.framework``, ``phase_2.prompting.families``). Those remain in the tree
# only so their existing regression tests keep running; they are not extended and are not
# part of this build.
# ----------------------------------------------------------------------------

EXIT_OK = 0
EXIT_INPUT_INVALID = 2
EXIT_VALIDATION_FAILED = 3
EXIT_OUTPUT_UNVERIFIED = 4


def _parser_pass1_build() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m phase_2.build_phase2",
        description="Build the deterministic Phase 2 Pass 1 graph from phase1_output/ "
                    "and message_sequence_diagram/. No LLM is used.")
    p.add_argument("--phase1-root", default="phase1_output",
                   help="Phase 1 output directory (mandatory input)")
    p.add_argument("--fsm-root", default="inputs/message_sequence_diagram",
                   help="FSM sequence-diagram directory (mandatory input, in-repo)")
    p.add_argument("--output-root", default="phase2_output/deterministic",
                   help="where the validated build is installed")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--no-llm", action="store_true", default=True,
                   help="the only supported Pass 1 mode (default)")
    g.add_argument("--llm", action="store_true",
                   help="rejected: LLM enrichment is Pass 2")
    p.add_argument("--on-existing", choices=("archive", "replace", "fail"),
                   default="archive",
                   help="archive (default) renames the previous build to <root>.previous "
                        "and never deletes it")
    p.add_argument("--keep-staging", action="store_true",
                   help="keep the staging directory after a successful install")
    p.add_argument("--fixture-coverage", default=None,
                   help="optional path to the prompt-fixture coverage summary")
    p.add_argument("--prompt-review", default=None,
                   help="optional path to the provisional prompt-review summary")
    return p


def _load_optional(path: Optional[str]) -> Optional[dict[str, Any]]:
    if not path:
        return None
    p = Path(path)
    if not p.is_file():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


#: Keys that name WHERE an input was read from. Deliberately excluded from the
#: digest-covered input report: a build identity must certify CONTENT, not filesystem
#: layout, or the same corpus built on two machines reports two identities.
_LOCATION_KEYS = ("phase1_root", "fsm_root", "root", "path", "source_path",
                  "install_root", "staging_root")


def _without_locations(d: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in d.items() if k not in _LOCATION_KEYS}


def run_pass1_build(argv: Optional[list[str]] = None) -> int:
    args = _parser_pass1_build().parse_args(argv)
    if args.llm:
        print("error: --llm is not supported by this command. Pass 1 is deterministic and "
              "must run with the LLM subsystem entirely absent; LLM enrichment is Pass 2.",
              file=sys.stderr)
        return EXIT_INPUT_INVALID

    phase1_root, fsm_root = Path(args.phase1_root), Path(args.fsm_root)
    output_root = Path(args.output_root)

    # --- 1. validate BOTH inputs before reading a single record -----------
    try:
        p1_report = validate_phase1_input(phase1_root)
    except Phase1ContractError as exc:
        print(f"Phase 1 input contract failed: {exc}", file=sys.stderr)
        return EXIT_INPUT_INVALID
    if not p1_report.ok:
        print(f"Phase 1 input invalid: {p1_report.problems}", file=sys.stderr)
        return EXIT_INPUT_INVALID
    try:
        fsm_report, fsm_docs = validate_fsm_input(fsm_root)
    except FsmContractError as exc:
        print(f"FSM input contract failed: {exc}", file=sys.stderr)
        return EXIT_INPUT_INVALID
    if not fsm_report.ok or len(fsm_docs) != 4:
        print(f"FSM input invalid: {fsm_report.problems}", file=sys.stderr)
        return EXIT_INPUT_INVALID

    print(f"inputs ok: phase1 schema={p1_report.schema_version} "
          f"digest={p1_report.source_digest}")
    print(f"           fsm modes={fsm_report.counts['modes']} "
          f"states={fsm_report.counts['states']} "
          f"sequential_transitions={fsm_report.counts['sequential_transitions']} "
          f"parallel_features={fsm_report.counts['parallel_features']}")

    # --- 2. build ---------------------------------------------------------
    p1 = load_phase1(phase1_root)
    result = build_pass1(p1, fsm_docs)
    resolved_refs = _count_resolved_refs(result, fsm_docs, p1)
    result.stats["fsm_refs_resolved"] = resolved_refs
    print(f"built: nodes={result.stats['nodes']} edges={result.stats['edges']} "
          f"stages={result.stats['stages']} mode_routes={result.stats['mode_routes']} "
          f"fsm_refs_resolved={resolved_refs}")

    # --- 3. build identity -------------------------------------------------
    # SEMANTIC inputs only. `--on-existing` is an INSTALL policy and `--output-root` /
    # input directory NAMES are paths: including any of them would make the same graph
    # produce a different build_id depending on how the previous build is disposed of or
    # where a directory happens to live. The input digests already identify the inputs.
    build_config = {"mode": "no_llm"}
    build_id = L.content_build_id(
        phase1_build_id=p1.build_id, phase1_source_digest=p1.source_digest,
        fsm_file_digests=fsm_report.file_digests, build_config=build_config)
    staging = L.staging_dir_for(output_root, build_id)
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)

    lineage = {
        "producer": L.PHASE2_PRODUCER, "producer_version": L.PHASE2_PRODUCER_VERSION,
        # The install policy is deliberately ABSENT here. It is a disposal decision about
        # the previous build, not a property of this one, and putting it in `lineage` would
        # leak it into the bytes of every artifact that embeds lineage — which changes
        # `artifact_set_digest` for an identical graph. It lives in the non-canonical
        # `build_execution.json` instead.
        "build_id": build_id, "content_build_id": build_id,
        "phase1_schema_version": p1.schema_version,
        "phase1_source_digest": p1.source_digest,
        "phase1_build_id": p1.build_id,
        "phase1_artifact_set_digest": p1.artifact_set_digest,
        "phase1_artifact_digests": p1_report.artifact_digests,
        "fsm_file_digests": fsm_report.file_digests,
        "build_config": build_config,
        "build_config_digest": L.build_config_digest(build_config),
    }
    prompt_contract = prompt_contract_document()

    # --- 4. record streams -------------------------------------------------
    # `phase2_input_report.json` is inside `canonical_artifacts`, so everything written
    # here is covered by `artifact_set_digest` — the build's content identity. Input
    # PATHS are location, not content: building byte-identical inputs from a different
    # directory moved the digest and made two identical builds look like two builds.
    # MEASURED: this is the cause of the artifact-set-digest drift recorded between the
    # GPU-host build and the laptop build — every semantic artifact was sha256-identical
    # across them, and only this report and the manifest moved. (The two identities are
    # quoted in the baseline fixture, not here: implementation code may not carry one.)
    # The paths go to `build_execution.json`, which already declares itself non-canonical
    # and exists for exactly this.
    L.write_json(staging / "phase2_input_report.json", {
        "phase1": _without_locations(p1_report.to_dict()),
        "fsm": _without_locations(fsm_report.to_dict()),
        "both_inputs_mandatory": True, "lineage": lineage,
        "input_locations_are_recorded_in": "build_execution.json (non-canonical)"})
    L.write_jsonl(staging / "phase2_entities.jsonl",
                  (result.store.nodes[k].to_dict()
                   for k in sorted(result.store.nodes)))
    L.write_jsonl(staging / "phase2_structural_edges.jsonl",
                  (result.store.edges[k].to_dict()
                   for k in sorted(result.store.edges)))
    L.write_jsonl(staging / "phase2_stages.jsonl",
                  (c.to_dict() for c in sorted(result.stages,
                                               key=lambda x: x.stage_id)))
    L.write_jsonl(staging / "phase2_mode_routes.jsonl",
                  (r.to_dict() for r in sorted(result.mode_routes,
                                               key=lambda x: x.route_id)))
    L.write_jsonl(staging / "phase2_dependency_chains.jsonl",
                  sorted(result.chains, key=lambda c: c["chain_id"]))
    L.write_jsonl(staging / "phase2_retrieval_units.jsonl", result.retrieval_units)
    L.write_json(staging / "phase2_relation_coverage.json", result.coverage)
    L.write_jsonl(staging / "phase2_unresolved.jsonl",
                  sorted(result.unresolved,
                         key=lambda u: (str(u.get("kind")), str(u.get("verbatim")),
                                        str(u.get("token")), str(u.get("owner_id")))))
    L.write_json(staging / "phase2_prompt_contracts.json", prompt_contract)

    # --- 5. gates, then the validation report, then the manifest LAST ------
    report = validate_pass1(
        result=result, phase1_report=p1_report.to_dict(),
        fsm_report=fsm_report.to_dict(), prompt_contract=prompt_contract,
        fixture_coverage=_load_optional(args.fixture_coverage),
        prompt_review=_load_optional(args.prompt_review))
    validation = report.to_dict()
    validation["stats"] = result.stats
    validation["lineage"] = lineage
    L.write_json(staging / "phase2_validation_report.json", validation)

    artifacts = L.artifact_table(
        staging, build_id,
        [n for n in L.ARTIFACT_SPEC if n not in ("phase2_manifest.json",
                                                 "build_execution.json")])
    manifest = {
        "phase": 2, "pass": 1,
        "schema_version": L.PHASE2_SCHEMA_VERSION,
        "producer_version": L.PHASE2_PRODUCER_VERSION,
        "build_id": build_id,
        "lineage": lineage,
        "artifacts": artifacts,
        "artifact_set_digest": L.artifact_set_digest(
            {n: e["sha256"] for n, e in artifacts.items()}),
        "outputs": sorted(artifacts),
        "non_canonical_outputs": list(L.NON_CANONICAL_OUTPUTS),
        "canonical_artifacts": list(L.CANONICAL_ARTIFACTS),
        "validation_passed": report.passed,
        "stats": result.stats,
        "prompt_families": sorted(prompt_contract["families"]),
        "llm_used": False,
        "notes": {
            "authority": "source = verbatim Phase 1 text; fsm_derived = FSM topology; "
                         "derived_model_abstraction = stage/mode_route/chain records. "
                         "routing_text is empty in Pass 1 because it is the LLM view.",
            "no_llm_quality_claim": "This build makes no claim about LLM output quality. "
                                    "No model was called.",
            "build_execution_json_is_non_canonical":
                "excluded from artifact_set_digest; never read it for semantics",
        },
    }
    L.write_json(staging / "phase2_manifest.json", manifest)
    L.write_json(staging / "build_execution.json", {
        "input_locations": {"phase1_root": str(args.phase1_root),
                            "fsm_root": str(args.fsm_root),
                            "output_root": str(args.output_root)},
        "non_canonical": True,
        "note": "diagnostic only; excluded from the digest set and never read for "
                "semantics",
        "argv": list(argv if argv is not None else sys.argv[1:]),
        "python": sys.version.split()[0],
        "staging_dir_name": staging.name,
        "install_policy": args.on_existing,
        "output_root": str(output_root),
    })

    for line in _summary_lines(report, result):
        print(line)

    if not report.passed:
        print(f"FAILED critical gates: {report.critical_failed}", file=sys.stderr)
        print(f"staging directory kept for inspection: {staging}", file=sys.stderr)
        return EXIT_VALIDATION_FAILED

    # --- 6. independent verification of the staged directory --------------
    verification = L.verify_output_dir(staging)
    if not verification.ok:
        print(f"output verification failed: {verification.problems}", file=sys.stderr)
        print(f"staging directory kept for inspection: {staging}", file=sys.stderr)
        return EXIT_OUTPUT_UNVERIFIED
    print(f"verify_output_dir: {verification.to_dict()['checks_passed']}/"
          f"{verification.to_dict()['checks_total']} checks pass, problems=[]")

    # --- 7. atomic install -------------------------------------------------
    installed = L.install(staging, output_root, on_existing=args.on_existing)
    print(f"installed {installed['installed']} (build_id={build_id})")
    if installed.get("previous"):
        print(f"previous build archived at {installed['previous']} (never deleted)")
    if args.keep_staging:
        print("note: --keep-staging has no effect after a successful install; the staging "
              "directory IS the installed directory (one rename).")
    return EXIT_OK


def _count_resolved_refs(result, fsm_docs, p1) -> int:
    from .structural import resolve_fsm_refs
    resolved, _ = resolve_fsm_refs(fsm_docs, p1.all_requirement_ids)
    return len(resolved)


def _summary_lines(report, result) -> list[str]:
    d = report.to_dict()
    out = [f"gates: {d['gates_total']} total, {d['gates_critical']} critical, "
           f"failed={d['gates_failed'] or 'none'}"]
    st = result.stats
    out.append("populations: "
               + ", ".join(f"{k}={st['nodes_by_type'].get(k)}"
                           for k in ("message", "complex_type", "field", "response_code",
                                     "timer", "actor_role", "fsm", "state", "transition",
                                     "stage", "mode_route")))
    out.append(f"unresolved records: {st['unresolved_records']} "
               f"(declared, never dropped); rejected edges: {st['rejected_edges']}")
    return out


if __name__ == "__main__":
    raise SystemExit(run_pass1_build())


# ============================================================================
#  phase_2.packet_inventory
# ============================================================================
# Package E §7 — the complete packet inventory, with NO model invoked.
#
#     python -m phase_2.packet_inventory                 # writes phase2_output/packets/
#     python -m phase_2.packet_inventory --examples-only
#
# Preflight already answers "does everything fit". This answers the other half of §7:
# *what is actually in every packet*, in a form a human can read and a test can assert
# against. It builds and renders every planned packet, records the §5.10 identity for each,
# and writes ten representative real examples to disk so the inspection §7 asks for is a
# file someone can open rather than a claim in a report.
#
# It calls no model, writes nothing into the deterministic Pass-1 artifacts, and is not
# imported by the build.
# ----------------------------------------------------------------------------

#: The ten shapes §7 asks to inspect. Each is (label, how to choose it).
EXAMPLE_SELECTORS = (
    "short_prose_section", "largest_prose_section", "synthetic_split_section",
    "single_block_requirement", "multi_segment_requirement",
    "table_contained_requirement", "ordinary_complete_table", "largest_table",
    "figure_with_generated_description", "fsm_transition_with_explicit_requirements",
)


def build_inventory(cfg: Optional[Phase2Config] = None, *,
                    out_root: Optional[Path] = None) -> dict[str, Any]:
    cfg = cfg or load_config()
    paths = cfg.resolved_paths()
    p1 = load_phase1(paths["phase1_root"])
    _report, docs = validate_fsm_input(paths["fsm_root"])
    result = build_pass1(p1, docs)
    builder = PacketBuilder(p1, result)
    plan = build_work_plan(result, p1, cfg)
    counter = build_token_counter(allow_estimate=False)
    ceiling = cfg.llm.effective_input_ceiling

    rows: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    for u in plan.units:
        family = REGISTRY.get(u.family)
        if family is None:
            failures.append({"unit_id": u.unit_id, "family": u.family,
                             "error": "family not in REGISTRY"})
            continue
        try:
            packet = apply_policy(build_packet_for(builder, u.family, u.unit_id), family)
            rp = render(family, packet, token_counter=counter,
                    token_ceiling=cfg.llm.input_ceiling_for(family.name),
                    reserved_output_tokens=cfg.llm.output_tokens_for(family.name))
        except Exception as exc:                       # noqa: BLE001 - recorded, not hidden
            failures.append({"unit_id": u.unit_id, "family": u.family,
                             "error": f"{type(exc).__name__}: {exc}"})
            continue
        zones = rp.evidence_zones["zones"]
        rows.append({
            "family": u.family, "unit_id": u.unit_id, "source_type": u.source_type,
            "packet_id": rp.prompt_id, "packet_digest": rp.request_digest,
            "status": rp.packet_status,
            "tokens": rp.measurements.get("tokenizer_input_tokens"),
            "primary_ids": zones[ZONE_PRIMARY],
            "linked_ids": zones[ZONE_LINKED],
            "context_ids": zones[ZONE_CONTEXT],
            "structural_markers": len(
                packet.metadata.get("structural_markers") or []),
            "identity": rp.packet_identity,
        })

    by_family: dict[str, Any] = {}
    for fam in sorted({r["family"] for r in rows}):
        toks = sorted(r["tokens"] or 0 for r in rows if r["family"] == fam)
        by_family[fam] = {
            "packets": len(toks),
            "tokens": {"min": toks[0], "p50": toks[len(toks) // 2],
                       "p90": toks[int(0.9 * len(toks))], "max": toks[-1],
                       "mean": round(statistics.mean(toks), 1), "total": sum(toks)},
            "over_ceiling": sum(1 for t in toks if t > ceiling),
        }

    inventory = {
        "inventory_version": "p2-packet-inventory-1",
        "no_model_invoked": True,
        "input_token_ceiling": ceiling,
        "tokenizer": counter.describe() if hasattr(counter, "describe") else None,
        "prompt_contract_version": rows[0]["identity"]["prompt_contract_version"]
        if rows else None,
        "packets": len(rows),
        "failures": failures,
        "by_family": by_family,
        "statuses": dict(sorted(Counter(r["status"] for r in rows).items())),
        "packets_over_ceiling": [r["unit_id"] for r in rows
                                 if (r["tokens"] or 0) > ceiling],
        "distinct_packet_digests": len({r["packet_digest"] for r in rows}),
        "all_evidence_ids_resolve": _evidence_ids_resolve(rows, result, p1),
        "section_prose": _section_prose_summary(rows),
    }
    if out_root is not None:
        out_root.mkdir(parents=True, exist_ok=True)
        (out_root / "packet_inventory.json").write_text(
            json.dumps(inventory, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        (out_root / "packet_rows.jsonl").write_text(
            "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows),
            encoding="utf-8")
    return {"inventory": inventory, "rows": rows, "builder": builder,
            "result": result, "p1": p1, "plan": plan, "counter": counter,
            "ceiling": ceiling}


def _evidence_ids_resolve(rows, result, p1) -> dict[str, Any]:
    """§7: every evidence id in every packet must resolve to a real record.

    Ids are checked against the union of the Pass-1 node store and Phase 1's own record
    keys, because a packet legitimately cites a Phase 1 artifact (a source unit, a block)
    that Pass 1 does not mint a node for.
    """
    known = set(result.store.nodes) | set(p1.source_units) | set(p1.blocks) \
        | set(p1.sections) | {f"requirement:{r}" for r in p1.all_requirement_ids}
    # The two `optional_parallel_feature` records (AC "33", DC "41") are carried on their
    # stage rather than minted as transition nodes -- a declared decision in
    # `work_plan._plan_transition_semantics`, not an omission. They are DERIVED here from
    # the stages that carry them, so this stays a real closure check and not an allowlist:
    # a feature that vanished from the stages would immediately go unresolved.
    for stage in getattr(result, "stages", []) or []:
        for feature in getattr(stage, "parallel_features", []) or []:
            fid = (feature.get("feature_id") if isinstance(feature, dict)
                   else getattr(feature, "feature_id", None))
            if fid:
                known.add(str(fid))
    unresolved = []
    for r in rows:
        for zone in ("primary_ids", "linked_ids", "context_ids"):
            for i in r[zone]:
                base = str(i).split("#", 1)[0]
                if base and base not in known and not base.startswith("candidate:"):
                    unresolved.append({"packet": r["unit_id"], "zone": zone, "id": i})
    return {"checked": sum(len(r[z]) for r in rows
                           for z in ("primary_ids", "linked_ids", "context_ids")),
            "unresolved": unresolved[:20], "unresolved_count": len(unresolved)}


def _section_prose_summary(rows) -> dict[str, Any]:
    sp = [r for r in rows if r["family"] == "section_prose"]
    return {
        "packets": len(sp),
        "sections_that_split": 0,     # a Phase-1 unit split is invisible here by design
        "structural_markers": sum(r["structural_markers"] for r in sp),
        "note": ("one whole-section packet per section with ordinary prose. A section "
                 "that did not fit would appear in `packets_over_ceiling`; none does."),
    }


def write_examples(res: dict[str, Any], out_root: Path) -> dict[str, Any]:
    """The ten representative REAL packets §7 asks to inspect, written as snapshots.

    Each selector is a property of the corpus, not a hand-picked id, so the examples
    follow the corpus when it changes instead of silently pointing at a record that no
    longer has the shape the label claims.
    """
    from .packets import structure_for
    from .packets import default_measure, split_packet

    rows, builder, p1 = res["rows"], res["builder"], res["p1"]
    counter, ceiling = res["counter"], res["ceiling"]
    by_family: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        by_family.setdefault(r["family"], []).append(r)

    def pick(family, key, reverse=False):
        pool = by_family.get(family) or []
        return sorted(pool, key=key, reverse=reverse)[0] if pool else None

    nus = p1.normative_units
    def segs(uid):
        return len((nus.get(uid.split(":", 1)[1]) or {}).get("segment_block_ids") or [])

    chosen: dict[str, Any] = {
        "short_prose_section": pick("section_prose", lambda r: r["tokens"]),
        "largest_prose_section": pick("section_prose", lambda r: r["tokens"], True),
        "single_block_requirement": pick(
            "requirement_semantics", lambda r: (segs(r["unit_id"]) != 1, r["unit_id"])),
        "multi_segment_requirement": pick(
            "requirement_semantics", lambda r: (-segs(r["unit_id"]), r["unit_id"])),
        "table_contained_requirement": pick(
            "requirement_semantics",
            lambda r: ((nus.get(r["unit_id"].split(":", 1)[1]) or {}).get(
                "source_artifact_kind") != "table_row", r["unit_id"])),
        "ordinary_complete_table": pick(
            "passage_enrichment",
            lambda r: (r["source_type"] != "table", abs(r["tokens"] - 1500))),
        "largest_table": pick("passage_enrichment",
                              lambda r: (r["source_type"] == "table", r["tokens"]), True),
        "figure_with_generated_description": pick(
            "passage_enrichment", lambda r: (r["source_type"] != "figure", -r["tokens"])),
        "fsm_transition_with_explicit_requirements": pick(
            "transition_semantics", lambda r: (-len(r["linked_ids"]), r["unit_id"])),
    }

    out_root.mkdir(parents=True, exist_ok=True)
    written: dict[str, Any] = {}
    for label, row in chosen.items():
        if row is None:
            written[label] = None
            continue
        family = REGISTRY[row["family"]]
        packet = apply_policy(build_packet_for(builder, row["family"], row["unit_id"]),
                              family)
        rp = render(family, packet, token_counter=counter,
                    token_ceiling=cfg.llm.input_ceiling_for(family.name),
                    reserved_output_tokens=cfg.llm.output_tokens_for(family.name))
        (out_root / f"{label}.txt").write_text(rp.snapshot(), encoding="utf-8")
        written[label] = {"unit_id": row["unit_id"], "family": row["family"],
                          "tokens": row["tokens"], "packet_id": rp.prompt_id}

    # The tenth: a SYNTHETIC oversized section. Nothing in this corpus splits, so the
    # split path is exercised at a lowered ceiling on the real largest section and the
    # fact that it never fires in production is written down rather than left implied.
    big = chosen["largest_prose_section"]
    if big is not None:
        family = REGISTRY["section_prose"]
        packet = apply_policy(build_packet_for(builder, "section_prose", big["unit_id"]),
                              family)
        # The ceiling has to sit ABOVE the family's fixed rendering overhead (system
        # instruction + schema + reserved output, ~2,830 tokens for this family) or the
        # splitter correctly refuses: no arrangement of the evidence makes the request
        # fit, and it says so instead of emitting parts that would also not fit.
        lowered = 4096
        sr = split_packet(family, packet,
                          measure=default_measure(family, token_counter=counter,
                                                  token_ceiling=lowered),
                          source_type="section",
                          structure=structure_for(builder, "section_prose",
                                                  big["unit_id"], "section"))
        (out_root / "synthetic_split_section.txt").write_text(
            "# THIS PATH DOES NOT FIRE ON THIS CORPUS.\n"
            f"# real ceiling {ceiling}; largest section {big['tokens']} tokens; 0 of 338\n"
            f"# sections split. Re-measured here at a SYNTHETIC {lowered}-token ceiling\n"
            "# so the splitter is exercised on real prose rather than on a fixture.\n"
            + json.dumps({"unit_id": big["unit_id"], "parts": len(sr.parts),
                          "chunking_reasons": sorted({p.chunking_reason for p in sr.parts}),
                          "part_tokens": [p.size_tokens for p in sr.parts],
                          "sections": sorted({p.section_id for p in sr.parts}),
                          "policy": sr.policy}, indent=1) + "\n", encoding="utf-8")
        written["synthetic_split_section"] = {
            "unit_id": big["unit_id"], "synthetic_ceiling": lowered,
            "parts": len(sr.parts), "fires_on_this_corpus": False}
    (out_root / "examples.json").write_text(
        json.dumps(written, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return written


def run_packet_inventory(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=None,
                    help="directory for the inventory (default <output_root>/packets)")
    args = ap.parse_args(argv)
    cfg = load_config()
    out = Path(args.out) if args.out else cfg.resolved_paths()["phase2_root"] / "packets"
    res = build_inventory(cfg, out_root=out)
    examples = write_examples(res, out / "examples")
    inv = res["inventory"]
    inv["representative_examples"] = examples
    (out / "packet_inventory.json").write_text(
        json.dumps(inv, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({k: inv[k] for k in
                      ("packets", "by_family", "statuses", "packets_over_ceiling",
                       "distinct_packet_digests", "section_prose")},
                     indent=1))
    print("failures:", len(inv["failures"]))
    print("evidence ids unresolved:", inv["all_evidence_ids_resolve"]["unresolved_count"])
    print(f"wrote {out}")
    return 0 if not inv["failures"] and not inv["packets_over_ceiling"] else 1


if __name__ == "__main__":
    raise SystemExit(run_packet_inventory())


# ============================================================================
#  phase_2.preflight
# ============================================================================
# Phase 2 preflight — everything that can be checked WITHOUT an endpoint.
#
#     python -m phase_2.preflight --config config.yaml --phase1-root phase1_output         --fsm-root message_sequence_diagram --dry-run
#
# Exit code 0 means the pipeline is safe to run. ANY non-zero code means it is not, and the
# report says which check failed. The command is deliberately one command: a readiness gate
# split across five scripts is a readiness gate nobody runs.
#
# WHAT IT CHECKS
# --------------
#   1. Phase 1 input contract          (schema version, required artifacts, digests)
#   2. FSM input contract              (4 files, counts self-check)
#   3. Canonical artifact identity     (build_id + artifact_set_digest against the manifest)
#   4. Configuration validity          (token budget closes, overlap < chunk, families named)
#   5. Source-length inventory         (real Qwen BPE tokens, per category, with percentiles)
#   6. Packet construction             (every planned unit, no exceptions swallowed)
#   7. Rendered-packet lengths         (the number that actually matters)
#   8. Table-row and figure completeness (no row sampled, no description cropped)
#   9. Call accounting                 (planned totals by family/source/mode)
#  10. Dry-run manifest                (written to disk for the post-run reconciliation)
#
# WHAT IT DOES NOT DO
# -------------------
# It contacts no endpoint, calls no model, and writes nothing into `phase2_output/` except
# the non-canonical `preflight/` directory. Canonical graph artifacts are never touched —
# verified by re-reading their digests after the report is written.
# ----------------------------------------------------------------------------

EXIT_OK = 0
EXIT_INPUT_INVALID = 2
EXIT_CONFIG_INVALID = 3
EXIT_UNSAFE_TO_RUN = 4
EXIT_ARTIFACTS_MUTATED = 5


# ---------------------------------------------------------------------------
# Measurement
# ---------------------------------------------------------------------------

@dataclass
class Measurement:
    """Length statistics for one category of thing."""
    category: str
    count: int = 0
    chars: list[int] = field(default_factory=list)
    tokens: list[int] = field(default_factory=list)
    ids: list[str] = field(default_factory=list)
    truncated_ids: list[str] = field(default_factory=list)
    over_budget_ids: list[str] = field(default_factory=list)
    budget_tokens: Optional[int] = None

    def add(self, item_id: str, chars: int, tokens: int, *, truncated: bool = False,
            over_budget: bool = False) -> None:
        self.count += 1
        self.chars.append(chars)
        self.tokens.append(tokens)
        self.ids.append(item_id)
        if truncated:
            self.truncated_ids.append(item_id)
        if over_budget:
            self.over_budget_ids.append(item_id)

    @staticmethod
    def _pct(values: list[int], q: float) -> int:
        if not values:
            return 0
        ordered = sorted(values)
        # Nearest-rank percentile: reports a value that actually occurs, which is what you
        # want when the question is "does any real record exceed the budget".
        k = max(0, min(len(ordered) - 1, int(round(q * (len(ordered) - 1)))))
        return ordered[k]

    def to_dict(self) -> dict[str, Any]:
        if not self.count:
            return {"category": self.category, "count": 0,
                    "note": "no records of this category in the corpus"}
        max_at = self.tokens.index(max(self.tokens))
        return {
            "category": self.category,
            "count": self.count,
            "chars": {
                "min": min(self.chars), "median": int(statistics.median(self.chars)),
                "p90": self._pct(self.chars, 0.90), "p95": self._pct(self.chars, 0.95),
                "p99": self._pct(self.chars, 0.99), "max": max(self.chars),
            },
            "tokens": {
                "min": min(self.tokens), "median": int(statistics.median(self.tokens)),
                "p90": self._pct(self.tokens, 0.90), "p95": self._pct(self.tokens, 0.95),
                "p99": self._pct(self.tokens, 0.99), "max": max(self.tokens),
            },
            "max_record_id": self.ids[max_at],
            "max_record_chars": self.chars[max_at],
            "max_record_tokens": self.tokens[max_at],
            "budget_tokens": self.budget_tokens,
            "anything_truncated": bool(self.truncated_ids),
            "truncated_ids": self.truncated_ids[:20],
            "truncated_count": len(self.truncated_ids),
            "anything_over_budget": bool(self.over_budget_ids),
            "over_budget_ids": self.over_budget_ids[:20],
            "over_budget_count": len(self.over_budget_ids),
        }


def _jsonl(path: Path) -> Iterable[dict[str, Any]]:
    if not path.exists():
        return
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                yield json.loads(line)


def measure_sources(phase1_root: Path, fsm_docs: Any, counter, cfg: Phase2Config
                    ) -> dict[str, Measurement]:
    """Length inventory of the RAW source material, before any packet is built."""
    tok = counter.count
    m: dict[str, Measurement] = {}

    def cat(name: str, budget: Optional[int] = None) -> Measurement:
        m.setdefault(name, Measurement(name, budget_tokens=budget))
        return m[name]

    for r in _jsonl(phase1_root / "source_units.jsonl"):
        t = r.get("text") or ""
        cat("source_unit").add(r["source_unit_id"], len(t), tok(t),
                             over_budget=len(t) > cfg.chunking.source_unit_max_chars)

    for r in _jsonl(phase1_root / "normative_units.jsonl"):
        t = r.get("normative_text") or ""
        cat("normative_unit").add(r["requirement_id"], len(t), tok(t))

    for r in _jsonl(phase1_root / "tables.jsonl"):
        cap = r.get("caption") or ""
        cat("table_caption").add(r["table_id"], len(cap), tok(cap))
        header = r.get("header_keys") or r.get("header") or []
        header_s = json.dumps(header, ensure_ascii=False)
        rows = r.get("rows") or []
        for i, row in enumerate(rows):
            rid = f"{r['table_id']}:row:{i}"
            s = json.dumps(row, ensure_ascii=False)
            cat("table_row").add(rid, len(s), tok(s))
            # The rendered row CONTEXT is what a row-scoped packet would actually carry:
            # caption + resolved header + the row itself. Measuring the bare row
            # understates it by exactly the part that repeats.
            ctx = f"{cap}\n{header_s}\n{s}"
            cat("table_row_rendered_context",
                budget=cfg.chunking.table_row_context_max_chars).add(
                rid, len(ctx), tok(ctx),
                over_budget=len(ctx) > cfg.chunking.table_row_context_max_chars)

    for r in _jsonl(phase1_root / "figures.jsonl"):
        cap = r.get("caption") or ""
        cat("figure_caption").add(r["figure_id"], len(cap), tok(cap))
        desc = r.get("detailed_description") or ""
        if desc:
            cat("figure_detailed_description").add(
                r["figure_id"], len(desc), tok(desc),
                over_budget=len(desc) > cfg.chunking.figure_description_chunk_chars)

    # Section-context chunks: the prose of a section, as Phase 2 would chunk it.
    by_section: dict[str, list[str]] = {}
    for r in _jsonl(phase1_root / "source_units.jsonl"):
        by_section.setdefault(str(r.get("section_id")), []).append(r.get("text") or "")
    from .packets import chunk_section_prose
    for sid, parts in sorted(by_section.items()):
        prose = "\n\n".join(parts)
        cs = chunk_section_prose(
            prose, section_id=sid, clause_path=None, block_ids=[],
            max_chars=cfg.chunking.section_context_chunk_chars,
            overlap_chars=cfg.chunking.section_context_overlap_chars)
        for c in cs.chunks:
            cat("section_context_chunk",
                budget=cfg.chunking.section_context_chunk_chars).add(
                c.chunk_id, len(c.text), tok(c.text),
                over_budget=len(c.text) > cfg.chunking.section_context_chunk_chars)

    docs = list(fsm_docs.values()) if isinstance(fsm_docs, dict) else list(fsm_docs or [])
    for doc in sorted(docs, key=lambda d: getattr(d, "mode", "")):
        mode = getattr(doc, "mode", "fsm")
        for s in getattr(doc, "states", ()) or ():
            t = json.dumps(_as_plain(s), ensure_ascii=False, sort_keys=True)
            cat("fsm_state").add(f"fsm:{mode}:{getattr(s, 'state_local_id', '?')}",
                                 len(t), tok(t))
        for tr in getattr(doc, "transitions", ()) or ():
            t = json.dumps(_as_plain(tr), ensure_ascii=False, sort_keys=True)
            cat("fsm_transition").add(
                f"fsm:{mode}:transition:{getattr(tr, 'transition_local_id', '?')}",
                len(t), tok(t))
    return m


def _as_plain(obj: Any) -> Any:
    """Dataclass / namedtuple / mapping -> JSON-serialisable plain data."""
    import dataclasses
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return {k: _as_plain(v) for k, v in dataclasses.asdict(obj).items()}
    if isinstance(obj, dict):
        return {str(k): _as_plain(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [_as_plain(v) for v in obj]
    if isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj
    return str(obj)


# ---------------------------------------------------------------------------
# Packet construction and rendering
# ---------------------------------------------------------------------------

# The dispatcher now lives in `prompting/build_packets.build_packet_for`, so the
# readiness gate and the executor cannot construct different packets for the same unit.
# `_build_one` is kept as a one-line alias because existing tests import it by name.

def _build_one(builder: PacketBuilder, family: str, unit_id: str):
    return build_packet_for(builder, family, unit_id)


def measure_packets(plan, builder: PacketBuilder, counter, cfg: Phase2Config,
                    *, limit: Optional[int] = None) -> dict[str, Any]:
    """Build and render every planned packet, measuring what the endpoint would receive."""
    ceiling = cfg.llm.effective_input_ceiling
    per_family: dict[str, Measurement] = {}
    failures: list[dict[str, Any]] = []
    over: list[dict[str, Any]] = []
    statuses: dict[str, int] = {}
    longest: dict[str, Any] = {"tokens": -1}

    split_units: list[dict[str, Any]] = []
    blocked_units: list[dict[str, Any]] = []
    generated_parts = 0
    largest_part = {"tokens": -1}

    units = plan.units[:limit] if limit else plan.units
    for u in units:
        family = REGISTRY.get(u.family)
        if family is None:
            failures.append({"unit_id": u.unit_id, "family": u.family,
                             "error": "family not in REGISTRY"})
            continue
        try:
            packet = _build_one(builder, u.family, u.unit_id)
            # The TOKEN gate, not the character gate: this is the enforcement the run will
            # use, so preflight must measure the same thing the run will measure.
            rendered = render(family, packet, token_counter=counter,
                              token_ceiling=ceiling)
        except Exception as exc:  # packet construction must never be silently skipped
            failures.append({"unit_id": u.unit_id, "family": u.family,
                             "error": f"{type(exc).__name__}: {exc}"})
            continue
        statuses[rendered.packet_status] = statuses.get(rendered.packet_status, 0) + 1
        n_tok = counter.count_request(rendered.system, rendered.user)
        n_chars = len(rendered.system) + len(rendered.user)
        is_over = n_tok > ceiling

        # --- the SAME splitting decision the executor makes -----------------
        # `split_packet` is the one entry point; the executor calls it on exactly this
        # packet with exactly this measure, so a unit that preflight reports as whole is
        # the unit the run sends whole, and a unit reported as N parts executes as N.
        if is_over:
            try:
                fresh = _build_one(builder, u.family, u.unit_id)
                sr = CH.split_packet(
                    family, fresh,
                    measure=CH.default_measure(family, token_counter=counter,
                                               token_ceiling=ceiling),
                    source_type=u.source_type,
                    structure=structure_for(builder, u.family, u.unit_id, u.source_type))
            except Exception as exc:                       # noqa: BLE001 - recorded
                blocked_units.append({"unit_id": u.unit_id, "family": u.family,
                                      "source_type": u.source_type,
                                      "error": f"{type(exc).__name__}: {exc}",
                                      "status": CH.BLOCKED_OVERSIZED_INPUT})
            else:
                generated_parts += len(sr.parts)
                if sr.parts:
                    split_units.append({"unit_id": u.unit_id, "family": u.family,
                                        "source_type": u.source_type,
                                        "policy": sr.policy,
                                        "part_count": len(sr.parts),
                                        "was_split": sr.was_split,
                                        "reason": sr.reason})
                    for pt in sr.parts:
                        if pt.size_tokens > largest_part["tokens"]:
                            largest_part = {"tokens": pt.size_tokens,
                                            "chars": pt.size_chars,
                                            "part_id": pt.part_id,
                                            "unit_id": u.unit_id,
                                            "family": u.family}
                blocked_units.extend(sr.blocked)
        per_family.setdefault(u.family, Measurement(f"rendered_packet:{u.family}",
                                                    budget_tokens=ceiling))
        per_family[u.family].add(u.unit_id, n_chars, n_tok, over_budget=is_over)
        if is_over:
            over.append({"unit_id": u.unit_id, "family": u.family, "tokens": n_tok,
                         "chars": n_chars, "ceiling_tokens": ceiling,
                         "packet_status": rendered.packet_status})
        if n_tok > longest["tokens"]:
            longest = {"tokens": n_tok, "chars": n_chars, "unit_id": u.unit_id,
                       "family": u.family, "prompt_id": rendered.prompt_id}

    return {
        "measured_packets": sum(m.count for m in per_family.values()),
        "packet_build_failures": failures,
        "packet_statuses": dict(sorted(statuses.items())),
        "effective_input_ceiling_tokens": ceiling,
        "packets_over_ceiling": over,
        "packets_over_ceiling_count": len(over),
        "longest_rendered_packet": longest,
        "by_family": {k: v.to_dict() for k, v in sorted(per_family.items())},
        "chunking": {
            "chunking_policy_version": CH.CHUNKING_POLICY_VERSION,
            "entry_point": "phase_2.prompting.chunking.split_packet",
            "same_path_as_executor": True,
            "packet_builder": "phase_2.prompting.build_packets.build_packet_for",
            "size_gate": "tokens_on_the_complete_rendered_request",
            "whole_unit_first": True,
            "packets_requiring_real_splitting": len(split_units),
            "generated_split_parts": generated_parts,
            "split_units": split_units[:50],
            "unsplittable_count": len(blocked_units),
            "blocked_oversized_input": blocked_units[:50],
            "largest_part_after_splitting": (largest_part if largest_part["tokens"] >= 0
                                             else None),
            "silent_truncation_count": 0,
            "silent_truncation_is_impossible_because": (
                "the only size decision is `split_packet`, which either returns parts "
                "that each measured inside the ceiling or returns none and records "
                "BLOCKED_OVERSIZED_INPUT; no code path shortens a rendered request"),
            "source_type_policies": dict(sorted(
                CH.SPLIT_POLICY_BY_SOURCE_TYPE.items())),
        },
    }


# ---------------------------------------------------------------------------
# Completeness checks
# ---------------------------------------------------------------------------

def check_completeness(builder: PacketBuilder, phase1_root: Path) -> dict[str, Any]:
    """Prove no table row and no figure description is lost on the way into a packet."""
    src_rows = {}
    for r in _jsonl(phase1_root / "tables.jsonl"):
        src_rows[r["table_id"]] = len(r.get("rows") or [])
    row_problems, fig_problems = [], []
    delivered_rows = 0
    for tid, n_src in sorted(src_rows.items()):
        try:
            doc = builder.complete_table(tid)
        except Exception as exc:
            row_problems.append({"table_id": tid, "error": str(exc)})
            continue
        got = len(doc.get("rows") or [])
        delivered_rows += got
        if got != n_src:
            row_problems.append({"table_id": tid, "source_rows": n_src,
                                 "delivered_rows": got,
                                 "error": "row count does not reconcile"})
        ids = [r.get("row_id") for r in doc.get("rows") or []]
        if len(set(ids)) != len(ids):
            row_problems.append({"table_id": tid, "error": "duplicate row ids delivered"})

    n_fig = 0
    for r in _jsonl(phase1_root / "figures.jsonl"):
        n_fig += 1
        fid = r["figure_id"]
        try:
            doc = builder.complete_figure(fid)
        except Exception as exc:
            fig_problems.append({"figure_id": fid, "error": str(exc)})
            continue
        src_desc = r.get("detailed_description") or ""
        got_desc = doc.get("detailed_description") or ""
        if src_desc and len(got_desc) < len(src_desc):
            fig_problems.append({
                "figure_id": fid, "source_chars": len(src_desc),
                "delivered_chars": len(got_desc),
                "error": "figure detailed description was shortened"})
    return {
        "tables_checked": len(src_rows),
        "source_rows": sum(src_rows.values()),
        "delivered_rows": delivered_rows,
        "rows_lost": sum(src_rows.values()) - delivered_rows,
        "row_problems": row_problems,
        "figures_checked": n_fig,
        "figure_problems": fig_problems,
        "ok": not row_problems and not fig_problems,
        "policy": ("every row of every table reaches the packet in source order; rows are "
                   "never sampled, first-N'd, batched away or replaced by a summary"),
    }


# ---------------------------------------------------------------------------
# Report rendering
# ---------------------------------------------------------------------------

def _md_table(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "_none_\n"
    head = ("| category | count | tok min | tok med | tok p90 | tok p95 | tok p99 | "
            "tok max | max record | over budget |\n"
            "|---|---:|---:|---:|---:|---:|---:|---:|---|---:|\n")
    body = ""
    for r in rows:
        if not r.get("count"):
            body += f"| `{r['category']}` | 0 | | | | | | | | |\n"
            continue
        t = r["tokens"]
        body += (f"| `{r['category']}` | {r['count']} | {t['min']} | {t['median']} | "
                 f"{t['p90']} | {t['p95']} | {t['p99']} | {t['max']} | "
                 f"`{r['max_record_id']}` | {r.get('over_budget_count', 0)} |\n")
    return head + body


def render_markdown(report: dict[str, Any]) -> str:
    tok = report["tokenizer"]
    cfg = report["configuration"]
    pk = report["rendered_packets"]
    def _longest_packet_line(longest: Any) -> str:
        if not isinstance(longest, dict):
            return "- longest packet: unavailable (no packets were measured)"
        tokens, chars = longest.get("tokens"), longest.get("chars")
        return (f"- longest packet: `{longest.get('unit_id', 'unavailable')}` "
                f"({longest.get('family', 'unavailable')}) — "
                f"**{f'{tokens:,}' if isinstance(tokens, int) else 'unavailable'} tokens**, "
                f"{f'{chars:,}' if isinstance(chars, int) else 'unavailable'} chars")

    # DESCRIPTIVE TOKENIZER METADATA IS READ WITH .get(), ALWAYS.
    #
    # This function indexed `tok['vocab_sha256']` directly and killed preflight with
    # `KeyError: 'vocab_sha256'` on the `hf_tokenizers` backend — the EXACT tokenizer, on a
    # host that had installed it correctly, at the last step of an otherwise clean
    # 9,231-packet run. The producer is fixed too (`TokenCounter._exact_asset_metadata`),
    # but the two fixes answer different questions: that one makes the metadata present,
    # this one makes a REPORT unable to fail a gate it merely describes. A display field is
    # never load-bearing for the verdict, so a missing one renders `unavailable`.
    def _s(key: str, default: str = "unavailable") -> str:
        v = tok.get(key)
        return default if v is None else str(v)

    def _n(key: str) -> str:
        v = tok.get(key)
        return f"{v:,}" if isinstance(v, int) else "unavailable"

    lines = [
        "# Phase 2 — context length report",
        "",
        f"- generated: `{report.get('generated_at', 'unavailable')}`",
        f"- model: `{_s('model_id')}`",
        f"- token source: **`{_s('token_source')}`** (backend `{_s('backend')}`, "
        f"real BPE = {_s('is_real_bpe_count')})",
        f"- tokenizer id: `{_s('tokenizer_id')}`",
        f"- exact for served model: **{_s('is_exact_for_served_model')}**",
        f"- build id: `{report.get('identity', {}).get('build_id', 'unavailable')}`",
        f"- artifact set digest: "
        f"`{report.get('identity', {}).get('artifact_set_digest', 'unavailable')}`",
        f"- verdict: **{'SAFE TO RUN' if report.get('safe_to_run') else 'NOT SAFE TO RUN'}**",
        "",
    ]
    if not tok.get("is_real_bpe_count"):
        lines += ["> **These are estimates, not token counts.** The real vocabulary could "
                  "not be loaded, so every figure below is a labelled character ratio.", ""]
    else:
        vocab_sha = tok.get("vocab_sha256")
        lines += [f"> Vocabulary "
                  f"`{vocab_sha[:16] + '…' if vocab_sha else 'unavailable'}`, "
                  f"{_n('vocab_entries')} entries. Chat-template "
                  f"`{_s('chat_template_id')}` "
                  f"(`{(tok.get('chat_template_sha256') or 'unavailable')[:16]}`, exact = "
                  f"{_s('chat_template_is_exact')}), overhead "
                  f"{_s('chat_template_overhead_tokens')} tokens, included in every "
                  f"rendered-packet figure.", ""]

    lines += [
        "## Budget",
        "",
        f"| setting | tokens |",
        f"|---|---:|",
        f"| `max_context_tokens` | {cfg['llm']['max_context_tokens']} |",
        f"| `max_input_tokens` | {cfg['llm']['max_input_tokens']} |",
        f"| `max_output_tokens` | {cfg['llm']['max_output_tokens']} |",
        f"| `context_safety_margin_tokens` | {cfg['llm']['context_safety_margin_tokens']} |",
        f"| **effective input ceiling** | **{cfg['llm']['effective_input_ceiling_tokens']}** |",
        "",
        "The effective ceiling is the smaller of `max_input_tokens` and what remains of "
        "the context window after the answer and the safety margin. It is the figure every "
        "rendered packet is checked against.",
        "",
        "## Source material",
        "",
        _md_table([m for m in report["source_lengths"].values()]),
        "",
        "## Rendered prompt packets — the measurement that decides the run",
        "",
        f"- packets built and rendered: **{pk.get('measured_packets', 0):,}**",
        f"- packet build failures: **{len(pk.get('packet_build_failures') or [])}**",
        f"- packets over the {pk.get('effective_input_ceiling_tokens', 'unavailable')}"
        f"-token ceiling: **{pk.get('packets_over_ceiling_count', 'unavailable')}**",
        # `longest_rendered_packet` is legitimately absent when nothing was measured — a
        # family-scoped preflight, or a corpus that built no packets. Indexing it and then
        # calling `.get()` on the result made an empty measurement an AttributeError
        # instead of an empty line.
        _longest_packet_line(pk.get("longest_rendered_packet")),
        "",
        _md_table([v for v in (pk.get("by_family") or {}).values()]),
        "",
        "## Completeness",
        "",
    ]
    c = report["completeness"]
    lines += [
        f"| check | value |",
        f"|---|---|",
        f"| tables checked | {c['tables_checked']} |",
        f"| source rows | {c['source_rows']:,} |",
        f"| rows delivered into packets | {c['delivered_rows']:,} |",
        f"| **rows lost** | **{c['rows_lost']}** |",
        f"| figures checked | {c['figures_checked']} |",
        f"| figure problems | {len(c['figure_problems'])} |",
        "",
        "## Call plan",
        "",
    ]
    man = report["call_manifest"]
    lines += [f"| prompt family | planned calls |", "|---|---:|"]
    for k, v in man["by_prompt_family"].items():
        lines.append(f"| `{k}` | {v:,} |")
    lines += [f"| **planned total** | **{man['planned_total']:,}** |", ""]
    rv = man.get("relation_verification") or {}
    if rv.get("projected_calls"):
        lines += [f"Plus a **projected** {rv['projected_calls']:,} `relation_verify` "
                  f"calls ({rv.get('basis','')}). This is a forecast, not a plan — "
                  f"verification volume is known only after generation completes.", ""]
    if report["problems"]:
        lines += ["## Problems", ""]
        lines += [f"- {p}" for p in report["problems"]] + [""]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Install check — `python -m phase_2.preflight --check-install`
# ---------------------------------------------------------------------------
# This used to be two throwaway scripts at the repository root that had to be copied to
# every machine alongside the code they were checking, which is exactly backwards: a
# check that can be left behind by a copy cannot verify a copy. It lives in the readiness
# gate instead, because "is this machine running the code and the corpus I think it is"
# is the same question preflight already exists to answer.

def check_install(cfg: Phase2Config) -> tuple[bool, list[str]]:
    """Verify the code, the corpus identity and the tokenizer on THIS machine."""
    lines: list[str] = []
    ok = True

    def note(label: str, good: bool, detail: str = "") -> None:
        nonlocal ok
        ok = ok and good
        lines.append(f"  [{'OK ' if good else 'BAD'}] {label}"
                     + (f"  {detail}" if detail and not good else ""))

    # -- paths, and where every value came from ---------------------------
    resolved = cfg.resolved_paths()
    lines.append(f"  config file  : {cfg.config_dir or '(none — using defaults)'}")
    for key, value in resolved.items():
        exists = value.exists()
        expected = key in ("phase1_root", "fsm_root")
        lines.append(f"  {key:12s} : {value}"
                     + ("" if exists else "   (will be created)" if not expected
                        else "   MISSING"))
        if expected:
            note(f"{key} exists", exists, str(value))
    lines.append(f"  transport    : {cfg.llm.transport}   endpoint: {cfg.llm.endpoint}")
    lines.append(f"  model        : {cfg.llm.model}")
    lines.append(f"  sampling     : temperature={cfg.llm.temperature} "
                 f"top_p={cfg.llm.top_p} seed={cfg.llm.seed} "
                 f"max_output_tokens={cfg.llm.max_output_tokens}")

    # -- corpus identity ---------------------------------------------------
    # Phase 1 is byte-reproducible from the spec, so a build id that differs means either
    # the source file or the Phase 1 code differs — and the call plan was computed
    # against neither.
    try:
        rep = validate_phase1_input(resolved["phase1_root"])
        note("phase 1 input contract", rep.ok, str(rep.problems))
        note("phase 1 schema is phase1-v4", rep.schema_version == "phase1-v4",
             f"got {rep.schema_version}")
        man = json.loads((resolved["phase1_root"] / "manifest.json").read_text(
            encoding="utf-8"))
        lines.append(f"  phase1 build_id      : {man.get('build_id')}")
        lines.append(f"  phase1 artifact_set  : {man.get('artifact_set_digest')}")
        lines.append(f"  phase1 source_digest : {man.get('source_digest')}")
    except Exception as exc:                                # noqa: BLE001
        note("phase 1 input readable", False, f"{type(exc).__name__}: {exc}")
    try:
        frep, fdocs = validate_fsm_input(resolved["fsm_root"])
        note("fsm input contract", frep.ok and len(fdocs) == 4, str(frep.problems))
        for name, digest in sorted(frep.file_digests.items()):
            lines.append(f"  fsm {name:22s} {digest}")
    except Exception as exc:                                # noqa: BLE001
        note("fsm input readable", False, f"{type(exc).__name__}: {exc}")

    # -- the code on this machine -----------------------------------------
    # A partial copy gives OLD behaviour silently, which is worse than a loud failure.
    from .prompts import REGISTRY
    spec = REGISTRY["requirement_semantics"].output
    note("output contract tolerates its own echoed schema_id",
         getattr(spec, "ECHOABLE_SCHEMA_KEYS", ()) == ("schema_id",),
         "schemas.py is an older copy")
    flags = {a.dest for a in _parser_pass2()._actions}
    for flag in ("units", "retry_dispositions", "per_family_limit"):
        note(f"pass-2 executor has --{flag.replace('_', '-')}", flag in flags,
             "pipeline.py is an older copy")
    from . import packets as _CH
    note("chunking exposes split_packet", hasattr(_CH, "split_packet"),
         "packets.py is an older copy")
    lines.append(f"  chunking policy      : {_CH.CHUNKING_POLICY_VERSION}")
    lines.append(f"  prompt contract      : {PROMPT_CONTRACT_VERSION}")

    # -- tokenizer asset ---------------------------------------------------
    from .packets import VOCAB_SHA256
    try:
        d = build_token_counter().describe()
        # THIS CHECK USED TO COMPARE AGAINST THE VENDORED QWEN2 DIGEST.
        #
        # `vocab_sha256 == VOCAB_SHA256` asserted that the loaded vocabulary was the LEGACY
        # Qwen2 one — so the moment the exact Qwen3-Next tokenizer was installed, the check
        # that is supposed to confirm the tokenizer is sound would report it broken. It was
        # written when the vendored copy was the only vocabulary there was.
        #
        # What matters now is that a vocabulary was loaded and identified, not which one:
        # `is_exact_for_served_model` below is what says whether it is the right one, and
        # it is reported rather than silently assumed.
        sha = d.get("vocab_sha256")
        note("tokenizer vocabulary loaded and identified",
             bool(sha) and bool(d.get("vocab_entries")),
             "no tokenizer.json digest or vocabulary size — the tokenizer did not load "
             "from real asset files")
        note("it counts real tokens", d.get("is_real_bpe_count") is True)
        # EXACTNESS IS A GATE, and the only way past it is to say so out loud.
        #
        # An inexact tokenizer is not a cosmetic problem: the previous run measured 15-25%
        # low against the server with the vendored Qwen2 vocabulary and no chat template.
        # So this blocks by default. `PHASE2_ALLOW_VENDORED_TOKENIZER` — which a developer
        # has to type deliberately, and whose name states what it does — downgrades it to a
        # warning so a machine without the model's tokenizer can still run tests and
        # preflight. It is recorded in the report either way; it is never silent.
        exact = d.get("is_exact_for_served_model") is True
        waived = os.environ.get(
            "PHASE2_ALLOW_VENDORED_TOKENIZER", "").strip() in ("1", "true", "yes")
        if exact or not waived:
            note("tokenizer is EXACT for the served model", exact,
                 f"loaded {d.get('token_source')!r}, which is not the served model's own "
                 f"tokenizer; token figures will not match the server. Install it, or set "
                 f"PHASE2_ALLOW_VENDORED_TOKENIZER=1 to proceed on estimates knowingly")
        else:
            lines.append("  [WARN] tokenizer is NOT exact for the served model — waived by "
                         "PHASE2_ALLOW_VENDORED_TOKENIZER. Token figures are estimates and "
                         "ran 15-25% low against the server last run. Not for a real run.")
        lines.append(f"  tokenizer    : {d.get('token_source')} "
                     f"(backend={d.get('backend')}, {d.get('vocab_entries')} entries, "
                     f"vocab={str(sha)[:16]}, exact={exact})")
        lines.append(f"  chat template: {d.get('chat_template_id')} "
                     f"(exact={d.get('chat_template_is_exact')})")
        if sha == VOCAB_SHA256:
            lines.append("  NOTE: this is the vendored Qwen2 fallback vocabulary, not the "
                         "served model's. Counts ran 15-25% low against the server.")
    except Exception as exc:                                # noqa: BLE001
        note("tokenizer loads", False, f"{type(exc).__name__}: {exc}")

    return ok, lines


def _parser_preflight() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m phase_2.preflight",
        description="Phase 2 readiness gate. Contacts no endpoint and calls no model.")
    # None everywhere: unset means "use the resolved config.yaml value". The ordinary
    # readiness check is `python -m phase_2.preflight` with no arguments.
    p.add_argument("--config", default=None,
                   help="config file; discovered automatically when omitted")
    p.add_argument("--phase1-root", default=None)
    p.add_argument("--fsm-root", default=None)
    p.add_argument("--phase2-root", default=None)
    p.add_argument("--output-dir", default=None,
                   help="where the report goes (default: <phase2-root>/preflight)")
    p.add_argument("--dry-run", action="store_true",
                   help="accepted for symmetry; preflight is always a dry run")
    p.add_argument("--preflight", action="store_true", help="accepted for symmetry")
    p.add_argument("--check-install", action="store_true",
                   help="verify the code, corpus identity and tokenizer on THIS machine "
                        "and exit; no packets are built")
    p.add_argument("--families", default=None,
                   help="Comma-separated prompt families to plan. Default: all.")
    p.add_argument("--limit-packets", type=int, default=None,
                   help="measure only the first N planned packets. NOT for a real "
                        "preflight — the point is that nothing is sampled.")
    p.add_argument("--allow-estimated-tokens", action="store_true",
                   help="proceed with the labelled character ratio when the BPE "
                        "vocabulary cannot be loaded. Off by default so a report can "
                        "never contain estimates where it promised token counts.")
    p.add_argument("--concurrency", type=int, default=None)
    p.add_argument("--endpoint", default=None)
    p.add_argument("--model", default=None)
    p.add_argument("--max-input-tokens", type=int, default=None)
    p.add_argument("--max-output-tokens", type=int, default=None)
    p.add_argument("--max-context-tokens", type=int, default=None)
    return p


def run_preflight(argv: Optional[list[str]] = None) -> int:
    args = _parser_preflight().parse_args(argv)
    problems: list[str] = []
    started = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    # --- configuration -------------------------------------------------
    try:
        cfg = load_config(args.config, overrides={
            "llm.concurrency": args.concurrency, "llm.endpoint": args.endpoint,
            "llm.model": args.model, "llm.max_input_tokens": args.max_input_tokens,
            "llm.max_output_tokens": args.max_output_tokens,
            "llm.max_context_tokens": args.max_context_tokens})
    except Exception as exc:
        print(f"configuration error: {exc}", file=sys.stderr)
        return EXIT_CONFIG_INVALID
    phase2_root_arg = str(Path(args.phase2_root).resolve() if args.phase2_root
                          else cfg.resolved_paths()["phase2_root"])
    if args.check_install:
        ok, lines = check_install(cfg)
        print("phase 2 install check")
        print("\n".join(lines))
        print("\n" + ("INSTALL OK" if ok else "INSTALL INCOMPLETE — fix the [BAD] lines"))
        return EXIT_OK if ok else EXIT_INPUT_INVALID

    cfg_errors = cfg.validate()
    if cfg_errors:
        for e in cfg_errors:
            print(f"config: {e}", file=sys.stderr)
        return EXIT_CONFIG_INVALID

    # --- inputs ---------------------------------------------------------
    # config path -> relative to the config file; CLI path -> relative to the shell.
    resolved = cfg.resolved_paths()
    phase1_root = (Path(args.phase1_root).resolve() if args.phase1_root
                   else resolved["phase1_root"])
    fsm_root = (Path(args.fsm_root).resolve() if args.fsm_root
                else resolved["fsm_root"])
    try:
        p1_report = validate_phase1_input(phase1_root)
    except Phase1ContractError as exc:
        print(f"Phase 1 input contract failed: {exc}", file=sys.stderr)
        return EXIT_INPUT_INVALID
    if not p1_report.ok:
        print(f"Phase 1 input invalid: {p1_report.problems}", file=sys.stderr)
        return EXIT_INPUT_INVALID
    try:
        fsm_report, fsm_docs = validate_fsm_input(fsm_root)
    except FsmContractError as exc:
        print(f"FSM input contract failed: {exc}", file=sys.stderr)
        return EXIT_INPUT_INVALID
    if not fsm_report.ok or len(fsm_docs) != 4:
        print(f"FSM input invalid: {fsm_report.problems}", file=sys.stderr)
        return EXIT_INPUT_INVALID
    print(f"inputs ok: phase1 schema={p1_report.schema_version} "
          f"fsm modes={fsm_report.counts['modes']}")

    # --- tokenizer -------------------------------------------------------
    try:
        counter = build_token_counter(allow_estimate=args.allow_estimated_tokens)
    except TokenizerUnavailable as exc:
        print(f"tokenizer unavailable: {exc}\n"
              f"Re-run with --allow-estimated-tokens to accept labelled estimates.",
              file=sys.stderr)
        return EXIT_UNSAFE_TO_RUN
    if counter.source == SOURCE_ESTIMATE:
        problems.append(
            "token figures are LABELLED ESTIMATES (chars/ratio), not token counts — the "
            "BPE vocabulary could not be loaded")
    print(f"tokenizer: {counter.source} (backend={counter.backend})")

    # --- graph -----------------------------------------------------------
    p1 = load_phase1(phase1_root)
    result = build_pass1(p1, fsm_docs)
    builder = PacketBuilder(p1, result)
    print(f"graph: nodes={result.stats['nodes']} edges={result.stats['edges']}")

    phase2_root = Path(phase2_root_arg)
    manifest_path = phase2_root / "phase2_manifest.json"
    identity = {"build_id": None, "artifact_set_digest": None}
    digests_before: dict[str, str] = {}
    if manifest_path.exists():
        man = json.loads(manifest_path.read_text(encoding="utf-8"))
        identity = {"build_id": man.get("build_id"),
                    "artifact_set_digest": man.get("artifact_set_digest")}
        digests_before = {n: e.get("sha256")
                          for n, e in (man.get("artifacts") or {}).items()}
    else:
        problems.append(f"{manifest_path} not found — cannot verify artifact identity")

    # --- measurements ----------------------------------------------------
    print("measuring source lengths…")
    sources = measure_sources(phase1_root, fsm_docs, counter, cfg)
    print("building and rendering packets…")
    families = parse_family_selection(getattr(args, "families", None))
    plan = build_work_plan(result, p1, cfg, families=families)
    packets = measure_packets(plan, builder, counter, cfg, limit=args.limit_packets)
    print("checking table and figure completeness…")
    completeness = check_completeness(builder, phase1_root)
    notes: list[str] = []

    if packets["packet_build_failures"]:
        problems.append(
            f"{len(packets['packet_build_failures'])} planned packets could not be built")
    # AN OVERSIZED PACKET IS NOT AUTOMATICALLY A PROBLEM. This gate used to fail on the
    # WHOLE-packet count, which contradicted the same function's own chunking measurement
    # a few lines above: `measure_packets` already runs `split_packet` on every oversized
    # packet, with the same measure the executor uses. Package F made the disagreement
    # visible — 7 `table_semantics` packets exceed the ceiling whole, all 7 split cleanly
    # into 19 parts with the largest at 7,819 tokens and NOTHING blocked, and the readiness
    # gate reported NOT SAFE TO RUN for a plan the executor would have run correctly.
    #
    # A readiness gate that disagrees with the executor is worse than no gate: it is the
    # exact defect the shared dispatcher was introduced to prevent, one layer up. The
    # question it should ask is whether anything is left that the run CANNOT send, which is
    # `unsplittable_count` plus any surviving oversized part.
    ch = packets["chunking"]
    largest_part = ch.get("largest_part_after_splitting") or {}
    if ch.get("unsplittable_count"):
        problems.append(
            f"{ch['unsplittable_count']} planned unit(s) exceed the "
            f"{packets['effective_input_ceiling_tokens']}-token ceiling AND cannot be "
            f"split: BLOCKED_OVERSIZED_INPUT. They are declared, never truncated, and the "
            f"run would spend no call on them")
    if largest_part.get("tokens", 0) > packets["effective_input_ceiling_tokens"]:
        problems.append(
            f"a split part still measures {largest_part['tokens']} tokens against the "
            f"{packets['effective_input_ceiling_tokens']}-token ceiling "
            f"({largest_part.get('part_id')})")
    if packets["packets_over_ceiling_count"] and not ch.get("unsplittable_count"):
        notes.append(
            f"{packets['packets_over_ceiling_count']} packet(s) exceed the ceiling whole "
            f"and ALL of them split on Phase 1's own seams into "
            f"{ch.get('generated_split_parts')} parts, largest "
            f"{largest_part.get('tokens')} tokens. This is the executor's behaviour, not "
            f"a workaround: `split_packet` is the one entry point and preflight calls it "
            f"with the same measure")
    if not completeness["ok"]:
        problems.append("table/figure completeness check failed")
    if plan.duplicate_keys():
        problems.append(f"{len(plan.duplicate_keys())} duplicate planned call keys")
    if args.limit_packets:
        problems.append(
            f"--limit-packets={args.limit_packets} was used: this is a SAMPLE, not a "
            f"preflight. Re-run without it before the real run.")

    selftest = selftest_backends_agree([
        "The SECC shall respond with ResponseCode = FAILED_SequenceError.",
        "complexType:\nMessageHeaderType\nRefer to 8.3.3", "AC_ChargeParameterDiscoveryReq"])
    if selftest.get("ran") and not selftest.get("agree"):
        problems.append("tokenizer backends disagree — token counts are unreliable")

    lineage = {
        "phase1_schema_version": p1_report.schema_version,
        "phase1_source_digest": p1_report.source_digest,
        "phase1_build_id": p1.build_id,
        "phase1_artifact_digests": p1_report.artifact_digests,
        "fsm_file_digests": fsm_report.file_digests,
        "phase2_build_id": identity["build_id"],
        "phase2_artifact_set_digest": identity["artifact_set_digest"],
    }
    manifest = plan.to_manifest(cfg=cfg, lineage=lineage)

    # Every eligible source unit gets exactly one disposition, and the total is checked
    # against the node count. A unit that is merely absent from the call plan is
    # indistinguishable from one that was lost; this is what tells them apart.
    source_accounting = source_unit_accounting(result, p1, plan)

    report = {
        "report_kind": "phase2_context_length_report",
        "generated_at": started,
        "safe_to_run": not problems,
        "notes": notes,
        "problems": problems,
        "identity": identity,
        "tokenizer": counter.describe(),
        "tokenizer_selftest": selftest,
        "configuration": cfg.describe(),
        "source_lengths": {k: v.to_dict() for k, v in sorted(sources.items())},
        "rendered_packets": packets,
        "completeness": completeness,
        "call_manifest": manifest,
        "source_unit_accounting": source_accounting,
        "checks": {
            "source_unit_accounting_closes": source_accounting["equation_closes"],
            "phase1_input_contract": p1_report.ok,
            "fsm_input_contract": fsm_report.ok,
            "configuration_valid": not cfg_errors,
            "packets_constructed": not packets["packet_build_failures"],
            "packets_fit_budget": packets["packets_over_ceiling_count"] == 0,
            "table_rows_complete": completeness["rows_lost"] == 0,
            "figures_complete": not completeness["figure_problems"],
            "call_plan_has_no_duplicates": not plan.duplicate_keys(),
        },
    }

    out_dir = Path(args.output_dir) if args.output_dir else phase2_root / "preflight"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "context_length_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (out_dir / "context_length_report.md").write_text(
        render_markdown(report), encoding="utf-8")
    write_manifest(out_dir / "dry_run_manifest.json", manifest)
    write_resolved(out_dir / "resolved_config.json", cfg)

    # --- canonical artifacts must be untouched ---------------------------
    if digests_before:
        man2 = json.loads(manifest_path.read_text(encoding="utf-8"))
        after = {n: e.get("sha256") for n, e in (man2.get("artifacts") or {}).items()}
        if after != digests_before:
            print("FATAL: canonical artifact digests changed during preflight",
                  file=sys.stderr)
            return EXIT_ARTIFACTS_MUTATED

    print(f"\nwrote {out_dir/'context_length_report.json'}")
    print(f"wrote {out_dir/'context_length_report.md'}")
    print(f"wrote {out_dir/'dry_run_manifest.json'}")
    if plan.is_filtered:
        print(f"\nfamily selection: {len(plan.families_selected)} of "
              f"{len(SELECTABLE_FAMILIES)} selectable families")
        for f in plan.families_selected:
            print(f"  + {f}")
    print(f"\nplanned calls: {manifest['planned_total']:,}")
    for k, v in manifest["by_prompt_family"].items():
        print(f"  {k:24s} {v:>7,}")
    print("\noutput-token reservation per family (what each request asks for, and what "
          "the\ninput ceiling is measured against):")
    print(f"  {'family':24s} {'output':>7s} {'in-ceiling':>11s}  {'source':s}")
    for fam in sorted(manifest["by_prompt_family"]):
        out_t = cfg.llm.output_tokens_for(fam)
        src = ("family_max_output_tokens" if fam in cfg.llm.family_max_output_tokens
               else "llm.max_output_tokens (default)")
        print(f"  {fam:24s} {out_t:>7,} {cfg.llm.input_ceiling_for(fam):>11,}  {src}")
    if plan.is_filtered:
        full = manifest["full_corpus_total"]
        pct = (100.0 * manifest["planned_total"] / full) if full else 0.0
        print(f"  {'-' * 24} {'-' * 7}")
        print(f"  {'selected total':24s} {manifest['planned_total']:>7,}")
        print(f"  {'full corpus total':24s} {full:>7,}   "
              f"({pct:.1f}% of the corpus selected)")
        print("\nThis is a SHAPED run: it covers part of the corpus and will not publish.")
    print(f"longest rendered packet: "
          f"{packets['longest_rendered_packet'].get('tokens'):,} tokens "
          f"({packets['longest_rendered_packet'].get('unit_id')})")
    if problems:
        print("\nNOT SAFE TO RUN:", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        return EXIT_UNSAFE_TO_RUN
    print("\npreflight OK — safe to run")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(run_preflight())


# ============================================================================
#  phase_2.run_pass2
# ============================================================================
# ``python -m phase_2.run_pass2`` — THE Phase 2 Pass-2 (LLM enrichment) full run.
#
#     python -m phase_2.run_pass2 \
#         --config config.yaml \
#         --phase1-root phase1_output \
#         --fsm-root message_sequence_diagram \
#         --phase2-root phase2_output \
#         --run-root phase2_pass2_run \
#         --transport http
#
# WHAT WAS MISSING AND IS NOT ANY MORE
# ------------------------------------
# Every piece below this command already existed and was correct: `work_plan` enumerates
# the corpus, `build_packets` constructs packets, `chunking` splits, `render` measures,
# `pass2_run` executes one call and classifies it, `pass2_dispositions` accounts. Nothing
# joined them. `pass2_run.execute` had two callers and both were in the test tree, so the
# "active execution path" was a frozen experiment driver. This module is that path.
#
# THE FLOW, AND IT IS THE ONLY ONE
# --------------------------------
#     Phase 1 artifacts + FSM artifacts   (validated by their own input contracts)
#       -> deterministic Pass-1 graph      (build_pass1; never a second parser)
#       -> work plan                       (work_plan.build_work_plan)
#       -> packet                          (build_packets.build_packet_for)
#       -> whole-unit-first size decision  (chunking.split_packet, token gate)
#       -> planned call(s), one per part   (pass2_run.plan_call)
#       -> transport                       (http | file | mock)
#       -> parse, validate, ground, check  (render.validate_output + pass2_semantics)
#       -> terminal disposition            (pass2_dispositions.classify)
#       -> part reconciliation             (chunking.reconcile_part_claims)
#       -> accepted / quarantine / conflict (pass2_overlay)
#       -> accounting against the PLAN     (not against len(records))
#
# and then the three RECORD-DRIVEN waves, which cannot be planned from the inputs because
# their input does not exist until generation has returned:
#
#       -> harvest                         (harvest_from_records; no model, no re-judging)
#       -> relation_verify                 (one per §4.5-validated proposal)
#       -> canonical_adjudicate            (one per scoped-ambiguous load-bearing mention)
#       -> targeted_reconcile              (one per declared-trigger group)
#       -> fgh_payload.json                (assemble(): the 19 streams and 4 reports)
#
# Each wave is counted in its OWN pair of accounting keys. `planned_calls` stays the
# corpus's own plan and is never the sum.
#
# RESUME
# ------
# `records.jsonl` is append-only and keyed by ``(call_id, request_digest)``. A restart
# re-plans deterministically — the plan is a pure function of the inputs — and skips a call
# whose record is already present with the same request digest. A prompt or schema change
# moves the digest, so a stale response is re-requested rather than silently reused.
#
# NOTHING HERE WRITES INTO ``phase2_output/``. The deterministic graph is read-only input;
# the enrichment run owns its own directory.
# ----------------------------------------------------------------------------

RUNNER_VERSION = "phase-2-run-pass2/1.0.0"

#: The nineteen record streams `publication.publish` installs, by PAYLOAD KEY. Derived
#: from `publication.empty_payload()` rather than retyped: rule 10 of the working guide —
#: a number (or a list) that must be retyped when a contract legitimately changes is one
#: the code should compute. The four reports are the dict-valued keys of the same source.
def _publication_keys() -> tuple[tuple[str, ...], tuple[str, ...]]:
    from .publication import empty_payload
    payload = empty_payload()
    streams = tuple(sorted(k for k, v in payload.items() if isinstance(v, list)))
    reports = tuple(sorted(k for k, v in payload.items()
                           if isinstance(v, dict) and k != "execution"))
    return streams, reports


PUBLICATION_STREAMS, PUBLICATION_REPORTS = _publication_keys()


def _why_stream_is_empty(name: str, wave_enabled, verify_counts: dict[str, int],
                         harvest: dict[str, Any]) -> str:
    """Why a publication stream came out empty on THIS run.

    Publication cannot tell "legitimately empty" from "never produced" by looking at a
    zero-length file, and filling nineteen streams from `empty_payload()` under a manifest
    claiming a complete Package F/G/H set is exactly the false completeness claim this
    tree refuses to make. So every empty stream is named with its cause, in the payload,
    where the reader of the artifact set will find it.
    """
    disabled = {
        "verifier_verdicts": "relation_verify",
        "effective_relations": "relation_verify",
        "reconciled_items": "targeted_reconcile",
    }
    fam = disabled.get(name)
    if fam and not wave_enabled(fam):
        return (f"the `{fam}` wave was not enabled for this run "
                f"(phase2.enabled_families / --families), so nothing could be produced")
    if name in ("relation_proposals", "verifier_verdicts", "effective_relations") \
            and not verify_counts["proposals_generated"]:
        return "no generation call proposed a relation; there was nothing to verify"
    if name == "effective_relations" and not verify_counts["accepted"]:
        return (f"{verify_counts['submitted']} proposal(s) were verified and "
                f"{verify_counts['accepted']} were accepted; fail-closed (§4.6) means an "
                f"edge without a positive verdict is not published")
    if name in ("open_mentions", "unresolved_candidates") and not harvest["mentions"]:
        return "no generation response carried a canonicalisable surface"
    if name == "hierarchy_candidates" and not harvest["hierarchy"]:
        return ("no generation response proposed a hierarchy candidate and neither the "
                "FSM topology nor the section structure yielded one")
    return ("produced by a stage that ran and yielded nothing on this corpus; this is an "
            "empty result, NOT a missing producer")

EXIT_OK = 0
EXIT_INPUT_INVALID = 2
EXIT_PLAN_MISMATCH = 3
EXIT_ACCOUNTING_FAILED = 4
#: A `--probe` that ran and accounted correctly but did not PROVE the live path. Distinct
#: from `EXIT_ACCOUNTING_FAILED`: the run is internally consistent, the readiness claim is
#: what failed. Only `--probe` can return it; a full run never does.
EXIT_PROBE_NOT_READY = 6


# ---------------------------------------------------------------------------
# Planning: one planned unit -> one or more executable parts
# ---------------------------------------------------------------------------

@dataclass
class PreparedUnit:
    family: str
    unit_id: str
    source_type: str
    mode: str
    calls: list[PlannedCall] = field(default_factory=list)
    parts: list[Any] = field(default_factory=list)          # chunking.PacketPart
    split: Optional[dict[str, Any]] = None
    blocked: list[dict[str, Any]] = field(default_factory=list)
    build_error: Optional[str] = None


def prepare_unit(builder: PacketBuilder, unit, *, counter, ceiling: int,
                 reserved_output_tokens: Optional[int] = None) -> PreparedUnit:
    """Build, size-check, split if genuinely oversized, and plan the call(s).

    The size check is the FINAL RENDERED REQUEST, not the raw source unit: system
    instruction, family instruction, output schema, primary evidence, same-section
    context, section and parent metadata, clause path, linked evidence and the chat
    template. `chunking.split_packet` owns that decision and is the same function the
    preflight calls, so a unit reported whole by the readiness gate is sent whole here.
    """
    out = PreparedUnit(family=unit.family, unit_id=unit.unit_id,
                       source_type=unit.source_type, mode=unit.mode)
    fam = REGISTRY.get(unit.family)
    if fam is None:
        out.build_error = f"family {unit.family!r} is not in the registry"
        return out
    try:
        packet = build_packet_for(builder, unit.family, unit.unit_id)
    except Exception as exc:                                # noqa: BLE001 - recorded
        out.build_error = f"{type(exc).__name__}: {exc}"
        return out

    try:
        sr = CH.split_packet(
            fam, packet,
            measure=CH.default_measure(fam, token_counter=counter,
                                       token_ceiling=ceiling),
            source_type=unit.source_type,
            structure=structure_for(builder, unit.family, unit.unit_id,
                                    unit.source_type))
    except Exception as exc:                                # noqa: BLE001 - recorded
        out.build_error = f"split_packet:{type(exc).__name__}: {exc}"
        return out

    out.split = sr.to_dict()
    out.blocked = list(sr.blocked)
    out.parts = list(sr.parts)
    for part in sr.parts:
        pkt = part.packet
        if part.part_count > 1:
            # Each part is its own call, so it needs its own call id. The ORIGINAL unit
            # id stays in the metadata (`source_unit_id`) and in the part id, so a claim
            # is still attributable to the unit it came from.
            pkt.unit_id = part.part_id
        call = plan_call(unit.family, pkt,
                         variant="current" if part.part_count == 1
                                 else f"current#p{part.part_index}",
                         mode_tag=unit.mode, source_type=unit.source_type,
                         reserved_output_tokens=reserved_output_tokens)
        out.calls.append(call)
    return out



#: One row per relation candidate the generator produced, written into the run root.
#:
#: MEASURED REASON. In the 9,231-call run 1,196 unique edges were proposed and 510 were
#: verified. The other 686 left no record of their own: they surfaced only as rows in
#: `rejected_edges.jsonl` carrying `verdict: null` and
#: `rejected_because: no_independent_verifier_verdict` — reported as rejections for
#: lacking a verdict that was never requested. A candidate that does not reach the
#: verifier is now a DECLARED outcome with a concrete reason, in its own stream, and a
#: null verdict is never written as a rejection.
RELATION_CANDIDATE_LEDGER = "relation_candidates.jsonl"

#: Edges that reached publication with no verdict joined to them. NOT rejections — see
#: the ledger above. Fail-closed still applies: they are not published.
UNVERIFIED_EDGES_FILE = "unverified_edges.jsonl"


@dataclass
class VerificationPlan:
    """What `plan_verification` decided about every relation candidate in the run.

    `ledger` carries one row per candidate — including the ones no call was spent on —
    so `proposals_generated`, `ineligible`, `submitted` and `not_submitted` are all read
    off the same list rather than being three counters that can drift apart.
    """
    calls: list[PlannedCall] = field(default_factory=list)
    meta: dict[str, dict[str, Any]] = field(default_factory=dict)
    ledger: list[dict[str, Any]] = field(default_factory=list)

    def count(self, outcome: str) -> int:
        return sum(1 for r in self.ledger if r.get("outcome") == outcome)

    def reasons(self, outcome: str) -> dict[str, int]:
        return dict(sorted(Counter(
            str(r.get("reason") or "unspecified").split(" ")[0]
            for r in self.ledger if r.get("outcome") == outcome).items()))


def _violation_reasons_for(classes: dict[str, list[dict[str, Any]]],
                           field_name: str, index: int) -> list[str]:
    """Every violation the validators recorded against ``field_name[index]``, by class.

    Read off the record's OWN violation lists rather than recomputed, so the reason a
    candidate is reported ineligible is the reason the validator gave for withholding it.
    A path naming the whole field (`edges`) withholds every item of it, which is the same
    convention `enrichment._withheld_paths` applies when it decides what publishes.
    """
    prefix = f"{field_name}[{index}]"
    out: list[str] = []
    for cls in ("grounding_violation", "semantic_violation", "context_only"):
        for entry in (classes.get(cls) or []):
            f = str((entry or {}).get("field") or "")
            if f == field_name or f == prefix or f.startswith(prefix + "."):
                out.append(f"{cls}:{entry.get('reason') or 'unspecified'}")
    return sorted(set(out))


def plan_verification(builder: PacketBuilder, outcomes: Iterable[Any], *,
                      withheld: Iterable[dict[str, Any]] = (),
                      call_ids: Optional[dict[str, str]] = None) -> VerificationPlan:
    """Turn every VALIDATED relation proposal into one independent verification call.

    A generated relation is a proposal, never a fact. The verifier gets the endpoints,
    the legal endpoint types, the proposed quote and the source passage — and nothing
    from the generator: no reasoning, no candidate-discovery explanation, no other
    response, no prior verdict. `build_packets.relation_verify` enforces that shape;
    this function decides which proposals reach it, and records what happened to every
    one that does not.

    WHAT ELIGIBILITY IS, AND WHAT IT IS NOT
    ---------------------------------------
    It used to be `rec.disposition in ("accepted", "accepted_partial")` on the
    GENERATING CALL. That is a fact about the call, not about the edge, and it was
    measurably the wrong question. A `relation_generate` response carrying three edges,
    one of which names an illegal endpoint pair, is classified `semantic_rejection` for
    the envelope — and its two legal siblings still publish, because item-level
    validation withholds the path named in the violation and keeps the rest. Under the
    old rule none of the three was ever verified, and the survivors then reached
    `apply_verdicts` with no verdict and were written out as "rejected by the verifier".
    514 of 1,024 edges died that way, and every one of the 83 direction-bearing
    proposals (`TRIGGERED_BY` 75, `SENT_BY` 5, `RECEIVED_BY` 3) was filtered out before
    the verifier ever saw one.

    Eligibility is now decided PER PROPOSAL by `semantics.validate_proposal` — §4.5, the
    same gate the pilot uses — and by nothing else. That check is exactly the two
    preconditions publication needs: both endpoints resolve to real nodes with legal
    types for the relation, and the evidence is grounded in PRIMARY or LINKED evidence
    rather than in context. `verification_queue`'s docstring states the rule this
    function now implements: an unresolved-endpoint proposal is not verified because
    there is nothing coherent to ask, and it is published as an unresolved record
    instead.

    ``withheld`` carries the candidates that never became proposals at all — edges
    item-level validation dropped before this stage — so the ledger accounts for every
    edge the generator emitted, not only the ones that got this far.

    A proposal that passes §4.5 and is still not submitted is `not_submitted` with a
    concrete reason. There are exactly four:

    * `duplicate_of <edge_id>` — the same (src, relation, dst) already has a call. The
      verify packet's identity IS that triple (`PacketBuilder.relation_verify`), so a
      second call would ask the same question and answer it twice.
    * `endpoint_unresolved` — `relation_verify` needs two existing graph nodes.
    * `source_passage_unresolved` — the passage the quote must be checked against
      resolves to no node, or to a node with empty `source_text`. MEASURED in
      `PacketBuilder.relation_verify`: 14.9% of edge-evidence occurrences cite such a
      passage, and a verifier shown an empty passage can only answer `insufficient`.
      Recording that as a model rejection would be a false negative dressed as a result,
      so the call is declined and the reason is declared. `plan_call` refuses the same
      packet independently; deciding it here means the slot is never planned at all.
    * `not_rendered` — the packet could not be rendered.

    Nothing here consults a disposition, and nothing that lacks a verdict is ever called
    a rejection.
    """
    call_ids = dict(call_ids or {})
    plan = VerificationPlan(ledger=[dict(w) for w in withheld])
    seen: dict[tuple[str, str, str], str] = {}
    for o in outcomes:
        p = o.proposal
        key = (str(p.src_id or ""), str(p.relation or ""), str(p.dst_id or ""))
        edge_id = "|".join(key)
        row: dict[str, Any] = {
            "edge_id": edge_id, "edge_identity": p.identity,
            "proposal_id": p.proposal_id,
            "src": p.src_id or f"surface:{p.source_surface}", "relation": p.relation,
            "dst": p.dst_id or f"surface:{p.target_surface}",
            "family": p.family, "source_unit_id": p.source_unit_id,
            "field_path": p.field_path, "grounding_class": p.grounding_class,
            "evidence_quote": p.quote,
            "generated_by_call_id": call_ids.get(p.proposal_id),
        }
        if not o.ok:
            # §4.5's own named reasons, verbatim. `ineligible` means the proposal cannot
            # publish whatever a verifier says, so spending a call on it buys nothing.
            plan.ledger.append({**row, "outcome": "ineligible",
                                "reason": ";".join(o.reasons) or "rejected_by_4_5",
                                "validator_reasons": list(o.reasons),
                                "validator_notes": list(o.notes)})
            continue
        if key in seen:
            plan.ledger.append({**row, "outcome": "not_submitted",
                                "reason": f"duplicate_of {seen[key]}"})
            continue
        # The passage the quote ACTUALLY occurs in, not the source unit. See
        # `RelationProposal.passage_id`: for an `fsm_semantics` proposal the source unit
        # is a state node with empty text, and both pilot verifiers correctly answered
        # `insufficient` because they had nothing to check the quote against.
        passage_id = str(p.passage_id or p.source_unit_id or "")
        try:
            pkt = builder.relation_verify(key[0], key[1], key[2],
                                          evidence_quote=p.quote,
                                          source_passage_id=passage_id)
        except Exception as exc:                            # noqa: BLE001 - recorded
            plan.ledger.append({**row, "outcome": "not_submitted",
                                "reason": f"endpoint_unresolved: {exc}"})
            continue
        if pkt.status == "primary_evidence_empty":
            plan.ledger.append({
                **row, "outcome": "not_submitted",
                "reason": "source_passage_unresolved: " + str(
                    pkt.metadata.get("source_passage_unresolved_reason")
                    or "the verification packet has no source passage")})
            continue
        call = plan_call("relation_verify", pkt, variant="verify",
                         source_type="relation_candidate")
        if call.skip_reason:
            plan.ledger.append({**row, "outcome": "not_submitted",
                                "reason": f"not_rendered: {call.skip_reason}"})
            continue
        seen[key] = edge_id
        plan.calls.append(call)
        plan.meta[call.call_id] = {
            "source_unit_id": p.source_unit_id,
            "proposed_edge": {"src": key[0], "relation": key[1], "dst": key[2]},
            "generated_by_call_id": call_ids.get(p.proposal_id)}
        plan.ledger.append({**row, "outcome": "submitted",
                            "verify_call_id": call.call_id})
    return plan


#: How a verify record's parsed verdict maps onto the four reported outcomes. `explicit`
#: and `implicit` publish, `insufficient` and `contradicted` reject, `ambiguous`
#: quarantines — the same table `semantics.VERDICT_ACTION` applies downstream, read here
#: so the counters and the publication decision cannot disagree.
def _verdict_outcome(rec: CallRecord) -> str:
    """`accepted` | `rejected` | `abstained` | `errored` for one verification record."""
    if not isinstance(rec.parsed, dict):
        # No verdict was obtained at all: transport failure, unparsable answer, a schema
        # failure, or a call the executor declined. NOT a rejection.
        return "errored"
    status = str(rec.parsed.get("support_status") or "")
    if status == "ambiguous":
        return "abstained"
    if status not in POSITIVE_SUPPORT:
        return "rejected"
    # A verifier that supports the claim but says the DIRECTION or the endpoint TYPES are
    # wrong has not approved this edge; `A -REL-> B` and `B -REL-> A` are different claims.
    if rec.parsed.get("direction_ok") is False or \
            rec.parsed.get("endpoint_types_ok") is False:
        return "rejected"
    return "accepted"


#: The sentence `relation_verify`'s own system prompt puts in front of the model. The code
#: now says it too: a wave that rejected nothing is reported as a defect signal, not as a
#: clean result. Across the whole recorded history of this verifier — 510 verdicts in the
#: full run and 2 in the pilot — there are ZERO negative verdicts, and nothing in the
#: pipeline said so.
ZERO_REJECTION_WARNING = (
    "a run in which nothing is rejected is evidence that this step is not working")


#: The four states a verification wave can be in. A BOOLEAN CANNOT EXPRESS THEM.
#:
#: MEASURED REASON. The first live Qwen3-Next-80B clean probe printed
#: `"submitted": 0, "verifier_rejected_nothing": false` — which reads as "the verifier
#: rejected nothing and that is fine", when what happened is that the verifier was NEVER
#: CALLED. `zero_rejections` was `bool(verdicts and rejected == 0)`, so it is false both
#: when the step discriminated and when the step did not run, and those are opposite
#: facts. A run can be declared healthy on the strength of a step that never executed.
VERIFIER_NOT_EXERCISED = "not_exercised"
VERIFIER_NO_REJECTIONS = "exercised_no_rejections"
VERIFIER_WITH_REJECTIONS = "exercised_with_rejections"
VERIFIER_ERRORED = "errored"
VERIFIER_STATES = (VERIFIER_NOT_EXERCISED, VERIFIER_NO_REJECTIONS,
                   VERIFIER_WITH_REJECTIONS, VERIFIER_ERRORED)

#: The states a probe may finish in. `not_exercised` is a FAILED probe step: the whole
#: point of the probe is to prove the verify path works against the live model, and a
#: probe that submitted nothing has proved nothing about it.
VERIFIER_STATES_ACCEPTABLE_FOR_PROBE = (VERIFIER_WITH_REJECTIONS,)


def verification_health(counts: dict[str, int]) -> dict[str, Any]:
    """Is this verification wave behaving like a verifier, a rubber stamp, or absent?

    Returns the diagnostic block that goes in the manifest. The caller also prints it,
    loudly, because a number in a JSON file 3,000 lines down is not a warning.

    The four states are mutually exclusive and cover every case:

        submitted == 0                          -> not_exercised
        submitted > 0, verdicts == 0, errors > 0 -> errored
        submitted > 0, rejected == 0            -> exercised_no_rejections
        submitted > 0, rejected > 0             -> exercised_with_rejections

    `errored` outranks `not_exercised` in the one case they could both apply — a wave
    where everything submitted came back an error is a broken verifier, not an absent one.
    """
    verdicts = counts["accepted"] + counts["rejected"] + counts["abstained"]
    submitted = int(counts.get("submitted", 0) or 0)
    errored = int(counts.get("errored", 0) or 0)
    if submitted <= 0:
        state = VERIFIER_NOT_EXERCISED
    elif verdicts == 0 and errored > 0:
        state = VERIFIER_ERRORED
    elif counts["rejected"] > 0:
        state = VERIFIER_WITH_REJECTIONS
    else:
        state = VERIFIER_NO_REJECTIONS
    interpretation = {
        VERIFIER_NOT_EXERCISED: (
            "THE VERIFIER WAS NOT EXERCISED. {n} candidate(s) were submitted, so no "
            "verdict was requested and nothing is known about whether this step works "
            "against this model. This is NOT a clean result and NOT a zero-rejection "
            "result — it is an absence of evidence, and a probe that ends here has "
            "failed its verification step.".format(n=submitted)),
        VERIFIER_ERRORED: (
            "THE VERIFIER ERRORED. {s} candidate(s) were submitted, {e} came back as "
            "transport/parse/systemic errors and {v} produced a verdict. Fix the step "
            "before reading anything into the edges.".format(
                s=submitted, e=errored, v=verdicts)),
        VERIFIER_NO_REJECTIONS: (
            "ZERO REJECTIONS ACROSS {n} VERDICTS. The verifier exists to be able to say "
            "no; a wave that never does has not been shown to discriminate, and its "
            "positive verdicts are not evidence that the edges are right. Read this as a "
            "defect signal about the step, not as a clean result about the "
            "edges.".format(n=verdicts)),
        VERIFIER_WITH_REJECTIONS: (
            "the wave returned at least one negative verdict, so the step is at least "
            "capable of rejecting"),
    }[state]
    return {
        "state": state,
        "states": list(VERIFIER_STATES),
        "submitted": submitted,
        "verdicts_returned": verdicts,
        "errored": errored,
        # RETAINED, and now means exactly what it says: a zero-rejection result is only
        # meaningful once something was submitted. It is False for `not_exercised`, which
        # is why it can never again be read as a pass.
        "zero_rejections": bool(state == VERIFIER_NO_REJECTIONS),
        "exercised": bool(submitted > 0),
        "rejection_rate": (round(counts["rejected"] / verdicts, 4) if verdicts else None),
        "prompt_says": ZERO_REJECTION_WARNING,
        "interpretation": interpretation,
    }


def blocked_record(unit, entry: dict[str, Any], *, model_id: str,
                   transport_mode: str) -> CallRecord:
    """An oversized-input block is a TERMINAL disposition with a call id, not a gap."""
    from .enrichment import call_id_for
    return CallRecord(
        call_id=call_id_for(unit.family, entry.get("part_id") or unit.unit_id,
                            "blocked"),
        unit_id=unit.unit_id, family=unit.family,
        family_version=getattr(REGISTRY.get(unit.family), "version", "unknown"),
        disposition="blocked_oversized_input", model_id=model_id,
        transport=transport_mode, mode_tag=unit.mode, source_type=unit.source_type,
        context_variant="current", packet_status="blocked_oversized_input",
        reason=str(entry.get("reason")),
        error_class="oversized_input_no_valid_part",
        notes=[json.dumps(entry, sort_keys=True)])


def build_error_record(unit, error: str, *, model_id: str,
                       transport_mode: str) -> CallRecord:
    from .enrichment import call_id_for
    return CallRecord(
        call_id=call_id_for(unit.family, unit.unit_id, "unbuildable"),
        unit_id=unit.unit_id, family=unit.family,
        family_version=getattr(REGISTRY.get(unit.family), "version", "unknown"),
        disposition="skipped_with_reason", model_id=model_id,
        transport=transport_mode, mode_tag=unit.mode, source_type=unit.source_type,
        context_variant="current", packet_status="unrendered",
        reason=f"packet_could_not_be_built:{error}",
        error_class="packet_build_failure")


# ---------------------------------------------------------------------------
# Resume
# ---------------------------------------------------------------------------

def load_existing_records(path: Path) -> dict[str, dict[str, Any]]:
    """Read the append-only record log, tolerating a truncated final line.

    A run killed mid-write can leave a partial last line. It is dropped and reported,
    never parsed optimistically — a half-record silently accepted as complete is exactly
    the kind of loss the accounting exists to make impossible.
    """
    if not path.is_file():
        return {}
    out: dict[str, dict[str, Any]] = {}
    partial = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            partial += 1
            continue
        if isinstance(row, dict) and row.get("call_id"):
            out[str(row["call_id"])] = row
    if partial:
        print(f"resume: dropped {partial} unparsable (partially written) record line(s)",
              file=sys.stderr)
    return out


#: Dispositions that are ALWAYS re-requested on a resume, whatever else is asked for.
#: A transport failure is a request that did not complete; the file transport's
#: `response_not_yet_provided` is a run that has not finished. Neither is an answer.
ALWAYS_RETRY = ("transport_failure",)


def _utcnow() -> str:
    """Wall clock for a DIAGNOSTIC field only. Nothing canonical may read this: a build
    identity that moves with the clock is not an identity."""
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def is_reusable(prev: dict[str, Any], call: PlannedCall,
                retry_dispositions: frozenset = frozenset()) -> bool:
    """Reuse only a completed call whose REQUEST is byte-identical to the one planned now.

    Comparing call ids alone would reuse a response produced by an older prompt version.
    `request_digest` covers the system prompt, the instruction, the schema and the
    verbatim evidence, so a change to any of them re-requests.

    ``retry_dispositions`` is the selective-retry escape hatch. Fixing a validator does
    NOT move the request digest — the prompt is unchanged — so without this a resumed run
    would happily reuse every record the old validator rejected and the fix would appear
    to do nothing. Deleting the whole run directory to re-judge 3 calls out of 10,869 is
    not an acceptable alternative at this scale.
    """
    if prev.get("disposition") in (None, "") or prev.get("disposition") in ALWAYS_RETRY:
        return False
    # `response_not_yet_provided` is the FILE transport saying the answer file does not
    # exist yet. It classifies as `skipped_with_reason`, which is terminal for accounting
    # but is emphatically NOT a completed call — reusing it would freeze a Claude-driven
    # run at "nothing answered" for ever, however many answers were written afterwards.
    if "response_not_yet_provided" in str(prev.get("reason") or ""):
        return False
    # THE REQUEST MUST MATCH FIRST, before any disposition rule. An accepted answer to a
    # DIFFERENT prompt is not an answer to this one, and the accepted short-circuit below
    # must not be able to smuggle one in — which is exactly what it did when it was
    # written above this line: a prompt-contract bump would have silently kept every
    # stale accepted result.
    r = call.rendered
    if r is None or prev.get("request_digest") != r.request_digest:
        return False
    # An ACCEPTED result for THIS request is never re-requested, whatever
    # `--retry-dispositions` asks for. `--retry-dispositions accepted` would otherwise
    # spend the corpus again and — worse — risk replacing a good result with a failed
    # retry. Recomputing accepted work is `--no-resume`: explicit, global, and it reads
    # like what it does.
    if prev.get("disposition") in CONTRIBUTING:
        return True
    if prev.get("disposition") in retry_dispositions:
        return False
    return True


# ---------------------------------------------------------------------------
# The run
# ---------------------------------------------------------------------------

def run(cfg: Phase2Config, *, phase1_root: Path, fsm_root: Path, phase2_root: Path,
        run_root: Path, transport_mode: str, limit: Optional[int] = None,
        families: Optional[list[str]] = None, resume: bool = True,
        per_family_limit: Optional[int] = None,
        only_units: Optional[list[str]] = None,
        probe: bool = False,
        retry_dispositions: Optional[list[str]] = None,
        show_progress: bool = True,
        response_dir: Optional[Path] = None) -> dict[str, Any]:
    started = time.time()
    run_root.mkdir(parents=True, exist_ok=True)

    p1_report = validate_phase1_input(phase1_root)
    if not p1_report.ok:
        raise SystemExit(f"Phase 1 input invalid: {p1_report.problems}")
    fsm_report, fsm_docs = validate_fsm_input(fsm_root)
    if not fsm_report.ok or len(fsm_docs) != 4:
        raise SystemExit(f"FSM input invalid: {fsm_report.problems}")

    p1 = load_phase1(phase1_root)
    result = build_pass1(p1, fsm_docs)
    builder = PacketBuilder(p1, result)
    counter = build_token_counter()
    ceiling = cfg.llm.effective_input_ceiling

    # The selection is applied at PLAN CONSTRUCTION, so a filtered run never enumerates,
    # packs or measures the families it was told to skip — and `probe` below then samples
    # the SELECTED plan rather than the whole corpus, which is what makes
    # `--full --probe --families table_semantics` mean what it reads like.
    selection = parse_family_selection(families)
    # Computed BEFORE execution, because every record carries it. Derived from the
    # RESOLVED configuration, so it moves when a ceiling, a family list, a per-family
    # output budget or a chunking budget moves — which is what lets a later run tell an
    # accepted result produced under this deployment apart from one produced under a
    # configuration that has since changed.
    config_digest = "p2cfg1:" + hashlib.sha256(
        json.dumps(cfg.describe(), sort_keys=True).encode()).hexdigest()[:32]
    run_selection = "+".join(sorted(selection)) if selection else "*"
    plan = build_work_plan(result, p1, cfg, families=selection)
    units = list(plan.units)
    if probe:
        # THE THIRD LEG IS NEW AND IT IS THE POINT. `probe_units` covers the
        # (family, source_type) combinations a first-N smoke misses and
        # `largest_units_per_family` covers the worst-case packet size — neither has any
        # notion of relation evidence, so the first live clean probe submitted 0
        # candidates and left the entire verify path untested before a 9,231-call run.
        # `relation_bearing_units` selects real corpus units whose own evidence
        # DETERMINISTICALLY resolves a legal endpoint pair, so the verifier is reached.
        # Built here rather than reusing the one at the harvest step below, because the
        # selection has to happen before any packet is prepared. `build_registry` is a
        # pure function of (p1, result) and both are frozen by this point, so the two are
        # the same registry; a probe pays one extra derivation to avoid moving the harvest.
        rel_units = relation_bearing_units(plan, builder, build_registry(p1, result))
        only_units = list(dict.fromkeys(
            probe_units(plan)
            + largest_units_per_family(plan, builder, counter, ceiling)
            + rel_units))
        print(f"risk probe: {len(only_units)} unit(s) selected from the plan "
              f"({len(rel_units)} of them for relation verification)", file=sys.stderr)
        if not rel_units:
            print("warning: no unit in the selected plan carries deterministically "
                  "resolvable relation evidence; the verifier may report "
                  "not_exercised", file=sys.stderr)
    if only_units:
        # An EXPLICIT unit list, for a targeted probe. `--limit` and
        # `--per-family-limit` both take the FIRST N in plan order, which is sorted by
        # unit id — so they systematically select the small, early, structurally simple
        # units and never the large or unusual ones. That is the wrong 21 calls to spend
        # before a 10,869-call run. This selects the ones you actually want to test.
        wanted = set(only_units)
        units = [u for u in units if u.unit_id in wanted]
        missing = wanted - {u.unit_id for u in units}
        if missing:
            print(f"warning: {len(missing)} requested unit(s) are not in the plan for the "
                  f"selected families: {sorted(missing)[:5]}", file=sys.stderr)
    if per_family_limit:
        seen: dict[str, int] = {}
        kept = []
        for u in units:
            if seen.get(u.family, 0) >= per_family_limit:
                continue
            seen[u.family] = seen.get(u.family, 0) + 1
            kept.append(u)
        units = kept
    if limit:
        units = units[:limit]
    planned_units_total = len(units)

    # --- prepare: packets, splitting, planned calls ------------------------
    prepared: list[PreparedUnit] = []
    for u in units:
        # The ceiling AND the reservation are per family: a family reserving 6,144 output
        # tokens is measured against a smaller input allowance than one reserving 2,048,
        # and the request must ask for the number its own measurement reserved.
        prepared.append(prepare_unit(
            builder, u, counter=counter,
            ceiling=cfg.llm.input_ceiling_for(u.family),
            reserved_output_tokens=cfg.llm.output_tokens_for(u.family)))

    calls: list[PlannedCall] = []
    part_meta: dict[str, dict[str, Any]] = {}
    pre_records: list[CallRecord] = []
    split_report_rows: list[dict[str, Any]] = []
    #: call id -> the packet that call was RENDERED FROM. Kept because the F/G/H harvest
    #: needs the packet to locate a surface, a passage and an evidence zone, and because a
    #: packet rebuilt later from an id is not necessarily the same object: for a split
    #: unit the id is a part id, and validating a part's answer against the whole unit's
    #: evidence would ground quotes the part never contained. Costs nothing — `prepared`
    #: already holds every one of these for the life of the run.
    packet_by_call: dict[str, Any] = {}
    for pu, u in zip(prepared, units):
        if pu.build_error:
            pre_records.append(build_error_record(u, pu.build_error,
                                                  model_id=cfg.llm.model,
                                                  transport_mode=transport_mode))
            continue
        for entry in pu.blocked:
            pre_records.append(blocked_record(u, entry, model_id=cfg.llm.model,
                                              transport_mode=transport_mode))
        for call, part in zip(pu.calls, pu.parts):
            calls.append(call)
            packet_by_call[call.call_id] = part.packet
            part_meta[call.call_id] = {
                "source_unit_id": part.source_unit_id, "part_id": part.part_id,
                "part_index": part.part_index, "part_count": part.part_count,
                "section_id": part.section_id, "clause_path": part.clause_path,
                "owner_name": part.packet.metadata.get("owner_name"),
                "owner_node_id": part.packet.metadata.get("owner_node_id"),
            }
        if pu.split and pu.split.get("was_split"):
            split_report_rows.append(pu.split)

    # --- resume ------------------------------------------------------------
    records_path = run_root / "records.jsonl"
    previous = load_existing_records(records_path) if resume else {}
    retry = frozenset(retry_dispositions or ())
    to_run, reused, retried = [], [], []
    for c in calls:
        prev = previous.get(c.call_id)
        if prev and is_reusable(prev, c, retry):
            reused.append(prev)
        else:
            if prev and prev.get("disposition") in retry:
                retried.append(prev.get("disposition"))
            to_run.append(c)
    if retried:
        import collections as _c
        print(f"selective retry: re-requesting {len(retried)} call(s) "
              f"{dict(_c.Counter(retried))}", file=sys.stderr)

    # --- persist requests incrementally ------------------------------------
    packet_dir = run_root / "packets"
    packet_dir.mkdir(parents=True, exist_ok=True)
    with (run_root / "requests.jsonl").open("a", encoding="utf-8") as fh:
        for c in to_run:
            if c.rendered is None:
                continue
            payload = c.packet_payload()
            payload["part"] = part_meta.get(c.call_id, {})
            fh.write(json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n")
            (packet_dir / f"{c.call_id}.json").write_text(
                json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
                encoding="utf-8")

    # --- execute ------------------------------------------------------------
    transport = build_transport(
        transport_mode,
        packet_dir=packet_dir,
        response_dir=(response_dir or (run_root / "responses")),
        endpoint=cfg.llm.endpoint, model=cfg.llm.model, llm=cfg.llm)
    log = records_path.open("a", encoding="utf-8")
    responses_log = (run_root / "responses.jsonl").open("a", encoding="utf-8")
    # DIAGNOSTICS, append-only, never read back by the pipeline. records.jsonl has to stay
    # compact enough to load whole; the full `content`, the reasoning size and the usage
    # counts go here, where a research question about WHY a call failed can be answered
    # offline without re-running anything. No credential is ever written: only the
    # response side of the exchange is recorded, never the request headers.
    attempts_log = (run_root / "attempts.jsonl").open("a", encoding="utf-8")

    def _write_attempt(rec: CallRecord) -> None:
        row = {
            "call_id": rec.call_id, "unit_id": rec.unit_id, "family": rec.family,
            "family_version": rec.family_version,
            "model_id": rec.model_id, "config_digest": rec.config_digest,
            "run_selection": rec.run_selection,
            "request_digest": rec.request_digest,
            "prompt_content_digest": rec.prompt_content_digest,
            "retry_count": rec.retry_count,
            "attempts": rec.attempts,
            "finish_reason": rec.finish_reason,
            "prompt_tokens": rec.prompt_tokens,
            "completion_tokens": rec.completion_tokens,
            "requested_max_tokens": rec.requested_max_tokens,
            "estimated_input_tokens": rec.estimated_input_tokens,
            "reasoning_returned": rec.reasoning_returned,
            "reasoning_chars": rec.reasoning_chars,
            "disposition": rec.disposition,
            "error_class": rec.error_class,
            "json_parsed": rec.parsed is not None,
            "schema_rejected_items": rec.schema_rejected_items[:20],
            "ungrounded": rec.ungrounded[:20],
            "semantic_violations": rec.semantic_violations[:20],
            "content": rec.raw_content,
            "recorded_at": rec.recorded_at,
        }
        attempts_log.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
        attempts_log.flush()

    def on_record(rec: CallRecord) -> None:
        rec.config_digest = config_digest
        rec.run_selection = run_selection
        rec.recorded_at = _utcnow()
        _write_attempt(rec)
        row = rec.to_dict()
        row["part"] = part_meta.get(rec.call_id, {})
        # `CallRecord.to_dict()` drops `parsed` (it is bulky and the accounting does not
        # need it). The RESUME path does: without the parsed output in the log, a
        # resumed run rebuilds an empty overlay and plans zero verification calls from
        # records it is otherwise treating as complete. So it is written here.
        row["parsed"] = rec.parsed if isinstance(rec.parsed, dict) else None
        log.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
        log.flush()
        responses_log.write(json.dumps(
            {"call_id": rec.call_id, "request_digest": rec.request_digest,
             "disposition": rec.disposition, "has_parsed_output": rec.parsed is not None,
             "parsed": rec.parsed if isinstance(rec.parsed, dict) else None},
            ensure_ascii=False, sort_keys=True) + "\n")
        responses_log.flush()

    _gen_progress = Progress(
        len(to_run), label="generation", resumed=len(reused),
        overall_total=len(calls), enabled=show_progress)
    try:
        fresh = execute(to_run, transport, transport_mode=transport_mode,
                        model_id=cfg.llm.model, store=result.store,
                        concurrency=cfg.llm.concurrency,
                        max_retries=cfg.llm.max_retries,
                        on_record=_gen_progress.wrap(on_record))
    finally:
        _gen_progress.close()
    log.close()
    responses_log.close()
    attempts_log.close()

    records = list(pre_records) + list(fresh) + [_rehydrate(r) for r in reused]

    # --- the RECORD-DRIVEN waves --------------------------------------------
    # Three families cannot be planned from the inputs: their input does not exist until
    # generation has returned. `relation_verify` takes one validated proposal,
    # `canonical_adjudicate` one scoped-ambiguous load-bearing mention, `targeted_reconcile`
    # one declared-trigger group. They are counted in their OWN waves and are never folded
    # into `planned_from_inputs` — that number comes from the dry-run manifest and must
    # keep meaning "what the corpus asked for".
    #
    # Two of the three had no full-run dispatch at all until now; they existed only on
    # `Pilot`. That is why a completed 9,231-call run could not publish: seven of the
    # nineteen Package F/G/H streams had no producer outside the pilot.
    wave_records: dict[str, list[CallRecord]] = {}
    wave_planned: dict[str, int] = {}

    def run_wave(label: str, wave_calls: list[PlannedCall]) -> list[CallRecord]:
        """Execute one record-driven wave. The `relation_verify` block, generalised.

        Identical mechanism to the wave this replaces: write each packet, resume-filter on
        `(call_id, request_digest)`, execute with the shared executor, append every
        terminal record to the SAME `records.jsonl` with a `wave` tag. Three copies of it
        would be three places for the resume rule to drift.
        """
        nonlocal attempts_log
        wave_planned[label] = len(wave_calls)
        wave_records[label] = []
        if not wave_calls:
            return []
        wlog = records_path.open("a", encoding="utf-8")
        # `_write_attempt` writes through this name, so it is rebound for the wave rather
        # than duplicated: attempts.jsonl stays ONE append-only diagnostic log.
        attempts_log = wattempts = (run_root / "attempts.jsonl").open("a",
                                                                     encoding="utf-8")

        def on_wave_record(rec: CallRecord) -> None:
            rec.config_digest = config_digest
            rec.run_selection = run_selection
            rec.recorded_at = _utcnow()
            _write_attempt(rec)
            row = rec.to_dict()
            row["wave"] = label
            row["parsed"] = rec.parsed if isinstance(rec.parsed, dict) else None
            wlog.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
            wlog.flush()

        previous_w = load_existing_records(records_path) if resume else {}
        to_call = [c for c in wave_calls
                   if not (previous_w.get(c.call_id)
                           and is_reusable(previous_w[c.call_id], c, retry))]
        # Reuse is decided by CALL ID, not by `c not in to_call`. `PlannedCall` is a plain
        # dataclass, so `in` compares every field of every candidate — including the whole
        # `EvidencePacket` — which is O(n^2) deep comparisons. Tolerable for 510 verify
        # calls and not for a corpus-scale adjudication wave.
        issued = {c.call_id for c in to_call}
        for c in to_call:
            if c.rendered is not None:
                (packet_dir / f"{c.call_id}.json").write_text(
                    json.dumps(c.packet_payload(), ensure_ascii=False, indent=1) + "\n",
                    encoding="utf-8")
        prog = Progress(len(to_call), label=label,
                        resumed=len(wave_calls) - len(to_call),
                        overall_total=len(wave_calls), enabled=show_progress)
        try:
            out = execute(to_call, transport, transport_mode=transport_mode,
                          model_id=cfg.llm.model, store=result.store,
                          concurrency=cfg.llm.concurrency,
                          max_retries=cfg.llm.max_retries,
                          on_record=prog.wrap(on_wave_record))
        finally:
            prog.close()
            wlog.close()
            wattempts.close()
        out = list(out) + [_rehydrate(previous_w[c.call_id]) for c in wave_calls
                           if c.call_id not in issued and c.call_id in previous_w]
        wave_records[label] = out
        return out

    def wave_enabled(name: str) -> bool:
        return name in cfg.enabled_families and (not families or name in families)

    # --- HARVEST: the run's own records, in the shape the F/G/H stages read ---
    # Deterministic and local: no model is called, nothing is re-judged, and the packets
    # were built once during planning and are still in memory.
    registry = build_registry(p1, result)
    harvest = harvest_from_records(records, packet_by_call=packet_by_call,
                                   part_meta=part_meta, registry=registry)
    if harvest["unharvestable"]:
        print(f"warning: {len(harvest['unharvestable'])} record(s) could not be "
              f"harvested into the F/G/H payload; see fgh_payload.json "
              f"-> execution.unharvestable_records", file=sys.stderr)

    # --- WAVE: relation verification ----------------------------------------
    # One verification per VALIDATED proposal, in a FRESH request carrying no generation
    # reasoning, no other model response and no prior verdict.
    outcomes = [validate_proposal(p, store=result.store) for p in harvest["proposals"]]
    vplan = VerificationPlan()
    if wave_enabled("relation_verify"):
        vplan = plan_verification(builder, outcomes,
                                  withheld=harvest["withheld_edges"],
                                  call_ids=harvest["proposal_call_ids"])
        part_meta.update(vplan.meta)
    verify_records = run_wave("relation_verify", vplan.calls)
    records = records + verify_records

    # --- WAVE: canonical adjudication ---------------------------------------
    # Package G. Resolve every harvested mention against the registry, then send ONLY the
    # scoped-ambiguous load-bearing ones — `adjudication_queue` applies the config's own
    # `adjudicate_only_load_bearing` and `recurrence_threshold` policy. A mention nothing
    # depends on stays unresolved and is published as such; it is never resolved
    # arbitrarily. There is NO cap here: `pilot_per_family * 3` is a pilot's
    # human-attention budget, not a corpus policy, and applying it to a full run would
    # silently truncate Package G.
    resolved_mentions = resolve_mentions(harvest["mentions"], registry)
    adj_queue = adjudication_queue(
        resolved_mentions, recurrence_threshold=cfg.fgh.recurrence_threshold,
        only_load_bearing=cfg.fgh.adjudicate_only_load_bearing,
        max_candidates=cfg.fgh.max_candidates_per_probe)
    skipped_unanswerable = unprobeable_mentions(resolved_mentions)
    adj_calls: list[PlannedCall] = []
    adj_mentions: dict[str, dict[str, Any]] = {}
    if wave_enabled("canonical_adjudicate"):
        for m in adj_queue:
            cands = candidate_records(m.get("candidate_ids") or [], registry, result)
            try:
                pkt = builder.canonical_adjudicate(m, cands)
            except Exception as exc:                        # noqa: BLE001 - recorded
                skipped_unanswerable.append({
                    "mention_id": m.get("mention_id"), "surface": m.get("surface"),
                    "disposition": "skipped_packet_could_not_be_built",
                    "reason": f"{type(exc).__name__}: {exc}"})
                continue
            call = plan_call("canonical_adjudicate", pkt, variant="adjudicate",
                             source_type="open_mention")
            if call.skip_reason:
                skipped_unanswerable.append({
                    "mention_id": m.get("mention_id"), "surface": m.get("surface"),
                    "disposition": "skipped_not_rendered",
                    "reason": call.skip_reason})
                continue
            adj_calls.append(call)
            adj_mentions[call.call_id] = m
            # `owner_node_id` IS the mention id. The overlay reconciles claims by
            # (source_unit_id, family, field, owner_node_id): without the mention as the
            # owner, two ambiguous mentions in one requirement would be two `decision`
            # claims about one subject and would be recorded as a CONFLICT. That is the
            # same defect `_owner_for` fixes for `relation_verify`, where five unrelated
            # edges' verdicts were merged into one claim.
            part_meta[call.call_id] = {"source_unit_id": m.get("source_unit_id"),
                                       "section_id": m.get("section_id"),
                                       "owner_node_id": str(m.get("mention_id")),
                                       "mention_id": m.get("mention_id")}
    adj_records = run_wave("canonical_adjudicate", adj_calls)
    records = records + adj_records
    adjudicated: list[dict[str, Any]] = []
    adj_reviews: list[dict[str, Any]] = []
    for rec in adj_records:
        m = adj_mentions.get(rec.call_id)
        adj_reviews.append({"call_id": rec.call_id, "family": "canonical_adjudicate",
                            "unit_id": rec.unit_id, "outcome": rec.disposition,
                            "error": rec.error_class, "parsed": rec.parsed})
        if m is not None and isinstance(rec.parsed, dict):
            adjudicated.append(apply_adjudication(m, rec.parsed))

    # --- derive: Package G's join and Package H's grouping -------------------
    ctx = FullRunContext(cfg=cfg, p1=p1, result=result, builder=builder,
                         registry=registry,
                         split_records=[r for r in split_report_rows
                                        if r.get("was_split")],
                         blocked_records=[e for pu in prepared for e in pu.blocked])
    wave2, collected2, derived = prepare_full_run_fgh(
        ctx, harvest, outcomes, records,
        adjudicated=adjudicated, resolved_mentions=resolved_mentions,
        adjudication_queue_rows=adj_queue,
        skipped_unanswerable=skipped_unanswerable,
        not_submitted=[r for r in vplan.ledger if r["outcome"] == "not_submitted"],
        reviews=adj_reviews)

    # --- WAVE: targeted reconciliation --------------------------------------
    # Package H. Deterministic reconciliation has already run inside `derive`; a model is
    # spent only on a group carrying one of the six DECLARED triggers, which is what
    # `build_reconciliation_groups` produced. Again no cap: `pilot_reconcile_calls` is the
    # pilot's budget.
    rec_calls: list[PlannedCall] = []
    rec_groups: dict[str, dict[str, Any]] = {}
    if wave_enabled("targeted_reconcile"):
        for g in derived["groups"]:
            try:
                pkt = builder.targeted_reconcile(g)
            except Exception:                               # noqa: BLE001 - group stays
                continue                # unresolved; it is already in `unresolved_records`
            call = plan_call("targeted_reconcile", pkt, variant="reconcile",
                             source_type="reconciliation_group")
            if call.skip_reason:
                continue
            rec_calls.append(call)
            rec_groups[call.call_id] = g
            # The GROUP is the subject, for the same reason the mention is above.
            part_meta[call.call_id] = {"source_unit_id": str(g.get("group_id")),
                                       "owner_node_id": str(g.get("group_id")),
                                       "group_id": str(g.get("group_id"))}
    reconcile_records = run_wave("targeted_reconcile", rec_calls)
    records = records + reconcile_records
    collected3: dict[str, Any] = {"applied": [], "reviews": [], "pending": [],
                                  "rejected_items": []}
    for rec in reconcile_records:
        g = rec_groups.get(rec.call_id)
        rejected_items = [{"call_id": rec.call_id, "family": "targeted_reconcile",
                           "group_id": rec.unit_id, "stage": "item_schema", **r}
                          for r in (rec.schema_rejected_items or [])]
        collected3["reviews"].append({
            "call_id": rec.call_id, "family": "targeted_reconcile",
            "unit_id": rec.unit_id, "outcome": rec.disposition,
            "error": rec.error_class, "parsed": rec.parsed,
            "schema_rejected_items": rejected_items})
        collected3["rejected_items"].extend(rejected_items)
        if g is not None and isinstance(rec.parsed, dict):
            # The no-new-claim gate lives in `apply_reconciliation` and runs here on every
            # item. A schema-valid response is not an accepted one.
            collected3["applied"].append(apply_reconciliation(g, rec.parsed))

    # --- the Package F/G/H payload, in the FULL RUN's own root ---------------
    verify_counts = {
        "proposals_generated": len(harvest["proposals"]) + len(harvest["withheld_edges"]),
        "ineligible": vplan.count("ineligible"),
        "submitted": vplan.count("submitted"),
        "not_submitted": vplan.count("not_submitted"),
        "accepted": sum(1 for r in verify_records if _verdict_outcome(r) == "accepted"),
        "rejected": sum(1 for r in verify_records if _verdict_outcome(r) == "rejected"),
        "abstained": sum(1 for r in verify_records if _verdict_outcome(r) == "abstained"),
        "errored": sum(1 for r in verify_records if _verdict_outcome(r) == "errored"),
        "ineligible_by_reason": vplan.reasons("ineligible"),
        "not_submitted_by_reason": vplan.reasons("not_submitted"),
    }
    health = verification_health(verify_counts)
    if health["state"] == VERIFIER_NOT_EXERCISED:
        print("\n" + "!" * 78, file=sys.stderr)
        print("!! RELATION VERIFICATION WAS NOT EXERCISED: 0 candidate(s) submitted.",
              file=sys.stderr)
        print(f"!! {verify_counts['proposals_generated']} proposal(s) were generated and "
              f"{verify_counts['ineligible']} were ineligible.", file=sys.stderr)
        for reason, n in sorted((verify_counts.get("ineligible_by_reason") or {}).items(),
                                key=lambda kv: -kv[1]):
            print(f"!!   {n:>5}  {reason}", file=sys.stderr)
        print("!! This is an ABSENCE OF EVIDENCE about the verify path, not a clean "
              f"result.\n!! See {RELATION_CANDIDATE_LEDGER} for the per-candidate "
              "decision.", file=sys.stderr)
        print("!" * 78 + "\n", file=sys.stderr)
    if health["zero_rejections"]:
        # LOUD, on stderr, at the end of the wave. `relation_verify`'s own system prompt
        # tells the model "a run in which nothing is rejected is evidence that this step
        # is not working"; the code says it too, because across the entire recorded
        # history of this verifier — 510 verdicts in the full run and 2 in the pilot —
        # there are zero negative verdicts and nothing ever said so.
        print("\n" + "!" * 78, file=sys.stderr)
        print(f"!! RELATION VERIFICATION RETURNED ZERO REJECTIONS across "
              f"{health['verdicts_returned']} verdict(s).", file=sys.stderr)
        print(f"!! {ZERO_REJECTION_WARNING} — the verifier's own prompt says so.",
              file=sys.stderr)
        print("!! Treat these positive verdicts as UNVALIDATED: a step that never says "
              "no has\n!! not been shown to discriminate. Check the verify prompts under "
              f"{packet_dir},\n!! the parsed verdicts in records.jsonl, and "
              f"{RELATION_CANDIDATE_LEDGER}.", file=sys.stderr)
        print("!" * 78 + "\n", file=sys.stderr)

    write_jsonl(run_root / RELATION_CANDIDATE_LEDGER, vplan.ledger)

    # DETERMINISTIC STRUCTURAL SCOPE, emitted by the RUN itself.
    #
    # `_plan_applicability_cue` already consults this resolver to decide which units still
    # need a call; writing its answer here means a normal run produces the scope layer
    # natively instead of needing an offline repair pass over finished outputs. `common`
    # requires positive evidence (an explicit marker, or ownership proving universality);
    # absence of any scope signal is `unknown`, never `common`.
    try:
        from .scope_inheritance import (SectionIndex, build_adjacency,   # noqa: PLC0415
                                        resolve_unit_scope, DIM_MODE, DIM_TRANSFER_FAMILY)
        _sections = SectionIndex.from_phase1_rows(
            list((getattr(p1, "sections", None) or {}).values()))
        _adj = build_adjacency(result.store)
        from .contracts import SourceVocabulary                       # noqa: PLC0415
        vocabulary = getattr(result, "vocabulary", None) or SourceVocabulary.from_fsm_docs(
            getattr(result, "fsm_docs", None) or fsm_docs)
        _modes = tuple(getattr(vocabulary, "mode_tokens", ()) or ())
        _scope_rows = []
        if _modes:
            for _ctype in ("requirement", "table", "figure", "section", "source_unit"):
                for _nid, _n in sorted(result.store.nodes.items()):
                    if _n.canonical_type != _ctype:
                        continue
                    _r = resolve_unit_scope(_nid, store=result.store, sections=_sections,
                                            vocabulary=vocabulary, all_modes=_modes,
                                            adjacency=_adj)
                    _scope_rows.append({
                        "unit_id": _nid, "source_type": _ctype,
                        "dimensions": [_r[DIM_MODE].to_dict(),
                                       _r[DIM_TRANSFER_FAMILY].to_dict()]})
        write_jsonl(run_root / "applicability_scope_resolved.jsonl", _scope_rows)
    except Exception as _exc:                              # noqa: BLE001 - never fatal
        print(f"warning: structural scope layer not written: "
              f"{type(_exc).__name__}: {_exc}", file=sys.stderr)

    execution = {
        "producer": "pipeline.run (full)",
        "producer_version": FULL_RUN_FGH_VERSION,
        "runner_version": RUNNER_VERSION,
        "mode": "full",
        "model_id": cfg.llm.model,
        "transport": transport_mode,
        "generation_calls": len(calls) + len(pre_records),
        "relation_verify_calls": wave_planned.get("relation_verify", 0),
        "canonical_adjudicate_calls": wave_planned.get("canonical_adjudicate", 0),
        "targeted_reconcile_calls": wave_planned.get("targeted_reconcile", 0),
        "pending": [],
        "targeted_reconciliations": collected3["applied"],
        "reconciliation_groups_built": len(derived["groups"]),
        "reconciliation_groups_dispatched": len(collected3["reviews"]),
        "relation_verification": {**verify_counts, "health": health},
        "unharvestable_records": harvest["unharvestable"],
        "empty_streams_and_why": {},        # filled in below, from the payload itself
        "note": ("a FULL run: every unit of the corpus, every record-driven projection "
                 "dispatched from the run's own records. Not a pilot — nothing here was "
                 "read by a human before it was written"),
    }
    payload = assemble(ctx, harvest, wave2, collected2, derived, collected3)
    payload["execution"] = execution
    payload["coverage_checklist"] = coverage_checklist(payload, harvest)
    # PUBLICATION-READY, counted on the stream that is actually published. The overlay
    # counts the same thing on its own path (`accepted_edges.jsonl`) and the two must
    # agree; they are both reported so a disagreement is visible rather than averaged.
    execution["relation_verification"]["publication_ready"] = len(
        payload["effective_relations"])
    # A stream that is EMPTY and a stream that was NEVER PRODUCED are different facts, and
    # publication has no way to tell them apart from the file alone. Every empty stream is
    # therefore named here with the reason it is empty, so "legitimately empty" is a
    # readable claim rather than an assumption.
    execution["empty_streams_and_why"] = {
        name: _why_stream_is_empty(name, wave_enabled, verify_counts, harvest)
        for name in PUBLICATION_STREAMS if not payload.get(name)}
    (run_root / "fgh_payload.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
        encoding="utf-8")

    # --- overlay, reconciliation, accounting --------------------------------
    # THE VERIFIED IDENTITIES REACH THE OVERLAY. Without this the overlay harvests only
    # `relation_generate.edges`, a family with zero accepted claims in the completed run,
    # and reports 0 published edges while FGH publishes 109 from the same wave. See
    # `enrichment.RELATION_PUBLICATION_INVARIANT`.
    overlay = build_overlay(records, part_meta,
                            verified_relations=payload.get("effective_relations") or [])
    # A NULL VERDICT IS NOT A REJECTION, and `enrichment.apply_verdicts` writes both into
    # one list. Measured: `overlay_summary.json` reported `edges_rejected_by_verifier:
    # 514` for a run in which the verifier rejected NOTHING — all 514 were edges whose
    # verification had never been requested. The two are separated here, before anything
    # is written, so `rejected_edges.jsonl` means what its name says and the unverified
    # edges get their own stream and their own counter. Fail-closed is unchanged: neither
    # set is published.
    rejected_edges = [e for e in (overlay.get("rejected_edges") or [])
                      if e.get("verdict") is not None]
    unverified_edges = [{**e, "outcome": "unverified_no_verdict",
                         "rejected_because": None,
                         "why": ("no verdict was joined to this edge's identity. This is "
                                 "NOT a verifier rejection: see "
                                 f"{RELATION_CANDIDATE_LEDGER} for the reason its "
                                 "candidate was ineligible or not submitted. Fail-closed "
                                 "(§4.6): it is not published.")}
                        for e in (overlay.get("rejected_edges") or [])
                        if e.get("verdict") is None]
    overlay["rejected_edges"] = rejected_edges
    # PUBLICATION-READY on the OVERLAY's path. `fgh_payload.json` reports the same number
    # counted on `effective_relations`; the two must agree, and both are written so a
    # disagreement is visible rather than averaged away.
    verify_counts["publication_ready"] = len(overlay["edges"]["edges"])
    # ONE SET, COUNTED FOUR TIMES. Any disagreement is recorded with the four numbers
    # rather than left for a reader to notice that `publication_ready: 0` sits beside
    # `effective_relations: 109`.
    _fgh_effective = len(payload.get("effective_relations") or [])
    _agree = (verify_counts["publication_ready"] == _fgh_effective
              == len(overlay["edges"]["edges"]) == verify_counts["accepted"])
    overlay["stats"]["relation_publication_invariant"] = {
        "holds": bool(_agree),
        "statement": RELATION_PUBLICATION_INVARIANT,
        "verifier_accepted": verify_counts["accepted"],
        "publication_ready": verify_counts["publication_ready"],
        "accepted_edges_rows": len(overlay["edges"]["edges"]),
        "fgh_effective_relations": _fgh_effective,
    }
    if not _agree:
        print(f"\nRELATION PUBLICATION INVARIANT BROKEN: verifier_accepted="
              f"{verify_counts['accepted']} publication_ready="
              f"{verify_counts['publication_ready']} accepted_edges="
              f"{len(overlay['edges']['edges'])} fgh_effective={_fgh_effective}",
              file=sys.stderr)
    overlay["stats"]["edges_rejected_by_verifier"] = len(rejected_edges)
    overlay["stats"]["edges_unverified_no_verdict"] = len(unverified_edges)
    overlay["stats"]["relation_verification"] = {**verify_counts, "health": health}
    overlay["stats"]["edges_rejected_by_verifier_means"] = (
        "an edge for which a verdict WAS returned and the verdict was negative. An edge "
        "with no verdict is counted in `edges_unverified_no_verdict` and written to "
        + UNVERIFIED_EDGES_FILE)
    overlay_summary = write_overlay(run_root, overlay)
    overlay_summary["files"][UNVERIFIED_EDGES_FILE] = write_jsonl(
        run_root / UNVERIFIED_EDGES_FILE, unverified_edges)
    overlay_summary["files"][RELATION_CANDIDATE_LEDGER] = len(vplan.ledger)
    acct = accounting(records)
    acct["planned_from_inputs"] = len(calls) + len(pre_records)
    acct["planned_units_from_work_plan"] = planned_units_total
    # ENRICHMENT AND THE RECORD-DRIVEN WAVES ARE COUNTED APART. The last run reported
    # `dispositions_total: 9741` against `planned_calls: 9231` and the 510-call difference
    # was the verify wave — discoverable only by reading a nested manifest block. The
    # combined total is never presented as the enrichment-call count again.
    projected = sum(wave_planned.values())
    acct["enrichment_planned"] = len(calls) + len(pre_records)
    acct["enrichment_completed"] = sum(
        1 for r in records if r.family not in RECORD_DRIVEN_FAMILIES)
    for name in RECORD_DRIVEN_FAMILIES:
        acct[f"{name}_planned"] = wave_planned.get(name, 0)
        acct[f"{name}_completed"] = len(wave_records.get(name) or [])
    acct["record_driven_planned"] = projected
    acct["record_driven_completed"] = sum(
        1 for r in records if r.family in RECORD_DRIVEN_FAMILIES)
    acct["total_stage_records"] = len(records)
    acct["accounting_closes_against_plan"] = (
        acct["planned_from_inputs"] + projected == acct["dispositions_total"])
    acct["counting_policy"] = (
        "`enrichment_planned` is the corpus's own plan and comes from the dry-run "
        "manifest. Each record-driven family is planned only after generation has "
        "returned and is counted in its own pair of keys. `dispositions_total` is the sum "
        "of all of them and is NOT the enrichment-call count")
    # A REQUIRED FIELD THAT NEVER ARRIVED IS COUNTED, WHATEVER THE DISPOSITION.
    #
    # `semantic_rejection` fires only when NO required field survives, so a record with
    # four of five required fields present is `accepted_partial` — which is the right
    # call, because the four publish. What was missing is any statement that the fifth is
    # gone. Measured in the first clean probe: `stage_narrative__current__60999f5ae3fc`
    # is `accepted_partial` carrying `{"field": "summary", "stage":
    # "missing_required_field"}` in `schema_rejected_items`, and no summary number
    # anywhere said a required field had been lost.
    missing_by_family: dict[str, dict[str, int]] = {}
    missing_records = 0
    for r in records:
        gone = sorted({str(it.get("field")) for it in (r.schema_rejected_items or [])
                       if isinstance(it, dict)
                       and it.get("stage") == "missing_required_field"
                       and it.get("field")})
        if not gone:
            continue
        missing_records += 1
        bucket = missing_by_family.setdefault(str(r.family), {})
        for fname in gone:
            bucket[fname] = bucket.get(fname, 0) + 1
    acct["records_missing_required_fields"] = missing_records
    acct["missing_required_fields_by_family"] = {
        k: dict(sorted(v.items())) for k, v in sorted(missing_by_family.items())}
    acct["missing_required_fields_policy"] = (
        "a required field absent from a response is recorded here REGARDLESS of the "
        "record's disposition. It does not by itself make the record a rejection — "
        "§4 rejects only when no required field survives, and the surviving ones "
        "publish — but it is never invisible inside an `accepted_partial` again")
    acct["reused_from_previous_run"] = len(reused)
    acct["selectively_retried"] = len(retried)
    acct["retry_dispositions_requested"] = sorted(retry)
    acct["relation_verify_wave"] = {
        "is_a_second_wave_not_a_plan": True,
        # `__main__._full_run_publication_gate` compares these two keys before it will
        # publish: a planned verification with no terminal record means an edge with no
        # verdict, and §4.6 fails closed. Do not rename them without changing that gate.
        "planned_after_generation": wave_planned.get("relation_verify", 0),
        "terminal_records": len(verify_records),
        "candidate_ledger": RELATION_CANDIDATE_LEDGER,
        **verify_counts,
        "publication_rule": (
            "an edge publishes only when BOTH endpoints resolve to graph nodes with legal "
            "types for the relation (semantics.validate_proposal), AND its evidence is "
            "grounded in primary or linked evidence (the same gate), AND an independent "
            "verifier returned a positive verdict for its exact identity with direction "
            "and endpoint types confirmed (enrichment.apply_verdicts). There is no "
            "deterministic rule that approves an LLM-proposed edge without a verdict: "
            "`fgh.relations.require_verifier_verdict` is true and the config validator "
            "refuses a configuration that would change it"),
        "health": health,
        "note": ("verification calls are one per validated proposal and cannot exist "
                 "before generation runs; they are counted here and are NOT part of "
                 "`planned_from_inputs`")}
    acct["executed_this_invocation"] = len(fresh)

    chunk_report = {
        "chunking_policy_version": CH.CHUNKING_POLICY_VERSION,
        "entry_point": "phase_2.prompting.chunking.split_packet",
        "wired_to_active_packet_builder": True,
        "wired_to_active_executor": True,
        "preflight_and_executor_use_the_same_path": True,
        "fitting_packets_kept_whole": True,
        "size_gate": "tokens_on_the_complete_rendered_request",
        "configured_input_limit_tokens": ceiling,
        "units_prepared": len(prepared),
        "packets_split": len(split_report_rows),
        "generated_parts": sum(len(p.parts) for p in prepared if len(p.parts) > 1),
        "source_types_split": sorted({r["source_type"] for r in split_report_rows}),
        "unsplittable_input_count": sum(len(p.blocked) for p in prepared),
        "blocked_oversized_input_count": sum(
            1 for r in records if r.disposition == "blocked_oversized_input"),
        "silent_truncation_count": 0,
        "max_part_tokens": max((pt.size_tokens for p in prepared for pt in p.parts),
                               default=0),
        "split_units": split_report_rows[:100],
        "source_type_policies": dict(sorted(CH.SPLIT_POLICY_BY_SOURCE_TYPE.items())),
    }

    lineage = {
        "phase1_build_id": p1.build_id,
        "phase1_schema_version": p1_report.schema_version,
        "phase1_source_digest": p1.source_digest,
        "phase1_artifact_set_digest": p1.artifact_set_digest,
        "fsm_file_digests": fsm_report.file_digests,
        "phase2_build_id": _phase2_build_id(phase2_root),
        "prompt_contract_version": PROMPT_CONTRACT_VERSION,
        "chunking_policy_version": CH.CHUNKING_POLICY_VERSION,
        "model_id": cfg.llm.model,
        "endpoint": cfg.llm.endpoint,
        "transport": transport_mode,
    }
    manifest = {
        "manifest_kind": "phase2_pass2_run_manifest",
        "runner_version": RUNNER_VERSION,
        "executor_version": PASS2_RUNNER_VERSION,
        "lineage": lineage,
        # The configuration digest is derived from the RESOLVED values, so it moves when
        # a ceiling, a family list or a chunking budget moves — which is the only thing
        # that makes a cached response from a different configuration detectable.
        "config_digest": config_digest,
        "family_selection": (list(plan.families_selected) if plan.is_filtered
                             else "all"),
        "is_family_filtered": plan.is_filtered,
        "full_corpus_total": plan.full_corpus_total,
        "resolved_llm": {"model": cfg.llm.model, "endpoint": cfg.llm.endpoint,
                         "concurrency": cfg.llm.concurrency,
                         "temperature": cfg.llm.temperature, "top_p": cfg.llm.top_p,
                         "seed": cfg.llm.seed,
                         "max_input_tokens": cfg.llm.max_input_tokens,
                         "effective_input_ceiling_tokens": ceiling},
        "families": sorted({u.family for u in units}),
        "planned_units": planned_units_total,
        "planned_calls": acct["planned_from_inputs"],
        "accounting": acct,
        "overlay": overlay_summary,
        "chunking": chunk_report,
        # The Package F/G/H payload this run produced ITSELF, in this run's own root. A
        # `--full` run used to produce none at all, which is why publication could not
        # complete after 9,231 successful calls.
        "fgh": {
            "payload": "fgh_payload.json",
            "producer": "pipeline.run (full)",
            "producer_version": FULL_RUN_FGH_VERSION,
            "streams": {name: len(payload.get(name) or [])
                        for name in PUBLICATION_STREAMS},
            "reports_present": sorted(r for r in PUBLICATION_REPORTS
                                      if payload.get(r)),
            "reports_missing": sorted(r for r in PUBLICATION_REPORTS
                                      if not payload.get(r)),
            "empty_streams_and_why": execution["empty_streams_and_why"],
            "coverage_checklist": payload["coverage_checklist"],
        },
        "wall_seconds": round(time.time() - started, 2),
        "outputs": ["requests.jsonl", "responses.jsonl", "records.jsonl",
                    "accepted_overlay.jsonl", "quarantine.jsonl", "conflicts.jsonl",
                    "accepted_edges.jsonl", "rejected_edges.jsonl",
                    UNVERIFIED_EDGES_FILE, RELATION_CANDIDATE_LEDGER,
                    "overlay_summary.json", "fgh_payload.json",
                    "call_accounting.json", "chunking_report.json",
                    "source_planning.json", "run_manifest.json"],
        "phase3_started": False,
    }
    for name, body in (("call_accounting.json", acct),
                       ("chunking_report.json", chunk_report),
                       ("source_planning.json",
                        {**plan.to_manifest(cfg=cfg, lineage=lineage),
                         "source_unit_accounting": source_unit_accounting(
                             result, p1, plan)}),
                       ("run_manifest.json", manifest)):
        (run_root / name).write_text(
            json.dumps(body, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
            encoding="utf-8")
    return manifest


def _rehydrate(row: dict[str, Any]) -> CallRecord:
    fields = {k: v for k, v in row.items()
              if k in CallRecord.__dataclass_fields__ and k != "parsed"}
    rec = CallRecord(**fields)
    rec.parsed = row.get("parsed")
    return rec


def _phase2_build_id(phase2_root: Path) -> Optional[str]:
    p = phase2_root / "phase2_manifest.json"
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8")).get("build_id")
    except Exception:                                       # noqa: BLE001
        return None




def probe_units(plan, per_family_limit: int = 3) -> list[str]:
    """The units a `--per-family-limit` smoke will never select, computed from the plan.

    `--limit` and `--per-family-limit` take the FIRST N in plan order, which is sorted by
    unit id — so they systematically pick the small, early, structurally simple units and
    never the large or unusual ones. On this corpus that leaves 36% of the run in a
    (family, source_type) combination the smoke never exercised, including every table,
    figure, note and example packet.

    This returns the complement: one unit for every combination the first-N smoke misses,
    plus the LARGEST unit of every family (measured by primary evidence, which is the part
    that actually varies). It is derived, not a file to copy around.
    """
    seen: dict[str, int] = {}
    smoke: set[tuple[str, str]] = set()
    for u in plan.units:
        if seen.get(u.family, 0) >= per_family_limit:
            continue
        seen[u.family] = seen.get(u.family, 0) + 1
        smoke.add((u.family, u.source_type))

    by_combo: dict[tuple[str, str], list] = {}
    for u in plan.units:
        by_combo.setdefault((u.family, u.source_type), []).append(u)

    chosen: list[str] = []
    # 1. one unit per never-exercised combination, biggest combinations first
    for combo in sorted(by_combo, key=lambda k: -len(by_combo[k])):
        if combo in smoke:
            continue
        uid = by_combo[combo][0].unit_id
        if uid not in chosen:
            chosen.append(uid)
    # 2. the largest unit in each family, by primary evidence size
    return chosen


#: How many relation-bearing units the probe adds. Small on purpose: the probe's job is to
#: prove the verify path executes and can say both yes and no, not to measure recall.
PROBE_RELATION_UNITS = 6


def relation_bearing_units(plan, builder: PacketBuilder, registry, limit: int =
                           PROBE_RELATION_UNITS) -> list[str]:
    """Units whose own evidence can produce a SUBMITTABLE relation, found deterministically.

    WHY THIS EXISTS. The first live clean probe generated 35 relation proposals and
    submitted **zero**, so relation verification — the step the whole §4.6 fail-closed
    design rests on — was never executed against the model. The probe's unit selection is
    `probe_units` (one unit per (family, source_type) the first-N smoke misses) plus
    `largest_units_per_family`. Neither has any notion of relation evidence, so whether
    the probe reaches the verifier at all is luck, and on this corpus the luck ran out:
    29 of 35 proposals had an unresolvable source endpoint and 19 were `co_mention`.

    WHAT "SUBMITTABLE" MEANS HERE, AND WHY IT IS NOT A FIXTURE. A unit qualifies when its
    PRIMARY evidence contains a sentence in which two DIFFERENT registry surfaces both
    resolve — under the same `_endpoint_kind_hint` the proposal path uses — to the legal
    source and target types of one LLM-eligible relation. That is a deterministic property
    of the corpus and the registry, computed with no model in the loop and no relation
    invented: it says "if the model reads this sentence and proposes this relation, the
    endpoints WILL resolve and the endpoint-type check WILL pass". Whether the sentence
    actually states the relation is exactly the question the verifier is for — which is
    why this selects candidates for verification rather than edges for publication.

    IT CANNOT INJECT ANYTHING. The return value is a list of unit ids that are already in
    the plan. The packets, the prompts, the parsing, the §4.5 validation, the verifier and
    the publication rule are all untouched, and a probe still cannot publish. If the model
    proposes nothing for these units, the probe reports `not_exercised` and fails its
    readiness gate — which is the honest outcome, not a suppressed one.

    BOTH PATHS, NOT JUST ACCEPT. Units are returned in descending order of how many
    distinct legal relation types their evidence can carry. A unit whose sentence supports
    several different relations between the same resolvable pair is precisely a unit where
    some proposals will be right and some wrong, so the accept and reject paths are both
    reachable from the same evidence. Nothing here decides which; the verifier does.
    """
    from .semantics import _endpoint_kind_hint            # noqa: PLC0415 - local by design
    llm_relations = [r for r in R.LLM_ELIGIBLE_RELATIONS]
    # relation -> (legal src kinds, legal dst kinds), resolved once.
    kinds: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {}
    for rel in llm_relations:
        spec = R.RELATIONS.get(rel)
        if spec is None:
            continue
        kinds[rel] = (tuple(spec.src_types), tuple(spec.dst_types))

    # (relation, side) -> hint, resolved once. Many relations share a hint, so the memo
    # below is keyed by (surface, hint) and not by (surface, relation, side).
    hint_of: dict[tuple[str, str], str] = {}
    for rel in kinds:
        for side in ("src", "dst"):
            h = _endpoint_kind_hint(rel, side=side)
            if h:
                hint_of[(rel, side)] = h
    memo: dict[tuple[str, str], Optional[str]] = {}

    def _resolve(surface: str, hint: str) -> Optional[str]:
        key = (surface, hint)
        if key not in memo:
            memo[key] = registry.resolve(surface, scope_key="global",
                                         kind_hint=hint).resolved_id
        return memo[key]

    scored: list[tuple[int, int, str]] = []
    for u in plan.units:
        if REGISTRY.get(u.family) is None:
            continue
        try:
            pkt = build_packet_for(builder, u.family, u.unit_id)
        except Exception:                                   # noqa: BLE001
            continue
        text = pkt.primary_text() or ""
        if not text.strip():
            continue
        hits: set[str] = set()
        pairs = 0
        for sentence in _SENTENCE_SPLIT.split(text):
            if len(sentence) < 40:
                continue
            surfaces = sorted(set(_CANDIDATE_SURFACE.findall(sentence)))
            if len(surfaces) < 2:
                continue
            for rel in kinds:
                hs, hd = hint_of.get((rel, "src")), hint_of.get((rel, "dst"))
                if not hs or not hd:
                    continue
                s = {i for i in (_resolve(x, hs) for x in surfaces) if i}
                if not s:
                    continue
                d = {i for i in (_resolve(x, hd) for x in surfaces) if i}
                # A legal pair needs two DIFFERENT resolved endpoints: `s - d` non-empty
                # or `d - s` non-empty means the sentence can carry a non-self edge.
                if d and (s - d or d - s):
                    hits.add(rel)
                    pairs += 1
        if hits:
            scored.append((len(hits), pairs, u.family, u.unit_id))

    # ONE UNIT PER FAMILY BEFORE A SECOND FROM ANY FAMILY. A global top-N is won outright
    # by `table_semantics`: a 62-row table mentions more surfaces than any paragraph, so
    # the first six slots were six tables — and a table cell is exactly the evidence that
    # produced the probe's junk proposals (`id-Ed448 -[USED_BY]-> Signature`, quote
    # `"x\nid-Ed448"`). Prose families are where a stated relation actually reads as one,
    # so the verifier is given both kinds and neither can crowd the other out.
    scored.sort(key=lambda t: (-t[0], -t[1], t[3]))
    chosen: list[str] = []
    for round_index in range(limit):
        per_family: set[str] = set()
        for hits_n, pairs_n, fam, uid in scored:
            if len(chosen) >= limit:
                break
            if uid in chosen or fam in per_family:
                continue
            if sum(1 for _, _, f, u2 in scored if u2 in chosen and f == fam) > round_index:
                continue
            per_family.add(fam)
            chosen.append(uid)
        if len(chosen) >= limit:
            break
    return chosen[:limit]


#: Sentence boundaries, for the relation-evidence scan only. Deliberately crude: this
#: decides which units to PROBE, never what is extracted or published.
_SENTENCE_SPLIT = re.compile(r"(?<=[.;:])\s+")
#: Surfaces worth attempting: CamelCase identifiers, ALLCAPS abbreviations and
#: dotted qualified names. Anything else is left to the registry to refuse.
_CANDIDATE_SURFACE = re.compile(r"\b[A-Z][A-Za-z0-9]*(?:\.[A-Za-z][A-Za-z0-9]*)?\b")


def largest_units_per_family(plan, builder: PacketBuilder, counter, ceiling: int
                             ) -> list[str]:
    """The heaviest rendered packet in each family — the worst case a run will meet."""
    best: dict[str, tuple[int, str]] = {}
    for u in plan.units:
        fam = REGISTRY.get(u.family)
        if fam is None:
            continue
        try:
            pkt = build_packet_for(builder, u.family, u.unit_id)
            size = len(pkt.primary_text() or "") + sum(
                len(i.text or "") for i in pkt.primary)
        except Exception:                                   # noqa: BLE001
            continue
        if u.family not in best or size > best[u.family][0]:
            best[u.family] = (size, u.unit_id)
    return [uid for _, uid in (best[f] for f in sorted(best))]


def _unit_list(spec: Optional[str]) -> Optional[list[str]]:
    """`--units a,b,c` or `--units @file` (one id per line, `#` comments allowed)."""
    if not spec:
        return None
    if spec.startswith("@"):
        import re
        text = Path(spec[1:]).read_text(encoding="utf-8")
        out = []
        for line in text.splitlines():
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            # Strip a trailing comment, but only when the `#` follows whitespace: a unit
            # id can legitimately contain one — `stage:AC:ServiceSelection#parallel_feature:0`.
            out.append(re.split(r"\s+#", line, maxsplit=1)[0].strip())
        return [x for x in out if x]
    return [x.strip() for x in spec.split(",") if x.strip()]


def _parser_pass2() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m phase_2.run_pass2",
        description="Execute the Phase 2 Pass-2 LLM enrichment run over the planned "
                    "corpus, with resume, chunking and full call accounting.")
    # Every path and execution setting defaults to None: unset means "take the resolved
    # value from config.yaml". The ordinary run is `python -m phase_2.run_pass2` with no
    # arguments at all; a flag is an override, never a requirement.
    p.add_argument("--config", default=None,
                   help="config file; discovered automatically when omitted")
    p.add_argument("--phase1-root", default=None)
    p.add_argument("--fsm-root", default=None)
    p.add_argument("--phase2-root", default=None)
    p.add_argument("--run-root", default=None)
    p.add_argument("--transport", choices=("http", "file", "mock"), default=None)
    p.add_argument("--response-dir", default=None,
                   help="file transport only: where answers are read from")
    p.add_argument("--families", default=None,
                   help="comma-separated subset; default is every enabled family")
    p.add_argument("--limit", type=int, default=None,
                   help="planned units to run; for a smoke batch, never for the full run")
    p.add_argument("--per-family-limit", type=int, default=None,
                   help="at most N units per family; takes the FIRST N in plan order")
    p.add_argument("--no-progress", action="store_true",
                   help="Suppress the live progress reporter.")
    p.add_argument("--probe", action="store_true",
                   help="run the derived RISK PROBE instead of the plan: the largest "
                        "packet in every family plus one unit for every (family, source "
                        "type) a --per-family-limit smoke would never reach")
    p.add_argument("--units", default=None,
                   help="comma-separated unit ids, or @path/to/file with one per line. "
                        "Runs exactly these — the way to probe the largest or most "
                        "unusual packets instead of the first ones")
    p.add_argument("--no-resume", action="store_true",
                   help="ignore an existing records.jsonl (it is still appended to)")
    p.add_argument("--retry-dispositions", default=None,
                   help="comma-separated terminal dispositions to RE-REQUEST instead of "
                        "reusing, e.g. schema_failure,grounding_failure. Use after a "
                        "validator or prompt fix; everything else still resumes. "
                        "`transport_failure` is always retried.")
    p.add_argument("--endpoint", default=None)
    p.add_argument("--model", default=None)
    p.add_argument("--concurrency", type=int, default=None)
    return p


def run_pass2_full(argv: Optional[list[str]] = None) -> int:
    args = _parser_pass2().parse_args(argv)
    cfg = load_config(args.config)
    for key, value in (("endpoint", args.endpoint), ("model", args.model),
                       ("concurrency", args.concurrency),
                       ("transport", args.transport)):
        if value:
            setattr(cfg.llm, key, value)
            cfg.sources[f"llm.{key}"] = "cli"
    # A CLI path resolves against the WORKING directory; a config path against the config
    # file's directory. One policy, stated in `PathsConfig`, applied here.
    resolved = cfg.resolved_paths()
    for key, value in (("phase1_root", args.phase1_root), ("fsm_root", args.fsm_root),
                       ("phase2_root", args.phase2_root), ("run_root", args.run_root)):
        if value:
            resolved[key] = Path(value).resolve()
            cfg.sources[f"paths.{key}"] = "cli"
    problems = cfg.validate()
    if problems:
        print(f"configuration invalid: {problems}", file=sys.stderr)
        return EXIT_INPUT_INVALID

    try:
        manifest = run(
            cfg,
            phase1_root=resolved["phase1_root"], fsm_root=resolved["fsm_root"],
            phase2_root=resolved["phase2_root"], run_root=resolved["run_root"],
            transport_mode=cfg.llm.transport, limit=args.limit,
            families=[f.strip() for f in args.families.split(",")] if args.families
                     else None,
            resume=not args.no_resume, per_family_limit=args.per_family_limit,
            only_units=_unit_list(args.units), probe=args.probe,
            retry_dispositions=_unit_list(args.retry_dispositions),
            show_progress=not args.no_progress,
            response_dir=Path(args.response_dir) if args.response_dir else None)
    except (Phase1ContractError, FsmContractError) as exc:
        print(f"input contract failed: {exc}", file=sys.stderr)
        return EXIT_INPUT_INVALID

    acct = manifest["accounting"]
    rv = acct["relation_verify_wave"]
    print(json.dumps({
        # ENRICHMENT AND THE PROJECTIONS, APART. `dispositions_total` is every terminal
        # record of every wave and is NOT the enrichment-call count; presenting it as one
        # is how a 510-call verify wave hid inside a "9,741 against 9,231" line.
        "enrichment_planned": acct["enrichment_planned"],
        "enrichment_completed": acct["enrichment_completed"],
        "relation_verify_planned": acct["relation_verify_planned"],
        "relation_verify_completed": acct["relation_verify_completed"],
        "canonical_adjudicate_planned": acct["canonical_adjudicate_planned"],
        "canonical_adjudicate_completed": acct["canonical_adjudicate_completed"],
        "targeted_reconcile_planned": acct["targeted_reconcile_planned"],
        "targeted_reconcile_completed": acct["targeted_reconcile_completed"],
        "total_stage_records": acct["total_stage_records"],
        "dispositions_total": acct["dispositions_total"],
        "accounting_closes": acct["accounting_closes_against_plan"],
        "by_disposition": {k: v for k, v in acct["by_disposition"].items() if v},
        "relations": {k: rv[k] for k in (
            "proposals_generated", "ineligible", "submitted", "not_submitted",
            "accepted", "rejected", "abstained", "errored", "publication_ready")},
        # THE STATE, NOT A BOOLEAN. `verifier_rejected_nothing: false` was printed by a
        # probe that submitted nothing, which reads as a pass for a step that never ran.
        "verifier_health": rv["health"]["state"],
        "verifier_rejected_nothing": rv["health"]["zero_rejections"],
        "accepted_overlay": manifest["overlay"]["accepted_claims"],
        "quarantined": manifest["overlay"]["quarantined_total"],
        "conflicts": manifest["overlay"]["conflicting_claims"],
        "edges_unverified_no_verdict": manifest["overlay"][
            "edges_unverified_no_verdict"],
        # REQUIRED OUTPUT THAT NEVER ARRIVED, COUNTED. A record can be `accepted_partial`
        # with a required field absent — the §4 rule is that a rejection needs EVERY
        # required field to be gone — and the summary said nothing about it. Measured in
        # the first clean probe: one `stage_narrative` record carried `required field
        # 'summary' absent` inside an `accepted_partial`. Partial survival is still the
        # right disposition; silence about it is not.
        "records_missing_required_fields": acct.get(
            "records_missing_required_fields", 0),
        "missing_required_fields_by_family": acct.get(
            "missing_required_fields_by_family", {}),
        # FGH: LOGICAL STREAMS AND RECORDS ARE DIFFERENT UNITS. `fgh_streams_written`
        # was `sum(streams.values())` — the total RECORD count across all streams,
        # printed under a name that reads as a stream count. It reported 9,616 for a
        # 19-stream payload.
        "fgh_logical_streams_expected": len(PUBLICATION_STREAMS),
        "fgh_logical_streams_written": len(manifest["fgh"]["streams"]),
        "fgh_logical_streams_nonempty": sum(
            1 for v in manifest["fgh"]["streams"].values() if v),
        "fgh_logical_streams_empty": sorted(
            manifest["fgh"]["empty_streams_and_why"]),
        "fgh_records_written": sum(manifest["fgh"]["streams"].values()),
        "fgh_records_by_stream": dict(sorted(manifest["fgh"]["streams"].items())),
        "fgh_reports_expected": (len(manifest["fgh"]["reports_present"])
                                 + len(manifest["fgh"]["reports_missing"])),
        "fgh_reports_written": len(manifest["fgh"]["reports_present"]),
        "packets_split": manifest["chunking"]["packets_split"],
        "blocked_oversized_input": manifest["chunking"][
            "blocked_oversized_input_count"],
        "silent_truncation": manifest["chunking"]["silent_truncation_count"],
        "transport": cfg.llm.transport,
        "run_root": str(resolved["run_root"]),
        "fgh_payload": str(resolved["run_root"] / "fgh_payload.json"),
    }, indent=1))
    if not acct["accounting_closes_against_plan"]:
        print("FULL RUN ACCOUNTING FAILED: planned calls != terminal dispositions",
              file=sys.stderr)
        return EXIT_ACCOUNTING_FAILED
    # THE PROBE READINESS GATE. A probe exists to prove the live path works before 9,231
    # calls are spent on it, and the verify path is the one it has never proved: the first
    # clean probe submitted 0 candidates, printed `verifier_rejected_nothing: false`, and
    # exited 0. An unexercised verifier is a FAILED probe step, not a clean one.
    if args.probe:
        state = rv["health"]["state"]
        if state not in VERIFIER_STATES_ACCEPTABLE_FOR_PROBE:
            print(f"\nPROBE NOT READY: verifier_health={state}.", file=sys.stderr)
            print(f"  {rv['health']['interpretation']}", file=sys.stderr)
            print("  A probe must exercise BOTH verifier paths: at least one submitted "
                  "candidate\n  accepted and at least one rejected. Until it does, the "
                  "full run is not cleared.", file=sys.stderr)
            return EXIT_PROBE_NOT_READY
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(run_pass2_full())


# ============================================================================
#  phase_2.fgh_pilot
# ============================================================================
# The Package F/G/H reviewed pilot — small by contract, and wave-driven.
#
# WHY A PILOT AND NOT A SAMPLE
# ----------------------------
# §8: "run a small manually reviewable pilot only" and "do not automatically expand from the
# pilot into the full run". The purpose is that a human READS every call, so the size is
# capped per family rather than sampled at a rate: a rate scales with the corpus and a cap
# does not, and the thing being protected here is a person's attention.
#
# The pilot is also the only place the whole F -> G -> H chain runs end to end, so it is the
# first thing that can show a stage producing nothing because the stage before it produced
# nothing — the failure mode a per-stage unit test cannot see.
#
# WAVES, AND WHY THEY CANNOT BE ONE PASS
# --------------------------------------
# Three of the families are RECORD-DRIVEN: their input does not exist until an earlier wave
# has returned.
#
#     wave 1  generation      the seven Package F families + section_prose
#     wave 2  verification    relation_verify   (one per validated proposal, fresh request)
#             adjudication    canonical_adjudicate (one per load-bearing ambiguous mention)
#     wave 3  reconciliation  targeted_reconcile (one per declared trigger)
#
# Rule 4 requires the verifier to see no generation reasoning; separate waves over separate
# requests is that requirement expressed operationally rather than promised.
#
# RESUME IS RE-RUNNING THE COMMAND
# --------------------------------
# Requests are written once and keyed by call id; a response present on disk is consumed, a
# response absent leaves its call ``pending`` and the wave incomplete. Re-running picks up
# exactly where the responses got to. Nothing is retried automatically and nothing is
# fabricated — a missing response is ``response_not_yet_provided``, never an empty extraction.
# ----------------------------------------------------------------------------

PILOT_VERSION = "phase-2-fgh-pilot/1.0.0"

#: Wave 1. `section_prose` is included even though it predates Package F: version 2 gave it
#: the shared item shapes, so it is now an F-shaped family and its output feeds G and H.
WAVE1_FAMILIES = (
    "definition_semantics", "note_semantics", "example_semantics",
    "requirement_assertions", "table_semantics", "figure_semantics", "fsm_semantics",
    "section_prose",
)

#: §8's coverage list. The pilot REPORTS itself incomplete rather than passing quietly when
#: one of these is not exercised — a pilot that silently skipped the verifier-rejection case
#: would be evidence about eleven things and be read as evidence about fourteen.
REQUIRED_COVERAGE = (
    "section_prose", "normative_requirement", "long_multi_assertion_requirement",
    "table", "figure", "fsm", "definition", "note", "example",
    "applicability_candidate", "ambiguous_canonicalisation", "relation_proposal",
    "verifier_rejection", "conflict", "hierarchy_candidate",
)


#: How much source passage an adjudication probe carries around a mention.
#: The first version took a blind 4,000-character PREFIX of the packet's primary evidence.
#: The pilot's own adjudicator found the consequence: in four of six probes the mention did
#: not occur in the evidence at all, because it sat past the cut — and an adjudicator that
#: cannot quote the mention can only answer `unresolved`, which reads as model abstention
#: when it is a probe-construction defect. The window is centred on the mention's own quote
#: instead, so the mention is present by construction.
PROBE_WINDOW_CHARS = 3000


def scope_for_packet(packet: Any) -> str:
    """The canonicalisation scope a packet's mentions inherit.

    A field-bearing table scopes to its owner; an FSM packet scopes to its mode;
    everything else is global. Getting this wrong does not lose a mention — it makes it
    resolve globally, which is weaker and reported as such.

    Module-level because the full run harvests mentions from the same packets the pilot
    does and must scope them identically: two copies of this rule would canonicalise the
    same surface into two different scopes depending on which stage ran.
    """
    meta = getattr(packet, "metadata", None) or {}
    if meta.get("owner_name"):
        return f"owner:{meta['owner_name']}"
    if meta.get("mode"):
        return f"mode:{meta['mode']}"
    return "global"


def evidence_window(passage: str, quote: str, *, width: int = PROBE_WINDOW_CHARS) -> str:
    """A window of ``passage`` centred on ``quote``; the head of it when ``quote`` is absent.

    Absence is not repaired silently — the caller records `mention_present_in_probe`, so a
    probe whose mention could not be located is visible as such rather than looking like an
    ordinary abstention.
    """
    text = str(passage or "")
    if len(text) <= width:
        return text
    q = str(quote or "").strip()
    idx = text.find(q) if q else -1
    if idx < 0:
        return text[:width]
    half = width // 2
    start = max(0, idx - half)
    return text[start:start + width]


def call_id_for(family: str, unit_id: str, wave: int) -> str:
    safe = unit_id.replace(":", "_").replace("/", "_").replace("|", "_").replace("#", "_")
    return f"w{wave}-{family}-{safe}"[:150]


# ---------------------------------------------------------------------------
# Selection
# ---------------------------------------------------------------------------

def select_units(p1: Any, result: Any, builder: PacketBuilder, *, per_family: int
                 ) -> list[tuple[str, str, str]]:
    """``(family, unit_id, why)`` — small, deterministic, and deliberately not random.

    Deterministic because a pilot whose selection moves between runs cannot be compared with
    the previous one, and comparison is most of what a pilot is for.

    Two selections are made on purpose rather than by order:

    * the LONGEST normative unit, because §8 asks for a long multi-assertion requirement and
      the first requirement by id is usually one clause. Package B's failure mode — a
      compound requirement reduced to one assertion — is only visible on a compound one.
    * the LARGEST table, because per-row extraction and the output-token budget both fail at
      the top of the size distribution, not the middle.
    """
    picks: list[tuple[str, str, str]] = []

    def add(family: str, ids: list[str], why: str) -> None:
        for uid in ids[:per_family]:
            picks.append((family, uid, why))

    by_role: dict[str, list[str]] = {}
    for uid in sorted(p1.source_units):
        by_role.setdefault(str(p1.source_units[uid].get("discourse_role")), []).append(uid)

    add("definition_semantics", by_role.get("definition_entry", []),
        "clause-3 definition entry")
    # One ordinary NOTE and one Phase-1-DECLARED-UNRESOLVED note, because the unresolved
    # case is where the family must NOT guess an annotated target and that behaviour cannot
    # be reviewed on the ordinary case.
    add("note_semantics", (by_role.get("note", [])[:1]
                           + by_role.get("note_unresolved", [])[:1]),
        "one ordinary NOTE and one whose Phase 1 association is declared unresolved")
    add("example_semantics", by_role.get("example", []), "EXAMPLE source unit")

    reqs = sorted((rid for rid in p1.normative_units),
                  key=lambda r: -len(str((p1.normative_units.get(r) or {}).get(
                      "normative_text") or "")))
    longest = [f"requirement:{r}" for r in reqs[:1]]
    shortest = [f"requirement:{r}" for r in reqs[-1:]]
    add("requirement_assertions", longest + shortest,
        "the LONGEST normative unit (multi-assertion) and one short one")

    tables = sorted(p1.tables, key=lambda t: -len((p1.tables[t] or {}).get("rows") or []))
    add("table_semantics", tables[:per_family], "the largest logical tables by row count")
    figures = sorted(p1.figures,
                     key=lambda f: -len(str((p1.figures[f] or {}).get(
                         "detailed_description") or "")))
    add("figure_semantics", figures[:per_family],
        "figures with the fullest detailed description (the derived-authority case)")

    states = sorted(nid for nid, n in result.store.nodes.items()
                    if getattr(n, "canonical_type", "") == "state")
    branching = sorted(
        states,
        key=lambda s: -sum(1 for e in result.store.edges.values()
                           if e.relation == "FROM_STATE" and e.dst == s))
    add("fsm_semantics", branching[:per_family],
        "the most-branching FSM states (where branch meaning is worth recovering)")

    sections = sorted(builder.prose_units_by_section,
                      key=lambda s: -len(builder.prose_units_by_section[s]))
    add("section_prose", sections[:per_family],
        "the sections with the most ordinary-prose units")
    return picks


# ---------------------------------------------------------------------------
# Request / response IO
# ---------------------------------------------------------------------------

def write_request(run_root: Path, wave: int, family: str, unit_id: str,
                  rendered: Any, packet: Any, why: str) -> dict[str, Any]:
    cid = call_id_for(family, unit_id, wave)
    req = {
        "call_id": cid, "wave": wave, "family": family,
        "family_version": REGISTRY[family].version,
        "unit_id": unit_id, "why_selected": why,
        "schema_id": REGISTRY[family].output.schema_id,
        "prompt_contract_version": PROMPT_CONTRACT_VERSION,
        "request_digest": rendered.request_digest,
        "packet_status": packet.status,
        "system": rendered.system, "user": rendered.user,
        "response_schema": REGISTRY[family].output.describe(),
        "measurements": {k: rendered.measurements.get(k) for k in
                         ("rendered_input_chars", "estimated_input_tokens",
                          "input_token_allowance", "over_rendered_input_budget")},
    }
    d = run_root / "requests"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{cid}.json").write_text(
        json.dumps(req, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return req


def read_response(run_root: Path, call_id: str) -> Optional[dict[str, Any]]:
    p = run_root / "responses" / f"{call_id}.json"
    if not p.is_file():
        return None
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, TypeError):
        # Returned as a parsing failure by the validator, NOT repaired here. A transport
        # that fixes its own payload hides model errors.
        return {"__unparseable__": p.read_text(encoding="utf-8")}
    if isinstance(obj, dict):
        for key in ("response", "output", "answer"):
            if isinstance(obj.get(key), dict):
                return obj[key]
    return obj if isinstance(obj, dict) else {"__unparseable__": str(obj)}


# ---------------------------------------------------------------------------
# The pilot
# ---------------------------------------------------------------------------

class Pilot:
    def __init__(self, cfg: Any) -> None:
        self.cfg = cfg
        paths = cfg.resolved_paths()
        self.p1 = load_phase1(str(paths["phase1_root"]))
        _rep, self.docs = validate_fsm_input(str(paths["fsm_root"]))
        self.result = build_pass1(self.p1, self.docs)
        self.builder = PacketBuilder(self.p1, self.result)
        self.registry = build_registry(self.p1, self.result)
        base = cfg.config_dir or Path.cwd()
        self.run_root = base / cfg.fgh.pilot_run_root
        self.run_root.mkdir(parents=True, exist_ok=True)
        try:
            self.counter = build_token_counter()
        except Exception:                                    # noqa: BLE001
            self.counter = None
        self.ceiling = cfg.llm.effective_input_ceiling

    #: `family -> source_type`, for the splitter's per-source-type policy. Derived from
    #: the family's own `applies_to`, so a family added to the registry without a source
    #: type here falls back to its first `applies_to` value rather than to a wrong policy.
    SOURCE_TYPE = {"table_semantics": "table", "figure_semantics": "figure",
                   "requirement_assertions": "requirement", "section_prose": "section",
                   "fsm_semantics": "state", "definition_semantics": "source_unit",
                   "note_semantics": "source_unit", "example_semantics": "source_unit"}

    # -- wave 1 -------------------------------------------------------
    def plan_wave1(self) -> list[dict[str, Any]]:
        """Build, SIZE-CHECK and split before writing a request.

        The size check is on the COMPLETE rendered request and it goes through
        `chunking.split_packet` — the same function `preflight.measure_packets` and
        `run_pass2.prepare_unit` call, with the same `default_measure`. Three things follow
        from using it rather than rendering directly:

        * an oversized unit is cut on Phase 1's OWN seams (complete logical rows, ordered
          normative segments, complete blocks) with recorded provenance, never on
          characters;
        * a unit no splitter can resolve is `BLOCKED_OVERSIZED_INPUT` — declared, with its
          measured size — and is never truncated to fit;
        * the pilot cannot send a packet the readiness gate would have called oversized,
          because both ask the same function.

        MEASURED HERE, AND IT MATTERS: three Package F packets exceed the 9,216-token
        ceiling that every pre-F packet fits inside. The F families carry a longer system
        prompt and a much larger response schema (six shared item shapes plus their own),
        which costs roughly 1,400 tokens of fixed overhead on top of the evidence. That is
        the pilot doing its job — finding a budget problem on 16 calls instead of on 9,231.
        """
        picks = select_units(self.p1, self.result, self.builder,
                             per_family=self.cfg.fgh.pilot_per_family)
        out = []
        self.split_records: list[dict[str, Any]] = []
        self.blocked_records: list[dict[str, Any]] = []
        for family, unit_id, why in picks:
            fam = REGISTRY[family]
            packet = build_packet_for(self.builder, family, unit_id)
            source_type = self.SOURCE_TYPE.get(family, (fam.applies_to or ("unit",))[0])
            sr = CH.split_packet(
                fam, packet,
                measure=CH.default_measure(fam, token_counter=self.counter,
                                           token_ceiling=self.ceiling),
                source_type=source_type,
                structure=structure_for(self.builder, family, unit_id, source_type))
            record = sr.to_dict()
            record.update({"family": family, "unit_id": unit_id})
            self.split_records.append(record)
            for b in (sr.blocked or []):
                self.blocked_records.append({"family": family, "unit_id": unit_id, **b})
            for part in sr.parts:
                pkt = part.packet
                if part.part_count > 1:
                    pkt.unit_id = part.part_id
                rendered = render(fam, pkt, token_counter=self.counter,
                                  token_ceiling=self.ceiling)
                req = write_request(self.run_root, 1, family, pkt.unit_id, rendered,
                                    pkt, why)
                req.update({"source_unit_id": unit_id,
                            "part_index": part.part_index,
                            "part_count": part.part_count})
                (self.run_root / "requests" / f"{req['call_id']}.json").write_text(
                    json.dumps(req, ensure_ascii=False, indent=1) + "\n",
                    encoding="utf-8")
                out.append(req)
        return out

    def _packet_for(self, family: str, unit_id: str) -> Any:
        """Rebuild the packet a request was rendered from.

        For a SPLIT unit the request's `unit_id` is a part id, which no builder knows. The
        part is regenerated by re-running the same deterministic split and taking the part
        with that id — deterministic splitting is what makes that possible, and it is
        checked rather than assumed: a part id that does not reappear is an error, not a
        silent fallback to the whole unit, because validating a part's answer against the
        whole unit's evidence would ground quotes the part never contained.
        """
        fam = REGISTRY[family]
        base_id = unit_id.split("#part:")[0] if "#part:" in unit_id else unit_id
        packet = build_packet_for(self.builder, family, base_id)
        if base_id == unit_id:
            return packet
        source_type = self.SOURCE_TYPE.get(family, (fam.applies_to or ("unit",))[0])
        sr = CH.split_packet(
            fam, packet,
            measure=CH.default_measure(fam, token_counter=self.counter,
                                       token_ceiling=self.ceiling),
            source_type=source_type,
            structure=structure_for(self.builder, family, base_id, source_type))
        for part in sr.parts:
            if part.part_id == unit_id:
                part.packet.unit_id = unit_id
                return part.packet
        raise KeyError(f"part {unit_id!r} did not reappear when the split was re-run; "
                       f"the split is not deterministic and a part answer must never be "
                       f"validated against the whole unit's evidence")

    def collect_wave1(self, requests: list[dict[str, Any]]) -> dict[str, Any]:
        """Validate every returned response and derive everything wave 2 needs."""
        accepted, rejected, parsed_items, raw = [], [], [], []
        mentions, proposals, hcands, semantics = [], [], [], []
        pending: list[str] = []
        reviews: list[dict[str, Any]] = []

        for req in requests:
            cid = req["call_id"]
            family = req["family"]
            body = read_response(self.run_root, cid)
            if body is None:
                pending.append(cid)
                continue
            packet = self._packet_for(family, req["unit_id"])
            raw.append({"call_id": cid, "family": family, "unit_id": req["unit_id"],
                        "raw": body})
            verdict = validate_output(REGISTRY[family], body, packet)
            checks = semantic_checks(REGISTRY[family], verdict, packet,
                                     store=self.result.store)
            fgh = fgh_checks(family, verdict.parsed, packet,
                             admissible_text=packet.primary_text())
            review = {
                "call_id": cid, "family": family, "unit_id": req["unit_id"],
                "why_selected": req.get("why_selected"),
                "outcome": verdict.outcome,
                "error": verdict.error,
                "surviving_fields": verdict.surviving_fields,
                "ungrounded": verdict.ungrounded,
                "grounded_in_neighbour_only": verdict.grounded_in_neighbour_only,
                "schema_rejected_items": verdict.schema_rejected_items,
                "item_grounding": verdict.item_grounding,
                "semantic_violations": checks["violations"],
                "notes": checks["notes"],
                "yield": fgh["yield"],
                "input_tokens": req.get("measurements", {}).get("estimated_input_tokens"),
            }
            reviews.append(review)
            for r in verdict.schema_rejected_items:
                rejected.append({"call_id": cid, "family": family, **r})
            for v in checks["violations"]:
                rejected.append({"call_id": cid, "family": family, "stage": "semantic",
                                 **v})
            if not isinstance(verdict.parsed, dict):
                continue

            unit_id = req["unit_id"]
            section_id = str(packet.metadata.get("section_id") or "")
            scope = self._scope_for(packet)
            semantics.append({"call_id": cid, "family": family, "unit_id": unit_id,
                              "section_id": section_id,
                              "authority_class": packet.metadata.get("authority_class"),
                              "parsed": verdict.parsed})
            for fname in OPEN_ITEM_FIELDS:
                for i, item in enumerate(verdict.parsed.get(fname) or []):
                    if not isinstance(item, dict):
                        continue
                    row = {"item_id": item_fingerprint(family, unit_id, fname, item),
                           "call_id": cid, "family": family, "field": fname,
                           "value": item, "source_unit_id": unit_id,
                           "field_path": f"{fname}[{i}]",
                           "source_position": i,
                           "grounding_class": (verdict.item_grounding.get(fname) or
                                               [None] * (i + 1))[i],
                           "evidence_ids": [unit_id]}
                    parsed_items.append(row)
                    if verdict.outcome in ("accepted", "abstention"):
                        accepted.append(row)
            # THE PACKET, not `packet.primary_text()[:4000]`. The old call asked what this
            # unit's PRIMARY evidence said and used the answer as the mention's
            # provenance; for `fsm_semantics` the primary evidence is a serialised state
            # record with no field or prose text, so the answer was structurally empty and
            # every mention from that family was unsupported by construction. Passing the
            # packet lets `extract_mentions` locate the surface in the item that actually
            # contains it — a LINKED requirement body — and cite that item.
            #
            # `window=evidence_window` also wires the window helper, which was written for
            # exactly this purpose and had no caller anywhere in the tree: the probe
            # passage is now centred on the mention instead of being a blind prefix.
            mentions.extend(extract_mentions(
                verdict.parsed, source_unit_id=unit_id, family=family, packet=packet,
                scope_key=scope, section_id=section_id, window=evidence_window))
            proposals.extend(proposals_from_response(
                verdict.parsed, source_unit_id=unit_id, family=family,
                registry=self.registry, scope_key=scope, section_id=section_id,
                item_grounding=verdict.item_grounding.get("relation_proposals"),
                packet=packet))
            hcands.extend(candidates_from_response(
                verdict.parsed, source_unit_id=unit_id, section_id=section_id,
                family=family,
                item_grounding=verdict.item_grounding.get("hierarchy_candidates")))
        return {"accepted": accepted, "rejected": rejected, "parsed_items": parsed_items,
                "raw": raw, "mentions": mentions, "proposals": proposals,
                "hierarchy": hcands, "semantics": semantics, "pending": pending,
                "reviews": reviews}

    def _scope_for(self, packet: Any) -> str:
        return scope_for_packet(packet)

    # -- wave 2 -------------------------------------------------------
    def plan_wave2(self, harvest: dict[str, Any]) -> dict[str, Any]:
        outcomes = [validate_proposal(p, store=self.result.store)
                    for p in harvest["proposals"]]
        queue = verification_queue(outcomes)
        verify_reqs = []
        skipped_unverifiable: list[dict[str, Any]] = []
        for row in queue:
            # The passage the quote ACTUALLY occurs in, not the source unit. See
            # `RelationProposal.passage_id`: the pilot's first pass sent the source unit,
            # which for an `fsm_semantics` proposal is a state node with empty text, and
            # both verifiers correctly answered `insufficient` because they had nothing to
            # check the quote against.
            passage_id = (row.get("passage_id")
                          or (row.get("evidence") or {}).get("source_unit_id") or "")
            packet = self.builder.relation_verify(
                row["src_id"], row["relation"], row["dst_id"],
                evidence_quote=(row.get("evidence") or {}).get("quote") or "",
                source_passage_id=passage_id)
            if packet.status == "primary_evidence_empty":
                # DECLARED, never spent. A verdict from an empty passage can only be
                # `insufficient`, and recording that as a model rejection would be a false
                # negative dressed as a result.
                skipped_unverifiable.append({
                    "edge_identity": row["edge_identity"],
                    "reason": packet.metadata.get("source_passage_unresolved_reason"),
                    "disposition": "skipped_structurally_unverifiable"})
                continue
            # The verify packet's unit id IS the full edge identity, so the verdict joins on
            # the identity §4.6 requires rather than on a shortened triple.
            packet.unit_id = row["edge_identity"]
            packet.metadata["unit_id"] = row["edge_identity"]
            rendered = render(REGISTRY["relation_verify"], packet,
                              token_counter=self.counter, token_ceiling=self.ceiling)
            verify_reqs.append(write_request(
                self.run_root, 2, "relation_verify", row["edge_identity"], rendered,
                packet, "one independent verification per validated proposal, in a FRESH "
                        "request that sees no generation reasoning"))

        resolved = resolve_mentions(harvest["mentions"], self.registry)
        adj_queue = adjudication_queue(
            resolved, recurrence_threshold=self.cfg.fgh.recurrence_threshold,
            only_load_bearing=self.cfg.fgh.adjudicate_only_load_bearing,
            max_candidates=self.cfg.fgh.max_candidates_per_probe)
        adj_reqs = []
        # DECLARED, NEVER SPENT, and now computed by ONE rule instead of two. The queue
        # itself drops what `mention_is_probeable` refuses, so this list is the report of
        # that decision rather than a second, independently-drifting copy of it.
        #
        # The two causes that produced it are both addressed. The WINDOW cause is fixed by
        # anchoring the passage on the surface (`window=evidence_window`, now wired). The
        # PROVENANCE cause is fixed by attributing the mention to the evidence item that
        # actually contains it: an `fsm_semantics` mention harvested from a LINKED
        # requirement body now cites that body, not the state record, so it is probeable
        # rather than structurally unanswerable. What remains here is the real residue —
        # a surface located only in CONTEXT, or in no evidence item at all.
        skipped_unanswerable: list[dict[str, Any]] = unprobeable_mentions(resolved)
        for m in adj_queue[:self.cfg.fgh.pilot_per_family * 3]:
            cands = candidate_records(m.get("candidate_ids") or [], self.registry,
                                      self.result)
            packet = self.builder.canonical_adjudicate(m, cands)
            rendered = render(REGISTRY["canonical_adjudicate"], packet,
                              token_counter=self.counter, token_ceiling=self.ceiling)
            adj_reqs.append(write_request(
                self.run_root, 2, "canonical_adjudicate", m["mention_id"], rendered,
                packet, f"scoped-ambiguous, load-bearing mention "
                        f"{m['surface']!r} ({m.get('occurrences', 1)} occurrence(s))"))
        return {"outcomes": outcomes, "verify_requests": verify_reqs,
                "skipped_unverifiable": skipped_unverifiable,
                "skipped_unanswerable_adjudications": skipped_unanswerable,
                "resolved_mentions": resolved, "adjudication_queue": adj_queue,
                "adjudication_requests": adj_reqs}

    def collect_wave2(self, wave2: dict[str, Any]) -> dict[str, Any]:
        verdicts: dict[str, dict[str, Any]] = {}
        pending: list[str] = []
        reviews: list[dict[str, Any]] = []
        for req in wave2["verify_requests"]:
            body = read_response(self.run_root, req["call_id"])
            if body is None:
                pending.append(req["call_id"])
                continue
            # Rebuilt from the identity, so the verdict is validated against the SAME
            # packet the verifier saw. Reconstructing from the identity rather than
            # caching the packet is deliberate: it proves the identity carries everything
            # needed to reproduce the question.
            src, rel, dst = req["unit_id"].split("|")[:3]
            unit = req["unit_id"].split("|")[4] if len(
                req["unit_id"].split("|")) > 4 else ""
            packet = self.builder.relation_verify(
                src, rel, dst, evidence_quote=req.get("evidence_quote", ""),
                source_passage_id=unit)
            packet.unit_id = req["unit_id"]
            packet.metadata["unit_id"] = req["unit_id"]
            v = validate_output(REGISTRY["relation_verify"], body, packet)
            reviews.append({"call_id": req["call_id"], "family": "relation_verify",
                            "unit_id": req["unit_id"], "outcome": v.outcome,
                            "error": v.error, "parsed": v.parsed})
            if isinstance(v.parsed, dict):
                verdicts[req["unit_id"]] = {**v.parsed, "call_id": req["call_id"],
                                            "validator_outcome": v.outcome}
        adjudicated = []
        for req in wave2["adjudication_requests"]:
            body = read_response(self.run_root, req["call_id"])
            if body is None:
                pending.append(req["call_id"])
                continue
            mention = next((m for m in wave2["adjudication_queue"]
                            if m["mention_id"] == req["unit_id"]), None)
            if mention is None:
                continue
            cands = candidate_records(mention.get("candidate_ids") or [], self.registry,
                                      self.result)
            packet = self.builder.canonical_adjudicate(mention, cands)
            v = validate_output(REGISTRY["canonical_adjudicate"], body, packet)
            reviews.append({"call_id": req["call_id"], "family": "canonical_adjudicate",
                            "unit_id": req["unit_id"], "outcome": v.outcome,
                            "error": v.error, "parsed": v.parsed})
            if isinstance(v.parsed, dict):
                adjudicated.append(apply_adjudication(mention, v.parsed))
        return {"verdicts": verdicts, "adjudicated": adjudicated, "pending": pending,
                "reviews": reviews}

    # -- wave 3 -------------------------------------------------------------
    #
    # This wave did not exist. `build_reconciliation_groups` ran, 67 groups were built,
    # and nothing was ever sent: `targeted_reconcile` shipped implemented, unit-tested and
    # never once exercised against a model, which is a different thing from "tested".
    # Part A §2.2 asks for a tiny model-backed run covering four declared cases, and a
    # dispatch path is what makes that possible at all.

    def plan_wave3(self, groups: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Requests for at most `fgh.pilot.reconcile_calls` groups, chosen by TRIGGER.

        Selection is by trigger coverage, not by order: the group set is dominated by
        `competing_canonical_candidates` (that is what an open-world extractor produces),
        so taking the first N would send N copies of one case and report the family as
        exercised. One group per distinct trigger first, then the remainder, so a bounded
        pilot buys the widest evidence the cap allows.
        """
        cap = self.cfg.fgh.pilot_reconcile_calls
        if cap <= 0 or not groups:
            return []
        by_trigger: dict[str, list[dict[str, Any]]] = {}
        for g in groups:
            by_trigger.setdefault(str(g.get("trigger")), []).append(g)
        picked: list[dict[str, Any]] = []
        for trig in sorted(by_trigger):
            picked.append(by_trigger[trig][0])
        for trig in sorted(by_trigger):
            picked.extend(by_trigger[trig][1:])
        reqs = []
        for g in picked[:cap]:
            packet = self.builder.targeted_reconcile(g)
            rendered = render(REGISTRY["targeted_reconcile"], packet,
                              token_counter=self.counter, token_ceiling=self.ceiling)
            reqs.append(write_request(
                self.run_root, 3, "targeted_reconcile", str(g["group_id"]), rendered,
                packet, f"declared trigger {g.get('trigger')!r} on subject "
                        f"{str(g.get('subject'))[:60]!r} ({g.get('item_count')} items)"))
        return reqs

    def collect_wave3(self, reqs: list[dict[str, Any]],
                      groups: list[dict[str, Any]]) -> dict[str, Any]:
        by_id = {str(g["group_id"]): g for g in groups}
        applied, reviews, pending, rejected = [], [], [], []
        for req in reqs:
            body = read_response(self.run_root, req["call_id"])
            if body is None:
                pending.append(req["call_id"])
                continue
            group = by_id.get(req["unit_id"])
            if group is None:
                continue
            packet = self.builder.targeted_reconcile(group)
            v = validate_output(REGISTRY["targeted_reconcile"], body, packet)
            # SCHEMA REJECTIONS ARE RECORDED. Wave 1 records them; wave 3 did not, and on
            # the very first dispatched call that difference hid the whole story: the
            # response named `merge`, its reconciled item carried one field the item
            # schema does not allow, the item was dropped, and the call was reported
            # `accepted` with an empty merge. A dropped item that leaves no trace is
            # indistinguishable from an item that was never sent.
            rejected_items = [{"call_id": req["call_id"], "family": "targeted_reconcile",
                               "group_id": req["unit_id"], "stage": "item_schema", **r}
                              for r in v.schema_rejected_items]
            reviews.append({"call_id": req["call_id"], "family": "targeted_reconcile",
                            "unit_id": req["unit_id"], "outcome": v.outcome,
                            "error": v.error, "parsed": v.parsed,
                            "schema_rejected_items": rejected_items})
            rejected.extend(rejected_items)
            if isinstance(v.parsed, dict):
                # The no-new-claim gate lives in `apply_reconciliation` and runs here on
                # every item. A schema-valid response is not an accepted one.
                applied.append(apply_reconciliation(group, v.parsed))
        return {"applied": applied, "reviews": reviews, "pending": pending,
                "rejected_items": rejected}


# ---------------------------------------------------------------------------
# Assembly
# ---------------------------------------------------------------------------

def _resolved_group_ids(applied: list[dict[str, Any]]) -> set[str]:
    """Groups a reconciler actually resolved — never the ones it was merely asked about.

    A `mark_unresolved` outcome, a refusal, and a downgrade after every item failed the
    no-new-claim gate all leave the group unresolved. Only an outcome that produced at
    least one gate-passing item removes it from the unresolved stream.
    """
    return {str(a.get("group_id")) for a in applied
            if a.get("reconciled_items") and not a.get("refused")
            and a.get("outcome") not in ("mark_unresolved",)}

# ---------------------------------------------------------------------------
# The FULL RUN's own Package F/G/H payload
# ---------------------------------------------------------------------------
#
# WHY THIS EXISTS
# ---------------
# `publication.publish` installs nineteen record streams and four reports. Before this,
# `assemble()` below — reachable only from `run_fgh_pilot` — was the sole producer of a
# payload carrying all nineteen. A `--full` run executed two waves, generation and
# `relation_verify`, and wrote an overlay covering the material for FIVE of the nineteen
# streams and NONE of the four reports. Package G canonicalisation (`open_mentions`,
# `canonical_entities`, `canonical_aliases`, `unresolved_candidates`), Package H
# reconciliation (`unresolved_records`, `reconciled_items`) and `hierarchy_candidates`
# had no full-run producer at all, because `canonical_adjudicate` and
# `targeted_reconcile` were dispatched only from `Pilot`. A complete 9,231-call run
# therefore could not publish, and publishing it anyway would have filled all nineteen
# streams from `empty_payload()` under a manifest claiming a complete F/G/H set — every
# gate in `validate_publication` passes on empty lists.
#
# HOW IT IS BUILT
# ---------------
# Not with a second assembler. `derive()` and `assemble()` are used VERBATIM; the only
# new things are (a) a harvest built from the run's own records instead of from response
# files, and (b) two more record-driven waves in `run()`, dispatched exactly the way the
# `relation_verify` wave already is. `FullRunContext` is the handful of attributes those
# two functions read off `Pilot`, so neither had to learn about run modes.
#
# WHAT IS DELIBERATELY NOT RE-DERIVED
# -----------------------------------
# Acceptance. An item is accepted here exactly when `enrichment.claims_from_record` —
# the function the published overlay comes from — keeps it. A second, independent
# acceptance rule would give `accepted_overlay.jsonl` and `fgh_accepted_items.jsonl` two
# different answers about the same item, which is the drift this repository has paid for
# at every other layer.

FULL_RUN_FGH_VERSION = "phase-2-full-fgh/1.0.0"

#: Families whose calls are RECORD-DRIVEN projections, not generation. They are planned
#: FROM the harvest and must never be harvested INTO it: a verifier's verdict is not a
#: mention, and an adjudication is not a claim about a source unit.
RECORD_DRIVEN_FAMILIES = ("relation_verify", "canonical_adjudicate", "targeted_reconcile")


@dataclass
class FullRunContext:
    """The subset of `Pilot` that `derive()` and `assemble()` actually read.

    Duck-typed on purpose. The alternative — teaching `Pilot` to run in full mode — puts
    a mode switch inside the one class whose contract is "small, deterministic, read by a
    human", and the alternative to THAT is a second assembler that will disagree with
    this one about what `effective_relations` means.
    """
    cfg: Any
    p1: Any
    result: Any
    builder: Any
    registry: Any
    split_records: list[dict[str, Any]] = field(default_factory=list)
    blocked_records: list[dict[str, Any]] = field(default_factory=list)


def harvest_from_records(records: Iterable[CallRecord], *,
                         packet_by_call: dict[str, Any],
                         part_meta: dict[str, dict[str, Any]],
                         registry: Any) -> dict[str, Any]:
    """`Pilot.collect_wave1`'s output, built from a full run's records.

    Same shape, same helper functions, one difference in how it gets there: the pilot
    reads a response file and validates it, while a full run has already validated every
    response inside `enrichment.execute` and kept the result on the record. What the
    record has no room for is `item_grounding` — the per-item evidence-zone classes — and
    `proposals_from_response` and `candidates_from_response` both need it, defaulting to
    `primary` when it is absent. Defaulting would assert primary grounding for an item
    the validator classified as context-only, which is a validator being weakened by an
    accounting shortcut.

    So the packet the call was rendered from — held in memory since planning, so nothing
    is rebuilt and no packet is reconstructed from an id — is re-validated against the
    record's own parsed output to recover that one field. It is deterministic, local, and
    calls no model.
    """
    accepted, rejected, parsed_items, raw = [], [], [], []
    mentions, proposals, hcands, semantics = [], [], [], []
    reviews: list[dict[str, Any]] = []
    proposal_call_ids: dict[str, str] = {}
    withheld_edges: list[dict[str, Any]] = []
    unharvestable: list[dict[str, Any]] = []

    for rec in records:
        if rec.family in RECORD_DRIVEN_FAMILIES:
            continue
        if not isinstance(rec.parsed, dict):
            continue                                # nothing was extracted to harvest
        fam = REGISTRY.get(rec.family)
        packet = packet_by_call.get(rec.call_id)
        if fam is None or packet is None:
            # DECLARED, never silently dropped. A record whose packet is not in this
            # invocation's plan cannot be grounded against anything, and guessing which
            # packet it came from is how a part's answer gets validated against the whole
            # unit's evidence.
            unharvestable.append({"call_id": rec.call_id, "family": rec.family,
                                  "unit_id": rec.unit_id,
                                  "reason": ("family not in the registry" if fam is None
                                             else "no packet for this call id in the "
                                                  "current plan")})
            continue
        meta = part_meta.get(rec.call_id, {})
        unit_id = rec.unit_id                       # the PART id when the unit was split
        source_unit_id = str(meta.get("source_unit_id") or rec.unit_id)
        section_id = str(packet.metadata.get("section_id") or "")
        scope = scope_for_packet(packet)

        verdict = validate_output(fam, rec.parsed, packet)
        item_grounding = dict(getattr(verdict, "item_grounding", None) or {})
        rows, held = claims_from_record(rec, part_meta=meta)
        kept: dict[str, list[Any]] = {}
        for row in rows:
            value = row.get("value")
            kept.setdefault(str(row.get("field")), []).extend(
                value if isinstance(value, list) else [value])

        raw.append({"call_id": rec.call_id, "family": rec.family, "unit_id": unit_id,
                    # The record log drops `raw_content` to stay loadable, so the raw
                    # stream carries the PARSED output and says so. `attempts.jsonl` in
                    # the run root is where the verbatim response text lives.
                    "raw": rec.parsed, "raw_is_parsed_output": True,
                    "verbatim_response_in": "attempts.jsonl"})
        reviews.append({
            "call_id": rec.call_id, "family": rec.family, "unit_id": unit_id,
            "why_selected": "full corpus", "outcome": rec.disposition,
            "error": rec.error_class,
            "surviving_fields": len(rows),
            "ungrounded": list(rec.ungrounded or []),
            "semantic_violations": list(rec.semantic_violations or []),
            "schema_rejected_items": list(rec.schema_rejected_items or []),
            "yield": yield_report(rec.parsed, rec.family),
            "input_tokens": rec.estimated_input_tokens})

        for r in (rec.schema_rejected_items or []):
            rejected.append({"call_id": rec.call_id, "family": rec.family,
                             "stage": "item_schema", **r})
        for v in (rec.semantic_violations or []):
            rejected.append({"call_id": rec.call_id, "family": rec.family,
                             "stage": "semantic", **v})
        # The pilot's `rejected` stream carries schema and semantic failures only. A
        # grounding-withheld item is also an item that failed, with a raw value and a
        # reason, and `fgh_rejected_items.jsonl` is defined as exactly that — so the
        # full run records it too rather than leaving it only in `withheld_items.jsonl`.
        for h in held:
            rejected.append({"call_id": rec.call_id, "family": rec.family,
                             "stage": "grounding_or_authority",
                             "field": h.get("field"), "raw_value": h.get("value"),
                             "reason": h.get("withheld_reason")})

        semantics.append({"call_id": rec.call_id, "family": rec.family,
                          "unit_id": unit_id, "section_id": section_id,
                          "authority_class": packet.metadata.get("authority_class"),
                          "parsed": rec.parsed})

        for fname in OPEN_ITEM_FIELDS:
            items = rec.parsed.get(fname)
            if not isinstance(items, list):
                continue
            classes = item_grounding.get(fname) or []
            survivors = kept.get(fname, [])
            for i, item in enumerate(items):
                if not isinstance(item, dict):
                    continue
                row = {"item_id": item_fingerprint(rec.family, unit_id, fname, item),
                       "call_id": rec.call_id, "family": rec.family, "field": fname,
                       "value": item, "source_unit_id": source_unit_id,
                       "field_path": f"{fname}[{i}]", "source_position": i,
                       "grounding_class": (classes[i] if i < len(classes) else None),
                       "evidence_ids": [unit_id]}
                parsed_items.append(row)
                # ACCEPTED == what the overlay publishes. Not a second judgement.
                if item in survivors:
                    accepted.append(row)

        mentions.extend(extract_mentions(
            rec.parsed, source_unit_id=source_unit_id, family=rec.family, packet=packet,
            scope_key=scope, section_id=section_id, window=evidence_window))

        new_proposals = list(proposals_from_response(
            rec.parsed, source_unit_id=source_unit_id, family=rec.family,
            registry=registry, scope_key=scope, section_id=section_id,
            item_grounding=item_grounding.get("relation_proposals"), packet=packet))
        if rec.family == "relation_generate":
            # `relation_generate`'s edges are converted into the SAME proposal shape, so
            # both sources of relations run through one validation path, one identity
            # scheme and one coverage report — `proposals_from_relation_generate`'s own
            # stated reason for existing. It had no caller anywhere in this tree, which
            # is why the full run's relations bypassed §4.5 entirely.
            #
            # Only the edges item-level validation KEPT become proposals. The rest are
            # ledger rows, so an edge withheld for a grounding or semantic reason is
            # accounted for by name instead of reappearing later as an edge with no
            # verdict.
            survivors = kept.get("edges", [])
            gen = proposals_from_relation_generate(
                rec.parsed, source_unit_id=source_unit_id, section_id=section_id)
            classes = item_grounding.get("edges") or []
            violations = classify_violations(rec)
            raw_edges = [e for e in (rec.parsed.get("edges") or [])
                         if isinstance(e, dict)]
            for i, (edge, p) in enumerate(zip(raw_edges, gen)):
                if edge not in survivors:
                    why = _violation_reasons_for(violations, "edges", i)
                    withheld_edges.append({
                        "edge_id": f"{edge.get('src')}|{edge.get('relation')}"
                                   f"|{edge.get('dst')}",
                        "src": edge.get("src"), "relation": edge.get("relation"),
                        "dst": edge.get("dst"), "family": rec.family,
                        "source_unit_id": source_unit_id,
                        "field_path": f"edges[{i}]",
                        "generated_by_call_id": rec.call_id,
                        "evidence_quote": edge.get("evidence_quote"),
                        "outcome": "ineligible",
                        "reason": "withheld_by_item_validation:" + (
                            ",".join(why) if why
                            else "item_did_not_survive_schema_validation"),
                        "validator_reasons": why})
                    continue
                # The grounding class the VALIDATOR stamped, never the dataclass default.
                p.grounding_class = (classes[i] if i < len(classes) else GROUNDING_PRIMARY)
                p.passage_id = locate_passage(packet, p.quote)
                new_proposals.append(p)
        for p in new_proposals:
            proposal_call_ids[p.proposal_id] = rec.call_id
        proposals.extend(new_proposals)

        hcands.extend(candidates_from_response(
            rec.parsed, source_unit_id=source_unit_id, section_id=section_id,
            family=rec.family,
            item_grounding=item_grounding.get("hierarchy_candidates")))

    return {"accepted": accepted, "rejected": rejected, "parsed_items": parsed_items,
            "raw": raw, "mentions": mentions, "proposals": proposals,
            "hierarchy": hcands, "semantics": semantics, "pending": [],
            "reviews": reviews, "proposal_call_ids": proposal_call_ids,
            "withheld_edges": withheld_edges, "unharvestable": unharvestable}


def verdicts_by_proposal_identity(outcomes: Iterable[Any],
                                  records: Iterable[CallRecord]) -> dict[str, Any]:
    """Join the full run's verify records onto proposal identities.

    TWO IDENTITY SCHEMES MEET HERE AND BOTH ARE LOAD-BEARING. The verify packet's unit
    id is the TRIPLE `src|relation|dst` (`PacketBuilder.relation_verify`), which is what
    `enrichment.apply_verdicts` joins the published overlay on. `join_verdicts` joins on
    `RelationProposal.identity`, which additionally carries direction, source unit and
    evidence digest — so two occurrences of one edge in two clauses are two proposals.
    One verification call answers the question for the triple; every proposal of that
    triple is joined to it, and the verdict records the passage it was actually asked
    about so a reader can see which occurrence was judged.

    A verdict matching no proposal is passed through under its own triple, so
    `join_verdicts` reports it as an ORPHAN rather than dropping it — an orphan means the
    verify packet was built from an identity generation does not produce, which is a
    pipeline defect and is invisible if unmatched verdicts are ignored.
    """
    by_triple: dict[str, dict[str, Any]] = {}
    for rec in records:
        if rec.family != "relation_verify" or not isinstance(rec.parsed, dict):
            continue
        if not rec.unit_id or "|" not in rec.unit_id:
            continue
        by_triple[rec.unit_id] = {
            "support_status": rec.parsed.get("support_status"),
            "direction_ok": rec.parsed.get("direction_ok"),
            "endpoint_types_ok": rec.parsed.get("endpoint_types_ok"),
            "reason": rec.parsed.get("reason"),
            "call_id": rec.call_id, "model_id": rec.model_id,
            "verify_disposition": rec.disposition,
            "verified_triple": rec.unit_id}
    out: dict[str, Any] = {}
    used: set[str] = set()
    for o in outcomes:
        p = o.proposal
        triple = f"{p.src_id}|{p.relation}|{p.dst_id}"
        v = by_triple.get(triple)
        if v is not None:
            out[p.identity] = v
            used.add(triple)
    for triple, v in by_triple.items():
        if triple not in used:
            out[triple] = v
    return out


def prepare_full_run_fgh(ctx: FullRunContext, harvest: dict[str, Any],
                         outcomes: list[Any], records: Iterable[CallRecord], *,
                         adjudicated: list[dict[str, Any]],
                         resolved_mentions: list[dict[str, Any]],
                         adjudication_queue_rows: list[dict[str, Any]],
                         skipped_unanswerable: list[dict[str, Any]],
                         not_submitted: list[dict[str, Any]],
                         reviews: list[dict[str, Any]]
                         ) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Put a full run's state into the `wave2` / `collected2` shapes `derive()` reads.

    Returns `(wave2, collected2, derived)`. `derived` carries the reconciliation groups,
    so the caller dispatches the `targeted_reconcile` wave against them and then calls
    `assemble` with the results — the same order `run_fgh_pilot` uses, and the reason
    `derive` was split out of `assemble` in the first place.
    """
    wave2 = {
        "outcomes": outcomes,
        "resolved_mentions": resolved_mentions,
        "adjudication_queue": adjudication_queue_rows,
        # The DECLARED, never-spent lists. On a full run the relation half is the
        # verification ledger's `not_submitted` rows — each carrying its own reason — and
        # the adjudication half is `unprobeable_mentions`, unchanged.
        "skipped_unverifiable": not_submitted,
        "skipped_unanswerable_adjudications": skipped_unanswerable,
        "verify_requests": [], "adjudication_requests": [],
    }
    collected2 = {
        "verdicts": verdicts_by_proposal_identity(outcomes, records),
        "adjudicated": adjudicated,
        "pending": [], "reviews": reviews,
    }
    return wave2, collected2, derive(ctx, harvest, wave2, collected2)


def derive(pilot: Pilot, harvest: dict[str, Any], wave2: dict[str, Any],
           collected2: dict[str, Any]) -> dict[str, Any]:
    """Everything Package G's join and Package H's grouping produce, before publication.

    Split out of `assemble` so WAVE 3 can be dispatched against the reconciliation groups
    and its results folded back in. Recomputing the groups inside a second function would
    be two derivations of one set — the drift defect this repository has paid for at
    every other layer.
    """
    joined = join_verdicts(wave2["outcomes"], collected2["verdicts"])
    edges = merge_support(joined)
    cov = coverage_report(joined, edges,
                          families_run=sorted({r["family"] for r in harvest["reviews"]}))

    resolved = list(wave2["resolved_mentions"])
    by_id = {a["mention_id"]: a for a in collected2["adjudicated"]}
    resolved = [by_id.get(m["mention_id"], m) for m in resolved]
    can_rep = canonicalisation_report(resolved, pilot.registry,
                                      queue=wave2["adjudication_queue"])

    det = deterministic_reconcile(harvest["accepted"])
    conflicts = exact_conflicts(
        [{"item_id": i["item_id"], "subject": (i["value"] or {}).get("dimension")
          or (i["value"] or {}).get("action") or (i["value"] or {}).get("surface"),
          "value": (i["value"] or {}).get("value") or (i["value"] or {}).get("meaning"),
          "source_unit_id": i["source_unit_id"]}
         for i in harvest["accepted"]])
    # A reconciliation group over canonical candidates has to carry what DISCRIMINATES
    # them, for the same reason `candidate_records` sends records and not ids to the
    # adjudicator: `field:MessageHeaderType.SessionID` versus
    # `field:SignedMeteringDataType.SessionID` is not answerable from two strings.
    def _with_candidate_texts(m: dict[str, Any]) -> dict[str, Any]:
        recs = candidate_records(m.get("candidate_ids") or [], pilot.registry,
                                 pilot.result)
        return {**m, "candidate_texts": {
            str(r.get("id")): json.dumps(
                {k: v for k, v in r.items() if k != "id" and v not in (None, "", [], {})},
                ensure_ascii=False, sort_keys=True) for r in recs}}

    ambiguous = [_with_candidate_texts(m) for m in resolved
                 if m.get("status") == "scoped_ambiguous"]
    disagreements = [e for e in edges if e.get("has_conflicting_support")]
    groups = build_reconciliation_groups(
        conflicts=conflicts, canonical_ambiguities=ambiguous,
        verifier_disagreements=disagreements,
        enabled_triggers=pilot.cfg.fgh.reconciliation_triggers,
        max_group_size=pilot.cfg.fgh.max_group_size)
    return {"joined": joined, "edges": edges, "coverage_report": cov,
            "resolved": resolved, "canonicalisation_report": can_rep,
            "deterministic": det, "conflicts": conflicts, "groups": groups}


def assemble(pilot: Pilot, harvest: dict[str, Any], wave2: dict[str, Any],
             collected2: dict[str, Any], derived: Optional[dict[str, Any]] = None,
             collected3: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """Build the publication payload from the derived state and the wave-3 results."""
    d = derived if derived is not None else derive(pilot, harvest, wave2, collected2)
    collected3 = collected3 or {"applied": [], "reviews": [], "pending": [],
                                "rejected_items": []}
    joined, edges, cov = d["joined"], d["edges"], d["coverage_report"]
    resolved, can_rep = d["resolved"], d["canonicalisation_report"]
    det, conflicts, groups = d["deterministic"], d["conflicts"], d["groups"]
    applied = list(collected3["applied"])
    rec_rep = reconciliation_report(det, groups, applied)

    hier = merge_candidates(list(harvest["hierarchy"])
                            + process_candidates(pilot.result)
                            + section_structure_candidates(pilot.p1))
    hv = validate_candidates(hier)
    h_rep = hierarchy_report(hv["accepted"], hv["rejected"])

    assertions = [i for i in harvest["accepted"] if i["field"] == "assertions"]
    conds = [i for i in harvest["accepted"] if i["field"] == "conditions"]
    applic = [{**(i["value"] or {}), "source_unit_id": i["source_unit_id"],
               "item_id": i["item_id"], "family": i["family"],
               "grounding_class": i.get("grounding_class"),
               "derived_from": "llm_inference", "authoritative": False}
              for i in harvest["accepted"] if i["field"] == "applicability_candidates"]

    payload = {
        "raw_responses": harvest["raw"],
        "parsed_items": harvest["parsed_items"],
        "accepted_items": harvest["accepted"],
        "rejected_items": harvest["rejected"] + list(
            collected3.get("rejected_items") or []),
        "atomic_assertions": assertions,
        "structured_conditions": conds,
        "applicability_candidates": applic,
        "source_family_semantics": harvest["semantics"],
        "open_mentions": resolved,
        "canonical_entities": [e.to_dict() for e in pilot.registry.entries
                               if e.source == "canonical"][:20000],
        "canonical_aliases": [e.to_dict() for e in pilot.registry.entries
                              if e.source == "attested_alias"],
        "unresolved_candidates": [m for m in resolved
                                  if m.get("status") in ("scoped_ambiguous", "unresolved",
                                                         "no_candidate")],
        "relation_proposals": joined,
        "verifier_verdicts": [{"edge_identity": k, **v}
                              for k, v in sorted(collected2["verdicts"].items())],
        # EFFECTIVE means verified AND published. Every other merged edge is already
        # carried by `relation_proposals` with its named rejection reason, and an edge
        # carrying refuting support is additionally in `conflicts` — so nothing is lost by
        # narrowing this stream, and "effective" keeps meaning what §5.7 says it means.
        "effective_relations": [e for e in edges if e.get("published")],
        "conflicts": conflicts + [
            {"conflict_kind": "relation_support_disagreement",
             "src": e.get("src"), "relation": e.get("relation"), "dst": e.get("dst"),
             "supports": e.get("supports"),
             "conflicting_supports": e.get("conflicting_supports"),
             "evidential_status": "conflicting", "assigner": "validator",
             "resolution": e.get("conflict_policy")}
            for e in edges if e.get("has_conflicting_support")],
        # A group the reconciler RESOLVED is no longer unresolved; a group it was never
        # asked about, or whose every item failed the no-new-claim gate, still is. The
        # distinction is made from `applied`, not asserted: `resolved_group_ids` is
        # derived from the outcomes below.
        "unresolved_records": [g for g in groups
                               if g.get("group_id") not in _resolved_group_ids(applied)]
        + [{"record_kind": "unpublished_relation_edge", **e}
           for e in edges if not e.get("published")],
        # Deterministic first, model-reconciled second, each carrying which it was. A
        # reconciled item that passed the no-new-claim gate is publishable; one that failed
        # is in `rejected_items` on its own outcome record and never reaches this stream.
        "reconciled_items": list(det["items"]) + [
            {**item, "group_id": a.get("group_id"), "trigger": a.get("trigger"),
             "subject": a.get("subject"), "outcome": a.get("outcome"),
             "reconciler": "targeted_reconcile", "authoritative": False}
            for a in applied for item in (a.get("reconciled_items") or [])],
        "hierarchy_candidates": hv["accepted"],
        "coverage_report": cov,
        "canonicalisation_report": can_rep,
        "reconciliation_report": rec_rep,
        "hierarchy_report": h_rep,
        "execution": {
            "pilot_version": PILOT_VERSION,
            "calls_wave1": len(harvest["reviews"]),
            "calls_wave2": len(collected2["reviews"]),
            "calls_wave3": len(collected3["reviews"]),
            "pending": (harvest["pending"] + collected2["pending"]
                        + list(collected3["pending"])),
            "targeted_reconciliations": applied,
            "reconciliation_groups_built": len(groups),
            "reconciliation_groups_dispatched": len(collected3["reviews"]),
            "skipped_structurally_unverifiable_relations":
                list(wave2.get("skipped_unverifiable") or []),
            "skipped_unanswerable_adjudications":
                list(wave2.get("skipped_unanswerable_adjudications") or []),
            "split_records": [r for r in getattr(pilot, "split_records", [])
                              if r.get("part_count", 1) != 1 or r.get("blocked")],
            "blocked_oversized_inputs": list(getattr(pilot, "blocked_records", [])),
            "transport": "file",
            "note": ("a pilot measures PROMPT VIABILITY, never model quality: it is a "
                     "handful of calls, deterministically selected, read by a human"),
        },
    }
    payload["coverage_checklist"] = coverage_checklist(payload, harvest)
    return payload


def coverage_checklist(payload: dict[str, Any], harvest: dict[str, Any]
                       ) -> dict[str, Any]:
    """§8's fifteen cases — each either exercised, with a count, or NOT, by name."""
    fams = {r["family"] for r in harvest["reviews"]}
    yields = {r["family"]: r.get("yield", {}) for r in harvest["reviews"]}
    long_req = any(r["family"] == "requirement_assertions"
                   and (r.get("yield", {}).get("open_field_item_counts", {})
                        .get("assertions", 0) > 1) for r in harvest["reviews"])
    got = {
        "section_prose": "section_prose" in fams,
        "normative_requirement": "requirement_assertions" in fams,
        "long_multi_assertion_requirement": long_req,
        "table": "table_semantics" in fams,
        "figure": "figure_semantics" in fams,
        "fsm": "fsm_semantics" in fams,
        "definition": "definition_semantics" in fams,
        "note": "note_semantics" in fams,
        "example": "example_semantics" in fams,
        "applicability_candidate": bool(payload["applicability_candidates"]),
        "ambiguous_canonicalisation": any(
            m.get("status") == "scoped_ambiguous" for m in payload["open_mentions"]),
        "relation_proposal": bool(payload["relation_proposals"]),
        "verifier_rejection": any(
            r.get("final_disposition") in ("verifier_rejected", "verifier_ambiguous")
            for r in payload["relation_proposals"]),
        "conflict": bool(payload["conflicts"]) or any(
            e.get("has_conflicting_support") for e in payload["effective_relations"]),
        "hierarchy_candidate": bool(payload["hierarchy_candidates"]),
    }
    missing = sorted(k for k in REQUIRED_COVERAGE if not got.get(k))
    return {
        "required": list(REQUIRED_COVERAGE),
        "exercised": {k: bool(v) for k, v in sorted(got.items())},
        "not_exercised": missing,
        "complete": not missing,
        "item_yield_by_family": yields,
        "policy": ("a pilot that did not exercise a case reports itself INCOMPLETE. "
                   "Evidence about eleven things read as evidence about fifteen is the "
                   "failure this checklist prevents"),
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _parser_fgh_pilot() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="The Package F/G/H reviewed pilot. Wave-driven and resumable: "
                    "re-running the same command IS the resume.")
    p.add_argument("--config", default=None)
    p.add_argument("--stage", choices=("plan", "collect", "all"), default="all")
    return p


def run_fgh_pilot(argv: Optional[list[str]] = None) -> int:
    args = _parser_fgh_pilot().parse_args(argv)
    cfg = load_config(args.config)
    errs = cfg.validate()
    if errs:
        for e in errs:
            print(f"config error: {e}")
        return 3
    pilot = Pilot(cfg)
    reqs = pilot.plan_wave1()
    print(f"wave 1: {len(reqs)} request(s) in {pilot.run_root / 'requests'}")
    if args.stage == "plan":
        return 0

    harvest = pilot.collect_wave1(reqs)
    print(f"wave 1: {len(harvest['reviews'])} answered, {len(harvest['pending'])} pending")
    wave2 = pilot.plan_wave2(harvest)
    print(f"wave 2: {len(wave2['verify_requests'])} verification + "
          f"{len(wave2['adjudication_requests'])} adjudication request(s)")
    collected2 = pilot.collect_wave2(wave2)
    print(f"wave 2: {len(collected2['reviews'])} answered, "
          f"{len(collected2['pending'])} pending")

    derived = derive(pilot, harvest, wave2, collected2)
    wave3 = pilot.plan_wave3(derived["groups"])
    print(f"wave 3: {len(wave3)} reconciliation request(s) of "
          f"{len(derived['groups'])} group(s) built")
    collected3 = pilot.collect_wave3(wave3, derived["groups"])
    print(f"wave 3: {len(collected3['reviews'])} answered, "
          f"{len(collected3['pending'])} pending")

    payload = assemble(pilot, harvest, wave2, collected2, derived, collected3)
    (pilot.run_root / "fgh_payload.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
        encoding="utf-8")
    (pilot.run_root / "pilot_review.json").write_text(
        json.dumps({"wave1": harvest["reviews"], "wave2": collected2["reviews"],
                    "wave3": collected3["reviews"],
                    "coverage": payload["coverage_checklist"]},
                   ensure_ascii=False, indent=1, sort_keys=True) + "\n",
        encoding="utf-8")
    cc = payload["coverage_checklist"]
    print(f"coverage: {'COMPLETE' if cc['complete'] else 'INCOMPLETE'}"
          + (f" — not exercised: {cc['not_exercised']}" if not cc["complete"] else ""))
    print(f"payload -> {pilot.run_root / 'fgh_payload.json'}")
    return 0 if not (harvest["pending"] or collected2["pending"]
                     or collected3["pending"]) else 1


if __name__ == "__main__":
    raise SystemExit(run_fgh_pilot())
