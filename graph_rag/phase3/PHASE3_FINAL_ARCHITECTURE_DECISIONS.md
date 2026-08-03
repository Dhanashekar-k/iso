# Phase 3 — final architecture decisions

**Date:** 2026-08-03  
**Scope:** Phase 3 only. Phase 1 and Phase 2 are frozen upstream producers; no upstream
file, schema or identity was changed.  
**Status of this document:** the decision record that preceded the rewrite. Measured
counts come from this repository; where a number is a projection it is labelled as one.

Evidence used: `PHASE3_CURRENT_STATE_AUDIT.md` (2026-08-02), `PHASE3_SIX_PART_REDESIGN.md`
(2026-08-02), direct measurement of the frozen corpus, and
`phase3/backend_benchmark.json` — a real benchmark of every candidate backend on this
corpus, produced by `phase3/scripts/benchmark_backends.py`.

Earlier reports were treated as evidence and hypotheses, not as commands. Three of their
recommendations are **overturned** here on measured grounds; each is marked ❗ below.

---

## 1. What the previous Phase 3 actually did

### 1.1 Flow as implemented

```text
frozen Phase 1 (11 streams) + Phase 2 deterministic (6) + FGH (6) + overlay + FSM JSON
  │
  ├─ phase3.inputs.load ─────────── UpstreamInputs (23 streams in memory)
  │     ├─ retrieval_units.build ── 13,753 units + SIX text views
  │     └─ graph.build ──────────── 20,376 nodes / 65,574 edges, internal layers A–G
  │
  └─ protocol_graph.load_inputs ─── a SECOND, hard-coded upstream reader
        └─ protocol_graph.build ─── 545 annotation/abstraction rows,
                                     6,944 attachments, 2,988 residuals
                                     (+ an `--evaluate` path answering 10 AC questions)

layers.build_cross_layer_links ──── 516 ANNOTATES + 829 DESCENDS_TO + a 3-layer registry
index_documents.build_registry ──── a FOURTH identity space, 13,782 documents + a 2nd view file
  ├─ exact_index   → 11,980 keys
  ├─ bm25_index    → 7,822 documents
  ├─ embeddings    → a 256-dim hashed-ngram FIXTURE
  └─ vector_store  → NumPy + optional Qdrant
```

Seven manifests (`units_`, `graph_`, `protocol_graph_`, `layer_registry`,
`phase3_abc_`, `phase3_def_`, `phase3_`) and six identities (`p3pg1`, `p3pgas1`,
`p3abcb1`, `p3abcas1`, `p3defb1`, `p3defas1`, plus `p3b1`/`p3as1`) recorded digests of
each other. Nothing but the stale protocol subset was installed.

### 1.2 Modules that were reusable, and were reused

| module | what survived |
|---|---|
| `inputs.py` | the digest-verification loop, the stream-permission concept, `normalise_surface`, the "counted, not accepted" statistics |
| `retrieval_units.py` | the enrichment allowlist and filter, the `_render_value` ladder (including `quote` being absent from it), the citability core, upstream-order preservation |
| `graph.py` | node/edge id conventions, the `src\|relation\|dst\|authority` edge id, assertion/condition content-digest ids, the effective-relation support projection, the Phase 1 relation classification sets |
| `exact_index.py` | `normalise()` and `separator_variants()` essentially verbatim — the step order is load-bearing and was already right |
| `bm25_index.py` | the whole tokenizer (`p3-bm25-tok-1`), the protected/normative probe lists, `ReferenceBM25`, the `_as_tokenized` trick that stops `bm25s` applying its own tokenizer |
| `manifests.py` | `canonical_json`, `pretty_json`, digest-by-read-back, `logical_path`, `normalise_path`, the anchored machine-value patterns |
| `vector_store.py` | exact cosine over normalised rows as the canonical backend |

### 1.3 Modules that were broken, duplicated, or Phase 4

