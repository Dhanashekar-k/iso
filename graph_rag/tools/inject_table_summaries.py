#!/usr/bin/env python3
"""One-time: fold model-generated table summaries INTO the <table> tag.

Mirrors the figure convention (`<figure id="Figure N — caption"> ... </figure>`):
the summary and caption live inside the element's own opening tag, so summary +
table are ONE entity. For every table in `--summaries`, locate the exact table
HTML in the spec .md (matched via Phase 1's stored raw_html_parts) and rewrite its
opening tag to:

    <table caption="Table N — caption" summary="<summary>" border=1 ...>...</table>

Phase 1 then reads those two attributes straight off the <table> tag. Always read
the CLEAN base and write the spec Phase 1 consumes (the rewrite is NOT idempotent,
so never feed it an already-summarized file).

    python tools/inject_table_summaries.py \
        --spec-md      stitched_iso20_spec.clean.md \
        --tables       phase1_output/tables.jsonl \
        --summaries    table_summaries.jsonl \
        --out-md       stitched_iso20_spec.md
"""
from __future__ import annotations

import argparse
import html
import json
import re
from pathlib import Path
from typing import Any

TABLE_OPEN = re.compile(r"<table\b", re.IGNORECASE)
INJECTED_ATTRS = re.compile(r'\s+(?:caption|summary)="[^"]*"', re.IGNORECASE)


def strip_injected(raw: str) -> str:
    """Remove any previously-injected caption/summary attrs from the opening tag,
    so the injector is idempotent and still matches the CLEAN spec even if the
    tables.jsonl it reads was built from an already-summarized Phase 1 run."""
    m = re.match(r"(\s*<table\b)([^>]*)(>)", raw, re.IGNORECASE)
    if not m:
        return raw
    head = INJECTED_ATTRS.sub("", m.group(2))
    return raw[:m.start()] + m.group(1) + head + m.group(3) + raw[m.end():]


def load_jsonl(path: str) -> list[dict[str, Any]]:
    return [json.loads(ln) for ln in Path(path).read_text(encoding="utf-8").splitlines() if ln.strip()]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--spec-md", required=True, help="ORIGINAL stitched spec markdown")
    ap.add_argument("--tables", required=True, help="phase1_output/tables.jsonl")
    ap.add_argument("--summaries", required=True, help="table_summaries.jsonl {table_id, summary}")
    ap.add_argument("--out-md", required=True, help="derived markdown to write")
    a = ap.parse_args()

    md = Path(a.spec_md).read_text(encoding="utf-8")
    tables = {t["table_id"]: t for t in load_jsonl(a.tables)}
    summaries = load_jsonl(a.summaries)

    edits: list[tuple[int, int, str]] = []   # (start, end, replacement) over the matched <table> html
    used: list[tuple[int, int]] = []
    matched = missing = empty = 0
    for s in summaries:
        tid = s.get("table_id")
        summ = (s.get("summary") or "").strip()
        t = tables.get(tid)
        if not summ:
            empty += 1
            continue
        raw = (t.get("raw_html_parts") or [None])[0] if t else None
        if not raw:
            missing += 1
            continue
        raw = strip_injected(raw)  # idempotent: match the clean spec
        # first occurrence of this table HTML not already consumed
        start = 0
        pos = -1
        while True:
            cand = md.find(raw, start)
            if cand == -1:
                break
            end = cand + len(raw)
            if all(end <= a0 or cand >= b0 for a0, b0 in used):
                pos = cand
                break
            start = cand + 1
        if pos == -1:
            missing += 1
            continue
        end = pos + len(raw)
        used.append((pos, end))
        # caption: prefer the human caption ("Table N — title"), else the number.
        cap = (t.get("caption") or t.get("caption_number") or "").strip()
        attrs = ""
        if cap:
            attrs += f' caption="{html.escape(cap, quote=True)}"'
        attrs += f' summary="{html.escape(summ, quote=True)}"'
        new_raw = TABLE_OPEN.sub("<table" + attrs, raw, count=1)
        edits.append((pos, end, new_raw))
        matched += 1

    for start, end, repl in sorted(edits, key=lambda x: x[0], reverse=True):
        md = md[:start] + repl + md[end:]

    Path(a.out_md).write_text(md, encoding="utf-8")
    print(f"folded {matched} summaries into <table> tags | unmatched {missing} | "
          f"empty {empty} -> {a.out_md}")


if __name__ == "__main__":
    main()
