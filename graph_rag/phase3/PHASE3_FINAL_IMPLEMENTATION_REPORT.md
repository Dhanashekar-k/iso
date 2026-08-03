# Phase 3 — final implementation report

**Date:** 2026-08-03  
**Task:** explore, re-architect and implement Phase 3. Phase 1 and Phase 2 unchanged.
Phase 4 not begun.  
**Companion:** `PHASE3_FINAL_ARCHITECTURE_DECISIONS.md` (the decision record and the
benchmark evidence). Raw measurements: `phase3/backend_benchmark.json`.

**Headline.** Phase 3 is implemented, validated and reproducible on CPU. **30 of 31 gates
pass.** The one failure is `P3-F6` — the embedding matrix was not produced by the pinned
model, because `huggingface.co` and every mirror return `403 Forbidden` through this
environment's proxy and no model weights can be fetched here. That is an external blocker,
reported honestly in §16, not a design compromise: the embedding stage is implemented
against the real SentenceTransformers path, refuses to run against an unpinned revision,
and a one-command GPU job completes the publication.

---

## 1. Current architecture problems found

| # | problem | evidence |
|---|---|---|
| 1 | **Two upstream readers.** `protocol_graph.py` opened hard-coded Phase 1/2/FGH/overlay paths and reconstructed its own identities, so a config path override governed half the build. | `P3-AUD-006` |
| 2 | **A live query evaluator inside Phase 3.** `protocol_graph.evaluate()` answered ten AC questions and traversed for them; `build()` defaulted to `evaluate_queries=True`. | `P3-AUD-005` |
| 3 | **Four identity spaces for one corpus** — units, graph nodes, protocol rows keyed by `(node_type, node_id)`, and index documents — with a cross-layer registry to join them. | §2.4–2.5 of the redesign |
| 4 | **An unintended lexical weighting.** ABC named its spans `headers` / `enrichment_text`; DEF's weight table named them `table_headers` / `enrichment`. The mismatch plus a context re-append gave **caption 4×, table headers 3×, enrichment 2×**. Nobody chose that. | measured in the old `_fields_for` |
| 5 | **Gates that could not fail**: literal `True`; a dict compared with its own keys; a manifest boolean read back as a gate; the matrix compared with a copy of itself; one build re-serialised and called two. | `P3-AUD-010` |
| 6 | **Identity incoherence.** Replacing the embedding tier moved the global DEF digest, leaving D-stage manifests carrying a stale `def_config_digest`, unchecked. | `P3-AUD-007` |
| 7 | **Config claiming what code did not do**: `shared_identity` (no reader), `preserve_phase2_unit_ids` (ignored), `graph_type` (never selected), pooling and compute dtype (recorded, never applied), and a **Phase 4 query prefix inside the Phase 3 build id**. | `P3-AUD-011` |
| 8 | **Data present upstream and declared "unsupported"**: `table_cell_value`, `cells_by_header_value`, `numeric_value` — while `phase2_entities.metadata_facets.{cells, cells_by_header}` was already loaded. | old `UNSUPPORTED_KEY_CLASSES` |
| 9 | **Citability missing a conjunct.** A unit with source text but no resolvable provenance link would have been directly citable. | `P3-AUD-015` |
| 10 | **Tuple identity not enforced.** Descent/orphan maps keyed by bare id although protocol identity was `(node_type, node_id)`, so one type's link could mask another type's orphan. | `P3-AUD-016` |
| 11 | **Optional dependency state in canonical bytes.** Qdrant presence/absence changed canonical validation-report bytes and therefore the artifact-set digest. | `P3-AUD-008` |
| 12 | **A fixture as the embedding contract**: tier `fixture`, blank revision, nominal dimension 256, no matrix on disk. | `P3-AUD-007` |
| 13 | **Split machinery that could not produce a valid publication**: children were emitted but never indexed, and gate `S7` hard-required zero splits. | `P3-AUD-009` |
| 14 | Five commands writing one tree from five processes, hence a build lock, fixed staging paths, a force-retire install, and a foreign-host lock that blocked every aggregate build. | `P3-AUD-003` |

## 2. All Phase 1 artifacts inspected

