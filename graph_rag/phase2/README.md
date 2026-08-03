# Phase 2 — the semantic layer

**Status: implemented, complete, enriched, verified and validated.** The full LLM run has
been executed and published; `phase2_output/fgh/` is the immutable result Phase 3 consumes.

## Purpose

Builds a protocol graph over Phase 1's deterministic structure, then enriches it with a
language model whose every claim has to survive validation before it is published. A model
may propose; only the pipeline may accept.

## Entry command

```bash
python -m phase2                  # build -> preflight -> enrichment -> publish
python -m phase2 --preflight      # stop after the readiness gate. No model.
python -m phase2 --inventory      # every packet, written to disk. No model.
python -m phase2 --validate-only  # verify what is installed; build nothing
python -m phase2 --progress       # where is a run up to? read-only, second shell
python -m phase2 --pilot          # force the reviewed pilot for the LLM stage
python -m phase2 --full           # force the full LLM run (explicit opt-in)
python -m phase2 --families A,B   # plan and run only these families
```

With no mode flag the LLM stage does what `phase2.run.mode` says, and that defaults to
`pilot` — so an unqualified invocation can never start the expensive run by accident.

## Inputs

| | |
|---|---|
| `phase1_output/` | Phase 1's frozen output. Schema `phase1-v4` is the only accepted version, checked **before** extraction begins |
| `inputs/message_sequence_diagram/` | four FSM files. **Authoritative for topology** — states, transitions and ordering come from here and the model may never invent or alter one |
| `inputs/tokenizer/` | the vendored exact tokenizer assets; size enforcement is measured with them, never with a character ratio |

## Deterministic Phase 2 build (Pass 1)

No LLM is importable from it. It produces the protocol model: entities, mode routes,
stages, structural edges, dependency chains, retrieval units, unresolved records,
applicability resolution and the relation-coverage report.

`phase2_output/deterministic/` · `p2b1:4dd0309243aa9e314823d6ac1ca36290` ·
`p2as1:bb148242920276434547551e8ea947ae` · schema `phase2-p1` · **65 gates, 62 critical,
0 failing**. Twelve canonical artifacts plus `build_execution.json`, which is
non-canonical. `preflight/` holds `dry_run_manifest.json`, the context-length report and
`resolved_config.json` with the provenance of every setting.

## Prompt families

**Eighteen** declared families. Fifteen are planned from the inputs; three
(`relation_verify`, `canonical_adjudicate`, `targeted_reconcile`) are record-driven,
because their inputs do not exist until generation has returned, and are reported as
projections rather than summed into the planned total.

```
applicability_cue        definition_semantics     example_semantics
field_semantics          figure_semantics         fsm_semantics
note_semantics           passage_enrichment       relation_generate
requirement_assertions   requirement_semantics    section_prose
stage_narrative          table_semantics          transition_semantics
relation_verify          canonical_adjudicate     targeted_reconcile
```

`phase2/schemas.py` holds the shared item shapes (entity mention, atomic assertion,
structured condition, applicability candidate, relation proposal, hierarchy candidate).
Sharing a shape is not sharing a prompt — every family keeps its own task, system prompt
and instruction. Actor, action, object, concept and both the applicability dimension key
and its value are **open strings**; only vocabularies the pipeline itself owns are closed.
A NOTE cannot become an obligation three ways over: the prompt says so, the validator
enforces the authority-modality domain per item, and the three non-normative families have
no field that can carry a modality at all.

## LLM enrichment

Enforcement is **token** based, on the complete rendered request — system + user + schema
+ evidence packet + chat-template overhead — measured with the exact tokenizer. Real
packets run as dense as 2.91 chars/token, so a character ceiling is not a ceiling.
Per-family output reservations mean the enforced input ceiling is
`min(max_input_tokens, max_context − family_output_reservation − margin)`.

Evidence lives in three zones and one resolver decides them: **PRIMARY** = the unit ·
**LINKED** = explicit links and FSM authority · **CONTEXT** = ancestry, neighbours,
derived text, candidates, metadata. **CONTEXT grounds nothing, ever.** The renderer labels
zones from the same module the validator grounds from, so the packet the model sees and
the rule the validator enforces cannot drift.

No silent truncation, sampling or lost records. An oversized unit splits on its own
structural seams with recorded provenance — losslessness proved by reconstruction before
the split is returned — or is declared `BLOCKED_OVERSIZED_INPUT`.

## Applicability resolution

Multi-dimensional and evidence-based, each dimension with provenance quotes. `mode` is
deterministic, open-domain, derived from the FSM files and authoritative; `transfer_family`
is a **projection** of the resolved `mode` onto a declared `{AC, DC, WPT}` domain, and an
inadmissible token is refused with a reason, never translated. Applicability matches
**structure only** — FSM membership, section title, ancestor title, table caption, or the
record's own source identifier. Free prose is never matched; a prose signal is deferred as
an unresolved record carrying the verbatim sentence, with no value and no edge.

**No signal is `UNRESOLVED`, never auto-`COMMON`.** `not_computed` is a distinct status
from `unknown`: *unknown* means evaluated and the source was silent; *not_computed* means
this pass did not evaluate it.

## Relation generation and verification

