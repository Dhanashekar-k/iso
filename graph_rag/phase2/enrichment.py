"""Phase 2 — the LLM call layer.

Cache identity, transport (http / file / mock), the twelve terminal dispositions, the
executor and the accepted/quarantine/conflict overlay. Every planned call gets exactly
one PRIMARY terminal disposition and `planned` comes from the dry-run manifest, not from
len(records). Resume is keyed by (call_id, request_digest) and re-running the command IS
the resume; a transport failure is never reused as an answer.

"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Optional
import asyncio
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Optional, Protocol
import os
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional
import collections
import re
from typing import Any, Iterable, Optional

from .prompts import EvidencePacket, apply_policy
from .prompts import REGISTRY
from .prompts import RenderedPrompt, render, validate_output
from .validation import semantic_checks
from .packets import merge_edge_support, reconcile_part_claims


# ============================================================================
#  phase_2.p2core.cache_identity
# ============================================================================
# Deterministic cache / request identity for Phase 2 LLM calls.
#
# Cache identity must include everything that could change the correct output, so a rerun
# with the same inputs reuses the cached result and any change invalidates exactly the
# affected entries (controlling decision 15; resumability/idempotence).
# ----------------------------------------------------------------------------

def _digest(obj: Any) -> str:
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    ).hexdigest()


def ordered_segment_digest(segments: list[dict[str, Any]]) -> str:
    """Digest of the ORDERED input segments (order + block_id + text). Reordering or editing
    a segment changes this, invalidating the cache entry."""
    norm = [(s.get("order"), s.get("block_id"), s.get("text")) for s in segments]
    return _digest(norm)


def cache_key(*, source_digest: str, phase1_artifact_digest: str, unit_id: str,
              segments: list[dict[str, Any]], prompt_family: str, prompt_version: str,
              output_schema_version: str, model_id: str,
              prompt_content_digest: str = "",
              render_digest: str = "",
              inference_config: Optional[dict[str, Any]] = None) -> str:
    """Stable content-addressed cache key. Any component change invalidates the entry —
    including an edit to the prompt TEXT (via prompt_content_digest) even without a version
    bump, and an edit to the fully-rendered request (via render_digest: evidence text, FSM
    context, derived context, or candidate list) even when the segments and family are
    unchanged."""
    payload = {
        "source_digest": source_digest,
        "phase1_artifact_digest": phase1_artifact_digest,
        "unit_id": unit_id,
        "segments": ordered_segment_digest(segments),
        "prompt_family": prompt_family,
        "prompt_version": prompt_version,
        "prompt_content_digest": prompt_content_digest,
        "render_digest": render_digest,
        "output_schema_version": output_schema_version,
        "model_id": model_id,
        "inference_config": inference_config or {},
    }
    return "ck_" + _digest(payload)[:32]


def verification_cache_key(*, correlation_id: str, verify_family: str, verify_version: str,
                           verify_content_digest: str = "", model_id: str = "") -> str:
    """Cache key for an INDEPENDENT verification call. Distinct from the generation key, so
    generation and verification results cache separately and invalidate independently."""
    payload = {"correlation_id": correlation_id, "verify_family": verify_family,
               "verify_version": verify_version, "verify_content_digest": verify_content_digest,
               "model_id": model_id}
    return "vck_" + _digest(payload)[:32]


def request_id(cache_key_value: str, attempt: int) -> str:
    """Deterministic per-attempt request id (a retry of the same call is a NEW request id
    but the SAME correlation)."""
    return "req_" + hashlib.sha256(f"{cache_key_value}:{attempt}".encode()).hexdigest()[:24]


def correlation_id(generation_cache_key: str) -> str:
    """A verification call carries the correlation id of the generation it verifies."""
    return "cor_" + hashlib.sha256(generation_cache_key.encode()).hexdigest()[:24]


# ============================================================================
#  phase_2.p2core.llm_async
# ============================================================================
# Provider-independent async LLM client, fake client, and orchestrator.
#
# The live endpoint is NOT available to this implementation. Everything here is designed so
# that:
#   * a real OpenAI-compatible vLLM client can drop in behind `AsyncLLMClient`;
#   * the orchestration (bounded concurrency, separate gen/verify limits, caching,
#     checkpointing, out-of-order handling, retry classification, audit) is fully testable
#     offline with `FakeLLMClient`.
#
# No network, no API key required to run these.
# ----------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

@dataclass
class LLMConfig:
    endpoint_url: Optional[str] = None
    model: str = "unset-model"
    api_key: Optional[str] = None
    timeout_s: float = 240.0
    max_in_flight: int = 16          # global cap
    generation_concurrency: int = 12
    verification_concurrency: int = 8
    max_queue: int = 256             # bounded queue -> no unbounded memory growth
    max_retries: int = 3
    backoff_base_s: float = 0.5
    backoff_jitter_s: float = 0.25
    enable_batching: bool = False


# ---------------------------------------------------------------------------
# Request / response / error taxonomy
# ---------------------------------------------------------------------------

@dataclass
class LLMRequest:
    unit_id: str
    cache_key: str
    system_prompt: str
    user_prompt: str
    output_schema_version: str
    kind: str = "generation"          # generation | verification
    correlation_id: Optional[str] = None
    attempt: int = 0
    #: The output reservation THIS request was measured against. The wire must ask for
    #: exactly what the size arithmetic reserved, or the two disagree and the disagreement
    #: shows up as a truncated answer that reports itself as a schema failure.
    max_tokens: Optional[int] = None

    @property
    def request_id(self) -> str:
        return request_id(self.cache_key, self.attempt)


@dataclass
class LLMResponse:
    """The model's answer AND what the envelope said about it.

    `raw_text` alone cannot distinguish "the model answered badly" from "the model never
    finished answering". A 37-call probe reported 31 failures with `parsed: null` and
    nothing on the record could say whether the cause was a reasoning block, an empty
    `content`, or generation stopped by the output budget — because the envelope carrying
    `finish_reason` and the usage counts was read for `content` and then dropped on the
    floor. These fields are diagnostics: nothing derives identity from them.
    """
    request_id: str
    unit_id: str
    raw_text: str
    ok: bool = True
    http_status: Optional[int] = None
    finish_reason: Optional[str] = None
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    requested_max_tokens: Optional[int] = None
    #: Some servers return the reasoning separately (vLLM `--reasoning-parser`). Its SIZE
    #: is kept here; the text itself goes to attempts.jsonl and never into records.jsonl,
    #: which would otherwise be unreadable.
    reasoning_chars: int = 0
    reasoning_text: str = ""


class TransportError(Exception):
    """Retryable transport-layer failure (timeout / 429 / 5xx / connection)."""
    def __init__(self, kind: str, msg: str = ""):
        super().__init__(f"{kind}:{msg}")
        self.kind = kind


RETRYABLE_TRANSPORT = ("timeout", "rate_limit_429", "server_5xx", "connection_failure")


class AsyncLLMClient(Protocol):
    async def complete(self, request: LLMRequest) -> LLMResponse: ...


# ---------------------------------------------------------------------------
# Fake client (offline). Behaviour is scripted per unit_id.
# ---------------------------------------------------------------------------

@dataclass
class FakeBehavior:
    """Scripted behaviour for one unit_id."""
    raw_text: str = "{}"
    latency_s: float = 0.0
    # a queue of transport failures to raise before succeeding; e.g. ["timeout","timeout"]
    fail_sequence: list[str] = field(default_factory=list)
    permanent_failure: Optional[str] = None   # always raise this transport kind
    cancel: bool = False


class FakeLLMClient:
    """Deterministic, offline stand-in. Records every attempt for audit assertions."""

    def __init__(self, behaviors: dict[str, FakeBehavior], *,
                 sleep: Callable[[float], Awaitable[None]] = asyncio.sleep):
        self._behaviors = behaviors
        self._attempts: dict[str, int] = {}
        self.call_log: list[dict[str, Any]] = []
        self._sleep = sleep

    def attempts_for(self, unit_id: str) -> int:
        return self._attempts.get(unit_id, 0)

    async def complete(self, request: LLMRequest) -> LLMResponse:
        b = self._behaviors.get(request.unit_id, FakeBehavior())
        key = f"{request.unit_id}:{request.kind}"
        self._attempts[key] = self._attempts.get(key, 0) + 1
        n = self._attempts[key]
        self.call_log.append({"unit_id": request.unit_id, "kind": request.kind,
                              "request_id": request.request_id, "attempt": request.attempt,
                              "correlation_id": request.correlation_id})
        if b.latency_s:
            await self._sleep(b.latency_s)
        if b.cancel:
            # simulated per-request cancellation -> non-retryable transport outcome
            raise TransportError("cancelled", "request cancelled")
        if b.permanent_failure:
            raise TransportError(b.permanent_failure, "permanent")
        # fail_sequence: raise the scripted transport errors on the first N attempts
        if n <= len(b.fail_sequence):
            raise TransportError(b.fail_sequence[n - 1], f"attempt {n}")
        return LLMResponse(request_id=request.request_id, unit_id=request.unit_id,
                           raw_text=b.raw_text)


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

@dataclass
class UnitResult:
    unit_id: str
    outcome: str                     # see contracts.CALL_OUTCOME
    parsed: Optional[dict[str, Any]] = None
    error_class: Optional[str] = None
    attempts: int = 0
    from_cache: bool = False
    verification: Optional[dict[str, Any]] = None


# A processor turns a raw model string into (outcome, parsed_or_None, error_class).
Processor = Callable[[str], tuple[str, Optional[dict[str, Any]], Optional[str]]]


class Orchestrator:
    """Runs generation (and optional verification) across many units with bounded
    concurrency, caching, checkpointing, out-of-order handling and retry classification.

    Deterministic and offline-testable: pass a FakeLLMClient and a no-op sleep.
    """

    def __init__(self, client: AsyncLLMClient, config: LLMConfig, *,
                 cache: Optional[dict[str, dict[str, Any]]] = None,
                 verify_cache: Optional[dict[str, dict[str, Any]]] = None,
                 checkpoint: Optional[set[str]] = None,
                 sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
                 rng: Callable[[], float] = lambda: 0.0,
                 on_checkpoint: Optional[Callable[[str], None]] = None):
        self.client = client
        self.config = config
        self.cache = cache if cache is not None else {}
        self.verify_cache = verify_cache if verify_cache is not None else {}
        # checkpoint is keyed by CACHE KEY (request-specific), not unit_id, so the same
        # unit processed by two prompt families/passes is not falsely skipped.
        self.checkpoint = checkpoint if checkpoint is not None else set()
        self.audit: list[dict[str, Any]] = []
        # crash-safe incremental persistence hook: called with the cache key each time a unit
        # is accepted + checkpointed, so a runner can flush cache/checkpoint/audit to disk as
        # the run progresses (a crash then resumes from the last flushed checkpoint).
        self._on_checkpoint = on_checkpoint
        self._sleep = sleep
        self._rng = rng
        self._global = asyncio.Semaphore(config.max_in_flight)
        self._gen_sem = asyncio.Semaphore(config.generation_concurrency)
        self._verify_sem = asyncio.Semaphore(config.verification_concurrency)
        self.max_concurrent_observed = 0
        self._in_flight = 0
        self.observed_by_kind = {"generation": 0, "verification": 0}
        self._inflight_by_kind = {"generation": 0, "verification": 0}

    # -- audit helper --
    def _record(self, req: LLMRequest, outcome: str, error_class: Optional[str]) -> None:
        self.audit.append({
            "unit_id": req.unit_id, "kind": req.kind, "cache_key": req.cache_key,
            "request_id": req.request_id, "correlation_id": req.correlation_id,
            "attempt": req.attempt, "outcome": outcome, "error_class": error_class,
        })

    async def _call_with_retry(self, req: LLMRequest) -> tuple[Optional[LLMResponse], Optional[str]]:
        """Returns (response, transport_error_kind_or_None). Retries only transport errors."""
        attempt = 0
        while True:
            req.attempt = attempt
            try:
                async with self._global:
                    self._in_flight += 1
                    self._inflight_by_kind[req.kind] = self._inflight_by_kind.get(req.kind, 0) + 1
                    self.max_concurrent_observed = max(self.max_concurrent_observed, self._in_flight)
                    self.observed_by_kind[req.kind] = max(
                        self.observed_by_kind.get(req.kind, 0), self._inflight_by_kind[req.kind])
                    try:
                        resp = await self.client.complete(req)
                    finally:
                        self._in_flight -= 1
                        self._inflight_by_kind[req.kind] -= 1
                return resp, None
            except TransportError as exc:
                if exc.kind not in RETRYABLE_TRANSPORT or attempt >= self.config.max_retries:
                    self._record(req, "transport_failure", exc.kind)
                    return None, exc.kind
                # exponential backoff with (injected, deterministic-in-tests) jitter
                delay = self.config.backoff_base_s * (2 ** attempt) + self._rng() * self.config.backoff_jitter_s
                self._record(req, "transport_failure", exc.kind + ":retry")
                await self._sleep(delay)
                attempt += 1

    async def _process_unit(self, unit: dict[str, Any], gen_processor: Processor,
                            verify_builder: Optional[Callable[[dict, dict], LLMRequest]],
                            verify_processor: Optional[Processor]) -> UnitResult:
        uid = unit["unit_id"]
        ck = unit["cache_key"]
        corr = _correlation_id(ck)
        # resume: this exact request (cache key) already accepted -> skip, idempotent
        if ck in self.checkpoint:
            return UnitResult(uid, "accepted", parsed=self.cache.get(ck, {}).get("parsed"),
                              from_cache=True)
        # cache hit: valid cached output, do not call again
        if ck in self.cache and self.cache[ck].get("outcome") == "accepted":
            return UnitResult(uid, "accepted", parsed=self.cache[ck].get("parsed"), from_cache=True)

        req = LLMRequest(unit_id=uid, cache_key=ck,
                         system_prompt=unit.get("system_prompt", ""),
                         user_prompt=unit.get("user_prompt", ""),
                         output_schema_version=unit.get("output_schema_version", ""),
                         kind="generation", correlation_id=corr)
        async with self._gen_sem:
            resp, terr = await self._call_with_retry(req)
        if resp is None:
            # permanent transport failure -> explicit unresolved/failed record (NOT rejection)
            return UnitResult(uid, "transport_failure", error_class=terr,
                              attempts=self.client_attempts(uid, "generation"))
        outcome, parsed, err = gen_processor(resp.raw_text)
        self._record(req, outcome, err)
        if outcome != "accepted":
            return UnitResult(uid, outcome, parsed=parsed, error_class=err,
                              attempts=self.client_attempts(uid, "generation"))

        # verification: begins ONLY after a generation candidate exists
        verification = None
        if verify_builder and verify_processor and parsed is not None:
            vreq = verify_builder(unit, parsed)
            vreq.kind = "verification"
            vreq.correlation_id = corr                       # linked to THIS generation
            vck = vreq.cache_key or corr                      # separate verification cache
            if vck in self.verify_cache and self.verify_cache[vck].get("outcome") == "accepted":
                verification = self.verify_cache[vck].get("parsed")
            else:
                async with self._verify_sem:
                    vresp, vterr = await self._call_with_retry(vreq)
                if vresp is None:
                    # missing verification is NOT acceptance
                    return UnitResult(uid, "transport_failure", parsed=parsed, error_class=vterr)
                v_outcome, v_parsed, v_err = verify_processor(vresp.raw_text)
                self._record(vreq, v_outcome, v_err)
                verification = v_parsed
                if v_outcome != "accepted":
                    return UnitResult(uid, v_outcome, parsed=parsed, verification=v_parsed,
                                      error_class=v_err)
                self.verify_cache[vck] = {"outcome": "accepted", "parsed": v_parsed}

        # accepted -> cache + checkpoint (idempotent resume; keyed by request cache key)
        self.cache[ck] = {"outcome": "accepted", "parsed": parsed}
        self.checkpoint.add(ck)
        if self._on_checkpoint is not None:
            self._on_checkpoint(ck)          # crash-safe incremental flush point
        return UnitResult(uid, "accepted", parsed=parsed, verification=verification,
                          attempts=self.client_attempts(uid, "generation"))

    def client_attempts(self, uid: str, kind: str) -> int:
        return getattr(self.client, "_attempts", {}).get(f"{uid}:{kind}", 0)

    async def run(self, units: list[dict[str, Any]], gen_processor: Processor, *,
                  verify_builder: Optional[Callable[[dict, dict], LLMRequest]] = None,
                  verify_processor: Optional[Processor] = None) -> list[UnitResult]:
        """Process all units concurrently (NOT a serialized corpus loop). A bounded queue
        (feeder + sentinels) caps memory; one unit failing never terminates the others;
        results are collected by unit_id regardless of completion order."""
        results: dict[str, UnitResult] = {}
        n_workers = min(self.config.max_in_flight, max(1, len(units)))
        queue: asyncio.Queue = asyncio.Queue(maxsize=self.config.max_queue)
        SENTINEL = object()

        async def feeder():
            for u in units:
                await queue.put(u)          # blocks when the bounded queue is full
            for _ in range(n_workers):
                await queue.put(SENTINEL)

        async def worker():
            while True:
                unit = await queue.get()
                if unit is SENTINEL:
                    queue.task_done()
                    return
                try:
                    res = await self._process_unit(unit, gen_processor,
                                                   verify_builder, verify_processor)
                except Exception as exc:  # noqa: BLE001 - isolate one unit's failure
                    res = UnitResult(unit["unit_id"], "validation_failure",
                                     error_class=type(exc).__name__)
                results[unit["unit_id"]] = res
                queue.task_done()

        tasks = [asyncio.create_task(feeder())] + \
                [asyncio.create_task(worker()) for _ in range(n_workers)]
        await asyncio.gather(*tasks)
        return [results[u["unit_id"]] for u in units if u["unit_id"] in results]


# ============================================================================
#  phase_2.p2core.production_endpoint
# ============================================================================
# Production LLM endpoint adapter + persistent cache/checkpoint/audit store.
#
# The live endpoint is NOT available during this implementation, so nothing here is exercised
# against a real model in the offline suite. The adapter is written so that pointing it at the
# deployed vLLM (OpenAI-compatible) server is a config change only; its error mapping,
# request/response shaping, and JSON handling are unit-testable with a stub transport (no
# network) — see `tests/test_p2_production_endpoint.py`.
#
# Concurrency, retries, out-of-order handling, and gen/verify separation live in
# `llm_async.Orchestrator`; this module only provides (a) one `complete()` that speaks the
# serving protocol and classifies transport failures into the retryable taxonomy, and (b) a
# `PersistentStore` that makes the orchestrator's cache/checkpoint/audit survive a
# restart (resumability).
#
# Design (handoff §9):
#   * Configurable endpoint URL / model / auth / timeout; OpenAI-compatible chat request.
#   * Structured JSON output requested (`response_format=json_object` when supported).
#   * Transport errors -> TransportError with kind in {timeout, rate_limit_429, server_5xx,
#     connection_failure}; a 4xx is a NON-retryable transport failure (`client_4xx`), never a
#     semantic rejection.
#   * Deterministic request ids come from the orchestrator; no assumption on completion order.
#   * Per-request cache + request-specific checkpoint persisted to disk; safe reload.
# ----------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Config from environment (never hard-code the endpoint)
# ---------------------------------------------------------------------------

@dataclass
class EndpointConfig:
    endpoint_url: str
    model: str
    api_key: Optional[str] = None
    timeout_s: float = 240.0
    request_json_output: bool = True
    temperature: float = 0.0
    # `top_p` and `seed` are NOT decoration. Qwen2.5's own generation config ships
    # temperature 0.7 / top_p 0.8, so a request that omits them inherits the model
    # repository's sampling and the pass stops being reproducible. config.yaml says so in
    # as many words; before this they were configured and never sent.
    top_p: float = 1.0
    seed: Optional[int] = 0
    max_tokens: int = 20000
    #: How many requests the caller intends to have in flight. The client sizes its own
    #: thread pool from this; without it the interpreter's default pool caps the run at
    #: `min(32, cpu_count + 4)` regardless of what the configuration asked for.
    max_in_flight: int = 8
    extra_headers: Optional[dict[str, str]] = None

    @classmethod
    def from_env(cls, env: Optional[dict[str, str]] = None) -> "EndpointConfig":
        e = env if env is not None else os.environ
        url = e.get("ISO_LLM_ENDPOINT") or e.get("PHASE2_LLM_ENDPOINT") or ""
        return cls(
            endpoint_url=url.rstrip("/"),
            model=e.get("ISO_LLM_MODEL", "qwen3-235b-thinking-fp8"),
            api_key=e.get("ISO_LLM_API_KEY") or e.get("OPENAI_API_KEY"),
            timeout_s=float(e.get("ISO_LLM_TIMEOUT_S", "240")),
            temperature=float(e.get("ISO_LLM_TEMPERATURE", "0.0")),
            top_p=float(e.get("ISO_LLM_TOP_P", "1.0")),
            seed=(int(e["ISO_LLM_SEED"]) if e.get("ISO_LLM_SEED") not in (None, "")
                  else 0),
            max_tokens=int(e.get("ISO_LLM_MAX_TOKENS", "20000")),
            max_in_flight=int(e.get("ISO_LLM_MAX_IN_FLIGHT", "8")))

    def chat_completions_url(self) -> str:
        # Accept either a base URL (…/v1) or the full endpoint.
        if self.endpoint_url.endswith("/chat/completions"):
            return self.endpoint_url
        base = self.endpoint_url
        if base.endswith("/v1"):
            return base + "/chat/completions"
        return base + "/v1/chat/completions"


def llm_config_from_env(env: Optional[dict[str, str]] = None) -> LLMConfig:
    """Build the orchestration LLMConfig, honoring optional concurrency overrides in env."""
    e = env if env is not None else os.environ
    def _int(name, default):
        try:
            return int(e.get(name, default))
        except (TypeError, ValueError):
            return default
    return LLMConfig(
        endpoint_url=(e.get("ISO_LLM_ENDPOINT") or None),
        model=e.get("ISO_LLM_MODEL", "qwen3-235b-thinking-fp8"),
        api_key=e.get("ISO_LLM_API_KEY"),
        timeout_s=float(e.get("ISO_LLM_TIMEOUT_S", "240")),
        max_in_flight=_int("ISO_LLM_MAX_IN_FLIGHT", 72),
        generation_concurrency=_int("ISO_LLM_GEN_CONCURRENCY", 48),
        verification_concurrency=_int("ISO_LLM_VERIFY_CONCURRENCY", 24),
        max_queue=_int("ISO_LLM_MAX_QUEUE", 512),
        max_retries=_int("ISO_LLM_MAX_RETRIES", 3),
        enable_batching=bool(e.get("ISO_LLM_ENABLE_BATCHING")))


# ---------------------------------------------------------------------------
# The production client (OpenAI-compatible chat completions)
# ---------------------------------------------------------------------------

# A transport is a callable(url, data_bytes, headers, timeout) -> (status, body_text).
# The default uses urllib; tests inject a stub so no network is touched.
Transport = Callable[[str, bytes, dict[str, str], float], tuple[int, str]]


def _urllib_transport(url: str, data: bytes, headers: dict[str, str],
                      timeout: float) -> tuple[int, str]:
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - trusted internal endpoint
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:                            # 4xx / 5xx
        body = ""
        try:
            body = exc.read().decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            pass
        return exc.code, body
    except TimeoutError as exc:                                      # socket timeout
        raise TransportError("timeout", str(exc)) from exc
    except urllib.error.URLError as exc:
        reason = getattr(exc, "reason", exc)
        if isinstance(reason, TimeoutError):
            raise TransportError("timeout", str(reason)) from exc
        raise TransportError("connection_failure", str(reason)) from exc


class ProductionLLMClient:
    """An `AsyncLLMClient` that speaks the OpenAI-compatible chat protocol.

    `complete()` runs the (blocking) HTTP call in a worker thread via `asyncio.to_thread`, so
    the orchestrator's bounded concurrency governs true in-flight parallelism without a hard
    dependency on aiohttp/httpx. Swap in aiohttp by replacing `transport` if desired.
    """

    def __init__(self, config: EndpointConfig, *, transport: Optional[Transport] = None):
        if not config.endpoint_url:
            # Constructed but unusable until an endpoint is configured; fail only on use.
            pass
        self.config = config
        self._transport = transport or _urllib_transport

    def _headers(self) -> dict[str, str]:
        h = {"Content-Type": "application/json"}
        if self.config.api_key:
            h["Authorization"] = f"Bearer {self.config.api_key}"
        if self.config.extra_headers:
            h.update(self.config.extra_headers)
        return h

    def _payload(self, request: LLMRequest) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": self.config.model,
            "messages": [
                {"role": "system", "content": request.system_prompt},
                {"role": "user", "content": request.user_prompt},
            ],
            "temperature": self.config.temperature,
            "top_p": self.config.top_p,
            # per-request when the caller supplied one; the endpoint default otherwise
            "max_tokens": int(request.max_tokens or self.config.max_tokens),
            # deterministic id echoed for correlation; ignored by servers that don't read it
            "metadata": {"request_id": request.request_id,
                         "correlation_id": request.correlation_id, "kind": request.kind},
        }
        if self.config.seed is not None:
            body["seed"] = self.config.seed
        if self.config.request_json_output:
            body["response_format"] = {"type": "json_object"}
        return body

    def _call_blocking(self, request: LLMRequest) -> LLMResponse:
        if not self.config.endpoint_url:
            raise TransportError("connection_failure", "no endpoint configured (set ISO_LLM_ENDPOINT)")
        url = self.config.chat_completions_url()
        data = json.dumps(self._payload(request)).encode("utf-8")
        status, body = self._transport(url, data, self._headers(), self.config.timeout_s)
        if status == 429:
            raise TransportError("rate_limit_429", body[:200])
        if 500 <= status < 600:
            raise TransportError("server_5xx", f"{status}:{body[:200]}")
        if 400 <= status < 500:
            # Non-retryable transport failure (bad request / auth). NOT a semantic rejection.
            raise TransportError("client_4xx", f"{status}:{body[:200]}")
        if status != 200:
            raise TransportError("connection_failure", f"unexpected status {status}")
        try:
            obj = json.loads(body)
            choice = obj["choices"][0]
            message = choice["message"]
            content = message["content"]
        except (json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
            # A malformed/incomplete envelope is a transport-level problem (the response never
            # arrived intact); the JSON *inside* content is judged later by the processor.
            raise TransportError("connection_failure", f"malformed response envelope: {exc}") from exc
        # `reasoning_content` is what vLLM's --reasoning-parser puts the thinking in. Read
        # it so a run against a reasoning model can SAY that is what happened, rather than
        # reporting an unexplained empty answer.
        reasoning = message.get("reasoning_content") or message.get("reasoning") or ""
        usage = obj.get("usage") or {}
        return LLMResponse(
            request_id=request.request_id, unit_id=request.unit_id,
            raw_text=content if isinstance(content, str) else json.dumps(content),
            http_status=status,
            finish_reason=choice.get("finish_reason"),
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
            requested_max_tokens=int(request.max_tokens or self.config.max_tokens),
            reasoning_chars=len(reasoning) if isinstance(reasoning, str) else 0,
            reasoning_text=reasoning if isinstance(reasoning, str) else "")

    #: A DEDICATED thread pool, sized to the configured concurrency.
    #:
    #: `asyncio.to_thread` dispatches to the interpreter's DEFAULT executor, whose size is
    #: `min(32, os.cpu_count() + 4)`. On any machine with 28 or more cores that is exactly
    #: 32 — so a run configured for concurrency 50 issued 32 requests at a time and the
    #: other 18 semaphore permits bought nothing. The semaphore in `pass2_run.execute`
    #: says how many calls MAY be in flight; the thread pool decides how many CAN be, and
    #: the smaller of the two silently wins.
    _executor = None

    def _pool(self, want: int):
        import concurrent.futures
        if self._executor is None or getattr(self, "_pool_size", 0) < want:
            if self._executor is not None:
                self._executor.shutdown(wait=False)
            self._pool_size = max(1, want)
            self._executor = concurrent.futures.ThreadPoolExecutor(
                max_workers=self._pool_size,
                thread_name_prefix="phase2-llm")
        return self._executor

    async def complete(self, request: LLMRequest) -> LLMResponse:
        import asyncio
        loop = asyncio.get_running_loop()
        pool = self._pool(getattr(self.config, "max_in_flight", 0) or 8)
        return await loop.run_in_executor(pool, self._call_blocking, request)


def build_production_client(env: Optional[dict[str, str]] = None) -> ProductionLLMClient:
    return ProductionLLMClient(EndpointConfig.from_env(env))


# ---------------------------------------------------------------------------
# Persistent store — resumability across process restarts
# ---------------------------------------------------------------------------

class PersistentStore:
    """Disk-backed cache / verify-cache / checkpoint / audit for the Orchestrator.

    Load seeds the in-memory structures the Orchestrator mutates; `save` serializes them.
    Because the checkpoint is keyed by the request-specific cache key, a resumed run skips
    exactly the requests that already completed and re-issues nothing else.
    """

    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.cache: dict[str, dict[str, Any]] = {}
        self.verify_cache: dict[str, dict[str, Any]] = {}
        self.checkpoint: set[str] = set()
        self.audit: list[dict[str, Any]] = []
        self._lock = threading.Lock()

    # -- paths --
    @property
    def _cache_path(self) -> Path:
        return self.root / "phase2_llm_cache.json"

    @property
    def _verify_path(self) -> Path:
        return self.root / "phase2_llm_verify_cache.json"

    @property
    def _checkpoint_path(self) -> Path:
        return self.root / "phase2_llm_checkpoint.json"

    @property
    def _audit_path(self) -> Path:
        return self.root / "phase2_llm_audit.jsonl"

    def load(self) -> "PersistentStore":
        if self._cache_path.is_file():
            self.cache = json.loads(self._cache_path.read_text(encoding="utf-8"))
        if self._verify_path.is_file():
            self.verify_cache = json.loads(self._verify_path.read_text(encoding="utf-8"))
        if self._checkpoint_path.is_file():
            self.checkpoint = set(json.loads(self._checkpoint_path.read_text(encoding="utf-8")))
        if self._audit_path.is_file():
            self.audit = [json.loads(l) for l in self._audit_path.read_text(encoding="utf-8").splitlines() if l.strip()]
        return self

    def save(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        with self._lock:
            self._atomic_write(self._cache_path, json.dumps(self.cache, ensure_ascii=False))
            self._atomic_write(self._verify_path, json.dumps(self.verify_cache, ensure_ascii=False))
            self._atomic_write(self._checkpoint_path,
                               json.dumps(sorted(self.checkpoint), ensure_ascii=False))
            with self._audit_path.open("w", encoding="utf-8") as fh:
                for a in self.audit:
                    fh.write(json.dumps(a, ensure_ascii=False) + "\n")

    @staticmethod
    def _atomic_write(path: Path, text: str) -> None:
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(path)

    def flush_callback(self, every: int = 25) -> Callable[[str], None]:
        """Build an `on_checkpoint` callback for the Orchestrator that atomically flushes the
        cache/checkpoint/audit to disk every `every` accepted units (and can be called once
        more at the end). Crash-safe: a mid-run crash resumes from the last flushed checkpoint,
        re-issuing only the unflushed tail."""
        state = {"n": 0}

        def _cb(_ck: str) -> None:
            state["n"] += 1
            if every <= 1 or state["n"] % every == 0:
                self.save()

        return _cb


# ============================================================================
#  phase_2.p2core.pass2_transport
# ============================================================================
# The three transports behind ONE caller: ``mock``, ``file``, ``http``.
#
# There is deliberately no provider framework here. A transport's whole job is to turn a
# rendered prompt into a raw string; everything that decides what the string MEANS — schema,
# vocabulary, grounding, semantic validation, disposition, accounting — lives above it and
# is shared. That is what makes a Claude run and a later Qwen run comparable: the packets,
# the validators and the accounting are byte-identical and only the transport differs.
#
# * ``mock``  — scripted responses, for unit and adversarial tests (``FakeLLMClient``).
# * ``file``  — packets are written to disk and responses are read back from disk. This is
#   how a model that has no network route to this process answers: an operator (or another
#   agent) fills in the response files. A missing response is NOT an empty success; it is a
#   ``response_not_yet_provided`` transport error that the runner turns into
#   ``skipped_with_reason``.
# * ``http``  — the existing OpenAI-compatible client in ``production_endpoint``. Nothing
#   new is written for it, because a second HTTP client would be a second thing to keep
#   correct.
# ----------------------------------------------------------------------------

# A response file may be a bare JSON object (the model's answer) or an envelope carrying
# the answer plus operator notes. Both are accepted; the envelope form is what an agent
# writing many answers at once naturally produces.
RESPONSE_ENVELOPE_KEYS = ("response", "output", "answer")


class FileTransport:
    """Packets out, responses in — over a directory instead of a socket."""

    def __init__(self, packet_dir: str | Path, response_dir: str | Path, *,
                 model_id: str = "file-transport/unspecified") -> None:
        self.packet_dir = Path(packet_dir)
        self.response_dir = Path(response_dir)
        self.model_id = model_id
        self.packet_dir.mkdir(parents=True, exist_ok=True)
        self.response_dir.mkdir(parents=True, exist_ok=True)
        self.missing: list[str] = []

    def response_path(self, call_id: str) -> Path:
        return self.response_dir / f"{call_id}.json"

    def write_packet(self, call_id: str, payload: dict[str, Any]) -> Path:
        p = self.packet_dir / f"{call_id}.json"
        p.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
                     encoding="utf-8")
        return p

    async def complete(self, request: LLMRequest) -> LLMResponse:
        path = self.response_path(request.unit_id)
        if not path.is_file():
            self.missing.append(request.unit_id)
            # Deliberately NOT a retryable kind: retrying will not make a human or an
            # agent write the file any faster, and a retry loop here would hide the gap.
            raise TransportError("response_not_yet_provided", str(path.name))
        text = path.read_text(encoding="utf-8")
        return LLMResponse(request_id=request.request_id, unit_id=request.unit_id,
                           raw_text=_unwrap(text))


def _unwrap(text: str) -> str:
    """Accept either the bare answer or an envelope around it.

    Returns the ANSWER as a JSON string. A malformed file is returned unchanged so the
    schema validator reports a parsing failure rather than this layer swallowing it —
    a transport that repairs its own payload is a transport that hides model errors.
    """
    try:
        obj = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return text
    if isinstance(obj, dict):
        for key in RESPONSE_ENVELOPE_KEYS:
            if key in obj and isinstance(obj[key], (dict, list)):
                return json.dumps(obj[key], ensure_ascii=False)
    return json.dumps(obj, ensure_ascii=False)


def build_transport(mode: str, *, packet_dir: Optional[str | Path] = None,
                    response_dir: Optional[str | Path] = None,
                    behaviors: Optional[dict[str, Any]] = None,
                    endpoint: Optional[str] = None, model: Optional[str] = None,
                    env: Optional[dict[str, str]] = None, llm: Any = None):
    """One factory, three modes, no plug-in registry."""
    if mode == "mock":
        pass  # merged: same file
        return FakeLLMClient(behaviors or {})
    if mode == "file":
        if packet_dir is None or response_dir is None:
            raise ValueError("file transport needs packet_dir and response_dir")
        return FileTransport(packet_dir, response_dir,
                             model_id=model or "file-transport/unspecified")
    if mode == "http":
        pass  # merged: same file
        # The resolved Phase 2 settings are handed to the client DIRECTLY.
        #
        # They used to be marshalled into a dict of environment-variable names and read
        # back by `EndpointConfig.from_env`, under keys — `LLM_ENDPOINT_URL`,
        # `OPENAI_BASE_URL`, `LLM_MODEL` — that `from_env` does not read. It reads
        # `ISO_LLM_ENDPOINT` / `ISO_LLM_MODEL`. The configured endpoint was therefore
        # dropped on the floor: `endpoint_url` came out `""` and every request raised
        # `connection_failure: no endpoint configured`, while `model` silently fell back
        # to the default `qwen3-235b-thinking-fp8` — a different model from the one the
        # run declares. Two string literals apart, and nothing typed-checked the gap.
        # Passing the object removes the class of bug, not just this instance.
        cfg_obj = EndpointConfig.from_env(dict(env)) if env is not None \
            else EndpointConfig.from_env({})
        if llm is not None:
            cfg_obj = EndpointConfig(
                endpoint_url=str(getattr(llm, "endpoint", "") or "").rstrip("/"),
                model=str(getattr(llm, "model", "") or ""),
                api_key=cfg_obj.api_key,
                timeout_s=float(getattr(llm, "timeout_seconds", cfg_obj.timeout_s)),
                temperature=float(getattr(llm, "temperature", cfg_obj.temperature)),
                top_p=float(getattr(llm, "top_p", cfg_obj.top_p)),
                seed=getattr(llm, "seed", cfg_obj.seed),
                max_tokens=int(getattr(llm, "max_output_tokens", cfg_obj.max_tokens)),
                # so the client's own thread pool matches the executor's semaphore
                max_in_flight=int(getattr(llm, "concurrency", cfg_obj.max_in_flight)))
        if endpoint:
            cfg_obj.endpoint_url = endpoint.rstrip("/")
        if model:
            cfg_obj.model = model
        if not cfg_obj.endpoint_url:
            raise ValueError(
                "http transport needs an endpoint: set phase2.llm.endpoint in "
                "config.yaml, PHASE2_LLM_ENDPOINT, or --endpoint")
        if not cfg_obj.model:
            raise ValueError("http transport needs a model: set phase2.llm.model")
        return ProductionLLMClient(cfg_obj)
    raise ValueError(f"unknown transport mode {mode!r}; expected mock|file|http")


# ============================================================================
#  phase_2.p2core.pass2_dispositions
# ============================================================================
# One planned call, exactly one disposition — and ``planned == sum(dispositions)``.
#
# The failure this module exists to prevent is the quiet one: a request that timed out, a
# response that would not parse, or a unit that was never sent, all coming out the other end
# as "the model found nothing here". That reads as evidence of absence and it is not.
#
# So every planned call lands in exactly one of twelve states, the mapping from what
# happened to which state is written down in one place, and the accounting is an identity
# that a test can check rather than a table someone maintains by hand.
#
# Two distinctions worth stating because collapsing them destroys the experiment's meaning:
#
# * **``expected_abstention`` vs ``unexpected_abstention``.** A requirement Phase 1 has no
#   body for MUST produce an abstention; counting that as a model failure would make the
#   honest answer look like the broken one. An abstention on a packet with full evidence is
#   a different event and is counted differently.
# * **``grounding_failure`` vs ``quarantined``.** A quote that appears nowhere in the
#   authoritative evidence is a hallucination. A quote that appears only in the bounded
#   neighbouring context is a real span attributed to the wrong unit. Both are rejected;
#   they are not the same defect and they get fixed in different places.
# ----------------------------------------------------------------------------

# --- the abstention taxonomy -------------------------------------------------------
# "the model abstained" is not one event. Version 1 collapsed five different things into
# `unexpected_abstention`, which made a correct refusal on silent evidence look like the
# same failure as a refusal on evidence that plainly answers the question. These are
# SECONDARY labels: every call still carries exactly one terminal primary disposition, and
# these are reported in their own table rather than summed into it.
ABSTENTION_REASONS = (
    "supported_not_stated",          # the admissible source genuinely does not say
    "designed_absent",               # the case was built to contain no answer
    "answer_present_but_abstained",  # admissible evidence contains it; the model refused
    "insufficient_packet_evidence",  # the source may say it; this packet cannot establish it
    "unsupported_absence_claim",     # asserted absence without checking what was supplied
)

DISPOSITIONS = (
    "accepted",
    "accepted_partial",
    "expected_abstention",
    "unexpected_abstention",
    "parsing_failure",
    "schema_failure",
    "grounding_failure",
    "semantic_rejection",
    "quarantined",
    "transport_failure",
    "context_too_large",
    "blocked_oversized_input",
    "skipped_with_reason",
)

# Dispositions that carry usable extracted content into the enriched graph.
CONTRIBUTING = ("accepted", "accepted_partial")
# Dispositions in which the model behaved correctly, whether or not it produced content.
CORRECT_BEHAVIOUR = CONTRIBUTING + ("expected_abstention",)

DISPOSITION_MEANING = {
    "accepted": "schema-valid, fully grounded, semantically legal; content contributes",
    "accepted_partial": ("content contributes, but not all of it: some fields were "
                         "declared abstentions, or some items were withheld by "
                         "item-level validation, grounding or a semantic gate. The "
                         "withheld paths are recorded with their raw values; the "
                         "surviving siblings publish"),
    "expected_abstention": "abstained where the packet could not support an answer",
    "unexpected_abstention": "abstained on a packet that carried the needed evidence",
    "parsing_failure": (
        "no JSON could be read from the response. There is no answer to judge, so this "
        "is NOT a schema failure. `error_class` says which: `output_truncated_before_"
        "final_json` (generation hit the output budget — check `finish_reason` and "
        "`completion_tokens`), `empty_content` (nothing came back, typically a model "
        "that spent its whole budget in a reasoning channel), or `invalid_json`"),
    "schema_failure": "JSON parsed, and violated the closed schema or a vocabulary",
    "grounding_failure": "a quote or token absent from the authoritative evidence",
    "semantic_rejection": "well-formed and grounded, but the claim was judged unsupported",
    "quarantined": "grounded only in supporting context, or an ambiguous verdict",
    "transport_failure": "the request did not complete; NOT an empty extraction",
    "context_too_large": "the complete record exceeds the allowance; never called partially",
    "blocked_oversized_input": (
        "the rendered request exceeded the ceiling AND the source-type splitter could not "
        "produce a part that fits; the unit is counted here rather than truncated, "
        "omitted, or sent oversized"),
    "skipped_with_reason": "deliberately not called, with the reason recorded",
}


@dataclass
class CallRecord:
    """Everything the accounting has to preserve about one planned call."""
    call_id: str
    unit_id: str
    family: str
    family_version: str
    disposition: str
    # provenance of the request
    model_id: str = "unset"
    transport: str = "unset"
    prompt_id: Optional[str] = None
    request_digest: Optional[str] = None
    prompt_content_digest: Optional[str] = None
    # stratification, so accounting can be sliced without re-deriving it
    mode_tag: Optional[str] = None
    source_type: Optional[str] = None
    context_variant: str = "D"
    # size
    rendered_input_chars: int = 0
    estimated_input_tokens: int = 0
    packet_status: str = "ok"
    # evidence
    included_evidence_ids: dict[str, list[str]] = field(default_factory=dict)
    excluded_evidence_ids: list[str] = field(default_factory=list)
    #: The same exclusions with their reason, section and label retained.
    excluded_evidence: list[dict[str, Any]] = field(default_factory=list)
    # outcome detail
    error_class: Optional[str] = None
    retry_count: int = 0
    reason: Optional[str] = None
    #: Grounding violations ONLY — "the source does not say this".
    ungrounded: list[dict[str, Any]] = field(default_factory=list)
    #: Legality violations — "the claim is well-quoted but not admissible".
    semantic_violations: list[dict[str, Any]] = field(default_factory=list)
    #: Items dropped by item-level contract validation, with their raw value retained.
    schema_rejected_items: list[dict[str, Any]] = field(default_factory=list)
    supporting_context_derived: list[dict[str, Any]] = field(default_factory=list)
    abstained_categories: list[str] = field(default_factory=list)
    parsed: Optional[dict[str, Any]] = None
    notes: list[str] = field(default_factory=list)
    # SECONDARY dimension. Never summed into the primary disposition table.
    abstention_reason: Optional[str] = None

    # --- provenance that makes SEQUENTIAL model runs safe --------------------
    # Only one model can be deployed at a time, so the corpus is covered by several runs
    # under different models and different budgets. A record therefore has to say which
    # configuration produced it: without that, a later run cannot tell an accepted result
    # from THIS deployment apart from one produced under a budget or a model that has
    # since changed, and "reuse it" and "re-issue it" become guesses.
    config_digest: Optional[str] = None
    #: The `--families` selection the producing run was invoked under; "*" means all.
    run_selection: Optional[str] = None
    #: Wall-clock of the attempt that produced this record. NON-CANONICAL: diagnostics
    #: only, never an input to identity, and never read for semantics.
    recorded_at: Optional[str] = None
    #: What the endpoint said about how generation ended, when it said anything.
    finish_reason: Optional[str] = None
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    requested_max_tokens: Optional[int] = None
    #: Whether the endpoint returned a separate reasoning channel, and how big it was.
    #: A thinking model that spends its whole budget reasoning produces an empty
    #: `content` and a `length` finish reason, and those two facts are the difference
    #: between "the prompt is wrong" and "the output budget is too small".
    reasoning_returned: bool = False
    reasoning_chars: int = 0
    #: One entry per HTTP attempt, including the ones that failed and were retried.
    attempts: list[dict[str, Any]] = field(default_factory=list)
    #: The model's final `content`, verbatim. Dropped from `to_dict()` alongside `parsed`
    #: so records.jsonl stays compact; written in full to attempts.jsonl, which is where
    #: you go when you need to see what the model actually said.
    raw_content: str = ""

    def to_dict(self) -> dict[str, Any]:
        d = {k: v for k, v in self.__dict__.items()
             if k not in ("parsed", "raw_content")}
        d["has_parsed_output"] = self.parsed is not None
        return d


def classify(*, verdict_outcome: Optional[str], packet_status: str,
             transport_error: Optional[str] = None,
             skip_reason: Optional[str] = None,
             abstention_is_expected: bool = False,
             abstained_categories: Optional[list[str]] = None,
             ungrounded: Optional[list[dict[str, Any]]] = None,
             supporting_context_only: Optional[list[dict[str, Any]]] = None,
             surviving_fields: Optional[int] = None,
             surviving_required_fields: Optional[int] = None,
             withheld_items: int = 0) -> str:
    """The single mapping from what happened to which of the eleven states it is.

    Order matters and is deliberate: a call that was never made cannot be described by the
    shape of a response it does not have.

    ``surviving_fields`` makes the disposition a function of the ACCEPTED and REJECTED
    item counts rather than of the envelope. A response with one ungrounded mention and
    eight good fields is `accepted_partial`, not `grounding_failure`. Passing ``None``
    keeps the pre-Package-A all-or-nothing behaviour, which is what the replay of the old
    run needs in order to reproduce the original numbers for comparison.
    """
    if surviving_fields is not None and surviving_fields > 0 \
            and verdict_outcome in ("quarantine", "accepted", "abstention") \
            and not skip_reason and not transport_error \
            and packet_status != "context_too_large":
        # `accepted_partial` means REQUIRED output is valid and something optional is
        # missing or was withheld. It does not mean "some field or other survived".
        #
        # A response whose optional fields validate while every REQUIRED field is withheld
        # has produced claims and had none of the claims that matter survive — that is the
        # definition of `semantic_rejection`, and calling it `accepted_partial` would
        # publish a call that carries no required content under a name that says it does.
        if surviving_required_fields is not None and surviving_required_fields == 0:
            return "semantic_rejection"
        if ungrounded or supporting_context_only or withheld_items \
                or abstained_categories:
            return "accepted_partial"
        return "accepted"
    if skip_reason:
        return "skipped_with_reason"
    if packet_status == "context_too_large":
        return "context_too_large"
    if transport_error:
        # A response that was never provided is not a transport fault of the model's; it
        # is a run that has not finished. Either way it is not an empty extraction.
        return ("skipped_with_reason" if transport_error == "response_not_yet_provided"
                else "transport_failure")
    if verdict_outcome == "parsing_failure":
        # NOT a schema failure. A schema failure means the model answered and the answer
        # was the wrong shape; this means there is no answer to judge — no JSON was found
        # or JSON decoding failed. Collapsing the two reported 31 of a 37-call probe as
        # "schema_failure" with `parsed: null`, which points the reader at the response
        # contract when the actual cause was upstream of it: a reasoning block before the
        # JSON, an empty `content`, or generation cut off by the output budget. The
        # precise cause is in `error_class`; `finish_reason` and the usage counts are on
        # the record and in `attempts.jsonl`.
        return "parsing_failure"
    if verdict_outcome == "validation_failure":
        # JSON parsed and violates the response schema. This is the real schema failure.
        return "schema_failure"
    if verdict_outcome == "semantic_rejection":
        return "semantic_rejection"
    if verdict_outcome == "quarantine":
        # Both land in a quarantine verdict; they are different defects.
        if ungrounded:
            return "grounding_failure"
        if supporting_context_only:
            return "quarantined"
        return "quarantined"
    if verdict_outcome == "abstention":
        return "expected_abstention" if abstention_is_expected else "unexpected_abstention"
    if verdict_outcome == "accepted":
        return "accepted_partial" if abstained_categories else "accepted"
    return "skipped_with_reason"


def accounting(records: list[CallRecord]) -> dict[str, Any]:
    """``planned == sum(by_disposition)``, sliceable by family, mode and source type."""
    by: dict[str, int] = {d: 0 for d in DISPOSITIONS}
    by_family: dict[str, dict[str, int]] = {}
    by_mode: dict[str, dict[str, int]] = {}
    by_source: dict[str, dict[str, int]] = {}
    by_variant: dict[str, dict[str, int]] = {}
    unknown: list[str] = []
    for r in records:
        if r.disposition not in by:
            unknown.append(f"{r.call_id}:{r.disposition}")
            continue
        by[r.disposition] += 1
        for table, key in ((by_family, r.family), (by_mode, r.mode_tag or "unknown"),
                           (by_source, r.source_type or "unknown"),
                           (by_variant, r.context_variant)):
            table.setdefault(key, {d: 0 for d in DISPOSITIONS})[r.disposition] += 1
    planned = len(records)
    total = sum(by.values())
    abst = collections.Counter(r.abstention_reason for r in records
                               if r.abstention_reason)
    abst_by_family: dict[str, dict[str, int]] = {}
    for r in records:
        if r.abstention_reason:
            abst_by_family.setdefault(r.family, {}).setdefault(
                r.abstention_reason, 0)
            abst_by_family[r.family][r.abstention_reason] += 1
    return {
        "abstention_reasons": dict(sorted(abst.items())),
        "abstention_reasons_by_family": {k: dict(sorted(v.items()))
                                          for k, v in sorted(abst_by_family.items())},
        "abstention_reasons_are_a_secondary_dimension": (
            "these do NOT sum with the primary dispositions; a call carries exactly one "
            "terminal primary disposition and at most one abstention reason"),
        "planned": planned,
        "dispositions_total": total,
        "accounting_closes": planned == total and not unknown,
        "unknown_dispositions": unknown,
        "by_disposition": by,
        "by_family": {k: v for k, v in sorted(by_family.items())},
        "by_mode": {k: v for k, v in sorted(by_mode.items())},
        "by_source_type": {k: v for k, v in sorted(by_source.items())},
        "by_context_variant": {k: v for k, v in sorted(by_variant.items())},
        "disposition_meaning": DISPOSITION_MEANING,
        "note": ("a transport failure, a schema failure and a context-too-large record are "
                 "NOT empty successful extractions; they are counted apart from every "
                 "abstention, and an expected abstention is counted apart from an "
                 "unexpected one"),
    }


# ============================================================================
#  phase_2.p2core.pass2_run
# ============================================================================
# The single Pass 2 execution path: plan -> render -> call -> validate -> account.
#
# One function runs a family, and the transport is the only thing that changes between a
# mock unit test, a Claude run over files, and a Qwen run over HTTP. Everything downstream of
# the raw string — schema, controlled vocabulary, grounding, semantic checks, disposition,
# accounting — is shared, which is the only reason a Claude result and a later Qwen result
# are comparable at all.
#
# Why a small executor here rather than ``llm_async.Orchestrator``: that orchestrator belongs
# to the superseded pipeline (``enrich_pass1`` / ``resolve_pass2``), carries its own outcome
# vocabulary, and is retained only so its regression tests keep running. Mapping its outcomes
# into the twelve dispositions and back would be a second thing to keep correct. The
# transports, request/response types and error taxonomy ARE reused, so there is still one
# transport layer.
#
# Nothing here writes to the canonical Phase 2 output. An enrichment run produces its own
# directory; the deterministic graph is read-only input.
# ----------------------------------------------------------------------------

PASS2_RUNNER_VERSION = "phase-2-pass2-run/1.0.0"


@dataclass
class PlannedCall:
    call_id: str
    family: str
    unit_id: str
    packet: EvidencePacket
    rendered: Optional[RenderedPrompt] = None
    mode_tag: Optional[str] = None
    source_type: Optional[str] = None
    context_variant: str = "D"
    case: Optional[str] = None
    abstention_is_expected: bool = False
    skip_reason: Optional[str] = None
    expectation: dict[str, Any] = field(default_factory=dict)

    def packet_payload(self) -> dict[str, Any]:
        """What a response-generating context is allowed to see: the rendered packet, the
        instruction and the schema. No gold output, no validator, no prior answer, no
        statement of which relation or graph path is hoped for."""
        r = self.rendered
        assert r is not None, "plan_call must render before the packet is published"
        return {
            "call_id": self.call_id,
            "family": self.family,
            "family_version": r.version,
            "response_schema_id": r.schema_id,
            "packet_status": r.packet_status,
            "system": r.system,
            "user": r.user,
            "measurements": {k: r.measurements.get(k) for k in (
                "rendered_input_chars", "estimated_input_tokens",
                "input_token_allowance", "reserved_output_tokens",
                "over_rendered_input_budget")},
        }


def call_id_for(family: str, unit_id: str, variant: str) -> str:
    digest = hashlib.sha256(f"{family}|{unit_id}|{variant}".encode()).hexdigest()[:12]
    return f"{family}__{variant}__{digest}"


def plan_call(family_name: str, packet: EvidencePacket, *, variant: str = "D",
              mode_tag: Optional[str] = None, source_type: Optional[str] = None,
              case: Optional[str] = None,
              expectation: Optional[dict[str, Any]] = None,
              reserved_output_tokens: Optional[int] = None) -> PlannedCall:
    """Render one packet and decide, before any call, whether abstention is the correct
    answer for it.

    That decision is made from the PACKET, never from the response. Deciding afterwards
    would let a model's abstention define its own expectation.
    """
    fam = REGISTRY[family_name]
    call = PlannedCall(
        call_id=call_id_for(family_name, packet.unit_id, variant),
        family=family_name, unit_id=packet.unit_id, packet=packet,
        mode_tag=mode_tag, source_type=source_type, context_variant=variant,
        case=case, expectation=dict(expectation or {}))
    try:
        # The per-family output reservation, when the caller knows it. Passing it here is
        # what keeps the pilot's requests identical to the full run's: the reservation is
        # part of the rendered measurements and therefore of the request digest, so a
        # pilot rendered without it would not resume against a run rendered with it.
        call.rendered = render(fam, packet,
                               reserved_output_tokens=reserved_output_tokens)
    except Exception as exc:                      # noqa: BLE001 - recorded, never silent
        call.skip_reason = f"packet_could_not_be_rendered:{type(exc).__name__}:{exc}"
        return call
    status = call.rendered.packet_status
    call.abstention_is_expected = bool(
        status == "primary_evidence_empty"
        or (expectation or {}).get("abstention_is_correct")
        # A family may DECLARE that abstention is its normal outcome. `applicability_cue`
        # does, because it is only ever reached after every deterministic source was tried
        # and was silent. See `PromptFamilySpec.abstention_is_expected_by_default`.
        or getattr(fam, "abstention_is_expected_by_default", False)
        or not (packet.primary_text() or "").strip())

    # A VERIFICATION call with no primary evidence is not an abstention opportunity, it is
    # a wasted call with a predetermined answer. The verifier is being asked whether a
    # quote occurs verbatim in a passage it was never shown; the only honest verdict is
    # `insufficient`, which the accounting would then record as a rejected edge. That
    # turns a packet-construction failure into what looks like verifier strictness and
    # silently suppresses true edges. Skip it, and say why.
    if fam.kind == "verification" and not (packet.primary_text() or "").strip():
        call.skip_reason = (
            "verification_packet_has_no_source_passage: "
            + str(packet.metadata.get("source_passage_unresolved_reason")
                  or "primary evidence is empty"))
        return call
    if status == "context_too_large":
        # Declared, never called on a partial version.
        call.skip_reason = None
    return call


async def _complete(transport, call: PlannedCall, *, max_retries: int = 1
                    ) -> tuple[Optional[Any], Optional[str], int, list[dict[str, Any]]]:
    """Returns (response, transport_error_kind, retries_used, attempts).

    Minimal retry, and only for a genuinely transient transport kind. An LLM is never used
    to repair malformed semantic output — a bad answer is recorded as a bad answer.

    The whole `LLMResponse` comes back rather than just its text, because `finish_reason`
    and the usage counts are the difference between "answered badly" and "never finished
    answering". `attempts` records EVERY attempt including the failed ones, so a call that
    succeeded on its third try still says what happened on the first two.
    """
    r = call.rendered
    assert r is not None
    req = LLMRequest(unit_id=call.call_id, cache_key=r.request_digest,
                     system_prompt=r.system, user_prompt=r.user,
                     output_schema_version=r.schema_id, kind="generation",
                     max_tokens=r.measurements.get("requested_max_tokens"))
    retries = 0
    attempts: list[dict[str, Any]] = []
    while True:
        try:
            resp = await transport.complete(req)
            attempts.append({
                "attempt": retries, "outcome": "response",
                "http_status": getattr(resp, "http_status", None),
                "finish_reason": getattr(resp, "finish_reason", None),
                "prompt_tokens": getattr(resp, "prompt_tokens", None),
                "completion_tokens": getattr(resp, "completion_tokens", None),
                "requested_max_tokens": getattr(resp, "requested_max_tokens", None),
                "content_chars": len(resp.raw_text or ""),
                "reasoning_chars": getattr(resp, "reasoning_chars", 0),
            })
            return resp, None, retries, attempts
        except TransportError as exc:
            attempts.append({"attempt": retries, "outcome": "transport_error",
                             "kind": exc.kind, "detail": str(exc)[:400]})
            transient = exc.kind in ("timeout", "rate_limit_429", "server_5xx",
                                     "connection_failure")
            if not transient or retries >= max_retries:
                return None, exc.kind, retries, attempts
            retries += 1
            req.attempt = retries


def execute(calls: list[PlannedCall], transport, *, transport_mode: str,
            model_id: str = "unset", store: Any = None,
            concurrency: int = 8, max_retries: int = 1,
            on_record: Optional[Callable[[CallRecord], None]] = None
            ) -> list[CallRecord]:
    """Run every planned call and return one record per call. No call is dropped."""

    async def _run() -> list[CallRecord]:
        sem = asyncio.Semaphore(max(1, concurrency))
        out: list[Optional[CallRecord]] = [None] * len(calls)

        async def one(i: int, call: PlannedCall) -> None:
            async with sem:
                out[i] = await _execute_one(call, transport, transport_mode, model_id,
                                            store, max_retries)
                if on_record is not None:
                    on_record(out[i])                       # type: ignore[arg-type]

        await asyncio.gather(*(one(i, c) for i, c in enumerate(calls)))
        return [r for r in out if r is not None]

    return asyncio.run(_run())


async def _execute_one(call: PlannedCall, transport, transport_mode: str, model_id: str,
                       store: Any, max_retries: int) -> CallRecord:
    fam = REGISTRY[call.family]
    r = call.rendered
    rec = CallRecord(
        call_id=call.call_id, unit_id=call.unit_id, family=call.family,
        family_version=fam.version, disposition="skipped_with_reason",
        model_id=model_id, transport=transport_mode,
        mode_tag=call.mode_tag, source_type=call.source_type,
        context_variant=call.context_variant,
        prompt_id=r.prompt_id if r else None,
        request_digest=r.request_digest if r else None,
        prompt_content_digest=r.content_digest if r else None,
        rendered_input_chars=(r.measurements.get("rendered_input_chars", 0) if r else 0),
        estimated_input_tokens=(r.measurements.get("estimated_input_tokens", 0)
                                if r else 0),
        packet_status=(r.packet_status if r else "unrendered"),
        included_evidence_ids=(r.included_ids if r else {}),
        excluded_evidence_ids=([str(e.get("id")) for e in r.excluded] if r else []),
        # The id alone cannot answer "was this call short of context?". 1,800 records in
        # the Qwen run carried excluded ids and not one carried a reason, so the
        # insufficient-context hypothesis was permanently untestable offline. The id list
        # stays for every existing consumer; the full record is kept alongside it.
        excluded_evidence=([{"id": str(e.get("id")), "reason": e.get("reason"),
                             "section": e.get("section"), "label": e.get("label"),
                             "size_decision": e.get("size_decision")}
                            for e in r.excluded] if r else []),
        reason=call.skip_reason)

    if call.skip_reason or r is None:
        rec.disposition = "skipped_with_reason"
        return rec
    if r.packet_status == "context_too_large":
        rec.disposition = "context_too_large"
        rec.reason = r.measurements.get("context_too_large_reason")
        return rec

    resp, terr, retries, attempts = await _complete(transport, call,
                                                    max_retries=max_retries)
    rec.retry_count = retries
    rec.attempts = attempts
    if resp is None:
        rec.error_class = terr
        rec.disposition = classify(verdict_outcome=None, packet_status=r.packet_status,
                                   transport_error=terr)
        rec.reason = f"transport:{terr}"
        return rec

    raw = resp.raw_text
    rec.finish_reason = getattr(resp, "finish_reason", None)
    rec.prompt_tokens = getattr(resp, "prompt_tokens", None)
    rec.completion_tokens = getattr(resp, "completion_tokens", None)
    rec.requested_max_tokens = getattr(resp, "requested_max_tokens", None)
    rec.reasoning_chars = int(getattr(resp, "reasoning_chars", 0) or 0)
    rec.reasoning_returned = rec.reasoning_chars > 0
    rec.raw_content = raw or ""

    # The packet must be policy-applied for grounding to compare against exactly what was
    # sent; render() already did that in place, so this is the same object.
    verdict = validate_output(fam, raw, call.packet)
    extra = semantic_checks(fam, verdict, call.packet, store=store)
    # Grounding asks "does the source say it"; semantics asks "is the claim legal". They
    # were concatenated into one list, and the overlay then published
    # `grounded_in_primary_evidence = not ungrounded` — so a verbatim-quoted claim with an
    # illegal endpoint pair was recorded as ungrounded. Measured on the Qwen run: 433 of
    # 748 entries in that list were semantic, not grounding.
    rec.ungrounded = list(verdict.ungrounded)
    rec.semantic_violations = list(extra["violations"])
    rec.schema_rejected_items = list(getattr(verdict, "schema_rejected_items", []) or [])
    rec.supporting_context_derived = list(verdict.grounded_in_neighbour_only)
    rec.parsed = verdict.parsed
    rec.notes = list(verdict.notes) + extra["notes"]
    rec.error_class = verdict.error
    if verdict.outcome == "parsing_failure":
        # WHICH parsing failure. `invalid_json` on its own sends the reader to the prompt
        # contract; these three send them to the actual cause.
        if not (raw or "").strip():
            rec.error_class = ("empty_content_after_reasoning"
                               if rec.reasoning_returned else "empty_content")
        elif rec.finish_reason == "length":
            rec.error_class = "output_truncated_before_final_json"
        elif rec.reasoning_returned:
            rec.error_class = "invalid_json_after_reasoning"
        else:
            rec.error_class = "invalid_json"
    abstained = []
    if isinstance(verdict.parsed, dict):
        abstained = [str(a) for a in (verdict.parsed.get(fam.output.abstention_field)
                                       or [])]
    rec.abstained_categories = abstained

    outcome = verdict.outcome
    if extra["violations"] and outcome in ("accepted", "abstention"):
        # A response can be schema-valid and fully quote-grounded and still assert an
        # illegal endpoint pair, a state the FSM does not have, or a field the target row
        # does not own. Those are semantic rejections, not grounding failures.
        #
        # BUT ONLY WHEN NO REQUIRED CLAIM SURVIVES THEM.
        #
        # MEASURED REASON. This branch used to fire on the existence of any violation
        # anywhere in the response, and the `classify()` call below then passed
        # `surviving_fields=None`, which switches OFF the item-level salvage path
        # entirely. One illegal `relation_proposals[3]` therefore discarded a complete,
        # correctly-grounded `row_semantics` for the same table. Across the 9,231-call run
        # that cost 1,130 calls — 69.7% of all rejections — every one of which had
        # violations only in OPTIONAL fields.
        #
        # A rejection now means what the disposition vocabulary says it means: claims were
        # produced and no REQUIRED claim survived validation. If required content survived,
        # the invalid optional items are quarantined item-by-item and the call is
        # `accepted_partial`. Nothing about the validators is relaxed — the same items are
        # withheld from publication either way; only their blast radius changes.
        if verdict.surviving_required_fields > 0:
            rec.notes.append(
                f"semantic violation(s) confined to non-required fields; "
                f"{verdict.surviving_required_fields} required field(s) survived "
                f"({', '.join(verdict.surviving_required_names)}) and publish. "
                f"Withheld: {extra['violations'][0].get('reason')}")
        else:
            outcome = "semantic_rejection"
            rec.error_class = extra["violations"][0].get("reason")
    rec.abstention_reason = _abstention_reason(call, verdict, abstained, extra)
    rec.disposition = classify(
        verdict_outcome=outcome, packet_status=r.packet_status,
        abstention_is_expected=call.abstention_is_expected,
        abstained_categories=abstained,
        ungrounded=verdict.ungrounded + [v for v in extra["violations"]
                                          if v.get("class") == "grounding"],
        supporting_context_only=verdict.grounded_in_neighbour_only,
        surviving_fields=(None if outcome == "semantic_rejection"
                          else verdict.surviving_fields),
        surviving_required_fields=(None if outcome == "semantic_rejection"
                                   else verdict.surviving_required_fields),
        withheld_items=(len(verdict.ungrounded)
                        + len(verdict.grounded_in_neighbour_only)
                        + len(verdict.schema_rejected_items)))
    return rec


def _abstention_reason(call, verdict, abstained, extra):
    """Classify WHY, from the packet and the response — never from an assumption.

    Version 1 collapsed five different events into `unexpected_abstention`, so a correct
    refusal on genuinely silent evidence counted the same as a refusal on evidence that
    plainly answers the question. Order matters here: a case DESIGNED to have no answer is
    designed that way whatever the model does, and a packet that cannot establish an answer
    is a packet defect rather than a model refusal.
    """
    if not abstained and verdict.outcome != "abstention":
        return None
    if call.abstention_is_expected:
        return "designed_absent"
    pkt = call.packet
    if pkt.status == "primary_evidence_empty" or not (pkt.primary_text() or "").strip():
        return "insufficient_packet_evidence"
    if verdict.ungrounded or extra["violations"]:
        return "unsupported_absence_claim"
    body = ((pkt.primary_text() or "") + "\n" + pkt.linked_text()).lower()
    cues = {"allowed_values": ('"', "one of", "enumerat"),
            "condition_of_presence": ("if ", "when ", "conditional"),
            "unit": ("watt", "ampere", "volt", "second", "%"),
            "absence_semantics": ("omitted", "not present", "absent"),
            "trigger": ("after ", "upon ", "when "),
            "preconditions": ("if ", "provided that", "as long as"),
            "timing_constraints": ("timeout", "expire", "within ")}
    for cat in abstained:
        for cue in cues.get(str(cat), ()):
            if cue in body:
                return "answer_present_but_abstained"
    return "supported_not_stated"


def write_run(root: str | Path, *, calls: list[PlannedCall], records: list[CallRecord],
              lineage: dict[str, Any]) -> dict[str, Any]:
    """Write packets, per-call validations and the accounting. Canonical output untouched."""
    root = Path(root)
    (root / "packets").mkdir(parents=True, exist_ok=True)
    (root / "validations").mkdir(parents=True, exist_ok=True)
    by_id = {c.call_id: c for c in calls}
    for call in calls:
        if call.rendered is not None:
            (root / "packets" / f"{call.call_id}.json").write_text(
                json.dumps(call.packet_payload(), ensure_ascii=False, indent=1) + "\n",
                encoding="utf-8")
    for rec in records:
        call = by_id.get(rec.call_id)
        payload = dict(rec.to_dict())
        payload["case"] = call.case if call else None
        payload["abstention_was_expected"] = bool(call.abstention_is_expected
                                                  if call else False)
        (root / "validations" / f"{rec.call_id}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    acct = accounting(records)
    summary = {"lineage": lineage, "runner_version": PASS2_RUNNER_VERSION,
               "accounting": acct}
    (root / "accounting.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return summary


# ============================================================================
#  phase_2.p2core.pass2_overlay
# ============================================================================
# The accepted overlay, the quarantine and the conflict record — one writer, one policy.
#
# WHY THIS EXISTS
# ---------------
# Before this module the Pass-2 executor produced per-call validation records and an
# accounting table, and stopped. There was nowhere for an accepted claim to go, so nothing
# could deduplicate compatible claims, nothing could detect that two records contradicted
# each other, and "accepted" existed only as a count. A family whose output has no
# destination has, in practice, not run.
#
# WHAT AN OVERLAY IS
# ------------------
# It is an ADDITIVE layer over the frozen deterministic graph. Nothing here writes into
# `phase2_output/`; the canonical Pass-1 artifacts are read-only input. Every accepted row
# carries the source unit, the family, the call id, the packet part id, the model id, the
# prompt version and the verbatim evidence it was grounded on — so any published value can
# be walked back to the exact request that produced it.
#
# THREE DESTINATIONS, AND THE RULE THAT SEPARATES THEM
# ----------------------------------------------------
# * ``accepted_overlay.jsonl`` — grounded, schema-valid, semantically legal, and not in
#   conflict with any other record for the same subject.
# * ``quarantine.jsonl`` — grounded only in bounded neighbouring context, ungrounded,
#   schema-rejected, semantically rejected, or verifier-rejected. Retained in full: a
#   rejected claim is data about the pipeline, not garbage.
# * ``conflicts.jsonl`` — two records that assert incompatible values for one subject.
#   BOTH are kept, cross-linked, and the subject is excluded from the accepted overlay.
#
# Context-only evidence never overrides primary-grounded evidence: a claim whose support is
# `grounded_in_neighbour_only` is quarantined before the merge, so it cannot even enter the
# comparison that decides an accepted value.
#
# WHAT CHANGED, AND WHY (Package A)
# ---------------------------------
# 1. **Publishable fields are derived from the contract**, not from a hand-maintained dict.
#    The old `CLAIM_SUBJECTS` dropped 23 declared schema fields across the 8 families and
#    named 5 keys present in no schema. See `OutputContract.publishable_fields`.
# 2. **Acceptance is per field and per item, not per envelope.** A violation names a path
#    (`guards[0].quote`); only that path is withheld. Measured on the Qwen run: 3,032
#    atomic values sat inside 777 envelope-rejected calls, and for 135 of the 183
#    single-item grounding failures the offending item was in a field the old publication
#    layer dropped anyway — the two defects compounded.
# 3. **Grounding and semantic violations are separated.** `rec.ungrounded` carried both, and
#    `grounded_in_primary_evidence` was computed as `not rec.ungrounded`, so a perfectly
#    quoted claim with an illegal endpoint type was published as *ungrounded*. Measured:
#    433 of 748 violation entries in the Qwen run are semantic, not grounding.
# 4. **A generated edge publishes only when its independent verifier verdict is positive**,
#    joined on the full edge identity `src|relation|dst`. The verify wave previously ran,
#    was recorded, and had no effect on which edges were accepted: 6 rejected edges were
#    published.
# 5. **Reconciliation keys include the owner identity.** Keyed on the source unit alone, 254
#    verify verdicts collapsed onto 126 subjects and manufactured 8 "conflicts" between
#    unrelated edges of the same requirement.
# ----------------------------------------------------------------------------

OVERLAY_VERSION = "phase2-overlay/2.0.0"

#: A violation reason is either about whether the SOURCE SAYS IT (grounding) or about
#: whether the CLAIM IS LEGAL (semantic). Collapsing the two is how an edge with an
#: illegal endpoint type came to be reported as an ungrounded quote — and, because
#: `_quarantine_class` tested `ungrounded` first, how it was then filed under
#: "quote absent from authoritative evidence".
GROUNDING_REASONS = frozenset({
    "token_not_present_in_authoritative_evidence",
    "quote_not_verbatim_in_authoritative_evidence",
    "grounded_only_in_derived_context_which_cannot_ground",
    "quote_is_a_bare_requirement_id",
})
SEMANTIC_REASON_CLASSES = {
    "illegal_endpoint_types_for_this_relation": "endpoint_type_violation",
    "dst_is_not_in_the_candidate_list": "candidate_resolution_violation",
    "dst_is_not_in_the_supplied_candidate_list": "candidate_resolution_violation",
    "dst_is_not_a_node_in_this_graph": "candidate_resolution_violation",
    "src_is_supplied_by_the_caller_and_was_changed": "candidate_resolution_violation",
    "id_absent_from_the_supplied_stage_record": "candidate_resolution_violation",
    "modality_not_attested_by_a_modal_token_in_the_unit_body": "modality_violation",
    "generated_number_absent_from_primary_evidence": "numeric_grounding_violation",
}

#: Verdicts under which a proposed relation may be published.
POSITIVE_SUPPORT = frozenset({"explicit", "implicit"})

_PATH_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)(?:\[(\d+)\])?")


def publishable_fields(family: str) -> tuple[str, ...]:
    """The contract's own field set. One source of truth, shared with prompt and parser."""
    spec = REGISTRY.get(family)
    return spec.output.publishable_fields() if spec else ()


