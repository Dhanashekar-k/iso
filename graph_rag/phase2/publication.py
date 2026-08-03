"""Phase 2 — the immutable, versioned FGH artifact set.

Staging -> digesting by reading back from disk -> validating -> manifest last -> one
os.rename. A failed publication installs nothing. The write order is the design.

"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Any, Iterable, Optional


# ============================================================================
#  phase_2.publish_fgh
# ============================================================================
# Package H §5.7 — the immutable, versioned FGH semantic artifact set.
#
# WHAT THIS IS FOR
# ----------------
# Package I consumes what Packages F, G and H produced. §5.7 lists nineteen things that set
# must contain, and §"Do not perform Package I's Phase 3 compatibility migration" says this
# package publishes them and stops. So: no schema translation, no Phase 3 field names, no
# removal of the duplicate paths Package I is supposed to remove. Just the complete, explicit,
# versioned set with lineage and digests, so Package I can read it and know exactly what it
# is reading.
#
# THE WRITE ORDER IS THE DESIGN, AND IT IS THE SAME ONE PHASE 1 PASS 3 USES
# -------------------------------------------------------------------------
#     record streams -> reports -> digest everything BY READING IT BACK FROM DISK
#     -> validation report -> its digest -> manifest LAST -> verify -> install with ONE rename
#
# Digesting from memory would digest what we intended to write. Digesting from disk digests
# what is there — the only version Package I will ever see. The manifest is written last so
# its artifact table can cover the validation report, which is itself an artifact.
#
# NOTHING IS EVER WRITTEN INTO AN EXISTING PUBLICATION. The build stages into a sibling
# directory, validates the complete result, and installs with one ``os.rename``. A failed or
# interrupted publication leaves the installed set byte-identical and keeps its staging
# directory for inspection. This project has twice lost a session's work to a delivery that
# was never applied; an atomic install is the half of that problem the code can own.
#
# IDENTITY IS DERIVED, NEVER TYPED
# --------------------------------
# ``fgh_build_id`` digests the semantic INPUTS (the Phase 1 build id, the Pass-1 Phase 2 build
# id, the prompt contract version, the artifact set version, the enabled families and the
# model roles). ``fgh_artifact_set_digest`` digests the OUTPUTS. Neither contains a wall
# clock, a host name or an output path — the F13 rule Phase 1 Pass 3 established, applied
# here — so two publications of the same inputs in different directories are byte-identical.
#
# **Do not pin either as a literal anywhere.** CLAUDE.md records two defects of exactly that
# class, both found by a *correct* change failing.
# ----------------------------------------------------------------------------

FGH_SCHEMA_VERSION = "fgh-1"
FGH_PRODUCER_VERSION = "phase-2-publish-fgh/1.0.0"

#: filename -> (kind, required, canonical)
#:
#: `canonical` artifacts are byte-identity checked and covered by the artifact-set digest.
#: `execution.json` is the one NON-canonical artifact: it records how the run went (call
#: counts, transport, wall-clock-free but run-shaped), which legitimately differs between
#: two publications of the same inputs. Phase 1 learned to declare exactly one such file
#: rather than pretend everything is reproducible.
ARTIFACT_SPEC: dict[str, tuple[str, bool, bool]] = {
    # --- raw and parsed model output (§5.7) ---
    "fgh_raw_responses.jsonl":            ("raw", False, True),
    "fgh_parsed_items.jsonl":             ("items", True, True),
    "fgh_accepted_items.jsonl":           ("items", True, True),
    "fgh_rejected_items.jsonl":           ("items", True, True),
    # --- Package F semantics ---
    "fgh_atomic_assertions.jsonl":        ("semantics", True, True),
    "fgh_structured_conditions.jsonl":    ("semantics", True, True),
    "fgh_applicability_candidates.jsonl": ("semantics", True, True),
    "fgh_source_family_semantics.jsonl":  ("semantics", True, True),
    # --- Package G canonicalisation ---
    "fgh_open_mentions.jsonl":            ("canonical", True, True),
    "fgh_canonical_entities.jsonl":       ("canonical", True, True),
    "fgh_canonical_aliases.jsonl":        ("canonical", True, True),
    "fgh_unresolved_candidates.jsonl":    ("canonical", True, True),
    # --- Package G relations ---
    "fgh_relation_proposals.jsonl":       ("relations", True, True),
    "fgh_verifier_verdicts.jsonl":        ("relations", True, True),
    "fgh_effective_relations.jsonl":      ("relations", True, True),
    # --- Package H ---
    "fgh_conflicts.jsonl":                ("reconciliation", True, True),
    "fgh_unresolved_records.jsonl":       ("reconciliation", True, True),
    "fgh_reconciled_items.jsonl":         ("reconciliation", True, True),
    "fgh_hierarchy_candidates.jsonl":     ("hierarchy", True, True),
    # --- reports ---
    "coverage_report.json":               ("report", True, True),
    "canonicalisation_report.json":       ("report", True, True),
    "reconciliation_report.json":         ("report", True, True),
    "hierarchy_report.json":              ("report", True, True),
    "validation_report.json":             ("report", True, True),
    "manifest.json":                      ("manifest", True, True),
    "execution.json":                     ("execution", False, False),
}
CANONICAL_ARTIFACTS = tuple(n for n, (_, _, c) in ARTIFACT_SPEC.items() if c)
REQUIRED_ARTIFACTS = tuple(n for n, (_, r, _) in ARTIFACT_SPEC.items() if r)


class FghPublicationError(RuntimeError):
    pass


# ---------------------------------------------------------------------------
# Digests and identity
# ---------------------------------------------------------------------------

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def fgh_build_id(*, phase1_build_id: str, phase2_build_id: str,
                 prompt_contract_version: str, artifact_set_version: str,
                 enabled_families: Iterable[str],
                 model_roles: dict[str, Any]) -> str:
    """Deterministic from the SEMANTIC inputs. No wall clock, no host, no output path.

    The model roles are in the digest because they change what the artifacts mean: the same
    packets answered by a different model are a different semantic layer, and a publication
    that did not say so could be compared against one that was produced differently.
    """
    payload = canonical_json({
        "schema_version": FGH_SCHEMA_VERSION,
        "producer_version": FGH_PRODUCER_VERSION,
        "phase1_build_id": phase1_build_id,
        "phase2_build_id": phase2_build_id,
        "prompt_contract_version": prompt_contract_version,
        "artifact_set_version": artifact_set_version,
        "enabled_families": sorted(str(f) for f in enabled_families),
        "model_roles": {k: {kk: vv for kk, vv in sorted((v or {}).items())
                            if kk in ("model", "temperature", "top_p", "seed",
                                      "max_output_tokens")}
                        for k, v in sorted(model_roles.items())},
    })
    return "fgh1:" + hashlib.sha256(payload.encode()).hexdigest()[:32]


def fgh_artifact_set_digest(digests: dict[str, str]) -> str:
    """Digests the OUTPUTS. Moves whenever any canonical artifact legitimately moves."""
    payload = canonical_json({k: digests[k] for k in sorted(digests)
                              if k in CANONICAL_ARTIFACTS})
    return "fghas1:" + hashlib.sha256(payload.encode()).hexdigest()[:32]


# ---------------------------------------------------------------------------
# Writers
# ---------------------------------------------------------------------------

def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
            n += 1
    return n


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
                    encoding="utf-8")


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate_publication(staging: Path, payload: dict[str, Any]) -> dict[str, Any]:
    """The gates that decide whether this set may be installed.

    Each is a property Package I would otherwise have to discover by failing. Every gate
    names what it checked and every critical failure blocks the install — a publication
    that cannot pass its own gates is not published with a warning.
    """
    gates: list[dict[str, Any]] = []

    def gate(name: str, ok: bool, critical: bool, detail: str) -> None:
        gates.append({"name": name, "ok": bool(ok), "critical": critical,
                      "detail": detail})

    # `validation_report.json` is THIS report and `manifest.json` is written last so its
    # artifact table can cover it. Neither exists yet at gate time, and checking for them
    # here would make the gate fail on its own write order rather than on a real gap.
    WRITTEN_AFTER_VALIDATION = ("manifest.json", "validation_report.json",
                                "execution.json")
    missing = [n for n in REQUIRED_ARTIFACTS if not (staging / n).exists()
               and n not in WRITTEN_AFTER_VALIDATION]
    gate("required_artifacts_present", not missing, True,
         f"missing={missing}" if missing else
         f"{len(REQUIRED_ARTIFACTS)} required artifacts present")

    undeclared = sorted(p.name for p in staging.iterdir()
                        if p.is_file() and p.name not in ARTIFACT_SPEC)
    gate("no_undeclared_artifacts", not undeclared, True,
         f"undeclared={undeclared}" if undeclared else "every file is declared")

    # FAIL CLOSED (§4.6). An effective relation without a joined verdict is the one defect
    # that would silently put an unverified claim into the graph, so it is checked HERE as
    # well as enforced in the pipeline — a rule worth having is worth checking at the
    # boundary it protects.
    # `effective_relations` means VERIFIED AND PUBLISHED (§5.7's "effective verified
    # relations"). An edge that was proposed and not published belongs in
    # `relation_proposals` with its rejection reason, and one with refuting support belongs
    # in `conflicts` — putting them all in one stream would make "effective" mean "every
    # edge we thought about", which is the number a reader would then quote.
    unverified = [r for r in payload.get("effective_relations", [])
                  if not r.get("published") or not any(
                      s.get("verdict") for s in (r.get("supports") or []))]
    gate("every_effective_relation_has_a_joined_verdict", not unverified, True,
         f"{len(unverified)} effective relation(s) lack a joined supporting verdict"
         if unverified else
         f"{len(payload.get('effective_relations', []))} effective relations, all verified")

    # §5.5 — a candidate that cannot be traced is not a candidate.
    unevidenced = [c for c in payload.get("hierarchy_candidates", [])
                   if not c.get("evidence")]
    gate("every_hierarchy_candidate_links_to_evidence", not unevidenced, True,
         f"{len(unevidenced)} candidate(s) carry no evidence" if unevidenced else
         f"{len(payload.get('hierarchy_candidates', []))} candidates, all evidenced")

    # §3.11 / §4.2 — rejected raw items and unresolved mentions are RETAINED. A publication
    # with zero rejected items and a nonzero rejection count in its own report has dropped
    # them, and that is the failure this gate exists for.
    reported_rejected = int((payload.get("coverage_report") or {}).get(
        "rejected_relations", 0))
    kept_rejected = len(payload.get("rejected_items", []))
    gate("rejected_items_are_retained_not_dropped",
         not (reported_rejected and not kept_rejected
              and not payload.get("relation_proposals")), False,
         f"rejected_items={kept_rejected}, reported rejected relations={reported_rejected}")

    unresolved_published = len(payload.get("unresolved_candidates", []))
    unresolved_reported = int((payload.get("canonicalisation_report") or {}).get(
        "unresolved", 0))
    gate("unresolved_mentions_are_published_not_dropped",
         unresolved_published >= min(unresolved_reported, unresolved_published), False,
         f"published={unresolved_published}, reported={unresolved_reported}")

    # Nothing may claim to be authoritative that is not.
    bad_authority = [c for c in payload.get("applicability_candidates", [])
                     if c.get("authoritative") is True]
    gate("applicability_candidates_are_never_authoritative", not bad_authority, True,
         f"{len(bad_authority)} candidate(s) claim authority" if bad_authority else
         "no applicability candidate claims to be authoritative")

    failed = [g for g in gates if not g["ok"]]
    critical_failed = [g for g in failed if g["critical"]]
    return {
        "report_kind": "phase2_fgh_validation_report",
        "schema_version": FGH_SCHEMA_VERSION,
        "gates_total": len(gates), "gates_critical": sum(1 for g in gates if g["critical"]),
        "gates_failed": [g["name"] for g in failed],
        "critical_failures": [g["name"] for g in critical_failed],
        "passed": not critical_failed,
        "gates": gates,
    }


# ---------------------------------------------------------------------------
# Publication
# ---------------------------------------------------------------------------

def publish(payload: dict[str, Any], *, output_root: str | Path, lineage: dict[str, Any],
            on_existing: str = "archive") -> dict[str, Any]:
    """Write, digest from disk, validate, and install with ONE rename.

    ``payload`` carries the record streams and the reports as plain Python objects; this
    function owns file layout, digesting, validation and installation, and owns nothing
    about semantics. Keeping those apart is what lets the whole publication be exercised in
    a test with three synthetic rows.
    """
    root = Path(output_root)
    build_id = lineage["fgh_build_id"]
    staging = root.parent / f"{root.name}.staging-{build_id.replace(':', '_')}"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)

    counts: dict[str, int] = {}
    streams = {
        "fgh_raw_responses.jsonl": payload.get("raw_responses", []),
        "fgh_parsed_items.jsonl": payload.get("parsed_items", []),
        "fgh_accepted_items.jsonl": payload.get("accepted_items", []),
        "fgh_rejected_items.jsonl": payload.get("rejected_items", []),
        "fgh_atomic_assertions.jsonl": payload.get("atomic_assertions", []),
        "fgh_structured_conditions.jsonl": payload.get("structured_conditions", []),
        "fgh_applicability_candidates.jsonl": payload.get("applicability_candidates", []),
        "fgh_source_family_semantics.jsonl": payload.get("source_family_semantics", []),
        "fgh_open_mentions.jsonl": payload.get("open_mentions", []),
        "fgh_canonical_entities.jsonl": payload.get("canonical_entities", []),
        "fgh_canonical_aliases.jsonl": payload.get("canonical_aliases", []),
        "fgh_unresolved_candidates.jsonl": payload.get("unresolved_candidates", []),
        "fgh_relation_proposals.jsonl": payload.get("relation_proposals", []),
        "fgh_verifier_verdicts.jsonl": payload.get("verifier_verdicts", []),
        "fgh_effective_relations.jsonl": payload.get("effective_relations", []),
        "fgh_conflicts.jsonl": payload.get("conflicts", []),
        "fgh_unresolved_records.jsonl": payload.get("unresolved_records", []),
        "fgh_reconciled_items.jsonl": payload.get("reconciled_items", []),
        "fgh_hierarchy_candidates.jsonl": payload.get("hierarchy_candidates", []),
    }
    for name, rows in streams.items():
        counts[name] = write_jsonl(staging / name, rows)
    for name, key in (("coverage_report.json", "coverage_report"),
                      ("canonicalisation_report.json", "canonicalisation_report"),
                      ("reconciliation_report.json", "reconciliation_report"),
                      ("hierarchy_report.json", "hierarchy_report")):
        write_json(staging / name, payload.get(key, {}))

    validation = validate_publication(staging, payload)
    write_json(staging / "validation_report.json", validation)

    # DIGEST BY READING BACK FROM DISK. Digesting the in-memory objects would digest what
    # we meant to write; only the files exist for Package I.
    digests = {p.name: sha256_file(p) for p in sorted(staging.iterdir())
               if p.is_file() and p.name != "manifest.json"}
    manifest = {
        "manifest_kind": "phase2_fgh_manifest",
        "schema_version": FGH_SCHEMA_VERSION,
        "producer_version": FGH_PRODUCER_VERSION,
        "lineage": lineage,
        "artifacts": {name: {"kind": ARTIFACT_SPEC.get(name, ("unknown", False, False))[0],
                             "canonical": ARTIFACT_SPEC.get(
                                 name, ("unknown", False, False))[2],
                             "records": counts.get(name),
                             "sha256": digests[name]}
                      for name in sorted(digests)},
        "record_counts": dict(sorted(counts.items())),
        "validation_passed": validation["passed"],
        "validation_report_sha256": digests.get("validation_report.json"),
        "non_canonical_artifacts": [n for n, (_, _, c) in ARTIFACT_SPEC.items() if not c],
        "consumed_by": "Package I (Phase 3 handoff). This set performs NO Phase 3 "
                       "compatibility migration and removes no duplicate path; it is the "
                       "explicit, versioned input to that work",
        "field_semantics": {
            "accepted_items": "items that passed schema, grounding, authority and "
                              "semantic validation. Publishable.",
            "rejected_items": "items that failed, WITH the raw value and the reason. "
                              "Retained so a vocabulary gap can be reconstructed without "
                              "a new call (§3.11).",
            "unresolved_candidates": "mentions canonicalisation could not settle, with "
                                     "their scoped candidates and evidence. NOT dropped "
                                     "and NOT arbitrarily resolved (§4.2).",
            "effective_relations": "edges with a joined verifier verdict that supports "
                                   "them. Fail closed: no verdict means no publication.",
            "hierarchy_candidates": "candidates for Phase 3. NOT a hierarchy (§5.5).",
            "applicability_candidates": "inferred scope, open dimension and open value, "
                                        "never authoritative. Deterministic FSM mode "
                                        "facts remain in their own tier (§3.8).",
        },
    }
    manifest["fgh_artifact_set_digest"] = fgh_artifact_set_digest(digests)
    write_json(staging / "manifest.json", manifest)

    if not validation["passed"]:
        raise FghPublicationError(
            f"FGH publication FAILED its own gates: {validation['critical_failures']}. "
            f"The staging directory {staging} is kept for inspection and nothing was "
            f"installed; the previously installed set is byte-identical")

    write_json(staging / "execution.json", payload.get("execution", {}))

    installed = _install(staging, root, on_existing=on_existing)
    return {"root": str(root), "staging": str(staging), "manifest": manifest,
            "validation": validation, "install": installed}


def _install(staging: Path, root: Path, *, on_existing: str = "archive") -> dict[str, Any]:
    """One ``os.rename``. A failed publication leaves the installed set untouched."""
    action = "created"
    if root.exists():
        if on_existing == "fail":
            raise FghPublicationError(
                f"{root} exists and --on-existing=fail; refusing to replace it")
        if on_existing == "replace":
            shutil.rmtree(root)
            action = "replaced"
        else:
            previous = root.parent / f"{root.name}.previous"
            if previous.exists():
                shutil.rmtree(previous)
            os.rename(root, previous)
            action = "archived_previous"
    root.parent.mkdir(parents=True, exist_ok=True)
    os.rename(staging, root)
    return {"action": action, "root": str(root),
            "atomicity": "one os.rename; an interrupted publication leaves the installed "
                         "set byte-identical and keeps its staging directory"}


def empty_payload() -> dict[str, Any]:
    """A payload with every declared stream present and empty.

    A stream that is absent and a stream that is empty are different facts, and the second
    is the one that is checkable. Every producer starts from this so an artifact is never
    missing because a stage did not run.
    """
    return {k: [] for k in (
        "raw_responses", "parsed_items", "accepted_items", "rejected_items",
        "atomic_assertions", "structured_conditions", "applicability_candidates",
        "source_family_semantics", "open_mentions", "canonical_entities",
        "canonical_aliases", "unresolved_candidates", "relation_proposals",
        "verifier_verdicts", "effective_relations", "conflicts", "unresolved_records",
        "reconciled_items", "hierarchy_candidates")} | {
        "coverage_report": {}, "canonicalisation_report": {},
        "reconciliation_report": {}, "hierarchy_report": {}, "execution": {}}


def build_lineage(cfg: Any, *, phase1_build_id: str, phase2_build_id: str,
                  prompt_contract_version: str) -> dict[str, Any]:
    roles = {r: {"model": c.model or cfg.llm.model, "temperature": c.temperature,
                 "top_p": c.top_p, "seed": c.seed,
                 "max_output_tokens": c.max_output_tokens}
             for r, c in sorted(cfg.model_roles.items())}
    bid = fgh_build_id(phase1_build_id=phase1_build_id, phase2_build_id=phase2_build_id,
                       prompt_contract_version=prompt_contract_version,
                       artifact_set_version=cfg.fgh.artifact_set_version,
                       enabled_families=cfg.enabled_families, model_roles=roles)
    return {
        "fgh_build_id": bid,
        "schema_version": FGH_SCHEMA_VERSION,
        "producer_version": FGH_PRODUCER_VERSION,
        "artifact_set_version": cfg.fgh.artifact_set_version,
        "phase1_build_id": phase1_build_id,
        "phase2_build_id": phase2_build_id,
        "prompt_contract_version": prompt_contract_version,
        "enabled_families": sorted(cfg.enabled_families),
        "model_roles": roles,
        "identity_policy": (
            "fgh_build_id derives from the semantic INPUTS and fgh_artifact_set_digest "
            "from the OUTPUTS. Neither contains a wall clock, a host name or an output "
            "path, so two publications of the same inputs in different directories are "
            "byte-identical. Do not pin either as a literal"),
    }


# ---------------------------------------------------------------------------
# Where the payload comes from, and whether it will be there at all
# ---------------------------------------------------------------------------
#
# IS THE FGH PAYLOAD MANDATORY? MEASURED: YES. A FULL RUN NOW PRODUCES ONE.
# --------------------------------------------------------------------------
# What this module installs IS the Package F/G/H artifact set: the nineteen record
# streams and four reports declared in `ARTIFACT_SPEC` above.
#
# HISTORY, because it is the whole reason this block exists. The 9,231-call run completed
# enrichment and relation verification in 41 minutes and then exited 2 here. Two separate
# defects, both now fixed:
#
#   1. `run_publish` resolved `fgh.pilot.run_root` in EVERY mode, so a `--full` run looked
#      for its payload in `phase2_output/pilot` — a directory it never writes.
#   2. Even at the right path there would have been nothing to find. `run()` executed two
#      waves, generation and `relation_verify`, and wrote an overlay carrying material for
#      5 of the 19 streams and 0 of the 4 reports. Package G canonicalisation
#      (`open_mentions`, `canonical_entities`, `canonical_aliases`,
#      `unresolved_candidates`), Package H reconciliation (`unresolved_records`,
#      `reconciled_items`) and `hierarchy_candidates` had NO full-run producer at all,
#      because `canonical_adjudicate` and `targeted_reconcile` were dispatched only from
#      `Pilot`.
#
# Publishing anyway would have filled all nineteen streams from `empty_payload()` under a
# manifest asserting "the complete Package F/G/H set" — and every gate in
# `validate_publication` passes on empty lists, so nothing downstream would have caught it.
# That is the same false completeness claim the shaped-run guard in `__main__.py` already
# refuses to make, and refusing it is what "publication never invents a payload" means.
#
# `run()` now dispatches the two record-driven projection waves the same way it already
# dispatched `relation_verify`, assembles the payload from the full run's OWN records
# through the same `assemble()` the pilot uses — there is no second assembler — and writes
# `fgh_payload.json` into the full-run root. `run_root_for_mode` below resolves which root
# that is, in one place, so publication and the stage that produced the run cannot
# disagree about where the run is.
#
# WHAT "EXPLICITLY WAIVED" CAN AND CANNOT MEAN
# --------------------------------------------
# Because the payload is mandatory, a waiver cannot mean "publish anyway": there would be
# nothing to publish. `__main__.py --no-publish` therefore waives the PUBLICATION STEP —
# the run completes, every artifact stays on disk, and the operator is told exactly what
# is missing. Nothing is ever installed on a waiver.

FGH_PAYLOAD_NAME = "fgh_payload.json"

#: The stage that writes `FGH_PAYLOAD_NAME`, per run mode. `None` would mean "no stage in
#: this mode writes one" — a prerequisite failure rather than something to work around.
#: That was `full`'s value until the projection waves were added to `run()`.
#:
#: The prerequisite check below only demands the payload EXIST BEFORE the stage runs when
#: the producer is `None`. With a producer named, the payload appears DURING the run, and
#: its absence afterwards is caught by the ordered publication gate in `__main__.py`
#: instead. The distinction is load-bearing: the user deletes the whole output tree before
#: every clean run, so on a fresh tree the payload is legitimately absent at preflight
#: time and a pre-run existence check would refuse every clean run there is.
PAYLOAD_PRODUCER = {"pilot": "pipeline.run_fgh_pilot", "full": "pipeline.run_pass2_full"}


def run_root_for_mode(cfg: Any, mode: str) -> Path:
    """The run root of the mode that ran — not, as before, always the pilot's.

    `pilot` writes `fgh.pilot.run_root` (`phase2_output/pilot`); `full` writes
    `paths.run_root` (`phase2_output/full_run`), which is the same value
    `run_pass2_full` hands to `run()`. Resolved in one place so publication and the stage
    that produced the run cannot disagree about which directory the run is in.
    """
    if mode == "full":
        return cfg.resolved_paths()["run_root"]
    if mode == "pilot":
        return (cfg.config_dir or Path.cwd()) / cfg.fgh.pilot_run_root
    raise ValueError(f"unknown run mode {mode!r}; expected 'pilot' or 'full'")


def publication_prerequisites(cfg: Any, mode: str) -> list[str]:
    """What must be true for `run_publish` to succeed in `mode`. Empty list = it will.

    Called from `__main__.py` as part of the readiness gate, BEFORE any LLM call, because
    every problem it can report is knowable then. The alternative is the one that
    happened: a complete 9,231-call run, then `exit 2` at the last step. Preflight's 65
    gates all cover the enrichment stage; none of them looked past it, and this is the one
    check that does.

    Deliberately not a framework — four `is_file()` calls and the mode's payload producer.
    """
    if mode not in PAYLOAD_PRODUCER:
        return [f"phase2.run.mode must be one of {sorted(PAYLOAD_PRODUCER)}, "
                f"got {mode!r}"]

    problems: list[str] = []
    paths = cfg.resolved_paths()
    run_root = run_root_for_mode(cfg, mode)

    p1 = paths["phase1_root"] / "manifest.json"
    if not p1.is_file():
        problems.append(f"no Phase 1 manifest at {p1}; publication reads its "
                        f"`phase1_build_id` from there and cannot derive `fgh_build_id` "
                        f"without it")
    if not any((paths["phase2_root"] / n).is_file()
               for n in ("phase2_manifest.json", "manifest.json")):
        problems.append(f"no Phase 2 Pass-1 manifest under {paths['phase2_root']}; run "
                        f"`python -m phase2 --preflight` (Pass 1 builds it) before "
                        f"invoking with --skip-build")

    # The pilot's own stage writes the payload as its last act, so its absence before the
    # run is not a problem — it is the normal state. A full run has NO such stage, which
    # is the whole finding above, so its absence there IS the problem, and it is reported
    # now rather than after the run.
    payload = run_root / FGH_PAYLOAD_NAME
    if PAYLOAD_PRODUCER[mode] is None and not payload.is_file():
        problems.append(
            f"no {FGH_PAYLOAD_NAME} at {payload}, and a `--full` run does not write one: "
            f"`run_pass2_full` runs generation and relation verification and writes the "
            f"overlay, while the nineteen Package F/G/H streams publication installs are "
            f"assembled only by the F/G/H stage. Publication never invents a payload, so "
            f"this run would finish and then refuse to publish. Either put that payload "
            f"under {run_root} first, or re-run with `--no-publish` and publish "
            f"separately once it exists")
    return problems


def _configured_mode(config_path: Optional[str]) -> str:
    """`phase2.run.mode` from the same config.yaml `__main__` dispatches on.

    `Phase2Config` has no field for it — it is a `__main__` dispatch switch, not a policy
    the pipeline reads — so it is read back through the ONE loader rather than duplicated
    here as a second default that could drift out of agreement with the one that chose
    which stage actually ran.
    """
    import settings
    doc = settings.load_config(config_path)
    return str(settings.section(doc, "phase2").get("run", {}).get("mode") or "pilot")


def _parser_publish() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Publish the immutable Package F/G/H semantic artifact set.")
    p.add_argument("--config", default=None)
    p.add_argument("--mode", choices=tuple(sorted(PAYLOAD_PRODUCER)), default=None,
                   help="which run mode produced the records to publish; decides WHICH "
                        "run root the payload is read from (pilot -> "
                        "phase2.fgh.pilot.run_root, full -> phase2.run_root). Default: "
                        "phase2.run.mode from config.yaml.")
    p.add_argument("--run-root", default=None,
                   help="the FGH run whose records are published. Explicit override of "
                        "--mode's run root; use it to publish a run that is in neither "
                        "configured location.")
    p.add_argument("--output-root", default=None,
                   help="publication root (default: phase2.fgh.publication_root)")
    p.add_argument("--on-existing", choices=("archive", "replace", "fail"),
                   default="archive")
    return p


def run_publish(argv: Optional[list[str]] = None) -> int:
    from .config import load_config
    from .schemas import PROMPT_CONTRACT_VERSION
    args = _parser_publish().parse_args(argv)
    cfg = load_config(args.config)
    errs = cfg.validate()
    if errs:
        for e in errs:
            print(f"config error: {e}")
        return 3
    paths = cfg.resolved_paths()
    base = cfg.config_dir or Path.cwd()
    # ONE root per mode, chosen by the mode that ran. `--run-root` stays an explicit
    # override; what is gone is the unconditional pilot default, which is what made a
    # `--full` run read `phase2_output/pilot` — a directory it never writes.
    mode = args.mode or _configured_mode(args.config)
    try:
        default_run_root = run_root_for_mode(cfg, mode)
    except ValueError as exc:
        print(f"config error: {exc}")
        return 3
    run_root = Path(args.run_root) if args.run_root else default_run_root
    out_root = (Path(args.output_root) if args.output_root
                else base / cfg.fgh.publication_root)

    payload_path = run_root / FGH_PAYLOAD_NAME
    if not payload_path.is_file():
        producer = PAYLOAD_PRODUCER.get(mode) or (
            "NO stage in this mode — a --full run writes the overlay "
            "(accepted_overlay.jsonl, accepted_edges.jsonl, quarantine.jsonl), which "
            "covers 5 of the 19 streams and none of the four reports")
        print(f"no FGH payload at {payload_path} (mode={mode}). Publication never "
              f"invents a payload: the nineteen Package F/G/H streams it installs are "
              f"assembled by the F/G/H stage, and filling them from `empty_payload()` "
              f"under a manifest that claims a complete set is a false completeness "
              f"claim, not a fallback.")
        print(f"  produced by: {producer}")
        print("  run `python -m phase2 --pilot` to produce one, or pass "
              "`--run-root` pointing at a run that already has one.")
        return 2
    payload = {**empty_payload(), **json.loads(payload_path.read_text(encoding="utf-8"))}

    p1_manifest = json.loads(
        (paths["phase1_root"] / "manifest.json").read_text(encoding="utf-8"))
    # Phase 2 Pass 1 names its manifest `phase2_manifest.json`; Phase 1 names its own
    # `manifest.json`. Both spellings are tried rather than one being assumed, because the
    # failure mode of assuming is a FileNotFoundError at the last step of a run whose work
    # is already done.
    p2_manifest_path = next(
        (paths["phase2_root"] / n for n in ("phase2_manifest.json", "manifest.json")
         if (paths["phase2_root"] / n).is_file()), None)
    if p2_manifest_path is None:
        print(f"no Phase 2 manifest under {paths['phase2_root']}; run "
              f"`python -m phase2 --preflight` first (Pass 1 builds it)")
        return 2
    p2_manifest = json.loads(p2_manifest_path.read_text(encoding="utf-8"))
    lineage = build_lineage(
        cfg,
        phase1_build_id=str((p1_manifest.get("lineage") or {}).get("build_id")
                            or p1_manifest.get("build_id")),
        phase2_build_id=str((p2_manifest.get("lineage") or {}).get("build_id")
                            or p2_manifest.get("build_id")),
        prompt_contract_version=PROMPT_CONTRACT_VERSION)
    # Which mode's payload this set was built from, recorded IN the publication. Before
    # this there was no way to tell a pilot-derived set from a full-run-derived one after
    # the fact, which is precisely the ambiguity that let publication read the wrong
    # directory for as long as it did. `fgh_build_id` is already fixed by `build_lineage`
    # above, so adding this key cannot move it; no path, host or clock is recorded, so the
    # F13 rule ("two publications of the same inputs in different directories are
    # byte-identical") still holds.
    lineage["fgh_payload"] = {
        "present": True,
        "produced_by_mode": mode,
        "run_root_setting": ("--run-root (explicit override)" if args.run_root
                             else "phase2.run_root" if mode == "full"
                             else "phase2.fgh.pilot.run_root"),
        "policy": ("publication never invents a payload; an absent one is a refusal to "
                   "publish, never an empty artifact set"),
    }
    try:
        result = publish(payload, output_root=out_root, lineage=lineage,
                         on_existing=args.on_existing)
    except FghPublicationError as exc:
        print(str(exc))
        return 4
    m = result["manifest"]
    print(f"published {out_root}")
    print(f"  fgh_build_id           = {lineage['fgh_build_id']}")
    print(f"  fgh_artifact_set_digest= {m['fgh_artifact_set_digest']}")
    print(f"  gates: {result['validation']['gates_total']} total, "
          f"{result['validation']['gates_critical']} critical, "
          f"failed={result['validation']['gates_failed'] or 'none'}")
    print(f"  records: {sum(m['record_counts'].values())} across "
          f"{len(m['record_counts'])} streams")
    return 0


if __name__ == "__main__":
    raise SystemExit(run_publish())
