# Phase 2 — implementation notes

> Carried over from the implementation archive and path-corrected for the 2026-08-02
> repository restructure. It documents *how the code works*: family-selective execution,
> the config-key table and the module map.
>
> **Any run figure or artifact digest below is superseded by `phase2/README.md`**, which
> reports the completed run (9,206 stage records, 205,902 FGH records,
> `fghas1:546aa2c56c37b3262303f3dffd490f0b`). The numbers here predate it.

Builds a protocol graph over Phase 1's deterministic structure, then enriches it with a
language model whose every claim has to survive validation before it is published.

```bash
python -m phase2                  # build -> preflight -> enrichment -> publish
python -m phase2 --preflight      # stop after the readiness gate
python -m phase2 --inventory      # every packet, written to disk. No model.
python -m phase2 --pilot          # force the reviewed pilot for the LLM stage
python -m phase2 --full           # force the full LLM run (explicit opt-in)
python -m phase2 --full --probe   # the derived risk probe: ~37 calls
python -m phase2 --resume         # continue an interrupted run (the default)
python -m phase2 --no-resume      # ignore recorded responses, re-issue every call
python -m phase2 --validate-only  # verify what is installed; build nothing
python -m phase2 --progress       # where is a run up to? read-only, second shell
python -m phase2 --skip-build     # reuse the installed Pass-1 graph
python -m phase2 --families A,B   # plan and run only these families
```

## Family-selective execution, and why it exists

Only one model can be deployed at a time. The corpus is therefore covered by several
family-scoped runs that **accumulate in one run store**, and `--families` is how a run
says which slice it is doing.

```bash
# routine extraction under a 72B instruct model
python -m phase2 --skip-build --full --families \
  applicability_cue,definition_semantics,example_semantics,field_semantics,note_semantics,\
passage_enrichment,relation_generate,requirement_assertions,requirement_semantics,\
section_prose,stage_narrative,transition_semantics

# stop that model, start a larger one, do the hard families
python -m phase2 --skip-build --full --families table_semantics,figure_semantics,fsm_semantics

# verify coverage and publish, recomputing nothing that was accepted
python -m phase2 --skip-build --full
```

- Omitting `--families` selects **all 15**. They are derived from the planner registry
  rather than retyped. `relation_verify`, `canonical_adjudicate` and `targeted_reconcile`
  are not selectable: they have no planner, because their inputs do not exist until
  generation has returned.
- An unknown name is rejected before any work happens, and the error lists every valid one.
- The filter applies at **plan construction**, so a filtered preflight measures only the
  selected families and reports `selected total` against `full corpus total`.
- It applies identically to `--preflight`, `--probe`, `--full`, `--progress` and
  `--validate-only`.
- **A family-filtered run never publishes.** It covers part of the corpus, and publishing
  it would install an artifact set whose completeness claim is false. Run with no
  `--families` once the slices are done: it resumes everything accepted, issues only what
  is missing, and then publishes.
- An **accepted** result is never re-requested — not by a later family run, not by a model
  change, and not even by `--retry-dispositions accepted`. Recomputing accepted work is
  `--no-resume`, which is explicit and global.
- Every record carries `family`, `model_id`, `config_digest`, `request_digest` and
  `run_selection`, so a later run can always say which deployment produced what.

`--progress` answers "can I stop this model yet?": per family, how many planned calls have
a record, and which families are still outstanding.

With no mode flag the LLM stage does what `phase2.run.mode` says, and that defaults to
`pilot` — so an unqualified invocation can never start the expensive run by accident.

## Input

| | |
|---|---|
| `phase1_output/` | Phase 1's frozen output. Schema `phase1-v4` is the only accepted version, and it is checked **before** extraction begins |
| `inputs/message_sequence_diagram/` | four FSM files. **Authoritative for topology** — states, transitions and ordering come from here and the model may never invent or alter one |

## Output

**`phase2_output/deterministic/`** — the deterministic Pass-1 graph. 13,753 nodes / 17,840 edges, 65 gates
(62 critical), 0 failing. `p2b1:4dd0309243aa9e314823d6ac1ca36290`. Twelve canonical
artifacts plus `build_execution.json`, which is non-canonical.

