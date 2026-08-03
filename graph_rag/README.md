# GraphRAG over ISO 15118-20

A research-grade GraphRAG system for answering direct, broad, multi-hop and higher-order
questions over a large technical specification. The corpus is the OCR'd, stitched
ISO 15118-20 document (`inputs/reference/iso_summaries.md`).

The objective is not "retrieve the most similar chunks". It is to identify and assemble
**all** evidence a query needs — across prose, tables, figures, requirements, definitions
and protocol sequences — and to keep every claim traceable to a source record. Because the
corpus is a protocol specification, recall and completeness are prioritised over
cleverness.

This is research code for a thesis, not production software.

## The four-phase pipeline

| phase | scope | status |
|---|---|---|
| **Phase 1** | Deterministic ISO document parsing, structural extraction, source units, requirements, tables, figures, references, hierarchy, and stable provenance. | **implemented, complete, validated** |
| **Phase 2** | Deterministic protocol structure, LLM semantic enrichment, verification, canonical adjudication, reconciliation, and FGH publication. | **implemented, complete, enriched, verified, validated** |
| **Phase 3** | Retrieval substrate: input contract, retrieval units, a detailed graph and a protocol overview, exact index, BM25 corpus, embedding matrix. | **A–D complete and validated on CPU (30/31 gates); E–F implemented, one GPU job outstanding** |
| **Phase 4** | Query understanding, retrieval, hybrid fusion, ranking, reranking, reasoning, answer generation, citation validation and evaluation. | **not implemented yet; the next task** |

Phase 1 and Phase 2 are frozen. Phase 3 was rewritten on 2026-08-03; `phase4/` holds
documentation only. Phase 3 stores; Phase 4 retrieves. There is no retriever, fusion,
reranker, answer generation or retrieval evaluation anywhere in Phase 3, and three
boundary gates — each with a planted-defect negative test — fail the build if one appears.

The Phase 4 contract is `docs/PHASE4_INPUT_HANDOFF.md`. Read it first.

**One outstanding step.** The embedding matrix has not been produced by the pinned model:
this environment cannot reach `huggingface.co` or any mirror. The stage is implemented
against the real SentenceTransformers path, refuses to run against an unpinned revision,
and completes in one GPU job (`phase3/scripts/build_embeddings.sbatch`). Until then
`manifest.json` reports `phase3_complete: false` and gate `P3-F6` fails — deliberately,
rather than shipping a fixture and calling it done. See
`phase3/PHASE3_FINAL_IMPLEMENTATION_REPORT.md` §16.

## Current status

Both implemented phases are frozen and their outputs are the validated final results.

| | |
|---|---|
| Phase 1 schema | `phase1-v4` |
| Phase 1 build id | `b1:e768ca805f0e1aeeb3f10403f1e5b1e0` |
| Phase 1 artifact-set digest | `as1:eb60624facac427396210162c8efa245` |
| Phase 1 validation | passed |
| Phase 2 Pass-1 build id | `p2b1:4dd0309243aa9e314823d6ac1ca36290` (65 gates, 62 critical, 0 failing) |
| Phase 2 completed LLM run | 9,206 stage records, 0 planned calls outstanding |
| Phase 2 FGH build id | `fgh1:1aefcf8b64acdbceaba78d655841b7a0` |
| Phase 2 FGH artifact-set digest | `fghas1:546aa2c56c37b3262303f3dffd490f0b` |
| Phase 2 FGH publication | 205,902 records · 19 streams · 24 artifacts · 7/7 gates passed |

## Directory structure

```
GraphRAG/
├── phase1/                 Phase 1 implementation (frozen)
│   ├── README.md  CLAUDE.md  docs/SCHEMA.md
│   └── pipeline.py  parsing.py  source_units.py  validation.py  lineage.py
├── phase1_output/          the final validated Phase 1 artifact set
│
├── phase2/                 Phase 2 implementation (frozen)
│   ├── README.md  CLAUDE.md  docs/  scripts/vllm_serve.sbatch
│   └── pipeline.py  structural.py  packets.py  prompts.py  schemas.py
│       semantics.py  enrichment.py  publication.py  validation.py …
├── phase2_output/
│   ├── deterministic/      the Pass-1 protocol graph (no LLM)
│   ├── full_run/           the completed LLM run store (raw, immutable evidence)
│   ├── fgh/                the immutable versioned publication Phase 3 consumes
│   └── reports/            the run reports for the completed Phase 2 run
│
├── phase3/                 ABC implemented (inputs, retrieval units, three graph layers)
├── phase3_output/          manifests/ retrieval_units/ graph/ protocol_graph/ layers/
├── phase4/                 documentation only — not implemented
├── phase4_output/          empty
│
├── inputs/
│   ├── message_sequence_diagram/   the four FSM files (authoritative topology)
│   ├── tokenizer/                  the vendored exact tokenizer assets
│   └── reference/                  iso_summaries.md, stitched_iso20_spec.md
│
├── tests/                  the one active suite (phase1/, phase2/, phase3/)
├── docs/                   REPOSITORY_CLEANUP.md, PHASE3_INPUT_HANDOFF.md
├── archive/                every previous implementation, output and report
│
├── config.yaml  settings.py  requirements.txt  pytest.ini
└── README.md  CLAUDE.md  RUNBOOK.md
```

## Authoritative outputs

