# Phase 2 — context length report

- generated: `2026-08-02T02:11:25Z`
- model: `Qwen/Qwen3-Next-80B-A3B-Instruct`
- token source: **`qwen3_next_vendored_tokenizer_json`** (backend `hf_tokenizers`, real BPE = True)
- tokenizer id: `Qwen/Qwen3-Next-80B-A3B-Instruct:tokenizer.json@aeb13307a71acd8f`
- exact for served model: **True**
- build id: `p2b1:4dd0309243aa9e314823d6ac1ca36290`
- artifact set digest: `p2as1:bb148242920276434547551e8ea947ae`
- verdict: **SAFE TO RUN**

> Vocabulary `aeb13307a71acd8f…`, 151,669 entries. Chat-template `Qwen/Qwen3-Next-80B-A3B-Instruct:tokenizer_config.json` (`64f85b198065d0fb`, exact = True), overhead 13 tokens, included in every rendered-packet figure.

## Budget

| setting | tokens |
|---|---:|
| `max_context_tokens` | 24000 |
| `max_input_tokens` | 16384 |
| `max_output_tokens` | 4096 |
| `context_safety_margin_tokens` | 1024 |
| **effective input ceiling** | **16384** |

The effective ceiling is the smaller of `max_input_tokens` and what remains of the context window after the answer and the safety margin. It is the figure every rendered packet is checked against.

## Source material

| category | count | tok min | tok med | tok p90 | tok p95 | tok p99 | tok max | max record | over budget |
|---|---:|---:|---:|---:|---:|---:|---:|---|---:|
| `figure_caption` | 230 | 7 | 14 | 18 | 19 | 21 | 42 | `figure:26` | 0 |
| `figure_detailed_description` | 230 | 29 | 139 | 689 | 875 | 1339 | 1882 | `figure:H.12` | 2 |
| `fsm_state` | 64 | 21 | 23 | 27 | 27 | 28 | 28 | `fsm:WPT:ST5` | 0 |
| `fsm_transition` | 177 | 59 | 74 | 109 | 120 | 178 | 180 | `fsm:WPT:transition:?` | 0 |
| `normative_unit` | 1624 | 0 | 57 | 110 | 147 | 325 | 591 | `V2G20-1199` | 0 |
| `section_context_chunk` | 506 | 1 | 91 | 507 | 737 | 1418 | 2180 | `section:J.3.5#chunk:1:18aa2990ff86` | 2 |
| `source_unit` | 1033 | 1 | 49 | 201 | 334 | 781 | 1370 | `su:ordinary_prose:00ae049efe0b` | 0 |
| `table_caption` | 272 | 0 | 16 | 22 | 27 | 31 | 32 | `table:19` | 0 |
| `table_row` | 2318 | 119 | 258 | 362 | 407 | 679 | 2903 | `table:B.1:row:14` | 0 |
| `table_row_rendered_context` | 2318 | 126 | 322 | 498 | 552 | 735 | 2921 | `table:B.1:row:14` | 2 |


## Rendered prompt packets — the measurement that decides the run

- packets built and rendered: **8,368**
- packet build failures: **0**
- packets over the 16384-token ceiling: **0**
- longest packet: `table:B.15` (table_semantics) — **12,424 tokens**, 40,067 chars

| category | count | tok min | tok med | tok p90 | tok p95 | tok p99 | tok max | max record | over budget |
|---|---:|---:|---:|---:|---:|---:|---:|---|---:|
| `rendered_packet:applicability_cue` | 1515 | 2020 | 2210 | 2471 | 2777 | 5660 | 9449 | `table:B.6` | 0 |
| `rendered_packet:definition_semantics` | 73 | 3802 | 3878 | 3963 | 3983 | 4035 | 4934 | `su:definition_entry:7c9d8f7d7b70` | 0 |
| `rendered_packet:example_semantics` | 16 | 3777 | 3942 | 3994 | 3994 | 4021 | 4021 | `su:example:f1ad463ff6df` | 0 |
| `rendered_packet:field_semantics` | 803 | 3652 | 4490 | 5543 | 6371 | 6820 | 6827 | `field:BPT_Dynamic_AC_CLReqControlModeType.EVMaximumV2XEnergyRequest` | 0 |
| `rendered_packet:figure_semantics` | 230 | 4692 | 4942 | 6019 | 6311 | 7227 | 8399 | `figure:H.12` | 0 |
| `rendered_packet:fsm_semantics` | 64 | 4511 | 6499 | 8406 | 8514 | 8566 | 9856 | `state:ACDP:SessionStop` | 0 |
| `rendered_packet:note_semantics` | 547 | 3979 | 4197 | 4341 | 4396 | 4478 | 4578 | `su:note:a0fe791f35b3` | 0 |
| `rendered_packet:passage_enrichment` | 502 | 2021 | 2874 | 4175 | 5117 | 7265 | 9197 | `table:B.15` | 0 |
| `rendered_packet:relation_generate` | 520 | 2444 | 3125 | 4211 | 4657 | 5328 | 8606 | `requirement:V2G20-2644` | 0 |
| `rendered_packet:requirement_assertions` | 1620 | 4653 | 4824 | 5014 | 5128 | 5400 | 8844 | `requirement:V2G20-2644` | 0 |
| `rendered_packet:requirement_semantics` | 1620 | 2331 | 2500 | 2680 | 2806 | 3070 | 6522 | `requirement:V2G20-2644` | 0 |
| `rendered_packet:section_prose` | 338 | 3612 | 3850 | 4291 | 4517 | 6124 | 9522 | `section:J.3.5` | 0 |
| `rendered_packet:stage_narrative` | 69 | 2595 | 3911 | 4934 | 5380 | 6304 | 6362 | `stage:WPT:Authorization` | 0 |
| `rendered_packet:table_semantics` | 272 | 5095 | 5588 | 7519 | 8414 | 11737 | 12424 | `table:B.15` | 0 |
| `rendered_packet:transition_semantics` | 179 | 2150 | 2495 | 2960 | 3667 | 5980 | 6002 | `transition:WPT:16` | 0 |


## Completeness

| check | value |
|---|---|
| tables checked | 272 |
| source rows | 2,318 |
| rows delivered into packets | 2,318 |
| **rows lost** | **0** |
| figures checked | 230 |
| figure problems | 0 |

## Call plan

| prompt family | planned calls |
|---|---:|
| `applicability_cue` | 1,515 |
| `definition_semantics` | 73 |
| `example_semantics` | 16 |
| `field_semantics` | 803 |
| `figure_semantics` | 230 |
| `fsm_semantics` | 64 |
| `note_semantics` | 547 |
| `passage_enrichment` | 502 |
| `relation_generate` | 520 |
| `requirement_assertions` | 1,620 |
| `requirement_semantics` | 1,620 |
| `section_prose` | 338 |
| `stage_narrative` | 69 |
| `table_semantics` | 272 |
| `transition_semantics` | 179 |
| **planned total** | **8,368** |

Plus a **projected** 1,712 `relation_verify` calls (measured in the frozen Package 3 experiment: 79 proposals from 24 relation_generate calls). This is a forecast, not a plan — verification volume is known only after generation completes.
