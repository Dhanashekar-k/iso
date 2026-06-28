# Phase 1 — Structural Build (Single Stitched `.md` Format)

## Purpose
Phase 1 turns the stitched OCR markdown of the ISO 15118-20 spec into a
**canonical document graph**. It is deterministic (regex/rule based, no LLM).
Its outputs are the source of truth consumed by Phase 2 (canonicalization),
Phase 3 (indexing) and Phase 4 (retrieval / answering).

## Input
A single stitched markdown file (e.g. `stitched_iso20_spec.md`) — one file for
the whole document, already cleaned (see preprocessing note). There is **no**
per-page JSON, **no** bounding-box coordinates, and **no** page concept.
Block order = line order in the file.

## Preprocessing note (done BEFORE Phase 1, on the `.md` itself)
- **Header & footer** running text removed — meaningless once stitched.
- **Page numbers** removed: `## <number>` heading-form artifacts (numbers > clause
  range) and bare numeric lines.
- **Table of Contents** removed — content now starts at `1 Scope`.
- **Images converted to textual descriptions**: each figure is replaced by a
  `<figure id="Figure N — caption"> ... prose description ... </figure ...>` block.
  The caption lives in the `id`; the body is the description.

## What Phase 1 does
1. **Section hierarchy** — detect clause headings, build the clause tree
   (parent/child by clause ID, e.g. `7.3.2` under `7.3`).
2. **Block segmentation** — split body into blocks: prose, requirement
   statements (`[V2G20-NNNN]`), tables, figures.
3. **Extraction** — pull requirement IDs (`V2G20-NNNN`) and cross-references to
   figures, tables, clauses and annexes from each block.
4. **Figures** — parse `<figure>` tags: caption + number from the `id`, body as
   the textual description. (No bbox/visual matching needed.)
5. **Tables** — parse inline `<table>` HTML into structured header + rows.
6. **Text units** — merge consecutive prose blocks into retrieval-sized units.
7. **Graph edges** — materialize `contains_*`, `references_*`, `has_caption`,
   `has_row`, continuation, etc.
8. **Outputs** — canonical JSONL + derived KB + reports (below).

## Heading detection rule
`#` markers are **only a hint** (some real headings lost theirs; some page
numbers gained them). A line is a clause heading when ALL hold:
- It is a **single line**.
- After stripping leading `#`, it begins with a clause ID — `\d+(\.\d+)*` or
  `Annex [A-Z]` — followed by title text (or is a bare clause ID whose title is
  the next line, as in clause 3 *Terms and definitions*).
- The whole heading is **< 10 words**.
- It is **not** a pure number (page-number artifact) and contains no `.....`
  (TOC leader).

## Outputs
`sections.jsonl`, `blocks.jsonl`, `text_units.jsonl`, `figures.jsonl`,
`tables.jsonl`, `nodes.jsonl`, `edges.jsonl`, plus derived
`knowledge_base.json`, `reference_index.json`, `artifact_catalog.json`,
`validation_report.json`, `manifest.json`.
