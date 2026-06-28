# Graph Construction — ISO 15118-20 GraphRAG (Phase 1 → Phase 2)

This document describes how the knowledge graph is built from the OCR'd ISO
15118-20 specification, from the raw markdown through the end of Phase 2 (the
last step before the vector DB / retrieval layer). It is written as design
context for building that retrieval layer: it states the inputs, the outputs, and
what every step represents.

---

## 0. Design philosophy (read this first)

Three principles govern the whole construction and explain most decisions:

1. **Deterministic-first.** The structural graph, the requirements, the
   protocol elements, and the FSM backbone are all built by rules and regexes —
   no LLM. The LLM enters at exactly one point (Phase 2, Stage F) and only to
   *classify* dependency edges between nodes that already exist. It can never
   invent a node, a mode, or a confidence-as-truth. This keeps the graph
   reproducible and auditable.

2. **Multi-mode from the ground up.** ISO 15118-20 defines four charging modes —
   **AC**, **DC**, **WPT** (wireless), **ACDP** (pantograph) — plus a shared
   **COMMON** part. Every node and edge carries a `modes` list, and the graph can
   be *projected* down to a single mode. A retrieval query about DC must not be
   contaminated by WPT-only rules.

3. **Layered edges.** Edges are grouped into four traversal layers —
   `structure`, `reference`, `sequence`, `dependency`. Retrieval expansion should
   follow the semantic layers (`reference`, `dependency`, `sequence`) and treat
   `structure` as scaffolding, not as relevance.

---

## 0b. Build changes (current) — read before relying on older numbers

Correctness/enrichment changes layered on top of the original design (see
`README.md` → *Change log* for the file-by-file table):

- **Requirement boundary.** A requirement body now stops at the next requirement,
  heading, **table, or figure** — artifacts are no longer absorbed into normative
  text (was polluting ~498 requirements). Each artifact reference becomes a
  `requirement → table/figure` `REFERENCES` edge instead of inlined content.
- **Heading-style markers.** Markers OCR rendered as headings (`## [V2G20-…]`) are
  recognized as requirements (checked before the heading rule). Requirement count
  went 1569 → **1615**.
- **OCR `#` robustness.** A `#`-line updates the section only when its content is a
  real clause id; OCR `#`-on-prose (`## AP`, `## certificate`) no longer resets the
  clause (section-from-heading 844 → **969**). Split number/title headings
  (`### 3.1` then "access point") are handled — Phase 1 adopts the next-line title;
  Phase 2 needs only the number. Headings are still required to carry a `#` so body
  sentences like "8.5 defines…" aren't misread.
- **Table summaries = one entity.** Tables carry a one-time, model-generated
  summary as an attribute on their own tag (`<table caption summary>`), folded into
  the table node by Phase 1 and exposed as `embed_text` in Phase 2. Non-normative
  retrieval aid; rows stay authoritative.
- **LLM edge `src` fix.** Dependency-edge `src` is forced to the requirement
  `node_id` (was trusting the model → 0 accepted edges).
- **Known source gaps:** `V2G20-2194/2016/4029/1589` absent from the OCR text;
  `V20G0-2645` is a malformed FSM ref. Flagged `fsm_ref_only`, not code-fixable.

---

## 1. Inputs to the whole pipeline

| Artifact | What it is | Used by |
| --- | --- | --- |
| `stitched_iso20_spec.md` | The full spec as one stitched markdown file. Preprocessing already applied: headers/footers, page numbers, and the TOC removed; **images replaced by `<figure id="Figure N — caption"> … </figure>` text descriptions** (the multimodal step — figures become text in place). | Phase 1 |
| `iso_ocr_only_text.md` | OCR-only text of the spec (line-leading `[V2G20-####]` requirement markers preserved). | Phase 2 (requirement extraction) |
| `message_sequence_diagram/*_sequence.json` | Four message-sequence diagrams (one per mode: AC, DC, ACDP, WPT). Each has `states`, `transitions` (with `from`/`to`, `evcc_refs`, `secc_refs`), `entry_point`, `exit_point`. | Phase 2 (FSM backbone, mode tagging) |

> The figure-to-text replacement is the project's multimodal strategy: instead of
> a separate image-retrieval path, figures are converted to textual descriptions
> and embedded in place, so the entire spec is one text stream.

---

## 2. Phase 1 — Structural document graph

**Code:** `phase_1/md_pipeline.py` (+ `phase_1/kb_writer.py`)
**Input:** `stitched_iso20_spec.md`
**Output dir:** `phase1_output/`

