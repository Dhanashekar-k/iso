# Phase 1 output schema — `phase1-v4` (FROZEN, Package D, 2026-07-31)

This is the contract Phase 2 validates before it reads a single Phase 1 record.
`phase1-v4` is **frozen**: any change to the records described here requires a new
version string and a corresponding change to
`phase_2/p2core/contracts.py: ACCEPTED_PHASE1_SCHEMA_VERSIONS`.

Producer: `phase-1-md-pipeline/4.0.0` (`phase_1/md_pipeline.py`, constants in
`phase_1/lineage.py`).
Rebuild: `python -m phase_1.md_pipeline`.

---

## 1. Version history and compatibility policy

| version | status | notes |
|---|---|---|
| `phase1-v1` | withdrawn | pre-audit |
| `phase1-v2` | **rejected** | the schema string Pass 1 and Pass 2 continued to advertise while changing the records underneath it |
| `phase1-v3` | superseded | Pass 3 freeze; the character-budget `text_units.jsonl` layer |
| `phase1-v4` | **current, frozen** | this document — Package D's canonical `source_units.jsonl` layer |

### Change classification, `phase1-v3` → `phase1-v4`

**Breaking** (a v3 consumer reads these wrongly):

| change | why breaking |
|---|---|
| `text_units.jsonl` is REPLACED by `source_units.jsonl` | the filename, the record type, the id namespace and the population all move; a v3 consumer finds no file |
| the `text-unit:<nnnnnn>` id namespace is RETIRED for `su:<role>:<hash12>` | ids are content-derived, not encounter-order; `PACKAGE_D_MIGRATION_MAP.json` records where every old id's content went |
| a source unit carries exactly ONE `discourse_role` and never overlaps a typed record | a v3 text unit could contain a requirement body that `normative_units.jsonl` also owns in full; a consumer that joined both double-counted the same prose |
| requirement bodies, table blocks, headings, captions and figure descriptions are no longer in the unit layer | they are reachable only through their typed record, which owns them completely |
| `section_source = phase1_text_unit` is DELETED from the precedence vocabulary | the tier was unreachable; see §7 |
| `mode` is a new applicability dimension and `transfer_family` no longer carries `ACDP` | a consumer filtering `transfer_family` for an ACDP record now gets nothing, correctly; read `mode` |

**Backward compatible** (additive within v4): new fields on the source-unit record,
new statistics in `manifest.stats`, new validation gates.

**Policy.** Phase 2 declares its own acceptance set and does not follow whatever a
Phase 1 directory advertises. An unsupported version fails *before* extraction begins
(`validate_phase1_input`). There is no adapter from `phase1-v2`: the changes below are
breaking, and a v2 directory rebuilt under v3 code is a rebuild, not a migration.

### Change classification, `phase1-v2` → `phase1-v3`

**Breaking** (a v2 consumer reads these wrongly):

| change | pass | why breaking |
|---|---|---|
| `requirement_refs` no longer contains the record's own definition id | 2 | a consumer computing ownership from `requirement_refs` re-conflated the roles |
| +230 recovered table rows; 4 logical tables renumbered | 1 | row ids and table identities moved |
| `is_semantic_evidence` / `discourse_role` on every block | 2 | 38 blocks must now be excluded from every semantic layer |
| 20 blocks left their requirement bodies (12 boilerplate, 5 NOTE continuations, 3 unresolved associations) | 2 | `normative_text` changed for those requirements |
| `references_clause` 18 → 882 edges | 2 | traversal fan-out changed by ~50× |
| 24 new abbreviation nodes, `expands_to_definition` 0 → 21 | 2 | new node ids and new relations |
| `manifest.outputs` values are filenames, no longer absolute paths | 3 | a consumer joining them as paths breaks |
| `knowledge_base.json:meta` restructured (`source_manifest` → `lineage`/`phase1_stats`, `generated_at` removed) | 3 | KB meta readers break |
| `pages.jsonl:source_path` is a repo-relative logical path | 3 | a consumer resolving it as absolute breaks |

