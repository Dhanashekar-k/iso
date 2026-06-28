#!/usr/bin/env python3
"""DEPRECATED - superseded by phase_3.build_index (local-first).

The old server-only Qdrant builder has been replaced by `build_index.py`, which
defaults to a local embedded Qdrant + a locally loaded embedder and keeps the
server endpoint as an optional backend. Use:

    python -m phase_3.build_index

This shim forwards to it so old commands don't silently do nothing.
"""
from __future__ import annotations

from phase_3.build_index import main

if __name__ == "__main__":
    print("[deprecated] phase_3.build_qdrant -> use phase_3.build_index", flush=True)
    main()
