"""`python -m phase2` — the whole Phase 2 process, in order.

    python -m phase2                 # build -> preflight -> enrichment -> publish
    python -m phase2 --preflight     # stop after the readiness gate
    python -m phase2 --inventory     # write the complete packet inventory, no model
    python -m phase2 --pilot         # force the reviewed pilot for the LLM stage
    python -m phase2 --full          # force the full LLM run (explicit opt-in)
    python -m phase2 --resume        # continue an interrupted run (this is the default)
    python -m phase2 --no-resume     # ignore recorded responses and re-issue calls
    python -m phase2 --validate-only # re-verify what is installed; build nothing
    python -m phase2 --progress      # where is a run up to? (read-only, second shell)
    python -m phase2 --no-publish    # run every stage; install nothing

The stages below were five separate commands, one per implementation checkpoint. They are
functions now. Which of `pilot` and `full` the LLM stage runs is `phase2.run.mode` in
config.yaml, and it defaults to `pilot` so that an unqualified invocation can never start
the expensive run by accident.

PUBLICATION IS PART OF THE RUN, SO ITS PREREQUISITES ARE CHECKED BEFORE THE RUN
------------------------------------------------------------------------------
Each mode writes into its OWN run root — `pilot` into `phase2.fgh.pilot.run_root`, `full`
into `phase2.run_root` — and publication reads the root of whichever mode ran. It used to
read the pilot's unconditionally, so a `--full` run completed 9,231 calls and then exited
2 looking for a payload in a directory `--full` never writes.

Two checks now stand between a run and that outcome, and neither of them relaxes anything
publication refuses:

    before the LLM stage   `publication.publication_prerequisites(cfg, mode)` — will the
                           inputs publication needs exist for THIS mode? Reported at the
                           readiness gate, when it costs a second instead of 41 minutes
                           of GPU time.
    after the run          `_full_run_publication_gate(run_root)` — the ordered
                           conditions a full run must meet, read from what the run WROTE
                           rather than from the exit codes of the stages that wrote it.

`--no-publish` is the explicit waiver for both. It waives the publication STEP and never
the content of the artifact set: the run's own artifacts stay on disk and can be published
later, and nothing partial or empty is ever installed.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional, Sequence

import settings
from . import pipeline, publication, structural
from .config import load_config as load_typed_config
from .packets import parse_family_selection, FamilySelectionError

EXIT_OK = 0


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m phase2",
        description="The Phase 2 pipeline: deterministic Pass 1 through publication.")
    p.add_argument("--config", default=None,
                   help="config.yaml to read (default: config.yaml).")
    stop = p.add_mutually_exclusive_group()
    stop.add_argument("--preflight", action="store_true",
                      help="Run Pass 1 and the readiness gate, then stop.")
    stop.add_argument("--inventory", action="store_true",
                      help="Write the complete packet inventory. No model is invoked.")
    stop.add_argument("--progress", action="store_true",
                      help="Report where a run is up to by reading its records.jsonl. "
                           "Safe to run from a second shell WHILE the run is going; it "
                           "reads and never writes.")
    stop.add_argument("--validate-only", action="store_true",
                      help="Verify the installed artifacts against their own manifests "
                           "and digests. Builds nothing and calls nothing.")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--pilot", action="store_true",
                      help="Force the reviewed pilot for the LLM stage.")
    mode.add_argument("--full", action="store_true",
                      help="Force the full LLM run. Requires a reachable endpoint.")
    res = p.add_mutually_exclusive_group()
    res.add_argument("--resume", action="store_true",
                     help="Continue from recorded responses. This is the default.")
    res.add_argument("--no-resume", action="store_true",
                     help="Ignore recorded responses and re-issue every call.")
    p.add_argument("--families", action="append", default=None,
                   help="Prompt families to plan and run. Comma-separated, or repeat the "
                        "flag. Omit for ALL families. Applies to --preflight, --probe, "
                        "--full, --progress and --validate-only alike. Only one model can "
                        "be deployed at a time, so the corpus is covered by several "
                        "family-scoped runs that accumulate in one run store.")
    p.add_argument("--no-progress", action="store_true",
                   help="Suppress the live progress reporter during the LLM stage.")
    p.add_argument("--skip-build", action="store_true",
                   help="Reuse the installed Pass-1 output instead of rebuilding it.")
    p.add_argument("--no-publish", action="store_true",
                   help="Run every stage but do NOT publish. This is the explicit "
                        "waiver: it waives the publication STEP, never the content of "
                        "the artifact set. Use it when the FGH payload the publication "
                        "installs does not exist yet and you want the run anyway; the "
                        "run's own artifacts stay on disk and can be published later.")

    # ---- run shaping. These narrow WHICH calls the LLM stage makes, so a new endpoint
    # or a new model can be exercised for a few calls before 9,243 are spent on it.
    g = p.add_argument_group("run shaping (full mode only)")
    g.add_argument("--probe", action="store_true",
                   help="Run the derived RISK PROBE instead of the plan: the largest "
                        "packet in every family, plus one unit for every (family, source "
                        "type) that a --per-family-limit smoke would never reach. This is "
                        "the right first call against a model you have not used before.")
    g.add_argument("--per-family-limit", type=int, default=None,
                   help="At most N units per family.")
    g.add_argument("--limit", type=int, default=None,
                   help="At most N units in total.")

    g.add_argument("--units", default=None,
                   help="Comma-separated unit ids, or @file, to run.")
    g.add_argument("--retry-dispositions", default=None,
                   help="Comma-separated dispositions to re-issue. `transport_failure` "
                        "is always retried.")
    g.add_argument("--transport", choices=("http", "file", "mock"), default=None,
                   help="Override phase2.llm.transport.")
    g.add_argument("--endpoint", default=None, help="Override phase2.llm.endpoint.")
    g.add_argument("--model", default=None, help="Override phase2.llm.model.")
    g.add_argument("--concurrency", type=int, default=None,
                   help="Override phase2.llm.concurrency.")
    return p


#: CLI flags forwarded verbatim to the Pass-2 executor.
_PASSTHROUGH = (
    ("probe", None), ("per_family_limit", "--per-family-limit"), ("limit", "--limit"),
    ("units", "--units"),
    ("retry_dispositions", "--retry-dispositions"), ("transport", "--transport"),
    ("endpoint", "--endpoint"), ("model", "--model"),
    ("concurrency", "--concurrency"),
)


def _run_shaping_argv(args) -> list[str]:
    """Forward the run-shaping flags to `run_pass2_full`.

    Without this the only way to make a handful of live calls was to bypass
    `python -m phase2` entirely — which is exactly the fragmentation this package
    exists to remove. A shaped run is also the only honest way to try a model the
    prompts have never been sent to.
    """
    out: list[str] = []
    if getattr(args, "probe", False):
        out.append("--probe")
    for dest, flag in _PASSTHROUGH:
        if flag is None:
            continue
        v = getattr(args, dest, None)
        if v is not None:
            out += [flag, str(v)]
    return out


def _paths(cfg):
    p2 = settings.section(cfg, "phase2")
    return {
        "phase1_root": settings.resolve_path(cfg, p2.get("phase1_root")),
        "fsm_root": settings.resolve_path(cfg, p2.get("fsm_dir")),
        "output_root": settings.resolve_path(cfg, p2.get("output_root")),
    }


def _validate_installed(cfg, paths, selection=None) -> int:
    """Re-verify what is on disk against its own manifests. Builds nothing, calls
    nothing. The Pass-1 output is checked by its own verifier; the published FGH set is
    checked by re-digesting every artifact from disk and recomputing the artifact-set
    digest, which is the check that would have caught the PYTHONHASHSEED-dependent
    ordering defect had it been run on a second machine."""
    import json

    ok = True
    root = Path(paths["output_root"])
    if selection:
        print(f"family selection: {', '.join(sorted(selection))}")
        print("  (a family selection does not change what is INSTALLED; it is reported "
              "here so a filtered invocation cannot be mistaken for a filtered check)")
    print(f"pass-1 output   : {root}")
    if not root.is_dir():
        print("  MISSING — nothing installed."); return 1
    rep = structural.verify_output_dir(root)
    d = rep.to_dict() if hasattr(rep, "to_dict") else dict(rep)
    problems = d.get("problems") or []
    print(f"  checks         : {d.get('checks_passed', '?')}/{d.get('checks_total', '?')}"
          f"  problems={problems}")
    ok = ok and not problems

    fgh_root = settings.resolve_path(
        cfg, (settings.section(cfg, "phase2").get("fgh") or {}).get("publication_root"))
    print(f"published FGH   : {fgh_root}")
    if not fgh_root or not Path(fgh_root, "manifest.json").is_file():
        print("  not published yet — skipped.")
        return EXIT_OK if ok else 1

    man = json.loads(Path(fgh_root, "manifest.json").read_text(encoding="utf-8"))
    digests, bad = {}, []
    for name, meta in sorted(man.get("artifacts", {}).items()):
        p = Path(fgh_root, name)
        if not p.is_file():
            bad.append(f"{name}: missing"); continue
        actual = publication.sha256_file(p).replace("sha256:", "")
        if actual != (meta.get("sha256") or "").replace("sha256:", ""):
            bad.append(f"{name}: digest moved")
        if meta.get("canonical"):
            digests[name] = actual
    recomputed = publication.fgh_artifact_set_digest(digests)
    declared = man.get("fgh_artifact_set_digest")
    print(f"  artifacts      : {len(man.get('artifacts', {}))}, mismatches={len(bad)}")
    for b in bad:
        print(f"     {b}")
    print(f"  declared       : {declared}")
    print(f"  recomputed     : {recomputed}")
    same = recomputed == declared
    print(f"  artifact set   : {'MATCH' if same else 'MOVED'}")
    return EXIT_OK if (ok and not bad and same) else 1


def _inventory_exit(code: int, output_root) -> int:
    """The inventory's own exit code counts a packet that exceeds the WHOLE-packet
    ceiling as a problem, including the seven `table_semantics` packets that split
    cleanly on complete logical rows into nineteen parts and that preflight — the gate
    that owns the split question — reports as a note. A readiness signal that disagrees
    with the executor is worse than no signal, so this stage fails on `failures` and
    reports the over-ceiling packets as what they are.

    `run_packet_inventory` itself is unchanged; only the exit rule at this boundary is.
    """
    import json

    inv = Path(output_root) / "packets" / "packet_inventory.json"
    if code == EXIT_OK or not inv.is_file():
        return code
    d = json.loads(inv.read_text(encoding="utf-8"))
    failures = d.get("failures") or []
    over = d.get("packets_over_ceiling") or []
    if failures:
        print(f"\n[phase2] packet inventory FAILED: {len(failures)} failure(s).",
              file=sys.stderr)
        return code
    if over:
        print(f"\n[phase2] note: {len(over)} packet(s) exceed the whole-packet ceiling "
              f"and are split on their own structural seams — {', '.join(sorted(over))}. "
              f"Preflight measures the split and reports nothing blocked; run "
              f"`--preflight` if you want that measurement.")
    return EXIT_OK


def _stage(name, code):
    if code != EXIT_OK:
        print(f"\n[phase2] STOPPED: stage `{name}` exited {code}.", file=sys.stderr)
    return code


def _full_run_publication_gate(run_root) -> Optional[str]:
    """The ordered conditions a FULL run must meet before it may publish.

    Returns the FIRST unmet condition, named, or None when every one holds. Ordered
    because that is the order the run produces them in, so the first failure names the
    earliest thing that went wrong rather than the last thing that noticed.

    Every condition is read from what the run itself WROTE into `run_root`; none is
    inferred from a stage returning 0. A stage that exits 0 having written nothing is
    exactly the case this exists for — the full run whose publication failed had already
    returned 0 from every stage, and the missing artifact was only discovered by the step
    that needed it.

    "FGH complete OR explicitly waived": the waiver arm is `--no-publish`, which returns
    before this gate is ever consulted. It cannot be an arm HERE, because a waived FGH
    payload does not make an artifact set publishable — it makes it empty (see the
    verdict comment in publication.py).
    """
    import json

    man_path = Path(run_root) / "run_manifest.json"
    if not man_path.is_file():
        return (f"enrichment complete — no run_manifest.json at {man_path}. The full run "
                f"did not finish, or it wrote to a different root than publication reads")
    man = json.loads(man_path.read_text(encoding="utf-8"))
    acct = man.get("accounting") or {}

    # 1. enrichment complete
    if not (Path(run_root) / "records.jsonl").is_file():
        return f"enrichment complete — no records.jsonl under {run_root}"
    if man.get("is_family_filtered") or man.get("family_selection") != "all":
        return (f"enrichment complete — this run covered {man.get('family_selection')}, "
                f"not the whole corpus; a partial set may not claim completeness")
    if not man.get("planned_calls"):
        return "enrichment complete — the run planned zero calls"

    # 2. relation verification complete. Fail closed (§4.6): a proposal whose verification
    #    call never reached a terminal record has no verdict, and an edge with no verdict
    #    must not publish.
    rv = acct.get("relation_verify_wave") or {}
    if rv.get("planned_after_generation") != rv.get("terminal_records"):
        return (f"relation verification complete — {rv.get('terminal_records')} terminal "
                f"record(s) for {rv.get('planned_after_generation')} planned "
                f"verification call(s)")

    # 3. FGH complete
    payload = Path(run_root) / publication.FGH_PAYLOAD_NAME
    if not payload.is_file():
        return (f"FGH complete — no {publication.FGH_PAYLOAD_NAME} at {payload}. A "
                f"--full run does not write one; it is what publication publishes, and "
                f"publication never invents it. Re-run with --no-publish to accept that "
                f"explicitly, or produce the payload under {run_root} first")

    # 4. validation complete. The overlay is where every claim was accepted, quarantined
    #    or withheld, so its summary existing is what "validated" means on disk.
    if not (Path(run_root) / "overlay_summary.json").is_file() or not man.get("overlay"):
        return (f"validation complete — no overlay_summary.json under {run_root}, or the "
                f"run manifest carries no overlay summary")

    # 5. accounting complete
    if not acct.get("accounting_closes_against_plan"):
        return (f"accounting complete — {acct.get('planned_from_inputs')} planned call(s) "
                f"against {acct.get('dispositions_total')} terminal disposition(s); the "
                f"accounting does not close")
    return None


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parser().parse_args(argv)
    # Validated BEFORE any work: a typo in --families should cost a second, not a Pass-1
    # build and a preflight. The same parse is used by every mode below, so preflight,
    # probe, full, progress and validate-only cannot disagree about what was selected.
    try:
        selection = parse_family_selection(args.families)
    except FamilySelectionError as exc:
        raise SystemExit(f"[phase2] {exc}")
    sel_argv = ["--families", ",".join(sorted(selection))] if selection else []
    cfg = settings.load_config(args.config)
    paths = _paths(cfg)
    cfg_argv = ["--config", args.config] if args.config else []

    missing = [k for k, v in paths.items() if v is None]
    if missing:
        raise SystemExit(f"[phase2] missing config path(s): {', '.join(missing)} "
                         f"(set them under phase2 in config.yaml).")

    # ---------------------------------------------------------------- progress
    if args.progress:
        from . import progress as _progress
        p2 = settings.section(cfg, "phase2")
        run_root = settings.resolve_path(cfg, p2.get("run_root"))
        planned, by_family = None, None
        man = Path(paths["output_root"]) / "preflight" / "dry_run_manifest.json"
        if man.is_file():
            import json
            m = json.loads(man.read_text(encoding="utf-8"))
            # The FULL-corpus per-family counts, so `--progress --families X` answers
            # "is X finished?" even when the manifest on disk came from a filtered
            # preflight run.
            by_family = m.get("full_corpus_by_family") or m.get("by_prompt_family")
            planned = m.get("full_corpus_total") or m.get("planned_total")
        return _progress.report_run(run_root, planned_total=planned,
                                    families=selection, planned_by_family=by_family)

    # ---------------------------------------------------------------- validate only
    if args.validate_only:
        return _validate_installed(cfg, paths, selection=selection)

    # ---------------------------------------------------------------- pass 1
    if not args.skip_build:
        code = _stage("pass-1 build", pipeline.run_pass1_build([
            "--phase1-root", str(paths["phase1_root"]),
            "--fsm-root", str(paths["fsm_root"]),
            "--output-root", str(paths["output_root"]),
            "--no-llm",
        ]))
        if code != EXIT_OK:
            return code

    # ---------------------------------------------------------------- inventory
    if args.inventory:
        code = pipeline.run_packet_inventory([])
        return _inventory_exit(code, paths["output_root"])

    # ---------------------------------------------------------------- mode
    # Resolved BEFORE the readiness gate, and before any LLM call, so that everything the
    # gate reports is about the mode that is actually going to run. `--probe` in pilot
    # mode is rejected here rather than after preflight for the same reason a --families
    # typo is: it cannot succeed, so it should not cost a preflight.
    mode = settings.section(cfg, "phase2").get("run", {}).get("mode", "pilot")
    if args.pilot:
        mode = "pilot"
    elif args.full:
        mode = "full"
    if mode not in ("pilot", "full"):
        raise SystemExit(f"[phase2] phase2.run.mode must be 'pilot' or 'full', "
                         f"got {mode!r}.")

    # A SHAPED run is a probe, a --limit/--per-family-limit smoke, an explicit --units
    # list, or a family-scoped run. Every one of them covers part of the corpus, so none
    # of them may publish. `_run_shaping_argv` appends `--probe` first, which is what
    # makes `--probe` a shaped run and therefore non-publishing — verified, not assumed.
    shaping = _run_shaping_argv(args) + sel_argv
    if mode == "pilot" and shaping:
        raise SystemExit(
            "[phase2] run-shaping flags apply to the full LLM stage, not the pilot: "
            "the pilot is capped per family by contract and dispatches over the FILE "
            "transport, so it cannot exercise an endpoint. Use `--full --probe` "
            "against a new model, then `--full`.")

    # ---------------------------------------------------------------- readiness gate
    code = _stage("preflight", pipeline.run_preflight(cfg_argv + sel_argv))
    if code != EXIT_OK:
        return code

    # The typed config, loaded ONCE and only after preflight has accepted it — preflight
    # owns config-error reporting and does it better than a traceback here would. This is
    # the same object `publication.run_publish` builds for itself, from the same loader,
    # so the run root this file talks about and the one publication reads cannot diverge.
    fcfg = load_typed_config(args.config)

    # Preflight's 65 gates all cover the ENRICHMENT stage; none of them looked past it,
    # which is how a complete 9,231-call run reached publication and exited 2 because the
    # payload it needed had no producer in that mode. This is the one check that looks at
    # the END of the run, and it runs HERE — after the readiness gate, before the first
    # LLM call — because everything it can report is already knowable.
    #
    # Skipped when this run is not going to publish anyway: a shaped run and --no-publish
    # both end before publication, and a gate that blocks a run for a step it will never
    # take is a gate that gets worked around.
    if not shaping and not args.no_publish:
        problems = publication.publication_prerequisites(fcfg, mode)
        if problems:
            print(f"\n[phase2] STOPPED before the LLM stage: this `{mode}` run would "
                  f"finish and then be unable to publish.", file=sys.stderr)
            for p in problems:
                print(f"  - {p}", file=sys.stderr)
            print("[phase2] Re-run with `--no-publish` to accept that explicitly and "
                  "keep the run's own artifacts, or fix the above first.",
                  file=sys.stderr)
            return 2
    if args.preflight:
        return code

    # ---------------------------------------------------------------- LLM enrichment
    if mode == "pilot":
        code = _stage("fgh pilot", pipeline.run_fgh_pilot(cfg_argv))
    else:
        extra = ["--no-resume"] if args.no_resume else []
        if args.no_progress:
            extra.append("--no-progress")
        code = _stage("pass-2 full run",
                      pipeline.run_pass2_full(cfg_argv + extra + shaping))
    if code != EXIT_OK:
        return code

    # ---------------------------------------------------------------- publication
    if shaping:
        why = ("a family-scoped run" if selection else "a probe or a limited run")
        print(f"\n[phase2] shaped run complete. NOT publishing: {why} covers part of the "
              f"corpus, and publishing it would install an artifact set whose "
              f"completeness claim is false.")
        if selection:
            print(f"[phase2] families covered by this run: "
                  f"{', '.join(sorted(selection))}")
            print("[phase2] `--progress` shows which families are still outstanding. "
                  "When they are all done, run `python -m phase2 --skip-build --full` "
                  "with NO --families: it resumes every accepted call, issues only what "
                  "is missing, and publishes.")
        else:
            print("[phase2] re-run without the shaping flags (it resumes) and "
                  "publication follows automatically.")
        return EXIT_OK

    if args.no_publish:
        # The explicit waiver. It waives the publication STEP and nothing else: every
        # artifact this run produced is on disk and can be published later with
        # `python -m phase2.publication --mode {mode}`. Nothing is installed here,
        # because an artifact set assembled without its payload is nineteen empty streams
        # under a manifest claiming a complete Package F/G/H set.
        print(f"\n[phase2] {mode} run complete. NOT publishing: --no-publish was given. "
              f"The run's artifacts are under "
              f"{publication.run_root_for_mode(fcfg, mode)}.")
        print(f"[phase2] to publish once its FGH payload exists: "
              f"`python -m phase2.publication --mode {mode}`.")
        return EXIT_OK

    if mode == "full":
        # A full run may publish only after, IN THIS ORDER: enrichment complete, relation
        # verification complete, FGH complete (or waived above), validation complete,
        # accounting complete. Checked against what the run WROTE, not against the exit
        # codes of the stages that wrote it.
        unmet = _full_run_publication_gate(
            publication.run_root_for_mode(fcfg, mode))
        if unmet:
            print(f"\n[phase2] full run complete. NOT publishing — unmet condition: "
                  f"{unmet}", file=sys.stderr)
            return 2

    return _stage("publication",
                  publication.run_publish(cfg_argv + ["--mode", mode]))


if __name__ == "__main__":
    sys.exit(main())