**Additive / backward compatible within v3** (a v3 consumer that ignores them still works):
`section_id`, `section_source`, `section_association_rule`, `section_association_reason`,
`source_artifact_id`, `source_artifact_kind`, `ownership_status` on requirements and
normative units; `build_id` on `sections.jsonl` / `pages.jsonl` / `normative_units.jsonl`;
`manifest.lineage`, `manifest.artifacts`, `manifest.artifact_set_digest`;
`build_execution.json`.

**Adapter-supported:** exactly one — `normalize_phase1_edge()` in
`phase_2/p2core/input_contract.py`. It accepts the canonical edge keys and raises on
anything else. It is *not* a tolerance layer; there is no second accepted spelling.

---

## 2. Build lineage and build identity

Every build declares, in `manifest.lineage`:

| field | meaning |
|---|---|
| `producer` / `producer_version` | the code that emitted the artifacts |
| `build_id` | the build identity. **Always equal to `content_build_id`.** |
| `content_build_id` | `"b1:" + sha256({schema_version, producer_version, source_digest, build_config_digest})[:32]` |
| `source_digest` | `sha256:` of the input markdown bytes. The authoritative input is `iso_summaries.md` **as it stands in the repository** — Phase 1 reads it directly and there is no corpus pre-processing or normalization step. Current value: `sha256:d82fbfb2e3ca41d4a507a9f3d5c1622629cb858e41233f62a6e335c645f87f8d` (2,242,245 B) → `build_id = b1:3cee2c8e2ae0f138b2e2e9db6e3a787a`, `artifact_set_digest = as1:64a0aeb26cc0d9e8e1d5b7ccd2f03b81`. |
| `source_path` | repo-relative **logical** path (never absolute) |
| `source_bytes` | input length |
| `build_config` | the semantic build knobs (`no_section_text`, edge schema version/keys) |
| `build_config_digest` | `sha256:` of `build_config`, canonically encoded |

**No wall clock, host name or output path enters the identity.** Same source + same
configuration + same schema + same producer ⇒ same `build_id`. A changed source or a
meaningful configuration change ⇒ different `build_id`. Where the build was written
does not change it.

`manifest.artifact_set_digest` (`"as1:"…`) is the *output* counterpart: a digest over
the sorted `(filename, sha256)` pairs. A build whose inputs are identical but whose
bytes differ keeps its `build_id` and changes this.

Row-level lineage (`build_id`, `source_digest`) is carried on `sections.jsonl`,
`pages.jsonl` and `normative_units.jsonl` only — the three files Phase 2's boundary
uses for mixing detection. Everything else relies on the manifest digest table.

### Non-canonical execution metadata

`build_execution.json` is **not** a canonical artifact. It is excluded from the digest
table, from `artifact_set_digest`, and from every determinism comparison. It holds
`generated_at`, the absolute source/install/staging paths, the interpreter version,
the platform, and the identity of the build it replaced. Nothing downstream may read
it for semantics. `SOURCE_DATE_EPOCH` pins its timestamp if a reproducible-build
environment needs even that record fixed.

---

## 3. Artifact inventory and artifact digests

`manifest.artifacts` is a table keyed by filename. Every entry carries:
`filename`, `media_type`, `record_type`, `schema_id` (`phase1.<record_type>/phase1-v4`),
`required`, `record_count` (null where not meaningful), `size_bytes`, `sha256`,
`build_id`.

