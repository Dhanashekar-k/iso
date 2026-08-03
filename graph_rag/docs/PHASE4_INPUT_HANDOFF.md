# Phase 3 → Phase 4 handoff

The contract between what Phase 3 stores and what Phase 4 may do with it.
Rewritten 2026-08-03 for the Phase 3 v2 artifact set.

## 0. Hard precondition

**Phase 4 may not begin until `phase3_output/manifest.json` reports both**

```json
{"phase3_complete": true, "publishable": true}
```

Today it reports `false` on both: the embedding matrix has not been produced by the pinned
model (`phase3/PHASE3_FINAL_IMPLEMENTATION_REPORT.md` §16). A build whose matrix came from
the deterministic test encoder is marked `encoder_kind: "test"` and fails gate `P3-F6`; it
is usable for developing Phase 4 code, and it is not a research result.

Before reading anything, Phase 4 should re-verify: recompute the sha256 of every entry in
`manifest.canonical_artifacts` and compare with `manifest.artifact_set_digest`. Phase 3
writes each digest by reading the file back from disk, so a mismatch means the tree changed
after publication.

Everything below is produced by:

```bash
python -m phase3 build-cpu          # units, both graphs, exact, BM25   (~17 s)
python -m phase3 build-embeddings   # the pinned model, matrix, rows    (GPU)
python -m phase3 finalize           # validate, then manifest + report
```

## 1. Identities

| identity | meaning |
|---|---|
| `build_id` — `p3b1:…` | the semantic inputs: three upstream identities, the accepted-overlay sha256, the FSM-sequence sha256, the Phase 3 semantic config, schema and producer versions. Contains no path, clock, host, device or batch size. |
| `artifact_set_digest` — `p3as1:…` | the 13 canonical artifacts. Excludes `manifest.json` (which records it) and the rebuildable `bm25s` cache. |

Pin both in any Phase 4 result. Neither may be pinned as a literal in a test.

## 2. Artifacts Phase 4 consumes

### `units/units.jsonl` — 13,753 records, one per Phase 2 `unit_id`

| field | use |
|---|---|
| `retrieval_unit_id` | the identity. Stable from Phase 2. Never fork it. |
| `unit_type`, `authority`, `retrieval_role` | filtering and explanation |
| `citability.direct` | **the only permission to quote.** `false` means the text may inform retrieval and may never appear as a citation. |
| `evidence_text` | byte-identical to the declared Phase 2 citable view. The only quotable string. |
| `lexical_text`, `lexical_fields` | what BM25 saw. Not evidence. |
| `embedding_text` | what the encoder saw. Not evidence. |
| `exact_surfaces` | `{surface, key_class, scope_key, scope, surface_sources, alias_of}` |
| `context` | section id/title, ancestor titles, clause path, caption, table headers + `table_header_resolution_status`, stage/route/fsm ids |
| `applicability` | `{scope, mode, dimension_status}`. **`UNRESOLVED` is not `COMMON`** and `not_computed` is not `unknown`. Unknown applicability must not exclude a unit from any mode's results. |
| `channels` | `{exact, bm25, dense, evidence, graph_only}` — which indexes contain it |
| `source_links` | `{source_id, resolves_to, locator}`; the locator carries `source_line_no` / `physical_page` for a citation |
| `enrichment` | accepted overlay fields, `citable: false`, with per-claim provenance |
| `provenance` | Phase 2 unit id, source digest, which text field became `local_text` |

### `detailed_graph/nodes.jsonl` — 18,743 · `edges.jsonl` — 63,643

Node: `node_id`, `node_type`, `layer`, `authority`, `citable`, `retrieval_unit_id`,
`properties` (including `facets` from Phase 2, `derived` on transitions, and non-citable
`enrichment` on 275 nodes), `surfaces`, `evidence_refs`, `provenance`.

Edge: `edge_id` (`src|relation|dst|authority`), `src`, `relation`, `dst`, `directed`,
`layer`, `authority`, `traversal_class`, `expandable_by_default`, `logical_fact_key`
(`src|relation|dst`), `evidence_refs`, `provenance`.

Four layers: `source_topology` (30,124), `protocol_structure` (17,840), `semantic_fact`
(8,747), `mention` (6,932).

Load with `phase3.detailed_graph.to_networkx(nodes, edges)` — a `MultiDiGraph` keyed by
`edge_id`, which is what makes the parallel authority rows addressable — or with any
adjacency structure you prefer. The JSONL is the source of truth.

### `protocol_overview/nodes.jsonl` — 96 · `edges.jsonl` — 309 · `detail_links.jsonl` — 1,524

