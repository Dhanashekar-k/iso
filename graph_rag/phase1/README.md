# Phase 1 — deterministic structural build

**Status: implemented, complete and validated. Frozen at schema `phase1-v4`.**

## Purpose

Turns the stitched, OCR'd ISO 15118-20 markdown into a frozen, content-addressed set of
typed records. Phase 1 owns document structure and is authoritative for it: Phase 2
consumes `phase1_output/` and never re-parses the markdown. There is no second parser.

Phase 1 uses **no LLM**. Nothing here is probabilistic, and no module that can reach a
model is importable from it.

## Authoritative inputs

| | |
|---|---|
| `inputs/reference/iso_summaries.md` | the authoritative source, read directly — no pre-processing, patching or normalisation step, and none should be reintroduced |
| digest | `sha256:d82fbfb2e3ca41d4a507a9f3d5c1622629cb858e41233f62a6e335c645f87f8d`, 2,242,245 bytes |

If the input is replaced, the new file is authoritative as-is: rebuild and let
`source_digest` and `build_id` move with it.

## Entry command

```bash
python -m phase1                       # the complete pipeline, ~6 s
python -m phase1 --config other.yaml   # a different configuration
```

Everything comes from `config.yaml` (`phase1.input`, `phase1.output_root`,
`phase1.no_section_text`) unless a flag overrides it. `--input` / `--output-root` override
the two paths; `--no-gate` suppresses the non-zero exit on a failing critical gate;
`--on-existing archive|replace|fail` decides what happens when the output directory
already holds a build (`archive` is the default and never deletes).

## Main processing flow

`MarkdownPhase1Builder.run()` in `pipeline.py` is the whole pipeline, in order:

1. **tokenise** (`parsing.py`) — blocks, headings, tables, figures. Heading recognition is
   by ISO clause pattern, **not** by `#` count: the OCR emits 0–9 hashes for real
   headings. A table, figure or paragraph boundary may start a new chunk but must never
   reset the active section.
2. **classify** (`parsing.py`) — `discourse_role` and `is_semantic_evidence` on every
   block. Informative and normative text are disjoint populations; a block joins an open
   NOTE only on positive per-pair evidence, and an undecidable case becomes
   `note_unresolved` and belongs to neither.
3. **assign sections** — only a real heading changes section scope.
4. **build typed records** — requirements, tables and rows, figures, definitions,
   abbreviations, clause references.
5. **source units** (`source_units.py`) — 16 calibrated OCR sentence repairs, then whole
   prose runs.
6. **gates** (`validation.py`) — 44 of them, 39 critical.
7. **write, digest, install** (`lineage.py`) — record streams, then the knowledge base,
   then digest everything **by reading it back from disk**, then the validation report,
   then `manifest.json` last so its artifact table can cover the validation report.

## Important modules

| file | responsibility |
|---|---|
| `pipeline.py` | `MarkdownPhase1Builder` — the whole build, stage by stage |
| `parsing.py` | tokenisation, heading/table/figure recognition, discourse-role classification |
| `source_units.py` | the canonical passage layer: OCR sentence repair, prose runs, unit identity |
| `validation.py` | the 44 gates and the validation report |
| `lineage.py` | frozen constants, artifact spec table, digests, build identity, staging and atomic install, `verify_output_dir()` |
| `docs/SCHEMA.md` | the record-level contract — read it before writing any consumer |

## Output — `phase1_output/`, 18 files

Seventeen are **canonical**. One, `build_execution.json`, is explicitly **not**: it records
wall-clock time, host and absolute paths, is excluded from the digest set, and must never
be read for semantics.

| stream | what it is |
|---|---|
| `blocks.jsonl` | the lossless containment layer — every source block, including the 38 that are publication furniture |
| `source_units.jsonl` | **the canonical passage layer.** One discourse role, whole runs, no overlap with any typed record |
| `sections.jsonl` | 692 sections with `parent_clause_id`, `ancestor_clause_ids`, `ancestor_path` |
| `normative_units.jsonl` | 1,624 requirement bodies |
| `requirements_index.jsonl` | 1,631 requirements; 1,624 defined, 7 reference-only |
| `tables.jsonl` / `table_rows.jsonl` | 272 logical tables, 2,318 row nodes, every parsed `<tr>` accounted for |
| `figures.jsonl` | 230 figures |
| `definitions.jsonl` | 71 definitions, 81 abbreviations |
| `clause_reference_index.json` | every clause-reference candidate, accepted **or rejected**, with its rule and disposition |
| `edges.jsonl` / `nodes.jsonl` | 13,920 nodes / 31,758 edges, 0 dangling endpoints |
| `knowledge_base.json` | the assembled KB |
| `validation_report.json` | 44 gates, 39 critical, 0 failing — and every declared unresolved limitation |
| `manifest.json` | written **last** |

## Stable identifiers

- A source unit is `su:<role>:<sha256(layer, role, section_id, text)[:12]>` — what it is
  and where it is, never when it was encountered. **Block ids are deliberately not in the
  digest**: they are encounter order, so digesting them would move every later unit's id
  on an insertion. Measured: 0 collisions over 1,033 units.
- Requirement, table, table-row, figure, section and definition ids are likewise derived
  from content and position, not from iteration order.
- One edge schema, `phase1.edge/v1`, keys `source` / `relation` / `target`.

## Build identity

```
build_id = "b1:" + sha256({schema_version, producer_version, source_digest, build_config_digest})[:32]
```

No wall clock, no host, no output path. `artifact_set_digest` (`as1:`) is the output
counterpart. Two builds of the same input from different directories and different
checkouts are byte-identical in every canonical artifact.

Current identity: `phase1-v4` · `b1:e768ca805f0e1aeeb3f10403f1e5b1e0` ·
`as1:eb60624facac427396210162c8efa245` · validation passed.

**Do not pin a `b1:` or `as1:` value in a test.** Both derive from the inputs and move
whenever the inputs legitimately move.

## Atomicity

**Nothing is ever written into the installed output directory.** A build stages into a
sibling directory, validates the complete result, and installs with one `os.rename`. A
failed or interrupted build leaves the installed directory byte-identical and keeps its
staging directory for inspection. There is no resume and none is needed — the build takes
about six seconds and is atomic.

## Validation

```bash
python -m pytest tests/phase1 -q
```

Or read `phase1_output/validation_report.json`, which also enumerates every **declared**
unresolved limitation — 4 undecidable NOTE boundaries, 4 absent internal clause targets,
59 abbreviations with no clause-3 definition, 5 requirements with no chunk, and the rest.
Cite those; do not re-derive them.

## Frozen status

Phase 1 is complete and should not be casually modified. It is the structural authority
for everything downstream; a change here moves `build_id`, moves `artifact_set_digest`,
invalidates `phase2_output/` and would require the whole Phase 2 LLM run again. See
`CLAUDE.md` in this directory for the rules that must not be relaxed.