Phase 1 turns the markdown into a faithful **document** graph: the skeleton of
sections, blocks, chunks, tables, figures, requirements, and the cross-references
between them. It does *not* model protocol behavior — that is Phase 2.

### 2.1 Steps

1. **Tokenize → blocks.** The markdown is split into ordered blocks, each
   labeled one of: `text`, `heading`, `table`, `figure`, `caption`,
   `image_description`. Block order = line order (there is no page/bbox concept;
   a single synthetic `page` node is kept only for schema parity).

2. **Sectionize.** Headings are detected by **clause-id pattern** (e.g. `7.7.3.8`,
   `Annex C`), not by `#` markers — `#` is treated as a hint only, because OCR
   loses them. Each section gets `section_id`, `clause_id`, `title`, `level`,
   `parent_clause_id`. Parent/child links form the clause tree.

3. **Build figures & tables first** (so later references can resolve). Figures
   carry caption + number; tables carry caption, header, and `rows` (each row a
   list of cell strings). Tables are exploded into `table_row` nodes.

4. **Blocks + cross-reference extraction.** For every block, regexes extract
   references to requirements (`[V2G20-####]`), figures, tables, clauses, and
   annexes. Each becomes an edge and a `reference_index` entry marked `resolved`
   or `unresolved`.

5. **Requirement nodes.** Every `V2G20-####` id seen anywhere becomes a
   `requirement` node (here it is just an id placeholder; the *text* of each
   requirement is extracted in Phase 2).

6. **Text units (chunks).** Blocks are grouped into `text_unit` chunks — the
   retrieval-grain unit, tied to a section, with `contains_text_unit` /
   `next_text_unit` links. **These chunk texts are the primary embeddable
   content for the vector DB.**

### 2.2 Node types (Phase 1)

`page`, `section`, `block`, `text_unit`, `figure`, `table`, `table_row`,
`requirement`.

### 2.3 Edge relations (Phase 1)

Structure: `has_subsection`, `contains_block`, `next_block`,
`contains_text_unit`, `next_text_unit`, `has_block`, `contains_figure`,
`contains_table`, `has_row`, `has_source_block`, `appears_in_section`.
References: `references_requirement`, `mentions_requirement`,
`references_figure`, `references_table`, `references_clause`, `references_annex`,
`table_row_references_requirement`, `referenced_by`.

### 2.4 Outputs (`phase1_output/`)

| File | Contents |
| --- | --- |
| `sections.jsonl` | Section nodes (clause tree). |
| `blocks.jsonl` | Every block with label, text, refs, prev/next. |
| `text_units.jsonl` | **Chunks** — the embeddable retrieval grain. |
| `figures.jsonl` / `tables.jsonl` | Figure and table records (tables include rows). |
| `nodes.jsonl` / `edges.jsonl` | The unified Phase 1 node and edge lists. |
| `pages.jsonl` | One synthetic page (schema parity). |
| `knowledge_base.json` | Derived, denormalized KB (optionally with reconstructed `section_text`). |
| `reference_index.json` | Every cross-reference, resolved/unresolved. |
| `artifact_catalog.json` | Id lists per artifact type. |
| `validation_report.json` | Counts + unresolved refs + figures/tables missing numbers. |
| `manifest.json` | Run stats (≈561 sections, 230 figures, 366 tables, ≈1631 requirements). |

---

## 3. Phase 2 — Layered protocol graph

**Code:** `phase_2/` package (`pipeline.py` orchestrator + `schemas`, `loaders`,
`extract`, `enrich`, `build`, `prompts`, `llm_client`).
**Inputs:** `phase1_output/`, `iso_ocr_only_text.md`, `message_sequence_diagram/`.
**Output dir:** `phase2_output/` (or a pilot dir).

Phase 2 lifts the document graph into a **protocol** graph: it gives requirements
their text and modes, reifies the message-sequence diagrams into a state/transition
backbone, extracts protocol elements (messages, fields, timers), and adds typed
dependency edges. The pipeline runs as labeled stages A–H.

### 3.1 The four edge layers (the mental model)

| Layer | Edge types | Meaning |
| --- | --- | --- |
| `structure` | `CONTAINS`, `NEXT`, `HAS_PARENT`, `HAS_ROW` | Document scaffolding (sections, chunks, rows). |
| `reference` | `REFERENCES`, `DEFINED_IN` | Explicit citations (`[V2G20-..]`), field-to-row. |
| `sequence` | `OUT_TRANSITION`, `TO_STATE`, `HAS_MESSAGE`, `HAS_RESPONSE`, `PART_OF_SEQUENCE` | The FSM/protocol order backbone. |
| `dependency` | `REQUIRES_PRECONDITION`, `DEPENDS_ON`, `CONSTRAINS`, `TRIGGERS`, `GOVERNS_TRANSITION`, `GOVERNS_MESSAGE`, `GOVERNS_FIELD`, `GOVERNS_TIMER` | Semantic dependencies. `GOVERNS_TRANSITION` is deterministic (from FSM refs); the rest are LLM-classified. |

