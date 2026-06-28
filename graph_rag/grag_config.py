"""Project-wide configuration for the graph_rag pipeline.

A single ``config.yaml`` (auto-discovered from the working dir upward) holds the
stable, non-secret settings for every phase; ``.env`` holds secrets. Each phase
imports this module instead of hardcoding its own loader.

Resolution precedence for any value:

    CLI flag  >  environment (.env)  >  config.yaml  >  hardcoded default

Path values that live in ``config.yaml`` are resolved relative to the config
file's own directory, so the pipeline behaves the same no matter where you run
it from. Path values passed on the CLI are left as-is (resolved against the
current working directory by the caller), matching normal shell expectations.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional

try:
    import yaml  # type: ignore
except Exception:  # pragma: no cover
    yaml = None
try:
    from dotenv import load_dotenv, find_dotenv  # type: ignore
except Exception:  # pragma: no cover
    load_dotenv = find_dotenv = None  # type: ignore

CONFIG_NAMES = ("config.yaml", "config.yml")


def load_env() -> None:
    """Load .env (secrets) into os.environ. No-op if python-dotenv is absent."""
    if load_dotenv is not None:
        load_dotenv(find_dotenv(usecwd=True) or None)


def find_config(explicit: Optional[Path] = None) -> Optional[Path]:
    """Return the config path: the explicit one if given, else the nearest
    config.yaml searching the cwd and its parents. None if nothing is found."""
    if explicit is not None:
        p = Path(explicit)
        if not p.is_file():
            raise FileNotFoundError(f"config file not found: {p}")
        return p
    here = Path.cwd()
    for d in (here, *here.parents):
        for name in CONFIG_NAMES:
            cand = d / name
            if cand.is_file():
                return cand
    return None


def load_config(explicit: Optional[Path] = None) -> dict[str, Any]:
    """Load and return the config mapping (or {} when none is found)."""
    path = find_config(explicit)
    if path is None:
        return {}
    if yaml is None:
        raise RuntimeError(f"config file {path} found but PyYAML is not installed "
                           "(pip install pyyaml).")
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ValueError(f"config root must be a mapping, got {type(data).__name__}")
    data["_config_path"] = str(Path(path).resolve())
    return data


def section(cfg: dict[str, Any], name: str) -> dict[str, Any]:
    """Return a named top-level section as a dict ({} if missing/not a mapping)."""
    v = cfg.get(name)
    return v if isinstance(v, dict) else {}


def config_dir(cfg: dict[str, Any]) -> Path:
    """Directory the loaded config.yaml lives in (cwd if none was loaded)."""
    cp = cfg.get("_config_path")
    return Path(cp).parent if cp else Path.cwd()


def resolve_path(cfg: dict[str, Any], value: Any) -> Optional[Path]:
    """Resolve a config-sourced path: absolute stays, relative joins the config
    dir. Returns None for a None/empty value."""
    if value in (None, ""):
        return None
    p = Path(value)
    return p if p.is_absolute() else (config_dir(cfg) / p)


def pick(cli_val: Any, env_key: Optional[str], cfg_val: Any, default: Any = None) -> Any:
    """Resolve one setting by precedence: CLI > env > config > default.
    A CLI value counts as 'set' only when not None, so configurable argparse
    flags should default to None to let lower tiers take over."""
    if cli_val is not None:
        return cli_val
    if env_key:
        env_val = os.environ.get(env_key)
        if env_val not in (None, ""):
            return env_val
    if cfg_val is not None:
        return cfg_val
    return default
