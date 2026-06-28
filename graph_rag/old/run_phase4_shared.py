"""Phase 4 v2 — Query-Time Reasoning, Adaptive Evidence Expansion,
Self-Reflection, and Answer Generation.

Pipeline:
  User Query
    → Query Understanding  (LLM classifies intent, expected evidence types)
    → Initial Phase-3 Retrieval
    → Evidence Coverage Evaluation  (LLM judges sufficiency)
    → Self-Reflection Loop  (LLM identifies gaps → directed follow-up queries)
    → Answer Synthesis  (LLM generates grounded answer from evidence pool)
    → Answer Beautification  (structured markdown with evidence cards)
    → Debug Logging  (per-round JSON artefacts for thesis/debug)

Key improvements over v1:
  - LLM-based query planning with expected-evidence specification
  - Structured coverage evaluation (entity / scenario / artifact / requirement)
  - Directed expansion driven by gap analysis, not blind top-k
  - Query decomposition for broad questions
  - Adaptive reflection-round limits per query type
  - Beautiful markdown output with evidence cards and provenance
  - Full debug trace saved to disk
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

import requests

# ──────────────────────────────────────────────────────────────────────
# Constants
# ──────────────────────────────────────────────────────────────────────

WHITESPACE_RE = re.compile(r"\s+")
TABLE_REF_RE  = re.compile(r"\bTable\s+([A-Z]?\d+(?:\.\d+)*)\b", re.I)
FIGURE_REF_RE = re.compile(r"\b(?:Figure|Fig\.?|Image)\s+([A-Z]?\d+(?:\.\d+)*)\b", re.I)
CLAUSE_REF_RE = re.compile(r"\b(?:clause|subclause|section)\s+([A-Z]?\d+(?:\.\d+)*)\b", re.I)
REQ_REF_RE    = re.compile(r"\bV2G20-(\d{3,5})\b")
MESSAGE_RE    = re.compile(r"\b([A-Za-z][A-Za-z0-9_]*(?:Req|Res))\b")

MAX_EVIDENCE_SNIPPET = 600   # chars shown per evidence item to LLM
MAX_EVIDENCE_FULL    = 8000  # chars stored in final pool

# Query-type → default max reflection rounds
REFLECTION_LIMITS = {
    "direct":     1,
    "definition": 1,
    "sequence":   2,
    "broad":      2,
    "security":   3,
}


# ──────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────

def norm(text: Any) -> str:
    return WHITESPACE_RE.sub(" ", str(text or "")).strip()


def trunc(text: Any, n: int) -> str:
    t = norm(text)
    return t if len(t) <= n else t[:n].rstrip() + " …[truncated]"


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def write_md(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def norm_key(q: str) -> str:
    return re.sub(r"\s+", " ", q.strip().lower())


# ──────────────────────────────────────────────────────────────────────
# LLM Client (OpenAI-compatible — works with vLLM, Ollama, etc.)
# ──────────────────────────────────────────────────────────────────────

@dataclass
class LLMConfig:
    api_base: str
    api_key: str = "EMPTY"
    model: Optional[str] = None
    timeout: int = 180
    max_retries: int = 3
    temperature: float = 0.0


class LLMClient:
    """Thin wrapper around an OpenAI-compatible chat endpoint."""

    def __init__(self, cfg: LLMConfig) -> None:
        self.cfg = cfg
        self.session = requests.Session()
        self.model = cfg.model or self._discover()

    # -- internals --

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.cfg.api_key}",
                "Content-Type": "application/json"}

    def _discover(self) -> str:
        url = f"{self.cfg.api_base.rstrip('/')}/models"
        for attempt in range(1, self.cfg.max_retries + 1):
            try:
                r = self.session.get(url, headers=self._headers(), timeout=self.cfg.timeout)
                r.raise_for_status()
                data = r.json().get("data", [])
                if data:
                    return str(data[0]["id"])
            except Exception:
                if attempt == self.cfg.max_retries:
                    raise
                time.sleep(1.1 * attempt)
        raise RuntimeError("Could not auto-discover model from /models")

    # -- public API --

    def chat_json(self, system: str, user: str, *, max_tokens: int = 2000) -> dict:
        """Send a chat request expecting JSON output. Returns parsed dict."""
        url = f"{self.cfg.api_base.rstrip('/')}/chat/completions"
        body = {
            "model": self.model,
            "temperature": self.cfg.temperature,
            "response_format": {"type": "json_object"},
            "max_tokens": max_tokens,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user",   "content": user},
            ],
        }
        last_err: Optional[Exception] = None
        for attempt in range(1, self.cfg.max_retries + 1):
            try:
                resp = self.session.post(url, headers=self._headers(),
                                         json=body, timeout=self.cfg.timeout)
                resp.raise_for_status()
                raw = resp.json()["choices"][0]["message"]["content"]
                if isinstance(raw, dict):
                    return raw
                try:
                    return json.loads(raw)
                except json.JSONDecodeError:
                    # try to extract the first {...} block
                    s, e = raw.find("{"), raw.rfind("}")
                    if 0 <= s < e:
                        return json.loads(raw[s:e + 1])
                    raise
            except Exception as exc:
                last_err = exc
                if attempt == self.cfg.max_retries:
                    break
                time.sleep(1.1 * attempt)
        raise RuntimeError(f"LLM call failed after {self.cfg.max_retries} attempts: {last_err}")

    def chat_text(self, system: str, user: str, *, max_tokens: int = 3000) -> str:
        """Send a chat request expecting free-form text. Returns raw string."""
        url = f"{self.cfg.api_base.rstrip('/')}/chat/completions"
        body = {
            "model": self.model,
            "temperature": self.cfg.temperature,
            "max_tokens": max_tokens,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user",   "content": user},
            ],
        }
        last_err: Optional[Exception] = None
        for attempt in range(1, self.cfg.max_retries + 1):
            try:
                resp = self.session.post(url, headers=self._headers(),
                                         json=body, timeout=self.cfg.timeout)
                resp.raise_for_status()
                return resp.json()["choices"][0]["message"]["content"]
            except Exception as exc:
                last_err = exc
                if attempt == self.cfg.max_retries:
                    break
                time.sleep(1.1 * attempt)
        raise RuntimeError(f"LLM text call failed: {last_err}")


# ──────────────────────────────────────────────────────────────────────
# Phase 3 Invocation (subprocess, keeps deps isolated)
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
    """Run Phase 3 search as a subprocess and return parsed JSON.

    Note: Phase 3's 'search' command does NOT accept --embedding-model;
    it reads the model from the saved index manifest automatically.
    """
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

    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(
            f"Phase 3 search failed (exit {proc.returncode}).\n"
            f"CMD: {' '.join(cmd)}\nSTDERR:\n{proc.stderr[:2000]}"
        )
    # Phase 3 prints [Phase 3] status lines to stdout before the JSON.
    # Find the JSON object which starts with '{' and is the last large block.
    stdout = proc.stdout
    # Use rfind to get the outermost JSON object (avoids false hits from status lines)
    json_start = stdout.rfind('\n{"')
    if json_start < 0:
        json_start = stdout.find("{")
    else:
        json_start += 1  # skip the newline
    if json_start < 0:
        raise RuntimeError(f"Phase 3 produced no JSON.\nSTDOUT:\n{stdout[:2000]}")
    return json.loads(stdout[json_start:])


# ──────────────────────────────────────────────────────────────────────
# Evidence Pool
# ──────────────────────────────────────────────────────────────────────

@dataclass
class EvidenceItem:
    evidence_id: str
    rank: int
    score: float
    evidence_type: str   # text, table, figure, …
    modality: str
    section_title: str
    classification: str
    snippet: str
    page_indices: List[int]
    requirement_refs: List[str]
    score_breakdown: Dict[str, Any]
    retrieved_round: int
    fills_gap: Optional[str] = None

    def to_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items()}


class EvidencePool:
    """De-duplicated pool of all evidence gathered across rounds."""

    def __init__(self) -> None:
        self._items: Dict[str, EvidenceItem] = {}

    def add(self, item: EvidenceItem) -> bool:
        """Add item; returns True if it was new."""
        if item.evidence_id in self._items:
            old = self._items[item.evidence_id]
            if item.score > old.score:
                self._items[item.evidence_id] = item
            return False
        self._items[item.evidence_id] = item
        return True

    def add_from_phase3(self, results: List[dict], round_num: int,
                        fills_gap: Optional[str] = None) -> int:
        """Ingest Phase 3 results list; returns count of new items."""
        new = 0
        for r in results:
            item = EvidenceItem(
                evidence_id=norm(r.get("evidence_id")),
                rank=r.get("rank", 0),
                score=r.get("score", 0.0),
                evidence_type=norm(r.get("evidence_type")),
                modality=norm(r.get("modality")),
                section_title=norm(r.get("section_title")),
                classification=norm(r.get("classification")),
                snippet=norm(r.get("snippet")),
                page_indices=r.get("page_indices", []),
                requirement_refs=r.get("requirement_refs", []),
                score_breakdown=r.get("score_breakdown", {}),
                retrieved_round=round_num,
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

    def by_modality(self) -> Dict[str, List[EvidenceItem]]:
        groups: Dict[str, List[EvidenceItem]] = {}
        for item in self.all_items():
            groups.setdefault(item.modality, []).append(item)
        return groups

    def modality_counts(self) -> Dict[str, int]:
        return {k: len(v) for k, v in self.by_modality().items()}

    def all_requirement_refs(self) -> List[str]:
        refs: List[str] = []
        seen: Set[str] = set()
        for item in self.all_items():
            for r in item.requirement_refs:
                if r not in seen:
                    seen.add(r)
                    refs.append(r)
        return refs

    def evidence_context_for_llm(self, max_items: int = 20,
                                  max_chars: int = MAX_EVIDENCE_SNIPPET) -> str:
        """Build a compact textual summary of evidence for LLM consumption."""
        parts: List[str] = []
        for idx, item in enumerate(self.top(max_items), 1):
            lines = [
                f"[Evidence {idx}]",
                f"  id: {item.evidence_id}",
                f"  type: {item.evidence_type} | modality: {item.modality}",
                f"  section: {item.section_title}",
                f"  classification: {item.classification}",
            ]
            if item.requirement_refs:
                lines.append(f"  requirements: {', '.join(item.requirement_refs[:5])}")
            if item.page_indices:
                lines.append(f"  pages: {item.page_indices}")
            lines.append(f"  snippet: {trunc(item.snippet, max_chars)}")
            parts.append("\n".join(lines))
        return "\n\n".join(parts)


# ──────────────────────────────────────────────────────────────────────
# Phase 4 State
# ──────────────────────────────────────────────────────────────────────

@dataclass
class Phase4State:
    """Mutable state carried through the retrieval-reflection loop."""
    query: str
    query_plan: Optional[dict] = None
    evidence_pool: EvidencePool = field(default_factory=EvidencePool)
    rounds: List[dict] = field(default_factory=list)
    coverage_history: List[dict] = field(default_factory=list)
    reflections: List[dict] = field(default_factory=list)
    final_answer: Optional[str] = None
    final_bundle: Optional[dict] = None
    queries_seen: Set[str] = field(default_factory=set)


# ──────────────────────────────────────────────────────────────────────
# Prompts
# ──────────────────────────────────────────────────────────────────────

QUERY_PLANNER_SYSTEM = """You are a query planner for an ISO 15118-20 protocol knowledge graph.
Given a user query, classify it and plan the retrieval strategy.

