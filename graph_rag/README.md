# ISO 15118-20 GraphRAG

A multi-phase pipeline that turns the OCR'd ISO 15118-20 specification into a
layered, multi-mode protocol knowledge graph.

- **Phase 1** — structural document graph from one stitched markdown file.
- **Phase 2** — layered protocol graph (requirements, modes, FSM transitions,
  and LLM-classified dependency edges).
- **Phase 3 / 4** — hybrid retrieval and agentic loop (not yet wired to the
  config file; see *Configuration* below).

All commands below are run from the repository root (`graph_rag/`).

---

## Quick start (run order)

```bash
# 0. one-time: fold model-generated table summaries into the spec (already done;
#    re-run only if you regenerate table_summaries.jsonl — always from the CLEAN base)
python tools/inject_table_summaries.py \
  --spec-md   stitched_iso20_spec.clean.md \
  --tables    phase1_output/tables.jsonl \
  --summaries table_summaries.jsonl \
  --out-md    stitched_iso20_spec.md

# 1. Phase 1 — structural graph (reads stitched_iso20_spec.md via config.yaml)
python -m phase_1.md_pipeline

# 2a. Phase 2 — full run, LLM dependency edges ON (needs the server in config.yaml [llm])
python -m phase_2.pipeline --output-root phase2_full

# 2b. Phase 2 — fast pilot, deterministic only (no server needed)
python -m phase_2.pipeline --limit 20 --disable-llm --output-root phase2_sanity20
```

See **Change log** at the bottom for what changed and why.

---

## Configuration

All stable settings live in **one file: `config.yaml`** at the repo root. Secrets
live in **`.env`** (git-ignored). You edit `config.yaml` once, then run each phase
with little or no command-line arguments.

For every setting the precedence is:

```
CLI flag  >  .env  >  config.yaml  >  built-in default
```

So a value in `config.yaml` is the default, and a command-line flag overrides it
for a single run (e.g. a pilot output directory).

### `.env` — the only secret

```
OPENAI_API_KEY=...      # the key for your LLM endpoint ("EMPTY" works for local vLLM/Ollama)
```