**Separate calls.** A generated relation is a *proposal*. Acceptance needs an independent
verification in a **fresh request** that sees no generation reasoning, no candidate
discovery, no other model response and no prior verdict — plus exact evidence, valid
canonical endpoints, a legal endpoint-type pair, correct direction and deterministic
post-validation.

Joining fails closed: a proposal with no joined verifier verdict is **not published**, and
the config validator refuses a configuration that would change that. An orphan verdict is
reported, not ignored.

## Canonical adjudication

Canonicalisation is deterministic first — exact canonical, then exact attested alias, then
orthographic variant, then the global candidate set, then `scoped_ambiguous` /
`no_candidate`. **No fuzzy matching and no curated dictionary**; the registry is derived
from Phase 1 records and Pass-1 nodes and is published as `fuzzy_matching_used: false`.
Only the residue reaches a model, and only when the mention is **load-bearing**. A mention
nothing depends on stays unresolved and is published as such — never resolved arbitrarily.

## Targeted reconciliation

Deterministic reconciliation runs first, on exact content fingerprints — no threshold,
nothing to calibrate. A semantic call is made only for one of six declared triggers. The
no-new-claim gate is strict on purpose: every token of a reconciled item must appear in its
declared antecedents, because a reconciler runs *after* validation and anything it invents
is unvalidated by construction. A failed reconciliation costs a call, never an item — the
group stays unresolved carrying every antecedent.

## FGH publication

Staging → digesting **by reading back from disk** → validating → manifest last → one
`os.rename`. A failed publication installs nothing.

## The completed run

| | |
|---|---|
| enrichment calls | **8,368** |
| relation-verification calls | **199** |
| canonical-adjudication calls | **142** |
| targeted-reconciliation calls | **497** |
| **total stage records** | **9,206** |
| publication-ready effective relations | **116** |
| FGH records | **205,902** |
| streams written | **19/19** |
| publication gates passed | **7/7** |

```
fgh_build_id             fgh1:1aefcf8b64acdbceaba78d655841b7a0
fgh_artifact_set_digest  fghas1:546aa2c56c37b3262303f3dffd490f0b
```

Dispositions across the 9,206 records: 4,875 `accepted_partial`, 1,991 `accepted`, 1,983
`expected_abstention`, 297 `semantic_rejection`, 35 `parsing_failure`, 18 `schema_failure`,
4 `transport_failure`, 2 `grounding_failure`, 1 `quarantined`.

## Output paths

| path | what it is |
|---|---|
| `phase2_output/deterministic/` | the Pass-1 protocol graph. Authoritative for deterministic structure |
| `phase2_output/full_run/` | the completed LLM run store. `records.jsonl` is the compact final disposition per call; `attempts.jsonl` is the per-HTTP-attempt diagnostic companion. Only the response side is recorded, so no credential can reach it |
| `phase2_output/fgh/` | the **immutable, versioned publication**. Authoritative for validated semantics. 24 artifacts, 19 record streams |
| `phase2_output/reports/` | the run reports for this run: the clean-probe and 80B repair reports, the output inventory, the sampled failure analysis, the hierarchy-and-scope audit |

Start any consumer from `phase2_output/fgh/manifest.json`: its `field_semantics` block
states what each stream means **and what it may not be used for**.

## Modules

| file | responsibility |
|---|---|
| `contracts.py` | the deterministic closed vocabularies, relation table, source-derived vocabulary |
| `schemas.py` | the model-facing contracts: item shapes, response schemas, the three evidence zones |
| `prompts.py` | the 18 families, packet dataclasses, the renderer, the packet identity |
| `structural.py` | the input contract, FSM contract, protocol model, applicability, the Pass-1 builder, output lineage |
| `config.py` | resolved configuration |
| `packets.py` | packet construction, splitting, token measurement, the work plan and its source-unit accounting |
| `validation.py` | the Pass-1 gates and item-level output validation |
| `semantics.py` | canonicalisation, relation generate/verify, reconciliation, hierarchy |
| `enrichment.py` | transport, dispositions, the executor, the accepted/quarantine/conflict overlay |
| `publication.py` | the immutable artifact set |
| `scope_inheritance.py` / `scope_repair.py` | structural scope resolution and the repair pass over units a run left without one |
| `pipeline.py` | the stages, in order |
| `replay.py` | an offline diagnostic. Not part of the pipeline and unable to reach a model |
| `progress.py` | the live and after-the-fact progress reporter |
| `scripts/vllm_serve.sbatch` | the serving job for the deployment the run used |

## Validation

```bash
python -m phase2 --validate-only    # re-digest what is installed; recompute the set digest
python -m pytest tests/phase2 -q
```

Expected:

```
pass-1 output   : phase2_output/deterministic
  checks         : 14/14  problems=[]
published FGH   : phase2_output/fgh
  artifacts      : 24, mismatches=0
  declared       : fghas1:546aa2c56c37b3262303f3dffd490f0b
  recomputed     : fghas1:546aa2c56c37b3262303f3dffd490f0b
  artifact set   : MATCH
```

`--validate-only` re-reads every published artifact from disk. That is the check that
would have caught a `PYTHONHASHSEED` ordering defect had it been run on a second machine,
and it is why it exists as a mode.

## Frozen status

Phase 2 is complete. The full run is a multi-hour deployment of an 80B instruct model
across 8×H100; **do not restart it without an explicit decision**. See `CLAUDE.md` in this
directory for the rules that must not be relaxed.
