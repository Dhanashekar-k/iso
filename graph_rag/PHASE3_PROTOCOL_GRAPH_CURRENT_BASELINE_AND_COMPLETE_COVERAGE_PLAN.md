# Phase 3 Protocol Graph — Current Baseline Audit and Complete-Coverage Plan

**Status:** plan only. No implementation performed.
**Date:** 2026-08-03
**Repository state audited:** working tree at `/Users/shekar/Desktop/ISO15118-20/graph_rag`, uncommitted (`master` has no commits).
**Verification method:** the code tree, `inputs/`, `phase1_output/`, `phase2_output/{deterministic,fgh,full_run}` and the archived pre-rewrite Phase 3 outputs were copied into a clean container and re-measured. Every number below was produced in that container by a script under `analysis/`, not read from a manifest or a prior report, unless explicitly labelled "as recorded in the archived manifest".

Confidence labels used throughout: **[Certain]** = directly measured or logically forced; **[Likely]** = strong inference from measurement; **[Unclear]** = insufficient evidence; **[Guessing]** = gap-filling.

---

## 1. Executive conclusion

**The audit prompt describes an implementation that no longer exists in the active tree.** [Certain]

`phase3/protocol_graph.py` is not in `phase3/`. The module, its 24 gates, its 35 focused tests, `protocol_attachments.jsonl`, `protocol_residuals.jsonl` and `protocol_graph_nodes.jsonl` are all in `archive/old_code/phase3_before_rewrite_20260803/`. Phase 3 was rewritten on 2026-08-03 into a twelve-module **retrieval-substrate** builder (`units, detailed_graph, protocol_overview, exact_index, bm25_index, embeddings, inputs, config, artifacts, validation, __main__, __init__`). Every count in §3 of the prompt is a faithful description of the **archived** build; I verified them against the archived manifest and they check out. They are not a description of the code that runs today.

That is not a reason to stop — the *design goal* in the prompt is still the right goal, and the archived build is still the best evidence about what that goal costs. But it changes the shape of the recommendation, and it means the prompt's preserve/modify/replace table has to be written against two baselines, not one.

The four conclusions that matter:

**(a) The current build attaches 184 of 1,631 requirements (11.3%) to the protocol layer. The archived build's 382 was bought almost entirely with edges it then quarantined.** [Certain] Of the archived build's 6,944 attachments, 3,015 (43.4%) were marked `quarantined` and excluded from authoritative traversal; 2,396 were `CONTEXTUAL_TO` and 2,351 were `EXPANDS_FROM`, both produced by co-occurrence and depth-2 expansion rules. Counting only authoritative attachments, the archived build reached **182** distinct requirements and the current build reaches **184**. The rewrite lost essentially nothing real. Re-adopting the archived attachment engine to move the headline percentage would be exactly the "optimize only for attachment percentage" failure the prompt's §24 forbids.

**(b) The deterministic ceiling on requirement→protocol attachment is 683 of 1,631 (41.9%), and 948 requirements (58.1%) have no protocol-typed path at all.** [Certain] I measured this by exhausting every ownership path that exists upstream: resolved mentions of a message/field/type/timer/response-code, plus nearest-ancestor section ownership of a typed entity, plus the existing FSM/GOVERNS edges. Clause 7 — 526 requirements, the entire transport/network/security layer — attaches at **0%** and cannot be made to attach, because it does not name application-layer messages or FSM states. **Any plan that promises high semantic attachment across the whole standard is promising something the source does not support.**

**(c) Complete coverage accounting is cheap and deterministic, and does not need an LLM.** [Certain] I implemented the placement rule as a measurement and ran it: 13,280 of 13,753 retrieval units (96.6%) carry a `section_id` that resolves in the Phase 1 clause tree; 314 more are protocol-native abstractions (transitions, stages, states, routes, FSMs) whose placement is themselves; 145 more resolve through a deterministic owner chain (type→field→message, response-code→message). **13,739 of 13,753 units (99.90%) are placed by rule; exactly 14 are not** — 11 requirements with no resolvable section, the 2 actor roles `EVCC`/`SECC`, and `response_code:FAILED_NoNegotiation`, which has no `HAS_RESPONSE_CODE` owner because it belongs to the SAP handshake. One trivial rule places the two actors (`PROTOCOL_WIDE`), leaving **12 genuine unknowns**. The LLM belongs nowhere near the coverage layer. It belongs only on the ~504 residuals that *do* have protocol candidates, and only to choose a relation, never to invent a target.

**(d) Four upstream defects and three topology losses must be fixed before any new placement work, because they silently delete real protocol facts.** [Certain]
- The overview collapses 177 FSM transitions into 129 distinct `NEXT_STAGE` (from,to) pairs and drops all 36 self-loops. 12 parallel transition pairs (24 edges) merge into 12. Loops and retries are invisible at the overview tier.
- Both builds discard the two `optional_parallel_feature` records in `ac_sequence.json` (id 33) and `dc_sequence.json` (id 41). They name `MultiplexedCommunication`, `may_start_after: ServiceSelection`, services `VAS, Internet, SystemStatus, ParkingStatus`, and four requirements (`V2G20-1591/-1592/-1984/-1985`). This is the entire evidence base for the prompt's §7.6 parallel-activity region and it is being thrown away as "degenerate".
- The FSM files cite 5 requirement IDs that do not resolve: `V20G0-2645` is a character transposition of `V2G20-2645` (which exists); `V2G20-1589`, `-2016`, `-2194`, `-4029` appear nowhere in `iso_summaries.md` or `stitched_iso20_spec.md`.
- `mode_route:CROSS_CUTTING` is a synthetic 52-stage node typed as a mode route, with `order_status: not_a_sequence`. It is an aggregation wearing an execution type.

**Recommended next coding task** (detail in §35): a single deterministic milestone — **M1 "topology repair + coverage ledger"** — that fixes the three topology losses, repairs/quarantines the 5 bad FSM refs, and adds one new canonical artifact `coverage/ledger.jsonl` giving every one of the 13,753 units exactly one final status and one primary placement. No LLM, no new node types, ~1.5 new modules, and it makes every subsequent decision measurable.

---

## 2. Design progression and corrected interpretation

The prompt's §2 narrative is sound and I am not overturning it. Three corrections, all measured:

**2.1 — The phase boundary correction is already implemented and enforced.** Gate `P3-BND2` fails the build if any module other than `phase3/inputs.py` opens an upstream path; `P3-BND1` fails if any Phase 3 module defines a query/retrieval/fusion/rerank/answer entry point. Both pass. [Certain]

**2.2 — "FSM as the initial protocol skeleton" is correct, but the FSM is smaller than the standard by an order of magnitude.** The four FSMs contain 64 state occurrences, 177 usable transitions and 191 distinct requirement references. The standard contains 1,631 requirements. **The FSM can only ever be the skeleton of ~12% of the normative content.** [Certain] The design must be honest that the FSM is a *routing* structure for a minority of the corpus, not a spine for all of it.

**2.3 — The family/occurrence split in §2.3 is already built and already correct.** 27 exact-label families, 64 occurrences, `HAS_STAGE_OCCURRENCE` 64, zero family endpoints on any executable edge. [Certain] The invariant in the prompt's §4.2 holds today. What is missing is not the family layer — it is transition identity below it.

**One interpretation I disagree with.** The prompt's §2.4 ("each state should act as an automatic expansion root", cascading state → messages → fields → timers → requirements → tables → source blocks) is what the archived build implemented, and its own numbers show the failure mode: the cascade produced 2,351 `EXPANDS_FROM` and 1,032+713+149 = 1,894 attachments through `stage→message→HAS_FIELD/…→FIELD_HAS_TYPE→HAS_FIELD` chains, and gate `G-P5d` recorded **zero-anchor units 3,434 / one-anchor 307 / multi-anchor 563** — i.e. the cascade gave more than half the anchored units *multiple* stage anchors while leaving 3,434 with none. In my own re-measurement, requirement `V2G20-1022` (clause 8.3.3.1, message header) reaches **60 of 64 stages** through the type cascade. I disagree with running the cascade as an attachment generator. **Instead:** run the cascade as a *query-time expansion policy in Phase 4*, and store in Phase 3 only the single-hop ownership edges the cascade walks. The risk in the cascade-as-storage approach is that hub types (`MessageHeaderType`, `identifierType`, `responseCodeType`) make almost every data-model requirement "belong" to almost every stage, which destroys the precision of exactly the queries the graph exists to serve.

---

## 3. Current implementation inventory (verified)

### 3.1 Active tree — `phase3/` (12 modules, 5,548 lines)

| module | lines | responsibility |
|---|---:|---|
| `inputs.py` | 958 | the **only** upstream reader; verifies 52 declared artifacts, binds identities |
| `validation.py` | 654 | 31 gates (`P3-B*`, `C*`, `D*`, `E*`, `F*`, `R1`, `BND*`) |
| `units.py` | 547 | 13,753 retrieval units; evidence/lexical/embedding text; channel assignment |
| `detailed_graph.py` | 537 | 18,743 nodes / 63,643 edges over four authority layers |
| `protocol_overview.py` | 512 | 96 nodes / 309 edges / 1,524 typed detail links |
| `__main__.py` | 487 | `analyze, build-cpu, build-embeddings, finalize, build, validate, status` |
| `config.py` | 448 | `Phase3Config.semantic_payload()` → the `p3b1:` identity |
| `embeddings.py` | 425 | Qwen3-Embedding-4B contract; refuses to run with empty `revision` |
| `bm25_index.py` | 412 | 7,889 docs / 1,297,538 weighted terms; `bm25s` lucene |
| `artifacts.py` | 276 | canonical/rebuildable classification, `p3as1:` |
| `exact_index.py` | 250 | 13,310 keys / 24,851 matches |
| `__init__.py` | 42 | package surface |

There is **no** protocol-graph module, no attachment engine, no residual artifact, no cross-cutting anchor code, and no LLM client. [Certain]

### 3.2 Archived tree — `archive/old_code/phase3_before_rewrite_20260803/`

Contains `phase3 2/` (26 source files including `protocol_graph.py`, `layers.py`, `def_*.py`), `tests_phase3/` (23 test files including `test_protocol_graph.py`), `root_docs/`, and `phase3_output_before_rewrite/protocol_graph/` with the five artifacts the prompt describes. Per `CLAUDE.md` and `config.yaml` (`reject_archive_paths: true`), `archive/` must never be read by a build. It is legitimate as *evidence about a prior experiment*, which is how this audit used it.

### 3.3 Output state

**`phase3_output/` does not exist on the device.** [Certain] `phase4_output/` exists and is empty. Phase 3 has to be rebuilt from source to be inspected at all; the counts in `phase3/README.md` and in project memory were, until this audit, unverified against the current tree.

---

## 4. Verification of current counts

### 4.1 Build

```
python -m phase3 build-cpu     →  published, exit 0, 19.0 s
```

| artifact | measured | README claim | verdict |
|---|---:|---:|---|
| `units/units.jsonl` | 13,753 | 13,753 | ✅ |
| `detailed_graph/nodes.jsonl` | 18,743 | 18,743 | ✅ |
| `detailed_graph/edges.jsonl` | 63,643 | 63,643 | ✅ |
| `protocol_overview/nodes.jsonl` | 96 | 96 | ✅ |
| `protocol_overview/edges.jsonl` | 309 | 309 | ✅ |
| `protocol_overview/detail_links.jsonl` | 1,524 | 1,524 | ✅ |
| `exact/index.json` | 13,310 keys / 24,851 matches | same | ✅ |
| `bm25/corpus.jsonl` | 7,889 docs / 1,297,538 weighted terms | same | ✅ |
| channels | evidence 13,318 / bm25 7,793 / exact 6,747 / dense 5,255 / graph_only 38 | same | ✅ |
| edge layers | source_topology 30,124 / protocol_structure 17,840 / semantic_fact 8,747 / mention 6,932 | same | ✅ |

Upstream corpus integrity was confirmed by `sha256` on both sides of the bridge: `phase1_output/manifest.json`, `phase2_output/deterministic/phase2_manifest.json`, `accepted_overlay.jsonl` (`1d725217…`), `fgh_open_mentions.jsonl`, `blocks.jsonl` and all four FSM files hash identically on the device and in the container, and the four FSM digests match `input_digests` in the archived manifest exactly. The corpus has not moved since 2026-08-02. [Certain]

### 4.2 Determinism