def classify_violations(rec: CallRecord) -> dict[str, list[dict[str, Any]]]:
    """Split a record's violation entries into their real classes.

    Records written before this change carry both kinds in `ungrounded`; records written
    after it carry them pre-separated. Classifying by REASON works for both, which is what
    lets the corrected publication layer replay the old run without re-running it.
    """
    out: dict[str, list[dict[str, Any]]] = {
        "grounding_violation": [], "semantic_violation": [],
        "endpoint_type_violation": [], "candidate_resolution_violation": [],
        "modality_violation": [], "numeric_grounding_violation": [],
        "context_only": list(rec.supporting_context_derived or []),
    }
    for entry in (rec.ungrounded or []):
        reason = str((entry or {}).get("reason") or "")
        # The SEMANTIC reasons are a known closed set, emitted by `pass2_semantics`.
        # Anything else found in `ungrounded` is a grounding failure, including an entry
        # with no reason at all: that list is the grounding list, and defaulting an
        # unlabelled entry to "semantic" would silently relabel the very failures this
        # separation exists to count. Either way the claim is withheld; only the class,
        # and therefore the coverage report, differs.
        cls = SEMANTIC_REASON_CLASSES.get(reason)
        if cls is None and reason not in GROUNDING_REASONS and reason:
            cls = "semantic_violation"      # a named reason we do not recognise
        if cls is None:
            out["grounding_violation"].append(entry)
        else:
            out[cls].append(entry)
            if cls != "semantic_violation":
                out["semantic_violation"].append(entry)
    # explicitly separated violations, when the producing run recorded them that way
    for entry in (getattr(rec, "semantic_violations", None) or []):
        if entry not in out["semantic_violation"]:
            out["semantic_violation"].append(entry)
            out[SEMANTIC_REASON_CLASSES.get(str(entry.get("reason") or ""),
                                            "semantic_violation")].append(entry)
    return out