All 18. Loaded: `manifest.json`, `blocks.jsonl`, `edges.jsonl`. Not loaded, each because
Phase 2 republishes the field that was wanted: `nodes.jsonl`, `sections.jsonl`,
`tables.jsonl`, `figures.jsonl`, `definitions.jsonl`, `source_units.jsonl`,
`requirements_index.jsonl`, `normative_units.jsonl`, `pages.jsonl`, `knowledge_base.json`,
`artifact_catalog.json`, `reference_index.json`, `clause_reference_index.json`,
`validation_report.json`, `build_execution.json`. Full table with the deciding field:
decisions §2.1.

Measured basis for the exclusions: the Phase 1 node set minus **1,624** `normative_unit`,
**7** `unresolved_reference` and **1** synthetic `page` is exactly the Phase 2 entity set,
plus **1,465** protocol entities Phase 1 never had.

## 3. All Phase 2 artifacts inspected

All 13 deterministic + 4 preflight, all 24 FGH, and the whole `full_run/` tree.
**Loaded as facts:** `phase2_retrieval_units`, `phase2_entities`,
`phase2_structural_edges`, `phase2_stages`, `phase2_mode_routes`,
`fgh_effective_relations`, `fgh_atomic_assertions`, `fgh_structured_conditions`,
`fgh_canonical_entities`, `fgh_canonical_aliases`, `fgh_open_mentions`,
`full_run/accepted_overlay.jsonl`.
**Counted, never loaded:** 13 audit streams (6,063 + 544 + 9,644 + 5,495 + 25,291 + 417 +
2,959 + 3,143 + 29,397 + 28,261 + 28,217 + 8,326 + 8,326 records) and
`phase2_dependency_chains.jsonl` (159, Phase 4 evaluation gold).
Full table: decisions §2.2–2.3.

**52 declared upstream artifacts had their sha256 recomputed from disk and verified;
0 problems.**

## 4. Authority / source map

Six classes; the first four may reach a retrieval artifact.

| class | streams | permission |
|---|---|---|
| `source_evidence` | `blocks.jsonl`, `phase2_retrieval_units` | quotable |
| `deterministic_structure` | P1 `edges.jsonl`, `phase2_entities`, `phase2_structural_edges`, `phase2_stages`, `phase2_mode_routes`, the three manifests | projected exactly, never interpreted |
| `verified_semantic` | `fgh_effective_relations`, `fgh_atomic_assertions`, `fgh_structured_conditions` | nodes and edges, with support records |
| `retrieval_enrichment` | `accepted_overlay`, `fgh_open_mentions` | search text and non-citable properties only |
| `lexicon` | `fgh_canonical_entities`, `fgh_canonical_aliases` | node properties; **zero** nodes created |
| `audit_only` / `execution` | 13 FGH streams, dependency chains, all `build_execution.json` | counted and reported only |

Per-field source choice: decisions §2.4. Gate `P3-C2` proves no node or edge originates
outside the approved set.

## 5. Selected retrieval-unit design

One record per Phase 2 `unit_id`; **13,753** records, upstream file order preserved.
Three text fields replace six views:

| field | citable |
|---|---|
| `evidence_text` — the declared Phase 2 citable view, byte-identical | **yes, only this** |
| `lexical_text` — the named `lexical_fields` joined, for inspection | no |
| `embedding_text` — `[type] + trailing clause path + caption + local text + enrichment` | no |

plus `lexical_fields` (named, weighted, each name appearing at most once — the 4× caption
defect is structurally impossible now), `exact_surfaces`, `context`, `applicability`,
`channels`, `source_links`, `enrichment` and `provenance`.

Citability requires **all five**: `authority == "source"`, non-empty `evidence_text`,
`is_semantic_evidence`, at least one source link resolving to a Phase 2 entity or a
Phase 1 block, and not a routing abstraction. Result **13,318** directly citable — the
same number as before, which is the point: the missing invariant is now encoded and the
corpus already satisfied it.

| channel | units |
|---|---:|
| evidence | 13,318 |
| bm25 | 7,793 |
| exact | 6,747 |
| dense | 5,255 |
| graph_only | 38 |

Splitting: **none, and a loud failure on an oversized document.** Measured longest
`embedding_text` is 21,245 characters (`table:B.6`); the ceiling is 8,192 tokens measured
with the model's own tokenizer. The previous scaffold could emit children that no index
consumed; it is gone, and the guard replaces it.

