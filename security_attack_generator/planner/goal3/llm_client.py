"""
Unified LLM client for the Goal 3 pipeline.

Supports two backends transparently:
  1. OpenAI API  — set OPENAI_API_KEY to a real key, OPENAI_BASE_URL to
     https://api.openai.com/v1 (the default).
  2. Local vLLM  — set OPENAI_BASE_URL to http://127.0.0.1:8000/v1 (or
     wherever your server runs), OPENAI_API_KEY=EMPTY.

All config comes from .env (via python-dotenv) with CLI-override support.
"""

from __future__ import annotations

import json
import os
import re
import time
import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from openai import OpenAI

logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────────────────────────────
# Configuration dataclass
# ──────────────────────────────────────────────────────────────────────

@dataclass
class LLMConfig:
    """All tunables for the LLM client.

    Values are resolved in order: explicit kwarg > CLI arg > .env > default.
    """
    api_key: str = ""
    base_url: str = "https://api.openai.com/v1"
    model: str = "gpt-4.1-mini"
    temperature: float = 0.1
    max_tokens: int = 4000
    json_mode: bool = True
    max_retries: int = 3
    retry_base_delay: float = 1.1

    # Derived at runtime
    is_local: bool = field(init=False, default=False)

    def __post_init__(self) -> None:
        self.is_local = "127.0.0.1" in self.base_url or "localhost" in self.base_url

    @classmethod
    def from_env(cls, **overrides: Any) -> "LLMConfig":
        """Build config from .env, then apply any explicit overrides."""
        load_dotenv()
        env_vals = {
            "api_key": os.getenv("OPENAI_API_KEY", ""),
            "base_url": os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
            "model": os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
            "temperature": float(os.getenv("LLM_TEMPERATURE", "0.1")),
            "max_tokens": int(os.getenv("LLM_MAX_TOKENS", "4000")),
            "json_mode": os.getenv("LLM_JSON_MODE", "true").strip().lower() == "true",
        }
        # Overrides replace env values
        env_vals.update({k: v for k, v in overrides.items() if v is not None})
        return cls(**env_vals)


# ──────────────────────────────────────────────────────────────────────
# LLM Client
# ──────────────────────────────────────────────────────────────────────

class LLMClient:
    """OpenAI-compatible LLM client supporting both cloud and local backends."""

    def __init__(self, config: Optional[LLMConfig] = None) -> None:
        if config is None:
            config = LLMConfig.from_env()
        self.cfg = config

        if not self.cfg.api_key:
            raise ValueError(
                "OPENAI_API_KEY is missing. Set it in .env or pass api_key. "
                "For local vLLM use OPENAI_API_KEY=EMPTY."
            )

        self.client = OpenAI(
            api_key=self.cfg.api_key,
            base_url=self.cfg.base_url,
        )

        # Discover model for local servers if not explicitly set
        if self.cfg.is_local and self.cfg.model in ("gpt-4.1-mini", ""):
            discovered = self._discover_model()
            if discovered:
                self.cfg.model = discovered
                logger.info("Auto-discovered local model: %s", discovered)

        logger.info(
            "LLMClient ready — model=%s  base_url=%s  local=%s  json_mode=%s",
            self.cfg.model, self.cfg.base_url, self.cfg.is_local, self.cfg.json_mode,
        )

    # ── Model discovery for local servers ─────────────────────────────

    def _discover_model(self) -> Optional[str]:
        """Ask /models endpoint for the first available model."""
        try:
            models = self.client.models.list()
            if models.data:
                return models.data[0].id
        except Exception as exc:
            logger.warning("Model auto-discovery failed: %s", exc)
        return None

    # ── Public API ────────────────────────────────────────────────────

    def chat_json(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        extra_messages: Optional[List[Dict[str, str]]] = None,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Send a chat request and parse the response as JSON.

        Parameters
        ----------
        system_prompt : str
            System message content.
        user_prompt : str
            User message content.
        extra_messages : list, optional
            Additional messages inserted between system and user.
        max_tokens : int, optional
            Override default max_tokens for this call.
        temperature : float, optional
            Override default temperature for this call.
        """
        messages = self._build_messages(system_prompt, user_prompt, extra_messages)
        kwargs = self._build_kwargs(messages, max_tokens, temperature)

        if self.cfg.json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        content = self._call_with_retries(kwargs)
        return self._parse_json(content)

    def chat_text(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        extra_messages: Optional[List[Dict[str, str]]] = None,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> str:
        """Send a chat request and return the raw text response."""
        messages = self._build_messages(system_prompt, user_prompt, extra_messages)
        kwargs = self._build_kwargs(messages, max_tokens, temperature)
        return self._call_with_retries(kwargs)

    # ── Internals ─────────────────────────────────────────────────────

    def _build_messages(
        self,
        system_prompt: str,
        user_prompt: str,
        extra_messages: Optional[List[Dict[str, str]]] = None,
    ) -> List[Dict[str, str]]:
        msgs: List[Dict[str, str]] = [{"role": "system", "content": system_prompt}]
        if extra_messages:
            msgs.extend(extra_messages)
        msgs.append({"role": "user", "content": user_prompt})
        return msgs

    def _build_kwargs(
        self,
        messages: List[Dict[str, str]],
        max_tokens: Optional[int],
        temperature: Optional[float],
    ) -> Dict[str, Any]:
        return {
            "model": self.cfg.model,
            "messages": messages,
            "temperature": temperature if temperature is not None else self.cfg.temperature,
            "max_tokens": max_tokens or self.cfg.max_tokens,
        }

    def _call_with_retries(self, kwargs: Dict[str, Any]) -> str:
        """Call the API with exponential backoff retries."""
        last_err: Optional[Exception] = None
        for attempt in range(1, self.cfg.max_retries + 1):
            try:
                response = self.client.chat.completions.create(**kwargs)
                content = response.choices[0].message.content
                if not content:
                    raise ValueError("LLM returned empty response.")
                return content
            except Exception as exc:
                last_err = exc
                if attempt < self.cfg.max_retries:
                    delay = self.cfg.retry_base_delay * attempt
                    logger.warning(
                        "LLM call attempt %d/%d failed: %s — retrying in %.1fs",
                        attempt, self.cfg.max_retries, exc, delay,
                    )
                    time.sleep(delay)
        raise RuntimeError(
            f"LLM call failed after {self.cfg.max_retries} attempts: {last_err}"
        )

    @staticmethod
    def _parse_json(text: str) -> Dict[str, Any]:
        """Robustly parse JSON from LLM output."""
        cleaned = text.strip()

        # Strip markdown code fences
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
            cleaned = re.sub(r"\s*```\s*$", "", cleaned)
            cleaned = cleaned.strip()

        # Try direct parse first
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            pass

        # Extract first JSON object
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise ValueError(f"Could not locate JSON object in LLM output:\n{cleaned[:500]}")

        candidate = cleaned[start : end + 1]

        # Try direct parse of extracted block
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            pass

        # Light cleanup: remove trailing commas before } or ]
        candidate = re.sub(r",\s*([}\]])", r"\1", candidate)
        # Normalize Python-style booleans/None
        candidate = candidate.replace(": True", ": true").replace(": False", ": false")
        candidate = candidate.replace(": None", ": null")

        try:
            return json.loads(candidate)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"Failed to parse JSON from LLM output:\n{candidate[:500]}"
            ) from exc
