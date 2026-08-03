# CLAUDE.md — Phase 2

**Phase 2 is complete and validated.** Deterministic build, full LLM enrichment,
verification, adjudication, reconciliation and publication have all been executed. The
result is installed at `phase2_output/`.

## Responsibilities

Build a protocol graph over Phase 1's deterministic structure, enrich it with a language
model, and publish only what survived validation. A model may propose; only the pipeline
may accept.

## Paths

| | |
|---|---|
| inputs | `phase1_output/` · `inputs/message_sequence_diagram/` · `inputs/tokenizer/` |
| deterministic output | `phase2_output/deterministic/` |
| completed LLM run store | `phase2_output/full_run/` |
| publication | `phase2_output/fgh/` |
| run reports | `phase2_output/reports/` |
| config | `config.yaml` → `phase2.*` |

Config keys: `phase2.phase1_root` / `fsm_dir` / `output_root` / `run_root`,
`phase2.run.mode`, `phase2.llm.*`, `phase2.chunking.*`, `phase2.enabled_families`,
`phase2.model_roles.*`, `phase2.fgh.*`. A path in `config.yaml` resolves against the config
file's directory (the repository root); a CLI path resolves against the working directory.

## Entry points

```bash
python -m phase2 --preflight      # Pass 1 + readiness gate. No model. Non-zero exit = unsafe
python -m phase2 --validate-only  # verify installed artifacts. Builds nothing, calls nothing
python -m phase2 --inventory      # write every packet to disk. No model
python -m phase2 --progress       # read-only, safe from a second shell during a run
python -m phase2 --full           # THE FULL LLM RUN — documentation only; see below
python -m pytest tests/phase2 -q
```

`phase2/__main__.py` → `pipeline.py`. `scope_repair.py` has its own small CLI.

## Do not restart the full LLM run without explicit instruction

`python -m phase2 --full` needs a served endpoint (`phase2.llm.endpoint`, default
`http://localhost:8000/v1`) and is a multi-hour deployment of
`Qwen/Qwen3-Next-80B-A3B-Instruct` across 8×H100 via `scripts/vllm_serve.sbatch`. It is
listed here so the command is documented, not so it is run. The run is finished; its
records are in `phase2_output/full_run/`.

Two deployment facts that cost real time and are easy to repeat:

- **The model must be an INSTRUCT variant, not Thinking.** A Qwen3 `*-Thinking-*` model
  emits a reasoning block before its answer and `validate_output` calls `json.loads` on the
  message content with no `<think>` stripping, so every call returns
  `parsing_failure: invalid_json`.
- **`phase2.llm.model` must equal the `id` returned by the server's `/v1/models`**, and
  `max_context_tokens` must be ≤ the server's `--max-model-len`. A mismatch is a 4xx on
  every request for the whole run.

## Current frozen run identity

```
Pass-1 build id          p2b1:4dd0309243aa9e314823d6ac1ca36290
Pass-1 artifact set      p2as1:bb148242920276434547551e8ea947ae   (65 gates, 62 critical, 0 failing)
fgh_build_id             fgh1:1aefcf8b64acdbceaba78d655841b7a0
fgh_artifact_set_digest  fghas1:546aa2c56c37b3262303f3dffd490f0b
stage records            9,206   (8,368 enrichment · 199 verify · 142 adjudicate · 497 reconcile)
effective relations      116
FGH records / streams    205,902 / 19   ·  24 artifacts  ·  7/7 gates
```

`fgh_build_id` derives from the semantic INPUTS; `fgh_artifact_set_digest` from the
OUTPUTS. Neither contains a wall clock, a host name or an output path. **Do not pin either
as a literal in a test.**

## LLM model and tokenizer assumptions

- Model `Qwen/Qwen3-Next-80B-A3B-Instruct`, `max_context_tokens` 24,000,
  `max_input_tokens` 16,384, per-family output reservations in `config.yaml`.
- `temperature` / `top_p` / `seed` are sent **explicitly** on every request. Relying on the
  model repository's generation config would make the pass irreproducible.
- Size enforcement is **token** based on the complete rendered request, measured with the
  vendored exact tokenizer in `inputs/tokenizer/`. Never a character ratio — real packets
  run as dense as 2.91 chars/token. A hardcoded character allowance once blocked three
  `table_semantics` packets that fit the real window with 4k to spare.
- Four model roles — generator, verifier, adjudicator, reconciler — stay separately
  configurable even when they resolve to the same deployment. The point of verification and
  adjudication is a second, uninformed judgement, and "same model, same prompt, same
  reasoning" is not one.

## Raw-output immutability

