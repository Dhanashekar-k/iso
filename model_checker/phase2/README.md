# Goal 2 Phase 2: Formal Fact Extraction

This package takes Shared Phase 1 outputs (`knowledge_base.json`, `blocks.jsonl`, `nodes.jsonl`, evidence units, tables, figures) and creates model-checker-ready formal facts.

This phase **uses an LLM** because it converts raw evidence into typed formal facts. It does **not** generate NuSMV code.

## Processing strategy

- Text evidence is batched with `--text-batch-size 4` by default.
- Tables are processed one at a time, with their caption/title included.
- Figures/images are processed one at a time, with their caption/title included.
- Independent LLM calls are parallelized with `--llm-concurrency N`.

## Run

```bash
python run_phase2_goal2.py --phase1-root phase1_output/ --output-root phase2_output_goal2/ --llm-api-base http://127.0.0.1:8000/v1 --model YOUR_MODEL --llm-concurrency 4 --text-batch-size 4 --verbose
```

For 8 GPU vLLM deployments, start with `--llm-concurrency 4`, then try 6 or 8 if JSON quality and latency remain stable.

## Outputs

- `formal_facts_raw.jsonl`
- `formal_facts_clean.jsonl`
- `quarantined_facts.jsonl`
- `message_nodes.jsonl`
- `state_nodes.jsonl`
- `message_pair_nodes.jsonl`
- `timer_nodes.jsonl`
- `response_code_nodes.jsonl`
- `field_nodes.jsonl`
- `property_nodes.jsonl`
- `protocol_fact_edges.jsonl`
- `phase2_formal_coverage_report.json`

## Important design rules

- Protocol names are preserved exactly as evidence shows them.
- `message_pair` facts must include `sender` and `receiver`.
- `timer` facts must include exact `timer_name`, `owner`, and `applies_to`.
- Weak facts are quarantined.
- No NuSMV code is generated in this phase.
