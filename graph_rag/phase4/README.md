# Phase 4 — evidence-grounded answering and evaluation

**Status: not implemented yet. Planned after Phase 3.**

This directory contains documentation only. There is no Phase 4 code in the active tree.
`phase4_output/` is empty and reserved.

**Phase 4 depends on the completed Phase 3 retrieval system.** It consumes the graph, the
retrieval units, the indexes and the expansion machinery Phase 3 produces. There is nothing
to build here until Phase 3 exists.

## Intended scope

| area | what it covers |
|---|---|
| query understanding | classify the query — direct, broad, multi-entity, multi-hop, process/lifecycle, comparison, higher-order — and extract the entities, modes and clauses it names |
| retrieval planning | decompose the query into sub-questions and decide which channels and which graph relations each one needs |
| hybrid retrieval | drive Phase 3's exact-term, lexical, dense and graph channels |
| graph-aware reasoning | traverse relations, follow requirement and FSM dependencies, assemble multi-hop paths |
| evidence bundling | collect the retrieved records into one traceable evidence set per sub-question |
| answer generation | produce the answer from that evidence set and nothing else |
| citation grounding | every claim in the answer tied to a source record and a verbatim quote; an ungrounded claim is a failure, not a stylistic issue |
| self-reflection | judge whether the retrieved evidence is *sufficient*; if not, say what is missing, reformulate, retrieve again, expand the graph, rerank, and re-check |
| failure detection | recognise when the source does not support a complete answer, and abstain or report uncertainty rather than fill the gap |
| evaluation | a goldset, ablations across the retrieval channels and expansion strategies, and defensible reporting |

## The rule that shapes the design

Self-reflection exists to improve **retrieval coverage** and reasoning. It must never be
used to invent unsupported information. An iteration that adds no new retrieved evidence
adds no new claims.

Abstention is a correct outcome. For a protocol specification, "the source does not state
this" is a better answer than a plausible one.
