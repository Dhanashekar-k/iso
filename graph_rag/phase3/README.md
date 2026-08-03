# Phase 3 — the retrieval substrate

Phase 3 reads frozen, validated Phase 1 and Phase 2 artifacts and writes the things a
retriever needs: retrieval units, two graphs, an exact index, a BM25 corpus, and an
embedding matrix. It answers no questions. Query understanding, traversal policy, fusion,
ranking, reranking, evidence assembly and evaluation are Phase 4.

## Status

| stage | state |
|---|---|
| A input contract | complete — 52 upstream artifacts verified, 0 problems |
| B retrieval units | complete — 13,753 records |
| C detailed graph | complete — 18,743 nodes / 63,643 edges |
| C protocol overview | complete — 96 nodes / 309 edges / 1,524 detail links |
| D exact index | complete — 13,310 keys / 24,851 matches |
| D BM25 | complete — 7,889 documents, `bm25s` cache built |
| E embeddings | **implemented, not executed** — see below |
| F vector search | complete — NumPy exact cosine over the canonical matrix |
| validation | 30 / 31 gates pass |

`phase3_complete: false`. The single failing gate is `P3-F6`: the matrix in the
verification build came from a deterministic **test** encoder, because
`huggingface.co` returns 403 through this environment's proxy and no model weights can be
fetched. Pin `phase3.embeddings.revision` and run one GPU job to finish. Detail:
`PHASE3_FINAL_IMPLEMENTATION_REPORT.md` §16.

## Commands

```bash
python -m phase3 analyze            # inspect inputs and config; builds nothing
python -m phase3 build-cpu          # units, graphs, exact, BM25          ~17 s
python -m phase3 build-embeddings   # the pinned model, the matrix, rows  GPU
python -m phase3 finalize           # validate, then manifest + report
python -m phase3 build              # all three
python -m phase3 validate           # read-only
python -m phase3 status
```

## Inputs

`phase3/inputs.py` is the only module that opens an upstream path; gate `P3-BND2` fails the
build if a second reader appears.

**Phase 2 is the spine** — units, entities, structural edges, stages, routes, the three
accepted FGH streams, the lexicon, resolved mentions, and the accepted overlay.

**Three Phase 1 files**, each for something Phase 2 does not republish: `manifest.json`
(identity + declared hashes), `blocks.jsonl` (`source_line_no` / `physical_page` — the
citation locator), `edges.jsonl` (the document topology).

**The four FSM sequence files**, because their `entry_point` / `exit_point` blocks name
five requirements (`V2G20-1463`, `-1483`, `-1632`, `-1633`, `-1746`) that appear in no
`stage.governing_requirement_ids`, no `GOVERNS` edge and no `BELONGS_TO_STAGE` edge.

Thirteen FGH audit streams and `phase2_dependency_chains.jsonl` are counted and never
loaded. Retention is not acceptance.

## Outputs

```text
phase3_output/
├── units/units.jsonl                       13,753  [canonical]
├── detailed_graph/nodes.jsonl              18,743  [canonical]
├── detailed_graph/edges.jsonl              63,643  [canonical]
├── protocol_overview/nodes.jsonl               96  [canonical]
├── protocol_overview/edges.jsonl              309  [canonical]
├── protocol_overview/detail_links.jsonl     1,524  [canonical]
├── exact/index.json                        13,310  [canonical]
├── bm25/corpus.jsonl                        7,889  [canonical]
├── bm25/params.json                                [canonical]
├── bm25/index/{detailed,overview}/                 [rebuildable]
├── embeddings/embeddings.npy          5,351×2,560  [canonical]
├── embeddings/rows.jsonl                    5,351  [canonical]
├── embeddings/model_contract.json                  [canonical]
├── manifest.json                                   [non-canonical sealer]
├── validation_report.json                          [canonical]
└── build_report.json                               [non-canonical]
```

