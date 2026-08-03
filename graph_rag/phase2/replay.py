"""Phase 2 — offline replay of a completed run. NO MODEL CALLS.

Not part of the pipeline and not reachable from `python -m phase2`. It reads a run
that has already happened and pushes its records back through the publication layer, so
that a publication-side change can be measured against real responses without spending a
GPU hour. Keep it importable and keep it unable to reach a model: a test asserts
structurally that no transport, endpoint or client module is reachable from here.

"""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable

from . import enrichment as OV
from .enrichment import CallRecord


# ============================================================================
#  phase_2.replay_publication
# ============================================================================
# Replay a completed Pass-2 run through the corrected publication layer. NO MODEL CALLS.
#
# WHY THIS EXISTS
# ---------------
# Four of the defects Package A fixes are publication defects, not model defects: the
# hardcoded field list, whole-envelope fail-fast, the unjoined verifier verdict and the
# char-exploded `support`. All four can be measured against a run that has already
# happened, which means the recovery is knowable before a single GPU hour is spent on a
# larger model — and the number that remains unrecovered afterwards is the real enrichment
# baseline, the one that belongs in the thesis.
#
# WHAT IT DOES NOT DO
# -------------------
# It does not re-validate raw model output. `responses.jsonl` stores `parsed: None` for
# every `schema_failure`, so the 327 envelopes rejected by the old all-or-nothing contract
# carry no retained text and **cannot** be re-judged offline. Item-level validation applies
# to them only on a future run. This is stated in the report rather than quietly excluded.
#
# Usage
# -----
#     python -m phase_2.replay_publication --run output_2/phase2_pass2_run                                          --out output_2/phase2_pass2_replay
# ----------------------------------------------------------------------------

REPLAY_VERSION = "phase2-replay/1.0.0"

#: Fields of `CallRecord` that a stored record row may set. Anything else in the row is
#: derived (`has_parsed_output`) or was added after the run; ignoring it silently would
#: be how a schema change becomes an unnoticed data loss, so the leftovers are reported.
_RECORD_FIELDS = set(CallRecord.__dataclass_fields__)