5 `mode_route`, 64 `stage`, 27 `state_family`. Ids are `overview:` + the detailed id.
**No overview node is citable, ever.** Internal edges: `HAS_STAGE` 116, `NEXT_STAGE` 129,
`HAS_STAGE_OCCURRENCE` 64. Detail links carry `detail_role` — `governing_requirement`,
`message`, `entry_transition`, `exit_transition`, `branch_transition`,
`self_loop_transition`, `detailed_stage`, `detailed_state`, `fsm_entry_requirement`,
`fsm_exit_requirement` — because the role is not recoverable from the pair (1,524 rows
collapse to 1,281 distinct pairs).

Coarse-to-fine: an overview hit must descend to a detailed node and then to a directly
citable retrieval unit before anything is quoted. Gate `P3-C7` proves every overview node
can.

### `exact/index.json` — 13,310 keys

`{"index": {normalised_key: [match, …]}}`. Every value is a list, always. A match carries
`document_id`, `target_graph` (`detailed` | `overview`), `target_id`, `node_type`,
`key_class`, `scope_key`, `scope`, `authority`, `citable`, `match_kind`
(`canonical` | `separator_variant`), `original_surfaces`, `surface_sources`, `alias_of`.

Normalise a query surface with `phase3.exact_index.normalise(surface, key_class,
strip_articles_for=payload["strip_leading_articles_for"])`. **Scope resolution is Phase
4's.** 1,425 keys are ambiguous and the index deliberately does not choose; the maximum is
372 documents for one key.

### `bm25/corpus.jsonl` — 7,889 · `params.json` · `index/{detailed,overview}/`

Partitions `detailed` (7,793) and `overview` (96) are separate indexes with incomparable
IDF. Load with `bm25s.BM25.load(path, load_corpus=False)`; map back through
`corpus.jsonl`, whose row order matches the index.

Query terms **must** be produced by `phase3.bm25_index.tokenize` — the index was built from
its output, and `bm25s`'s own tokenizer would stem and stopword-filter the identifiers this
corpus is made of.

`params.json` names the formula (Lucene, `k1 = 1.2`, `b = 0.75`) and states the
consequence: raw BM25 scores are not comparable across partitions and are not comparable
with cosine similarity. Rank or normalise per channel and partition before any fusion.

### `embeddings/embeddings.npy` — 5,351 × 2,560 · `rows.jsonl` · `model_contract.json`

L2-normalised, contiguous float32, rows in ascending `document_id`. Exact cosine is
`matrix @ query`. `rows.jsonl` gives `row`, `document_id`, `target_graph`, `target_id`,
`node_type`, `citable`, `tokens`.

`model_contract.json` carries the model id, the **pinned revision**, the tokenizer, the max
sequence length, the module list, the device, and the NumPy / Transformers / PyTorch / CUDA
versions. Build the query encoder from that contract. The **query** instruction or prefix
is Phase 4's decision and deliberately absent from Phase 3's config: it changes no Phase 3
byte.

Two caveats: 26 duplicate-text groups (52 documents) produce identical vectors, so break
ties deterministically; and the 69 stage/mode-route units have no detailed vector because
they are represented once, as overview documents.

## 3. Semantics Phase 4 must not reinterpret

1. **Only `citability.direct == true` may be quoted.** Enrichment, routing text, overview
   nodes, assertions, conditions and non-semantic blocks are never citations.
2. **Unknown applicability is non-excluding.** Do not filter out `UNRESOLVED`.
3. **Absence of scope is not `COMMON`.**
4. **`MENTIONS` and `CITES` are `expandable_by_default: false`.** Expanding across
   co-occurrence returns everything that names a message.
5. **Deduplicate by `logical_fact_key`, not by `edge_id`.** 594 logical facts carry two
   authorities on purpose; scoring them twice double-counts one fact.
6. **Audit streams are not available and must not be re-read.** 6,063 relation proposals
   exist upstream; 116 published. Phase 4 consumes Phase 3 artifacts, not Phase 2's
   rejection trail.
7. **Figure text is a Phase 1 image description**, not a quotation from pixels. Cite the
   figure and its clause.

## 4. What Phase 4 builds, and Phase 3 does not contain

Query understanding and decomposition; runtime layer and partition selection; exact, BM25,
dense and graph retrieval; expansion policy; candidate fusion; ranking and reranking;
deduplication; applicability-aware ranking; evidence-bundle construction; answer
generation; citation validation; self-reflection and retry; and retrieval evaluation
against `phase2_output/deterministic/phase2_dependency_chains.jsonl` (159 records, held as
evaluation gold and never loaded as edges).

None of these exists in Phase 3. Gates `P3-BND1..3` fail the build if one appears, and each
has a planted-defect negative test proving the scanner detects a real violation.