One build id (`p3b1:`, over the upstream identities + overlay hash + FSM hash + semantic
config) and one artifact-set digest (`p3as1:`, over the 13 canonical files). No path,
clock, host, device, batch size or worker count enters either.

## The two graphs

**Detailed** — one node registry, four logical layers distinguished by `authority` and
`layer` rather than by being separate files, because a single multi-hop query crosses them:

| layer | edges | authority |
|---|---:|---|
| `source_topology` | 30,124 | `source` |
| `protocol_structure` | 17,840 | `deterministic_derived`, `fsm_derived` |
| `semantic_fact` | 8,747 | `verified_semantic` |
| `mention` | 6,932 | `deterministic_mention` (non-expanding) |

Duplicate facts are kept: `edge_id` includes the authority, `logical_fact_key`
(`src|relation|dst`) does not. 594 logical facts carry two or more authorities; 37 of the
116 verified relations duplicate a deterministic triple. Phase 4 deduplicates at fusion
time — Phase 3 does not delete corroboration.

**Overview** — 5 routes, 64 stages, 27 state families, all ids namespaced `overview:` so
an overview stage can never be mistaken for the detailed one. Never citable. 1,524 typed
links descend into the detailed graph, carrying a `detail_role` because the role is not
recoverable from the pair (1,524 rows collapse to 1,281 distinct pairs).

## Retrieval units

One record per Phase 2 `unit_id`, ids adopted unchanged. Three text fields:
`evidence_text` (the only quotable string, byte-identical to the declared Phase 2 view),
`lexical_text`, `embedding_text` — plus `lexical_fields`, which names and weights each
contribution exactly once.

Direct citability requires all five of: source authority, non-empty evidence text,
semantic-evidence status, at least one resolvable source link, and not being a routing
abstraction. **13,318** units qualify.

| channel | units | | channel | units |
|---|---:|---|---|---:|
| evidence | 13,318 | | dense | 5,255 |
| bm25 | 7,793 | | graph_only | 38 |
| exact | 6,747 | | | |

## Indexes

**Exact** — `normalised key -> [typed matches]`, always a list, so ambiguity survives
(1,425 ambiguous keys; maximum 372 documents for one key). 28 key classes including four
built from `phase2_entities.metadata_facets.{cells, cells_by_header}` that the previous
implementation recorded as unsupported.

**BM25** — 7,889 documents in two partitions (detailed 7,793, overview 96), 1,297,538
weighted terms. Lucene, `k1 = 1.2`, `b = 0.75`, no stemming, no stopwords, protocol
identifiers and normative operators preserved. `params.json` names the formula and warns
that raw scores are not comparable across partitions or with cosine.

**Embeddings** — 5,351 documents (5,255 detailed + 96 overview), `Qwen/Qwen3-Embedding-4B`,
2,560 dimensions, 8,192-token ceiling measured with the model's own tokenizer at
`truncation=False`. Truncation aborts the build. The matrix plus `rows.jsonl` is the
vector store; exact cosine is one matrix product at 0.30 ms per query with recall 1.000.

## Validation

31 gates, each able to fail for the reason it names. `python -m phase3 validate` is
read-only. `python -m pytest tests/phase3 -q` runs 125 tests, including two builds into
two directories compared byte for byte.

## Documents

* `PHASE3_FINAL_ARCHITECTURE_DECISIONS.md` — the decision record, the upstream inventory
  and the measured technology comparison.
* `PHASE3_FINAL_IMPLEMENTATION_REPORT.md` — what was built, with counts.
* `backend_benchmark.json` — the raw measurements.
* Historical, superseded, retained for provenance: `PHASE3_CURRENT_STATE_AUDIT.md`,
  `PHASE3_SIX_PART_REDESIGN.md`, and the pre-rewrite notes in `archive/`.

## Next

Not Phase 4. First: pin the embedding revision and run
`phase3/scripts/build_embeddings.sbatch`, then `finalize`. Phase 4 may begin when
`manifest.json` reports `phase3_complete: true` and `publishable: true`.
