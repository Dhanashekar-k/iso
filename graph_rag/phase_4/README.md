# Phase 4 — agentic graph-RAG retrieval loop (local)

Phase 3 builds assets (corpus, hybrid index, graph) and returns **seed nodes**.
Phase 4 turns seeds into a **sufficient evidence bundle** and an answer, via a
bounded reflective loop. Graph backend is **local NetworkX** (`phase3_index/graph.pkl`);
Neo4j is intentionally not used (see `../SETUP_NEO4J.md` if ever needed).

## Pipeline

```
plan ─▶ retrieve ─▶ expand ─▶ rank ─▶ evaluate ─┬─(gap)──▶ retrieve (loop)
                                                 └─(sufficient | cap)──▶ answer
```

| stage | file | LLM? | local? | what it does |
|---|---|---|---|---|
| plan | `planner.py` | yes | — | query → sub-questions + mode (coverage contract) |
| retrieve | (phase_3) | no | needs Qdrant | hybrid → tagged seeds |
| expand | `expand.py` | no | yes | depth-capped walk over dependency/sequence/reference edges, mode-filtered |
| rank | `rank.py` | no | yes | personalized PageRank → trim to budget |
| judge | `judge.py` | yes | — | prune ambiguous frontier only (typed deps never pruned) |
| evaluate | `evaluator.py` | yes | — | per-sub-question sufficiency → gap query |
| answer | `answerer.py` | yes | — | grounded answer + citations |
| orchestrate | `pipeline.py` | — | — | plain loop **and** LangGraph builder |
| diagnostic | `diagnose.py` | no* | needs Qdrant | seed-vs-expansion recall test |

Hard caps (config `phase4`): `hard_max_rounds` (4), `max_bundle_nodes` (60).
The loop is bounded by construction.

## Run

```bash
# graph-only expansion of explicit seeds (no Qdrant, no LLM) — smoke test
python -m phase_4.expand --seeds requirement:V2G20-2229,requirement:V2G20-2228 --mode COMMON --depth 2

# the decisive diagnostic: does expansion recover gov-reqs/messages from REAL seeds?
python -m phase_4.diagnose                 # writes phase3_eval_results/results_p4_diag.json

# full agentic loop (needs Qdrant + LLM endpoint up)
python -m phase_4.pipeline "If an attacker spoofs AuthorizationSetupRes, can the EVCC skip authorization?" --mode COMMON

# graph-only single pass through the pipeline (needs Qdrant, no LLM)
python -m phase_4.pipeline "..." --no-llm
```

LangGraph (optional, for LangSmith tracing): `from phase_4.pipeline import build_app`
(requires `pip install langgraph`). Same nodes as the plain loop.

## Config knobs (add under `phase4:` as needed)

```yaml
phase4:
  expand_depth:     2                 # graph walk depth cap
  expand_layers:    [dependency, sequence, reference]
  max_bundle_nodes: 60                # PageRank budget
  hard_max_rounds:  4
  temperature:      0.0
```

## Status / known issue

Measured on the goldset (mined-anchor proxy seeds): expansion lifts gov_req_recall
from the hybrid baseline ~0.05 toward ~0.4 — real, but it plateaus, and **the
PageRank trim to budget currently lowers gov coverage** (~0.41 untrimmed → ~0.27 at
budget 60) because nearby requirements crowd out the 2-hop governing requirements.
Next tuning step: type-aware ranking (reserve budget slots for governing-req
candidates and messages; keep all depth-1 dependency neighbors), validated by
`diagnose.py` on **real** Phase 3 seeds. If real-seed recall stays low, the
bottleneck is Phase 3 seed quality, not Phase 4 — fix retrieval first.