| module / behaviour | finding |
|---|---|
| `protocol_graph.py` | a second hard-coded upstream reader (`P3-AUD-006`) **and** a live query evaluator (`P3-AUD-005`). 86 KB, 1,699 lines. |
| `measure_protocol_inputs.py` | a third reader, plus an AC query slice; never called by the CLI, never tested. |
| `layers.py` | a registry that existed only because one logical graph had been split into two. Its `DESCENDS_TO`/`ANNOTATES` accounting collapsed `(node_type, node_id)` to a bare id, so it could not detect a type-specific orphan (`P3-AUD-016`). |
| `index_documents.py` | a fourth identity space over data that already had one, plus a second view file. Its own report listed four "unsupported" exact key classes whose data was sitting in `phase2_entities.metadata_facets`. |
| six text views | `display_text` was byte-identical to `evidence_text`; `bm25_field_spans` indexed substrings of a string that already contained duplicated inputs. The span names and the weight-table names disagreed, so **caption text scored 4×, table headers 3×, enrichment 2×** — an unintended weighting nobody chose. |
| `def_commands.py` | 61 KB of orchestration for five commands that write into one tree from five processes, requiring `BuildLock` + `StagedDir` + force-retire. |
| identity hierarchy | replacing an embedding tier moved the *global* DEF digest, leaving already-built D manifests carrying a stale `def_config_digest`, with no gate comparing them (`P3-AUD-007`). |
| gates | `P3I-1`/`P3I-2` returned literal `True`; `P3I-5` compared a dict's keys with themselves; `P3DEF-BM8` read a boolean the same build had written; `P3DEF-E5` compared the matrix with a copy of itself; `P3DEF-R1/R2` re-serialised one build and called it two. |
| config | `graph.shared_identity` had no reader; `preserve_phase2_unit_ids`, the semantic-document switch, pooling and compute dtype were ignored; a Phase 4 **query prefix** was in the Phase 3 build id. |
| embeddings | tier `fixture`, blank revision, nominal dimension 256. No matrix existed. |

---

## 2. Upstream inventory and the authority map

### 2.1 Every Phase 1 artifact considered

| artifact | records | unique information | duplicated in Phase 2? | decision |
|---|---:|---|---|---|
| `manifest.json` | — | identity, source digest, declared hashes of all 16 artifacts | no | **load** — lineage + digest verification |
| `blocks.jsonl` | 5,960 | `source_line_no`, `line_no`, `physical_page`, `page_index` | **no** — Phase 2 carries block ids and text but no locator | **load** — citation locators, `is_semantic_evidence` cross-check |
| `edges.jsonl` | 31,758 | containment, order, ownership, references | **no** — Phase 2 publishes protocol edges only | **load** — the document topology |
| `nodes.jsonl` | 13,920 | node identity + type | yes, entirely | skip — measured: Phase 2 entities = Phase 1 nodes − {1,624 normative_unit, 7 unresolved_reference, 1 page} + 1,465 protocol entities |
| `sections.jsonl` | 692 | hierarchy, titles, clause paths | yes — `metadata_facets.{clause_id, clause_path, ancestor_clause_ids, ancestor_path, level, parent_clause_id, section_title}` | skip |
| `tables.jsonl` | 272 | caption, header | yes — `metadata_facets.{caption, header_keys, header_resolution_status, row_count}` | skip |
| `figures.jsonl` | 230 | caption, description | yes — `metadata_facets.{caption, caption_number}` + unit `source_text` | skip |
| `definitions.jsonl` | 152 | term, definiens | yes — `metadata_facets.{term, clause_id, definition_status}` | skip |
| `source_units.jsonl` | 1,033 | evidence text, block ids | yes — unit `source_text` + `metadata_facets.block_ids` | skip |
| `requirements_index.jsonl` | 1,631 | requirement text, segments | yes — unit `source_text` + `metadata_facets.segment_block_ids` | skip |
| `normative_units.jsonl` | 1,624 | a 1:1 body layer for 1,624 of 1,631 requirements | effectively | skip — collapsed into the requirement (see §2.4) |
| `pages.jsonl` | 1 | one synthetic page | n/a | skip — a synthetic page is not a citation anchor |
| `knowledge_base.json` | — | an aggregate of the row streams | yes | skip |
| `artifact_catalog.json`, `reference_index.json`, `clause_reference_index.json` | — | aggregate indexes over the same rows | yes | skip |
| `validation_report.json` | — | Phase 1's own validation | n/a | skip (prerequisite only) |
| `build_execution.json` | — | host/clock | n/a | never read — execution metadata |

**Result: 3 of 18 Phase 1 artifacts are loaded.** That is not a minimisation target; it is
what remains after checking, field by field, what Phase 2 already republishes.

### 2.2 Every Phase 2 deterministic artifact considered

| artifact | records | decision |
|---|---:|---|
| `phase2_manifest.json` | — | **load** — identity, lineage, declared hashes of 11 artifacts |
| `phase2_retrieval_units.jsonl` | 13,753 | **load** — the unit spine and its evidence text |
| `phase2_entities.jsonl` | 13,753 | **load** — node identity + all structured metadata |
| `phase2_structural_edges.jsonl` | 17,840 | **load** — accepted deterministic topology |
| `phase2_stages.jsonl` | 64 | **load** — overview stages, signatures, detail links |
| `phase2_mode_routes.jsonl` | 5 | **load** — overview routes |
| `phase2_dependency_chains.jsonl` | 159 | **counted only** — Phase 4 evaluation gold; never an edge |
| `phase2_unresolved.jsonl` | 151 | audit only |
| `phase2_validation_report.json` | — | prerequisite; not copied as facts |
| `phase2_input_report.json`, `phase2_prompt_contracts.json`, `phase2_relation_coverage.json`, `preflight/*` | — | build documentation |
| `build_execution.json` | — | never read |

