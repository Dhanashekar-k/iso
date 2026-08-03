"""Phase 2 — the semantic layer over Phase 1's deterministic structure.

    python -m phase2

Pass 1 is deterministic and builds the entity/edge/stage graph from `phase1_output/` and
the FSM files. Pass 2 is the LLM enrichment: packets are built and measured, calls are
made, every returned item is validated against its family contract, surviving mentions
are canonicalised, relations are generated and independently verified, conflicts are
reconciled, and the result is published as an immutable versioned artifact set.

LLM output is non-authoritative until it has passed validation, and no model value may
overwrite a deterministic one.
"""
PROMPT_CONTRACT = "p2-prompt-5"