Return strict JSON:
{
  "query_type": "direct | definition | sequence | broad | security",
  "complexity": "simple | moderate | complex",
  "expected_evidence_types": ["text", "table", "table_row", "figure", "requirement", "timer", "field", "state", "message_pair"],
  "scenario": "AC | DC | WPT | ACDP | common | null",
  "key_entities": ["..."],
  "sub_queries": ["..."],
  "graph_expansion_preference": "low | medium | high",
  "max_reflection_rounds": 1
}

Rules:
- direct: simple fact lookup (timeouts, single field definition)
- definition: "what is X" style
- sequence: message flow, ordering, what happens after X
- broad: multi-aspect procedural question
- security: attack-related, error handling, security rules
- sub_queries: only for broad/security queries that benefit from decomposition
- max_reflection_rounds: 1 for direct/definition, 2 for sequence/broad, 3 for security
"""

COVERAGE_EVALUATOR_SYSTEM = """You evaluate whether the retrieved evidence is sufficient to answer the query.

You are given:
1. The original user query
2. The query plan (expected evidence types, key entities, scenario)
3. The current evidence pool (snippets with metadata)

Evaluate coverage and return strict JSON:
{
  "sufficient": true/false,
  "confidence": 0.0-1.0,
  "main_entities_covered": true/false,
  "scenario_covered": true/false,
  "artifact_coverage": {
    "text": true/false,
    "table": true/false,
    "figure": true/false,
    "requirement": true/false
  },
  "missing_entities": ["..."],
  "missing_artifact_types": ["..."],
  "missing_information": ["short description of what's missing"],
  "contradictions": ["if any"],
  "reason": "brief explanation"
}