`TRAVERSABLE_LAYERS = {reference, dependency, sequence}` — retrieval expansion
should follow these and ignore `structure`.

### 3.2 The mode system

- Modes: `COMMON, AC, DC, WPT, ACDP`. `MODE_MARKERS = AC, DC, WPT, ACDP`
  (COMMON = shared).
- Every node/edge has `modes`, plus a **derived** `mode_scope`:
  `COMMON`, `SINGLE_MODE`, `MULTI_MODE`, `ALL_MODES`, or `UNKNOWN`. `mode_scope`
  is always recomputed from `modes`, never stored as independent truth.
- A node/edge is included in a mode projection iff it is `COMMON`, the selected
  mode, or `ALL_MODES`.
- Mode is assigned from three deterministic signals: section heading ancestry
  (`heading_scope`), name prefix (e.g. `DC_…` → DC, `name_prefix`), and FSM
  membership (`fsm_membership`). When section signal and FSM signal disagree on
  the specific mode set, `mode_conflict=true` is flagged (not silently merged).

### 3.3 Stages

**Stage A — Load.** `Phase1Graph` loads the Phase 1 JSONL; `FSMStore` parses the
four `*_sequence.json` files into `FSM` objects with `FSMTransition`s.

**Stage B — Requirement extraction** (`extract.extract_requirements`, from the
OCR `.md`). A requirement is a **line-leading** `[V2G20-####]` (1–4 digits). Its
body runs until the next requirement or heading. The body is split into
**normative** blocks vs **informative** blocks (anything starting `NOTE`/`EXAMPLE`
is informative). Each requirement records: `normative_blocks`,
`informative_blocks`, `full_body`, `section_id` (resolved from the heading, with
a fallback to the containing chunk's section), `source_chunk_ids` (provenance
back to Phase 1 chunks), and `inline_refs` (other requirements it cites).

**Stage C — Mode tagging** (`extract.assign_requirement_modes`). Each requirement
gets modes by unioning section-ancestry modes and FSM-membership modes; conflicts
flagged as above.

**Stage D — FSM reification** (`enrich.build_fsm_graph`). Each FSM transition
becomes a `transition` node plus `state` nodes, wired with `OUT_TRANSITION`,
`TO_STATE`, `HAS_MESSAGE` (`<to>Req`), `HAS_RESPONSE` (`<to>Res`). Crucially, for
every requirement referenced by a transition's `evcc_refs`/`secc_refs`, a
**deterministic** `GOVERNS_TRANSITION` edge (requirement → transition) is added,
tagged with the actor (EVCC/SECC). **The FSM JSON is parsed structurally and is
never sent to the LLM.**

**Stage E — Protocol nodes** (`extract.extract_protocol_nodes`). Deterministic
extraction of: `message` nodes (from FSM state labels `<State>Req`/`<State>Res`
and from message-name patterns `…Req`/`…Res` in section titles), `field` nodes
(first column of tables whose header looks like field/parameter tables, scoped by
table id), and `timer` nodes (regex over table cells). IDs are **scoped** to
prevent name collisions (`field:<table>.<name>`, `state:<mode>:<label>`, etc.).

**Stage F — Dependency edges** (`enrich`). Two parts:
- *Deterministic* `REFERENCES` edges from each requirement's `inline_refs` (only
  if the target node exists — no dangling refs).
- *LLM-classified* edges. For each requirement, a **bounded candidate list**
  (≤25: its inline refs, section siblings, mentioned messages/timers) is built.
  The model sees one requirement's normative text + that fixed candidate list and
  must pick typed dependency edges, each with a **verbatim `evidence_quote`**, or
  answer `NO_EDGE`. Allowed LLM types: `REQUIRES_PRECONDITION`, `DEPENDS_ON`,
  `GOVERNS_MESSAGE/FIELD/TIMER`, `CONSTRAINS`, `TRIGGERS`.
  - **Acceptance is rule-based, not the LLM's call** (`enrich.validate_edge`):
    the evidence quote must be a substring of the source text, src/dst must
    exist, the type must be allowed, and modes must be compatible. Passing +
    `EXPLICIT`/`IMPLICIT` support → `ACCEPTED`; weak/failed grounding but valid
    endpoints → `QUARANTINED` (kept separately, not dropped); otherwise
    `REJECTED`.
  - This stage is **parallelized** (`--llm-concurrency`): requirements are
    independent and dispatched concurrently so the serving engine can batch them;
    results are collected in input order, so output is deterministic.

