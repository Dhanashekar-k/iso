"""Graph RAG retriever adapter for Goal 3.

WRAPS the existing Goal 1 retriever (``graph_rag/phase_4/pipeline.py``
``run_pipeline``) — it does NOT reimplement retrieval. ``run_pipeline`` already
provides the full Self-RAG loop: plan -> hybrid retrieve -> graph expand -> rank
-> evaluate sufficiency -> loop on a gap query -> grounded answer + citations +
coverage gaps.

LLM config: Goal 3's LLM_* settings are mapped onto the names graph_rag reads
(config ``llm.api_base`` / ``llm.model`` + env ``OPENAI_API_KEY``) so both hit the
same endpoint.

Graceful degradation (per config ``retriever.degrade_without_endpoint``):
  * endpoint configured  -> full self-reflection loop (use_llm=True).
  * no endpoint          -> graph_rag's deterministic graph-only pass
                            (use_llm=False) so the pipeline still runs.
  * assets missing/import fails -> RetrievalResult(available=False) with a note,
    so the orchestrator can proceed and the Generator records "no evidence".
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import (LLMSettings, resolve_llm_settings, resolve_path, section)
from .schemas import EvidenceItem, RetrievalResult


class RetrieverAdapter:
    def __init__(self, cfg: Dict[str, Any]) -> None:
        self.cfg = cfg
        self.settings: LLMSettings = resolve_llm_settings(cfg)
        self._graph_rag_dir = self._resolve_graph_rag_dir(cfg)
        self._gr_cfg: Optional[Dict[str, Any]] = None
        self._run_pipeline = None
        self._import_error: Optional[str] = None
        rcfg = section(cfg, "retriever")
        self.degrade = bool(rcfg.get("degrade_without_endpoint", True))
        self.retriever_max_rounds = int(section(cfg, "loop").get("retriever_max_rounds", 4))

    # -- setup ---------------------------------------------------------
    @staticmethod
    def _resolve_graph_rag_dir(cfg: Dict[str, Any]) -> Path:
        p = resolve_path(cfg, section(cfg, "paths").get("graph_rag_dir", "../graph_rag"))
        return p if p is not None else Path("../graph_rag")

    def _ensure_loaded(self) -> bool:
        """Lazily import graph_rag + load its config. Returns True if usable."""
        if self._run_pipeline is not None:
            return True
        if self._import_error is not None:
            return False
        gr = self._graph_rag_dir
        if not gr.is_dir():
            self._import_error = f"graph_rag directory not found: {gr}"
            return False
        if str(gr) not in sys.path:
            sys.path.insert(0, str(gr))
        try:
            import grag_config as gc  # type: ignore
            from phase_4.pipeline import run_pipeline  # type: ignore
        except Exception as exc:  # pragma: no cover
            self._import_error = (
                f"could not import graph_rag retriever ({exc}). Install its deps "
                f"(see {gr}/requirements.txt) and build the phase3 index/graph.")
            return False
        # Load graph_rag's OWN config and overlay our endpoint.
        gc.load_env()
        cfg_path = gr / "config.yaml"
        gr_cfg = gc.load_config(cfg_path if cfg_path.is_file() else None)
        gr_cfg.setdefault("llm", {})
        if self.settings.base_url:
            gr_cfg["llm"]["api_base"] = self.settings.base_url
        if self.settings.model:
            gr_cfg["llm"]["model"] = self.settings.model
        if self.settings.api_key:
            os.environ["OPENAI_API_KEY"] = self.settings.api_key
        self._gr_cfg = gr_cfg
        self._run_pipeline = run_pipeline
        return True

    # -- public API ----------------------------------------------------
    def retrieve(self, query: str, *, mode: Optional[str] = None,
                 max_rounds: Optional[int] = None) -> RetrievalResult:
        use_llm = self.settings.configured
        if not use_llm and not self.degrade:
            return RetrievalResult(
                query=query, mode=mode, available=False, used_llm=False,
                note=("No LLM endpoint configured and degrade_without_endpoint is "
                      "false — retrieval skipped. Set LLM_BASE_URL/LLM_MODEL."))
        if not self._ensure_loaded():
            return RetrievalResult(
                query=query, mode=mode, available=False, used_llm=False,
                note=self._import_error or "retriever unavailable")

        gr_mode = mode if mode in ("AC", "DC", "WPT", "ACDP", "COMMON") else None
        rounds = max_rounds if max_rounds is not None else self.retriever_max_rounds
        try:
            trace = self._run_pipeline(  # type: ignore[misc]
                query, self._gr_cfg, mode=gr_mode, use_llm=use_llm, max_rounds=rounds)
        except Exception as exc:  # pragma: no cover
            return RetrievalResult(
                query=query, mode=mode, available=False, used_llm=use_llm,
                note=f"graph_rag run_pipeline failed: {exc}")
        return self._normalize(query, mode, use_llm, trace)

    # -- normalization -------------------------------------------------
    @staticmethod
    def _normalize(query: str, mode: Optional[str], use_llm: bool,
                   trace: Dict[str, Any]) -> RetrievalResult:
        ev_items: List[EvidenceItem] = []
        for e in trace.get("evidence", []) or []:
            if not isinstance(e, dict):
                continue
            modes = e.get("modes")
            ev_items.append(EvidenceItem(
                node_id=str(e.get("node_id", "")),
                node_type=str(e.get("node_type", "") or ""),
                modes=[str(m) for m in modes] if isinstance(modes, list) else (
                    [str(modes)] if modes else []),
                score=float(e.get("score", 0.0) or 0.0),
                text_preview=str(e.get("text_preview", "") or ""),
            ))

        result = RetrievalResult(
            query=query,
            mode=trace.get("mode", mode),
            available=True,
            used_llm=use_llm,
            evidence=ev_items,
        )

        answer = trace.get("answer")
        if isinstance(answer, dict):
            result.grounded_answer = str(answer.get("answer", "") or "")
            cites = answer.get("citations")
            result.citations = [str(c) for c in cites] if isinstance(cites, list) else []
            gaps = answer.get("coverage_gaps")
            result.coverage_gaps = [str(g) for g in gaps] if isinstance(gaps, list) else []

        rounds = trace.get("rounds") or []
        if rounds:
            last = rounds[-1]
            result.sufficient = last.get("sufficient")
            result.next_query_hint = str(last.get("next_query") or "")
            psq = last.get("per_sub_question")
            if isinstance(psq, list):
                result.per_sub_question = psq
        else:
            # graph-only pass: no self-reflection verdict available
            result.note = "graph-only pass (no LLM endpoint): sufficiency not assessed"
        return result