`phase2_output/full_run/` is **evidence**. `records.jsonl`, `attempts.jsonl`, the packets
and the completed-run records are append-only history of what was asked and what came back.
Do not rewrite, re-sort, prune or "clean" them. `records.jsonl` is keyed by
`(call_id, request_digest)`; re-running the same command IS the resume. A
`transport_failure` and the file transport's `response_not_yet_provided` are never reused
as answers.

Only the response side is recorded, so no credential can reach the store — keep it that
way.

## Applicability rules

- **Unknown applicability remains non-excluding.** A unit with unknown applicability must
  still be retrievable for every mode.
- **No-scope evidence must not be converted into common applicability.** No signal is
  `UNRESOLVED`. Nothing defaults to `COMMON`; that is a critical gate.
- `not_computed` ≠ `unknown`. *unknown* = evaluated, source silent. *not_computed* = this
  pass did not evaluate it.
- Applicability matches **structure only** — FSM membership, section title, ancestor title,
  table caption, or the record's own source identifier. Free prose is never matched; a
  prose signal is deferred as an unresolved record with the verbatim sentence, no value and
  no edge.
- `mode` is deterministic, open-domain and authoritative. `transfer_family` is a
  **projection** of the resolved `mode`, never of the raw candidates; a projection can only
  narrow. An inadmissible token is refused with a reason, never translated.

## Relation-verification rules

- Generation and verification are **separate calls**. The verifier's request carries no
  generation reasoning, no candidate-discovery explanation, no other model response and no
  prior verdict.
- **Fail closed.** A proposal with no joined verifier verdict is not published, and
  `Phase2Config.validate` refuses a configuration that would change that. An orphan verdict
  is reported, not ignored.
- **Only `effective_relations` are accepted Phase 2 semantic graph relations.** Raw
  `relation_proposals` are candidates: 6,063 proposals, 116 published.
- Full edge identity is `(src, relation, dst, direction, source_unit, evidence_digest)`.
  `merge_support` keeps every occurrence, refuting support in its own list.

## FGH publication rules

- Staging → digest **by reading back from disk** → validate → manifest last → one
  `os.rename`. A failed publication installs nothing.
- **Preserve relation-publication accounting invariants.** Every planned call gets exactly
  one PRIMARY terminal disposition, and `planned` comes from the dry-run manifest, not from
  `len(records)` — which closes trivially even when calls are lost. The five abstention
  reasons are a SECONDARY dimension and are never summed as primary dispositions.
- **Rejected, unresolved and conflict items are retained, not dropped.** Retention is a
  gate, not a courtesy — and it is not acceptance.
- A family-filtered run never publishes: it covers part of the corpus and its completeness
  claim would be false.
- **Preserve output artifacts and digests.** Re-publishing to "tidy" the tree changes
  `fgh_artifact_set_digest` and invalidates every downstream reference.
- **Never iterate a set or dict literal in a `for` statement in `semantics.py`.** It made
  the publication order-dependent on `PYTHONHASHSEED` — 25 of 26 artifacts byte-identical
  across machines and one differing only in ORDER, with the same build id. An AST test
  refuses one, with a paired negative.

## Other rules that are not negotiable

1. Phase 1 is authoritative for source structure. Phase 2 never re-parses the markdown.
2. LLM output is non-authoritative until validated. A model may not contradict a
   deterministic value — a disagreement is a recorded conflict, never a correction.
3. FSM topology is authoritative. Guards, actions and branch meaning may be extracted; a
   state or transition may not be invented or altered.
4. Summaries and narratives are routing metadata, not ISO evidence. They can never satisfy
   a citation.
5. No silent truncation, sampling or lost records. Table rows are preserved completely —
   never sampled, first-N'd, batched away or replaced by a summary.
6. **CONTEXT never grounds anything.** A CONTEXT-only mention is published and never
   promoted. `mention_is_probeable` is the one definition of that, read by the adjudication
   queue, the report and the apply step, so the gate holds even when the queue is bypassed.
7. A prompt, schema or contract change requires a version bump and a cache-key change.
   `PROMPT_CONTRACT_VERSION` and the family `version` are derived at emission, never
   re-typed as a literal.
8. A family disabled without a recorded reason is a bug; the config validator refuses it.
9. Replace a count literal with a derivation. A number that must be retyped when a contract
   legitimately changes is a number the code should compute.

## How Phase 3 should consume Phase 2

Read `docs/PHASE3_INPUT_HANDOFF.md`, then `phase2_output/fgh/manifest.json`, whose
`field_semantics` block states what each stream means and what it may not be used for.

In one line: `phase1_output/` for structure, `phase2_output/deterministic/` for the
protocol graph, `phase2_output/fgh/fgh_effective_relations.jsonl` for accepted semantic
relations, and everything else in `fgh/` for evidence and audit — **not** for facts.

**Do not modify Phase 1 or Phase 2 merely to simplify Phase 3.**
