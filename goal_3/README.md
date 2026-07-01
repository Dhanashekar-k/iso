# Goal 3 — Agentic, Evidence-Grounded Candidate Attack Generation (textual)

This package generates **textual, evidence-grounded, Dolev-Yao-style candidate
attack hypotheses** for ISO 15118-20. It is defensive, specification-level
research: every candidate is a **hypothesis**, never a confirmed vulnerability.

**This stage stops at textual analysis. There is no NuSMV here.** NuSMV/SMV
conversion is a later stage that will depend on how the textual threat model and
attack sequence are mapped into a formal model.

## Pipeline

```
Planner
  → [outer loop: one ISO mode at a time]
      → [inner loop, per (mode, candidate):
            Retriever (Graph RAG self-reflection)
            → Generator (Dolev-Yao candidate hypothesis)
            → Evaluator (verdict + revised candidate queries)
            → Retriever again if more evidence is needed]
  → final textual candidate-attack analysis (Markdown + JSON)
```

- **Planner** (`goal3/planner.py`): accepts a high-level attack query and/or a
  CVE-derived threat pattern. Resolves the mode(s) deterministically and emits
  **mode-scoped candidate directions**, each with several **candidate queries**
  (attack discovery is a search problem). Carries a comprehensive ISO 15118-20
  crash course (`goal3/crash_course.py`) for retrieval planning — orientation
  only, never treated as ground truth.
- **CVE adapter** (`goal3/cve_adapter.py`): *adapts* the existing
  `../cve_threat_model` tool. A **CVE ID** is retrieved from the web (Tavily); a
  **pasted CVE description** is used offline. Either is turned into the existing
  `ThreatIR` and then into a transferable, textual threat-pattern abstraction
  (attacker capabilities/actions, honest actions, interleaving, preconditions,
  affected property, source-protocol assumptions). The NuSMV half of that tool is
  **not** used. The CVE pattern only **seeds** the Planner.
- **Retriever** (`goal3/retriever_adapter.py`): *adapts* the Goal 1 retriever
  (`../graph_rag` `phase_4.pipeline.run_pipeline`) — hybrid search + graph
  expansion + self-reflection + evidence-sufficiency. It is **not** reimplemented.
- **Generator** (`goal3/generator.py`): writes the textual Dolev-Yao hypothesis,
  grounded in retrieved evidence, keeping the five-way distinction explicit
  (ISO-defined / abstraction / implementation assumption / candidate / formal
  result — the last is always `not_checked` here).
- **Evaluator** (`goal3/evaluator.py`): judges whether the candidate could work
  AND updates the candidate queries for another retrieval round when needed.
- **Orchestrator** (`goal3/orchestrator.py`): runs the two loops and the exit
  strategy.

## What is reused vs. new

| Concern | Reused (adapter) | Owned by Goal 3 |
|---|---|---|
| ISO evidence retrieval | `../graph_rag` `run_pipeline` | thin adapter + normalization |
| CVE → threat pattern | `../cve_threat_model` retrieve + `ThreatIR` | offline text path + Goal-3 enrichment |
| Planner / Generator / Evaluator / loop | — | all of `goal3/` |

`graph_rag` and the CVE extraction logic are **not duplicated**.

## Configure the LLM (deployed separately)

The LLM is **not** run inside `goal_3`. Deploy it on your GPU server with vLLM
(OpenAI-compatible) and point Goal 3 at it via environment variables — nothing is
hardcoded:

```bash
export LLM_BASE_URL="http://your-gpu-node:8000/v1"
export LLM_API_KEY="EMPTY"          # fine for an open vLLM server
export LLM_MODEL="Qwen/Qwen3-235B-A22B-Thinking"
# CVE-ID web retrieval also needs TAVILY_API_KEY (already in the repo-root .env)
```

These map automatically onto the names the reused subsystems expect
(`OPENAI_*` for `graph_rag`, `VLLM_*` for the CVE tool), so everything hits one
endpoint. Client-side concurrency is configurable and low by default (`llm.concurrency`,
recommended 1–4) — this pipeline favors reasoning quality over throughput.

## Run

```bash
cd ISO/goal_3

# high-level query, all modes
python run_goal3.py --query "downgrade attack during authentication"

# single mode
python run_goal3.py --query "replay during authorization" --mode DC

# CVE-seeded (web)
python run_goal3.py --cve-id CVE-2025-12357 --mode AC

# CVE-seeded (offline pasted description)
python run_goal3.py --cve-file my_cve.txt --query "private/public SECC confusion"
```

Outputs are written to `outputs/<timestamp>_<label>.md` (readable analysis) and
`.json` (full structured trace), and the Markdown is printed to stdout.

## Degraded / offline behavior

- **No LLM endpoint set:** the pipeline still runs the deterministic planner and
  (if the `graph_rag` index/graph exist) a graph-only retrieval pass, but does
  **not** generate or evaluate hypotheses. Useful for wiring checks.
- **`graph_rag` assets missing:** retrieval is reported as unavailable per unit
  (with a note); the run continues so you can see the plan.

## Dependencies

`requests`, `pyyaml`, `python-dotenv` for the core. The CVE web path additionally
needs the CVE tool's deps (`../cve_threat_model/requirements.txt`: langgraph,
langchain, langchain-openai, langchain-tavily); retrieval needs the `graph_rag`
deps and a built phase-3 index/graph. These are only required when that adapter is
actually exercised.

## Scope reminder

No NuSMV. No strict final-report schema is enforced yet. The focus is pipeline
behavior: plan → retrieve → generate → evaluate → loop → textual candidate
analysis, with evidence grounding and mode isolation throughout.
