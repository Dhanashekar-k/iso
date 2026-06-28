"""
Step 2 — Retrieval Evidence Planner / Gap-Compensating Retrieval Builder.

This module sits between the Step 1 planner and the downstream attack
generator.  It takes the planner JSON, analyses it for gaps, builds
graph-aware retrieval tasks, calls the existing Phase 3 Graph RAG
retrieval from goal_rag, runs self-reflection to check evidence
sufficiency, and returns a structured evidence bundle.

Pipeline:
  Planner JSON (Step 1)
    -> Gap Analysis         (LLM inspects planner for shallow/missing fields)
    -> Common-Core Tasks    (cross-mode evidence: definitions, timers, TLS, ...)
    -> Mode-Specific Tasks  (per-mode state paths + messages)
    -> Phase 3 Retrieval    (hybrid Graph RAG: BM25 + dense + graph expansion)
    -> Evidence Pool        (de-duplicated, scored)
    -> Self-Reflection      (LLM judges sufficiency against evidence checklist)
    -> Follow-up Retrieval  (directed expansion for remaining gaps)
    -> Final Evidence Bundle
"""

from __future__ import annotations

import json
import logging
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from goal3.llm_client import LLMClient, LLMConfig
from goal3.protocol_config import (
    load_protocol_context,
    get_mode_state_paths,
    build_mode_states_text,
)

logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────────────────────────────
# Constants (non-ISO-specific)
# ──────────────────────────────────────────────────────────────────────

WHITESPACE_RE = re.compile(r"\s+")
MAX_SNIPPET = 600
MAX_REFLECTION_ROUNDS = 3
MAX_FOLLOW_UP_QUERIES_PER_ROUND = 3


# ──────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────

def _norm(text: Any) -> str:
    return WHITESPACE_RE.sub(" ", str(text or "")).strip()


def _trunc(text: Any, n: int = MAX_SNIPPET) -> str:
    t = _norm(text)
    return t if len(t) <= n else t[:n].rstrip() + " ...[truncated]"


def _norm_key(q: str) -> str:
    return re.sub(r"\s+", " ", q.strip().lower())


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


# ──────────────────────────────────────────────────────────────────────
# Evidence Pool (local copy; mirrors Phase 4 structure)
# ──────────────────────────────────────────────────────────────────────

@dataclass
class EvidenceItem:
    evidence_id: str
    rank: int
    score: float
    evidence_type: str
    modality: str
    section_title: str
    classification: str
    snippet: str
    page_indices: List[int]
    requirement_refs: List[str]
    score_breakdown: Dict[str, Any]
    retrieved_round: int
    retrieval_task: str = ""
    fills_gap: Optional[str] = None

    def to_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items()}


class EvidencePool:
    """De-duplicated pool of evidence gathered across all retrieval tasks."""

    def __init__(self) -> None:
        self._items: Dict[str, EvidenceItem] = {}

    def add(self, item: EvidenceItem) -> bool:
        if item.evidence_id in self._items:
            old = self._items[item.evidence_id]
            if item.score > old.score:
                self._items[item.evidence_id] = item
            return False
        self._items[item.evidence_id] = item
        return True

    def add_from_phase3(
        self,
        results: List[dict],
        round_num: int,
        task_name: str = "",
        fills_gap: Optional[str] = None,
    ) -> int:
        new = 0
        for r in results:
            item = EvidenceItem(
                evidence_id=_norm(r.get("evidence_id")),
                rank=r.get("rank", 0),
                score=r.get("score", 0.0),
                evidence_type=_norm(r.get("evidence_type")),
                modality=_norm(r.get("modality")),
                section_title=_norm(r.get("section_title")),
                classification=_norm(r.get("classification")),
                snippet=_norm(r.get("snippet")),
                page_indices=r.get("page_indices", []),
                requirement_refs=r.get("requirement_refs", []),
                score_breakdown=r.get("score_breakdown", {}),
                retrieved_round=round_num,
                retrieval_task=task_name,
                fills_gap=fills_gap,
            )
            if self.add(item):
                new += 1
        return new

    @property
    def size(self) -> int:
        return len(self._items)

    def all_items(self) -> List[EvidenceItem]:
        return sorted(self._items.values(), key=lambda e: -e.score)

    def top(self, k: int) -> List[EvidenceItem]:
        return self.all_items()[:k]

    def modality_counts(self) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for item in self._items.values():
            counts[item.modality] = counts.get(item.modality, 0) + 1
        return counts

    def all_requirement_refs(self) -> List[str]:
        refs: List[str] = []
        seen: Set[str] = set()
        for item in self.all_items():
            for r in item.requirement_refs:
                if r not in seen:
                    seen.add(r)
                    refs.append(r)
        return refs

    def all_section_titles(self) -> List[str]:
        seen: Set[str] = set()
        out: List[str] = []
        for item in self.all_items():
            t = item.section_title
            if t and t not in seen:
                seen.add(t)
                out.append(t)
        return out

    def evidence_context_for_llm(
        self, max_items: int = 20, max_chars: int = MAX_SNIPPET
    ) -> str:
        parts: List[str] = []
        for idx, item in enumerate(self.top(max_items), 1):
            lines = [
                f"[Evidence {idx}]",
                f"  id: {item.evidence_id}",
                f"  type: {item.evidence_type} | modality: {item.modality}",
                f"  section: {item.section_title}",
                f"  classification: {item.classification}",
                f"  task: {item.retrieval_task}",
            ]
            if item.requirement_refs:
                lines.append(f"  requirements: {', '.join(item.requirement_refs[:5])}")
            if item.page_indices:
                lines.append(f"  pages: {item.page_indices}")
            lines.append(f"  snippet: {_trunc(item.snippet, max_chars)}")
            parts.append("\n".join(lines))
        return "\n\n".join(parts)