**Stage G — Assemble + project** (`build`). All node groups and edge groups are
merged (deduped on `node_id` / `src|type|dst`; modes union-merged when a node
appears in multiple layers). A **mention index** (identifier → chunk ids) is
built *outside* the graph. Then the graph is projected once per mode.

**Stage H — Validation gate** (`build.validate`). Checks: requirement coverage vs
expected count, no empty requirements, no `NOTE` leaking into normative text, no
dangling edges, FSM transition count matches, `GOVERNS_TRANSITION` present, and
**projection isolation** (no foreign-mode leakage into a mode's projection).

### 3.4 Node & edge schema (the contract)

**Node** (`schemas.make_node`): `node_id`, `node_type`, `name`, `traversable`,
`modes`, `mode_scope`, `mode_source`, `mode_conflict`, plus type-specific extras
(e.g. requirement: `normative_text`, `informative_notes`, `section_id`,
`source_chunk_ids`).
Node types: `document, section, chunk, table, table_row, figure, requirement,
state, transition, message, field, timer, response_code, actor`.

**Edge** (`schemas.make_edge`): `src`, `type`, `dst`, `layer`, `modes`,
`mode_scope`, `extraction_method` (`deterministic` / `fsm` / `llm`), plus LLM
extras (`evidence_quote`, `support`, `validation_status`, `validator_checks`,
`llm_confidence` [debug only]).

### 3.5 Outputs (`phase2_output/`)

| File | Contents |
| --- | --- |
| `phase2_unified_nodes.jsonl` | All nodes (all modes), the graph vertex set. |
| `phase2_unified_edges.jsonl` | All edges (all layers, all modes), with provenance + validation status. |
| `requirements.jsonl` | Requirements with `normative_text`, `informative_notes`, modes, provenance chunks. **Prime embeddable unit at the requirement grain.** |
| `quarantined_edges.jsonl` | LLM edges that failed strict acceptance (audit / recall recovery). |
| `mention_index.json` | identifier (requirement id / message name) → chunk ids that mention it. **Lexical bridge for retrieval.** |
| `graph_<MODE>_nodes.jsonl` / `graph_<MODE>_edges.jsonl` | Per-mode projections for AC, DC, WPT, ACDP. |
| `phase2_validation_report.json` | All Stage H checks. |
| `manifest.json` | Counts by node type, edge type, edge layer; LLM accepted/quarantined; validation pass flag. |

---

## 4. Handoff to the retrieval layer (what Phase 3 has to work with)

This is the practical context for the vector DB build.

**Embeddable text lives in three places, at two grains:**
- *Chunk grain* — `phase1_output/text_units.jsonl` (section-scoped chunk text;
  figures already inlined as text descriptions).
- *Requirement grain* — `phase2_output/requirements.jsonl` (`normative_text` per
  `V2G20-####`, with modes + source chunk ids).
- *Node labels* — message/field/timer/state `name`s and table/figure captions in
  `phase2_unified_nodes.jsonl` (good for identifier/lexical matching).

**The graph for expansion** is `phase2_unified_edges.jsonl`. Follow only the
traversable layers (`reference`, `dependency`, `sequence`); use `structure` for
context windows, not relevance. Every edge carries `modes`, so expansion can stay
mode-consistent. Confidence/quality signal lives in `extraction_method` and
`validation_status` (prefer `deterministic`/`fsm`; treat `llm` `ACCEPTED` as
strong, `QUARANTINED` as weak).

**Mode filtering** can be done two ways: pre-built per-mode projections
(`graph_<MODE>_*.jsonl`) or filtering the unified graph on `modes` at query time.

**The lexical bridge** is `mention_index.json`: a query naming `V2G20-2320` or
`SessionSetupReq` maps directly to the chunks that mention it — a cheap,
high-precision complement to dense retrieval.

**Provenance is preserved end to end:** requirement → `source_chunk_ids` →
Phase 1 chunk → section → clause tree. Any retrieved unit can be traced back to
its place in the spec, which matters for citation in answers.

### Known gaps / things to decide in Phase 3
- Phase 2 does **not** emit a single consolidated `retrieval_units.jsonl`; the
  retrieval layer must assemble embeddable units from the chunk + requirement +
  node sources above and decide the grain (chunk vs requirement vs both).
- `response_code` nodes are defined in the schema but not yet populated by
  Stage E.
- Quarantined LLM edges are recall the retriever *may* choose to use with a lower
  weight; decide a policy.