| filename | record type | container | required | canonical counts (2026-07-25) |
|---|---|---|---|---|
| `sections.jsonl` | section | jsonl | yes | 692 |
| `pages.jsonl` | page | jsonl | yes | 1 (synthetic) |
| `blocks.jsonl` | block | jsonl | yes | 5,960 |
| `source_units.jsonl` | source_unit | jsonl | yes | 1,033 |
| `figures.jsonl` | figure | jsonl | yes | 230 |
| `tables.jsonl` | table | jsonl | yes | 272 |
| `definitions.jsonl` | definition | jsonl | yes | 71 definitions + 81 abbreviations |
| `requirements_index.jsonl` | requirement | jsonl | yes | 1,631 |
| `normative_units.jsonl` | normative_unit | jsonl | yes | 1,624 |
| `nodes.jsonl` | node | jsonl | yes | 13,920 |
| `edges.jsonl` | edge | jsonl | yes | 31,758 |
| `artifact_catalog.json` | artifact_catalog | json object | yes | — |
| `reference_index.json` | reference_occurrence | json array | yes | 4,721 |
| `clause_reference_index.json` | clause_reference_occurrence | json array | yes | 1,322 |
| `knowledge_base.json` | knowledge_base | json object | yes | — |
| `validation_report.json` | validation_report | json object | yes | — |
| `manifest.json` | — | json object | yes | the index itself |
| `build_execution.json` | — | json object | **non-canonical** | excluded from digests |

**Write order** (this is what makes a complete digest table possible): record streams
→ knowledge base → digests recomputed from disk → Pass 3 gates → `validation_report.json`
→ its digest → `manifest.json` **last**. The manifest is not a member of its own
digest set; `artifact_set_digest` covers everything else, including the validation
report.

Changing one byte of any declared artifact makes `verify_output_dir()` and
`validate_phase1_input()` fail.

---

## 4. Output directory rules

* A build writes only into a clean staging directory (a sibling of the target, so the
  install is a same-filesystem rename).
* The staged directory is fully validated — gates *and* an independent
  `verify_output_dir()` that recomputes everything — before installation.
* Installation is one `os.rename`. There is no reachable partially-installed state.
* `--on-existing archive` (default) renames the previous build to `<root>.previous`
  (then `.previous.2`, …) and **never deletes it**. `replace` deletes, and is explicit
  opt-in. `fail` refuses.
* A failed build leaves the installed directory untouched and keeps its staging
  directory for inspection.
* An installed directory may contain **only** the declared artifacts plus
  `manifest.json` and `build_execution.json`. Anything else fails
  `no_undeclared_artifacts`.

---

## 5. Node types

`nodes.jsonl` (`node_type`, canonical counts):

| node_type | count | id form |
|---|---|---|
| `page` | 1 | `page:1` |
| `section` | 692 | `section:<clause_id>` |
| `block` | 5,960 | `block:<nnnnn>` |
| `source_unit` | 1,033 | `su:<discourse_role>:<sha256[:12]>` |
| `table` | 272 | `table:<block_id>` |
| `table_row` | 2,318 | `table:<block_id>:row:<i>` |
| `figure` | 230 | `figure:<block_id>` |
| `requirement` | 1,631 | `requirement:<V2G20-nnnn>` |
| `normative_unit` | 1,624 | `normative_unit:<V2G20-nnnn>` |
| `definition` | 71 | `definition:<clause_id>` |
| `abbreviation` | 81 | `abbreviation:<token>` |
| `unresolved_reference` | 7 | `unresolved:<expected_target_id>` |

`unresolved_reference` nodes are **non-authoritative by construction**:
`authority_status="unresolved"`, `is_source_derived=false`, `traversable=false`,
`citable=false`. They exist so the graph stays closed and the dangling-endpoint gate
can be strict over every namespace. They must never be quoted as evidence.

---

## 6. Edge fields

**Edge schema `phase1.edge/v1`.** Required keys, in this spelling, on every row:

```json
{"source": "<node_id>", "relation": "<name>", "target": "<node_id>"}
```

Optional per-relation properties: `definition_kind`, `reason`.