# ──────────────────────────────────────────────────────────────────────
# Phase 3 Invocation (subprocess, same pattern as Phase 4)
# ──────────────────────────────────────────────────────────────────────

def call_phase3(
    phase3_script: Path,
    index_root: Path,
    query: str,
    *,
    python: str = sys.executable,
    top_k: int = 15,
    dense_k: int = 40,
    bm25_k: int = 40,
    graph_seed_k: int = 5,
    skip_dense: bool = False,
    use_reranker: bool = False,
    device: str = "cpu",
) -> dict:
    """Run Phase 3 search as a subprocess and return parsed JSON."""
    cmd = [
        python, str(phase3_script), "search",
        "--index-root", str(index_root),
        "--query", query,
        "--top-k", str(top_k),
        "--dense-k", str(dense_k),
        "--bm25-k", str(bm25_k),
        "--graph-seed-k", str(graph_seed_k),
        "--device", device,
        "--json",
    ]
    if skip_dense:
        cmd.append("--skip-dense")
    if use_reranker:
        cmd.append("--use-reranker")

    logger.info("Phase 3 query: %s", query)
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(
            f"Phase 3 search failed (exit {proc.returncode}).\n"
            f"CMD: {' '.join(cmd)}\nSTDERR:\n{proc.stderr[:2000]}"
        )

    stdout = proc.stdout
    json_start = stdout.rfind('\n{"')
    if json_start < 0:
        json_start = stdout.find("{")
    else:
        json_start += 1
    if json_start < 0:
        raise RuntimeError(f"Phase 3 produced no JSON.\nSTDOUT:\n{stdout[:2000]}")
    return json.loads(stdout[json_start:])


# ──────────────────────────────────────────────────────────────────────
# Retrieval Task Dataclass
# ──────────────────────────────────────────────────────────────────────

@dataclass
class RetrievalTask:
    """A single directed retrieval task for Phase 3."""
    task_id: str
    task_type: str              # "common_core" | "mode_specific" | "gap_fill"
    mode: Optional[str]         # None for common-core tasks
    query: str                  # search query for Phase 3
    graph_start_nodes: List[str]    # states/entities to start graph expansion from
    expansion_targets: List[str]    # what connected evidence to look for
    evidence_required: List[str]    # checklist of what this task must find
    priority: str = "high"          # high | medium | low
    rationale: str = ""             # why this task exists

    def to_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items()}


# ──────────────────────────────────────────────────────────────────────
# LLM Prompts for Step 2
# ──────────────────────────────────────────────────────────────────────

GAP_ANALYSIS_SYSTEM = """You are a retrieval strategist for an ISO 15118-20 security analysis pipeline.

You are given a planner output from Step 1. The planner proposed an initial attack hypothesis
direction, but it may be incomplete, shallow, or missing critical protocol evidence.

Your job: analyse the planner output for gaps and weaknesses that the retrieval system
must compensate for.

Return strict JSON:
{
  "overall_quality": "good | adequate | shallow | poor",
  "gaps": [
    {
      "gap_type": "missing_upstream_state | missing_downstream_state | weak_retrieval_query | missing_mode_evidence | incomplete_causal_chain | missing_timer_evidence | missing_message_definition | missing_error_handling | missing_section | too_broad_section | other",
      "description": "what is missing or weak",
      "severity": "critical | important | minor",
      "suggested_fix": "what to retrieve to fix this gap"
    }
  ],
  "upstream_states_to_add": ["states upstream of the planner's entry state that should be inspected"],
  "downstream_states_to_add": ["states downstream that show the bad effect propagation"],
  "missing_concepts": ["protocol concepts not covered by the planner's retrieval queries"],
  "retrieval_query_improvements": ["better or additional retrieval queries to add"],
  "mode_specific_gaps": {
    "<mode>": "what mode-specific evidence is missing for this mode"
  }
}

Rules:
- Be specific about what is missing. Do not give generic advice.
- Think about the causal chain: entry state -> intermediate transitions -> bad effect state.
- Check if the planner picked an entry state that is too late in the protocol.
- Check if retrieval queries are too broad or too narrow.
- Check if mode-specific state paths and messages are addressed.
- Check if timer/timeout evidence is needed but not requested.
- Check if error-handling rules are relevant but not requested.
"""