Rules:
- Be conservative: mark sufficient=true only when the evidence clearly answers the query
- If the query asks about a specific table/figure and we don't have it, sufficient=false
- confidence should reflect how well the evidence answers the query, 0.0 to 1.0
"""

REFLECTION_SYSTEM = """You are a retrieval strategist for an ISO 15118-20 protocol knowledge graph.

You are given:
1. The original user query
2. The query plan
3. The coverage evaluation (what's missing)
4. The current evidence pool

Your job: decide whether to continue retrieval and generate targeted follow-up queries.

Return strict JSON:
{
  "continue": true/false,
  "reason": "...",
  "gaps": [
    {
      "description": "what information is missing",
      "target_type": "table | figure | requirement | text | timer | field | state | message_pair",
      "follow_up_query": "targeted search query to fill this gap",
      "priority": "high | medium | low"
    }
  ]
}

Rules:
- Only continue if there are concrete, addressable gaps
- Follow-up queries should be specific and different from previous queries
- Do not generate more than 3 follow-up queries per reflection round
- If evidence is sufficient or no useful expansion is possible, set continue=false
- Prioritize gaps by importance to answering the query
"""

ANSWER_SYNTHESIZER_SYSTEM = """You are an expert on the ISO 15118-20 electric vehicle charging protocol.
Generate a grounded, accurate answer using ONLY the provided evidence.

Rules:
- Use only information present in the evidence
- Cite evidence IDs when making claims
- If information is incomplete, explicitly state what is uncertain or missing
- Structure the answer clearly with headings if the answer is complex
- Include relevant requirement IDs (V2G20-xxxx) when available
- For timeout/timer questions, present values in a table
- For sequence questions, present as numbered steps
- For field/definition questions, present in a definition format
- Do not hallucinate protocol facts

Return strict JSON:
{
  "answer": "full markdown answer text",
  "confidence": 0.0-1.0,
  "key_evidence_ids": ["evidence IDs that were most important"],
  "uncertainty_notes": ["things that remain uncertain"]
}
"""

BEAUTIFIER_SYSTEM = """You are formatting a technical answer about ISO 15118-20 into a clean, readable markdown document.

Given the draft answer, evidence metadata, and coverage report, produce a polished final output.

The output should include:
1. A clear, direct answer section
2. Supporting details (tables, steps, definitions as appropriate)
3. An evidence summary table
4. Uncertainty/notes section if needed

Return strict JSON:
{
  "formatted_answer": "full markdown string"
}

Formatting rules:
- Answer first, details second
- Use markdown tables for tabular data (timeouts, fields, etc.)
- Use numbered lists for sequences
- Evidence summary as a markdown table: | Evidence ID | Type | Section | Why Selected |
- Keep it professional and readable
- Include requirement references inline where relevant
"""


# ──────────────────────────────────────────────────────────────────────
# Pipeline Components
# ──────────────────────────────────────────────────────────────────────

def plan_query(llm: LLMClient, query: str) -> dict:
    """Step 1: LLM-based query understanding and retrieval planning."""
    user = f"USER QUERY:\n{query}"
    try:
        plan = llm.chat_json(QUERY_PLANNER_SYSTEM, user, max_tokens=800)
    except Exception:
        # fallback to a safe default
        plan = {
            "query_type": "broad",
            "complexity": "moderate",
            "expected_evidence_types": ["text", "table", "requirement"],
            "scenario": None,
            "key_entities": [],
            "sub_queries": [],
            "graph_expansion_preference": "medium",
            "max_reflection_rounds": 2,
        }
    # enforce sane bounds
    plan.setdefault("query_type", "broad")
    plan.setdefault("max_reflection_rounds", REFLECTION_LIMITS.get(plan["query_type"], 2))
    plan["max_reflection_rounds"] = min(int(plan["max_reflection_rounds"]), 3)
    return plan


def evaluate_coverage(llm: LLMClient, query: str, plan: dict,
                      pool: EvidencePool) -> dict:
    """Step 3/6: evaluate whether evidence is sufficient."""
    user = "\n\n".join([
        f"QUERY:\n{query}",
        f"QUERY PLAN:\n{json.dumps(plan, ensure_ascii=False, indent=2)}",
        f"EVIDENCE POOL ({pool.size} items, modalities: {pool.modality_counts()}):\n"
        + pool.evidence_context_for_llm(max_items=20),
    ])
    try:
        cov = llm.chat_json(COVERAGE_EVALUATOR_SYSTEM, user, max_tokens=1000)
    except Exception:
        cov = {"sufficient": pool.size >= 5, "confidence": 0.5,
               "reason": "LLM coverage evaluation failed; using heuristic"}
    cov.setdefault("sufficient", False)
    cov.setdefault("confidence", 0.0)
    return cov


def reflect(llm: LLMClient, query: str, plan: dict, coverage: dict,
            pool: EvidencePool, queries_seen: Set[str]) -> dict:
    """Step 4: identify gaps and generate follow-up queries."""
    user = "\n\n".join([
        f"QUERY:\n{query}",
        f"QUERY PLAN:\n{json.dumps(plan, ensure_ascii=False, indent=2)}",
        f"COVERAGE EVALUATION:\n{json.dumps(coverage, ensure_ascii=False, indent=2)}",
        f"PREVIOUS QUERIES TRIED:\n{json.dumps(sorted(queries_seen), ensure_ascii=False)}",
        f"EVIDENCE POOL ({pool.size} items):\n"
        + pool.evidence_context_for_llm(max_items=15, max_chars=400),
    ])
    try:
        ref = llm.chat_json(REFLECTION_SYSTEM, user, max_tokens=1200)
    except Exception:
        ref = {"continue": False, "reason": "LLM reflection failed", "gaps": []}
    ref.setdefault("continue", False)
    ref.setdefault("gaps", [])
    return ref


def synthesize_answer(llm: LLMClient, query: str, plan: dict,
                      pool: EvidencePool, coverage: dict) -> dict:
    """Step 7: generate a grounded answer from the evidence pool."""
    user = "\n\n".join([
        f"QUERY:\n{query}",
        f"QUERY TYPE: {plan.get('query_type', 'broad')}",
        f"COVERAGE CONFIDENCE: {coverage.get('confidence', 0)}",
        f"REQUIREMENT REFS IN POOL: {', '.join(pool.all_requirement_refs()[:20])}",
        f"EVIDENCE POOL ({pool.size} items):\n"
        + pool.evidence_context_for_llm(max_items=25, max_chars=MAX_EVIDENCE_SNIPPET),
    ])
    result = llm.chat_json(ANSWER_SYNTHESIZER_SYSTEM, user, max_tokens=2500)
    result.setdefault("answer", "Could not generate answer from available evidence.")
    return result


def beautify_answer(llm: LLMClient, query: str, draft: dict,
                    pool: EvidencePool, coverage: dict) -> str:
    """Step 8: format the answer into clean markdown."""
    evidence_summary = []
    for item in pool.top(15):
        evidence_summary.append({
            "evidence_id": item.evidence_id,
            "type": f"{item.evidence_type}/{item.modality}",
            "section": item.section_title,
            "classification": item.classification,
            "pages": item.page_indices,
            "score": round(item.score, 4),
        })

    user = "\n\n".join([
        f"QUERY:\n{query}",
        f"DRAFT ANSWER:\n{draft.get('answer', '')}",
        f"CONFIDENCE: {draft.get('confidence', 0)}",
        f"KEY EVIDENCE IDS: {json.dumps(draft.get('key_evidence_ids', []))}",
        f"UNCERTAINTY NOTES: {json.dumps(draft.get('uncertainty_notes', []))}",
        f"EVIDENCE METADATA:\n{json.dumps(evidence_summary, ensure_ascii=False, indent=2)}",
        f"COVERAGE REPORT:\n{json.dumps(coverage, ensure_ascii=False, indent=2)}",
    ])
    try:
        result = llm.chat_json(BEAUTIFIER_SYSTEM, user, max_tokens=3000)
        return result.get("formatted_answer", draft.get("answer", ""))
    except Exception:
        # fallback: return the raw draft
        return draft.get("answer", "No answer generated.")


# ──────────────────────────────────────────────────────────────────────
# Reference Extraction (deterministic, same as v1)
# ──────────────────────────────────────────────────────────────────────

def extract_references(text: str) -> List[dict]:
    """Extract Table/Figure/Clause/Requirement/Message references from text."""
    refs: List[dict] = []
    for m in TABLE_REF_RE.finditer(text):
        refs.append({"type": "table", "target": f"Table {m.group(1)}"})
    for m in FIGURE_REF_RE.finditer(text):
        refs.append({"type": "figure", "target": f"Figure {m.group(1)}"})
    for m in CLAUSE_REF_RE.finditer(text):
        refs.append({"type": "clause", "target": m.group(1)})
    for m in REQ_REF_RE.finditer(text):
        refs.append({"type": "requirement", "target": f"V2G20-{m.group(1)}"})
    for m in MESSAGE_RE.finditer(text):
        if len(m.group(1)) > 5:
            refs.append({"type": "message", "target": m.group(1)})
    # deduplicate
    seen: Set[str] = set()
    out: List[dict] = []
    for r in refs:
        key = f"{r['type']}:{r['target']}".lower()
        if key not in seen:
            seen.add(key)
            out.append(r)
    return out


# ──────────────────────────────────────────────────────────────────────
# Main Pipeline
# ──────────────────────────────────────────────────────────────────────

def run_phase4(args: argparse.Namespace) -> dict:
    """Execute the full Phase 4 pipeline."""
    verbose = args.verbose
    start_time = time.time()

    # -- Init LLM --
    api_key = args.api_key or os.environ.get("OPENAI_API_KEY", "EMPTY")
    llm = LLMClient(LLMConfig(
        api_base=args.api_base,
        api_key=api_key,
        model=args.model,
        timeout=args.timeout,
        max_retries=args.max_retries,
        temperature=args.temperature,
    ))
    if verbose:
        print(f"[Phase 4] LLM model: {llm.model}")

    phase3_script = Path(args.phase3_script).resolve()
    index_root = Path(args.index_root).resolve()
    query = args.query

    state = Phase4State(query=query)

    # ── Step 1: Query Planning ──────────────────────────────────────
    if verbose:
        print(f"\n[Phase 4] Step 1: Planning query: {query}")
    plan = plan_query(llm, query)
    state.query_plan = plan
    query_type = plan.get("query_type", "broad")
    max_rounds = min(plan.get("max_reflection_rounds", 2), args.hard_max_rounds)
    if verbose:
        print(f"  type={query_type}  complexity={plan.get('complexity')}"
              f"  scenario={plan.get('scenario')}  max_rounds={max_rounds}")
        print(f"  expected_evidence: {plan.get('expected_evidence_types')}")
        print(f"  key_entities: {plan.get('key_entities')}")
        if plan.get("sub_queries"):
            print(f"  sub_queries: {plan.get('sub_queries')}")

    # ── Step 2: Initial Retrieval ───────────────────────────────────
    current_query = query
    for round_idx in range(1, max_rounds + 2):  # +1 for initial + max reflection rounds
        round_start = time.time()
        nk = norm_key(current_query)
        if nk in state.queries_seen:
            if verbose:
                print(f"\n[Phase 4] Round {round_idx}: CYCLE detected, stopping.")
            break
        state.queries_seen.add(nk)

        if verbose:
            print(f"\n[Phase 4] Round {round_idx}: Retrieving for: {current_query}")

        # Call Phase 3
        try:
            p3_result = call_phase3(
                phase3_script=phase3_script,
                index_root=index_root,
                query=current_query,
                python=args.python_executable,
                top_k=args.top_k,
                dense_k=args.dense_k,
                bm25_k=args.bm25_k,
                skip_dense=args.skip_dense,
                use_reranker=args.use_reranker,
                device=args.device,
            )
        except Exception as exc:
            if verbose:
                print(f"  Phase 3 error: {exc}")
            state.rounds.append({
                "round": round_idx,
                "query": current_query,
                "error": str(exc),
                "new_evidence": 0,
            })
            break

        results = p3_result.get("results", [])
        new_count = state.evidence_pool.add_from_phase3(
            results, round_idx,
            fills_gap=None if round_idx == 1 else current_query,
        )

        if verbose:
            print(f"  Phase 3 returned {len(results)} results, {new_count} new "
                  f"(pool size: {state.evidence_pool.size})")

        # ── Step 3: Coverage Evaluation ─────────────────────────────
        coverage = evaluate_coverage(llm, query, plan, state.evidence_pool)
        state.coverage_history.append(coverage)

        if verbose:
            print(f"  Coverage: sufficient={coverage.get('sufficient')}"
                  f"  confidence={coverage.get('confidence')}")
            if coverage.get("missing_information"):
                print(f"  Missing: {coverage.get('missing_information')}")

        round_record = {
            "round": round_idx,
            "query": current_query,
            "results_count": len(results),
            "new_evidence": new_count,
            "coverage": coverage,
            "elapsed": round(time.time() - round_start, 2),
        }

        # Check if we're done
        if coverage.get("sufficient") or round_idx > max_rounds:
            if verbose and coverage.get("sufficient"):
                print(f"  Evidence sufficient — stopping retrieval loop.")
            elif verbose:
                print(f"  Max rounds ({max_rounds}) reached — stopping.")
            round_record["action"] = "stop"
            state.rounds.append(round_record)
            break

        # ── Step 4: Self-Reflection ─────────────────────────────────
        reflection = reflect(llm, query, plan, coverage,
                           state.evidence_pool, state.queries_seen)
        state.reflections.append(reflection)

        if verbose:
            print(f"  Reflection: continue={reflection.get('continue')}"
                  f"  gaps={len(reflection.get('gaps', []))}")

        if not reflection.get("continue") or not reflection.get("gaps"):
            round_record["action"] = "reflection_stop"
            round_record["reflection"] = reflection
            state.rounds.append(round_record)
            if verbose:
                print(f"  Reflection says stop: {reflection.get('reason')}")
            break

        # ── Step 5: Directed Expansion ──────────────────────────────
        # Pick the highest-priority gap's follow-up query
        gaps = reflection.get("gaps", [])
        gaps.sort(key=lambda g: {"high": 0, "medium": 1, "low": 2}.get(
            g.get("priority", "medium"), 1))

        next_query = None
        for gap in gaps:
            fq = norm(gap.get("follow_up_query", ""))
            if fq and norm_key(fq) not in state.queries_seen:
                next_query = fq
                break

        if not next_query:
            # Try sub-queries from the plan that haven't been tried
            for sq in plan.get("sub_queries", []):
                if norm_key(sq) not in state.queries_seen:
                    next_query = sq
                    break

        if not next_query:
            round_record["action"] = "no_new_query"
            round_record["reflection"] = reflection
            state.rounds.append(round_record)
            if verbose:
                print(f"  No new query to try — stopping.")
            break

        round_record["action"] = "continue"
        round_record["reflection"] = reflection
        round_record["next_query"] = next_query
        state.rounds.append(round_record)

        current_query = next_query
        if verbose:
            print(f"  → Next query: {next_query}")

    # ── Step 6: Final Coverage ──────────────────────────────────────
    final_coverage = state.coverage_history[-1] if state.coverage_history else {
        "sufficient": False, "confidence": 0.0}
    if verbose:
        print(f"\n[Phase 4] Final evidence pool: {state.evidence_pool.size} items")
        print(f"  Modalities: {state.evidence_pool.modality_counts()}")
        print(f"  Requirements: {state.evidence_pool.all_requirement_refs()[:10]}")

    # ── Step 7: Answer Synthesis ────────────────────────────────────
    answer_result = None
    beautified = None
    if args.generate_answer:
        if verbose:
            print(f"\n[Phase 4] Step 7: Synthesizing answer...")
        answer_result = synthesize_answer(llm, query, plan,
                                          state.evidence_pool, final_coverage)
        if verbose:
            print(f"  Answer confidence: {answer_result.get('confidence')}")
            print(f"  Key evidence: {answer_result.get('key_evidence_ids', [])[:5]}")

        # ── Step 8: Beautify ────────────────────────────────────────
        if verbose:
            print(f"[Phase 4] Step 8: Beautifying answer...")
        beautified = beautify_answer(llm, query, answer_result,
                                     state.evidence_pool, final_coverage)

    # ── Build Output ────────────────────────────────────────────────
    elapsed = round(time.time() - start_time, 2)

    output = {
        "original_query": query,
        "query_plan": plan,
        "retrieval_rounds": state.rounds,
        "evidence_pool": {
            "total": state.evidence_pool.size,
            "modality_counts": state.evidence_pool.modality_counts(),
            "requirement_refs": state.evidence_pool.all_requirement_refs(),
            "items": [item.to_dict() for item in state.evidence_pool.top(30)],
        },
        "coverage_history": state.coverage_history,
        "reflections": state.reflections,
        "final_coverage": final_coverage,
        "answer": answer_result,
        "formatted_answer": beautified,
        "pipeline_meta": {
            "model": llm.model,
            "total_rounds": len(state.rounds),
            "queries_tried": sorted(state.queries_seen),
            "elapsed_seconds": elapsed,
            "hard_max_rounds": args.hard_max_rounds,
            "generate_answer": args.generate_answer,
        },
    }

    state.final_bundle = output
    return output


# ──────────────────────────────────────────────────────────────────────
# Debug Output
# ──────────────────────────────────────────────────────────────────────

def save_debug(output: dict, debug_dir: Path) -> None:
    """Save per-component debug files."""
    debug_dir.mkdir(parents=True, exist_ok=True)

    write_json(debug_dir / "query_plan.json", output.get("query_plan", {}))

    for i, rnd in enumerate(output.get("retrieval_rounds", []), 1):
        write_json(debug_dir / f"round_{i}.json", rnd)

    for i, cov in enumerate(output.get("coverage_history", []), 1):
        write_json(debug_dir / f"coverage_{i}.json", cov)

    for i, ref in enumerate(output.get("reflections", []), 1):
        write_json(debug_dir / f"reflection_{i}.json", ref)

    write_json(debug_dir / "evidence_pool.json", output.get("evidence_pool", {}))
    write_json(debug_dir / "final_coverage.json", output.get("final_coverage", {}))

    if output.get("answer"):
        write_json(debug_dir / "answer_raw.json", output["answer"])

    if output.get("formatted_answer"):
        write_md(debug_dir / "final_answer.md", output["formatted_answer"])

    write_json(debug_dir / "full_output.json", output)
    print(f"[Phase 4] Debug files saved to: {debug_dir}")


# ──────────────────────────────────────────────────────────────────────
# CLI
# ──────────────────────────────────────────────────────────────────────

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Phase 4 v2: Query-time reasoning with self-reflection, "
                    "adaptive expansion, and answer generation")
    sub = p.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="Run the full Phase 4 pipeline")

    # Required
    run.add_argument("--phase3-script", required=True,
                     help="Path to phase_3_v2.py")
    run.add_argument("--index-root", required=True,
                     help="Phase 3 index directory")
    run.add_argument("--query", required=True,
                     help="User query")
    run.add_argument("--api-base", required=True,
                     help="OpenAI-compatible API base (e.g. http://127.0.0.1:8000/v1)")

    # LLM config
    run.add_argument("--api-key", default=None)
    run.add_argument("--model", default=None,
                     help="LLM model; auto-discovers if omitted")
    run.add_argument("--timeout", type=int, default=180)
    run.add_argument("--max-retries", type=int, default=3)
    run.add_argument("--temperature", type=float, default=0.0)

    # Phase 3 search config
    run.add_argument("--python-executable", default=sys.executable)
    run.add_argument("--device", default="cpu",
                     help="Device for Phase 3 embeddings (cpu/cuda)")
    run.add_argument("--skip-dense", action="store_true",
                     help="Skip dense retrieval in Phase 3 (BM25+graph only)")
    run.add_argument("--use-reranker", action="store_true",
                     help="Enable cross-encoder reranking in Phase 3")
    run.add_argument("--top-k", type=int, default=15,
                     help="Final results per Phase 3 search call")
    run.add_argument("--dense-k", type=int, default=40,
                     help="Dense retrieval depth in Phase 3")
    run.add_argument("--bm25-k", type=int, default=40,
                     help="BM25 retrieval depth in Phase 3")

    # Reflection loop config
    run.add_argument("--hard-max-rounds", type=int, default=4,
                     help="Absolute cap on retrieval rounds (LLM decides within this)")

    # Output config
    run.add_argument("--generate-answer", action="store_true",
                     help="Generate and beautify a final answer")
    run.add_argument("--output-json", default=None,
                     help="Path to save full output JSON")
    run.add_argument("--debug-dir", default=None,
                     help="Directory for per-component debug files")
    run.add_argument("--verbose", action="store_true")

    run.set_defaults(func=lambda a: _run_cmd(a))
    return p


def _run_cmd(args: argparse.Namespace) -> None:
    output = run_phase4(args)

    # Save outputs
    if args.output_json:
        out_path = Path(args.output_json).resolve()
        write_json(out_path, output)
        if args.verbose:
            print(f"[Phase 4] Output saved to: {out_path}")

    if args.debug_dir:
        save_debug(output, Path(args.debug_dir).resolve())

    # Print formatted answer or full JSON
    if output.get("formatted_answer"):
        print("\n" + "=" * 70)
        print(output["formatted_answer"])
        print("=" * 70)
    else:
        print(json.dumps(output, ensure_ascii=False, indent=2))


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
