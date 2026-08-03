# CLAUDE.md — project-level instructions

This is **research code, not production software**. It supports a thesis on GraphRAG over
a large technical specification. Optimise for logical correctness, retrieval completeness,
source traceability, inspectable intermediate outputs and reproducible experiments — not
for deployment concerns.

## State

```
Phase 1: implemented, complete, and validated
Phase 2: implemented, complete, enriched, verified, and validated
Phase 3: rewritten 2026-08-03. A B C D complete and validated on CPU (30/31 gates).
         E F implemented but NOT executed here: the embedding matrix needs one GPU
         job with a pinned model revision. phase3_complete = false.
Phase 4: not implemented, and blocked until phase3_complete = true
```

`phase4/` contains documentation only. It exists to establish the intended project
format; there is no Phase 4 code anywhere in the active tree.

Phase 3 STORES. Phase 4 RETRIEVES. Phase 3 contains no retriever, no fusion, no
reranker and no retrieval evaluation, and gates `P3-BND1..3` fail the build if one
appears — each with a planted-defect negative test, because a scanner that cannot
detect a planted violation proves nothing. The handoff contract is
`docs/PHASE4_INPUT_HANDOFF.md`, whose hard precondition is
`manifest.phase3_complete == true`.

## Rules

**Do not rerun expensive Phase 1 or Phase 2 pipelines without explicit instruction.**
Both are complete. `python -m phase2 --full` is a multi-hour run against a served 80B
model; nothing in ordinary work needs it. Reorganising paths is not a reason to rebuild.

**Do not use `archive/` as an implementation source.** It holds every previous
implementation, output, delivery package and research document. It is kept for provenance
and is read-only history. Nothing there is current, and pytest does not collect from it.

**Preserve stable IDs, source evidence, provenance and artifact identities.** Source-unit,
requirement, table, figure, section, node and edge ids are content-addressed and are
consumed downstream. `build_id` / `artifact_set_digest` values derive from inputs and
outputs respectively — never pin one as a literal in a test, and never "restore" an older
one.

**Do not promote raw relation proposals, unresolved candidates, or rejected claims into
accepted graph facts.** Only `fgh_effective_relations.jsonl` carries accepted Phase 2
semantic relations. `fgh_relation_proposals.jsonl` holds 6,063 candidates of which 116
publish; the rest are audit data. Rejected, unresolved, conflict and raw-response streams
are retained deliberately so the pipeline can be audited — retention is not acceptance.

**Unknown applicability is non-excluding.** A unit whose applicability is unknown must
still be retrievable for every mode. Filtering it out silently loses evidence.

**Absence of scope does not mean common applicability.** No signal is `UNRESOLVED`, never
auto-`COMMON`. Converting silence into "applies to everything" publishes a fact the source
never stated.

**Understand the active implementation and outputs before designing Phase 3.** Start with
`docs/PHASE3_INPUT_HANDOFF.md` and `phase2_output/fgh/manifest.json`.

**Prefer simple research-oriented code over unnecessary production abstractions.** No
`src/` layout, no service layer, no deployment package.

**Add tests for semantic or structural changes.** The suite in `tests/` is the contract.
Do not weaken an assertion to make a change pass.

## Layout and commands

| path | what |
|---|---|
| `phase1/` · `phase1_output/` | Phase 1 code and its final validated artifact set |
| `phase2/` · `phase2_output/{deterministic,full_run,fgh,reports}/` | Phase 2 code and outputs |
| `phase3/` · `phase3_output/` | Phase 3 code and its artifact set (13 canonical files) |
| `phase4/` | documentation only |
| `docs/PHASE4_INPUT_HANDOFF.md` | the Phase 3 → Phase 4 contract |
| `inputs/{message_sequence_diagram,tokenizer,reference}/` | the shared authoritative inputs |
| `tests/` | the one active suite |
| `config.yaml` · `settings.py` | the single configuration file and its single loader |
| `archive/` | history; never an implementation source |

```bash
python -m phase3 build-cpu         # Phase 3 A B C D            (~17 s, CPU only)
python -m phase3 build-embeddings  # Phase 3 E F                (GPU, pinned revision)
python -m phase3 finalize          # validate, then manifest + validation report
python -m phase3 validate          # READ-ONLY; writes nothing
python -m pytest tests -q          # the full suite
python -m phase2 --validate-only   # re-digest installed artifacts; builds nothing
python -m phase2 --preflight       # Pass 1 + readiness gate; no model
python -m phase1                   # REBUILD Phase 1 — only on explicit instruction
python -m phase2 --full            # the full LLM run — only on explicit instruction
```

Per-phase detail lives in `phase1/CLAUDE.md` and `phase2/CLAUDE.md`. Read the one for the
phase you are touching before you touch it — each records rules that look like style
preferences and are not.
