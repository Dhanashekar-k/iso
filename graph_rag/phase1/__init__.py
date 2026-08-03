"""Phase 1 — deterministic structural build over the stitched ISO markdown.

    python -m phase1

Phase 1 owns document structure and is authoritative for it. Phase 2 consumes
`phase1_output/`; it never re-parses the markdown, and there is no second parser.
"""
from .pipeline import MarkdownPhase1Builder  # noqa: F401

SCHEMA_VERSION = "phase1-v4"