### 2.3 Every FGH and run-store artifact considered

| artifact | records | class | decision |
|---|---:|---|---|
| `manifest.json` | — | identity | **load** (note: its build id is at `lineage.fgh_build_id`, its set digest at `fgh_artifact_set_digest` — reading them by the Phase 1/2 field names silently yields `null`) |
| `fgh_effective_relations.jsonl` | 116 | accepted semantic fact | **load** — the only accepted semantic relations |
| `fgh_atomic_assertions.jsonl` | 3,641 | accepted semantic statement | **load** — assertion nodes |
| `fgh_structured_conditions.jsonl` | 1,349 | accepted semantic statement | **load** — condition nodes |
| `fgh_canonical_entities.jsonl` | 6,728 | lexicon | **load** — node properties, zero nodes |
| `fgh_canonical_aliases.jsonl` | 118 | lexicon | **load** — node properties, zero nodes |
| `fgh_open_mentions.jsonl` | 37,867 | retrieval signal | **load** — only the upstream-resolved rows in an evidence zone become edges |
| `full_run/accepted_overlay.jsonl` | 36,382 | retrieval enrichment | **load** — the only approved run-store stream; pinned by sha256 |
| `fgh_relation_proposals.jsonl` | 6,063 | audit | counted — 116 publish; the rest are the record of a rejection |
| `fgh_verifier_verdicts.jsonl` | 544 | audit | counted — reachable only through `effective_relations.supports[].verdict` |
| `fgh_source_family_semantics.jsonl` | 8,326 | audit | counted — **a pre-acceptance parse**; it still contains the withheld summaries |
| `fgh_accepted_items.jsonl` | 28,217 | audit | counted — already represented by the typed streams |
| `fgh_rejected_items` / `unresolved_records` / `unresolved_candidates` / `conflicts` / `applicability_candidates` / `hierarchy_candidates` / `parsed_items` / `reconciled_items` / `raw_responses` | 9,644 / 5,495 / 25,291 / 417 / 2,959 / 3,143 / 29,397 / 28,261 / 8,326 | audit | counted |
| every other `full_run/` file | — | operational | never read |
| `inputs/message_sequence_diagram/*_sequence.json` | 4 | source | **load** ❗ (see §2.5) |

### 2.4 Source chosen for each major Phase 3 field

| field | chosen source | why not the alternative |
|---|---|---|
| unit id | `phase2_retrieval_units.unit_id` | forking the id space would break every downstream reference |
| `evidence_text` | `phase2_retrieval_units[citable_view]` verbatim | Phase 1 row streams carry the same text one transformation further away |
| section/clause context | `phase2_entities.metadata_facets` | `sections.jsonl` is the same data, and two readers give two answers |
| caption, table headers | `phase2_entities.metadata_facets.{caption, header_keys}` | ditto for `tables.jsonl` / `figures.jsonl` |
| table cell values | `phase2_entities.metadata_facets.{cells, cells_by_header}` | the previous build declared these "unsupported" while the data was already loaded |
| citation locator | `phase1_output/blocks.jsonl` | **only** source; Phase 2 has no line/page number |
| document topology | `phase1_output/edges.jsonl`, normalised | **only** source |
| protocol topology | `phase2_structural_edges.jsonl` | recomputing it from the FSM JSON would be a second interpretation |
| semantic relations | `fgh_effective_relations.jsonl` | proposals are candidates; 116 of 6,063 published |
| assertions / conditions | the two typed FGH streams | `fgh_accepted_items` double-counts them |
| surfaces / aliases | `fgh_canonical_{entities,aliases}` | properties only — creating alias nodes would duplicate entities |
| mentions | `fgh_open_mentions` where `resolved_id` is already set and zone ∈ {PRIMARY, LINKED} | resolving open surfaces in Phase 3 is Phase 3 reinterpreting a Phase 2 decision |
| retrieval enrichment text | `accepted_overlay`, 11 allowlisted fields, accepted + primary-grounded | `fgh_source_family_semantics` is the pre-acceptance parse |
| protocol node enrichment | `accepted_overlay`, 13 structured fields | same filter, but stored as node properties, not as citable text |
| FSM entry/exit requirements | `inputs/message_sequence_diagram/*.json` | **only** source (§2.5) |