```
PYTHONHASHSEED unset / =1 / =999   →  identical canonical tree digest
                                      c6d612ff446f38051b8d43979da82b9569600ec1da219e73409acc3f98a94f62
```
Only `build_report.json` differs, in `runtime.seconds` and `runtime.started_utc` — both correctly classified non-canonical. **Hash-seed reproducibility: verified.** [Certain]

### 4.3 Validation

`python -m phase3 validate` → **25/26 gates pass**, one critical failure `P3-F1` ("the embedding artifacts exist"). 31 gates are defined in `validation.py`; `P3-F2…F6` do not run without a matrix. The README's "30/31" was measured against a **test encoder**, not the pinned model. **`phase3_complete` remains false and Phase 4 remains blocked** — unchanged from project memory. [Certain]

### 4.4 Tests

| suite | result |
|---|---|
| `pytest tests/phase3 -q` | **125 passed** in 45.5 s |
| `pytest tests -q` (complete local suite) | **888 passed, 1 failed, 19 skipped** in 781 s |
| the one failure | `tests/phase2/test_p2_preflight_and_tokens.py::TestTokenization::test_counter_reports_its_provenance` |

The failure is **an environment defect, not a repository defect, but it exposes a real test defect.** [Certain] The test skips when tokenizer *assets* are missing, but asserts `backend == "hf_tokenizers"`; the assets are present in `inputs/tokenizer/qwen3_next/` while the `tokenizers` library is **not listed in `requirements.txt`**. After `pip install tokenizers`, the file gives **39 passed, 13 skipped**. Fix: add `tokenizers` to `requirements.txt` and widen the skip guard to the backend, not the assets.

**Correction to project memory:** `tests/phase2/test_p2_scope_inheritance.py::test_real_corpus_common_and_resolved_counts_are_reproduced`, recorded on 2026-08-02 as a permanent archive-disagreement failure, **now passes** (54 passed, 1 skipped when run alone). That memory note is stale.

### 4.5 The prompt's §3 claims, re-measured against the archived build

| prompt claim | measured in `archive/.../protocol_graph/` | verdict |
|---|---|---|
| `phase3/protocol_graph.py` | present only under `archive/old_code/phase3_before_rewrite_20260803/phase3 2/` | **superseded** |
| 64 state occurrences | 64 (gate `G-P2a`) | ✅ |
| 177 transitions | 177 (`G-P8d` compared 177) | ✅ |
| 5 mode routes | 5 — AC, DC, WPT, ACDP + synthetic `CROSS_CUTTING` | ✅ but see §10 |
| 128 message→stage edges | 128 `BELONGS_TO_STAGE(message→stage)` | ✅ |
| 493 requirement→transition `GOVERNS` | 493 | ✅ |
| 382 requirements attached | 382 distinct — but only **182** authoritative | ✅ / misleading |
| 1,249 residual requirements | 1,249 (of 2,988 residual records) | ✅ |
| 690 undifferentiated pairs → 741 triples | 690 → 741 (`ENTRY 271 / EXIT 339 / REPETITION 131`) | ✅ |
| 24 gates passing | 24/24, 22 critical | ✅ |
| 35 focused tests | not re-run (archived suite, superseded by 125 current tests) | **unverified** |
| reproducible artifact-set digest | `p3pgas1:a3e663a82f91`, build `p3pg1:19f7dfda340b` | ✅ |
| zero cross-cutting anchors | confirmed: node types are `enrichment_overlay 275`, `transition_property 177`, `anchor_signature 64`, `state_family 27`, `state_family_group 2` | ✅ |

**The one number the prompt reports that the evidence contradicts in spirit:** "382 requirements currently attached" is true only if `CONTEXTUAL_TO` (support level `CONTEXTUAL`) and `MENTIONS_STATE` (support level `MENTION`) count as attachment. The build itself said they do not — it put 3,015 of 6,944 attachments in `traversal_class: quarantined`.

---

## 5. Current strengths and flaws

### Strengths (preserve)

1. **Input discipline.** One reader, 52 verified artifacts, identity binding that raises on any missing upstream id (including the `lineage.fgh_build_id` trap recorded in memory). [Certain]
2. **Authority as a first-class edge property, with duplicate facts retained.** 594 logical facts carry ≥2 authorities; `edge_id` includes authority, `logical_fact_key` does not. This is exactly the structure a support/authority model (prompt §18) needs, and it already exists. [Certain]
3. **Determinism and identity hygiene.** `p3b1:`/`p3as1:`; no path, clock, host or device in either; gate `R1` enforces it; byte-identical across hash seeds.
4. **Non-expanding relations are marked.** `MENTIONS`/`CITES` = 16,257 edges flagged `non_expandable`. Without this the graph is a co-occurrence soup.
5. **Namespace separation of the two graphs** (`overview:` prefix, gate `C5`) — an overview stage can never be cited as evidence.
6. **The family layer is already correct** (§2.3 above).

### Flaws (fix)

| # | flaw | measurement | severity |
|---|---|---|---|
| F1 | Overview collapses transitions to `(from,to)` | 177 transitions → 129 `NEXT_STAGE` edges; 36 self-loops dropped; 12 parallel pairs merged | **high** — violates prompt §11 and §4.3 |
| F2 | `optional_parallel_feature` records discarded | 2 records, 4 services, 4 requirements, 0 representation | **high** — deletes the parallel-activity region |
| F3 | `mode_route:CROSS_CUTTING` | 52 `HAS_STAGE` edges from a node whose own `order_status` is `not_a_sequence` | medium — type confusion |
| F4 | Requirement→transition role typing lost in the rewrite | archived 741 typed triples → current 690 flat `governing_requirement` links | medium |
| F5 | 5 unresolvable FSM requirement refs, silently dropped | `V20G0-2645` (typo), `-1589`, `-2016`, `-2194`, `-4029` | medium — silent data loss |
| F6 | No coverage accounting of any kind | 12,952 of 18,743 nodes cannot reach a protocol node within 2 hops; nothing records that | **high** — the whole subject of this plan |
| F7 | 4 of 6 applicability dimensions never computed | `connection`, `control`, `directionality`, `service_variant` = `not_computed` on all 4,339 scoped entities | **high** — blocks §10 |
| F8 | `tokenizers` missing from `requirements.txt`; test skip-guard keyed on assets not backend | 1 failing test on a clean host | low |
| F9 | `phase3_output/` absent on the device | build must be re-run to inspect anything | low (operational) |
| F10 | 8 messages have no stage | `ACDP_SystemStatus{Req,Res}`, `MeteringConfirmation{Req,Res}`, `VehicleCheckIn{Req,Res}`, `VehicleCheckOut{Req,Res}` | medium — these are precisely the parallel/VAS and ACDP-specific messages |

**F10 and F2 are the same finding seen from two sides.** [Likely] The unstaged messages are the multiplexed/value-added set and the ACDP check-in/check-out pair; the discarded FSM records describe exactly the multiplexed capability. Representing the parallel region would give 4–6 of the 8 orphan messages a home.

---

## 6. Requirement-source audit

**Authority order used, as the prompt directs:** Phase 1 `requirements_index.jsonl` + `normative_units.jsonl` for identity, ownership, exact body and provenance; `sections.jsonl` for clause path and ancestry; `iso_summaries.md` for surrounding context and for cross-checking existence. Where the two disagreed I recorded which source supplied the field; no text was silently merged.

| property | value |
|---|---|
| requirement records | **1,631** |
| `role_status` | defined 1,624 / reference_only 7 |
| `ownership_status` | owned 1,620 / no_definition 7 / unresolved_conflict 4 |
| `definition_kind` | prose 1,612 / table_row 8 / null 11 |
| `normative_completeness` | single_block 1,233 / assembled 379 / table_row 8 / duplicate_conflict 4 / null 7 |
| `duplicate_class` | none 1,627 / materially_conflicting 4 |
| `anchor_marker_only` | 145 true |
| `section_source` | phase1_normative_unit 1,612 / phase1_table_row 8 / unresolved 11 |
| normative units | 1,624 |

Dominant modal verb, first match per requirement: **shall 1,444, shall not 90, should 33, may 19, should not 1, "is required to" 1, no modal 43.** [Certain] 94.0% of requirements are `shall`-class. A normative-strength facet is therefore near-constant and **not worth a graph dimension**; store it as a unit property only.

**Cross-check against `iso_summaries.md`:** 4 requirement IDs referenced by the FSM (`V2G20-1589`, `-2016`, `-2194`, `-4029`) occur **zero** times in either `iso_summaries.md` or `stitched_iso20_spec.md`. `V2G20-2645` occurs once; the FSM writes it as `V20G0-2645`. Phase 1 is right and the FSM input is wrong. [Certain]

---

## 7. Phase 1 and `iso_summaries.md` requirement analysis

### 7.1 Where the requirements live

| region | requirements | attached (v2) | attach % |
|---|---:|---:|---:|
| Clause 8 — Application layer messages | 1,020 | 179 | 17.5% |
| Clause 7 — Basic requirements for V2G communication | 526 | 0 | **0.0%** |
| Annex B — Certificate profiles (normative) | 46 | 0 | 0.0% |
| Annex C — Specification of identifiers (normative) | 23 | 0 | 0.0% |
| Annex E — Basic PPD for interoperability (informative) | 4 | 0 | 0.0% |
| Clause 5 — Conventions | 1 | 0 | 0.0% |
| unresolved section | 11 | 0 | 0.0% |
| **total** | **1,631** | **179** (+5 overview-only = **184**) | **11.3%** |

### 7.2 The residual population, by owning clause

Top clauses by residual count (of 1,452 residuals measured against detailed-graph edges):

| clause | title | residuals |
|---|---|---:|
| 8.3.5 | Complex data types | 268 |
| 8.3.4 | Request and response definitions | 243 |
| 7.7.3 | Transport layer security (TLS) | 193 |
| 7.9.2 | Message security | 79 |
| 8.6.4 | Request-response message sequence requirements | 71 |
| 7.10.1 | SECC discovery protocol | 67 |
| 8.6.3 | ResponseCode handling | 60 |
| 8.5.6 | V2G message synchronization for AC and DC with IEC 61851 | 57 |
| 7.3.2 | Certificate and key management | 48 |
| 8.4.3 | Selection of service and service parameters | 35 |
| 7.5.1 | Data link layer security for WLAN | 35 |
| 7.4 | V2G communication states and data link handling | 25 |
| 8.5.5 | Session setup and ready to charge | 24 |
| 8.6.5 | Multiplexed communication | 21 |
| 8.5.4 | Message sequence and communication session | 20 |

**Reading this table is the whole design problem.** [Certain] 511 residuals sit in 8.3.4/8.3.5 — the data model, attachable in principle through message and type ownership. 526 sit in Clause 7 — network, transport, TLS, EXI, SECC discovery — which the application-layer FSM does not touch at all. 8.6.x and 8.5.x are sequencing and timing rules that *are* about protocol flow but are written about message pairs and response codes rather than about states.

Note **7.4 "V2G communication states and data link handling", 25 requirements, 0 attached.** This is the one clause whose title asserts it is about protocol states. It is a `POSSIBLE_FSM_GAP` candidate and should be inspected requirement-by-requirement in M3 before any general rule is applied to it. [Likely]

### 7.3 The deterministic ceiling — exhaustive measurement

For each of the 1,452 residuals I enumerated every path to a protocol node (`stage`, `state`, `transition`, `mode_route`) that exists in the published upstream:

| path | residuals reached |
|---|---:|
| resolved `MENTIONS` of a message → `BELONGS_TO_STAGE` | 289 |
| resolved `MENTIONS` of a field → `HAS_FIELD` → message → stage | 129 |
| resolved `MENTIONS` of a complex type → `FIELD_HAS_TYPE` → field → message → stage | 23 |
| resolved `MENTIONS` of a timer or response code | 148 |
| nearest-ancestor section defines a typed entity that reaches a stage | 212 |
| **union (deduplicated)** | **504 (34.7% of residuals)** |
| **no deterministic protocol path whatsoever** | **948 (65.3% of residuals; 58.1% of all requirements)** |

**Ceiling: 184 + 504 = 683 of 1,631 = 41.9%.** [Certain] Everything above that line requires either new upstream extraction or model inference. Any milestone that promises more than ~42% *grounded* attachment is over-claiming.

Two additional signal facts: `has_section` is available for 99.5% of residuals (the basis of the coverage layer), and 222 residuals have a typed owner in their section ancestry whose entity reaches **no** stage — these are data-model definitions used only by unstaged messages or by nothing at all.

### 7.4 Node-level reach (the block-accounting scale)