**`phase2_output/deterministic/preflight/`** — the readiness measurement: `dry_run_manifest.json` (9,231
planned units → 9,243 requests), the context-length report, and `resolved_config.json`
with the provenance of every setting.

**`phase2_output/pilot/`** — the reviewed pilot's requests, responses and payload.

**`phase2_output/full_run/`** — the LLM run store. `records.jsonl` is the compact final
disposition per call and stays loadable whole; **`attempts.jsonl`** is the diagnostic
companion, one append-only entry per HTTP attempt carrying status, `finish_reason`,
prompt/completion tokens, the `max_tokens` actually requested, the complete final
`content`, whether a reasoning channel came back and how big it was, whether the JSON
parsed, and the validation error. It exists because "the model answered badly" and "the
model never finished answering" are different problems that looked identical without it.
Only the response side is recorded, so no credential can reach it.

**`phase2_output/fgh/`** — the **immutable, versioned publication**. 12,687 records across 19
streams, 7 gates, 0 failed. `fgh1:99ebf8175a5c21aa78015c159bcce86e` /
`fghas1:dda762b88ae7342c1f9cb7c7594cb183`. Start from its `manifest.json`: the
`field_semantics` block states what each stream means **and what it may not be used for**.

`phase2_output/deterministic/` is authoritative for deterministic structure. `phase2_output/fgh/` is
authoritative for validated semantics. `phase2_output/pilot/` is a **work directory**, not a
deliverable — its raw responses are model output that has not been through publication.

## Where the LLM is used, and what it may produce

| stage | what the model does | what it may NOT do |
|---|---|---|
| generation (16 families) | propose entity mentions, atomic assertions, structured conditions, applicability candidates, relation proposals, hierarchy candidates | contradict a deterministic value; state a claim without an exact verbatim quote and a source id |
| relation verification | judge one proposal in a **fresh request** with no generation reasoning, no other response and no prior verdict | see why the proposal was made |
| canonical adjudication | resolve a scoped-ambiguous mention that is load-bearing | resolve a mention nothing depends on — that stays unresolved and is published as such |
| targeted reconciliation | merge or mark-unresolved a group under one of six declared triggers | introduce a token that is not in the group's declared antecedents |

Everything else is deterministic. Pass 1 has no LLM module importable from it at all.

## Config options

| key | meaning |
|---|---|
| `phase2.phase1_root` / `fsm_dir` / `output_root` / `run_root` | the four roots |
| `phase2.run.mode` | `pilot` (default) or `full` |
| `phase2.llm.transport` | `http` a served endpoint · `file` packets and answers over a directory, for a model with no network route to this process · `mock` tests only |
| `phase2.llm.endpoint` / `model` / `concurrency` / `timeout_seconds` / `max_retries` | the deployment |
| `phase2.llm.temperature` / `top_p` / `seed` | sent **explicitly** on every request. Qwen2.5's own generation config defaults to 0.7 / 0.8, which would make the pass irreproducible |
| `phase2.llm.max_context_tokens` / `max_input_tokens` / `max_output_tokens` / `context_safety_margin_tokens` | the ceiling actually enforced is `min(max_input_tokens, max_context − output − margin)` = 9,216 |
| `phase2.llm.family_max_output_tokens` | the output reservation PER FAMILY. A `table_semantics` answer is one item per table row; an `applicability_cue` answer is a handful of dimensions. A family absent here uses `max_output_tokens`. The reservation is both what the request asks for and what the input ceiling is measured against; preflight prints both columns. Changing one moves the config digest |
| `phase2.chunking.*` | per-source-type split policy |
| `phase2.enabled_families` | 18 families. Removing one **requires** an entry in `disabled_family_reasons` — the config validator refuses a silently disabled family |
| `phase2.model_roles.{generator,verifier,adjudicator,reconciler}` | four roles, four contracts. `model: null` inherits `phase2.llm.model` |
| `phase2.fgh.canonicalisation.*` | adjudicate only load-bearing ambiguity; candidate cap; recurrence threshold |
| `phase2.fgh.relations.require_verifier_verdict` | fail closed. A proposal with no joined verdict is not published |
| `phase2.fgh.reconciliation.triggers` | the six declared reasons a reconciliation call may be made |
| `phase2.fgh.pilot.per_family` | a **cap**, not a sample rate. The pilot is small so a human can read every call |
| `phase2.fgh.resume.*` | a transport failure is never reused as an answer; a schema failure is |

