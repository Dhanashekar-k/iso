"""OpenAI-compatible chat client for Goal 3's reasoning nodes.

Works against the official OpenAI API and any OpenAI-compatible server (vLLM,
TGI, llama.cpp, Ollama /v1). The endpoint is NOT hardcoded — it is resolved from
the environment (LLM_BASE_URL / LLM_API_KEY / LLM_MODEL) via config.LLMSettings.

This pipeline favors long-context REASONING over throughput, so the client is
deliberately simple: one request at a time, generous timeout, loud failures. A
small thread pool helper (`map_concurrent`) exists only to fan out INDEPENDENT
units (e.g. distinct (mode, candidate) investigations), never to shard a single
reasoning step.
"""
from __future__ import annotations

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Dict, List, Optional, Sequence, TypeVar

try:
    import requests
except Exception as exc:  # pragma: no cover
    raise RuntimeError("The 'requests' package is required for llm_client") from exc

from .config import LLMSettings

T = TypeVar("T")
R = TypeVar("R")


class LLMError(RuntimeError):
    """Network / HTTP / configuration failure talking to the LLM endpoint."""


class LLMNotConfigured(LLMError):
    """No endpoint/model is configured. Raised before any network attempt so
    callers can choose an offline degradation path."""


class LLMJSONError(LLMError):
    """The model replied but the reply could not be parsed as a JSON object."""

    def __init__(self, message: str, raw: str = "") -> None:
        super().__init__(message)
        self.raw = raw


class LLMClient:
    def __init__(self, settings: LLMSettings) -> None:
        self.s = settings
        self._session = requests.Session()

    @property
    def configured(self) -> bool:
        return self.s.configured

    # -- public API ----------------------------------------------------
    def chat_text(self, system: str, user: str, *,
                  temperature: Optional[float] = None,
                  max_tokens: Optional[int] = None) -> str:
        return self._chat(system, user, want_json=False,
                          temperature=temperature, max_tokens=max_tokens)

    def chat_json(self, system: str, user: str, *,
                  temperature: Optional[float] = None,
                  max_tokens: Optional[int] = None) -> Dict[str, Any]:
        raw = self._chat(system, user, want_json=True,
                         temperature=temperature, max_tokens=max_tokens)
        obj = coerce_json_object(raw)
        if obj is None:
            raise LLMJSONError(
                "Expected a JSON object from the model but could not parse one.",
                raw=(raw or "")[:4000],
            )
        return obj

    def map_concurrent(self, fn: Callable[[T], R], items: Sequence[T]) -> List[R]:
        """Run `fn` over `items`, with up to `concurrency` in flight. Order is
        preserved. Concurrency 1 -> plain sequential (no threads)."""
        items = list(items)
        if self.s.concurrency <= 1 or len(items) <= 1:
            return [fn(x) for x in items]
        with ThreadPoolExecutor(max_workers=self.s.concurrency) as ex:
            return list(ex.map(fn, items))

    # -- internals -----------------------------------------------------
    def _chat(self, system: str, user: str, *, want_json: bool,
              temperature: Optional[float], max_tokens: Optional[int]) -> str:
        if not self.configured:
            raise LLMNotConfigured(
                "No LLM endpoint configured. Set LLM_BASE_URL and LLM_MODEL "
                "(and LLM_API_KEY) to enable LLM-backed reasoning.")
        url = f"{self.s.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.s.api_key}",
            "Content-Type": "application/json",
        }
        payload: Dict[str, Any] = {
            "model": self.s.model,
            "temperature": self.s.temperature if temperature is None else temperature,
            "max_tokens": self.s.max_tokens if max_tokens is None else max_tokens,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        if want_json and self.s.use_response_format:
            payload["response_format"] = {"type": "json_object"}

        last_err: Optional[Exception] = None
        for attempt in range(1, self.s.max_retries + 1):
            try:
                resp = self._session.post(url, headers=headers, json=payload,
                                          timeout=self.s.timeout)
                if resp.status_code == 429 or resp.status_code >= 500:
                    raise LLMError(f"HTTP {resp.status_code}: {resp.text[:300]}")
                resp.raise_for_status()
                data = resp.json()
                return data["choices"][0]["message"].get("content") or ""
            except Exception as exc:  # noqa: BLE001 — retried below
                last_err = exc
                if attempt == self.s.max_retries:
                    break
                time.sleep(1.5 * attempt)
        raise LLMError(
            f"LLM request to {url} failed after {self.s.max_retries} attempts: {last_err}")


def coerce_json_object(raw: str) -> Optional[Dict[str, Any]]:
    """Best-effort parse of a model reply into a JSON object; None if impossible.

    Tolerates ```json fences, <think>...</think> preambles (thinking models), and
    leading/trailing prose by falling back to the outermost {...} span.
    """
    text = (raw or "").strip()
    if not text:
        return None
    # Drop a leading reasoning/thinking block if the model emitted one.
    text = re.sub(r"^<think>.*?</think>\s*", "", text, flags=re.IGNORECASE | re.DOTALL)
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text).strip()
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else None
    except Exception:
        pass
    start, end = text.find("{"), text.rfind("}")
    if 0 <= start < end:
        try:
            obj = json.loads(text[start:end + 1])
            return obj if isinstance(obj, dict) else None
        except Exception:
            return None
    return None
