"""
common/config.py — the ONE place every phase loads configuration from.

Usage (from any phase script):
    from common.config import load_config
    cfg = load_config()
    req_path = cfg.path("goal1_inputs.files.requirements")   # absolute, verified-resolvable
    out_dir  = cfg.ensure_dir("outputs.input_dir")           # absolute, created if missing

Design rules:
- config.yaml is the single source of truth (the "hub"). This module only resolves
  it; it adds no policy of its own.
- All relative paths in config.yaml are resolved against `project_root`.
- `project_root` = parent of the model_checker/ directory that holds config.yaml,
  unless the env var ISO_PROJECT_ROOT overrides it.
- Fail-closed: asking for a missing config key raises immediately.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError as e:  # pragma: no cover
    raise SystemExit(
        "PyYAML is required. Install with: pip install pyyaml"
    ) from e

_MODEL_CHECKER_DIR = Path(__file__).resolve().parent.parent  # .../model_checker
_DEFAULT_CONFIG = _MODEL_CHECKER_DIR / "config.yaml"


class Config:
    """Thin, fail-closed wrapper around the parsed config.yaml."""

    def __init__(self, data: dict, project_root: Path, config_path: Path):
        self._data = data
        self.project_root = project_root
        self.config_path = config_path

    # ---- raw access -------------------------------------------------------
    def get(self, dotted_key: str, default: Any = "__RAISE__") -> Any:
        """Fetch a value by dotted key, e.g. 'goal1_inputs.files.requirements'."""
        node: Any = self._data
        for part in dotted_key.split("."):
            if not isinstance(node, dict) or part not in node:
                if default == "__RAISE__":
                    raise KeyError(f"config.yaml missing key: '{dotted_key}'")
                return default
            node = node[part]
        return node

    # ---- path resolution --------------------------------------------------
    def path(self, dotted_key: str) -> Path:
        """Resolve a path-valued config key to an absolute Path (not checked for existence)."""
        rel = self.get(dotted_key)
        if not isinstance(rel, str):
            raise TypeError(f"config key '{dotted_key}' is not a path string: {rel!r}")
        return (self.project_root / rel).resolve()

    def require_file(self, dotted_key: str) -> Path:
        """Resolve a path key AND assert the file exists and is non-empty. Fail-closed."""
        p = self.path(dotted_key)
        if not p.is_file():
            raise FileNotFoundError(f"[{dotted_key}] required input file not found: {p}")
        if p.stat().st_size == 0:
            raise ValueError(f"[{dotted_key}] required input file is empty: {p}")
        return p

    def ensure_dir(self, dotted_key: str) -> Path:
        """Resolve a directory key and create it (and parents) if missing."""
        d = self.path(dotted_key)
        d.mkdir(parents=True, exist_ok=True)
        return d


def load_config(config_path: str | os.PathLike | None = None) -> Config:
    path = Path(config_path).resolve() if config_path else _DEFAULT_CONFIG
    if not path.is_file():
        raise FileNotFoundError(f"config.yaml not found at: {path}")

    with open(path, "r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}

    env_root = os.environ.get("ISO_PROJECT_ROOT")
    project_root = Path(env_root).resolve() if env_root else _MODEL_CHECKER_DIR.parent

    return Config(data=data, project_root=project_root, config_path=path)


if __name__ == "__main__":
    # Smoke test: print resolved key paths and whether each input exists.
    cfg = load_config()
    print(f"project_root = {cfg.project_root}")
    print(f"config_path  = {cfg.config_path}")
    for key in [
        "goal1_inputs.files.sections",
        "goal1_inputs.files.edges",
        "goal1_inputs.files.tables",
        "goal1_inputs.files.figures",
        "goal1_inputs.files.requirements",
        "goal1_inputs.files.fsm.AC",
        "goal1_inputs.files.fsm.DC",
        "goal1_inputs.files.fsm.WPT",
        "goal1_inputs.files.fsm.ACDP",
    ]:
        p = cfg.path(key)
        print(f"  {'OK ' if p.is_file() else 'MISS'} {key} -> {p}")
