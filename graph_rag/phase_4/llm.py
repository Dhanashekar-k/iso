#!/usr/bin/env python3
"""Phase 4 - shared LLM accessor.

Reuses the Phase 2 OpenAI-compatible client (server vLLM or OpenAI). Reads the
`llm` section of config.yaml; the API key comes from .env (never config).
"""
from __future__ import annotations

import os
from typing import Any, Optional

try:
    import grag_config as gc  # type: ignore
except ImportError:
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import grag_config as gc  # type: ignore

from phase_2.llm_client import build_client, OpenAICompatClient


def get_llm(cfg: dict, *, temperature: Optional[float] = None) -> OpenAICompatClient:
    """Build the Phase 4 LLM client from config.yaml [llm] + .env secrets."""
    llm = gc.section(cfg, "llm")
    p4 = gc.section(cfg, "phase4")
    temp = temperature if temperature is not None else float(p4.get("temperature", 0.0))
    client = build_client(
        provider=llm.get("provider", "server"),
        api_base=llm.get("api_base") or os.environ.get("OPENAI_API_BASE"),
        api_key=os.environ.get("OPENAI_API_KEY"),
        model=llm.get("model") or os.environ.get("OPENAI_MODEL"),
        timeout=int(llm.get("timeout", 240)),
        concurrency=int(llm.get("concurrency", 1)),
    )
    client.cfg.temperature = temp
    return client