`src` / `rel` / `dst` are **rejected**, not translated. `manifest.edge_schema` declares
`version`, `keys`, `required` and `rejected_aliases`. Both endpoints of every edge
resolve to an emitted node (0 dangling endpoints, enforced by
`no_dangling_edge_endpoints`).

33 relations, canonical counts:

`appears_in_section` 230 · `conflicting_definition` 10 · `contains_abbreviation` 81 · `contains_block` 5,960 · `contains_definition` 71 · `contains_figure` 230 · `contains_source_unit` 1,033 · `contains_table` 272 · `continues_requirement` 633 · `defines_requirement` 1,630 · `encountered_artifact` 668 · `expands_to_definition` 21 · `has_alias_abbreviation` 21 · `has_block` 2,138 · `has_example` 5 · `has_normative_unit` 1,624 · `has_note` 627 · `has_row` 2,318 · `has_segment` 633 · `has_source_block` 596 · `has_subsection` 673 · `has_unresolved_association` 3 · `has_unresolved_continuation` 4 · `next_block` 5,959 · `next_source_unit` 374 · `referenced_by` 799 · `references_annex` 227 · `references_clause` 768 · `references_figure` 372 · `references_requirement` 799 · `references_table` 1,282 · `section_defines_requirement` 1,620 · `table_row_references_requirement` 77.

The relation vocabulary is **explicitly extensible**: Phase 1 may add relations within
`phase1-v4`. It may not rename or repurpose one.

---

## 7. Requirement occurrence roles and the section-association contract

### Occurrence roles (Pass 2, unchanged by Pass 3)

Roles are **disjoint on every artifact**:

* `requirement_defs` / `defines_requirements` — AUTHORITATIVE: the occurrence that
  *defines* the requirement. Owns the id.
* `requirement_refs` — AUTHORITATIVE: citation occurrences only. Never contains the
  record's own definition id.
* `requirement_ids_mentioned` — the compatibility union. **Non-authoritative for
  ownership.**

`role_status ∈ {defined, reference_only}`.
`definition_ownership ∈ {single_definition, reconciled_duplicate, unresolved_conflict, no_definition}`.
`definition_kind ∈ {prose, table_row, null}`.
`normative_completeness ∈ {single_block, assembled, table_row, duplicate_conflict, marker_only_unresolved}`.
`duplicate_class ∈ {none, identical, truncated_vs_complete, materially_conflicting}`.

### Section association (Pass 3)

Eight requirements are defined inside table rows and have no ordinary prose ownership.

> **Package D deleted a tier.** `phase1_text_unit` used to sit at precedence 3 — "the
> section of the retrieval unit containing the authoritative definition block". It
> reported 0 in every build ever made, and not because the corpus never needed it: the
> map it consulted was built as `{block_id: block.section_id}` and the candidate it
> backed up carries that same value, so precedence 1 had always already fired. An
> unreachable branch is a claim about robustness that no input can test, so it is gone
> rather than renamed. Every requirement record and normative unit exposes:

| field | meaning |
|---|---|
| `section_id` | the resolved section, or `null` |
| `section_source` | which precedence step resolved it |
| `section_association_rule` | 1–4, the same step as an integer |
| `section_association_reason` | human-readable justification |
| `source_artifact_id` | the Phase 1 artifact that owns the definition |
| `source_artifact_kind` | `block` \| `table_row` \| `null` |
| `ownership_status` | `owned` \| `unresolved_conflict` \| `no_definition` |
| `selected_definition_occurrence` | `{block_id, section_id, line_no, kind}` |

**Precedence** (`section_source` values):

1. `phase1_normative_unit` — the owning section of the assembled normative unit
   (prose definition + its ownership window). **1,612 requirements.**
2. `phase1_table_row` — the source section of the defining table row.
   **8 requirements:** `V2G20-463`, `V2G20-464`, `V2G20-467`, `V2G20-1412`,
   `V2G20-1618`, `V2G20-2203`, `V2G20-2204`, `V2G20-2205` — all `section:8.6.3.1`.
