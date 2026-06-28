from __future__ import annotations

import base64
import json
import mimetypes
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

import requests
try:
    import yaml  # type: ignore
except Exception:
    yaml = None
try:
    import orjson  # type: ignore
except Exception:
    orjson = None
try:
    from requests.adapters import HTTPAdapter
except Exception:
    HTTPAdapter = None

@dataclass
class OpenAICompatConfig:
    api_base: str
    api_key: str = "EMPTY"
    model: Optional[str] = None
    timeout: int = 240
    max_retries: int = 3
    temperature: float = 0.0
    concurrency: int = 1
    # Works for both the official OpenAI API and a server-deployed (vLLM/TGI/etc.)
    # OpenAI-compatible endpoint. Some local servers reject response_format; set
    # use_response_format=False for those.
    use_response_format: bool = True


class OpenAICompatClient:
    def __init__(self, cfg: OpenAICompatConfig) -> None:
        self.cfg = cfg
        self.session = requests.Session()
        pool_size = max(1, int(cfg.concurrency or 1))
        if HTTPAdapter is not None:
            adapter = HTTPAdapter(pool_connections=pool_size, pool_maxsize=pool_size)
            self.session.mount("http://", adapter)
            self.session.mount("https://", adapter)
        self.model = cfg.model or self._discover_model()

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.cfg.api_key}", "Content-Type": "application/json"}

    def _discover_model(self) -> str:
        url = f"{self.cfg.api_base.rstrip('/')}/models"
        last_error: Optional[Exception] = None
        for attempt in range(1, self.cfg.max_retries + 1):
            try:
                resp = self.session.get(url, headers=self._headers(), timeout=self.cfg.timeout)
                resp.raise_for_status()
                data = resp.json().get("data") or []
                if not data or not data[0].get("id"):
                    raise RuntimeError("No model id returned from /models")
                return str(data[0]["id"])
            except Exception as exc:
                last_error = exc
                if attempt == self.cfg.max_retries:
                    break
                time.sleep(1.2 * attempt)
        raise RuntimeError(f"Failed to auto-discover model from {url}: {last_error}")

    @staticmethod
    def _image_url(path: str | Path) -> Optional[dict[str, Any]]:
        p = Path(path)
        if not p.exists() or not p.is_file():
            return None
        mime, _ = mimetypes.guess_type(str(p))
        mime = mime or "image/jpeg"
        b64 = base64.b64encode(p.read_bytes()).decode("utf-8")
        return {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}}

    @staticmethod
    def _strip_code_fences(text: str) -> str:
        t = str(text or "").strip()
        if t.startswith("```"):
            t = re.sub(r"^```(?:json|yaml)?\s*", "", t, flags=re.IGNORECASE)
            t = re.sub(r"\s*```$", "", t)
        return t.strip()

    @staticmethod
    def _extract_json_object(text: str) -> str:
        start, end = text.find("{"), text.rfind("}")
        return text[start:end + 1] if start != -1 and end != -1 and end > start else text

    @staticmethod
    def _remove_trailing_commas(text: str) -> str:
        return re.sub(r",\s*([}\]])", r"\1", text)

    @staticmethod
    def _escape_newlines_in_strings(text: str) -> str:
        out: list[str] = []
        in_string = False
        escape = False
        for ch in text:
            if in_string:
                if escape:
                    out.append(ch); escape = False
                elif ch == "\\":
                    out.append(ch); escape = True
                elif ch == '"':
                    out.append(ch); in_string = False
                elif ch == "\n":
                    out.append("\\n")
                elif ch == "\r":
                    out.append("\\r")
                elif ch == "\t":
                    out.append("\\t")
                else:
                    out.append(ch)
            else:
                out.append(ch)
                if ch == '"':
                    in_string = True
        return "".join(out)

    @staticmethod
    def _normalize_python_literals(text: str) -> str:
        return re.sub(r"\bNone\b", "null", re.sub(r"\bFalse\b", "false", re.sub(r"\bTrue\b", "true", text)))

    @classmethod
    def _candidate_variants(cls, raw: str) -> list[str]:
        t = cls._strip_code_fences(raw)
        extracted = cls._extract_json_object(t)
        variants = [t, extracted, cls._remove_trailing_commas(extracted), cls._escape_newlines_in_strings(cls._remove_trailing_commas(extracted))]
        variants += [cls._normalize_python_literals(v) for v in list(variants)]
        seen: set[str] = set(); out: list[str] = []
        for v in variants:
            vv = str(v or "").strip()
            if vv and vv not in seen:
                seen.add(vv); out.append(vv)
        return out

    @classmethod
    def _parse_json_like(cls, raw: Any) -> dict[str, Any]:
        if isinstance(raw, dict):
            return raw
        if not isinstance(raw, str):
            raise ValueError("Model response content was not a string or object")
        last_error: Optional[Exception] = None
        for cand in cls._candidate_variants(raw):
            try:
                parsed = json.loads(cand)
                if isinstance(parsed, dict):
                    return parsed
            except Exception as exc:
                last_error = exc
            if orjson is not None:
                try:
                    parsed = orjson.loads(cand)
                    if isinstance(parsed, dict):
                        return parsed
                except Exception as exc:
                    last_error = exc
            if yaml is not None:
                try:
                    parsed = yaml.safe_load(cand)
                    if isinstance(parsed, dict):
                        return parsed
                except Exception as exc:
                    last_error = exc
        raise last_error or ValueError("Unable to parse model output as JSON")

    def _chat_raw(self, messages: list[dict[str, Any]], *, max_tokens: int) -> Any:
        url = f"{self.cfg.api_base.rstrip('/')}/chat/completions"
        payload: dict[str, Any] = {
            "model": self.model, "temperature": self.cfg.temperature,
            "max_tokens": max_tokens, "messages": messages,
        }
        if self.cfg.use_response_format:
            payload["response_format"] = {"type": "json_object"}
        resp = self.session.post(url, headers=self._headers(), json=payload, timeout=self.cfg.timeout)
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]

    def _repair_json_via_llm(self, broken_text: str, *, max_tokens: int) -> dict[str, Any]:
        repair_system = "You repair malformed JSON. Return ONLY one valid compact JSON object. Preserve values exactly where possible."
        raw = self._chat_raw([{"role": "system", "content": repair_system}, {"role": "user", "content": "BROKEN_JSON:\n" + broken_text}], max_tokens=max_tokens)
        return self._parse_json_like(raw)

    def chat_json(self, system_prompt: str, user_prompt: str, *, image_paths: Optional[list[str]] = None, max_tokens: int = 2200) -> dict[str, Any]:
        content: list[dict[str, Any]] = [{"type": "text", "text": user_prompt}]
        for path in image_paths or []:
            item = self._image_url(path)
            if item is not None:
                content.append(item)
        system_prompt = system_prompt.rstrip() + "\n\nReturn ONLY one strict JSON object. No markdown, no prose before or after JSON."
        messages = [{"role": "system", "content": system_prompt}, {"role": "user", "content": content}]
        last_error: Optional[Exception] = None
        last_raw: Optional[str] = None
        for attempt in range(1, self.cfg.max_retries + 1):
            try:
                raw = self._chat_raw(messages, max_tokens=max_tokens)
                last_raw = raw if isinstance(raw, str) else json.dumps(raw, ensure_ascii=False)
                return self._parse_json_like(raw)
            except Exception as exc:
                last_error = exc
                if last_raw:
                    try:
                        return self._repair_json_via_llm(last_raw, max_tokens=max_tokens)
                    except Exception as repair_exc:
                        last_error = repair_exc
                if attempt == self.cfg.max_retries:
                    break
                time.sleep(1.2 * attempt)
        raise RuntimeError(f"Chat completion failed: {last_error}")


