# phase3/CLAUDE.md — rules for touching Phase 3

## State (2026-08-03)

```
Implemented and validated on CPU:  A B C D  (units, both graphs, exact, BM25)
Implemented, not executed here:    E F      (embeddings, vectors)
Gates: 30/31 pass. The one failure is P3-F6.
phase3_complete = false, publishable = false — and that is the honest state.
```

`P3-F6` fails because the embedding matrix was not produced by the pinned model:
`huggingface.co` and every mirror return 403 through this environment's proxy, so no
weights can be fetched. Run `phase3/scripts/build_embeddings.sbatch` on a GPU host with a
pinned revision and the publication completes. See
`PHASE3_FINAL_IMPLEMENTATION_REPORT.md` §16.

## The boundary

**Phase 3 stores. Phase 4 retrieves.** Phase 3 has no retriever, no query parser, no
fusion, no reranker, no answer generation and no retrieval evaluation. Gates
`P3-BND1`, `P3-BND2` and `P3-BND3` fail the build if one appears, and each has a
planted-defect negative test — a scanner that cannot detect a planted violation proves
nothing.

Allowed as build validation only, because they accept no user input and report no answers:
`exact_index.lookup` (fixed probes), `ReferenceBM25.score` (the formula oracle),
`ExactVectorIndex.search` (fixed self-neighbour probes).

## Rules

**`inputs.py` is the only module that opens an upstream path.** Not "should be" — gate
`P3-BND2` scans every module for a reference to an upstream root and fails. The previous
implementation had two readers and therefore two interpretations of the same field.

**Never publish a matrix from the test encoder.** `deterministic_test_encoder` exists so
tests can exercise D→E→F in a temp directory. It is reachable only by passing it as an
argument; no config value and no CLI path selects one, and `encoder_kind: "test"` fails
`P3-F6`.

**Never fill in `phase3.embeddings.revision` with a hash you have not verified.** An empty
revision fails loudly; a fabricated one silently pins nothing.

**A gate must be able to fail for the reason it names.** If you add one, add the negative
that breaks the real property. Do not assert a literal, do not read back a boolean the
same build wrote, and do not re-serialise one build and call it two.

**A setting that cannot change a canonical byte is not a semantic setting.** Batch size,
device and output root are runtime; they go in the build report, never in `p3b1:`.
Conversely, a semantic setting that no producer reads must be deleted, not documented.

**Adopt upstream identity; never fork it.** All 13,753 Phase 2 `unit_id` values appear
unchanged. A channel exclusion is not a deletion — every unit is in `units.jsonl`
regardless of which channels it is eligible for.

**Only `fgh_effective_relations.jsonl` carries accepted semantic relations.** 6,063
proposals exist; 116 publish. Rejected, unresolved, conflict, candidate and raw-response
streams are counted and never loaded. `fgh_source_family_semantics.jsonl` is a
**pre-acceptance** parse and still contains the withheld summaries.

**Unknown applicability is non-excluding; absence of scope is `UNRESOLVED`, never
`COMMON`.** `not_computed` is not `unknown`. Carry both verbatim.

**Enrichment is never citable and never enters `evidence_text`.** It is rendered into
lexical and embedding text, and recorded field by field with `citable: false`.

**Duplicate facts are preserved, not collapsed.** `edge_id` includes the authority;
`logical_fact_key` does not. 37 verified relations duplicate a deterministic triple and
594 logical facts carry two authorities — that is a verification finding, and Phase 4
deduplicates at fusion time.

**Add tests for semantic or structural changes, and do not weaken an assertion to make a
change pass.**

## Commands

```bash
python -m phase3 analyze            # inspect inputs and config; builds nothing
python -m phase3 build-cpu          # A B C D           (~17 s)
python -m phase3 build-embeddings   # E F                (GPU host, pinned revision)
python -m phase3 finalize           # validate, then manifest + validation report
python -m phase3 build              # all three
python -m phase3 validate           # READ-ONLY; writes nothing
python -m phase3 status             # what exists, what is missing
python -m pytest tests/phase3 -q    # 125 tests
```

There is no `query`, `retrieve`, `search` or `evaluate` command, and a test asserts the
command set.

## Files

| module | part |
|---|---|
| `inputs.py` | A — the sole upstream reader |
| `units.py` | B — one record per Phase 2 unit id |
| `detailed_graph.py` | C — 18,743 nodes / 63,643 edges, four layers by authority |
| `protocol_overview.py` | C — 96 nodes / 309 edges / 1,524 typed detail links |
| `exact_index.py` | D — 13,310 keys |
| `bm25_index.py` | D — 7,889 documents, Lucene, `bm25s` + reference oracle |
| `embeddings.py` | E and F — model contract, matrix, rows, exact vector search |
| `validation.py` | 31 gates |
| `artifacts.py` | canonical IO, digests, `p3b1:`/`p3as1:`, atomic publish |
| `config.py` | one typed config; every field consumed |

Read `PHASE3_FINAL_ARCHITECTURE_DECISIONS.md` before changing a technology choice — each
one is backed by a measurement in `backend_benchmark.json`, not by a preference.