3. `phase1_documented_fallback` — the earliest *other DEFINING* occurrence that carries
   a section. **0 in the current corpus.**
4. `unresolved` — no defining occurrence resolves to a section. **11 requirements:**
   7 reference-only (`no_definition`) and 4 materially-conflicting duplicates
   (`unresolved_conflict`).

**A requirement's section is never inferred from a citation.** The resolver is only
ever handed the *definition* candidate list; rule 4 exhausts that same list and then
returns `unresolved`. A materially-conflicting duplicate resolves to no section at all
rather than picking one.

---

## 8. Row roles (tables)

Every parsed source `<tr>` receives exactly one disposition plus a `row_role_reason`:

| `row_role` | meaning | canonical count |
|---|---|---|
| `header` | a column-key row | 390 |
| `data` | emitted as a `table_row` node | 2,315 |
| `unresolved` | could not be classified; retained, flagged | 3 |
| `ignored` | deliberately dropped | 0 |

Total parsed rows 2,708, reconciled against an independently recomputed `<tr>` census
of the raw HTML. `header_resolution_status ∈ {mapped, positional, unresolved}`;
119 rows are positional. Fragment merging records `merge_status`, including
`ambiguous_fragment` for a fragment kept deliberately separate.

---

## 9. Authority status (references)

`reference_index.json` and the `unresolved_reference` nodes carry:

* `resolution_status ∈ {resolved, unresolved, waived, invalid}`
* `authority_status ∈ {source, unresolved}` — only `source` records may be cited
* `is_source_derived`, `traversable`, `citable` — all `false` on a placeholder
* `reason`, `classification_evidence`, `citation_context_sample`,
  `source_occurrence_ids`, `reference_count`

A placeholder may never occupy the id of a genuine node (gate:
`placeholders_do_not_shadow_nodes`).

---

## 10. NOTE / EXAMPLE and boilerplate roles

Every block carries `discourse_role` and `is_semantic_evidence`.

`discourse_role ∈ {normative, note, example, note_unresolved, boilerplate, caption, heading, table}`.
Only `normative` blocks belong to a requirement body.

* `note_role ∈ {marker, continuation, null}`; a continuation is attached only on
  positive per-pair evidence (`marker_only_note_body`, `mid_sentence_truncation`,
  `mid_sentence_truncation_across_artifact`), recorded in `note_boundary_evidence`.
  **5 continuations** in the corpus.
* `note_unresolved` / `unresolved_note_association` — an undecidable boundary. The
  block belongs to **neither** the normative body nor the NOTE. **4 in the corpus**,
  linked by `has_unresolved_continuation`.
* Boilerplate: `boilerplate_class ∈ {permission_notice, copyright_notice,
  running_header, page_number, publication_furniture}`. **38 blocks**, all with
  `is_semantic_evidence=false`. They are retained verbatim in `blocks.jsonl` (the
  containment layer stays lossless) and excluded from normative bodies, definiens,
  retrieval units and the citation index.

`is_semantic_evidence=false` means: retained, never quoted, cited, retrieved or
embedded.

---

## 11. Clause-reference occurrence classes

Clause-reference occurrence classes are enumerated below.

Every candidate — accepted and rejected — is recorded in `clause_reference_index.json`
with its `occurrence_id`, verbatim `matched_text`, `rule`, `status` and
`reference_class`. Edge count alone is never the evidence.

| `reference_class` | count | edge emitted |
|---|---|---|
| `internal_resolved` | 1,184 | yes (882 distinct edges, 215 targets) |
| `version_number` | 110 | no |
| `external_standard` | 12 | **no edge and no internal placeholder** |
| `internal_absent` | 9 | placeholder only |
| `measurement` | 5 | no |
| `object_identifier` | 1 | no |
| `malformed` | 1 | no |

A bare integer is a clause only with an explicit `clause`/`subclause`/`section`
keyword.

---