| node type | total | reaches protocol in 1 hop | in 2 hops | never (≤2) |
|---|---:|---:|---:|---:|
| block | 5,960 | 63 | 1,130 | 4,767 |
| assertion | 3,641 | 0 | 283 | 3,358 |
| table_row | 2,318 | 49 | 189 | 2,080 |
| requirement | 1,631 | 179 | 319 | 1,133 |
| condition | 1,349 | 0 | 196 | 1,153 |
| source_unit | 1,033 | 23 | 131 | 879 |
| field | 803 | 2 | 253 | 548 |
| section | 692 | 0 | 122 | 570 |
| table | 272 | 12 | 71 | 189 |
| figure | 230 | 1 | 63 | 166 |
| complex_type | 110 | 0 | 2 | 108 |
| datatype | 90 | 0 | 9 | 81 |
| definition | 71 | 0 | 8 | 63 |
| message | 62 | 54 | 7 | 1 |
| response_code | 45 | 0 | 43 | 2 |
| timer | 28 | 4 | 14 | 10 |

**12,952 of 18,743 nodes (69.1%) cannot reach the protocol layer within two hops.** [Certain] This is the number the coverage layer exists to account for.

---

## 8. ISO document-region analysis

| region | sections | blocks | requirements | tables | figures | source units |
|---|---:|---:|---:|---:|---:|---:|
| Clause 1 Scope | 1 | 7 | 0 | 0 | 1 | 2 |
| Clause 2 Normative references | 1 | 60 | 0 | 0 | 0 | 2 |
| Clause 3 Terms and definitions | 72 | 283 | 0 | 0 | 0 | 102 |
| Clause 4 Abbreviated terms | 1 | 70 | 0 | 1 | 0 | 2 |
| Clause 5 Conventions | 5 | 27 | 1 | 0 | 0 | 8 |
| Clause 6 Document overview | 1 | 4 | 0 | 0 | 1 | 1 |
| Clause 7 Basic requirements | 118 | 1,416 | 526 | 29 | 29 | 323 |
| Clause 8 Application layer messages | 378 | 3,129 | 1,020 | 202 | 182 | 423 |
| Annex A (normative) XML schema | 1 | 18 | 0 | 0 | 1 | 1 |
| Annex B (normative) Certificate profiles | 37 | 336 | 46 | 35 | 0 | 67 |
| Annex C (normative) Identifiers | 15 | 81 | 23 | 0 | 0 | 12 |
| Annex D (informative) ACDP coordinates | 3 | 22 | 0 | 0 | 1 | 5 |
| Annex E (informative) Basic PPD | 7 | 34 | 4 | 2 | 1 | 6 |
| Annex F (informative) Renegotiation sequences | 3 | 13 | 0 | 0 | 0 | 3 |
| Annex G (informative) VAS association | 1 | 15 | 0 | 0 | 0 | 1 |
| Annex H (informative) Application of certificates | 33 | 262 | 0 | 2 | 13 | 54 |
| Annex I (informative) Measurement tolerances | 1 | 9 | 0 | 1 | 0 | 2 |
| Annex J (informative) Absolute pricing examples | 13 | 173 | 0 | 0 | 1 | 18 |
| FRONT matter | 1 | 1 | 0 | 0 | 0 | 1 |
| unresolved | — | — | 11 | — | — | — |
| **total** | **692** | **5,960** | **1,631** | **272** | **230** | **1,033** |

**A Phase 1 defect worth recording:** annex root sections carry `clause_id = "Annex A"` with `title = "(normative)"`, while their children carry `clause_id = "B.1"` etc. Any naive `clause_id.split('.')[0]` regionaliser lumps every annex root into one bucket and loses Annexes A, G and I entirely (they have no numbered children). Region derivation must walk `ancestor_clause_ids` and test for the `"Annex "` prefix first. [Certain] I hit this defect while writing the measurement and the corrected mapper is what produced the table above.

**Pre-protocol region (prompt §2.8, §13).** Measured, the smallest useful controlled set is **five**, not one bucket and not eight:

1. `SCOPE_AND_OVERVIEW` — Clauses 1 and 6 (11 blocks). Answers "what is ISO 15118-20".
2. `NORMATIVE_REFERENCES` — Clause 2 (60 blocks). Reference-only; excluded from protocol expansion.
3. `TERMINOLOGY` — Clauses 3 and 4 (353 blocks, 152 definitions, 81 abbreviations). Already has its own node types.
4. `CONVENTIONS` — Clause 5 (27 blocks, 1 requirement).
5. `ARCHITECTURE_AND_COMMUNICATION_MODEL` — the subset of Clause 7 that is architectural rather than layer-specific (7.1–7.2 and the introductory blocks of 7.4). [Unclear] Exact boundary needs the clause-by-clause read in M3; do not guess it in the schema.

I recommend these be **coverage statuses plus section anchors, not new node types.** Clause 3/4 already produce `definition` and `abbreviation` nodes; Clauses 1, 2, 5, 6 produce 98 blocks total and a node for each would be publication furniture in graph clothing.

---

## 9. FSM and state-family analysis

| mode | states | declared transitions | usable | special records | self-loops | parallel pairs | parallel edges | terminal (→SessionStop) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| AC | 13 | 33 | 32 | 1 | 6 | 1 | 2 | 10 |
| DC | 16 | 42 | 41 | 1 | 9 | 1 | 2 | 12 |
| WPT | 17 | 46 | 46 | 0 | 10 | 1 | 2 | 11 |
| ACDP | 18 | 58 | 58 | 0 | 11 | 9 | 18 | 23 |
| **total** | **64** | **179** | **177** | **2** | **36** | **12** | **24** | **56** |

**27 exact-label families.** Membership: 11 families in all four modes, 4 in two modes, 12 in one mode. [Certain]

- All four: `Authorization, AuthorizationSetup, CertificateInstallation, PowerDelivery, ScheduleExchange, ServiceDetail, ServiceDiscovery, ServiceSelection, SessionSetup, SessionStop, SupportedAppProtocol`
- Two (DC + ACDP): `DC_CableCheck, DC_ChargeLoop, DC_ChargeParameterDiscovery, DC_PreCharge`
- One mode: `AC_ChargeLoop, AC_ChargeParameterDiscovery` (AC); `DC_WeldingDetection` (DC); `WPT_AlignmentCheck, WPT_ChargeLoop, WPT_ChargeParameterDiscovery, WPT_FinePositioning, WPT_FinePositioningSetup, WPT_Pairing` (WPT); `ACDP_Connect, ACDP_Disconnect, ACDP_VehiclePositioning` (ACDP)

**Normalization rule (prompt §11):** none is required. Families are already exact string equality on `states[].label`. Do not introduce any normalization — the four `DC_*` labels shared by DC and ACDP are shared *because the standard reuses the DC label in the ACDP diagram*, which is a source fact, not a fuzzy match. [Certain]

**Invariants — measured on the current build:** every occurrence belongs to exactly one exact-label family (64 `HAS_STAGE_OCCURRENCE` edges, no multi-membership); **zero** executable transitions connect family nodes; all `NEXT_STAGE` edges are mode-scoped (0 cross-mode). The prompt's §4.2 invariant **holds today.** [Certain]

**The two `optional_parallel_feature` records, verbatim:**

```json
{"id": "33", "type": "optional_parallel_feature", "label": "MultiplexedCommunication",
 "may_start_after": "ServiceSelection",
 "services": ["VAS", "Internet", "SystemStatus", "ParkingStatus"],
 "evcc_refs": ["V2G20-1591", "V2G20-1592"],
 "secc_refs": ["V2G20-1984", "V2G20-1985"],
 "note": "This is an optional parallel/multiplexed communication capability, not a mandatory
          sequential transition in the main charging FSM."}
```
(identical in `dc_sequence.json` as id 41; absent from WPT and ACDP).

The source itself supplies the semantics, the trigger state, the service list and the governing requirements. **There is no inference to make.** This is the highest-value, lowest-risk addition in the entire plan.

---

## 10. Transition and loop analysis

### 10.1 What is lost today

| level | representation | transitions represented | loops | parallel edges |
|---|---|---:|---|---|
| detailed graph | `transition` nodes + `FROM_STATE`/`TO_STATE`/`HAS_TRANSITION` (177 each) | **177** | preserved | preserved |
| protocol overview | `NEXT_STAGE` keyed on `(src,dst)` from `phase2_stages.successor_stage_ids` | **129** | **all 36 dropped** | **12 merged** |
| overview detail links | `entry_transition` 177, `exit_transition` 177, `branch_transition` 171, `self_loop_transition` 36 | 177 | preserved | preserved |

So the transition facts survive in two places and are destroyed in the one place a high-level traversal actually walks. [Certain] A Phase 4 query "what normally precedes PowerDelivery" that walks `NEXT_STAGE` gets a set of predecessors with no way to tell a forward edge from a return loop; it must fall back to detail links to recover the distinction that the archived build published directly (`transition_class: forward | self_loop | terminal`, `is_return_loop: true/false`).

### 10.2 Recommendation

**Modify, do not replace.** Keep `NEXT_STAGE` for cheap reachability, but:

1. Add `transition_ids: [...]` to every `NEXT_STAGE` edge, so the 12 merged pairs remain enumerable.
2. Emit `SELF_TRANSITION` edges for the 36 self-loops (a self-loop is a fact about a stage, not a step between stages).
3. Add `transition_class ∈ {forward, return_loop, self_loop, terminal}` computed deterministically: `self_loop` iff `from == to`; `terminal` iff `to == SessionStop`; `return_loop` iff the edge closes a cycle against the breadth-first order from the mode's entry state; else `forward`. This reproduces the archived build's `transition_classes` (AC: forward 16, self_loop 6, terminal 10) which I re-derived and confirmed. [Certain]
4. **Never** identify a transition by `(from,to)` in any id. Use the source `transition.id` within the mode.

### 10.3 Requirement→transition role typing (prompt §4.1)

The archived build decomposed 690 requirement/stage pairs into 741 triples with roles `GOVERNS_ENTRY_TO` (271), `GOVERNS_EXIT_FROM` (339), `GOVERNS_REPETITION_OF` (131). The current build kept the 690 pairs flat as `detail_role: governing_requirement`.

**Restore the decomposition, rename the roles.** The prompt's §4.1 objection is correct and I agree with it: a requirement referenced on an incoming transition is not a precondition. Use:

```
INCOMING_TRANSITION_CONTEXT   (was GOVERNS_ENTRY_TO,       271)
OUTGOING_TRANSITION_CONTEXT   (was GOVERNS_EXIT_FROM,      339)
SELF_LOOP_CONTEXT             (was GOVERNS_REPETITION_OF,  131)
TERMINAL_TRANSITION_CONTEXT   (new: outgoing edges whose target is SessionStop)
```

These are **topological**, `authority: fsm_derived`, and carry no temporal or causal claim. Promotion to `PRECONDITION_FOR` / `POSTCONDITION_OF` requires the semantic evidence rules in §13, and I expect the promotable population to be small. [Guessing — no measurement exists yet; M4 will measure it.]

---

## 11. Mode and sub-mode discovery

### 11.1 The blocking measurement

Phase 2 declares six applicability dimensions. Across all 4,339 scoped entities:

| dimension | resolved | status distribution |
|---|---|---|
| `mode` | 1,478 | explicit 1,356 / inherited 73 / effective 49 / conflict 2 / unknown 2,859 |
| `transfer_family` | 1,249 | explicit 1,164 / inherited 48 / effective 37 / conflict 2 / unknown 2,859 / not_computed 229 |
| `connection` | **0** | `not_computed` × 4,339 |
| `control` | **0** | `not_computed` × 4,339 |
| `directionality` | **0** | `not_computed` × 4,339 |
| `service_variant` | **0** | `not_computed` × 4,339 |

At requirement level: `mode` explicit 408 / inherited 25 / unknown 1,198; `control`, `connection`, `directionality`, `service_variant` **`not_computed` for all 1,631**. [Certain]

**I disagree with proceeding as if a data-driven sub-mode model can be read from Phase 2.** The fields exist; the values were never produced. Here is what I would do instead: **derive sub-mode facets inside Phase 3 from source-anchored vocabulary, publish them as facets with evidence quotes, and gate them behind an explicit `derived_in_phase3` provenance flag** so nobody later mistakes them for upstream facts. The risk in the alternative — asking Phase 2 to recompute — is that it re-opens a frozen phase for a dimension the prompt itself says must be data-driven, and the discovery evidence lives in Phase 1 text either way.