## 6. Logical graph layers: **five**

`source_topology`, `protocol_structure`, `semantic_fact`, `mention` — all four sharing one
node identity space and distinguished by `layer` + `authority` — plus `protocol_overview`
in its own namespace. `node_id == retrieval_unit_id` is a projection identity, not a layer.
Provenance/authority is an attribute, not a layer. Reasoning and the rejected alternatives:
decisions §3.

## 7. Physical graph artifacts: **two, plus one link file**

`detailed_graph/{nodes,edges}.jsonl`, `protocol_overview/{nodes,edges}.jsonl`, and
`protocol_overview/detail_links.jsonl` — separate because its targets live in the other
graph.

## 8. Purpose of each layer

| layer | question it answers | authority | citable |
|---|---|---|---|
| `source_topology` | what contains, precedes or cites this | `source` | nodes may be |
| `protocol_structure` | which message carries this field; which stage owns this requirement | `deterministic_derived`, `fsm_derived` | no |
| `semantic_fact` | who sends this message; what does this requirement assert; under what condition | `verified_semantic` | statements are not; their source units are |
| `mention` | what else names this entity | `deterministic_mention` | no; **non-expanding** |
| `protocol_overview` | which part of the protocol is this question about | `deterministic_derived` | never |

## 9. Node counts by type and layer

**Detailed graph — 18,743 nodes.**

| layer | nodes |
|---|---:|
| `source_topology` | 13,437 |
| `semantic_fact` | 4,990 |
| `protocol_structure` | 316 |

| type | n | type | n | type | n |
|---|---:|---|---:|---|---:|
| block | 5,960 | assertion | 3,641 | table_row | 2,318 |
| requirement | 1,631 | condition | 1,349 | source_unit | 1,033 |
| field | 803 | section | 692 | table | 272 |
| figure | 230 | transition | 177 | complex_type | 110 |
| datatype | 90 | abbreviation | 81 | definition | 71 |
| stage | 64 | state | 64 | message | 62 |
| response_code | 45 | timer | 28 | enumeration | 11 |
| mode_route | 5 | fsm | 4 | actor_role | 2 |

13,318 nodes are citable; 13,753 carry a `retrieval_unit_id`; 275 carry accepted
non-citable enrichment properties.

**Overview graph — 96 nodes:** 64 `stage`, 27 `state_family`, 5 `mode_route`.

## 10. Edge counts by relation, layer and authority

**Detailed graph — 63,643 edges.**

| layer | edges | authority | edges |
|---|---:|---|---:|
| `source_topology` | 30,124 | `source` | 30,124 |
| `protocol_structure` | 17,840 | `deterministic_derived` | 16,752 |
| `semantic_fact` | 8,747 | `fsm_derived` | 1,088 |
| `mention` | 6,932 | `verified_semantic` | 8,747 |
| | | `deterministic_mention` | 6,932 |

Largest relations: `MENTIONS` 12,452 (5,520 deterministic + 6,932 resolved), `contains_block`
5,960, `next_block` 5,959, `DEFINED_IN` 3,950, `CITES` 3,805, `ASSERTED_IN` 3,641,
`EVIDENCED_BY` 3,641, `has_row` 2,318, `has_block` 2,138, `defines_requirement` 1,630,
`section_defines_requirement` 1,620, `CONDITIONS` 1,349, `references_table` 1,282,
`BELONGS_TO_STAGE` 1,200.

Verified semantic relations: **116** — `SENT_BY` 50, `RECEIVED_BY` 49, `USES_TIMER` 11,
`TRIGGERED_BY` 5, `CONFLICTS_WITH` 1. **79 novel; 37 duplicate a deterministic triple and
are kept as parallel rows under a different authority.** 63,049 distinct
`logical_fact_key` values, of which **594 carry two or more authorities**. 16,257 edges are
marked non-expanding (`MENTIONS`, `CITES`).

Phase 1 topology normalisation, fully accounted: 31,758 in → 1,624 `has_normative_unit`
dropped → 1,946 `normative_unit:` endpoints rewritten to `requirement:` → 10 edges to
`unresolved:` pointers dropped and listed → **30,124** out.