def load_terminal_records(run: Path) -> tuple[list[CallRecord], dict[str, Any]]:
    """The census unit is the LAST row per `call_id`, not the row count.

    `records.jsonl` is append-only and holds one row per ATTEMPT: 17,676 rows for 11,123
    calls in the Qwen run, because 6,553 calls had a first attempt that failed transport
    wholesale. Counting rows overstates the run by 59%.
    """
    last: dict[str, dict[str, Any]] = {}
    rows = 0
    for line in (run / "records.jsonl").open(encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        d = json.loads(line)
        rows += 1
        last[d["call_id"]] = d

    # The parsed payload lives in responses.jsonl; records.jsonl carries only a flag.
    parsed_by_call: dict[str, Any] = {}
    resp = run / "responses.jsonl"
    if resp.exists():
        for line in resp.open(encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            d = json.loads(line)
            if d.get("parsed") is not None:
                parsed_by_call[d["call_id"]] = d["parsed"]

    unknown: Counter = Counter()
    recs: list[CallRecord] = []
    for cid, d in last.items():
        kw = {k: v for k, v in d.items() if k in _RECORD_FIELDS}
        for k in d:
            if k not in _RECORD_FIELDS and k not in ("has_parsed_output", "part"):
                unknown[k] += 1
        if kw.get("parsed") is None and d.get("has_parsed_output"):
            kw["parsed"] = parsed_by_call.get(cid)
        recs.append(CallRecord(**kw))

    meta = {"attempt_rows": rows, "terminal_calls": len(recs),
            "parsed_recovered_from_responses": sum(
                1 for r in recs if isinstance(r.parsed, dict)),
            "record_keys_ignored": dict(unknown)}
    return recs, meta


#: A raw claim delta overstates the gain, so published claims are split three ways and the
#: split is reported. Not doing so would be the same kind of self-flattering number this
#: exercise exists to remove.
#:  * METADATA/PROSE — the verifier's free-text `reason`, its `endpoint_types_ok` boolean,
#:    `grounding_sources`, `gaps`. Contract fields, so publishable under the §3.1 rule, but
#:    they are execution metadata, not claims about the standard.
#:  * DETERMINISTIC — the five `referenced_*` fields are already computed WITHOUT a model
#:    by `build_packets._candidates_for`. They are recovered here because they were
#:    validated and then dropped, but they should leave the schema in the family redesign
#:    rather than be generated again.
METADATA_FIELDS = frozenset({("relation_verify", "reason"),
                             ("relation_verify", "endpoint_types_ok"),
                             ("field_semantics", "grounding_sources"),
                             ("stage_narrative", "gaps")})
DETERMINISTIC_FIELDS = frozenset(
    ("requirement_semantics", f) for f in
    ("referenced_fields", "referenced_messages", "referenced_timers",
     "referenced_states", "referenced_response_codes"))


def _split(rows: Iterable[dict[str, Any]]) -> dict[str, int]:
    out = {"substantive_semantic_claims": 0, "deterministically_recomputable": 0,
           "metadata_or_prose": 0}
    for r in rows:
        key = (r.get("family"), r.get("field"))
        if key in METADATA_FIELDS:
            out["metadata_or_prose"] += 1
        elif key in DETERMINISTIC_FIELDS:
            out["deterministically_recomputable"] += 1
        else:
            out["substantive_semantic_claims"] += 1
    return out


def _atoms(value: Any) -> int:
    return len(value) if isinstance(value, list) else 1


def _count(rows: Iterable[dict[str, Any]]) -> tuple[int, int]:
    rows = list(rows)
    return len(rows), sum(_atoms(r.get("value")) for r in rows)


def read_original(run: Path) -> dict[str, Any]:
    """What the run actually published, straight off disk. No re-derivation."""
    def jsonl(name: str) -> list[dict[str, Any]]:
        p = run / name
        if not p.exists():
            return []
        return [json.loads(l) for l in p.open(encoding="utf-8") if l.strip()]

    accepted = jsonl("accepted_overlay.jsonl")
    edges = jsonl("accepted_edges.jsonl")
    claims, atoms = _count(accepted)
    by_family: Counter = Counter()
    by_family_atoms: Counter = Counter()
    for r in accepted:
        by_family[r.get("family")] += 1
        by_family_atoms[r.get("family")] += _atoms(r.get("value"))
    return {
        "accepted_claims": claims, "accepted_atoms": atoms,
        "by_family": dict(by_family), "by_family_atoms": dict(by_family_atoms),
        "fields_published": sorted({r.get("field") for r in accepted if r.get("field")}),
        "composition": _split(accepted),
        "quarantine_rows": len(jsonl("quarantine.jsonl")),
        "conflicts": len(jsonl("conflicts.jsonl")),
        "edges": len(edges),
        "edge_support_counts": dict(Counter(e.get("support_count") for e in edges)),
        "edges_with_char_exploded_support": sum(
            1 for e in edges
            if any(isinstance(x, str) for x in (e.get("support") or []))),
    }


def replay(records: list[CallRecord]) -> dict[str, Any]:
    return OV.build_overlay(records)


def compare(original: dict[str, Any], overlay: dict[str, Any],
            records: list[CallRecord]) -> dict[str, Any]:
    accepted = overlay["accepted"]
    claims, atoms = _count(accepted)
    by_family: Counter = Counter()
    by_family_atoms: Counter = Counter()
    for r in accepted:
        by_family[r.get("family")] += 1
        by_family_atoms[r.get("family")] += _atoms(r.get("value"))

    new_fields = sorted(set(r["field"] for r in accepted if r.get("field"))
                        - set(original["fields_published"]))

    # Where the recovery came from, per the two compounding defects.
    recovered_by_field: Counter = Counter()
    for r in accepted:
        if r.get("field") in new_fields:
            recovered_by_field[f"{r['family']}.{r['field']}"] += _atoms(r.get("value"))

    envelope_rejected = [r for r in records
                         if r.disposition in ("quarantined", "grounding_failure",
                                              "semantic_rejection")
                         and isinstance(r.parsed, dict)]
    from_envelopes = [r for r in accepted
                      if r.get("disposition") in ("quarantined", "grounding_failure",
                                                  "semantic_rejection")]
    fe_claims, fe_atoms = _count(from_envelopes)

    withheld = overlay.get("withheld_items") or []
    w_claims, w_atoms = _count(withheld)

    viol: Counter = Counter()
    for r in records:
        for k, v in OV.classify_violations(r).items():
            viol[k] += len(v)

    unrecoverable = [r for r in records
                     if r.disposition in ("schema_failure", "parsing_failure")]
    composition = {"before": original["composition"], "after": _split(accepted)}
    composition["delta"] = {k: composition["after"][k] - composition["before"][k]
                            for k in composition["after"]}
    return {
        "composition_of_published_claims": composition,
        "replay_version": REPLAY_VERSION,
        "overlay_version": OV.OVERLAY_VERSION,
        "published": {
            "before_claims": original["accepted_claims"],
            "after_claims": claims,
            "delta_claims": claims - original["accepted_claims"],
            "before_atoms": original["accepted_atoms"],
            "after_atoms": atoms,
            "delta_atoms": atoms - original["accepted_atoms"],
        },
        "newly_publishable_fields": new_fields,
        "recovered_atoms_by_family_field": dict(recovered_by_field.most_common()),
        "recovered_from_envelope_rejected_calls": {
            "calls_with_retained_parsed_output": len(envelope_rejected),
            "claims_now_published": fe_claims,
            "atoms_now_published": fe_atoms,
        },
        "withheld_items": {"claims": w_claims, "atoms": w_atoms,
                           "reasons": dict(Counter(
                               w.get("withheld_reason") for w in withheld))},
        "violation_classes": dict(viol),
        "by_family_before": original["by_family"],
        "by_family_after": dict(by_family),
        "by_family_atoms_before": original["by_family_atoms"],
        "by_family_atoms_after": dict(by_family_atoms),
        "edges": {
            "before_published": original["edges"],
            "before_with_char_exploded_support":
                original["edges_with_char_exploded_support"],
            "before_support_count_histogram": original["edge_support_counts"],
            "after_proposed": overlay["stats"]["edges_proposed"],
            "after_published": overlay["stats"]["edges_verified_positive"],
            "after_rejected_by_verifier": overlay["stats"]["edges_rejected_by_verifier"],
            "verdicts_available": overlay["stats"]["verdicts_available"],
            "after_support_count_histogram": dict(Counter(
                e.get("support_count") for e in overlay["edges"]["edges"])),
            "rejection_reasons": dict(Counter(
                e.get("rejected_because") for e in overlay["rejected_edges"])),
        },
        "conflicts": {"before": original["conflicts"],
                      "after": overlay["stats"]["conflicting_claims"],
                      "note": ("conflicts keyed on (source_unit, family, field, owner) "
                               "instead of (source_unit, family, field); two verdicts on "
                               "two different edges of one requirement are not a "
                               "contradiction")},
        "not_recoverable_offline": {
            "schema_failure_calls": len(unrecoverable),
            "reason": ("responses.jsonl stores parsed=None for every schema_failure, so "
                       "no raw model text was retained; item-level validation can only "
                       "recover these on a future run"),
            "rejected_values_visible_only_in_error_strings": len(
                [r for r in unrecoverable if r.error_class]),
        },
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run", required=True, type=Path,
                    help="a completed Pass-2 run directory (read-only)")
    ap.add_argument("--out", required=True, type=Path,
                    help="where the corrected overlay is written; the original is never "
                         "overwritten, so both are available for comparison")
    a = ap.parse_args(argv)

    records, meta = load_terminal_records(a.run)
    original = read_original(a.run)
    overlay = replay(records)
    a.out.mkdir(parents=True, exist_ok=True)
    summary = OV.write_overlay(a.out, overlay)
    report = {**compare(original, overlay, records), "run_meta": meta,
              "source_run": str(a.run), "output_run": str(a.out),
              "overlay_summary": summary}
    (a.out / "replay_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
        encoding="utf-8")

    p = report["published"]
    print(f"attempts {meta['attempt_rows']} -> terminal calls {meta['terminal_calls']}")
    print(f"claims {p['before_claims']} -> {p['after_claims']} "
          f"({p['delta_claims']:+})")
    print(f"atoms  {p['before_atoms']} -> {p['after_atoms']} ({p['delta_atoms']:+})")
    print(f"newly publishable fields: {len(report['newly_publishable_fields'])}")
    c = report["composition_of_published_claims"]
    print("  of which substantive semantic claims "
          f"{c['before']['substantive_semantic_claims']} -> "
          f"{c['after']['substantive_semantic_claims']} "
          f"({c['delta']['substantive_semantic_claims']:+}); "
          f"deterministically recomputable +{c['delta']['deterministically_recomputable']}; "
          f"metadata/prose +{c['delta']['metadata_or_prose']}")
    e = report["edges"]
    print(f"edges  {e['before_published']} -> {e['after_published']} published, "
          f"{e['after_rejected_by_verifier']} rejected by verifier")
    print(f"report: {a.out / 'replay_report.json'}")
    return 0


if __name__ == "__main__":       # pragma: no cover
    raise SystemExit(main())