RETRIEVAL_TASK_BUILDER_SYSTEM = """You are building retrieval tasks for an ISO 15118-20 Graph RAG system.

Given:
1. The planner output (attack direction)
2. The gap analysis (what's missing)
3. Mode state paths (for graph expansion)

Build a set of concrete retrieval tasks. Each task is a search query that the
Graph RAG will execute. The Graph RAG supports:
- Text search (BM25 + dense vectors)
- Graph-connected expansion (1-hop from seed nodes: states, messages, timers, fields, requirements)
- Identifier lookup (message names, requirement IDs, timer names)

Return strict JSON:
{
  "common_core_tasks": [
    {
      "task_id": "cc_<n>",
      "query": "<specific search query for Phase 3>",
      "graph_start_nodes": ["<state or entity names to seed graph expansion>"],
      "expansion_targets": ["<what to expand to: transitions, requirements, messages, timers, fields, error_handling>"],
      "evidence_required": ["<what evidence this task must find>"],
      "priority": "high | medium | low",
      "rationale": "<why this task is needed>"
    }
  ],
  "mode_specific_tasks": [
    {
      "task_id": "ms_<mode>_<n>",
      "mode": "<AC|DC|WPT|ACDP>",
      "query": "<mode-specific search query>",
      "graph_start_nodes": ["<mode-specific states>"],
      "expansion_targets": ["<what to expand>"],
      "evidence_required": ["<what must be found>"],
      "priority": "high | medium | low",
      "rationale": "<why>"
    }
  ],
  "graph_expansion_policy": {
    "max_hops": 2,
    "expand_upstream": true,
    "expand_downstream": true,
    "include_requirement_ids": true,
    "include_message_definitions": true,
    "include_timer_definitions": true,
    "include_field_definitions": true,
    "include_error_handling": true,
    "include_tables_figures": true
  }
}

Rules:
- Common-core tasks cover evidence that applies across all modes (definitions, TLS, certificates, timers, security concepts).
- Mode-specific tasks cover evidence unique to each mode's state path.
- Each query should be a natural-language search string suitable for the Graph RAG.
- graph_start_nodes should be concrete state names, message names, or entity names from the ISO 15118-20 spec.
- Keep the total number of tasks reasonable (3-6 common-core, 1-3 per mode).
- Prioritize tasks that fill critical gaps identified in the gap analysis.
"""

EVIDENCE_SUFFICIENCY_SYSTEM = """You evaluate whether the retrieved evidence is sufficient to support
a grounded attack hypothesis for ISO 15118-20.

You are given:
1. The original user query
2. The planner output (attack direction)
3. The evidence checklist (what must be present)
4. The current evidence pool

Evaluate and return strict JSON:
{
  "sufficient": true/false,
  "confidence": 0.0-1.0,
  "checklist_results": {
    "has_state_path": true/false,
    "has_message_definitions": true/false,
    "has_timer_timeout_rules": true/false,
    "has_error_handling_rules": true/false,
    "has_downstream_effect_evidence": true/false,
    "has_mode_specific_evidence": true/false,
    "has_dolev_yao_compatibility": true/false,
    "has_requirement_ids": true/false,
    "has_causal_chain": true/false
  },
  "missing_evidence": [
    {
      "description": "what is still missing",
      "target_type": "state | message | timer | requirement | section | table | figure",
      "follow_up_query": "targeted query to fill this gap",
      "priority": "high | medium | low"
    }
  ],
  "contradictions": ["any contradictory evidence found"],
  "reason": "brief explanation of sufficiency judgment"
}

Rules:
- Be conservative: mark sufficient=true only when the evidence clearly supports
  building a grounded attack hypothesis.
- The evidence must cover the full causal chain from entry state to bad effect.
- Mode-specific evidence is required if the planner routes to specific modes.
- Requirement IDs (V2G20-xxx) strengthen the evidence significantly.
"""


# ──────────────────────────────────────────────────────────────────────
# Step 2 Pipeline
# ──────────────────────────────────────────────────────────────────────