**Overview graph — 309 internal edges** (`HAS_STAGE` 116, `NEXT_STAGE` 129,
`HAS_STAGE_OCCURRENCE` 64) and **1,524 detail links**:

| role | links | role | links |
|---|---:|---|---:|
| governing_requirement | 690 | entry_transition | 177 |
| exit_transition | 177 | branch_transition | 171 |
| message | 128 | detailed_stage | 64 |
| detailed_state | 64 | self_loop_transition | 36 |
| fsm_exit_requirement | 9 | fsm_entry_requirement | 8 |

1,524 role-typed rows collapse to 1,281 distinct `(overview, detail)` pairs — the 243
difference is why the role is stored. 541 distinct detail nodes reached, all of them
retrieval units.

## 11. Graph traversal backend

**NetworkX `MultiDiGraph`, built from canonical JSONL** by `detailed_graph.to_networkx`.
Chosen for directed parallel edges and nested edge attributes, both of which the
duplicate-authority design requires. Benchmarked against plain dicts, rustworkx, igraph,
SQLite and DuckDB; all returned the same 1,184 nodes for the same 50-seed depth-2 BFS, and
all are sub-millisecond except SQLite (1.9 ms) and DuckDB (6.5 ms). Decisions §4.1.

## 12. Neo4j decision

**Out of the baseline.** It requires a server, a JVM, a full import, a Cypher dependency
and a second copy of a graph whose canonical form is already portable JSONL — for 63,643
edges that NetworkX traverses in 0.57 ms. It becomes justified only if the thesis makes
graph-database traversal or Cypher an *experimental variable*, in which case it is an
added arm and never a replacement for the JSONL. Its vector index is a further reason not
to: it would co-locate a job NumPy already solves exactly.

## 13. Exact-index backend

**One sorted JSON object, `exact/index.json`.** 13,310 keys, 24,851 matches, 7,439 variant
entries, 1,425 ambiguous keys, maximum 372 documents for one key (`tbscertificate`, a
field name repeated across certificate tables — correct ambiguity, retained). 6,843
documents contribute surfaces (6,747 units + 96 overview nodes). Measured 0.028 ms per 500
lookups against SQLite's 1.94 ms.

28 key classes. **Four are new**, built from `phase2_entities.metadata_facets` — the
classes the previous build recorded as unsupported while their data was already loaded:

| class | keys | class | keys |
|---|---:|---|---:|
| table_cell_value | 7,032 | requirement_id | 1,631 |
| bare_field_name | 1,606 | qualified_field_name | 1,606 |
| section_title_path | 806 | clause_path | 692 |
| table_number | 684 | figure_number | 639 |
| numeric_value | 423 | table_caption | 362 |
| transition_id | 354 | figure_caption | 281 |
| state_name | 192 | abbreviation | 155 |
| complex_type | 110 | definition_term | 93 |
| datatype | 90 | definition_number | 71 |
| message_name | 64 | protocol_stage | 64 |
| response_code | 45 | timer_name | 28 |
| enumeration | 11 | mode | 8 |
| mode_route | 4 | fsm_id | 4 | 
| actor_role | 2 | section_id | 577 |

A table cell is indexed only when it is 2–80 characters and contains an alphanumeric; a
numeric key is emitted only when the **whole cell** is a value. Scanning
`"An x.509v3 certificate. Number of occurrences is limited to three."` for digits would
produce the keys `509` and `3` pointing at a sentence — that is extracting numeric facts
from prose, which the project rules forbid. Without the one-character floor, `x`, `-` and
`0` were the most ambiguous keys in the index (279, 248 and 89 documents).

## 14. Lexical backend and formula

**`bm25s` over Phase 3's own pre-split terms**, with a small Python `ReferenceBM25` as a
test oracle. **7,889 documents** (detailed 7,793 + overview 96), 1,297,538 weighted terms,
14,687 distinct terms, 2,290 documents carrying enrichment. Partitions are separate
indexes because a term in 40 of 96 overview documents and a term in 40 of 7,793 detailed
ones are not equally informative.

```text
idf(t)     = ln(1 + (N - df(t) + 0.5) / (df(t) + 0.5))
score(t,d) = idf(t) * f(t,d) / (f(t,d) + k1 * (1 - b + b * |d| / avgdl))
k1 = 1.2,  b = 0.75,  method = lucene
```