| what | path |
|---|---|
| Phase 1 artifact set | `phase1_output/` |
| Phase 2 deterministic graph | `phase2_output/deterministic/` |
| Phase 2 completed LLM run store | `phase2_output/full_run/` |
| **Phase 2 publication — the Phase 3 input** | `phase2_output/fgh/` |

`phase2_output/fgh/manifest.json` is the starting point for any consumer: its
`field_semantics` block states what each stream means *and what it may not be used for*.

## Setup

```bash
python -m pip install -r requirements.txt
python -m pip install pytest            # not in requirements.txt
```

Python 3.10+ . Phase 1 and the deterministic half of Phase 2 need only the standard
library plus PyYAML. The exact-tokenizer measurement path additionally uses
`tokenizers`; without it the token counter falls back to a stdlib reader of the same
vendored `tokenizer.json` and a small number of exact-backend tests are skipped.

Every path comes from `config.yaml`, which resolves relative paths against **its own
directory** (the repository root). A path given on the command line resolves against the
working directory. Neither command needs path arguments.

## Validation

None of these rebuilds anything or calls a model.

```bash
python -c "import phase1, phase2; print('imports ok')"
python -m pytest tests --collect-only -q     # collection
python -m pytest tests -q                    # the full suite
python -m phase2 --validate-only             # re-digest the installed artifacts
```

`--validate-only` re-reads every published artifact from disk and recomputes the
artifact-set digest. Expected result:

```
pass-1 output   : phase2_output/deterministic
  checks         : 14/14  problems=[]
published FGH   : phase2_output/fgh
  artifacts      : 24, mismatches=0
  declared       : fghas1:546aa2c56c37b3262303f3dffd490f0b
  recomputed     : fghas1:546aa2c56c37b3262303f3dffd490f0b
  artifact set   : MATCH
```

## Rebuild commands — reference only

**Do not run these without an explicit decision to do so.** Phase 1 and Phase 2 are
complete; their outputs are the frozen deliverable, and the Phase 2 full run costs a
multi-hour GPU deployment.

```bash
python -m phase1                # deterministic structural build, ~6 s
python -m phase2 --preflight    # Pass 1 + readiness gate, no model
python -m phase2 --full         # the full LLM run. Needs a served endpoint.
```

## Phase 3 — the retrieval substrate

Rewritten 2026-08-03. Six parts, twelve modules, one build id, one artifact-set digest.

```bash
python -m phase3 analyze            # inspect inputs and config; builds nothing
python -m phase3 build-cpu          # units, both graphs, exact, BM25   ~17 s, CPU only
python -m phase3 build-embeddings   # the pinned model, matrix, rows    GPU
python -m phase3 finalize           # validate, then manifest + report
python -m phase3 validate           # READ-ONLY
python -m phase3 status
```

There is no `query`, `retrieve`, `search` or `evaluate` command. Phase 3 stores;
Phase 4 retrieves. Gates `P3-BND1..3` fail the build if a retrieval entry point, a second
upstream reader or a reranker import appears, and each has a planted-defect negative test.

| artifact | records |
|---|---:|
| `units/units.jsonl` | 13,753 (13,318 directly citable) |
| `detailed_graph/nodes.jsonl` · `edges.jsonl` | 18,743 · 63,643 |
| `protocol_overview/nodes.jsonl` · `edges.jsonl` · `detail_links.jsonl` | 96 · 309 · 1,524 |
| `exact/index.json` | 13,310 keys · 24,851 matches |
| `bm25/corpus.jsonl` | 7,889 documents (detailed 7,793 + overview 96) |
| `embeddings/embeddings.npy` | 5,351 × 2,560 |

Five logical layers, two physical graphs. `source_topology` (30,124 edges),
`protocol_structure` (17,840), `semantic_fact` (8,747) and `mention` (6,932) share one
node identity space and are distinguished by `authority`, because a single multi-hop query
crosses them. The protocol overview is separate: namespaced ids, never citable, 96 nodes
that a broad query can load without touching 63k edges.

Technology choices are backed by measurements on this corpus, in
`phase3/backend_benchmark.json`: NetworkX for parallel edges and nested attributes; NumPy
exact cosine (0.30 ms/query, recall 1.000) rather than FAISS IVF (recall 0.305) or Qdrant
(~300× slower here); a sorted JSON dict rather than SQLite (0.028 ms vs 1.94 ms per 500
lookups); `bm25s` over Phase 3's own tokenizer rather than FTS5, which would re-split
`V2G20-1039`.

**Status: 30 of 31 gates pass; `phase3_complete: false`.** The failure is `P3-F6` — the
embedding matrix was not produced by the pinned model, because this environment cannot
reach any model host. Pin `phase3.embeddings.revision` and run
`phase3/scripts/build_embeddings.sbatch` on a GPU. Detail:
`phase3/PHASE3_FINAL_IMPLEMENTATION_REPORT.md` §16.

Read `phase3/README.md` for the contract, `phase3/CLAUDE.md` before changing anything, and
`phase3/PHASE3_FINAL_ARCHITECTURE_DECISIONS.md` before changing a technology choice.

## Next task

Not Phase 4. First: pin the embedding revision, run the one GPU job, and `finalize`.
Phase 4 may begin when `phase3_output/manifest.json` reports `phase3_complete: true` and
`publishable: true`; its contract is `docs/PHASE4_INPUT_HANDOFF.md`.