class Step2EvidenceBridge:
    """Converts planner output into graph-grounded retrieval tasks and
    returns a structured evidence bundle."""

    def __init__(
        self,
        llm: LLMClient,
        phase3_script: Path,
        index_root: Path,
        *,
        protocol_context: Optional[Dict[str, Any]] = None,
        python: str = sys.executable,
        top_k: int = 15,
        dense_k: int = 40,
        bm25_k: int = 40,
        graph_seed_k: int = 5,
        skip_dense: bool = False,
        use_reranker: bool = False,
        device: str = "cpu",
        max_reflection_rounds: int = MAX_REFLECTION_ROUNDS,
        verbose: bool = False,
        debug_dir: Optional[Path] = None,
    ) -> None:
        self.llm = llm
        self.phase3_script = phase3_script.resolve()
        self.index_root = index_root.resolve()
        # Load protocol context from config (no hardcoded ISO data)
        self.protocol_ctx = protocol_context or load_protocol_context()
        self.mode_state_paths = self.protocol_ctx.get("mode_state_paths", {})
        self.python = python
        self.top_k = top_k
        self.dense_k = dense_k
        self.bm25_k = bm25_k
        self.graph_seed_k = graph_seed_k
        self.skip_dense = skip_dense
        self.use_reranker = use_reranker
        self.device = device
        self.max_reflection_rounds = max_reflection_rounds
        self.verbose = verbose
        self.debug_dir = debug_dir

    # ── Main entry point ──────────────────────────────────────────────

    def run(
        self,
        user_query: str,
        planner_json: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Execute the full Step 2 pipeline.

        Returns the structured evidence bundle.
        """
        start_time = time.time()
        pool = EvidencePool()
        queries_seen: Set[str] = set()
        retrieval_log: List[dict] = []

        if self.verbose:
            print(f"\n{'='*70}")
            print(f"[Step 2] Starting evidence bridge")
            print(f"[Step 2] Query: {user_query}")
            print(f"[Step 2] Attack family: {planner_json.get('attack_family')}")
            print(f"[Step 2] Modes: {planner_json.get('mode_routing', {}).get('modes_to_run', [])}")
            print(f"{'='*70}")

        # ── 1. Gap Analysis ───────────────────────────────────────────
        if self.verbose:
            print(f"\n[Step 2] Phase 1: Analysing planner gaps...")
        gap_analysis = self._analyse_gaps(user_query, planner_json)
        self._save_debug("gap_analysis.json", gap_analysis)

        if self.verbose:
            quality = gap_analysis.get("overall_quality", "unknown")
            n_gaps = len(gap_analysis.get("gaps", []))
            print(f"  Planner quality: {quality}, gaps found: {n_gaps}")

        # ── 2. Build Retrieval Tasks ──────────────────────────────────
        if self.verbose:
            print(f"\n[Step 2] Phase 2: Building retrieval tasks...")
        task_plan = self._build_retrieval_tasks(user_query, planner_json, gap_analysis)
        self._save_debug("retrieval_task_plan.json", task_plan)

        common_tasks = self._parse_tasks(
            task_plan.get("common_core_tasks", []), "common_core"
        )
        mode_tasks = self._parse_tasks(
            task_plan.get("mode_specific_tasks", []), "mode_specific"
        )
        graph_policy = task_plan.get("graph_expansion_policy", {})
        all_tasks = common_tasks + mode_tasks

        if self.verbose:
            print(f"  Common-core tasks: {len(common_tasks)}")
            print(f"  Mode-specific tasks: {len(mode_tasks)}")
            print(f"  Total tasks: {len(all_tasks)}")

        # ── 3. Also include planner's own retrieval queries ───────────
        planner_queries = planner_json.get("retrieval_queries", [])
        for i, pq in enumerate(planner_queries):
            entry = planner_json.get("relevant_states", {}).get("attack_entry_state", "")
            all_tasks.append(RetrievalTask(
                task_id=f"planner_q{i+1}",
                task_type="planner_original",
                mode=None,
                query=pq,
                graph_start_nodes=[entry] if entry else [],
                expansion_targets=["transitions", "requirements", "messages"],
                evidence_required=[],
                priority="medium",
                rationale="Original planner retrieval query",
            ))

        # ── 4. Execute Retrieval Tasks ────────────────────────────────
        if self.verbose:
            print(f"\n[Step 2] Phase 3: Executing {len(all_tasks)} retrieval tasks...")

        round_num = 0
        for task in all_tasks:
            nk = _norm_key(task.query)
            if nk in queries_seen:
                if self.verbose:
                    print(f"  [SKIP] {task.task_id}: duplicate query")
                continue
            queries_seen.add(nk)
            round_num += 1

            if self.verbose:
                mode_label = f" [{task.mode}]" if task.mode else ""
                print(f"  [{task.task_id}]{mode_label} {_trunc(task.query, 80)}")

            try:
                p3_result = call_phase3(
                    phase3_script=self.phase3_script,
                    index_root=self.index_root,
                    query=task.query,
                    python=self.python,
                    top_k=self.top_k,
                    dense_k=self.dense_k,
                    bm25_k=self.bm25_k,
                    graph_seed_k=self.graph_seed_k,
                    skip_dense=self.skip_dense,
                    use_reranker=self.use_reranker,
                    device=self.device,
                )
                results = p3_result.get("results", [])
                new_count = pool.add_from_phase3(
                    results, round_num, task_name=task.task_id
                )
                retrieval_log.append({
                    "task_id": task.task_id,
                    "task_type": task.task_type,
                    "mode": task.mode,
                    "query": task.query,
                    "results_count": len(results),
                    "new_evidence": new_count,
                    "pool_size": pool.size,
                })
                if self.verbose:
                    print(f"    -> {len(results)} results, {new_count} new (pool: {pool.size})")
            except Exception as exc:
                logger.warning("Retrieval task %s failed: %s", task.task_id, exc)
                retrieval_log.append({
                    "task_id": task.task_id,
                    "task_type": task.task_type,
                    "mode": task.mode,
                    "query": task.query,
                    "error": str(exc),
                })
                if self.verbose:
                    print(f"    -> ERROR: {exc}")

        self._save_debug("retrieval_log.json", retrieval_log)

        # ── 5. Self-Reflection Loop ───────────────────────────────────
        if self.verbose:
            print(f"\n[Step 2] Phase 4: Self-reflection (pool: {pool.size} items)...")

        reflection_history: List[dict] = []
        for refl_round in range(1, self.max_reflection_rounds + 1):
            sufficiency = self._evaluate_sufficiency(
                user_query, planner_json, pool
            )
            reflection_history.append({
                "round": refl_round,
                "sufficiency": sufficiency,
            })
            self._save_debug(f"sufficiency_round_{refl_round}.json", sufficiency)

            if self.verbose:
                print(f"  Round {refl_round}: sufficient={sufficiency.get('sufficient')}"
                      f"  confidence={sufficiency.get('confidence')}")

            if sufficiency.get("sufficient"):
                if self.verbose:
                    print(f"  Evidence sufficient — stopping reflection loop.")
                break

            # Get missing evidence and do follow-up retrieval
            missing = sufficiency.get("missing_evidence", [])
            if not missing:
                if self.verbose:
                    print(f"  No actionable missing evidence — stopping.")
                break

            # Sort by priority
            priority_order = {"high": 0, "medium": 1, "low": 2}
            missing.sort(key=lambda m: priority_order.get(m.get("priority", "medium"), 1))

            follow_up_count = 0
            for gap in missing[:MAX_FOLLOW_UP_QUERIES_PER_ROUND]:
                fq = gap.get("follow_up_query", "").strip()
                if not fq:
                    continue
                nk = _norm_key(fq)
                if nk in queries_seen:
                    continue
                queries_seen.add(nk)
                round_num += 1
                follow_up_count += 1

                if self.verbose:
                    print(f"  Follow-up [{gap.get('priority', '?')}]: {_trunc(fq, 80)}")

                try:
                    p3_result = call_phase3(
                        phase3_script=self.phase3_script,
                        index_root=self.index_root,
                        query=fq,
                        python=self.python,
                        top_k=self.top_k,
                        dense_k=self.dense_k,
                        bm25_k=self.bm25_k,
                        graph_seed_k=self.graph_seed_k,
                        skip_dense=self.skip_dense,
                        use_reranker=self.use_reranker,
                        device=self.device,
                    )
                    results = p3_result.get("results", [])
                    new_count = pool.add_from_phase3(
                        results, round_num,
                        task_name=f"follow_up_r{refl_round}",
                        fills_gap=gap.get("description", ""),
                    )
                    retrieval_log.append({
                        "task_id": f"follow_up_r{refl_round}_{follow_up_count}",
                        "task_type": "gap_fill",
                        "mode": None,
                        "query": fq,
                        "results_count": len(results),
                        "new_evidence": new_count,
                        "pool_size": pool.size,
                        "fills_gap": gap.get("description", ""),
                    })
                    if self.verbose:
                        print(f"    -> {len(results)} results, {new_count} new (pool: {pool.size})")
                except Exception as exc:
                    logger.warning("Follow-up retrieval failed: %s", exc)
                    if self.verbose:
                        print(f"    -> ERROR: {exc}")

            if follow_up_count == 0:
                if self.verbose:
                    print(f"  No new follow-up queries available — stopping.")
                break

        # ── 6. Final Sufficiency Check ────────────────────────────────
        final_sufficiency = self._evaluate_sufficiency(
            user_query, planner_json, pool
        )
        self._save_debug("final_sufficiency.json", final_sufficiency)

        # ── 7. Build Output Bundle ────────────────────────────────────
        elapsed = round(time.time() - start_time, 2)

        bundle = {
            "retrieval_plan_id": f"step2_{int(time.time())}",
            "original_query": user_query,
            "planner_summary": {
                "attack_family": planner_json.get("attack_family"),
                "normalized_goal": planner_json.get("normalized_goal"),
                "mode_routing": planner_json.get("mode_routing"),
                "relevant_states": planner_json.get("relevant_states"),
                "attacker_model": planner_json.get("attacker_model"),
            },
            "planner_gap_analysis": gap_analysis,
            "retrieval_tasks": {
                "common_core": [t.to_dict() for t in common_tasks],
                "mode_specific": [t.to_dict() for t in mode_tasks],
                "planner_original": [t.to_dict() for t in all_tasks
                                     if t.task_type == "planner_original"],
            },
            "graph_expansion_policy": graph_policy,
            "retrieval_log": retrieval_log,
            "evidence_pool": {
                "total": pool.size,
                "modality_counts": pool.modality_counts(),
                "requirement_refs": pool.all_requirement_refs(),
                "section_titles": pool.all_section_titles()[:30],
                "items": [item.to_dict() for item in pool.all_items()],
            },
            "self_reflection_history": reflection_history,
            "sufficiency_status": final_sufficiency,
            "evidence_checklist": final_sufficiency.get("checklist_results", {}),
            "missing_evidence_if_any": final_sufficiency.get("missing_evidence", []),
            "final_evidence_bundle": {
                "top_evidence": [item.to_dict() for item in pool.top(30)],
                "all_requirement_refs": pool.all_requirement_refs(),
                "all_sections_covered": pool.all_section_titles(),
                "modality_distribution": pool.modality_counts(),
                "total_evidence_items": pool.size,
                "confidence": final_sufficiency.get("confidence", 0.0),
            },
            "next_stage_instruction": self._build_next_stage_instruction(
                user_query, planner_json, pool, final_sufficiency
            ),
            "pipeline_meta": {
                "elapsed_seconds": elapsed,
                "total_retrieval_calls": round_num,
                "queries_tried": sorted(queries_seen),
                "reflection_rounds": len(reflection_history),
                "model": self.llm.cfg.model,
            },
        }

        self._save_debug("full_output.json", bundle)

        if self.verbose:
            print(f"\n{'='*70}")
            print(f"[Step 2] Complete — {pool.size} evidence items, "
                  f"{round_num} retrieval calls, {elapsed}s elapsed")
            print(f"[Step 2] Sufficiency: {final_sufficiency.get('sufficient')} "
                  f"(confidence: {final_sufficiency.get('confidence')})")
            print(f"[Step 2] Requirements found: {len(pool.all_requirement_refs())}")
            print(f"{'='*70}")

        return bundle

    # ── Gap Analysis ──────────────────────────────────────────────────

    def _analyse_gaps(
        self, user_query: str, planner: Dict[str, Any]
    ) -> Dict[str, Any]:
        """LLM-based analysis of planner output gaps."""
        modes = planner.get("mode_routing", {}).get("modes_to_run", [])
        mode_states_context = build_mode_states_text(modes, self.protocol_ctx)

        user_prompt = f"""USER QUERY:
{user_query}

PLANNER OUTPUT:
{json.dumps(planner, ensure_ascii=False, indent=2)}

MODE STATE PATHS:
{mode_states_context}

Analyse the planner output for gaps and weaknesses. Focus on:
1. Is the attack_entry_state too late? What upstream states should be inspected?
2. Are the retrieval_queries specific enough to find the right evidence?
3. Are mode-specific states and messages covered?
4. Are timers, error handling, and message definitions addressed?
5. Is the causal chain from entry to bad effect complete?
"""
        try:
            return self.llm.chat_json(
                GAP_ANALYSIS_SYSTEM, user_prompt, max_tokens=2000
            )
        except Exception as exc:
            logger.warning("Gap analysis failed: %s", exc)
            return {
                "overall_quality": "unknown",
                "gaps": [],
                "upstream_states_to_add": [],
                "downstream_states_to_add": [],
                "missing_concepts": [],
                "retrieval_query_improvements": [],
                "mode_specific_gaps": {},
            }

    # ── Retrieval Task Building ───────────────────────────────────────

    def _build_retrieval_tasks(
        self,
        user_query: str,
        planner: Dict[str, Any],
        gap_analysis: Dict[str, Any],
    ) -> Dict[str, Any]:
        """LLM builds concrete retrieval tasks from planner + gap analysis."""
        modes = planner.get("mode_routing", {}).get("modes_to_run", [])
        mode_states_context = build_mode_states_text(modes, self.protocol_ctx)

        user_prompt = f"""USER QUERY:
{user_query}

PLANNER OUTPUT:
{json.dumps(planner, ensure_ascii=False, indent=2)}

GAP ANALYSIS:
{json.dumps(gap_analysis, ensure_ascii=False, indent=2)}

MODE STATE PATHS:
{mode_states_context}

Build retrieval tasks that will:
1. Cover the common-core evidence (definitions, timers, TLS, security concepts, error handling)
2. Cover mode-specific evidence for each mode in modes_to_run
3. Fill the gaps identified in the gap analysis
4. Expand around the planner's selected states using graph connectivity

Important: each query should be a concrete, specific search string that will
work well with a hybrid BM25 + dense vector + graph RAG retrieval system
over ISO 15118-20 text.
"""
        try:
            return self.llm.chat_json(
                RETRIEVAL_TASK_BUILDER_SYSTEM, user_prompt, max_tokens=3000
            )
        except Exception as exc:
            logger.warning("Task building failed: %s", exc)
            return self._build_fallback_tasks(planner, gap_analysis)

    def _build_fallback_tasks(
        self,
        planner: Dict[str, Any],
        gap_analysis: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Deterministic fallback if LLM task building fails."""
        entry = planner.get("relevant_states", {}).get("attack_entry_state", "")
        effect = planner.get("relevant_states", {}).get("downstream_bad_effect_state", "")
        supporting = planner.get("relevant_states", {}).get("supporting_states", [])
        family = planner.get("attack_family", "")
        modes = planner.get("mode_routing", {}).get("modes_to_run", [])
        sections = planner.get("iso_sections_to_retrieve", [])

        common = []
        # Core concept queries
        if entry:
            common.append({
                "task_id": "cc_1",
                "query": f"ISO 15118-20 {entry} state requirements and transitions",
                "graph_start_nodes": [entry],
                "expansion_targets": ["transitions", "requirements", "messages", "timers"],
                "evidence_required": [f"{entry} state definition and transitions"],
                "priority": "high",
                "rationale": "Planner entry state context",
            })
        if effect and effect != entry:
            common.append({
                "task_id": "cc_2",
                "query": f"ISO 15118-20 {effect} state requirements error handling",
                "graph_start_nodes": [effect],
                "expansion_targets": ["transitions", "requirements", "error_handling"],
                "evidence_required": [f"{effect} state behavior and error handling"],
                "priority": "high",
                "rationale": "Downstream bad effect state",
            })
        if family:
            common.append({
                "task_id": "cc_3",
                "query": f"ISO 15118-20 {family.replace('_', ' ')} security requirements",
                "graph_start_nodes": [entry] if entry else [],
                "expansion_targets": ["requirements", "error_handling"],
                "evidence_required": [f"Security rules related to {family}"],
                "priority": "high",
                "rationale": "Attack family context",
            })
        for i, section in enumerate(sections[:3]):
            common.append({
                "task_id": f"cc_sec_{i+1}",
                "query": f"ISO 15118-20 section {section} requirements",
                "graph_start_nodes": [],
                "expansion_targets": ["requirements"],
                "evidence_required": [f"Section {section} content"],
                "priority": "medium",
                "rationale": f"Planner-selected section {section}",
            })

        mode_tasks = []
        for mode in modes:
            if mode in self.mode_state_paths:
                path = self.mode_state_paths[mode]
                # Find states around the entry/effect
                relevant = []
                if entry in path:
                    idx = path.index(entry)
                    relevant = path[max(0, idx-2):idx+3]
                elif effect in path:
                    idx = path.index(effect)
                    relevant = path[max(0, idx-2):idx+3]
                else:
                    relevant = path[-5:]  # fallback: last states

                mode_tasks.append({
                    "task_id": f"ms_{mode}_1",
                    "mode": mode,
                    "query": f"ISO 15118-20 {mode} {' '.join(relevant)} message sequence",
                    "graph_start_nodes": relevant,
                    "expansion_targets": ["transitions", "messages", "timers", "requirements"],
                    "evidence_required": [f"{mode} state path around {entry or effect}"],
                    "priority": "high",
                    "rationale": f"Mode-specific state path for {mode}",
                })

        return {
            "common_core_tasks": common,
            "mode_specific_tasks": mode_tasks,
            "graph_expansion_policy": {
                "max_hops": 2,
                "expand_upstream": True,
                "expand_downstream": True,
                "include_requirement_ids": True,
                "include_message_definitions": True,
                "include_timer_definitions": True,
                "include_field_definitions": True,
                "include_error_handling": True,
                "include_tables_figures": True,
            },
        }

    def _parse_tasks(
        self, raw_tasks: List[dict], task_type: str
    ) -> List[RetrievalTask]:
        """Convert raw LLM task dicts to RetrievalTask objects."""
        tasks: List[RetrievalTask] = []
        for t in raw_tasks:
            try:
                tasks.append(RetrievalTask(
                    task_id=t.get("task_id", f"{task_type}_{len(tasks)+1}"),
                    task_type=task_type,
                    mode=t.get("mode"),
                    query=t.get("query", ""),
                    graph_start_nodes=t.get("graph_start_nodes", []),
                    expansion_targets=t.get("expansion_targets", []),
                    evidence_required=t.get("evidence_required", []),
                    priority=t.get("priority", "medium"),
                    rationale=t.get("rationale", ""),
                ))
            except Exception as exc:
                logger.warning("Failed to parse task: %s — %s", t, exc)
        return tasks

    # ── Sufficiency Evaluation ────────────────────────────────────────

    def _evaluate_sufficiency(
        self,
        user_query: str,
        planner: Dict[str, Any],
        pool: EvidencePool,
    ) -> Dict[str, Any]:
        """LLM evaluates whether evidence is sufficient for attack generation."""
        user_prompt = f"""USER QUERY:
{user_query}

PLANNER OUTPUT (summary):
  attack_family: {planner.get('attack_family')}
  normalized_goal: {planner.get('normalized_goal')}
  entry_state: {planner.get('relevant_states', {}).get('attack_entry_state')}
  effect_state: {planner.get('relevant_states', {}).get('downstream_bad_effect_state')}
  modes: {planner.get('mode_routing', {}).get('modes_to_run', [])}
  evidence_needed: {json.dumps(planner.get('evidence_needed', []))}

EVIDENCE CHECKLIST (what must be present):
  - State path from entry to bad effect
  - Exact message definitions for relevant states
  - Timer/timeout rules for relevant states
  - Error-handling rules
  - Downstream service/physical-effect evidence
  - Mode-specific evidence (if multiple modes)
  - Evidence that attacker action stays within Dolev-Yao assumptions
  - Requirement IDs (V2G20-xxx) for key claims

EVIDENCE POOL ({pool.size} items, modalities: {pool.modality_counts()}):
{pool.evidence_context_for_llm(max_items=25, max_chars=400)}

REQUIREMENT REFS FOUND: {', '.join(pool.all_requirement_refs()[:20])}
SECTIONS COVERED: {', '.join(pool.all_section_titles()[:15])}
"""
        try:
            result = self.llm.chat_json(
                EVIDENCE_SUFFICIENCY_SYSTEM, user_prompt, max_tokens=2000
            )
        except Exception as exc:
            logger.warning("Sufficiency evaluation failed: %s", exc)
            result = {
                "sufficient": pool.size >= 10,
                "confidence": min(pool.size / 20, 1.0),
                "checklist_results": {},
                "missing_evidence": [],
                "reason": f"LLM evaluation failed ({exc}); using heuristic",
            }
        result.setdefault("sufficient", False)
        result.setdefault("confidence", 0.0)
        return result

    # ── Next-Stage Instruction ────────────────────────────────────────

    def _build_next_stage_instruction(
        self,
        user_query: str,
        planner: Dict[str, Any],
        pool: EvidencePool,
        sufficiency: Dict[str, Any],
    ) -> str:
        """Build instruction text for the downstream attack generator."""
        family = planner.get("attack_family", "unknown")
        goal = planner.get("normalized_goal", "")
        modes = planner.get("mode_routing", {}).get("modes_to_run", [])
        entry = planner.get("relevant_states", {}).get("attack_entry_state", "")
        effect = planner.get("relevant_states", {}).get("downstream_bad_effect_state", "")
        confidence = sufficiency.get("confidence", 0.0)
        n_reqs = len(pool.all_requirement_refs())

        parts = [
            f"Generate a grounded attack hypothesis for attack family '{family}'.",
            f"Goal: {goal}",
            f"Modes: {', '.join(modes)}.",
            f"Entry state: {entry}. Bad-effect state: {effect}.",
            f"Evidence pool contains {pool.size} items with {n_reqs} requirement references.",
            f"Evidence confidence: {confidence:.2f}.",
        ]

        missing = sufficiency.get("missing_evidence", [])
        if missing:
            missing_desc = "; ".join(m.get("description", "") for m in missing[:3])
            parts.append(f"Note: some evidence may still be missing: {missing_desc}")

        parts.append(
            "Use ONLY the provided evidence to build the attack hypothesis. "
            "Cite requirement IDs (V2G20-xxx) and evidence IDs for every claim. "
            "Do NOT assume broken cryptography or capabilities outside the Dolev-Yao model."
        )

        return " ".join(parts)

    # ── Debug ─────────────────────────────────────────────────────────

    def _save_debug(self, filename: str, data: Any) -> None:
        if self.debug_dir:
            _write_json(self.debug_dir / filename, data)
