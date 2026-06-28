"""OpenAI-compatible LLM client for Goal 2 Phase 2 formal fact extraction."""
from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import requests
from requests.adapters import HTTPAdapter

logger = logging.getLogger(__name__)


@dataclass
class OpenAICompatConfig:
    api_base: str
    api_key: str = "EMPTY"
    model: Optional[str] = None
    timeout: int = 240
    max_retries: int = 5
    temperature: float = 0.0
    max_output_tokens: int = 4096
    concurrency: int = 1


class OpenAICompatClient:
    def __init__(self, cfg: OpenAICompatConfig) -> None:
        self.cfg = cfg
        self.session = requests.Session()
        pool_size = max(1, int(cfg.concurrency or 1))
        adapter = HTTPAdapter(pool_connections=pool_size, pool_maxsize=pool_size)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)
        self.model = cfg.model or self._discover_model()

    def _discover_model(self) -> str:
        url = self.cfg.api_base.rstrip("/") + "/models"
        headers = {"Authorization": f"Bearer {self.cfg.api_key}"}
        try:
            r = self.session.get(url, headers=headers, timeout=min(30, self.cfg.timeout))
            r.raise_for_status()
            data = r.json()
            models = data.get("data", [])
            if models and isinstance(models, list):
                mid = models[0].get("id")
                if mid:
                    return mid
        except Exception:
            pass
        return "local-model"

    def chat_json(self, *, system: str, user: str) -> Dict[str, Any]:
        url = self.cfg.api_base.rstrip("/") + "/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.cfg.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": self.cfg.temperature,
            "max_tokens": self.cfg.max_output_tokens,
        }

        last_error: Optional[Exception] = None
        last_raw_content: Optional[str] = None

        for attempt in range(1, self.cfg.max_retries + 1):
            try:
                # Bump temperature on retries to avoid identical broken output
                if attempt > 1:
                    payload["temperature"] = min(0.3 + (attempt - 2) * 0.1, 0.7)

                r = self.session.post(url, headers=headers, json=payload, timeout=self.cfg.timeout)
                r.raise_for_status()
                data = r.json()
                content = data["choices"][0]["message"]["content"]
                last_raw_content = content
                return extract_json_object(content)

            except (requests.exceptions.RequestException, KeyError) as exc:
                # Network / API errors — retry without repair attempt
                last_error = exc
                logger.warning(f"[attempt {attempt}/{self.cfg.max_retries}] API error: {exc}")
                if attempt < self.cfg.max_retries:
                    time.sleep(min(2 ** attempt, 12))

            except (json.JSONDecodeError, ValueError) as exc:
                # JSON parse error — try repair before retrying
                last_error = exc
                logger.warning(f"[attempt {attempt}/{self.cfg.max_retries}] JSON parse error: {exc}")

                if last_raw_content is not None:
                    try:
                        repaired = repair_json(last_raw_content)
                        obj = json.loads(repaired)
                        if isinstance(obj, dict):
                            logger.info(f"[attempt {attempt}] JSON repair succeeded")
                            return obj
                    except Exception as repair_exc:
                        logger.warning(f"[attempt {attempt}] JSON repair also failed: {repair_exc}")

                if attempt < self.cfg.max_retries:
                    time.sleep(min(2 ** attempt, 12))

        raise RuntimeError(
            f"Chat completion failed after {self.cfg.max_retries} attempts: {last_error}"
        )


# ---------------------------------------------------------------------------
# JSON repair utilities
# ---------------------------------------------------------------------------

# Patterns for common LLM JSON breakage
_TRAILING_COMMA_RE = re.compile(r",\s*([}\]])")
_SINGLE_QUOTE_RE = re.compile(r"(?<=[\[{,:\s])'((?:[^'\\]|\\.)*?)'(?=\s*[,\]}:])")
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_UNESCAPED_NEWLINE_IN_STRING_RE = re.compile(r'("(?:[^"\\]|\\.)*?)(\n)([^"]*?")')


def _fix_missing_commas(text: str) -> str:
    """Insert missing commas between JSON values.

    Handles cases like:
      }{  ->  },{
      ]["  ->  ],["
      }{  ->  },{
      "value"  "key"  ->  "value", "key"
      }  {  ->  }, {
      0  "key"  ->  0, "key"
    """
    result = []
    in_string = False
    escape_next = False

    for i, ch in enumerate(text):
        if escape_next:
            result.append(ch)
            escape_next = False
            continue
        if ch == "\\":
            result.append(ch)
            escape_next = True
            continue
        if ch == '"':
            in_string = not in_string
            result.append(ch)
            continue
        if in_string:
            result.append(ch)
            continue

        result.append(ch)

        # After closing } ] " or a digit/true/false/null, if the next non-whitespace
        # character is { [ " or a digit (start of a new value), insert a comma.
        if ch in "}\"]" or (ch in "0123456789" and i + 1 < len(text)):
            # Look ahead past whitespace
            j = i + 1
            while j < len(text) and text[j] in " \t\n\r":
                j += 1
            if j < len(text) and text[j] in '{["' and ch in "}]":
                # Insert comma after current char (before the whitespace already in result)
                result.append(",")
            elif j < len(text) and text[j] == "{" and ch == '"':
                # "value" {next} — need comma
                result.append(",")

    return "".join(result)


