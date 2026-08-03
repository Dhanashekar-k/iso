# Phase 3 input handoff

What Phase 3 may read, and what each thing is allowed to become. Phase 1 and Phase 2 are
frozen; these paths are the contract.

Always start from `phase2_output/fgh/manifest.json`. Its `field_semantics` block states,
per stream, what the records mean **and what they may not be used for**. This document is
the summary; the manifest is the authority.

## Authoritative paths

| what | path | identity |
|---|---|---|
| Phase 1 output | `phase1_output/` | `phase1-v4` · `b1:e768ca805f0e1aeeb3f10403f1e5b1e0` · `as1:eb60624facac427396210162c8efa245` |
| Phase 2 deterministic build | `phase2_output/deterministic/` | `phase2-p1` · `p2b1:4dd0309243aa9e314823d6ac1ca36290` · `p2as1:bb148242920276434547551e8ea947ae` |
| Phase 2 completed LLM run | `phase2_output/full_run/` | 9,206 stage records |
| **Phase 2 publication** | `phase2_output/fgh/` | `fgh1:1aefcf8b64acdbceaba78d655841b7a0` · `fghas1:546aa2c56c37b3262303f3dffd490f0b` |
| run reports | `phase2_output/reports/` | 8 files |

Verify before consuming:

```bash
python -m phase2 --validate-only
```

## Phase 1 — structure

`sections.jsonl` (692 sections with parent/ancestor clause ids and paths) ·
`blocks.jsonl` (the lossless containment layer; honour `is_semantic_evidence = false` —
those blocks must never be quoted, cited, retrieved or embedded) · `source_units.jsonl`
(the canonical passage layer, 1,033 units, one discourse role each, no overlap with any
typed record) · `normative_units.jsonl` (1,624 requirement bodies) ·
`requirements_index.jsonl` (1,631) · `tables.jsonl` + `table_rows.jsonl` (272 / 2,318) ·
`figures.jsonl` (230) · `definitions.jsonl` (71 definitions, 81 abbreviations) ·
`clause_reference_index.json` (every candidate, accepted **and** rejected, with its rule) ·
`nodes.jsonl` / `edges.jsonl` (13,920 / 31,758, 0 dangling) · `manifest.json` ·
`validation_report.json` (44 gates, plus every declared unresolved limitation — cite those,
do not re-derive them).

`build_execution.json` is **non-canonical**: wall clock, host, absolute paths. Never read
it for semantics.

Ownership: `requirement_defs` / `defines_requirements` OWNS a requirement id;
`requirement_refs` only cites it. `requirement_ids_mentioned` is the union and is **not**
authoritative for ownership.

## Phase 2 deterministic — the protocol graph

`phase2_entities.jsonl` · `phase2_stages.jsonl` · `phase2_mode_routes.jsonl` ·
`phase2_structural_edges.jsonl` · `phase2_dependency_chains.jsonl` ·
`phase2_retrieval_units.jsonl` · `phase2_unresolved.jsonl` ·
`phase2_relation_coverage.json` · `phase2_prompt_contracts.json` ·
`phase2_input_report.json` · `phase2_manifest.json` · `phase2_validation_report.json`
(65 gates, 62 critical, 0 failing). `preflight/` holds `dry_run_manifest.json`, the
context-length report and `resolved_config.json`.

This layer is authoritative for deterministic structure: FSM topology, mode routes, stages,
structural edges and deterministic applicability.

## Phase 2 publication — `phase2_output/fgh/`

24 artifacts: 19 record streams, 4 reports, 1 manifest, plus the non-canonical
`execution.json`. 205,902 records.

### Accepted facts

| stream | records | what it is |
|---|---|---|
| `fgh_canonical_entities.jsonl` | 6,728 | **the canonical entity stream.** Derived from Phase 1 records and Pass-1 nodes. No fuzzy matching, no curated dictionary (`fuzzy_matching_used: false`) |
| `fgh_canonical_aliases.jsonl` | 118 | **the canonical alias stream.** Attested aliases, attached to their entity — not duplicate entities |
| `fgh_effective_relations.jsonl` | **116** | **the effective relation stream. The ONLY accepted Phase 2 semantic relations.** Every one carries a joined verifier verdict |
| `fgh_atomic_assertions.jsonl` | 3,641 | validated atomic assertions, each with an exact verbatim quote and a source id |
| `fgh_structured_conditions.jsonl` | 1,349 | conditions parsed into structure; a condition that could not be structured is still retained, marked as such |
| `fgh_accepted_items.jsonl` | 28,217 | every item that passed validation, across all families |
| `fgh_reconciled_items.jsonl` | 28,261 | the post-reconciliation item set |

