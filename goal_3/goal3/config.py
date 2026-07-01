"""Configuration loader for Goal 3.

Resolves settings by precedence: ENV > config.yaml > hardcoded default. Secrets
(API keys) and the served endpoint URL come ONLY from the environment. Paths in
config.yaml resolve relative to the config file's own directory so the pipeline
behaves the same regardless of the working directory.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    import yaml  # type: ignore
except Exception as exc:  # pragma: no cover
    raise RuntimeError("PyYAML is required (pip install pyyaml)") from exc

try:
    from dotenv import load_dotenv, find_dotenv  # type: ignore
except Exception:  # pragma: no cover
    load_dotenv = find_dotenv = None  # type: ignore


_DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "config.yaml"


def load_env() -> None:
    """Load .env into os.environ (no-op if python-dotenv is absent). Searches the
    cwd and parents; the repo-root .env (which holds TAVILY_API_KEY etc.) is the
    usual target."""
    if load_dotenv is not None:
        load_dotenv(find_dotenv(usecwd=True) or None)


def load_config(path: Optional[Path] = None) -> Dict[str, Any]:
    cfg_path = Path(path) if path else _DEFAULT_CONFIG
    if not cfg_path.is_file():
        raise FileNotFoundError(f"Goal 3 config not found: {cfg_path}")
    data = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ValueError("config root must be a mapping")
    data["_config_path"] = str(cfg_path.resolve())
    return data


def config_dir(cfg: Dict[str, Any]) -> Path:
    cp = cfg.get("_config_path")
    return Path(cp).parent if cp else Path.cwd()


def resolve_path(cfg: Dict[str, Any], value: Any) -> Optional[Path]:
    if value in (None, ""):
        return None
    p = Path(str(value)).expanduser()
    return p if p.is_absolute() else (config_dir(cfg) / p)


def section(cfg: Dict[str, Any], name: str) -> Dict[str, Any]:
    v = cfg.get(name)
    return v if isinstance(v, dict) else {}


def _env_first(*names: str) -> Optional[str]:
    """Return the first non-empty env var among names."""
    for n in names:
        if not n:
            continue
        v = os.environ.get(n)
        if v not in (None, ""):
            return v.strip()
    return None


@dataclass
class LLMSettings:
    """Resolved LLM endpoint settings for Goal 3's own reasoning nodes."""
    base_url: str
    model: str
    api_key: str
    temperature: float
    max_tokens: int
    timeout: int
    max_retries: int
    use_response_format: bool
    concurrency: int

    @property
    def configured(self) -> bool:
        """True when an endpoint + model are available to actually call the LLM."""
        return bool(self.base_url) and bool(self.model)


def resolve_llm_settings(cfg: Dict[str, Any]) -> LLMSettings:
    """Resolve the LLM endpoint from env (preferred) then config.yaml.

    Env var NAMES are themselves configurable in config.yaml (llm.*_env), with
    OPENAI_* as a secondary fallback so this shares the project's existing .env.
    """
    llm = section(cfg, "llm")
    base_env = str(llm.get("base_url_env", "LLM_BASE_URL"))
    key_env = str(llm.get("api_key_env", "LLM_API_KEY"))
    model_env = str(llm.get("model_env", "LLM_MODEL"))

    base_url = _env_first(base_env, "OPENAI_API_BASE") or str(llm.get("base_url", "") or "")
    model = _env_first(model_env, "OPENAI_MODEL") or str(llm.get("model", "") or "")
    api_key = _env_first(key_env, "OPENAI_API_KEY") or "EMPTY"

    concurrency = int(llm.get("concurrency", 1))
    concurrency = max(1, min(concurrency, 8))  # clamp; this pipeline favors quality

    return LLMSettings(
        base_url=base_url.rstrip("/"),
        model=model,
        api_key=api_key,
        temperature=float(llm.get("temperature", 0.3)),
        max_tokens=int(llm.get("max_tokens", 8192)),
        timeout=int(llm.get("timeout", 600)),
        max_retries=int(llm.get("max_retries", 3)),
        use_response_format=bool(llm.get("use_response_format", True)),
        concurrency=concurrency,
    )


def supported_modes(cfg: Dict[str, Any]) -> List[str]:
    pl = section(cfg, "planner")
    modes = pl.get("supported_modes") or ["AC", "DC", "WPT", "ACDP"]
    return [str(m).upper() for m in modes]