Robertson's numerator carries `(k1 + 1)` = 2.2 more; `ReferenceBM25` implements both and a
test asserts the exact ratio, so the choice is visible rather than implied.
`params.json` names the convention and states that Phase 4 must normalise per partition
before any fusion. Weights are integer term repetition: `exact_terms` 3;
`section_title` / `caption` / `table_headers` 2; everything else 1.

## 15. Embedding-document policy

**5,351 documents = 5,255 detailed + 96 overview.**

Included: requirement 1,631; source_unit 1,033; section 692; field 803; table 272;
figure 230; transition 177; complex_type 110; datatype 90; definition 71; message 62;
response_code 45; timer 28; enumeration 11 — plus 64 overview stages, 27 state families,
5 routes.

Excluded, with the reason: 5,960 blocks (their text is inside the source unit above them);
2,318 table rows (exact and BM25 resolve a row; the whole table carries the context a
vector needs — a declared ablation switch that adds exactly 2,318 rows when enabled);
81 abbreviations, 2 actor roles, 4 FSM records, 64 states (two-token strings, better
served by exact/BM25); 3,641 assertions and 1,349 conditions (embedding them duplicates
the evidence of the source unit they came from); 116 effective relations (an edge is not a
document); 69 stage/mode-route units (represented once, as overview documents).

Measured: 3,516,407 characters, median 346, maximum 21,245, **0 empty documents**, and
**26 duplicate-text groups covering 52 documents** — a corpus property worth stating,
since two identical vectors make a tie that any top-k must break deterministically.

## 16. Embedding model and revision — **the external blocker**

**Contract:** `Qwen/Qwen3-Embedding-4B`, 2,560 dimensions, 8,192-token ceiling, L2
normalised, contiguous float32, empty document prefix, rows in ascending `document_id`.
**Revision: not pinned in the shipped config, deliberately.**

**`build-embeddings` refuses to run while the revision is empty**:

```text
EmbeddingError: phase3.embeddings.revision is empty. Pin the immutable Hub commit
before building: an unpinned model id resolves to whatever the branch head is on the
day of the run, and the matrix could not be reproduced.
```

The revision is left empty rather than filled with a plausible-looking hash because this
environment cannot reach the Hub to verify one, and a fabricated commit sha in a research
manifest is worse than an empty field that fails loudly.

**The blocker, with evidence.** Every route to model weights is refused by the sandbox
proxy:

```text
https://huggingface.co/api/models/Qwen/Qwen3-Embedding-4B   403 Forbidden (proxy tunnel)
https://cdn-lfs.huggingface.co/                             403 Forbidden (proxy tunnel)
https://hf-mirror.com/                                      403 Forbidden (proxy tunnel)
https://download.pytorch.org/whl/cpu/                       403 Forbidden (proxy tunnel)
```

PyPI and GitHub are reachable, so `networkx`, `bm25s`, `tokenizers`, `faiss-cpu`,
`qdrant-client`, `chromadb`, `rustworkx`, `python-igraph` and `duckdb` were all installed
and used. Model weights were not obtainable by any permitted route, and the environment
has 2 CPU cores and no GPU regardless.

**What was done instead of shipping a fixture.** The stage is implemented against the real
`SentenceTransformer` path: it loads `(model_id, revision)`, sets `max_seq_length`,
measures every document with **the loaded model's own tokenizer at `truncation=False`**,
aborts naming any document over the ceiling, encodes with the checkpoint's own pooling
modules, compares the output dimension with **the configuration** (not with a field copied
from the matrix), verifies finiteness and L2 norms, and writes the matrix, the row map and
a `model_contract.json` recording model id, revision, tokenizer, max sequence length,
module list, device, and the Python / NumPy / Transformers / PyTorch / CUDA versions.

The whole D→E→F chain was then exercised end to end in a temporary directory with a
**deterministic test encoder** at the full 2,560 dimensions: 5,351 rows, unique and
ordered, finite, L2-normalised, float32, C-contiguous, self-neighbour probe clean, and a
manifest that says `encoder_kind: "test"`, `publishable: false`, `phase3_complete: false`
with `P3-F6` failing. The test encoder is reachable only by passing it as an argument in
Python; **no configuration value and no CLI path can select it.**

