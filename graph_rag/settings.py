"""The ONE config.yaml loader.

There used to be two — `grag_config.py` for Phase 1 and a private copy inside Phase 2's
config resolver — with two `CONFIG_NAMES` tuples, two `find_config` implementations that
searched different places, and two yaml parsers. Two copies of a discovery rule are two
chances to load a different file, which is the same defect class as two copies of a
vocabulary. This is the surviving one; it is Phase 2's behaviour, because Phase 2's was
the one that also falls back to the repository root when the working directory is
elsewhere.

A path written in config.yaml resolves against the CONFIG FILE's directory. A path given
on the command line resolves against the working directory. That difference is
deliberate: a config file should behave the same no matter where you run it from, and a
shell argument should behave the way a shell argument normally does.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional

CONFIG_NAMES = ("config.yaml", "config.yml")

#: The repository root (this file lives in it).
REPO_ROOT = Path(__file__).resolve().parent

#: The repository's config. The DEFAULT is this file and nothing else.
PACKAGE_CONFIG = Path(__file__).resolve().parent / "config.yaml"


def find_config(explicit: Optional[str | Path] = None) -> Optional[Path]:
    """The config file to use: `--config` if given, else `config.yaml`.

    There is deliberately NO search of the working directory and its parents. Both
    previous loaders walked upward from the cwd, which means that running these
    commands from a checkout that still contains the pre-consolidation
    `config.yaml` would silently load THAT file — a 250-key config whose Phase 1
    and Phase 2 paths point at the old output directories. Picking up a
    same-named file with different semantics is the exact defect the
    consolidation exists to remove, so the default is one fixed path.
    """
    if explicit:
        p = Path(explicit)
        if not p.is_file():
            raise FileNotFoundError(f"config file not found: {p}")
        return p.resolve()
    if PACKAGE_CONFIG.is_file():
        return PACKAGE_CONFIG
    return None


def load_yaml(path: Path) -> dict[str, Any]:
    text = Path(path).read_text(encoding="utf-8")
    try:
        import yaml  # noqa: PLC0415
    except ImportError:  # pragma: no cover - yaml is in requirements.txt
        raise RuntimeError(
            "PyYAML is required to read config.yaml. Install it, or pass every setting "
            "on the command line.")
    data = yaml.safe_load(text) or {}
    if not isinstance(data, dict):
        raise ValueError(f"config root must be a mapping, got {type(data).__name__}")
    return data


def load_config(explicit: Optional[str | Path] = None) -> dict[str, Any]:
    """The raw config mapping, with `_config_path` recorded. `{}` if none was found."""
    path = find_config(explicit)
    if path is None:
        return {}
    data = load_yaml(path)
    data["_config_path"] = str(path)
    return data


def section(cfg: dict[str, Any], name: str) -> dict[str, Any]:
    v = cfg.get(name)
    return v if isinstance(v, dict) else {}


def config_dir(cfg: dict[str, Any]) -> Path:
    cp = cfg.get("_config_path")
    return Path(cp).parent if cp else Path.cwd()


def resolve_path(cfg: dict[str, Any], value: Any) -> Optional[Path]:
    """A config-sourced path: absolute stays, relative joins the config file's dir."""
    if value in (None, ""):
        return None
    p = Path(value)
    return p if p.is_absolute() else (config_dir(cfg) / p)


def pick(cli_val: Any, env_key: Optional[str], cfg_val: Any, default: Any = None) -> Any:
    """CLI > env > config > default. A CLI value counts as set only when not None,
    so a configurable argparse flag must default to None."""
    if cli_val is not None:
        return cli_val
    if env_key:
        env_val = os.environ.get(env_key)
        if env_val not in (None, ""):
            return env_val
    if cfg_val is not None:
        return cfg_val
    return default
