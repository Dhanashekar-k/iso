# CLAUDE.md — Phase 1

**Phase 1 is frozen and validated.** It is implemented, complete, and its output is the
final deliverable at `phase1_output/`.

## Responsibilities

Phase 1 owns document structure and is authoritative for it. It turns
`inputs/reference/iso_summaries.md` into a frozen, content-addressed set of typed records:
sections, blocks, source units, requirements, normative units, tables and rows, figures,
definitions, abbreviations, clause references, nodes and edges.

It uses **no LLM**, and no module that can reach a model is importable from it. Everything
here is deterministic.

## Paths

| | |
|---|---|
| input | `inputs/reference/iso_summaries.md` |
| output | `phase1_output/` |
| config | `config.yaml` → `phase1.input`, `phase1.output_root`, `phase1.no_section_text` |

## Entry points

```bash
python -m phase1                    # the complete build (~6 s) — only on explicit instruction
python -m pytest tests/phase1 -q    # the Phase 1 suite
```

`phase1/__main__.py` → `pipeline.MarkdownPhase1Builder.run()`.

## Important modules

`pipeline.py` (the build) · `parsing.py` (tokenise + classify) · `source_units.py` (the
canonical passage layer) · `validation.py` (44 gates) · `lineage.py` (identity, digests,
staging, atomic install, `verify_output_dir()`) · `docs/SCHEMA.md` (the record-level
contract).

## Identities

```
schema_version       phase1-v4
build_id             b1:e768ca805f0e1aeeb3f10403f1e5b1e0
artifact_set_digest  as1:eb60624facac427396210162c8efa245
source_digest        sha256:d82fbfb2e3ca41d4a507a9f3d5c1622629cb858e41233f62a6e335c645f87f8d
edge schema          phase1.edge/v1  (keys: source / relation / target)
```

**Preserve `schema_version = phase1-v4` unless an intentional migration is approved.**
Phase 2 keeps its own acceptance list (`ACCEPTED_PHASE1_SCHEMA_VERSIONS`) and rejects any
other version *before* extraction begins — deliberately, so the two can never drift
silently. `phase1-v2` and `phase1-v3` are rejected, not tolerated.

**Do not pin `b1:` or `as1:` as a literal anywhere.** They derive from the inputs and move
whenever the inputs legitimately move. Two determinism tests exist precisely so that the
property is checked instead of the number.

## Stable-ID requirements

- Source-unit identity is `su:<role>:<sha256(layer, role, section_id, text)[:12]>` — what
  it is and where it is, never when it was encountered. **Block ids are deliberately not
  in the digest.** They are encounter order; digesting them would move every later unit's
  id on an insertion.
- Requirement, table, table-row, figure, section and definition ids are content- and
  position-derived. Do not reintroduce an ordinal or an iteration counter into any of them.
- **Never iterate a set or dict literal in a `for` statement.** It makes output order
  depend on `PYTHONHASHSEED`, which produced a publication that was not reproducible across
  machines while every in-process check passed.

## Provenance requirements

- Every block carries `discourse_role` and `is_semantic_evidence`. A block with
  `is_semantic_evidence = false` is publication furniture: retained losslessly in
  `blocks.jsonl`, but never quoted, cited, retrieved or embedded.
- **Requirement roles are disjoint on every artifact.** `requirement_defs` /
  `defines_requirements` OWNS an id; `requirement_refs` only cites it; the two never
  overlap. `requirement_ids_mentioned` is the union and is **not** authoritative for
  ownership.
- A source unit never owns a requirement definition — `defines_requirements` is empty on
  every one by construction, because a requirement body is a typed record.
- Every requirement carries `section_id`, `section_source`, `section_association_rule`,
  `section_association_reason`, `source_artifact_id`, `source_artifact_kind`,
  `ownership_status`. The resolver is only ever handed the **definition** candidate list,
  so a section can never be read off a citation.
- Canonical artifact content is never build-location dependent: `lineage.logical_path()`
  normalises paths against the repository root, and `build_execution.json` — the one
  non-canonical file — is the only place an absolute path may appear.

## Validation requirements

- 44 gates, 39 critical, 0 failing. A new gate needs a **paired negative test** that proves
  it can fail; a gate that cannot fail is not a gate.
- The write order is the design: record streams → knowledge base → digest everything **by
  reading it back from disk** → gates → `validation_report.json` → its digest →
  `manifest.json` last → the non-canonical `build_execution.json` → an independent
  `verify_output_dir()` → install.
- Nothing is ever written into the installed output directory. Stage into a sibling,
  validate the complete result, install with one `os.rename`.

## What must not be changed casually

- **Heading recognition is by ISO clause pattern, not by `#` count.** The OCR emits 0–9
  hashes for real headings. Do not reintroduce a hash cap, a max clause depth, or hardcoded
  clause ids.
- A table, figure or paragraph boundary may start a new chunk but must **never** reset the
  active section. Only a real heading changes section scope.
- **Do not replace the evidence-based NOTE-continuation rule with an open "note is active"
  flag.** 68 corpus blocks directly follow a NOTE and only 5 are continuations; a flag
  absorbs all 68.
- A copyright **marker** is required to classify boilerplate. Matching `ISO <4 digits>`
  swallowed the clause-2 normative references; do not loosen it back.
- A bare integer is a clause reference only with an explicit `clause`/`subclause`/`section`
  keyword. An external-standard section reference gets no edge and no internal placeholder.
- The OCR sentence-repair count (16) is pinned **to the corpus digest**. It is a fact about
  one input, not a property of the code; as an unconditional pin it fails every synthetic
  fixture build.
- **Do not change output schemas without tests and an explicit migration plan.**
- **Do not regenerate Phase 1 merely because paths were reorganised.** The 2026-08-02
  restructure moved directories and rewrote imports; it changed no parsing rule, no schema
  and no record. The installed `phase1_output/` is still the authoritative build.

## How Phase 2 consumes Phase 1

Phase 2 reads `phase1_output/` through `phase2/structural.py::load_phase1` and the input
contract in `phase2/contracts.py`. The boundary is frozen:

- one edge schema, `phase1.edge/v1`; every row goes through the normaliser, which raises
  and names a legacy key rather than silently building an empty adjacency map;
- `ACCEPTED_PHASE1_SCHEMA_VERSIONS = ("phase1-v4",)`, checked before extraction begins;
- a missing build id or missing per-artifact digests is a hard failure, not a "gap";
- Phase 2 **never re-parses the markdown**. If you find yourself adding a parser to Phase
  2, you are on the wrong path.

One historical wart, left deliberately: `manifest.schema_doc` says `phase_1/SCHEMA.md`
while the document now ships at `phase1/docs/SCHEMA.md`. The manifest string is inside the
digested artifact set — changing it would move `artifact_set_digest` for a documentation
move. It stays.