**To complete the publication** (one job, minutes on one of the eight H100s):

```bash
huggingface-cli download Qwen/Qwen3-Embedding-4B --revision <sha>   # then set it in config.yaml
pip install torch sentence-transformers transformers                # in the GPU env only
sbatch phase3/scripts/build_embeddings.sbatch                       # build-embeddings + finalize
```

## 17. Vector backend

**NumPy exact cosine over the canonical matrix.** `embeddings.npy` + `rows.jsonl` *is* the
vector store; there is no separate `vector_index/` directory, no vector manifest and no
collection id map. With L2-normalised rows the ranking is one matrix product: 5,351 ×
2,560 is 13.7 M multiply-adds over a 52.3 MiB array, measured at **0.30 ms per query with
recall 1.000**.

## 18. FAISS decision

**Optional, rebuildable, not baseline.** `IndexFlatIP` reproduced NumPy's top-10 exactly
(recall 1.000) at 0.20 ms/query — genuinely faster, and a useful agreement probe — but it
is a second copy of the same numbers. `IVFFlat` (nlist 64, nprobe 8) measured **recall
0.305 and was slower than exact search**: partitioning 5,351 vectors into 64 lists is all
overhead. Approximate search solves a problem this corpus does not have.

## 19. Chroma decision

**Rejected, after measurement.** 12.8 s to build, 3.5 ms/query, and its
collection/document abstraction duplicates three artifacts that already exist
(`units.jsonl`, the matrix, `rows.jsonl`) while introducing its own embedding and distance
defaults. It adds no capability the design lacks.

## 20. Qdrant decision

**Optional experiment only.** Local mode needs no server and its payload filtering is real
and would be worth studying if *filtered vector retrieval* were the research question.
Measured here it is ~300× slower per query (90 ms vs 0.30 ms) with a 12.6 s build, and it
duplicates both the vectors and their metadata. It is not the baseline, it is excluded
from `p3as1:`, and — unlike the previous implementation — **no optional-dependency state
reaches a canonical byte**: there is no vector validation report whose contents change
with whether `qdrant_client` happens to be installed.

## 21. Canonical versus rebuildable

| class | artifacts |
|---|---|
| **canonical** (13, all in `p3as1:`) | `units/units.jsonl`; `detailed_graph/{nodes,edges}.jsonl`; `protocol_overview/{nodes,edges,detail_links}.jsonl`; `exact/index.json`; `bm25/{corpus.jsonl,params.json}`; `embeddings/{embeddings.npy,rows.jsonl,model_contract.json}`; `validation_report.json` |
| **rebuildable** (excluded) | `bm25/index/{detailed,overview}/` — regenerated from `corpus.jsonl` + `params.json`; its bytes depend on a library version, not on research content |
| **non-canonical** (excluded) | `manifest.json` (records the digest, written last), `build_report.json`, `analysis_report.json` |

Every canonical artifact is portable: JSONL, JSON, or a `.npy` matrix with a JSONL row
map. No database holds the only copy of anything.

## 22. Final module structure

```text
phase3/  (12 modules, 0 circular dependencies)
├── __init__.py               versions and identity prefixes
├── __main__.py               7 commands
├── config.py                 one typed config; every field consumed
├── artifacts.py              canonical IO, digests, identities, atomic publish
├── inputs.py                 THE upstream reader → InputBundle
├── units.py                  Part B
├── detailed_graph.py         Part C(1)
├── protocol_overview.py      Part C(2)
├── exact_index.py            Part D(1)
├── bm25_index.py             Part D(2)
├── embeddings.py             Parts E and F
├── validation.py             31 gates
└── scripts/
    ├── build_embeddings.sbatch      the one GPU job
    └── benchmark_backends.py        the measurements behind the technology table
```

Removed: `def_commands.py` (61 KB), `def_config.py`, `def_validation.py`,
`index_documents.py`, `layers.py`, `manifests.py`, `measure_protocol_inputs.py`,
`protocol_graph.py` (86 KB), `retrieval_units.py`, `graph.py`, `vector_store.py`, and
three of the four sbatch scripts. The previous active source was ~600 KB; the new one is
~150 KB.