def _withheld_paths(entries: Iterable[dict[str, Any]]
                    ) -> dict[str, tuple[bool, set[int]]]:
    """field -> (whole field withheld?, item indices withheld).

    `guards[0].quote` withholds item 0 of `guards`. `referenced_states` withholds the
    field. This is the whole mechanism by which a sibling survives its neighbour.
    """
    out: dict[str, tuple[bool, set[int]]] = {}
    for entry in entries:
        m = _PATH_RE.match(str((entry or {}).get("field") or ""))
        if not m:
            continue
        name, idx = m.group(1), m.group(2)
        whole, idxs = out.get(name, (False, set()))
        if idx is None:
            out[name] = (True, idxs)
        else:
            idxs.add(int(idx))
            out[name] = (whole, idxs)
    return out


def _evidence_of(rec: CallRecord) -> list[dict[str, Any]]:
    """Whatever the validator kept as the grounded span, plus the ids that locate it."""
    parsed = rec.parsed if isinstance(rec.parsed, dict) else {}
    quotes: list[dict[str, Any]] = []
    for key in ("evidence", "evidence_quote", "quote", "quotes", "source_quote"):
        v = parsed.get(key)
        if isinstance(v, str) and v.strip():
            quotes.append({"quote": v})
        elif isinstance(v, list):
            quotes.extend({"quote": q} for q in v if isinstance(q, str) and q.strip())
        elif isinstance(v, dict):
            quotes.append(v)
    primary_ids = (rec.included_evidence_ids or {}).get("primary_evidence") or []
    return [{**q, "primary_evidence_ids": list(primary_ids)} for q in quotes] or [
        {"quote": None, "primary_evidence_ids": list(primary_ids),
         "note": "family output carries no separate quote field; grounding was checked "
                 "by the family validator against the primary evidence"}]


