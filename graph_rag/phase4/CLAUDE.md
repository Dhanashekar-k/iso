# CLAUDE.md — Phase 4

**Phase 4 is not implemented yet, and must not be started before Phase 3 is complete.**
This directory holds documentation only. There is no Phase 4 code in the active tree, and
`phase4_output/` is empty and reserved.

## Dependency

Phase 4 consumes the Phase 3 retrieval system: the constructed graph, the retrieval units,
the vector and lexical indexes, and the graph-expansion interface. None of those exist yet.
Building an answer layer against `phase2_output/` directly would bypass retrieval entirely
and produce a result that says nothing about the research question.

## Rules for whoever implements it

**Answers come from retrieved evidence, and from nothing else.** Every claim carries a
source record id and a verbatim quote. An ungrounded claim is a defect, not a formatting
choice.

**Self-reflection improves retrieval, never content.** It may identify what is missing,
reformulate, decompose, retrieve more, expand the graph and rerank. It may not add a claim
that no retrieved record supports. An iteration that retrieves nothing new adds nothing new.

**Abstention is a correct outcome.** When the source does not support a complete answer,
report that and report the uncertainty. For a protocol specification a confident wrong
answer is worse than an admitted gap.

**Unknown applicability is non-excluding**, here as everywhere. Do not drop evidence
because its mode is unknown.

**Evaluation must be defensible.** Fix the goldset's mode consistency, run ablations that
isolate each retrieval channel and each expansion strategy, and report what was measured
rather than what was hoped for. Inspectable intermediate outputs are part of the
deliverable.

**Do not use `archive/` as an implementation source.** An earlier Phase 4 attempt exists in
`archive/` and predates the current contracts.

**Do not modify Phase 1, Phase 2 or Phase 3 merely to simplify Phase 4.**