## 23. Final output tree

```text
phase3_output/
├── units/units.jsonl                            13,753 records   59.5 MB
├── detailed_graph/nodes.jsonl                   18,743 records   22.6 MB
├── detailed_graph/edges.jsonl                   63,643 records   40.3 MB
├── protocol_overview/nodes.jsonl                    96 records  466 KB
├── protocol_overview/edges.jsonl                   309 records   92 KB
├── protocol_overview/detail_links.jsonl           1,524 records  538 KB
├── exact/index.json                             13,310 keys      16.3 MB
├── bm25/corpus.jsonl                             7,889 records   15.0 MB
├── bm25/params.json                                               958 B
├── bm25/index/{detailed,overview}/               [rebuildable]
├── embeddings/embeddings.npy                     5,351 × 2,560   52.3 MB
├── embeddings/rows.jsonl                         5,351 records
├── embeddings/model_contract.json
├── manifest.json                                 [non-canonical]
├── validation_report.json                        [canonical]
└── build_report.json                             [non-canonical]
```

## 24. Tests changed

The previous 21 modules / 465 tests were replaced by 5 modules / **125 tests**. Removed
because the machinery they tested no longer exists: concurrency matrices (12), multi-manifest
identity tests (55), protocol query-answer tests (35, which explicitly asserted the
evaluation slice), index-document registry tests (33), split-scaffold tests (9), and
optional-service availability skips (6). 88 tests in the old suite skipped because no
artifacts were installed.

Retained in substance and rewritten: input identities and permissions, unit adoption and
citation, graph topology and semantics, mention policy, exact normalisation, BM25
tokenizer and oracle, embedding artifacts, vector probes, canonical serialisation, and
determinism.

Added: planted-defect negatives for **both** boundary scanners (a scanner that cannot
detect a planted violation proves nothing), a tampered-digest negative, an
unaccepted-schema negative, an archive-path negative, a config negative for
stemming/stopwords, four embedding-contract negatives (wrong dimension, oversized document,
unsorted ids, unpinned revision), and the two-location determinism test.

## 25. Test results

```text
125 passed in 53.06s
```

No skips, no xfails. Every test runs against either the real frozen corpus or a synthetic
fixture; nothing is skipped for a missing artifact.

## 26. CPU determinism

`test_two_builds_in_two_locations_agree` runs `build-cpu` twice into two different
directories in two separate subprocesses and compares the sha256 of all nine CPU-stage
canonical artifacts. **Identical.** This is a real second build, not a re-serialisation of
the first — which is what the previous `P3DEF-R1/R2` did.

Gate `P3-R1` additionally scans every canonical `.json`/`.jsonl` byte for home
directories, temp paths, Windows paths, SLURM variables, `CUDA_VISIBLE_DEVICES` and the
repository root. **None found.**

## 27. Vector-backend agreement

* `P3-F5` self-neighbour probe: 26 probes, all at maximum score, **0 failures**, 1 exact
  tie (two documents with byte-identical text, which is a corpus property — the probe
  checks the *score*, not the tie-break).
* FAISS `IndexFlatIP` vs NumPy exact: **recall@10 = 1.000** over 100 queries.
* Qdrant local vs NumPy exact: **recall@10 = 1.000** over 20 queries.
* FAISS `IVFFlat` vs NumPy exact: recall@10 = 0.305 — recorded as the reason not to use it.
* `P3-E5` BM25 oracle: max absolute delta **1.7 × 10⁻⁷** (detailed) and **5.2 × 10⁻⁸**
  (overview) against a 10⁻⁶ tolerance, recomputed from the artifacts on disk.

## 28. Phase 1 / Phase 2 integrity

No upstream file was written, moved or re-generated. All **52** artifacts declared by the
three upstream manifests had their sha256 recomputed from disk and matched; the accepted
overlay, which nothing upstream declares, is pinned at
`1d725217efa66bfef38b33ac45fd92b21e38349464f1173e05c12447a6275a6d`.

```text
phase1                b1:e768ca805f0e1aeeb3f10403f1e5b1e0 / as1:eb60624facac427396210162c8efa245
phase2_deterministic  p2b1:4dd0309243aa9e314823d6ac1ca36290 / p2as1:bb148242920276434547551e8ea947ae
fgh                   fgh1:1aefcf8b64acdbceaba78d655841b7a0 / fghas1:546aa2c56c37b3262303f3dffd490f0b
```