### 11.2 What the source actually supports

Term census over the 1,620 requirement bodies and 691 section titles:

| candidate dimension | requirement hits | section-title hits | verdict |
|---|---:|---:|---|
| certificate / PKI | 304 | 74 | strong (topic, not mode) |
| communication session | 202 | 25 | strong (topic) |
| timer / timeout | 187 | 5 | strong (topic) |
| TLS / signature / cipher | 178 | 13 | strong (topic) |
| error / FAILED_ / WARNING_ / terminate | 135 | 10 | strong (topic) |
| renegotiation | 66 | 3 | medium (topic) |
| pause / resume | 51 | 1 | medium (topic) |
| private environment / private SECC | 48 | 10 | **sub-mode candidate: environment** |
| PnC | 36 | 2 | **sub-mode candidate: authorization** |
| wireless (WLAN) | 32 | 5 | **sub-mode candidate: communication** |
| wired (PLC / IEC 61851) | 29 | 1 | **sub-mode candidate: communication** |
| EIM | 20 | 1 | **sub-mode candidate: authorization** |
| Scheduled control | 19 | 2 | **sub-mode candidate: control** |
| VAS / value-added service | 15 | 2 | **sub-mode candidate: service variant** |
| BPT / bidirectional | 13 | 5 | **sub-mode candidate: directionality** |
| Dynamic control | 12 | 2 | **sub-mode candidate: control** |
| public environment | 2 | 0 | too thin |
| generator mode | 1 | 0 | too thin |
| conformance | 1 | 0 | reject |

**Recommended dimensions and membership rule.** Five, each with a closed source-derived value set, published as unit facets:

| dimension | values | discovery evidence |
|---|---|---|
| `mode` | AC, DC, WPT, ACDP | already resolved upstream for 1,478 entities; keep |
| `control` | Scheduled, Dynamic | complex types `Scheduled_SEResControlModeType`, `Dynamic_SEResControlModeType`, `Dynamic AC CLRes Control Mode Type` are section titles — **the standard names them structurally, not just in prose** |
| `authorization` | EIM, PnC | `authorizationType` enumeration + `EIM_AReqAuthorizationMode` / `PnC_ASResAuthorizationMode` complex types |
| `directionality` | unidirectional, BPT | `BPT` appears in 5 section titles; `EnergyTransferServiceList`/`ServiceListType` carries the BPT services |
| `environment` | public, private | 48 requirements + 10 section titles name `private environment`/`private SECC`; Annex H.2 is dedicated to it |

`service_variant` (VAS/Internet/SystemStatus/ParkingStatus) should **not** be a mode dimension — it is precisely the parallel-activity region (§9), and the FSM already names its four members. Model it there. [Certain]

**Do not create a node per combination.** 4 modes × 2 control × 2 auth × 2 directionality × 2 environment = 64 hypothetical combinations against 1,478 mode-resolved entities. Facets, not nodes. The prompt's §10 is right and I am adopting it unchanged.

**Allowed applicability values must include `UNKNOWN` and it must not collapse to `COMMON`.** Gate `P3-B5` already enforces "applicability is never rewritten to COMMON" and passes. Keep that gate and extend it to the new dimensions. [Certain]

---

## 12. Coverage-placement model

### 12.1 The vocabulary (reduced from the prompt's 13 to 8)

The prompt offers 13 candidate categories and invites reduction. Measured against what the corpus can actually distinguish:

| status | meaning | measured population (projected) |
|---|---|---|
| `PROTOCOL_STATE_PLACEMENT` | primary placement is a state family or occurrence | ~184 requirements + 54 messages + their owned fields/timers/codes |
| `PROTOCOL_TRANSITION_PLACEMENT` | primary placement is a specific transition | the 177-transition neighbourhood |
| `MODE_PLACEMENT` | mode-scoped but not state-scoped | requires the §11 facets; unmeasured |
| `PROTOCOL_WIDE_PLACEMENT` | applies across the protocol; no state or mode narrows it | Clause 7 bulk, 8.3.3 header, 8.6.3 response codes |
| `DATA_MODEL_PLACEMENT` | defines syntax/types used by messages, not behaviour | 8.3.5 (268 residuals), 8.3.4 field definitions |
| `DOCUMENT_CONTEXT_PLACEMENT` | scope, references, terminology, conventions, overview | Clauses 1–6 (451 blocks) |
| `ANNEX_PLACEMENT` | primary home is an annex; carries the annex's typed relation | Annexes A–J (963 blocks, 73 requirements) |
| `UNRESOLVED` | no defensible placement; retrievable, excluded from expansion | 11 requirements + whatever M2 cannot place |

Dropped as unnecessary: `INTRODUCTORY_PLACEMENT` (subsumed by `DOCUMENT_CONTEXT_PLACEMENT`), `SUBMODE_PLACEMENT` (a facet, not a placement), `STATE_FAMILY_PLACEMENT`/`STATE_OCCURRENCE_PLACEMENT` (one status, with the target id distinguishing them), `CROSS_CUTTING_PLACEMENT` (cross-cutting membership is a *secondary* placement by construction — see §20), `REFERENCE_ONLY` (a `DOCUMENT_CONTEXT_PLACEMENT` with `expandable: false`), `OUT_OF_PROTOCOL_FLOW` (not a placement — it is the *reason* a placement is `DATA_MODEL` or `DOCUMENT_CONTEXT`), `EXCLUDED_WITH_REASON` (see below).

**On `EXCLUDED_WITH_REASON`:** Phase 1 already marks 38 blocks `is_semantic_evidence: false` (boilerplate) and gate `P3-B4` already proves they enter no channel. Excluding publication furniture is done and does not need a coverage status; the ledger records those 38 with `excluded_upstream: true` and a `boilerplate_rule` reason. [Certain]

### 12.2 The primary-placement algorithm — deterministic, one pass

```
for each retrieval unit u in units.jsonl:                       # 13,753
    if u.unit_type in {transition, stage, state, mode_route, fsm}:
        primary := PROTOCOL_{STATE|TRANSITION}_PLACEMENT, target := itself
        continue                                                # 314 units
    if u has a governing FSM/GOVERNS/BELONGS_TO_STAGE edge:
        primary := PROTOCOL_STATE_PLACEMENT or _TRANSITION_PLACEMENT
        continue                                                # the 184 + owned entities
    sid := u.context.section_id                                  # 13,280 units
    if sid is null:
        sid := section_of(deterministic_owner_chain(u, max_hops=3))   # 145 units:
                                                                 #   type   → field → message
                                                                 #   rc     → message
                                                                 #   timer  → message
    if sid is null and u.unit_type == actor_role:
        primary := PROTOCOL_WIDE_PLACEMENT                       # actor:EVCC, actor:SECC
        continue
    if sid is null:
        primary := UNRESOLVED                                    # 12 units, enumerated in §12.2
        continue
    region := region_of(sid)                                     # walk ancestor_clause_ids,
                                                                 # "Annex " prefix first
    primary := REGION_TO_PLACEMENT[region]                       # table in §12.1
```

`REGION_TO_PLACEMENT` is a fixed 20-row table over the regions in §8 — with one refinement inside Clause 8: `8.3.4`/`8.3.5`/`8.3.3` → `DATA_MODEL_PLACEMENT`, everything else in Clause 8 → `PROTOCOL_WIDE_PLACEMENT` unless a stronger rule fired earlier.

**Coverage of this algorithm, measured by running it: 13,741 of 13,753 units (99.91%), with 12 declared `UNRESOLVED`.** [Certain — executed, not projected: `direct_section` 13,280 / `protocol_native` 314 / `owner_resolved` 145 / `actor_role` 2 / `UNRESOLVED` 12.]

The 12 unresolved, in full — this list is short enough that it belongs in the plan rather than in an artifact:

```
requirement:V2G20-000   V2G20-017   V2G20-020   V2G20-023   V2G20-1312  V2G20-1782
            V2G20-1875  V2G20-1894  V2G20-718   V2G20-720   V2G20-727
response_code:FAILED_NoNegotiation
```

The 11 requirements are the `section_source: unresolved` set from §6 (reference-only or conflicting-definition cases). `FAILED_NoNegotiation` is a separate and more interesting defect: it is the `supportedAppProtocolRes` failure code, and it has **no `HAS_RESPONSE_CODE` edge** because the SAP handshake message pair is modelled outside the V2G message set. [Certain] Worth one line in the M1 report rather than a rule.

**This is the single most important claim in the plan.** The prompt's §17 proposes an LLM placement pipeline with candidate generation, verification and abstention. For *coverage*, none of it is needed. For *semantic attachment*, all of it is needed. Keeping those two apart is what makes 100% accounting affordable and honest.

### 12.3 Secondary placements

Zero or more, each with its own evidence and support level. Sources:
- cross-cutting topic membership (§20)
- annex↔main-text references (`references_annex` = 225 edges)
- mode facets that narrow a `PROTOCOL_WIDE` primary
- the parallel-activity region

Secondary placements **never** participate in default traversal (§15).

---

## 13. Semantic-attachment model

Semantic attachment is a separate artifact from coverage, over a much smaller population.

**Eligible population: the 504 residuals with a deterministic protocol path, plus the 184 already attached, plus the parallel-region requirements. Nothing else is eligible.** [Certain] A requirement with no path to a protocol node cannot receive a grounded protocol relation, and asking a model to supply one is asking it to invent the edge.

Evidence required for every semantic attachment, all mandatory:

| field | source |
|---|---|
| `source_id` | requirement / block / row id |
| `verbatim_quote` | exact substring of `evidence_text`, verified by string containment |
| `clause_path` | Phase 1 section ancestry |
| `annex_status` | normative / informative / main text |
| `applicability` | the §11 facets, with `UNKNOWN` allowed |
| `derivation_path` | the ordered edge list actually walked |
| `authority` | one of the §18 levels |
| `validation_status` | which gate proved it |

A semantic attachment whose `verbatim_quote` is not a substring of the cited unit's `evidence_text` is a hard build failure, not a warning.

---

## 14. Relation taxonomy (closed)

Derived from the FSM structure, the 116 verified Phase 2 relations, the existing 63,643 detailed edges, and the residual clusters. **Five families, kept strictly apart.**

### 14.1 Topological context (`authority: fsm_derived`; no order, no causality)

| relation | src → dst | mode-scoped | high-level traversal | reverse valid |
|---|---|---|---|---|
| `HAS_STAGE_OCCURRENCE` | state_family → stage | no | yes | yes |
| `NEXT_STAGE` | stage → stage | yes | yes | yes (as "predecessor") |
| `SELF_TRANSITION` | stage → stage (same) | yes | yes | n/a |
| `HAS_TRANSITION` | fsm → transition | yes | no | yes |
| `FROM_STATE` / `TO_STATE` | transition → state | yes | no | yes |
| `INCOMING_TRANSITION_CONTEXT` | requirement → transition | yes | no (deep only) | yes |
| `OUTGOING_TRANSITION_CONTEXT` | requirement → transition | yes | no (deep only) | yes |
| `SELF_LOOP_CONTEXT` | requirement → transition | yes | no (deep only) | yes |
| `TERMINAL_TRANSITION_CONTEXT` | requirement → transition | yes | no (deep only) | yes |
| `MAY_RUN_IN_PARALLEL_WITH` | parallel_activity → stage | yes | yes | yes |

### 14.2 Deterministic ownership (`authority: deterministic_derived`; order no, causality no)

`BELONGS_TO_STAGE`, `HAS_FIELD`, `FIELD_HAS_TYPE`, `HAS_RESPONSE_CODE`, `USES_TIMER`, `RESPONSE_TO`, `SENT_BY`, `RECEIVED_BY`, `DEFINED_IN`, `PART_OF_MODE_ROUTE`. All exist today and all keep their current semantics. `FIELD_HAS_TYPE` is **expandable only downward** (type → field), never used to infer that a requirement about a type is about every stage that uses it (§2 above).

### 14.3 Grounded semantics (`authority: verified_semantic`; requires quote + independent check)

A **closed** list, and deliberately shorter than the prompt's 20 candidates. Each must survive the promotion test in §18:

