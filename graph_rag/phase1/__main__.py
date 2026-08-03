"""`python -m phase1` — the complete Phase 1 pipeline, start to finish.

There are no separate commands for its internal steps. One invocation tokenises the
markdown, assigns sections, builds every typed record, derives the canonical source-unit
layer, computes the gates, writes the streams and the knowledge base, digests the result
by reading it back from disk, and installs it with a single os.rename.

Every path comes from `config.yaml` unless overridden on the command line.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional, Sequence

import settings
from .pipeline import MarkdownPhase1Builder


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m phase1",
        description="Phase 1 structural build over a single stitched markdown spec.")
    p.add_argument("--config", type=Path, default=None,
                   help="config.yaml to read (default: config.yaml).")
    p.add_argument("--input", type=Path, default=None,
                   help="The single stitched .md file. Overrides phase1.input.")
    p.add_argument("--output-root", type=Path, default=None,
                   help="Directory for Phase 1 outputs. Overrides phase1.output_root.")
    p.add_argument("--kb-output", type=Path, default=None,
                   help="Optional explicit knowledge_base.json path.")
    p.add_argument("--no-section-text", action="store_true",
                   help="Skip reconstructed section_text in knowledge_base.json.")
    p.add_argument("--no-gate", action="store_true",
                   help="Do not exit non-zero when critical validation gates fail.")
    p.add_argument("--on-existing", choices=("archive", "replace", "fail"),
                   default="archive",
                   help="What to do when the output directory already holds a build. "
                        "archive (default): rename it to <output_root>.previous and keep "
                        "it. replace: delete it. fail: refuse to install.")
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parser().parse_args(argv)
    cfg = settings.load_config(args.config)
    p1 = settings.section(cfg, "phase1")

    args.input = (args.input.resolve() if args.input is not None
                  else settings.resolve_path(cfg, p1.get("input")))
    args.output_root = (args.output_root.resolve() if args.output_root is not None
                        else settings.resolve_path(cfg, p1.get("output_root")))
    args.no_section_text = args.no_section_text or bool(p1.get("no_section_text"))

    missing = [n for n, v in (("input", args.input),
                              ("output_root", args.output_root)) if v is None]
    if missing:
        raise SystemExit(
            f"[P1] missing required path(s): {', '.join(missing)} "
            f"(set them in config.yaml under phase1, or pass "
            f"--{missing[0].replace('_', '-')}).")

    manifest = MarkdownPhase1Builder(args).run()
    print(json.dumps(manifest["stats"], indent=2))
    print(f"schema_version={manifest['schema_version']}  (frozen)")
    print(f"build_id={manifest['lineage']['build_id']}")
    print(f"artifact_set_digest={manifest['artifact_set_digest']}")
    print(f"validation_passed={manifest.get('validation_passed')}")
    install = (manifest.get("execution") or {}).get("install") or {}
    if install.get("archived_to"):
        print(f"previous build archived to {install['archived_to']} (not deleted)")
    elif install.get("replaced"):
        print(f"replaced previous build {install['replaced'].get('build_id')}")
    print(f"Wrote outputs to {Path(args.output_root).resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