A defect worth naming: the FGH manifest exposes its build id at `lineage.fgh_build_id` and
its set digest at `fgh_artifact_set_digest`, not under the Phase 1/2 field names. Reading
them by the Phase 1/2 names yields `null` — which would have let two different FGH
publications share one Phase 3 build id. `inputs.load` now raises if any upstream identity
is missing.

## 29. Final build id

```text
p3b1:a3c9993e7a8180b527982bc2149f47acfaf922cf8d66bdbf66ee4018fc955498
```

Over: the three upstream identities, the overlay sha256, the FSM-sequence sha256, the
semantic config digest, the schema version and the producer version. It moves when a
semantic setting moves (asserted by test) and does not move when the output root does.

## 30. Final artifact-set digest

```text
p3as1:445443625e55dafdc0f16117f4d29f4f80a68ebd7446d7bafefc32e780878f32
```

**This value is provisional.** It covers the 13 canonical artifacts of the
verification build whose `embeddings.npy` came from the deterministic test encoder. It
will move when the pinned model produces the real matrix, and it should. The nine CPU-stage
digests inside it are final and reproducible today.

## 31. Remaining research limitations

1. **No real embedding matrix in this environment.** §16. Everything else is complete.
2. **Semantic-relation coverage is narrow**: 116 verified relations over a 13,753-unit
   corpus, of which 79 are novel. Multi-hop questions that need an unstated relation will
   not find one.
3. **Assertions and conditions are accepted extractions**, not relation-verified in the
   way the effective edges are. They are non-citable statement nodes and their source
   units carry the citation.
4. **Applicability is unresolved for most of the corpus** — 12,273 units are `UNRESOLVED`
   and several dimensions are `not_computed`. Both are carried verbatim; unknown
   applicability is non-excluding and absence of scope is never `COMMON`.
5. **State families group by exact label only.** Two semantically equivalent states with
   different labels stay in different families. That is preferable to a silent merge, and
   it is measurable: no normalisation merges anything beyond the 27 exact groups.
6. **The two `state_family_group` nodes are off by default.** A broad-query evaluation may
   later justify them; the flag exists and is tested.
7. **All 230 figures are Phase 1 image descriptions with no image file.** A citation must
   identify the figure and its clause, not present the description as a quotation.
8. **13 tables have unresolved headers.** Header-scoped exact matches keep that status.
9. **Table rows are not dense-embedded** in the baseline. Row-level semantic retrieval
   depends on exact + BM25 plus the whole-table vector; the ablation switch is one config
   value and adds exactly 2,318 rows.
10. **26 duplicate-text groups (52 documents)** produce identical vectors; any top-k must
    break the tie deterministically.
11. **Raw BM25 scores are not comparable** across partitions or with cosine similarity.
    `params.json` says so; Phase 4 must normalise per channel and partition.
12. **Cross-machine float reproducibility is not claimed** for the embedding stage. The
    contract records the environment and validation checks shape, norms and exact row
    identity — not byte identity across GPU generations.
13. **The repository has no commit.** `master` is unborn and every file is untracked
    (`P3-AUD-001`). This rewrite did not change that; a protected snapshot is still the
    right first move before the GPU run.

## 32. Phase 4 handoff path

`docs/PHASE4_INPUT_HANDOFF.md`, rewritten for this artifact set. Its hard precondition:
**Phase 4 may not begin until `manifest.json` reports `phase3_complete: true` and
`publishable: true`.** Today it reports `false` on both, for the reason in §16.

Phase 4 opens: `units/units.jsonl`, both graph pairs, `protocol_overview/detail_links.jsonl`,
`exact/index.json`, the two `bm25s` partitions with `bm25/params.json`, and
`embeddings/{embeddings.npy,rows.jsonl,model_contract.json}`. Phase 3 contains no
retriever, no fusion, no reranker, no answer generation and no retrieval evaluation; gates
`P3-BND1..3` fail the build if one appears, and each has a planted-defect negative test
proving the scanner works.

**Phase 4 has not been started.**
