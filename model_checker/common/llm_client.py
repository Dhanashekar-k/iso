"""
common/llm_client.py — OpenAI-compatible chat client for the MC pipeline.

ONE client, shared by Phase 1 (light topic labels / merge proposals) and Phase 2
(heavy disposition + fact extraction). Everything it needs comes from config.yaml
`llm.*` (see common/config.py) — no phase hard-codes a host, model, or limit.

Design rules (match the rest of the pipeline):
- DEPLOYMENT-AGNOSTIC: assumes only an OpenAI-compatible `/v1/chat/completions`
  API (as `vllm serve` exposes). The served model may change; the model id is
  taken from config, or auto-discovered from `/v1/models` when left as TBD.
- ENDPOINT is resolved env-first (llm.endpoint_env, default ISO_LLM_ENDPOINT),
  because the serving node's hostname changes per job. Falls back to llm.endpoint.
- CONCURRENCY for INDEPENDENT requests only, via a thread pool bounded by
  llm.max_concurrency. Never exceed the server's --max-num-seqs. Stdlib only
  (urllib + concurrent.futures): no third-party dependency to install on a cluster.
- FAIL-CLOSED but caller-controlled: a batch can `health_check` first and abort if
  the endpoint is unreachable. Per-request failures return a typed error result
  (never a fabricated answer) so the caller decides whether to block or degrade.
- The LLM never authors .smv and never asserts a fact without a verbatim quote;
  this module only moves bytes — grounding/validation lives in the phases.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable


# ---------------------------------------------------------------------------
# result types — a request either has text, or a reason it failed. Never both.
# ---------------------------------------------------------------------------
@dataclass
class LLMResult:
    ok: bool
    key: Any                      # caller-supplied correlation key (e.g. unit id)
    text: str | None = None       # raw assistant message content (if ok)
    parsed: Any = None            # JSON-parsed content (if json=True and parse succeeded)
    error: str | None = None      # human-readable failure reason (if not ok)
    attempts: int = 0
    latency_s: float = 0.0
    finish_reason: str | None = None


class LLMConfigError(RuntimeError):
    """Misconfiguration (no endpoint, etc.) — distinct from a transient request error."""


# ---------------------------------------------------------------------------
# client
# ---------------------------------------------------------------------------
class LLMClient:
    def __init__(self, cfg):
        self.cfg = cfg
        self.enabled = bool(cfg.get("llm.enabled", False))
        self.model = cfg.get("llm.model", "") or ""
        self.temperature = float(cfg.get("llm.temperature", 0.0))
        # optional sampling controls (sent only when > 0). Qwen3-Thinking wants top_p/top_k.
        self.top_p = float(cfg.get("llm.top_p", 0.0) or 0.0)
        self.top_k = int(cfg.get("llm.top_k", 0) or 0)
        # reasoning-model safety net: strip any <think>...</think> still left in content.
        self.strip_think_tags = bool(cfg.get("llm.strip_think_tags", True))
        self.max_tokens = int(cfg.get("llm.max_tokens", 1024))
        self.context_window = int(cfg.get("llm.context_window", 0) or 0)
        self.prompt_token_budget = int(cfg.get("llm.prompt_token_budget", 0) or 0)
        self.max_concurrency = max(1, int(cfg.get("llm.max_concurrency", 1)))
        self.timeout_s = float(cfg.get("llm.request_timeout_s", 120))
        self.max_retries = max(0, int(cfg.get("llm.max_retries", 0)))
        self.backoff_s = float(cfg.get("llm.retry_backoff_s", 2.0))
        self.structured_json_only = bool(cfg.get("llm.structured_json_only", True))
        # Whether to send response_format={"type":"json_object"} (grammar-constrained
        # decoding) to the server. MUST be False when serving a THINKING model WITHOUT
        # a reasoning parser: the JSON grammar would otherwise apply from the first
        # token and suppress/break the <think> trace. With it False, replies are STILL
        # parsed as JSON (strip_think_tags + JSON extraction handle the trace).
        self.send_response_format = bool(cfg.get("llm.send_response_format", True))

        # endpoint: env var (dynamic node host) wins over the static config field.
        env_name = cfg.get("llm.endpoint_env", "ISO_LLM_ENDPOINT") or "ISO_LLM_ENDPOINT"
        self.endpoint = (os.environ.get(env_name) or cfg.get("llm.endpoint", "") or "").rstrip("/")

        # optional bearer token (vLLM default needs none).
        key_env = cfg.get("llm.api_key_env", "ISO_LLM_API_KEY") or "ISO_LLM_API_KEY"
        self.api_key = os.environ.get(key_env) or ""

        self._model_resolved = bool(self.model) and not self.model.startswith("TBD")

    # ---- introspection ----------------------------------------------------
    def availability(self) -> tuple[bool, str]:
        """(usable, reason). Usable = enabled AND an endpoint is configured."""
        if not self.enabled:
            return False, "llm.enabled is false"
        if not self.endpoint:
            return False, (f"no endpoint (set ${self.cfg.get('llm.endpoint_env','ISO_LLM_ENDPOINT')} "
                           f"or llm.endpoint in config.yaml)")
        return True, "ok"

    def _url(self, path: str) -> str:
        return f"{self.endpoint}/{path.lstrip('/')}"

    def _headers(self) -> dict[str, str]:
        h = {"Content-Type": "application/json"}
        if self.api_key:
            h["Authorization"] = f"Bearer {self.api_key}"
        return h

    def _http_post(self, path: str, payload: dict, timeout: float) -> dict:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(self._url(path), data=data, headers=self._headers(), method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _http_get(self, path: str, timeout: float) -> dict:
        req = urllib.request.Request(self._url(path), headers=self._headers(), method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    # ---- health + model discovery ----------------------------------------
    def health_check(self) -> tuple[bool, str]:
        """Ping /models. Also auto-resolves the model id if config left it TBD."""
        usable, reason = self.availability()
        if not usable:
            return False, reason
        try:
            body = self._http_get("/models", timeout=min(15.0, self.timeout_s))
        except (urllib.error.URLError, urllib.error.HTTPError, OSError, ValueError) as e:
            return False, f"endpoint unreachable at {self.endpoint}: {e}"
        ids = [m.get("id") for m in (body.get("data") or []) if m.get("id")]
        if not ids:
            return False, f"{self.endpoint}/models returned no model ids"
        if not self._model_resolved:
            self.model = ids[0]
            self._model_resolved = True
            return True, f"auto-resolved model '{self.model}' from /models"
        if self.model not in ids:
            # not fatal (some gateways alias names) — surface as a warning string
            return True, (f"WARNING served models {ids} do not include configured "
                          f"'{self.model}'; sending as-is")
        return True, f"ok (model '{self.model}')"

    # ---- single request (with retries) -----------------------------------
    def chat(
        self,
        messages: list[dict],
        *,
        key: Any = None,
        json_mode: bool | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> LLMResult:
        """One chat completion. Retries transient errors. Never fabricates on failure."""
        usable, reason = self.availability()
        if not usable:
            return LLMResult(ok=False, key=key, error=f"unavailable: {reason}")
        if not self._model_resolved:
            ok, msg = self.health_check()
            if not ok:
                return LLMResult(ok=False, key=key, error=f"health_check failed: {msg}")

        want_json = self.structured_json_only if json_mode is None else json_mode
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature if temperature is None else temperature,
            "max_tokens": self.max_tokens if max_tokens is None else max_tokens,
        }
        # nucleus / top-k sampling — recommended for reasoning models; sent only if set.
        if self.top_p > 0:
            payload["top_p"] = self.top_p
        if self.top_k > 0:
            # vLLM reads top_k from the OpenAI-compatible body directly.
            payload["top_k"] = self.top_k
        if want_json and self.send_response_format:
            # OpenAI-compatible servers (incl. vLLM) honor this for strict JSON. With a
            # reasoning model serve vLLM with `--reasoning-parser qwen3` (and, on recent
            # builds, structured-outputs enable_in_reasoning) so the JSON constraint applies
            # only to the post-<think> answer; otherwise it fights the reasoning trace.
            # If no reasoning parser is available, set llm.send_response_format=false:
            # the reply is still PARSED as JSON below, just not grammar-constrained.
            payload["response_format"] = {"type": "json_object"}

        started = time.monotonic()
        last_err = "unknown error"
        for attempt in range(1, self.max_retries + 2):  # 1 try + max_retries
            try:
                body = self._http_post("/chat/completions", payload, self.timeout_s)
                choice = (body.get("choices") or [{}])[0]
                message = choice.get("message") or {}
                content = message.get("content")
                finish = choice.get("finish_reason")
                if content is None:
                    # A reasoning model that ran out of completion budget MID-TRACE returns
                    # only reasoning_content and a null answer -> that is a FAILURE (no answer
                    # to parse), surfaced explicitly so the caller can raise max_tokens.
                    if message.get("reasoning_content"):
                        last_err = (f"reasoning model returned a trace but NO final answer "
                                    f"(finish_reason={finish}); raise phase2.max_tokens")
                    else:
                        last_err = f"no content in response: {json.dumps(body)[:300]}"
                    raise ValueError(last_err)
                if self.strip_think_tags:
                    content = _strip_think(content)
                result = LLMResult(
                    ok=True, key=key, text=content, attempts=attempt,
                    latency_s=time.monotonic() - started, finish_reason=finish,
                )
                if want_json:
                    parsed, perr = _safe_json(content)
                    if perr:
                        # JSON was required but not returned: this is a FAILURE,
                        # not a silent pass — caller must not treat it as valid.
                        return LLMResult(
                            ok=False, key=key, text=content, attempts=attempt,
                            latency_s=time.monotonic() - started, finish_reason=finish,
                            error=f"expected JSON, parse failed: {perr}",
                        )
                    result.parsed = parsed
                return result
            except (urllib.error.HTTPError, urllib.error.URLError, OSError, ValueError) as e:
                last_err = f"{type(e).__name__}: {e}"
                if attempt <= self.max_retries:
                    time.sleep(self.backoff_s * (2 ** (attempt - 1)))
                    continue
        return LLMResult(ok=False, key=key, error=last_err, attempts=self.max_retries + 1,
                         latency_s=time.monotonic() - started)

    # ---- concurrent map over INDEPENDENT requests ------------------------
    def map_chat(
        self,
        items: Iterable[Any],
        build_messages: Callable[[Any], list[dict]],
        *,
        key_of: Callable[[Any], Any] = lambda x: x,
        json_mode: bool | None = None,
        max_tokens: int | None = None,
        on_result: Callable[[LLMResult], None] | None = None,
    ) -> list[LLMResult]:
        """
        Run one chat per item CONCURRENTLY, bounded by llm.max_concurrency.

        Use ONLY when requests are independent (no ordering / no shared state) —
        e.g. Phase-1 per-unit topic labels. Order of returned results is NOT the
        input order; correlate via LLMResult.key (set by key_of).
        """
        items = list(items)
        results: list[LLMResult] = []
        if not items:
            return results
        workers = min(self.max_concurrency, len(items))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = {
                pool.submit(
                    self.chat, build_messages(it),
                    key=key_of(it), json_mode=json_mode, max_tokens=max_tokens,
                ): key_of(it)
                for it in items
            }
            for fut in as_completed(futs):
                try:
                    res = fut.result()
                except Exception as e:  # defensive: a thread should not crash the batch
                    res = LLMResult(ok=False, key=futs[fut], error=f"worker crashed: {e}")
                results.append(res)
                if on_result:
                    on_result(res)
        return results


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


def _strip_think(text: str) -> str:
    """
    Remove any <think>...</think> reasoning block left in the content.

    Belt-and-braces: the correct fix is server-side `--reasoning-parser qwen3` (the trace
    then lands in message.reasoning_content and never in content). This handles the case
    where the parser is off or a stray tag survives. Also drops a lone leading '</think>'
    or an unterminated '<think>' prefix so the JSON parser sees only the answer.
    """
    if not text:
        return text
    s = _THINK_RE.sub("", text)
    low = s.lower()
    # unterminated trace: keep only what follows the last </think>
    j = low.rfind("</think>")
    if j != -1:
        s = s[j + len("</think>"):]
    # an opening tag with no close: drop everything up to and incl. it
    elif "<think>" in low:
        s = s[low.rfind("<think>") + len("<think>"):]
    return s.strip()


def _safe_json(text: str) -> tuple[Any, str | None]:
    """Parse JSON, tolerating a ```json fence or leading/trailing prose."""
    s = text.strip()
    if s.startswith("```"):
        s = s.strip("`")
        if s[:4].lower() == "json":
            s = s[4:]
        s = s.strip()
    try:
        return json.loads(s), None
    except json.JSONDecodeError:
        # last resort: grab the outermost {...} or [...] span
        for op, cl in (("{", "}"), ("[", "]")):
            i, j = s.find(op), s.rfind(cl)
            if 0 <= i < j:
                try:
                    return json.loads(s[i:j + 1]), None
                except json.JSONDecodeError:
                    pass
        return None, "no valid JSON object/array found"


def estimate_tokens(text: str) -> int:
    """Cheap, dependency-free token estimate (~4 chars/token). Conservative upper-ish."""
    return max(1, (len(text) + 3) // 4)


if __name__ == "__main__":
    # Smoke test: report config + reachability without sending a heavy request.
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from common.config import load_config  # noqa: E402

    client = LLMClient(load_config())
    usable, reason = client.availability()
    print(f"enabled={client.enabled}  endpoint={client.endpoint or '(none)'}  model={client.model}")
    print(f"availability: {usable} ({reason})")
    print(f"max_concurrency={client.max_concurrency}  context_window={client.context_window}  "
          f"max_tokens={client.max_tokens}")
    if usable:
        ok, msg = client.health_check()
        print(f"health_check: {ok} ({msg})")