### 2.5 ❗ Overturned: the FSM sequence files stay an input

`PHASE3_SIX_PART_REDESIGN.md` §3.2 recommends dropping them ("their hashes and derived
provenance are already carried by the Phase 2 manifest"). **Measured, that is false.**
The four `entry_point` / `exit_point` blocks name five requirements —
`V2G20-1463`, `-1483`, `-1632`, `-1633`, `-1746` — and **none of the five appears in any
`stage.governing_requirement_ids` list, any `GOVERNS` edge, or any `BELONGS_TO_STAGE`
edge.** Dropping the input silently loses 17 marker rows over 5 real entry/exit facts.
They are kept and become `fsm_entry_requirement` / `fsm_exit_requirement` detail links.

### 2.6 Missing fields (recorded, not faked)

| wanted | status |
|---|---|
| figure image files | absent. All 230 figures have `from_image_description=true` and no image path. The description is a Phase 1-derived representation, not a quotation from pixels; the manifest and the unit record say so. |
| resolved headers for 13 tables | `header_resolution_status` is carried through on the cell scope; header-scoped exact matches keep that status rather than pretending to a header. |
| applicability for most units | 12,273 of 13,753 are `UNRESOLVED` and many dimensions are `not_computed`. Both are carried verbatim. Neither is rewritten to `COMMON`. |
| per-cell numeric semantics | only whole-cell values are indexed (§4.4). Scanning prose for numbers would be a new extraction, which is Phase 2's job. |
| a Phase 3-verifiable FGH `validation_report` digest | the FGH manifest declares 24 artifacts and their hashes; all verify. |

---

## 3. Graph-layer decision

### 3.1 The question, stated as a measurement

How many **logical layers** exist, and how many **physical artifacts** should carry them?
The test applied to each candidate layer: *what unique retrieval question does it support,
and what is lost if it is removed?*

| candidate logical layer | unique question | identity space | lost if removed |
|---|---|---|---|
| source/evidence topology | "what contains this, what precedes it, what cites it" | Phase 2 entity ids | citation neighbourhood, document order |
| deterministic protocol structure | "which message carries this field, which stage owns this requirement" | same ids | all multi-hop protocol traversal |
| verified semantic facts | "who sends this message, which timer governs it" | same ids + 4,990 statement nodes | the 79 novel verified relations and 4,990 structured statements |
| deterministic mentions | "what else names this entity" | same ids | a recall-bearing but non-grounding signal |
| protocol overview / routing | "which part of the protocol is this question about" | **different** — namespaced | the broad-query entry surface |
| retrieval projection | "which unit represents this node" | an identity (`node_id == retrieval_unit_id`) | nothing — it is a convention, not a layer |
| provenance / authority | "who says so, and how strongly" | an attribute | nothing — it is a field on every node and edge |

**Decision: five logical layers, two physical graph artifacts plus one link file.**

Four of the five layers share one node identity space and are crossed *within a single
traversal* — `requirement --MENTIONS--> message --SENT_BY--> actor` walks three of them in
two hops. Splitting them into separate files forces every consumer to union them back
together, which is exactly what the previous `layers.py` registry existed to do. What
actually distinguishes them is `authority`, and authority is a field. So they become one
`detailed_graph/` with `layer` and `authority` on every row.

The overview layer is physically separate for three measured reasons:

1. **Different identity space.** Every overview id is `overview:` + the detailed id.
   The retired protocol layer reused the structural id (an `anchor_signature` row *was*
   `stage:AC:SessionSetup`), so a bare id was not a document identity and the descent
   gates had to collapse `(node_type, node_id)` to a bare id — which is precisely why
   they could not detect a type-specific orphan (`P3-AUD-016`).
2. **Different retrieval semantics.** No overview node is citable, ever. As a separate
   file that is checkable by file, not by predicate.
3. **Different load pattern.** A broad query needs 96 nodes and 309 edges. Making Phase 4
   load 18,743 nodes and 63,643 edges to reach them is the wrong default.

### 3.2 Alternatives considered and rejected

| alternative | rejected because |
|---|---|
| one graph, `graph` attribute on every row | technically possible (ids are namespaced), but it makes "no overview node is citable" a predicate over 18,839 rows instead of a property of a file, and forces the 96-node broad-query load to page through 64k edges |
| the previous three-representation registry (structural / semantic / protocol + cross-layer links) | the three shared one identity space and one traversal; the registry was the cost of having split them |
| keeping annotation node types (`anchor_signature`, `transition_property`, `enrichment_overlay`) | 516 rows that deliberately reused the id of the node they annotate. Every value in all three is a property of an existing node — verified field by field. They are now properties. |
| keeping the 6,944 attachments | mostly transitive: `stage → message → field` materialised as `stage → field`. The detailed graph supports that hop; materialising it stores the fact twice and invites Phase 4 to count it twice. Replaced by 1,524 typed, direct links. |
| keeping the 2,988 residual rows as an artifact | every field is a pure function of `phase2_entities` + `phase2_structural_edges` under one configuration. They are a census, and they now live in the build report. |
| four+ physical graphs (one per authority) | no query consults exactly one authority; every consumer would union them |

### 3.3 Selected shape (measured, not projected)

```text
detailed_graph/nodes.jsonl      18,743   13,753 Phase 2 entities + 3,641 assertions + 1,349 conditions
detailed_graph/edges.jsonl      63,643   30,124 topology + 17,840 structural + 8,747 semantic + 6,932 mention
protocol_overview/nodes.jsonl       96   5 routes + 64 stages + 27 state families
protocol_overview/edges.jsonl      309   116 HAS_STAGE + 129 NEXT_STAGE + 64 HAS_STAGE_OCCURRENCE
protocol_overview/detail_links   1,524   1,507 stage→detail (8 roles) + 17 FSM entry/exit markers
```

Dropped versus the old 20,376/65,574: 1,624 normative units, 7 unresolved references, 1
synthetic page, 1 derived document root; 278 mention edges the narrower rule excludes.

---

## 4. Technology decisions

All timings from `phase3/backend_benchmark.json`, measured on this corpus
(18,743 nodes / 63,643 edges / 7,889 BM25 documents / 13,310 exact keys / 5,351 × 2,560
vectors) on a 2-core machine. Every graph backend returned the **same** 1,184 nodes for
the same 50-seed depth-2 BFS, so the comparison is of cost and ergonomics, not of results.

### 4.1 Graph runtime

| backend | build | BFS depth 2, 50 seeds | peak MB | edge attributes | parallel edges |
|---|---:|---:|---:|---|---|
| plain dict adjacency | 476 ms | **0.29 ms** | 11.2 | no | n/a |
| **NetworkX MultiDiGraph** | 777 ms | 0.57 ms | 33.8 | **yes** | **yes** |
| rustworkx PyDiGraph | 87 ms | 0.30 ms | 0.9 | yes | yes |
| igraph | 73 ms | 0.35 ms | 5.1 | column-oriented | yes |
| SQLite adjacency | 200 ms | 1.89 ms | 5.1 | via columns | via rows |
| DuckDB edge table | 18,141 ms | 6.46 ms (2-hop join) | 27.7 | via columns | via rows |
| Neo4j | not measured — needs a server; no network access here | | | | |

**Selected: NetworkX `MultiDiGraph`, built from canonical JSONL.** Every candidate is
sub-millisecond at this scale, so the deciding factors are the two the design actually
needs: **directed parallel edges** (a verified `SENT_BY` and a deterministic `SENT_BY`
between the same endpoints must coexist as two rows) and **arbitrary nested edge
attributes** (each semantic edge carries a list of support records including the whole
verifier verdict). rustworkx is 9× faster to build and 37× smaller, and would be the right
choice at 10⁶ edges; at 6.4 × 10⁴ its integer-index model means the caller maintains an
id↔index map for every lookup, which is complexity bought for 0.27 ms.

### 4.2 Vector search

| backend | build | search | recall@10 vs exact | extra bytes |
|---|---:|---:|---:|---:|
| **NumPy exact cosine** | 0 | 30.4 ms / 100 q | 1.000 | **0** |
| FAISS `IndexFlatIP` | 45 ms | 19.7 ms / 100 q | 1.000 | +52 MiB |
| FAISS `IVFFlat` (nlist 64, nprobe 8) | 162 ms | 26.7 ms / 100 q | **0.305** | +52 MiB |
| Qdrant local (in-memory) | 12,575 ms | 1,796 ms / 20 q | 1.000 | vectors + payload |
| Chroma ephemeral | 12,808 ms | 69 ms / 20 q | not compared | vectors + documents |

**Selected: NumPy exact cosine over the canonical matrix. `embeddings.npy` +
`rows.jsonl` IS the vector store.**

The measurement settles it without appeal to taste:

* the approximate index is **slower *and* 70 % worse** at this scale — IVF partitioning
  5,351 vectors into 64 lists is all overhead and no benefit;
* Qdrant is ~300× slower per query here (90 ms vs 0.30 ms) and costs a 12.6 s build,
  because a local-mode server round trip dominates when the whole matrix is 52 MiB;
* FAISS `IndexFlatIP` is genuinely 1.5× faster per query, at the price of a second copy
  of the same numbers and a rebuild step. 10 ms per 100 queries is not a research result.

### 4.3 FAISS / Chroma / Qdrant / Neo4j — explicit verdicts

* **FAISS — optional, rebuildable, not baseline.** Its role, if any, is a cross-check:
  `IndexFlatIP` reproduced NumPy's top-10 exactly (recall 1.000), which makes it a useful
  agreement probe. Its approximate indexes solve a scale problem this corpus does not
  have.
* **Chroma — removed.** Its collection/document abstraction duplicates three artifacts
  that already exist (`units.jsonl`, the matrix, `rows.jsonl`) and adds its own embedding
  and distance defaults. It was evaluated, not dismissed: 12.8 s to build, 3.5 ms/query,
  and no capability the design lacks.
* **Qdrant — optional experiment only.** Its payload filtering is real and would be worth
  studying *if the research question were filtered-vector retrieval*. It is not the
  baseline, and the canonical vectors never live only inside it.
* **Neo4j — out of the baseline.** It would require a server, a JVM, an import of the
  whole graph, a Cypher dependency, and a second copy of data whose canonical form is
  already portable JSONL. Its vector index would additionally co-locate a job NumPy
  solves exactly. It becomes justified only if the thesis makes *graph-database
  traversal* or *Cypher* an experimental variable — in which case it is an added arm,
  never a replacement for the JSONL.
* **ArangoDB** — same structural argument as Neo4j, with less relevant tooling.

### 4.4 Exact index

| backend | load / build | 500 lookups | on disk |
|---|---:|---:|---:|
| **sorted JSON dict** | 790 ms load | **0.028 ms** | 16.3 MB |
| SQLite table | 205 ms build | 1.94 ms | (in memory) |
| DuckDB | — | — | column store adds nothing for a point lookup |

**Selected: one sorted JSON object, `exact/index.json`.** 13,310 keys fit in memory; the
790 ms load is paid once per process; the file is directly readable by a human, which
matters for a thesis artifact. SQLite becomes the right answer only when Phase 4 needs
compound scope/class filters *without* loading the dictionary — recorded as a future
packaging option, not a present need.

### 4.5 Lexical retrieval

| backend | build | scoring | verdict |
|---|---:|---:|---|
| **`bm25s` + Phase 3 tokenizer** | 503 ms | 0.027 ms | **baseline** |
| SQLite FTS5 | 176 ms | 0.043 ms | rejected — **it owns tokenization** |
| Whoosh | not benchmarked | — | rejected — pure-Python, unmaintained, and same tokenizer objection |
| Lucene / OpenSearch | — | — | rejected — a server and a JVM for 7,889 documents |
| custom reference BM25 | — | — | **kept as a test oracle**, never as the scorer |

FTS5 is fast and capable, and that is not the point: adopting it means adopting its
tokenizer, which would re-split `V2G20-1039`, `AC_ChargeLoopReq` and `8.3.5.3.8` — the
exact identifiers this corpus is made of — and its `bm25()` ranking is not the formula the
thesis publishes. `bm25s` accepts pre-split terms, so Phase 3 keeps its tokenizer and the
formula stays explicit.

**Formula: Lucene, named in `bm25/params.json`.**

```text
idf(t)     = ln(1 + (N - df(t) + 0.5) / (df(t) + 0.5))
score(t,d) = idf(t) * f(t,d) / (f(t,d) + k1 * (1 - b + b * |d| / avgdl))
k1 = 1.2,  b = 0.75
```

The textbook Robertson numerator carries an extra `(k1 + 1)` = 2.2 here. A positive
constant cannot change within-partition ranking, so Lucene is retained rather than
changed; but it changes the raw *scale*, and `params.json` says so and tells Phase 4 to
normalise per partition before any fusion. `ReferenceBM25` implements both conventions and
validation **re-runs** the comparison against the materialised index (the previous gate
read a boolean out of a manifest the same build had written).

### 4.6 ❗ Overturned: separate partitions, and what they contain

The redesign proposed `detailed` = BM25-eligible units minus the 64 stage and 5 mode-route
units. That removes those units from lexical retrieval entirely. Measured, the overview
representation of a stage is its `routing_text`, which contains the process description
but **not** the stage's `exact_terms`. Keeping both costs 69 documents and preserves exact
lexical reachability, so the detailed partition keeps them: **7,793 detailed + 96
overview = 7,889**. Only the *dense* representation moves to the overview, because one
concept should not occupy two rows of a 2,560-dimensional matrix.

### 4.7 Full technology table

| technology | current role | possible role | advantage here | disadvantage here | class | reason |
|---|---|---|---|---|---|---|
| Python | all orchestration | same | transparent, inspectable transforms | none at this scale | **baseline** | research code should be readable |
| JSONL | units, graphs, corpus, rows | same | streamable, diffable, nested provenance survives | larger than binary | **baseline — canonical** | a human can read every artifact but the matrix |
| JSON | manifest, exact index, params, reports | same | one sorted keyed object | whole-file load | **baseline — canonical** | 13,310 keys fit in memory |
| Parquet | unused | columnar unit/edge tables | compression, column pruning | binary; nested provenance becomes awkward; needs a reader | **rejected** | no query in Phase 3 or 4 is columnar; inspectability is worth more than the bytes |
| YAML | one `phase3:` block | same | readable experiment settings | none | **baseline** | reduced from ~30 keys with dead entries to 11 consumed blocks |
| NetworkX | graph construction/validation | traversal substrate | directed parallel edges + nested attributes | slowest build (777 ms) | **baseline — runtime** | the two features the duplicate-authority design requires |
| rustworkx | not used | faster traversal at scale | 9× build, 37× memory | integer indices need an id map | **optional** | correct at 10⁶ edges, not at 6.4 × 10⁴ |
| igraph | not used | analytics (centrality, communities) | fast C core | column-oriented attributes fit nested provenance badly | **optional** | reach for it if a graph-metric experiment appears |
| Neo4j | rejected in requirements.txt | Cypher traversal arm | pattern queries, vector index | server + JVM + import + duplicate store | **rejected from baseline** | only justified if Cypher is an experimental variable |
| ArangoDB | not used | multi-model store | one store for graph + documents | same server cost, less tooling | **rejected** | no research question requires it |
| SQLite | not used | exact index / metadata filters | zero-setup relational filters, FTS5 | 70× slower point lookup; FTS5 owns tokenization | **optional (exact only)** | useful only for compound-filter packaging |
| DuckDB | not used | analytics over edges | excellent set-at-a-time joins | 18 s to load 63k edges; bounded traversal is not a join | **rejected** | wrong shape for per-hop policy |
| NumPy | fixture vectors | canonical matrix + exact search | exact, zero extra bytes, one matrix product | none | **baseline — canonical + runtime** | measured 1.000 recall at 0.30 ms/query |
| FAISS | not installed | exact cross-check | 1.5× faster exact search | second copy; IVF recall 0.305 here | **optional — rebuildable** | an agreement probe, not a backend |
| Qdrant | declared, unused | filtered-vector experiment | payload filters, collection API | ~300× slower here; duplicates vectors + metadata | **optional — rebuildable** | only if filtered retrieval is studied |
| Chroma | not used | — | easy setup | duplicates three existing artifacts; hidden defaults | **rejected** | evaluated and found to add no capability |
| `bm25s` | intended, not installed | BM25 materialisation | accepts pre-split terms; explicit variant | none | **baseline — rebuildable index** | lets Phase 3 keep its tokenizer |
| SQLite FTS5 | not used | lexical index | fast, zero setup | owns tokenization; different ranking | **rejected** | would shatter the identifiers this corpus is made of |
| Whoosh | not used | lexical index | pure Python | unmaintained, slow, same tokenizer objection | **rejected** | no advantage over `bm25s` |
| reference BM25 (Python) | oracle | oracle | makes formula disagreement visible | slow | **baseline — validation only** | the gate that re-runs the comparison |
| Qwen3-Embedding-4B | intended tier, never run | the pinned document encoder | 32K context, 2,560 dims, strong retrieval | 8 GB weights; needs a GPU | **baseline — pinned** | one model, one contract, no tiers |
| SentenceTransformers | intended, unavailable | the encoder runtime | uses the checkpoint's own pooling modules; normalised NumPy output | heavy dependency | **baseline — embedding runtime** | avoids Phase 3 reimplementing pooling |
| Transformers | indirect | tokenizer + model | the model's *own* tokenizer for length measurement | — | **baseline — pinned in the embedding env** | truncation must be measured, not assumed |
| PyTorch | indirect | inference | required by the encoder | multi-GB wheel | **baseline — embedding env only** | never imported by the CPU build |

---

## 5. Selected architecture

```text
phase3/
├── __init__.py            identities and versions
├── __main__.py            7 commands, no query command
├── config.py              one typed config; every field consumed
├── artifacts.py           canonical IO, digests, identities, atomic publish
├── inputs.py              THE upstream reader → InputBundle
├── units.py               one record per Phase 2 unit id
├── detailed_graph.py      18,743 nodes / 63,643 edges, 4 layers by authority
├── protocol_overview.py   96 nodes / 309 edges / 1,524 typed detail links
├── exact_index.py         normalisation + inversion
├── bm25_index.py          tokenizer, corpus, params, oracle, bm25s cache
├── embeddings.py          model contract, matrix, rows, exact vector search (Part F)
└── validation.py          one report; every gate can fail
```

```text
phase3_output/
├── units/units.jsonl                        [canonical] 13,753
├── detailed_graph/{nodes,edges}.jsonl       [canonical] 18,743 / 63,643
├── protocol_overview/{nodes,edges,detail_links}.jsonl  [canonical] 96 / 309 / 1,524
├── exact/index.json                         [canonical] 13,310 keys
├── bm25/{corpus.jsonl,params.json}          [canonical] 7,889 documents
├── bm25/index/{detailed,overview}/          [rebuildable]
├── embeddings/{embeddings.npy,rows.jsonl,model_contract.json}  [canonical] 5,351 × 2,560
├── manifest.json                            [non-canonical sealer]
├── validation_report.json                   [canonical]
└── build_report.json                        [non-canonical]
```

**One build id (`p3b1:`) and one artifact-set digest (`p3as1:`).** The build id hashes the
three upstream identities + the overlay sha256 + the FSM-input sha256 + the semantic config
+ schema/producer versions. It contains no path, clock, host, device, batch size or worker
count. The artifact-set digest hashes the 13 canonical files; the manifest is excluded
because it records the value, and the `bm25s` cache is excluded because its bytes depend on
a library version rather than on research content.

### 5.1 Rejected alternatives, collected

| rejected | reason |
|---|---|
| keeping ABC/DEF as separate builds and identities | five commands writing one tree from five processes is what created the lock, the staging dance and the stale-submanifest defect |
| seven manifests | they hashed each other; two identities carry the same information |
| six text views + an index-document registry | four identity spaces for one corpus; and the span/weight mismatch silently scored captions 4× |
| a fixture embedding tier | a hashed-ngram vector is not a research result, and a config value that can select one is an invitation to publish it |
| development/default/ceiling model tiers | an ablation is a config file, not a code path |
| `BuildLock` / `StagedDir` / force-retire install | one process, one build; a temp tree and a rename are sufficient |
| Phase 3 resolving open mentions itself | Phase 3 reinterpreting a Phase 2 decision; the 278 extra edges are not worth a second resolution policy |
| `state_family_group` (2 regex-derived nodes) | a second abstraction tier over 2 of 27 families; retained as a config-flag ablation, off by default |
| protocol residual artifact | a census of a configuration, derivable from two upstream files |
| query prefix in the Phase 3 identity | it changes no Phase 3 byte; it is Phase 4's |

---

## 6. Implementation sequence (as executed)

1. `artifacts.py` — serialisation, digests, identities, `OutputTree`.
2. `config.py` + the rewritten `phase3:` block — every field consumed or removed.
3. `inputs.py` — one reader; verified 52 declared upstream artifacts, 0 problems.
4. `units.py` — 13,753 records; citability gained its missing conjunct; table cells became
   exact surfaces.
5. `detailed_graph.py` — 18,743 / 63,643; 0 dangling edges; 594 corroborated facts.
6. `protocol_overview.py` — 96 / 309 / 1,524; annotation nodes became properties.
7. `exact_index.py`, `bm25_index.py` — 13,310 keys; 7,889 documents; oracle agreement re-run.
8. `embeddings.py` — document selection, model contract, matrix, rows, exact search.
9. `validation.py` — 31 gates, each able to fail; boundary scanners with planted negatives.
10. `__main__.py` — 7 commands; controlled failures; atomic publish.
11. Tests — 125, real corpus for positives, synthetic for negatives, two-location determinism.
12. `scripts/benchmark_backends.py` — the measurements in §4.

---

## 7. Known limitation carried into the implementation report

The embedding matrix cannot be produced in the environment this rewrite ran in:
`huggingface.co`, `cdn-lfs.huggingface.co` and every mirror return
`403 Forbidden` through the sandbox proxy, so no model weights can be fetched. The
embedding stage is implemented against the real SentenceTransformers path, refuses to run
against an unpinned revision, measures with the model's own tokenizer, and was exercised
end to end with a deterministic **test** encoder in a temporary directory — which the
manifest marks `encoder_kind: "test"` and gate `P3-F6` fails. See
`PHASE3_FINAL_IMPLEMENTATION_REPORT.md` §16 and `phase3/scripts/build_embeddings.sbatch`.