| relation | promotion evidence required |
|---|---|
| `GUARDS_TRANSITION` | accepted overlay `guards` field with `grounded_in_primary_evidence is True` **and** a quote naming the condition |
| `TRIGGERS_TRANSITION` | overlay `trigger_message` **and** the message resolves to a node **and** the message belongs to the source stage |
| `CONSTRAINS_MESSAGE` / `CONSTRAINS_FIELD` | requirement quote names the message/field verbatim; the entity resolves |
| `HANDLES_RESPONSE_CODE` | quote contains a `responseCodeType` enumeration literal |
| `USES_TIMER_SEMANTIC` | quote contains the timer name or a duration bound |
| `CAUSES_TERMINATION` | quote contains an explicit termination predicate ("shall terminate the V2G communication session", "shall close the TCP connection") |
| `CAUSES_RETRY` | quote contains an explicit repeat predicate **and** the target transition is a self-loop |
| `CAUSES_RENEGOTIATION` | quote names renegotiation **and** resolves to 8.6.5 or Annex F |
| `PRECONDITION_FOR` | quote contains an explicit anteriority predicate ("before having received", "prior to sending") **and** the target is an incoming transition |
| `POSTCONDITION_OF` | quote contains an explicit posteriority predicate ("after having sent/received") **and** the target is an outgoing transition |

**Rejected from the prompt's candidate list:** `APPLIES_DURING` (indistinguishable from `BELONGS_TO_STAGE` without a during-predicate the source does not consistently write), `CAUSES_WARNING`/`CAUSES_FAILURE` (collapse into `HANDLES_RESPONSE_CODE` — the source expresses both as `WARNING_*`/`FAILED_*` response codes), `CAUSES_PAUSE`/`CAUSES_RESUME` (51 requirements mention pause/resume, but 8.5.6 expresses it as standby periods around `MeteringConfirmation`, not as a state action — revisit only if M4 measures ≥20 groundable instances), `DEFINES_SERVICE` (an ownership fact, use `DEFINED_IN`), `SUPPORTS_STATE`/`SUPPORTS_FACET` (vague; this is what secondary placement is for), `GOVERNS_TRANSITION` (keep the name only for the existing 493 FSM-derived edges, which are topological, not semantic).

### 14.4 Coverage (`authority: deterministic_derived`; not edges)

`primary_placement`, `secondary_placement` — **rows in `coverage/ledger.jsonl`, not graph edges.** Rationale: 13,753 primary placements as edges would be a 22% increase in edge count for facts that are pure function of the clause tree, and would put non-behavioural links into a graph whose expansion policy is behavioural.

### 14.5 Weak mention (`authority: deterministic_mention`; non-expandable — unchanged)

`MENTIONS`, `CITES`. Already flagged `non_expandable`. **A mention is not coverage and not attachment.** Gate this explicitly (§27, G-S2).

**`RELATED_TO` does not exist in this taxonomy and must never be introduced.**

---

## 15. Endpoint and traversal rules

| rule | statement |
|---|---|
| E1 | Family nodes may be endpoints of `HAS_STAGE_OCCURRENCE` and of secondary placements only. Never of an executable edge. (holds today) |
| E2 | Overview node ids are never citable and never appear in an evidence bundle. (gate `C5`/`C7` today) |
| E3 | Every overview node reaches a directly citable unit within one internal hop. (gate `C7` today) |
| E4 | Default traversal = topological context + deterministic ownership + grounded semantics. |
| E5 | Secondary placements, mention edges and `CANDIDATE`-authority edges are **searchable but not expandable**. |
| E6 | `FIELD_HAS_TYPE` expands type→field only. Field→type→field is forbidden in default traversal (the hub explosion of §2). |
| E7 | A traversal that crosses a mode boundary must be explicitly requested. No default path leaves a mode's FSM. |
| E8 | Reverse traversal of `NEXT_STAGE` returns predecessors **with `transition_class`**; a `return_loop` predecessor is labelled, never silently returned as "what precedes". |

---

## 16. Introductory / pre-protocol region

Represent as **coverage statuses + the existing `section` nodes**, not new node types (§8). Concretely:

- Clauses 1, 2, 5, 6 → `DOCUMENT_CONTEXT_PLACEMENT`; `expandable: false`; retrievable through BM25/exact/dense as today.
- Clause 3/4 → `DOCUMENT_CONTEXT_PLACEMENT`, but the 152 `definition` and 81 `abbreviation` nodes remain first-class and keep their `DEFINED_IN` edges; 72 of 81 abbreviations already reach the protocol layer within 2 hops.
- The architectural subset of Clause 7 → `PROTOCOL_WIDE_PLACEMENT` with secondary placement on the `communication-session` cross-cutting topic.
- Hub control: `section` nodes have out-degree up to 673 (`has_subsection`) and must be **non-expandable in default traversal** — they are anchors for placement, not paths.

High-level queries served: "what is ISO 15118-20", "what is its scope", "what applies protocol-wide", "what does *X* mean" — all answerable from `DOCUMENT_CONTEXT_PLACEMENT` + definitions without touching the FSM.

---

## 17. State-local expansion

The prompt's §12 lists 27 profile slots. **Generate all 27 from one generic template; do not author any per state.** Slots 1–16 and 22–27 are pure joins over existing edges. Slots 17–21 (additional semantic requirements, preconditions, during-state rules, outcomes, failures) are populated **only** from the §14.3 grounded relations and will be sparse — that sparsity is the honest answer, and the profile must render it as "no grounded evidence" rather than falling back to context.

```
def state_profile(stage_id):                       # runs for all 64, no special cases
    s = overview[stage_id]
    return {
      "identity":        s.node_id,
      "family":          in_edges(s, HAS_STAGE_OCCURRENCE).src,
      "mode":            s.modes,
      "profile":         s.properties.enrichment,          # non-citable, from accepted overlay
      "messages":        in_edges(s, BELONGS_TO_STAGE, src_type=message),
      "request_response":pair_by(RESPONSE_TO, over=messages),
      "fields":          out_edges(messages, HAS_FIELD),
      "types":           out_edges(fields, FIELD_HAS_TYPE),          # 1 hop only
      "actors":          out_edges(messages, SENT_BY|RECEIVED_BY),
      "incoming":        in_edges(s, NEXT_STAGE)  + transition_ids,
      "outgoing":        out_edges(s, NEXT_STAGE) + transition_ids,
      "self_loops":      out_edges(s, SELF_TRANSITION),
      "terminal":        [t for t in outgoing if t.transition_class == "terminal"],
      "timers":          out_edges(s, USES_TIMER) + out_edges(messages, USES_TIMER),
      "response_codes":  out_edges(messages, HAS_RESPONSE_CODE),
      "fsm_requirements":in_edges(transitions, *_TRANSITION_CONTEXT),
      "semantic_reqs":   in_edges(s|transitions, <§14.3 relations>),   # may be empty
      "preconditions":   filter(semantic_reqs, PRECONDITION_FOR),      # may be empty
      "during":          filter(semantic_reqs, CONSTRAINS_*),
      "outcomes":        filter(semantic_reqs, POSTCONDITION_OF),
      "failures":        filter(semantic_reqs, CAUSES_TERMINATION|CAUSES_RETRY|HANDLES_RESPONSE_CODE),
      "applicability":   facets(s),
      "cross_cutting":   ledger.secondary_placements(target=s),
      "tables_figures":  units where MENTIONS(messages) and unit_type in {table, figure},
      "annex_support":   annex_relations(target=s),                    # §22
      "source_blocks":   evidence_units(fsm_requirements ∪ semantic_reqs),
      "unresolved":      ledger.rows(primary=UNRESOLVED, near=s),
      "parallel":        out_edges(s, MAY_RUN_IN_PARALLEL_WITH),       # ServiceSelection only
    }
```

---

## 18. Support and authority model

Adopt the prompt's seven levels, mapped onto the `authority` field that already exists on every node and edge:

