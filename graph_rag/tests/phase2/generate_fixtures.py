"""Generate the prompt-fixture set, the rendered snapshots and the overlap variants.

    python -m tests.phase2.generate_fixtures            # regenerate everything
    python -m tests.phase2.generate_fixtures --check     # fail if anything would change

Outputs (all deterministic; no host path, no timestamp):

    tests/phase2/prompt_fixtures/<fixture_id>.json          the packet + measurements
    tests/phase2/prompt_fixtures/_coverage.json             the coverage summary
    tests/phase2/prompt_snapshots/<fixture_id>.txt          the rendered prompt
    tests/phase2/prompt_snapshots/overlap/<id>.<variant>.txt   A / B / C variants

The overlap variants exist to answer a real question: does neighbour context help, and
does it contaminate? A is primary evidence only, B adds bounded same-section neighbours,
C adds linked evidence and FSM authority. The measured deltas go into the report.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Optional

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from phase2.structural import validate_fsm_input           # noqa: E402
from phase2.structural import load_phase1                      # noqa: E402
from phase2.structural import build_pass1                    # noqa: E402
from phase2.packets import PacketBuilder             # noqa: E402
from phase2.prompts import EvidencePacket, PacketError    # noqa: E402
from phase2.prompts import FAMILY_NAMES, REGISTRY         # noqa: E402
from phase2.prompts import render                           # noqa: E402
from tests.phase2.fixture_selection import (Fixture, coverage_summary,  # noqa: E402
                                            select_fixtures)

FIXTURE_DIR = Path(__file__).parent / "prompt_fixtures"
SNAPSHOT_DIR = Path(__file__).parent / "prompt_snapshots"
OVERLAP_DIR = SNAPSHOT_DIR / "overlap"

# The fixtures that get an A/B/C overlap comparison — one per family that admits any
# neighbour context at all.
OVERLAP_FIXTURES = ("req_fsm_referenced", "req_with_condition", "passage_note",
                    "field_enumeration", "transition_branching",
                    "rel_gen_comention_trap")


def build_packet(builder: PacketBuilder, fx: Fixture) -> EvidencePacket:
    if fx.family == "requirement_semantics":
        return builder.requirement_semantics(fx.unit_id.split(":", 1)[1])
    if fx.family == "passage_enrichment":
        return builder.passage_enrichment(fx.unit_id)
    if fx.family == "section_prose":
        return builder.section_prose(fx.unit_id)
    if fx.family == "field_semantics":
        return builder.field_semantics(fx.unit_id)
    if fx.family == "transition_semantics":
        if fx.extra.get("stage_id"):
            return builder.parallel_feature_semantics(fx.extra["stage_id"])
        return builder.transition_semantics(fx.unit_id)
    if fx.family == "applicability_cue":
        return builder.applicability_cue(fx.unit_id)
    if fx.family == "relation_generate":
        return builder.relation_generate(fx.unit_id)
    if fx.family == "relation_verify":
        return builder.relation_verify(
            fx.extra["src"], fx.extra["relation"], fx.extra["dst"],
            evidence_quote=fx.extra.get("evidence_quote")
            or (builder.store.nodes[fx.extra["src"]].source_text or "")[:120],
            source_passage_id=fx.extra["source_passage_id"])
    if fx.family == "stage_narrative":
        if fx.unit_id.startswith("mode_route:"):
            # The family's second DECLARED shape, built by the real builder. Pass 1 used a
            # hand-assembled packet here that filled a stage card's metadata slots with
            # process values — `state_label` held the process title and `successor_stage_ids`
            # held its whole stage list — so the model was told its input was a stage when
            # it was not.
            return builder.mode_route_narrative(fx.unit_id)
        return builder.stage_narrative(fx.unit_id)
    # PACKAGE F. Routed through the shared dispatcher rather than restated here: the
    # dispatcher is the ONE mapping from a planned unit to its packet, and the reason it
    # exists is that the readiness gate and the run were one edit away from constructing
    # different packets for the same unit. A fixture generator with its own mapping would
    # be a third.
    from phase2.packets import build_packet_for
    from phase2.prompts import FGH_FAMILIES
    if fx.family in {f.name for f in FGH_FAMILIES}:
        return build_packet_for(builder, fx.family, fx.unit_id)
    raise ValueError(f"no packet builder for family {fx.family!r}")


def variant_packet(builder: PacketBuilder, fx: Fixture, variant: str) -> EvidencePacket:
    """A = primary only · B = primary + bounded same-section neighbours ·
    C = primary + linked evidence + FSM authority."""
    pkt = build_packet(builder, fx)
    if variant == "A":
        pkt.neighbours, pkt.linked, pkt.fsm, pkt.derived = [], [], [], []
    elif variant == "B":
        pkt.linked, pkt.fsm = [], []
    return pkt


def _fixture_record(fx: Fixture, pkt: EvidencePacket, rendered) -> dict[str, Any]:
    return {
        **fx.to_dict(),
        "family_version": REGISTRY[fx.family].version,
        "response_schema": REGISTRY[fx.family].output.schema_id,
        "packet_status": pkt.status,
        "packet": {
            "unit_id": pkt.unit_id, "unit_type": pkt.unit_type,
            "metadata": pkt.metadata,
            "primary_evidence": [i.to_dict() for i in pkt.primary],
            "bounded_neighbouring_context": [i.to_dict() for i in pkt.neighbours],
            "linked_evidence": [i.to_dict() for i in pkt.linked],
            "fsm_authority": [i.to_dict() for i in pkt.fsm],
            "derived_context": [i.to_dict() for i in pkt.derived],
            "candidate_entities": pkt.candidates,
        },
        "included_context_ids": pkt.included_ids(),
        "excluded_context": pkt.excluded,
        "measurements": pkt.measurements,
        "prompt_id": rendered.prompt_id,
        "content_digest": rendered.content_digest,
        "request_digest": rendered.request_digest,
    }


def generate(check: bool = False) -> dict[str, Any]:
    p1 = load_phase1(REPO / "phase1_output")
    _, docs = validate_fsm_input(REPO / "inputs" / "message_sequence_diagram")
    result = build_pass1(p1, docs)
    builder = PacketBuilder(p1, result)
    fixtures, skipped_cases = select_fixtures(p1, result)

    written: dict[Path, str] = {}
    records: list[dict[str, Any]] = []
    overlap_stats: list[dict[str, Any]] = []
    for fx in fixtures:
        pkt = build_packet(builder, fx)
        rendered = render(REGISTRY[fx.family], pkt)
        rec = _fixture_record(fx, pkt, rendered)
        records.append(rec)
        written[FIXTURE_DIR / f"{fx.fixture_id}.json"] = (
            json.dumps(rec, indent=1, sort_keys=True, ensure_ascii=False,
                       default=str) + "\n")
        written[SNAPSHOT_DIR / f"{fx.fixture_id}.txt"] = rendered.snapshot()
        if fx.fixture_id in OVERLAP_FIXTURES:
            row: dict[str, Any] = {"fixture_id": fx.fixture_id, "family": fx.family,
                                   "variants": {}}
            for variant in ("A", "B", "C"):
                try:
                    vp = variant_packet(builder, fx, variant)
                    vr = render(REGISTRY[fx.family], vp)
                except PacketError as exc:
                    # A refused variant is a RESULT, not an error: this family's context
                    # policy declares the removed section mandatory, so the reduced
                    # packet is not constructable and the smallest viable packet is
                    # therefore larger. Recorded, not swallowed.
                    row["variants"][variant] = {
                        "refused_by_context_policy": True, "reason": str(exc)}
                    continue
                written[OVERLAP_DIR / f"{fx.fixture_id}.{variant}.txt"] = vr.snapshot()
                row["variants"][variant] = {
                    "total_context_chars": vp.measurements["total_context_chars"],
                    "estimated_total_tokens": vp.measurements["estimated_total_tokens"],
                    "neighbour_chars": vp.measurements["neighbour_context_chars"],
                    "linked_chars": vp.measurements["linked_context_chars"],
                    "fsm_chars": vp.measurements["fsm_context_chars"],
                    "included": vp.included_ids(),
                    "excluded_count": len(vp.excluded),
                }
            overlap_stats.append(row)

    coverage = coverage_summary(fixtures, FAMILY_NAMES, skipped_cases)
    coverage["overlap_comparison"] = overlap_stats
    coverage["size_statistics"] = _size_stats(records)
    written[FIXTURE_DIR / "_coverage.json"] = (
        json.dumps(coverage, indent=1, sort_keys=True, ensure_ascii=False) + "\n")

    changed: list[str] = []
    for path, content in sorted(written.items()):
        rel = path.relative_to(Path(__file__).parent)
        if not path.is_file() or path.read_text(encoding="utf-8") != content:
            changed.append(str(rel))
            if not check:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")
    # remove stale files so a renamed fixture cannot linger
    stale: list[str] = []
    for d, suffix in ((FIXTURE_DIR, ".json"), (SNAPSHOT_DIR, ".txt"),
                      (OVERLAP_DIR, ".txt")):
        if not d.is_dir():
            continue
        for p in sorted(d.iterdir()):
            if p.is_file() and p.suffix == suffix and p not in written:
                stale.append(str(p.relative_to(Path(__file__).parent)))
                if not check:
                    p.unlink()
    return {"fixtures": len(fixtures), "files": len(written), "changed": changed,
            "stale": stale, "coverage": coverage}


def _size_stats(records: list[dict[str, Any]]) -> dict[str, Any]:
    by_family: dict[str, list[int]] = {}
    over_primary, over_total, too_large = [], [], []
    for r in records:
        m = r["measurements"]
        by_family.setdefault(r["family"], []).append(m["total_context_chars"])
        if m.get("over_primary_budget"):
            over_primary.append(r["fixture_id"])
        if m.get("over_total_budget"):
            over_total.append(r["fixture_id"])
        if r["packet_status"] == "context_too_large":
            too_large.append(r["fixture_id"])
    return {
        "per_family": {k: {"n": len(v), "min_chars": min(v), "max_chars": max(v),
                           "mean_chars": int(sum(v) / len(v))}
                       for k, v in sorted(by_family.items())},
        "fixtures_over_primary_budget": sorted(over_primary),
        "fixtures_over_total_budget": sorted(over_total),
        "fixtures_flagged_context_too_large": sorted(too_large),
        "note": "a fixture over budget is FLAGGED, never truncated",
    }


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m tests.phase2.generate_fixtures")
    ap.add_argument("--check", action="store_true",
                    help="do not write; exit non-zero if anything would change")
    args = ap.parse_args(argv)
    res = generate(check=args.check)
    print(f"fixtures={res['fixtures']} files={res['files']} "
          f"changed={len(res['changed'])} stale={len(res['stale'])}")
    print("coverage by family: "
          + json.dumps(res["coverage"]["by_family"], sort_keys=True))
    print("coverage by mode tag: "
          + json.dumps(res["coverage"]["by_mode"], sort_keys=True))
    if res["coverage"]["families_without_a_fixture"]:
        print("MISSING families: "
              + str(res["coverage"]["families_without_a_fixture"]))
    if args.check and (res["changed"] or res["stale"]):
        print(f"would change: {res['changed'][:10]}")
        print(f"stale: {res['stale'][:10]}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