The model name and endpoint are **not** read from `.env` — they come from
`config.yaml`. (The project's `.env` sets `OPENAI_MODEL=gpt-4o-mini` for other
tooling; Phase 2 deliberately ignores it so it can't hijack your graph run.)

### `config.yaml` — what each variable means

Relative paths are resolved against the `config.yaml` directory, so commands work
no matter where you launch them. Cross-phase paths are defined once with YAML
anchors (`&name`) and reused with aliases (`*name`) — e.g. Phase 1's output is
literally Phase 2's input, so you only change it in one place.

**`paths:`** — shared roots, defined once.

| Variable | Meaning | Change when… |
| --- | --- | --- |
| `spec_md` | Phase 1 input: the stitched spec markdown. | The source spec file is renamed/moved. |
| `ocr_md` | Phase 2 input: OCR-only text markdown. | The OCR text file moves. |
| `fsm_dir` | Folder of the four `*_sequence.json` message-sequence diagrams. | The diagrams move. |
| `phase1_out` | Phase 1 output dir (also Phase 2's input). | You want a fresh Phase 1 build elsewhere. |
| `phase2_out` | Default Phase 2 output dir. | You want a different default location. |
| `phase3_index` | Phase 3 index dir (schema only for now). | — |

**`llm:`** — the LLM endpoint used by Phase 2.

| Variable | Meaning | Change when… |
| --- | --- | --- |
| `provider` | `server` (vLLM/TGI/Ollama) or `openai`. | Switching to the official OpenAI API. |
| `api_base` | OpenAI-compatible endpoint URL **+ port**. | Your server's host/port changes. |
| `model` | The served model id. | You deploy a different model. |
| `concurrency` | Requirements classified in parallel (in-flight requests for the server to batch; sizes both the thread pool and the HTTP connection pool). | Tuning throughput — try 16–64 on a batching server, `1` for sequential. |
| `timeout` | Per-request timeout, seconds. | Long generations time out. |

**`phase1:`** — `input`, `output_root`, `no_section_text` (skip reconstructed
section text). These default from `paths` anchors; override on the CLI for a
one-off.

**`phase2:`** — `phase1_root`, `md`, `fsm_dir`, `output_root`, and `limit`
(`null` = all requirements; set `N` for a pilot over the first N).

> **`phase3:` / `phase4:`** are present as documentation of the intended keys but
> are **not wired** yet — those scripts still take their own CLI args.

---

## Phase 1 — Structural build

`phase_1/md_pipeline.py` builds the canonical document graph from **one stitched
markdown file** (the OCR output of the spec). See
`phase_1/phase1_new_format.md` for the heading-detection design.

### Input assumptions (preprocessing already applied to the `.md`)

- Running **headers and footers** removed.
- **Page numbers** removed — both `## <n>` heading-form and bare numeric lines.
- **Table of contents** removed — content starts at `1 Scope`.
- **Images** replaced by textual `<figure id="Figure N — caption"> ... </figure>`
  description blocks.

### Run

With everything in `config.yaml [phase1]`, just run:

```bash
python -m phase_1.md_pipeline
```

To override per run (CLI wins over the config):

```bash
python -m phase_1.md_pipeline \
  --input stitched_iso20_spec.md \
  --output-root phase1_output_md      # keep a build side-by-side
```

Options: `--config PATH` (use a non-default config), `--kb-output PATH` (explicit
`knowledge_base.json` path), `--no-section-text` (omit reconstructed section text).

> Note: writing to the default `phase1_output` overwrites the previous Phase 1
> outputs. Use a different `--output-root` to keep both.

### Outputs (written to the Phase 1 output dir)

`sections.jsonl`, `blocks.jsonl`, `text_units.jsonl`, `figures.jsonl`,
`tables.jsonl`, `nodes.jsonl`, `edges.jsonl`, plus derived
`knowledge_base.json`, `reference_index.json`, `artifact_catalog.json`,
`validation_report.json`, and `manifest.json`.

### Quick verification

```bash
python -c "import json; print(json.load(open('phase1_output/manifest.json'))['stats'])"
```

Expected on `stitched_iso20_spec.md`: ~561 sections, 230 figures, 366 tables,
~1631 requirements.

---

## Phase 2 — Layered protocol graph

`phase_2/pipeline.py` consumes the Phase 1 graph, the OCR markdown, and the four
message-sequence diagrams, and produces a unified, per-mode protocol graph. It is
deterministic-first; the LLM only **classifies** dependency edges from a fixed
candidate list (it never invents nodes, modes, or confidence).

### Run

With everything in `config.yaml [phase2]` + `[llm]` and the key in `.env`:

```bash
python -m phase_2.pipeline
```

Pilot run over the first 50 requirements, into a separate output dir:

```bash
python -m phase_2.pipeline --limit 50 --output-root phase2_pilot50
```

Useful overrides (all optional; default from config): `--config`, `--phase1-root`,
`--md`, `--fsm-dir`, `--output-root`, `--limit`, `--llm-concurrency`,
`--llm-model`, `--llm-api-base`, `--disable-llm` (build the deterministic graph
only, no LLM).

### Code structure (`phase_2/`)

| Module | Role |
| --- | --- |
| `pipeline.py` | Orchestrator + CLI. Reads `config.yaml` via `grag_config`, runs stages A–H, writes outputs. |
| `schemas.py` | Node/edge schema, id helpers, mode logic and projection rules. |
| `loaders.py` | `Phase1Graph` loader, `FSMStore` (parses the sequence diagrams), JSONL IO. |
| `extract.py` | Stage B (requirements), C (mode tagging), E (protocol nodes: messages/fields/timers/response codes). |
| `enrich.py` | Stage D (reify FSM transitions into the graph backbone) and F (dependency edges: deterministic refs + parallel LLM classification). |
| `build.py` | Stage G (structural layer, assemble, per-mode projection) and H (validation gate). |
| `prompts.py` | The constrained edge-classifier prompt. |
| `llm_client.py` | OpenAI-compatible client (server or OpenAI), JSON-repair, connection pooling. |

`grag_config.py` (repo root) is the shared config loader used by **both** phases.

### How the sequence diagrams are used

The `*_sequence.json` files are parsed **structurally, never sent to the LLM**.
They drive three deterministic things: mode tagging of requirements (from
`evcc_refs`/`secc_refs`), the reified transition/state backbone, and
`GOVERNS_TRANSITION` edges. The LLM only ever sees one requirement plus a capped
candidate-node list.

### Outputs (written to the Phase 2 output dir)

`phase2_unified_nodes.jsonl`, `phase2_unified_edges.jsonl`, `requirements.jsonl`,
`quarantined_edges.jsonl`, `mention_index.json`, `phase2_validation_report.json`,
per-mode `graph_<MODE>_nodes.jsonl` / `graph_<MODE>_edges.jsonl`, and
`manifest.json`.

---

## Table summaries (one-time enrichment)

Each table carries a short, model-generated **summary as an attribute on its own
`<table>` tag** — `<table caption="Table N — …" summary="…">…</table>` — so the
summary and the table are **one entity** (mirrors the `<figure>` convention).
This is a retrieval aid only; the rows stay authoritative.

- `table_summaries.jsonl` — `{table_id, summary}`, 366 summaries (generated once).
- `tools/inject_table_summaries.py` — folds those summaries into the `<table>`
  tags. **Always read the clean base (`stitched_iso20_spec.clean.md`) and write
  the spec Phase 1 consumes (`stitched_iso20_spec.md`)** — the rewrite is not
  idempotent on an already-summarized file (the injector strips prior attrs as a
  safety net, but the clean base is the correct input).
- Phase 1 reads `summary`/`caption` straight off the `<table>` tag and stores
  `summary` on the table node; Phase 2 exposes `embed_text` (= caption + summary).

Files: `stitched_iso20_spec.clean.md` (pristine base), `stitched_iso20_spec.md`
(summarized, Phase 1 input).

---

## Change log

Recent correctness + enrichment changes (deterministic-first preserved throughout):

| Area | Change | Why / effect |
| --- | --- | --- |
| `enrich.py` | LLM dependency edge `src` is forced to the requirement's `node_id` (was trusting the model's bare `V2G20-…` id). | Bug: every LLM edge failed `src_exists` → **0 accepted**. Now they validate. |
| `extract.py` | Requirement body stops at the next requirement, heading, **table, or figure**. | Tables/figures were being absorbed into normative text (**498 → 0**); also fixes most apparent fragmentation. |
| `extract.py` + `enrich.py` | Requirements now record `table_refs`/`figure_refs` → `requirement → table/figure` `REFERENCES` edges. | Keeps the link to an artifact without merging its content (568 table + 192 figure edges). |
| `extract.py` + `pipeline.py` | Requirement markers OCR-rendered as headings (`## [V2G20-…]`) are recognized as requirements (checked before `HEADING_RE`); the coverage `expected` count includes them. | Recovered **46** dropped requirements (1569 → **1615**), incl. the long multi-condition rules. |
| `extract.py` | A `#`-line updates the section only when it's a real clause heading; OCR `#`-on-prose (`## AP`, `## certificate`) no longer wipes the current clause. Headings are still recognized only with a `#` (so body sentences like "8.5 defines…" aren't misread). | Better section attribution (heading-sourced 844 → **969**); robust to OCR hash noise. Split number/title headings (`### 3.1` + next-line title) already handled. |
| `build.py` | New validation check `no_artifact_in_normative`; table node carries `summary` + `embed_text`. | Guards against re-absorption; makes table summaries retrievable. |
| `phase_1/md_pipeline.py` | Reads `summary`/`caption` attributes off the `<table>` tag and folds them into the table node. | Table + summary = one entity, durable across re-runs. |
| `config.yaml` | Portable relative paths (`../iso_ocr_only_text.md`, `../message_sequence_diagram`); `api_base http://localhost:8000/v1`; `model Qwen/Qwen2.5-72B-Instruct`; `spec_md → stitched_iso20_spec.md`. | Same config works on Mac + cluster; full run command collapses to `--output-root NAME`. |

**Known source gaps (not code-fixable):** `V2G20-2194, 2016, 4029, 1589` do not
appear anywhere in the OCR text (OCR loss); `V20G0-2645` is a malformed FSM
reference to the existing `V2G20-2645`. These remain as flagged `fsm_ref_only`
stubs and do not fail validation.