## Internal stages

| file | responsibility |
|---|---|
| `contracts.py` | the deterministic closed vocabularies, relation table, source-derived vocabulary |
| `schemas.py` | the model-facing contracts: item shapes, response schemas, the three evidence zones |
| `prompts.py` | the 18 families, packet dataclasses, the renderer and the §5.10 packet identity |
| `structural.py` | the input contract, FSM contract, protocol model, applicability, the Pass-1 builder, output lineage |
| `config.py` | resolved configuration |
| `packets.py` | packet construction, splitting, token measurement, the work plan and its source-unit accounting |
| `validation.py` | the Pass-1 gates and item-level output validation |
| `semantics.py` | canonicalisation, relation generate/verify, reconciliation, hierarchy |
| `enrichment.py` | transport, dispositions, the executor, the accepted/quarantine/conflict overlay |
| `publication.py` | the immutable artifact set |
| `pipeline.py` | the stages, in order |
| `replay.py` | an offline diagnostic. Not part of the pipeline and unable to reach a model |

## Resume

`records.jsonl` is append-only and keyed by `(call_id, request_digest)`. **Re-running the
same command IS the resume** — `--resume` is the default and exists only so you can say
so. `--no-resume` re-issues every call.

A `transport_failure` and the file transport's `response_not_yet_provided` are never
reused as answers. A prompt, schema or contract change bumps `PROMPT_CONTRACT_VERSION` or
the family version, which changes the request digest, which invalidates the stale
response — that is the mechanism, and it is derived at emission rather than re-typed.

## Validate

```bash
python -m phase2 --preflight      # non-zero exit means unsafe to run
python -m phase2 --validate-only  # re-digest what is installed, recompute the set digest
python -m pytest tests/phase2 -q
```

`--validate-only` re-reads every published artifact from disk and recomputes the
artifact-set digest. That is the check that would have caught the `PYTHONHASHSEED`
ordering defect had it been run on a second machine, and it is why it exists as a mode.

## Rules that are not negotiable

1. Phase 1 is authoritative for source structure. Phase 2 never re-parses the markdown.
2. LLM output is non-authoritative until validated. A model may not contradict a
   deterministic value — a disagreement is a recorded conflict, never a correction.
3. FSM topology is authoritative. Guards, actions and branch meaning may be extracted; a
   state or a transition may not be invented or altered.
4. Relation generation and verification are **separate calls**. Acceptance needs an
   independent verification in a fresh request that sees no generation reasoning.
5. Summaries and narratives are routing metadata, not ISO evidence. They can never satisfy
   a citation.
6. No silent truncation, sampling or lost records. An oversized unit splits on its own
   structural seams with recorded provenance, or is declared `BLOCKED_OVERSIZED_INPUT`.
   Losslessness is proved by reconstruction before a split is returned.
7. Every planned call gets exactly one PRIMARY terminal disposition, and `planned` comes
   from the dry-run manifest — not from `len(records)`, which closes trivially even when
   calls are lost.
8. Size enforcement is **token** based, on the complete rendered request. Real packets run
   as dense as 2.91 chars/token, so a character ceiling is not a ceiling.
9. CONTEXT never grounds anything. A CONTEXT-only mention is published and never promoted,
   and `mention_is_probeable` is the one definition of that, read by the queue, the report
   and the apply step — so the gate holds even when the queue is bypassed.
10. Never iterate a set or dict literal in a `for` statement in `semantics.py`. It made the
    publication order-dependent on `PYTHONHASHSEED`. An AST test refuses one.