| level | required evidence | citable | default traversal | may imply order | may imply causality | promotable |
|---|---|---|---|---|---|---|
| `SOURCE_EXPLICIT` | the unit is Phase 1 source text | yes | yes | no | no | n/a |
| `FSM_EXPLICIT` | present in a sequence JSON | yes (as FSM evidence) | yes | **yes** (FSM order is the source's order) | no | n/a |
| `DETERMINISTIC_DERIVATION` | a named rule + the exact edge path | yes | yes | no | no | to `VERIFIED_SEMANTIC` |
| `VERIFIED_SEMANTIC` | verbatim quote + independent check passed | yes | yes | only via `PRE/POSTCONDITION_FOR` | only via `CAUSES_*` | terminal |
| `CONTEXTUAL` | co-location or shared section only | **no** | **no** — deep expansion only | no | no | to `DETERMINISTIC` if a rule is found |
| `CANDIDATE` | model proposal not yet verified | **no** | **no** — searchable only | no | no | to `VERIFIED_SEMANTIC` |
| `UNRESOLVED` | nothing sufficed | no | no | no | no | on new evidence |

The archived build's `EXACT / DERIVED / CONTEXTUAL / MENTION` maps onto this cleanly: `EXACT → FSM_EXPLICIT|DETERMINISTIC_DERIVATION`, `DERIVED → CONTEXTUAL` (because `EXPANDS_FROM` was depth-2 expansion, not derivation), `MENTION → CANDIDATE` at best.

---

## 19. Universal block-accounting algorithm

**The rule, formalised:**

```
∀ u ∈ meaningful_units:            |{final_status(u)}|      == 1
∀ u ∈ meaningful_units:            |{primary_placement(u)}| ∈ {0, 1}
                                    (0 iff final_status == UNRESOLVED)
∀ u:                               |{secondary_placement(u)}| ≥ 0
∀ u:                               |{semantic_attachment(u)}| ≥ 0
∀ u with a semantic_attachment:    primary_placement(u) ≠ ∅
```

`meaningful_units` = the 13,753 retrieval units minus the 38 upstream-excluded boilerplate blocks = **13,715**, plus an explicit record for each of the 38 exclusions carrying `boilerplate_rule` as the reason. Nothing disappears.

**Multiple primary placements are never justified.** [Certain] The prompt asks when they would be; the answer measured against this corpus is "never", because primary placement is a function of the clause tree and every unit has at most one owning section. Genuine multi-membership (a requirement that governs four modes' `CertificateInstallation`) is expressed as **one primary placement on the family** plus four secondary placements on the occurrences — which is what the family layer is for.

**Low-confidence placement** is stored as `primary_placement_confidence: low` with `placement_rule` naming the fallback rule that fired (owner-resolution rather than direct section). It stays in default traversal — a low-confidence *region* is still a region — but it is reported separately in the coverage report.

**Notes, examples, table rows, captions, requirement continuations, annex blocks, references:** all inherit the placement of their owning section, which every one of them has (measured: 0 blocks, 0 source units, 0 tables, 0 figures, 0 definitions lack a resolvable section). Requirement continuations are already merged upstream into `normative_units` (379 `assembled`, 633 `continues_requirement` edges) and place with their parent.

---

## 20. Cross-cutting identity discovery

Measured by term census over the **948 requirements with no deterministic protocol path** (overlapping membership):

| candidate identity | unreachable requirements | dominant regions | verdict |
|---|---:|---|---|
| certificate / PKI lifecycle | 227 | 7.3, 7.9.2, Annex B (32), Annex H | **accept — node** |
| message syntax / data model | 208 | 8.3.4, 8.3.5 | **accept — node** |
| transport security (TLS) | 186 | 7.7.3, 7.5.1 | **accept — node** |
| IP / networking / discovery | 111 | 7.6, 7.7.1, 7.8, 7.10.1 | **accept — node** |
| session lifecycle | 63 | 8.5.4, 8.5.5, 7.4 | **accept — node** |
| metering / billing | 45 | 8.3.4.3.11, 8.3.5.3.4x–6x, 8.6.5 | **accept — node** (see §21) |
| schedule / control mode | 34 | 8.3.5.3.16–17, 8.3.4.3.7 | **reject as topic** — it is the `control` sub-mode facet (§11) plus the `ScheduleExchange` family |
| EXI / encoding | 31 | 7.9.1, 8.3.2 | **reject as topic** — members confined to two clauses; facet of `data_model_and_encoding` |
| identifier formats | 29 | Annex C (14), 8.3.5 | **reject as topic** — Annex C already *is* the anchor; use `PROVIDES_FORMAT_FOR` (§22) |
| timing / timeouts | 27 | 8.5.x, 7.6.2 | **accept — node** (187 across all requirements) |
| error / response-code handling | 26 | 8.6.3, 8.6.4 | **accept — node** (135 across all requirements) |
| data link / wireless | 25 | 7.5, 7.10.1 | **reject as topic** — facet of `networking_and_discovery` |
| service selection / VAS | 16 | 8.4.3, Annex G | **model as parallel-activity region, not a topic** |
| *no topical term matched* | **228** | Clause 7 (108), Clause 8 (105) | needs the M3 read |

**Recommendation: 8 cross-cutting topic nodes**, in the overview graph, id-namespaced `overview:topic:*`, non-citable, connected by `COVERS` secondary placements only:

`certificate_pki`, `transport_security`, `networking_and_discovery`, `data_model_and_encoding`, `session_lifecycle`, `timing`, `error_handling`, `metering_and_billing`.

For each, the prompt's nine questions are answerable at build time and must be *recorded in the artifact*, not asserted in prose: member blocks, member requirements, supporting clauses and annexes, applicable modes, connected states/transitions, the named query it enables, why no existing anchor suffices, node-vs-facet decision, and measured degree.

**The rejection rule, applied consistently:** a candidate is rejected as a topic node if (a) membership < 20 units, or (b) its members are confined to one clause or annex that already anchors them, or (c) it duplicates a sub-mode facet or an FSM structure. That rule rejects `service_selection/VAS` (16, and it *is* the parallel region), `schedule/control_mode` (duplicates the `control` facet), `EXI/encoding` (two clauses, subsumed by `data_model_and_encoding`), `identifier_formats` (Annex C is the anchor) and `data_link/wireless` (subsumed by `networking_and_discovery`). Six candidates rejected, eight accepted. [Certain — by the stated rule, applied to measured membership]

**Degree control:** every topic node is capped in default traversal at its *state-connected* members; the full membership is reachable only through an explicit topic query. Without this, `certificate_pki` becomes a 300-member hub that fuses into every certificate query.

**The 228 no-term-hit residuals are the honest open item.** They are not evidence that no identity exists; they are evidence that a regex census cannot see it. They go to M3's clause-by-clause read, and whatever survives becomes either a ninth topic or `PROTOCOL_WIDE_PLACEMENT` with no secondary.

---

## 21. Billing test case

The prompt asks to treat billing as a test case, not an assumed node. **Measured, it passes — and it passes more clearly than my first pass suggested.**

A broad regex over requirement bodies finds only 12 hits, which would argue for rejection. A narrow, entity-anchored regex (`billing|price|pricing|tariff|PriceSchedule|AbsolutePrice|Receipt|MeteringConfirmation|MeterInfo|payment|invoice|currency|cost`) finds:

| evidence | count |
|---|---:|
| requirements | **57** |
| Phase 2 fields | 32 (`AbsolutePriceScheduleType.*` ×12, `EVAbsolutePriceScheduleType.*` ×4, `AC/DC_ChargeLoopRes.MeterInfo`, `.Receipt`, …) |
| complex types | `AbsolutePriceScheduleType`, `EVAbsolutePriceScheduleType`, `PriceRuleStackType`, `PriceRuleType`, `TaxRuleType`, `ReceiptType`, `PriceLevelScheduleType`, `PriceLevelScheduleEntryType`, `DetailedCostType` |
| messages | `MeteringConfirmationReq` / `MeteringConfirmationRes` — **both unstaged (F10)** |
| dedicated sections | 8.3.4.3.11.1–2, 8.3.5.3.17, .3.45–.3.64, 8.5.6.2, 8.6.4.1, 8.6.5.1, Annex J (13 sections, 173 blocks) |

The 57 requirements span **at least four state families** (`ScheduleExchange` via `ScheduleTupleType`/`PriceSchedule`, `AC_ChargeLoop`/`DC_ChargeLoop` via `MeterInfo`/`Receipt`, `Authorization` via the PnC constraint in `V2G20-2704`, and the renegotiation rules in 8.6.5.1), plus an unstaged message pair, plus an informative annex of worked examples.

**Verdict: create `overview:topic:metering_and_billing`.** [Certain] It satisfies every test in §20: measured membership (57 requirements + 32 fields + 9 types), crosses ≥3 families, no existing anchor covers it (no single clause, no single state, no single message), and it enables a named query — "how is the charging session priced and settled" — that is answerable no other way. The specific finding that makes it interesting for the thesis: **`MeteringConfirmationReq/Res` has no FSM stage**, so the billing subgraph is the clearest concrete case where the FSM backbone is insufficient and a cross-cutting anchor earns its place.

Relevant sub-evidence the prompt asks about: identifiers → Annex C (secondary link), authorization → `V2G20-2704` ties `MeteringConfirmation` to PnC, metering → `MeterInfo`/`SignedMeteringData`, certificates/accounts → contract certificate decryption in 7.9.2.5.2.3, external actors → "secondary actor" price schedules in `V2G20-1564/-1565/-2130`, out-of-scope delegation → Annex J is explicitly informative examples. Actual settlement/invoicing is **out of scope of this document** and the topic node must say so in its own description, or it will attract questions the corpus cannot answer.

---

## 22. Annex-by-annex analysis

| annex | title | status | sections / blocks / reqs | topics | recommended representation | recommended relation |
|---|---|---|---|---|---|---|
| **A** | Schema definition (XSD set) | normative | 1 / 18 / 0 | XML schema for all messages; namespaces | schema source; **1 annex node**, no per-element nodes | `PROVIDES_SCHEMA_FOR` → protocol root + every message (via `references_annex`) |
| **B** | Certificate profiles | normative | 37 / 336 / **46** | V2G root CA, CPO, CPS, eMSP, OEM provisioning, vehicle, cross/OCSP, private-environment profiles | annex node + its 35 tables as profile evidence; 46 requirements place `ANNEX_PLACEMENT` with secondary `certificate_pki` | `PROVIDES_PROFILE_FOR` → `certificate_pki`, → `CertificateInstallation` family, → 7.3 |
| **C** | Specification of identifiers | normative | 15 / 81 / **23** | EMAID, PCID, SECCID, EVSEID, EVCCID, check digit | annex node; each identifier links to the field that carries it | `PROVIDES_FORMAT_FOR` → `field:*.EVSEID`, `*.EVCCID`, `identifierType` |
| **D** | ACDP coordinate system | informative | 3 / 22 / 0 | inverted-pantograph geometry | annex node | `APPLIES_TO` → mode ACDP (facet), `informative: true` |
| **E** | Basic PPD for interoperability | informative | 7 / 34 / **4** | RFID, multi-SECC wireless association | annex node | `SUPPORTS` → `networking_and_discovery`, mode {ACDP, WPT} |
| **F** | Message sequencing for renegotiation | informative | 3 / 13 / 0 | worked renegotiation sequences | annex node | `PROVIDES_EXAMPLE_FOR` → 8.6.5 + `ScheduleExchange` family |
| **G** | Association of VAS client to V2G session | informative | 1 / 15 / 0 | VAS session association; self-declared incomplete | annex node | `SUPPORTS` → **parallel-activity region** (`MultiplexedCommunication`) |
| **H** | Application of certificates | informative | 33 / 262 / 0 | private-environment cert management, emergency, OEM provisioning, offline install, root-CA compromise, security appliances | annex node + 7 sub-topic section anchors | `PROVIDES_GUIDANCE_FOR` → `certificate_pki`; `environment: private` facet |
| **I** | Precision of measurements and tolerances | informative | 1 / 9 / 0 | tolerance semantics for communicated limits | annex node | `APPLIES_TO` → `data_model_and_encoding` (limit fields) |
| **J** | Absolute pricing examples | informative | 13 / 173 / 0 | worked absolute-pricing examples incl. min/max cost | annex node | `PROVIDES_EXAMPLE_FOR` → `metering_and_billing` |

**No annex attaches to the protocol root.** Two (A, C) attach to concrete entity sets; three (B, H, J) attach to cross-cutting topics; F and G attach to a clause/region; D, E, I attach via facets. The `references_annex` edge set (225 edges) is the deterministic evidence for the main-text → annex direction and should be the *only* source of `REFERENCED_BY`; do not infer annex relevance from topic similarity.

**Normative/informative status must be a stored property, not inferred from the letter.** A, B, C are normative; D–J informative. Only Annexes B, C and E contain requirements (46 / 23 / 4) — a normative annex with zero requirements (A) is a schema source, which is a different kind of normativity and should be labelled `normative_schema` rather than merged with B/C. [Certain]

---

## 23. Semantic-overlay lineage

The prompt's §4.4 concern is **already resolved in the current build, better than the prompt assumes.** [Certain]

`config.yaml` pins `accepted_overlay.sha256` into `p3b1:` because nothing upstream declares its digest; `inputs.py` verifies it; the archived manifest recorded the same value (`1d725217efa66bfef38b33ac45fd92b21e38349464f1173e05c12447a6275a6d`) and I re-hashed the file on the device and in the container — identical. The build additionally binds `phase1.build_id`, `phase1.artifact_set_digest`, `phase1.schema_version`, `phase2.build_id`, `phase2.artifact_set_digest`, `phase2.schema_version`, `fgh.fgh_artifact_set_digest`, `fgh.schema_version` and all four FSM digests, and `accepted_versions` refuses an unknown schema version.

What is **not** yet bound, and should be added in M1:

| field | where it lives | status |
|---|---|---|
| overlay `prompt_contract_version` | `phase2_output/deterministic/phase2_prompt_contracts.json` | not bound |
| overlay `model_id` | `phase2_output/full_run/run_manifest.json` | not bound |
| per-row `disposition` | already filtered to `{accepted, accepted_partial}` | enforced |
| per-row `grounded_in_primary_evidence is True` | already enforced (`enrichment_require_primary_grounding`) | enforced |
| every overlay `source_id` resolves in the selected Phase 2 build | **not gated** | **add gate** |
| every overlay `target_id` resolves in the current Phase 3 graph | partially (dangling-edge gate `C1`) | extend |

The `fgh_source_family_semantics.jsonl` trap (a pre-acceptance parse holding 935 withheld summaries) is correctly classified audit-only and never loaded. Keep it that way and keep the comment that explains why.

---

## 24. LLM classifier design

**Scope, bounded by measurement:** the LLM runs on **≤ 504 requirements** (those with a deterministic protocol path but no attachment) plus the transitions/stages whose overlay `guards`/`actions` need promotion. It does **not** run on the 948 unreachable requirements and it does **not** run on the coverage layer at all.

**Candidate generation (deterministic, first):** for each eligible requirement, assemble the candidate set from the paths measured in §7.3 — mentioned message → its stages; mentioned field → its message → its stages; mentioned timer/response code → its owner; nearest-ancestor section's typed entities → their stages; the requirement's own FSM references if any. **Cap the candidate set at the stages actually reached; never present all 64.** For `V2G20-1022`-class hub cases (≥20 candidate stages), the correct answer is `PROTOCOL_WIDE_PLACEMENT`, and the classifier is not called.

**Input to the model, per item:** requirement id; verbatim body; clause path; annex status; the two neighbouring source units; the resolved Phase 2 entities; current applicability facets; candidate state-family cards (label, mode set, owned messages, purpose from the accepted overlay); candidate occurrences; candidate transitions with their `transition_class`; candidate cross-cutting topics; and an explicit `NO_DEFENSIBLE_MATCH` option.

**Six separate decisions, returned separately** (never one blended answer): (1) broad coverage region — *asked only as a cross-check against the deterministic value, never as the source of truth*; (2) supported anchor(s), zero-to-many; (3) supported relation from the closed §14.3 list; (4) mode/sub-mode scope; (5) verbatim evidence quote; (6) support level.

**Verification, all mandatory, all deterministic:**
1. the quote is a byte-substring of the unit's `evidence_text`;
2. the target id resolves in the current build;
3. the target is a member of the candidate set that was shown;
4. endpoint legality against §14's src/dst types;
5. no applicability contradiction (proposed mode ⊆ target's mode set, unless the target is a family);
6. the relation's own promotion predicate from §14.3 is satisfied by the quote (e.g. `PRECONDITION_FOR` requires an explicit anteriority phrase);
7. an independent second pass — a different prompt asked to *refute* the attachment — must fail to refute.

Anything that fails any check is stored with `authority: CANDIDATE`, searchable and excluded from traversal. **Nothing is ever defaulted to `PRE` or `BEFORE_STATE`.**

**Compute:** 504 items × (1 proposal + 1 refutation) ≈ 1,000 calls. Trivial against the available hardware. The constraint is not cost; it is that only ~504 items are *eligible*, and that number does not grow by spending more.

---

## 25. Residual clustering

Refined categories, replacing the archived build's four (`FSM_ANCHOR_MISSING` 1,669 / `INSUFFICIENT_EVIDENCE` 1,161 / `OUT_OF_PROTOCOL_SCOPE` 132 / `UPSTREAM_RELATION_MISSING` 26), which conflated "the FSM does not cover this part of the standard" with "we failed to find a link":

| cluster | rule | projected count |
|---|---|---:|
| `ATTACHABLE_DETERMINISTIC` | a §7.3 path exists; no attachment emitted yet | **504** |
| `LAYER_BELOW_APPLICATION` | primary region ∈ {7.5, 7.6, 7.7, 7.8, 7.9, 7.10} | ~430 |
| `DATA_MODEL_DEFINITION` | primary region ∈ {8.3.3, 8.3.5} and no staged user | ~270 |
| `PROTOCOL_WIDE_BEHAVIOUR` | region ∈ {8.5, 8.6} with no resolved message | ~90 |
| `SECURITY_CONCEPT` | region 7.3 or 7.9.2 | ~145 |
| `ANNEX_NORMATIVE_CONTENT` | region ∈ {Annex B, C, E} | 73 |
| `POSSIBLE_FSM_GAP` | region 7.4, or names a state label the FSM lacks | ~25 |
| `NO_SECTION` | `section_source == unresolved` | **11** |

Every cluster row must carry: count, dominant clauses, dominant annexes, dominant entities, applicability distribution, ≥5 representative requirement IDs, the reason the current mapping failed, and the recommended action. Emit as `coverage/residual_clusters.json`.

**One thing the archived build got right and must be kept:** its `why_not` strings were specific and falsifiable ("resolves to a section but names no FSM transition, message or state" — 1,239 instances; "edgeless source unit" — 708; "reached only beyond the expansion depth cap, through shared primitive types" — 443). Keep that discipline.

---

## 26. Output artifacts and schemas

Three new canonical artifacts; no existing artifact is removed.

```text
phase3_output/
├── coverage/ledger.jsonl                 13,753 rows  [canonical]  NEW (M1)
├── coverage/residual_clusters.json                    [canonical]  NEW (M1, refined M3)
├── coverage/coverage_report.json                      [canonical]  NEW (M1)
├── protocol_overview/nodes.jsonl                      [canonical]  MODIFIED
├── protocol_overview/edges.jsonl                      [canonical]  MODIFIED
├── protocol_overview/detail_links.jsonl               [canonical]  MODIFIED
└── (units, detailed_graph, exact, bm25, embeddings unchanged)
```

Overview deltas stated exactly, per milestone, so they can be asserted as gates rather than eyeballed:

| | nodes | edges | detail links |
|---|---:|---:|---:|
| today | 96 | 309 | 1,524 |
| after **M1** | 96 (−1 `mode_route:CROSS_CUTTING`, +1 `parallel_activity`) | **295** (309 − 52 `HAS_STAGE` from the retired route + 36 `SELF_TRANSITION` + 2 `MAY_RUN_IN_PARALLEL_WITH`) | **1,575** (1,524 − 690 flat + 741 typed) |
| after **M2** | **114** (+8 topics, +10 annexes) | 295 + `COVERS` + typed annex edges | unchanged |

**`coverage/ledger.jsonl` — one row per retrieval unit:**

```json
{
  "unit_id": "requirement:V2G20-1022",
  "unit_type": "requirement",
  "final_status": "DATA_MODEL_PLACEMENT",
  "primary_placement": {
    "target_id": "section:8.3.3.1",
    "target_kind": "section",
    "rule": "clause_region_projection",
    "confidence": "high",
    "region": "Clause 8",
    "annex_status": "main_text",
    "evidence": {"section_id": "section:8.3.3.1",
                 "clause_path": "8 > 8.3 > 8.3.3 > 8.3.3.1"}
  },
  "secondary_placements": [
    {"target_id": "overview:topic:data_model_and_encoding",
     "relation": "COVERS", "authority": "DETERMINISTIC_DERIVATION",
     "rule": "topic_membership:data_model", "expandable": false}
  ],
  "semantic_attachments": [],
  "residual_cluster": "DATA_MODEL_DEFINITION",
  "why_not_attached": "reaches 60 of 64 stages through shared primitive types; hub-capped",
  "applicability": {"mode": {"value": [], "status": "unknown"}},
  "excluded_upstream": false,
  "schema_version": "p3-coverage-1"
}
```

**`coverage/coverage_report.json`:** status histogram; placement histogram by region; per-cluster counts; the `UNRESOLVED` list in full; topic membership and measured degree; the attachment ceiling recomputed; and a `dropped_with_reason` list (this is where "no silent caps" is enforced).

Adding these moves `p3as1:` from 13 to 16 canonical artifacts and changes `p3b1:` (new semantic config keys). Both are expected and must be re-pinned, not suppressed.

---

## 27. Validation gates

Existing 31 gates are retained unchanged. **Fourteen new gates:**

**Coverage**
- `P3-G1` every meaningful unit has exactly one `final_status`. (13,715 + 38 excluded = 13,753)
- `P3-G2` `final_status == UNRESOLVED` ⟺ `primary_placement == null`.
- `P3-G3` no unit disappears: `|ledger| == |units|`.
- `P3-G4` every exclusion carries a reason string.
- `P3-G5` `UNRESOLVED` units remain in ≥1 retrieval channel.

**FSM / topology**
- `P3-G6` exact round trip: the 64 occurrences, 177 transitions and 36 self-loops reconstruct the four sequence files byte-for-byte on labels, endpoints and refs.
- `P3-G7` zero cross-mode executable edges. (holds today)
- `P3-G8` every one of the 12 parallel `(from,to)` pairs is enumerable through `NEXT_STAGE.transition_ids`.
- `P3-G9` both `optional_parallel_feature` records are represented; their 4 requirements resolve.
- `P3-G10` unresolvable FSM refs are listed explicitly with a reason and never silently dropped. (currently 5)

**Semantics**
- `P3-G11` no `*_TRANSITION_CONTEXT` edge carries a temporal or causal property.
- `P3-G12` every §14.3 relation has a `verbatim_quote` that is a substring of the cited `evidence_text`.
- `P3-G13` `CANDIDATE`- and `CONTEXTUAL`-authority edges are absent from the default-traversal edge set.
- `P3-G14` a mention never appears as a placement or an attachment.

**Applicability** — extend `P3-B5`: `UNKNOWN` never rewritten to `COMMON`; multiple values allowed; no forced one-of-four; a derived facet carries `derived_in_phase3: true`.

**Cross-cutting** — no hardcoded topic list in code; topics are read from the measured membership file; every topic records its degree and its named query; a topic with < 20 members fails the build.

**Annexes** — normative/informative retained; every annex relation is typed from the §22 table; zero annex→root edges.

**Lineage** — extend §23: overlay `prompt_contract_version` and `model_id` bound; every overlay `source_id` resolves in the selected Phase 2 build; every `target_id` resolves in the current graph.

---

## 28. Query traversal contracts

| query class | entry | edges walked | forbidden |
|---|---|---|---|
| standard-level ("what is this document") | `DOCUMENT_CONTEXT_PLACEMENT` ledger rows | none (direct units) | FSM |
| protocol-wide | `PROTOCOL_WIDE_PLACEMENT` rows + topic nodes | `COVERS` (1 hop, capped) | `FIELD_HAS_TYPE` |
| mode route | `overview:mode_route:{AC,DC,WPT,ACDP}` | `HAS_STAGE`, `NEXT_STAGE`, `SELF_TRANSITION` | cross-mode |
| state-local | `overview:stage:{MODE}:{LABEL}` | §17 template | family→family |
| family comparison | `overview:state_family:{LABEL}` | `HAS_STAGE_OCCURRENCE` then per-occurrence §17 | any executable edge from the family |
| parallel activity | `overview:parallel_activity:MultiplexedCommunication` | `MAY_RUN_IN_PARALLEL_WITH`, then the 4 services | main-FSM `NEXT_STAGE` |
| cross-cutting | `overview:topic:*` | `COVERS`, capped at state-connected members | full membership without explicit request |
| annex | `overview:annex:{A..J}` | the §22 typed relation | annex→root |
| coverage audit | `coverage/ledger.jsonl` | none | — |

`mode_route:CROSS_CUTTING` is **retired** and replaced by family-level traversal, which is what it was imitating.

---

## 29. Gold-query set

35 questions across 7 bands, each with a declared expected traversal, an expected evidence set, and — critically — an **expected abstention** where the corpus cannot answer. Extends the existing Phase 4 goldset rather than replacing it.

*Standard-level (4):* what is ISO 15118-20 · what is its scope · what are the main protocol regions · which content applies protocol-wide.
*Mode/sub-mode (5):* which modes exist · which sub-modes and on what evidence · what differs between AC and DC `ChargeParameterDiscovery` · which requirements are `mode: unknown` and why (**expected answer: 1,198**) · which content is common to all four modes.
*FSM (6):* explain a complete AC route · what normally precedes `PowerDelivery` (**expected: `ScheduleExchange` only; the `AC_ChargeLoop` edge is a return loop and the `PowerDelivery` edge is a self-loop**) · which transitions enter `PowerDelivery` (**expected: 3, classified**) · which loops exist per mode (**expected: 6/9/10/11**) · which activities run in parallel (**expected: MultiplexedCommunication after `ServiceSelection`**) · which transitions terminate a session.
*State-local (5):* Authorization · CertificateInstallation · ServiceSelection · ScheduleExchange · a charge loop.
*Cross-cutting (6):* how does timing work · how does error handling work · how does pause/resume work · **how does billing appear** (expected: the §21 subgraph, including the unstaged `MeteringConfirmation` pair) · which certificate rules are global vs state-local · what is out of scope.
*Annex (4):* what each annex contributes · which states depend on annex procedures · which annexes provide profiles/schemas/examples/conformance · which annex defines `EVSEID`.
*Coverage (5):* which blocks have only broad placement · which have grounded attachments · which are unresolved and why · **what fraction of requirements can never be attached and why** (expected: 948, with the Clause 7 explanation) · which placements were low-confidence.

---

## 30. Implementation milestones

| # | milestone | deterministic? | new modules | output delta | gates | est. |
|---|---|---|---|---|---|---|
| **M1** | **Topology repair + coverage ledger** | fully | `phase3/coverage.py`, `phase3/regions.py` | `coverage/*` (3 files); overview edges +36 `SELF_TRANSITION`, `NEXT_STAGE.transition_ids`, `transition_class`; role decomposition restored; parallel-activity node; 5 bad FSM refs listed | G1–G11, G14 | 2–3 days |
| **M2** | **Cross-cutting topics + annex typing** | deterministic membership, measured thresholds | extends `protocol_overview.py` | +8 topic nodes, +10 annex nodes, `COVERS` secondary placements | topic + annex gates | 2 days |
| **M3** | **Clause-by-clause residual read** | manual + deterministic | none (analysis only) | `coverage/residual_clusters.json` refined; the 228 no-term-hit residuals classified; 7.4 `POSSIBLE_FSM_GAP` resolved | cluster completeness | 2–3 days |
| **M4** | **Sub-mode facet derivation** | deterministic vocabulary, LLM only for ambiguity | `phase3/applicability.py` | 5 facet dimensions on units, `derived_in_phase3: true` | applicability gates | 3 days |
| **M5** | **Semantic attachment on the eligible 504** | LLM + deterministic verification | `phase3/semantic_attach.py` | §14.3 relations at `VERIFIED_SEMANTIC`; failures at `CANDIDATE` | G12, G13 | 3–4 days |
| **M6** | **Embeddings + finalize** | GPU | none | `embeddings/*`, `manifest.json`, `validation_report.json`, `phase3_complete: true` | P3-F1…F6 | 1 day + 1 GPU job |

**M1 before everything.** Its outputs are the denominator for M2–M5, and it is the only milestone that fixes silent data loss. **M6 is independent and still blocks Phase 4** — the pinned `revision` and one `sbatch` remain the outstanding item from 2026-08-03 and nothing in this plan changes that.

---

## 31. Exact files expected to change

| file | change |
|---|---|
| `phase3/coverage.py` | **new** — ledger, clusters, report |
| `phase3/regions.py` | **new** — the annex-aware region mapper of §8; also fixes the `clause_id == "Annex A"` trap |
| `phase3/applicability.py` | **new** (M4) — the five derived facets |
| `phase3/semantic_attach.py` | **new** (M5) — candidate generation, LLM call, verification |
| `phase3/protocol_overview.py` | `NEXT_STAGE.transition_ids` + `transition_class`; `SELF_TRANSITION`; role decomposition of the 690 links; parallel-activity node; retire `mode_route:CROSS_CUTTING`; topic and annex nodes |
| `phase3/inputs.py` | surface `optional_parallel_feature` records; report unresolvable FSM refs; bind overlay `prompt_contract_version` + `model_id` |
| `phase3/validation.py` | +14 gates; extend `P3-B5`, `P3-C1` |
| `phase3/artifacts.py` | register 3 new canonical artifacts (13 → 16) |
| `phase3/config.py` | `coverage:`, `topics:`, `applicability:` blocks; all enter `semantic_payload()` |
| `phase3/__main__.py` | `build-cpu` calls coverage; new `coverage` read-only subcommand |
| `config.yaml` | the new blocks, with the same comment discipline as the existing file |
| `requirements.txt` | add `tokenizers` |
| `tests/phase3/test_coverage.py` | **new** — the §19 invariants |
| `tests/phase3/test_units_and_graphs.py` | extend for self-loops, parallel transitions, parallel-activity node |
| `tests/phase2/test_p2_preflight_and_tokens.py` | widen the skip guard from assets to backend |
| `phase3/README.md`, `docs/PHASE4_INPUT_HANDOFF.md` | new artifacts, new contract |

**Not touched:** `phase1/`, `phase2/`, `phase1_output/`, `phase2_output/`, `units.py`, `detailed_graph.py`, `exact_index.py`, `bm25_index.py`, `embeddings.py`.

---

## 32. Migration impact on current outputs and tests

- `p3b1:` and `p3as1:` **both move.** Expected; re-pin, do not suppress. Record the old and new values in the migration note.
- 13 → 16 canonical artifacts; `artifacts.py` and `status` change shape.
- 125 existing Phase 3 tests: none assert the absent artifacts, so all should still pass; the overview edge- and link-count assertions will need updating (309 → 295, 1,524 → 1,575) — **update the expectation only after confirming the delta is exactly the intended −52 / +36 / +2 and −690 / +741**, never to make a test green.
- Phase 4: `docs/PHASE4_INPUT_HANDOFF.md` gains the ledger. Phase 4's existing goldset constants were already recorded as stale in project memory; M1 is the right moment to recompute them.
- The archived `protocol_graph` artifacts stay archived. **Do not restore them.**

---

## 33. Risks and rejected alternatives

| # | risk | mitigation |
|---|---|---|
| R1 | Coverage ledger read as attachment | separate artifact, separate vocabulary, gate G14, and the report states the attachment ceiling next to the coverage figure every time |
| R2 | Topic nodes become hubs | ≥20-member floor, degree cap in default traversal, `expandable: false` on `COVERS` |
| R3 | Sub-mode facets are Phase 3 inventions presented as source facts | `derived_in_phase3: true`, mandatory evidence quote, closed value set |
| R4 | LLM attaches plausibly but wrongly | candidate-set membership check + verbatim substring + refutation pass; failures land at `CANDIDATE` |
| R5 | The 41.9% ceiling is read as a target to beat | state it in the report; make "attachment %" a *secondary* metric behind "accounted %" and "grounded %" |
| R6 | `p3b1:` churn across M1–M5 | one identity move per milestone, recorded |
| R7 | Restoring transition detail inflates the overview | +36 self-loops and +~10 nodes on a 96-node graph; measured, negligible |

**Rejected alternatives, with reasons:**

1. **Restore `protocol_graph.py`.** Rejected: 43.4% of its output was quarantined by its own gates, and its authoritative yield (182 requirements) is *below* the current build's (184).
2. **Attach through the type cascade to lift the percentage.** Rejected: measured hub explosion (`V2G20-1022` → 60/64 stages). It would raise the headline number and lower every query's precision.
3. **One `INTRO` bucket for pre-protocol material.** Rejected by the prompt and by measurement: five distinct regions with distinct query behaviour (§8).
4. **Ask Phase 2 to compute the four missing applicability dimensions.** Rejected: re-opens a frozen phase for a derivation whose evidence lives in Phase 1 text; Phase 3 can do it with better provenance. Revisit only if M4 finds the Phase 1 signal insufficient.
5. **Represent coverage as graph edges.** Rejected: +13,753 non-behavioural edges (+22%) into a graph whose expansion policy is behavioural.
6. **Merge the four FSMs into one executable graph.** Rejected — already refuted by measurement in `combined_fsm_assessment.md` (25 false 2-hop paths). Nothing here changes that.
7. **Use embeddings to propose state placement for the 948 unreachable requirements.** Rejected: §24 forbids embeddings as final evidence, and the deterministic measurement says there is no path to verify a proposal against.

---

## 34. Open decisions

| # | decision | why it is open | who/what resolves it |
|---|---|---|---|
| D1 | The exact boundary of `ARCHITECTURE_AND_COMMUNICATION_MODEL` inside Clause 7 | needs the clause-by-clause read | M3 |
| D2 | Whether the 228 no-term-hit residuals yield a ninth topic | regex census cannot see it | M3 |
| D3 | Whether 7.4 (25 requirements, "V2G communication states") is a real FSM gap | title asserts protocol states; zero attachment | M3, requirement-by-requirement |
| D4 | Whether `CAUSES_PAUSE`/`CAUSES_RESUME` earn a place | 51 mentions but expressed as standby periods | M5, threshold ≥20 groundable |
| D5 | Whether the 4 unresolvable FSM refs are FSM errors or Phase 1 misses | absent from both source renderings | needs the original PDF |
| D6 | Whether to correct `V20G0-2645` → `V2G20-2645` in the input, or repair on read | correcting an input file changes an input digest | **your call** — I recommend repair-on-read with a logged correction, so the input stays byte-stable |
| D7 | Whether `state_family_group` (the 2 regex-derived groups, currently off) returns | disabled ablation | after M2's topic measurement |

---

## 35. Recommended next coding task

**M1 — topology repair and the coverage ledger.** One deterministic milestone, two new modules, no LLM, no new upstream dependency.

Ordered steps:

1. `phase3/regions.py` — annex-aware region mapper over `ancestor_clause_ids` (fixes the `clause_id == "Annex A"` trap). Unit-test against the §8 table; all 20 rows must reproduce exactly.
2. `phase3/inputs.py` — surface `transitions[].type == "optional_parallel_feature"` instead of dropping it; emit an explicit `unresolvable_fsm_refs` list (currently 5) into the build report.
3. `phase3/protocol_overview.py` —
   a. `NEXT_STAGE` gains `transition_ids[]` and `transition_class`;
   b. emit 36 `SELF_TRANSITION` edges;
   c. decompose the 690 `governing_requirement` links into the four `*_TRANSITION_CONTEXT` roles (target: 741 links, matching the archived decomposition);
   d. add `overview:parallel_activity:MultiplexedCommunication` with `MAY_RUN_IN_PARALLEL_WITH → overview:stage:{AC,DC}:ServiceSelection` and its 4 requirements;
   e. retire `mode_route:CROSS_CUTTING`.
4. `phase3/coverage.py` — the §12.2 algorithm; write `coverage/ledger.jsonl`, `coverage/residual_clusters.json`, `coverage/coverage_report.json`.
5. `phase3/validation.py` — gates G1–G11 and G14.
6. `phase3/artifacts.py`, `config.py`, `__main__.py` — register, configure, wire.
7. `tests/phase3/test_coverage.py` — the §19 invariants as executable assertions.
8. Rebuild; confirm determinism across three hash seeds; record the new `p3b1:`/`p3as1:`.

**Acceptance, stated as numbers to hit, not as "it works":**

```
ledger rows                          == 13,753
final_status set per unit            == 1 for every row
placement source breakdown           direct_section 13,280 / protocol_native 314 /
                                     owner_resolved 145 / actor_rule 2 / UNRESOLVED 12
UNRESOLVED                           == 12        (11 section-less requirements
                                                   + response_code:FAILED_NoNegotiation)
overview nodes                       == 96        (−1 mode_route:CROSS_CUTTING,
                                                   +1 parallel_activity)
overview edges                       == 295       (309 − 52 + 36 + 2)
overview SELF_TRANSITION edges       == 36
NEXT_STAGE edges                     == 129, and Σ|transition_ids| == 141
detail links                         == 1,575
*_TRANSITION_CONTEXT links           == 741       (271 + 339 + 131, plus the terminal split)
parallel_activity nodes              == 1, with 4 resolved requirements
unresolvable_fsm_refs reported       == 5
determinism                          identical canonical digest across 3 hash seeds
tests                                125 existing + new coverage tests, all passing
```

Do not start M2 until every one of those is met.

---

## Appendix A — Mandatory current-versus-target comparison

| Area | Current implementation | Measured status | Target requirement | Gap | Decision |
|---|---|---:|---|---|---|
| FSM import | 4 sequence files → 64 states, 177 transitions, 36 self-loops in the detailed graph | 177/177 transitions; 2 `optional_parallel_feature` **discarded**; 5 refs unresolvable | exact backbone, nothing dropped | parallel records; bad refs | **modify** |
| State families | 27 exact-label families, 64 occurrences, 0 executable family edges | invariant holds | shared non-executable anchors | none | **preserve** |
| Transition classification | detailed graph: full; overview: `NEXT_STAGE` on `(from,to)` | 177 → **129**; 36 self-loops **lost**; 12 parallel pairs merged | topology + grounded semantics | loop/parallel loss; no `transition_class` | **modify** |
| Requirement attachment | 493 `GOVERNS` + 690 `BELONGS_TO_STAGE` links over **177 distinct requirements**; +5 via overview markers | **184 / 1,631 = 11.3%**; ceiling **683 = 41.9%** | strong attachment + broad placement | 1,447 requirements unplaced; no placement layer at all | **add** |
| Residuals | none published | 1,447 requirements, 12,952 nodes with no ≤2-hop protocol path | complete classification | no artifact exists | **add** |
| Intro region | none | Clauses 1–6 = 451 blocks, no status | controlled pre-protocol placement | 5 regions to define | **add** |
| Modes / sub-modes | `mode` + `transfer_family` only | 4 of 6 dimensions `not_computed` × 4,339; requirement `mode` unknown 1,198 | data-driven applicability | 4 dimensions must be derived in Phase 3 | **add** |
| Cross-cutting identities | none (0 anchors, by design) | 14 candidates measured, 8 accepted by the §20 rule, 6 rejected; 228 residuals still unclassified | residual-driven discovery | no topic layer | **add** |
| Annex integration | `references_annex` 225 edges only; no annex nodes | 10 annexes, 3 normative, 73 requirements | typed relations | no annex node or typed relation | **add** |
| Semantic overlay | pinned by sha256; disposition + grounding enforced; audit streams counted, never loaded | lineage verified on both sides of the bridge | lineage-gated | `prompt_contract_version`, `model_id`, source/target resolution not gated | **modify** |
| Validation | 31 gates; 25/26 pass in a CPU build; 1 critical failure is the un-run embedding matrix | reproducible, deterministic | complete coverage + semantic safety | 14 gates missing | **add** |
| Tests | 125 focused (all pass); 888/889 local suite | the one failure is a missing `tokenizers` dep + an asset-keyed skip guard | focused + complete local suite | `requirements.txt`; skip guard | **modify** |

---

## Appendix B — Measurement provenance

All figures were produced in a clean container from a byte-verified copy of the repository. Scripts: `analysis/req_inventory.py`, `residual_analysis.py`, `signals.py`, `nearest_owner.py`, `union.py`, `doc_regions.py`, `regions2.py`, `annex.py`, `modes.py`, `applic.py`, `vocab.py`, `crosscut.py`, `billing.py`, `fsm2.py`, `section_owner.py`.

Corpus identity at audit time:

```
phase1.build_id                b1:e768ca805f0e1aeeb3f10403f1e5b1e0
phase1.artifact_set_digest     as1:eb60624facac427396210162c8efa245      (phase1-v4)
phase2.build_id                p2b1:4dd0309243aa9e314823d6ac1ca36290
phase2.artifact_set_digest     p2as1:bb148242920276434547551e8ea947ae    (phase2-p1)
fgh.artifact_set_digest        fghas1:546aa2c56c37b3262303f3dffd490f0b   (fgh-1)
accepted_overlay.sha256        1d725217efa66bfef38b33ac45fd92b21e38349464f1173e05c12447a6275a6d
fsm.ac / dc / wpt / acdp       21db64a5… / 3fafa715… / 1bb21946… / 20479d88…
phase3 canonical tree digest   c6d612ff446f38051b8d43979da82b9569600ec1da219e73409acc3f98a94f62
```

**End of plan. No implementation performed.**