def maybe_build_client(*, enabled: bool, api_base: Optional[str], api_key: Optional[str], model: Optional[str], timeout: int, concurrency: int) -> Optional[OpenAICompatClient]:
    if not enabled: return None
    if not api_base: raise ValueError("LLM is enabled but --llm-api-base was not provided")
    return OpenAICompatClient(OpenAICompatConfig(api_base=api_base, api_key=api_key or os.environ.get("OPENAI_API_KEY", "EMPTY"), model=model or os.environ.get("OPENAI_MODEL"), timeout=timeout, concurrency=concurrency))


def build_client(provider: str = "server", *, api_base: Optional[str] = None,
                 api_key: Optional[str] = None, model: Optional[str] = None,
                 timeout: int = 240, concurrency: int = 1,
                 use_response_format: Optional[bool] = None) -> OpenAICompatClient:
    """Construct a client for either provider.

    provider="openai" -> official OpenAI API (https://api.openai.com/v1); needs a
        real api_key and an explicit model (e.g. gpt-4o); JSON mode supported.
    provider="server" -> your deployed OpenAI-compatible endpoint (vLLM/TGI/...);
        api_key may be "EMPTY"; model auto-discovered if not given; response_format
        disabled by default since some servers reject it.
    """
    provider = (provider or "server").lower()
    if provider == "openai":
        api_base = api_base or "https://api.openai.com/v1"
        api_key = api_key or os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("provider='openai' requires an API key")
        if not model:
            raise ValueError("provider='openai' requires an explicit model (e.g. gpt-4o)")
        use_rf = True if use_response_format is None else use_response_format
    else:
        api_base = api_base or os.environ.get("OPENAI_API_BASE", "http://127.0.0.1:8000/v1")
        api_key = api_key or os.environ.get("OPENAI_API_KEY", "EMPTY")
        use_rf = False if use_response_format is None else use_response_format
    return OpenAICompatClient(OpenAICompatConfig(
        api_base=api_base, api_key=api_key, model=model, timeout=timeout,
        concurrency=concurrency, use_response_format=use_rf))