## 12. Definitions and abbreviations

* `term_status` — 70 of 71 `ok`.
* `definiens_status`, `entry_boundary_status`, `definition_status` — declared
  **structurally**, not by wording. `definition_status` counts: 65 `ok`,
  3 `entry_boundary_suspect`, 2 `definiens_missing`, 1 `definiens_merged_suspect`.
* Linking is exact match on `normalise_definition_key` (case fold, whitespace, OCR
  filler runs — **no fuzzy matching**) and is emitted only when the key resolves to
  exactly one definition.
* `link_status ∈ {resolved, ambiguous, no_matching_definition}` — 21 / 1 / 59.
  Ambiguity carries `candidate_definition_ids` and is never guessed.
* `expands_to_definition` (21) and the reverse `has_alias_abbreviation` (21) make the
  pair traversable in both directions.

---

## 13. Validation gates

`validation_report.json` carries **33 gates, all critical, all passing**: 24 from
Pass 1 / Pass 2 and 9 added by Pass 3:

| gate | what it recomputes |
|---|---|
| `source_digest_matches_input` | SHA-256 of the actual input file |
| `build_identity_consistent` | `content_build_id` from its declared inputs, and `build_config_digest` from `build_config` |
| `required_artifacts_present` | directory listing |
| `artifact_digests_match` | every artifact digest, read back **from disk** |
| `no_undeclared_or_mixed_build_artifacts` | directory listing, artifact `build_id`s, row-level lineage |
| `edge_schema_contract` | every edge row's keys, and the declared schema version |
| `requirement_ownership_path_valid` | every defined requirement's association block |
| `schema_version_supported` | the declared version against `SUPPORTED_SCHEMA_VERSIONS` |
| `canonical_artifacts_deterministic` | scans every canonical artifact for the staging path, the absolute source path, and `generated_at` |

No gate validates itself using the metadata it exists to check.

---

## 14. Declared residuals

These are **visible, enumerated and unresolved**. They are recorded in
`validation_report.json`; cite them, do not re-derive them, and do not treat the
affected records as semantically resolved.

| residual | count |
|---|---|
| F4a paragraph-append over-attribution (Pass-1 ownership semantics; **not reopened in Pass 3**) | 334 |
| Undecidable NOTE boundaries | 4 |
| Absent internal clause targets (`8.3.4.2.3`, `8.5.2.5`, `8.8`, `8.8.2`) | 4 targets / 9 occurrences |
| External-standard section citations | 6 targets / 12 occurrences |
| OCR-concatenated clause reference (`8.3.5.3.208.3.5.3.19`) | 1 |
| Abbreviations with no clause-3 definition | 59 |
| Ambiguous abbreviation (`EVSE` → 3.24 / 3.25) | 1 |
| Definition records with a declared anomaly (3.12, 3.13, 3.14, 3.28, 3.33, 3.34) | 6 |
| Unresolved table rows | 3 |
| Positional header row mappings | 119 |
| Ambiguous table fragments | recorded as `merge_status="ambiguous_fragment"` |
| Unresolved reference placeholders / invalid candidates | 6 / 1 (`Annex O`) |
| Requirements with no Phase-1 chunk (FSM-ref-only OCR gaps) | 5 |
| Source-absent OCR figures | recorded in `figures_without_number` |

---

## 15. What Phase 2 must do at the boundary

1. `validate_phase1_input(root)` — raises `Phase1ContractError` on an unsupported
   schema version, a missing artifact, a digest mismatch, a mixed build, missing
   lineage, a missing artifact digest table, an unsupported edge schema, a malformed
   line, an unknown `section_source`, or a missing edge endpoint.
2. Read edges only through `normalize_phase1_edge()`.
3. Read ownership from `section_id` / `section_source` / `ownership_status`, and
   citations from `requirement_refs`. Never from `requirement_ids_mentioned`.
4. Never re-parse the source markdown.