def claims_from_record(rec: CallRecord, *, part_meta: Optional[dict[str, Any]] = None
                       ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """One parsed response -> (publishable claim rows, withheld item rows).

    ``part_meta`` carries the packet-part identity when the unit was split, so a claim
    from part 2 of 3 is attributable to its part and its span, not just to the unit.
    """
    if not isinstance(rec.parsed, dict):
        return [], []
    part_meta = dict(part_meta or {})
    abstained = set(rec.abstained_categories or [])
    evidence = _evidence_of(rec)
    classes = classify_violations(rec)
    # Grounding failures and context-only support both withhold; a semantic violation
    # withholds too, but is counted and reported under its own class.
    withheld = _withheld_paths(classes["grounding_violation"] + classes["context_only"]
                               + classes["semantic_violation"])
    grounded = not classes["grounding_violation"]

    base = {
        "overlay_version": OVERLAY_VERSION,
        "unit_id": rec.unit_id,
        "source_unit_id": part_meta.get("source_unit_id", rec.unit_id),
        "family": rec.family, "family_version": rec.family_version,
        "call_id": rec.call_id,
        "part_id": part_meta.get("part_id"),
        "part_index": part_meta.get("part_index"),
        "part_count": part_meta.get("part_count"),
        "packet_id": rec.prompt_id,
        "request_digest": rec.request_digest,
        "model_id": rec.model_id, "transport": rec.transport,
        "source_type": rec.source_type, "mode_tag": rec.mode_tag,
        "disposition": rec.disposition,
        # `owner_name` / `owner_node_id` are the canonical field-owner keys and are
        # carried through packet construction, validation, overlay evidence and the
        # accepted output unchanged. A parallel owner-key convention is what made an
        # earlier build attribute a constraint to the wrong message — and, for
        # `relation_verify`, what merged five unrelated edges' verdicts into one claim.
        "owner_name": part_meta.get("owner_name"),
        "owner_node_id": part_meta.get("owner_node_id") or _owner_for(rec),
        "section_id": part_meta.get("section_id"),
        "clause_path": part_meta.get("clause_path"),
        "evidence": evidence,
        "grounded_in_primary_evidence": grounded,
        "supporting_context_derived": list(classes["context_only"]),
    }

    rows: list[dict[str, Any]] = []
    held: list[dict[str, Any]] = []
    for subject in publishable_fields(rec.family):
        if subject in abstained or subject not in rec.parsed:
            continue
        value = rec.parsed[subject]
        if value is None or value == [] or value == "":
            continue
        whole, bad_idx = withheld.get(subject, (False, set()))
        if whole:
            held.append({**base, "field": subject, "value": value,
                         "withheld_reason": "field_named_in_a_violation"})
            continue
        if bad_idx and isinstance(value, list):
            kept = [v for i, v in enumerate(value) if i not in bad_idx]
            dropped = [v for i, v in enumerate(value) if i in bad_idx]
            held.append({**base, "field": subject, "value": dropped,
                         "withheld_reason": "item_named_in_a_violation"})
            if not kept:
                continue
            value = kept
        elif bad_idx:
            held.append({**base, "field": subject, "value": value,
                         "withheld_reason": "item_named_in_a_violation"})
            continue
        rows.append({**base, "field": subject, "value": value})
    return rows, held


def _owner_for(rec: CallRecord) -> Optional[str]:
    """The identity a claim is ABOUT, when it is not the source unit.

    For `relation_verify` the packet's unit id IS the edge triple `src|relation|dst`, and
    that — not the generating requirement — is what two verdicts could disagree about.
    """
    if rec.family == "relation_verify" and rec.unit_id and "|" in rec.unit_id:
        return rec.unit_id
    return None


def partition_records(records: Iterable[CallRecord],
                      part_meta_by_call: Optional[dict[str, dict[str, Any]]] = None
                      ) -> dict[str, Any]:
    """Split every terminal record into overlay candidates and quarantine rows.

    A record contributes whatever survives item-level validation. It is no longer
    all-or-nothing: a call with one ungrounded mention publishes its other fields and
    quarantines that one, with the reason attached to the item rather than the envelope.
    """
    part_meta_by_call = dict(part_meta_by_call or {})
    candidates: list[dict[str, Any]] = []
    quarantine: list[dict[str, Any]] = []
    withheld_items: list[dict[str, Any]] = []
    for rec in records:
        meta = part_meta_by_call.get(rec.call_id, {})
        classes = classify_violations(rec)
        rows, held = ([], [])
        if rec.disposition in CONTRIBUTING or (
                isinstance(rec.parsed, dict)
                and rec.disposition in ("quarantined", "grounding_failure",
                                        "semantic_rejection", "unexpected_abstention")):
            rows, held = claims_from_record(rec, part_meta=meta)
        candidates.extend(rows)
        withheld_items.extend(held)
        if rows and not held:
            continue
        quarantine.append({
            "overlay_version": OVERLAY_VERSION,
            "call_id": rec.call_id, "unit_id": rec.unit_id,
            "source_unit_id": meta.get("source_unit_id", rec.unit_id),
            "part_id": meta.get("part_id"),
            "family": rec.family, "family_version": rec.family_version,
            "disposition": rec.disposition, "error_class": rec.error_class,
            "reason": rec.reason,
            "abstention_reason": rec.abstention_reason,
            "abstained_categories": list(rec.abstained_categories or []),
            "grounding_violations": classes["grounding_violation"],
            "semantic_violations": classes["semantic_violation"],
            "endpoint_type_violations": classes["endpoint_type_violation"],
            "candidate_resolution_violations": classes["candidate_resolution_violation"],
            "modality_violations": classes["modality_violation"],
            "numeric_grounding_violations": classes["numeric_grounding_violation"],
            "schema_rejected_items": list(getattr(rec, "schema_rejected_items", []) or []),
            "supporting_context_derived": classes["context_only"],
            "withheld_items": [h for h in held if h["call_id"] == rec.call_id],
            "published_field_count": len(rows),
            "packet_status": rec.packet_status,
            "model_id": rec.model_id, "transport": rec.transport,
            "parsed_present": rec.parsed is not None,
            "parsed": rec.parsed if isinstance(rec.parsed, dict) else None,
            "quarantine_class": _quarantine_class(rec, classes),
        })
    return {"candidates": candidates, "quarantine": quarantine,
            "withheld_items": withheld_items}


def _quarantine_class(rec: CallRecord,
                      classes: Optional[dict[str, list]] = None) -> str:
    """Order matters. The semantic branch is tested BEFORE the grounding branch.

    Reversed — as it was — every semantically illegal claim was filed under
    "ungrounded_quote_absent_from_authoritative_evidence", because semantic violations
    were being appended to `rec.ungrounded`.
    """
    classes = classes or classify_violations(rec)
    if classes["semantic_violation"] or rec.disposition == "semantic_rejection":
        return "semantically_illegal_claim"
    if classes["grounding_violation"]:
        return "ungrounded_quote_absent_from_authoritative_evidence"
    if classes["context_only"]:
        return "grounded_only_in_bounded_neighbouring_context"
    if getattr(rec, "schema_rejected_items", None):
        return "schema_or_vocabulary_violation_item_level"
    if rec.disposition == "schema_failure":
        return "schema_or_vocabulary_violation"
    if rec.disposition == "parsing_failure":
        # Kept distinct from the schema class in the quarantine reason too: the reader of
        # a quarantine report needs to know whether the model answered wrongly or did not
        # answer at all, and only one of those is fixed by editing a contract.
        return f"no_json_in_response:{rec.error_class or 'invalid_json'}"
    if rec.disposition in ("expected_abstention", "unexpected_abstention"):
        return "abstention_no_content_to_publish"
    if rec.disposition == "transport_failure":
        return "request_did_not_complete_not_an_empty_extraction"
    if rec.disposition == "context_too_large":
        return "record_exceeds_the_allowance_never_called_partially"
    return rec.disposition


def collect_verdicts(records: Iterable[CallRecord]) -> dict[str, dict[str, Any]]:
    """edge identity -> the independent verifier's judgement of that exact edge."""
    out: dict[str, dict[str, Any]] = {}
    for rec in records:
        if rec.family != "relation_verify" or not isinstance(rec.parsed, dict):
            continue
        if not rec.unit_id or "|" not in rec.unit_id:
            continue
        out[rec.unit_id] = {
            "support_status": rec.parsed.get("support_status"),
            "direction_ok": rec.parsed.get("direction_ok"),
            "endpoint_types_ok": rec.parsed.get("endpoint_types_ok"),
            "reason": rec.parsed.get("reason"),
            "verify_call_id": rec.call_id,
            "verify_disposition": rec.disposition,
        }
    return out


def _edge_identity(e: dict[str, Any]) -> str:
    return f"{e.get('src')}|{e.get('relation')}|{e.get('dst')}"


def apply_verdicts(edges: list[dict[str, Any]], verdicts: dict[str, dict[str, Any]]
                   ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Publish only what an independent verifier positively confirmed.

    An edge with no verdict is NOT published. The verify wave exists precisely so that a
    generated relation is never self-certified; treating "unverified" as "fine" would
    reinstate that, quietly.
    """
    published: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    for e in edges:
        ident = _edge_identity(e)
        v = verdicts.get(ident)
        if v is None:
            rejected.append({**e, "verdict": None,
                             "rejected_because": "no_independent_verifier_verdict"})
            continue
        reasons = []
        if v.get("support_status") not in POSITIVE_SUPPORT:
            reasons.append(f"support_status={v.get('support_status')}")
        if v.get("direction_ok") is False:
            reasons.append("direction_ok=false")
        if v.get("endpoint_types_ok") is False:
            reasons.append("endpoint_types_ok=false")
        if reasons:
            rejected.append({**e, "verdict": v,
                             "rejected_because": "; ".join(reasons)})
            continue
        published.append({**e, "verdict": v})
    return published, rejected


RELATION_PUBLICATION_INVARIANT = (
    "verified positive relation identities == publication_ready == rows in "
    "accepted_edges.jsonl == FGH effective_relations. Four names for one set. They are "
    "all reported so a disagreement is visible rather than averaged away.")


def _edge_identity_of(e: dict[str, Any]) -> str:
    """The stable identity of one edge, whichever producer shaped it."""
    for key in ("edge_identity", "identity", "edge_id"):
        if e.get(key):
            return str(e[key])
    return "|".join(str(e.get(k) or "") for k in ("src", "relation", "dst"))


def build_overlay(records: Iterable[CallRecord],
                  part_meta_by_call: Optional[dict[str, dict[str, Any]]] = None,
                  verified_relations: Optional[Iterable[dict[str, Any]]] = None,
                  ) -> dict[str, Any]:
    """Partition, reconcile, verify and merge. Returns the destinations plus the stats.

    ``verified_relations`` — THE FIX FOR A MEASURED ACCOUNTING DEFECT.

    This function harvested edges from exactly one place: accepted `relation_generate`
    claims whose field is `edges`. In the completed 9,231-call run `relation_generate`
    produced **zero** accepted claims — 507 `expected_abstention` and 13
    `semantic_rejection` — so `edges_in` was empty and every downstream number followed
    it to zero:

        overlay.edges_proposed            0
        overlay.edges_verified_positive   0
        accepted_edges.jsonl              0 rows
        relations.publication_ready       0

    while the SAME verification wave had 109 accepted verdicts and FGH published 109
    `effective_relations`. All 6,021 proposals had come from the eight semantic families'
    `relation_proposals` field, which `proposals_from_response` handles and which this
    function had no knowledge of. The earlier repair unified the VALIDATION path for both
    proposal sources and left the OVERLAY path reading only the legacy one.

    Passing the verified identities in closes the invariant stated in
    `RELATION_PUBLICATION_INVARIANT`: what the verifier accepted, what the overlay
    publishes, what `accepted_edges.jsonl` holds and what FGH calls
    `effective_relations` are one set counted four times, and any disagreement is now
    reported rather than silently averaged to zero.
    """
    records = list(records)
    split = partition_records(records, part_meta_by_call)
    # The owner identity is part of the subject. Without it, every verdict on every edge
    # of one requirement is arbitrated as though it were the same claim.
    rec = reconcile_part_claims(split["candidates"],
                                subject_keys=("source_unit_id", "family", "field",
                                              "owner_node_id"),
                                value_keys=("value",))
    edges_in: list[dict[str, Any]] = []
    for claim in rec["accepted"]:
        if claim["family"] != "relation_generate" or claim["field"] != "edges":
            continue
        for e in (claim["value"] if isinstance(claim["value"], list) else []):
            if not isinstance(e, dict):
                continue
            edges_in.append({**e, "call_id": claim.get("call_id"),
                             "part_id": claim.get("part_id"),
                             "unit_id": claim.get("source_unit_id"),
                             "evidence": claim.get("evidence")})
    merged = merge_edge_support(edges_in)
    verdicts = collect_verdicts(records)
    published_edges, rejected_edges = apply_verdicts(merged["edges"], verdicts)

    # The semantic families' verified proposals. Already carry a positive independent
    # verdict on the full edge identity — `verification_queue` -> `relation_verify` ->
    # §4.6 fail-closed — so they are appended, never re-arbitrated here. Re-running
    # `apply_verdicts` over them would demand a `relation_generate`-shaped verdict record
    # that a `relation_proposals` edge never had.
    supplied = [dict(e) for e in (verified_relations or [])]
    seen = {_edge_identity_of(e) for e in published_edges}
    from_semantic_families = [e for e in supplied if _edge_identity_of(e) not in seen]
    published_edges = list(published_edges) + from_semantic_families

    return {
        "accepted": rec["accepted"],
        "quarantine": split["quarantine"] + rec["conflicts"],
        "conflicts": rec["conflicts"],
        "withheld_items": split["withheld_items"],
        "edges": {**merged, "edges": published_edges},
        "rejected_edges": rejected_edges,
        "stats": {
            "overlay_version": OVERLAY_VERSION,
            "records_in": len(records),
            "overlay_candidates": len(split["candidates"]),
            "withheld_items": len(split["withheld_items"]),
            "accepted_claims": rec["accepted_claims"],
            "compatible_claims_merged": rec["compatible_claims_merged"],
            "conflicting_claims": rec["conflicting_claims"],
            "conflicting_subjects": rec["conflicting_subjects"],
            "quarantined_records": len(split["quarantine"]),
            "quarantined_total": len(split["quarantine"]) + rec["conflicting_claims"],
            "unique_edges": merged["unique_edges"],
            "duplicate_edges_merged": merged["duplicate_edges_merged"],
            "edges_proposed": len(merged["edges"]) + len(from_semantic_families),
            "edges_from_relation_generate": len(merged["edges"]),
            "edges_from_semantic_family_proposals": len(from_semantic_families),
            "edges_verified_positive": len(published_edges),
            "edges_rejected_by_verifier": len(rejected_edges),
            "verdicts_available": len(verdicts),
            "policy": ("publishable fields come from the family's own output contract; "
                       "acceptance is per field and per item, so a violation withholds "
                       "the path it names and not its siblings; grounding and semantic "
                       "violations are counted separately; a generated relation "
                       "publishes only on a positive independent verdict joined on the "
                       "full edge identity; contradictory records never reach the "
                       "accepted overlay"),
        },
    }


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> int:
    """Whole lines only. A partially written line is a corrupt artifact, so each row is
    serialised completely before it is written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
            n += 1
    return n


def write_overlay(root: str | Path, overlay: dict[str, Any]) -> dict[str, Any]:
    root = Path(root)
    counts = {
        "accepted_overlay.jsonl": write_jsonl(root / "accepted_overlay.jsonl",
                                              overlay["accepted"]),
        "quarantine.jsonl": write_jsonl(root / "quarantine.jsonl",
                                        overlay["quarantine"]),
        "conflicts.jsonl": write_jsonl(root / "conflicts.jsonl", overlay["conflicts"]),
        "accepted_edges.jsonl": write_jsonl(root / "accepted_edges.jsonl",
                                            overlay["edges"]["edges"]),
        "rejected_edges.jsonl": write_jsonl(root / "rejected_edges.jsonl",
                                            overlay.get("rejected_edges") or []),
        "withheld_items.jsonl": write_jsonl(root / "withheld_items.jsonl",
                                            overlay.get("withheld_items") or []),
    }
    summary = {**overlay["stats"], "files": counts}
    (root / "overlay_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
        encoding="utf-8")
    return summary