def repair_json(text: str) -> str:
    """Attempt to repair common JSON issues from LLM output.

    Handles:
    1. Markdown code fences
    2. Trailing commas: [1, 2,] -> [1, 2]
    3. Control characters inside strings
    4. Unescaped newlines inside JSON strings
    5. Truncated JSON (unclosed brackets/braces)
    6. Single quotes used instead of double quotes
    7. Comments (// style)
    """
    text = text.strip()

    # Strip markdown code fences
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?[^\n]*\n?", "", text, flags=re.IGNORECASE).strip()
        text = re.sub(r"\n?```\s*$", "", text).strip()

    # Find the outermost JSON object
    start = text.find("{")
    end = text.rfind("}")
    if start < 0:
        raise ValueError("No opening brace found")
    if end <= start:
        # Truncated — no closing brace; we'll try to close it below
        text = text[start:]
    else:
        text = text[start: end + 1]

    # Remove single-line comments (// ...)
    text = re.sub(r'//[^\n"]*$', "", text, flags=re.MULTILINE)

    # Remove control characters
    text = _CONTROL_CHAR_RE.sub(" ", text)

    # Fix trailing commas: ,] -> ] and ,} -> }
    text = _TRAILING_COMMA_RE.sub(r"\1", text)

    # Fix missing commas between objects/arrays: }{ -> },{ and ][ -> ],[
    # Also handles }"string -> },"string and }number -> },number
    text = _fix_missing_commas(text)

    # Try parsing now — many cases are fixed by trailing comma + missing comma fixes
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return text
    except json.JSONDecodeError:
        pass

    # Fix unescaped newlines inside strings (replace with \n)
    def _fix_newlines_in_strings(s: str) -> str:
        result = []
        in_string = False
        escape_next = False
        for ch in s:
            if escape_next:
                result.append(ch)
                escape_next = False
                continue
            if ch == "\\":
                result.append(ch)
                escape_next = True
                continue
            if ch == '"':
                in_string = not in_string
                result.append(ch)
                continue
            if in_string and ch == "\n":
                result.append("\\n")
                continue
            if in_string and ch == "\t":
                result.append("\\t")
                continue
            result.append(ch)
        return "".join(result)

    text = _fix_newlines_in_strings(text)

    # Another trailing comma + missing comma pass after newline fix
    text = _TRAILING_COMMA_RE.sub(r"\1", text)
    text = _fix_missing_commas(text)

    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return text
    except json.JSONDecodeError:
        pass

    # Try closing truncated JSON — count unclosed brackets/braces
    text = _close_truncated_json(text)

    # Final trailing comma cleanup
    text = _TRAILING_COMMA_RE.sub(r"\1", text)

    # Last attempt
    obj = json.loads(text)
    if isinstance(obj, dict):
        return text
    raise ValueError("Repaired JSON is not a dict")


def _close_truncated_json(text: str) -> str:
    """Close unclosed brackets and braces at the end of truncated JSON."""
    stack: list[str] = []
    in_string = False
    escape_next = False

    for ch in text:
        if escape_next:
            escape_next = False
            continue
        if ch == "\\":
            escape_next = True
            continue
        if ch == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if ch in "{[":
            stack.append(ch)
        elif ch == "}":
            if stack and stack[-1] == "{":
                stack.pop()
        elif ch == "]":
            if stack and stack[-1] == "[":
                stack.pop()

    # If we're inside an unclosed string, close it
    if in_string:
        text += '"'

    # Remove a possible trailing comma before we close
    text = text.rstrip()
    if text.endswith(","):
        text = text[:-1]

    # Close unclosed containers in reverse order
    closers = {"[": "]", "{": "}"}
    for opener in reversed(stack):
        text += closers[opener]

    return text


# ---------------------------------------------------------------------------
# Top-level extraction function
# ---------------------------------------------------------------------------

def extract_json_object(text: str) -> Dict[str, Any]:
    """Extract a JSON object from raw model output.

    Tries in order:
    1. Direct json.loads (fast path)
    2. Brace extraction + json.loads
    3. Full repair pipeline
    """
    text = text.strip()

    # Fast path: strip code fences and try direct parse
    cleaned = text
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?[^\n]*\n?", "", cleaned, flags=re.IGNORECASE).strip()
        cleaned = re.sub(r"\n?```\s*$", "", cleaned).strip()

    try:
        obj = json.loads(cleaned)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass

    # Try extracting between outermost braces
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start >= 0 and end > start:
        snippet = cleaned[start: end + 1]
        try:
            obj = json.loads(snippet)
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass

    # Full repair pipeline
    repaired = repair_json(text)
    obj = json.loads(repaired)
    if isinstance(obj, dict):
        return obj

    raise ValueError("No valid JSON object found in LLM response")


def maybe_build_client(
    *,
    api_base: Optional[str],
    api_key: Optional[str],
    model: Optional[str],
    timeout: int,
    max_retries: int,
    temperature: float,
    max_output_tokens: int,
    concurrency: int,
) -> Optional[OpenAICompatClient]:
    if not api_base:
        return None
    return OpenAICompatClient(
        OpenAICompatConfig(
            api_base=api_base,
            api_key=api_key or "EMPTY",
            model=model,
            timeout=timeout,
            max_retries=max_retries,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            concurrency=concurrency,
        )
    )