### Hierarchy

`fgh_hierarchy_candidates.jsonl` — 3,143 records. Deterministic candidates dominate;
competing parents are a **declared conflict**, never last-write-wins. A route spanning
several FSM files carries `order_status: not_a_sequence` — it is an unordered set, not a
sequence. Every candidate links to its evidence (a publication gate enforces it).

### Applicability

`fgh_applicability_candidates.jsonl` — 2,959 records. **Candidates are never
authoritative** — that is one of the 7 publication gates. Deterministic applicability lives
in the Phase 2 deterministic layer and in the Phase 1 records; this stream is model-proposed
signal for analysis.

Two rules carry into Phase 3 unchanged:

- **Unknown applicability is non-excluding.** A unit with unknown applicability must remain
  retrievable for every mode. Applicability belongs in ranking, not in a hard filter.
- **Absence of scope is not common applicability.** No signal is `UNRESOLVED`, never
  auto-`COMMON`.

`mode` is deterministic, open-domain and authoritative. `transfer_family` is a projection
of the resolved `mode` onto `{AC, DC, WPT}`; it can only narrow, and an inadmissible token
is refused with a reason rather than translated.

### Evidence and provenance

`fgh_source_family_semantics.jsonl` (8,326) — per source unit and family, the validated
semantic result with its evidence. `fgh_open_mentions.jsonl` (37,867) — every extracted
mention with a `provenance` block naming the evidence item that actually contains the
surface, and a span only where the offsets are real. Zone discipline is recorded: PRIMARY
and LINKED may ground a claim, **CONTEXT never grounds anything**, and a CONTEXT-only
mention is published and never promoted.

`fgh_parsed_items.jsonl` (29,397) is the pre-validation parse of every returned item — use
it to trace how an accepted item was derived, not as a source of facts.

### Audit-only streams — never accepted facts

| stream | records | why it exists |
|---|---|---|
| `fgh_relation_proposals.jsonl` | 6,063 | **raw candidates.** 116 of these published. The rest failed verification, endpoint resolution or direction |
| `fgh_verifier_verdicts.jsonl` | 544 | the independent verdicts; joined to proposals fail-closed |
| `fgh_rejected_items.jsonl` | 9,644 | items that failed validation. Retained by gate, so rejection is auditable |
| `fgh_unresolved_records.jsonl` | 5,495 | deliberately unresolved: a deferred prose signal, an unresolved reference, an ambiguity nothing depends on |
| `fgh_unresolved_candidates.jsonl` | 25,291 | candidate sets for mentions that did not resolve |
| `fgh_conflicts.jsonl` | 417 | contradictory claims, both kept and cross-linked. Never first- or last-write-wins |
| `fgh_raw_responses.jsonl` | 8,326 | raw model output. Evidence of what was said, not of what is true |

Reports: `canonicalisation_report.json`, `coverage_report.json`, `hierarchy_report.json`,
`reconciliation_report.json`, `validation_report.json` (7 gates, all passed).

## The rules, stated explicitly

```
Only verified effective_relations are accepted Phase 2 semantic relations.

Raw relation_proposals are candidates, not accepted graph edges.

Rejected, unresolved, conflict, and raw-response streams remain audit data.

Unknown applicability is non-excluding.
```

Two more that follow from how the data was produced:

- **Retention is not acceptance.** Rejected and unresolved records were kept on purpose so
  the pipeline is auditable. Loading them as facts inverts the reason they exist.
- **Preserve source ids and evidence links.** Every accepted record names its source unit
  and its verbatim quote. A Phase 3 node or edge that drops them cannot be traced, and
  traceability is a research contribution here.

## Not in scope for this handoff

The final Phase 3 graph schema. Designing it is the first Phase 3 task and it is a design
decision, not a migration step. One question it must answer up front: Phase 2
canonicalisation leaves most extracted mentions unresolved because they are genuinely open
**concepts** with no canonical entity — the graph has no concept layer — and that is the
main reason most relation proposals die on an unresolved endpoint. Whether Phase 3 induces
a concept layer, and where it sits, decides the schema.
