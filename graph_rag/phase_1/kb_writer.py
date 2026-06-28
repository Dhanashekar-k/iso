from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


def _preview_text(text: str, max_words: int = 8) -> str:
    words = str(text or "").split()
    if len(words) <= max_words:
        return " ".join(words)
    return " ".join(words[:max_words]) + " ..."


class KnowledgeBaseWriter:
    """Derives a compact, human-friendly KB from canonical Phase 1 rows.

    The canonical JSONL outputs remain the source of truth. This KB is a convenience
    artifact for debugging, navigation, and later weak priors.
    """

    def __init__(
        self,
        *,
        sections: list[dict[str, Any]],
        pages: list[dict[str, Any]],
        blocks: list[dict[str, Any]],
        text_units: list[dict[str, Any]],
        figures: list[dict[str, Any]],
        tables: list[dict[str, Any]],
        manifest: dict[str, Any],
    ) -> None:
        self.sections = sections
        self.pages = pages
        self.blocks = blocks
        self.text_units = text_units
        self.figures = figures
        self.tables = tables
        self.manifest = manifest

    def build(self, *, include_section_text: bool = True, block_preview_words: int = 8) -> dict[str, Any]:
        blocks_by_section: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for block in self.blocks:
            section_id = block.get("section_id")
            if section_id:
                blocks_by_section[str(section_id)].append(block)

        req_occurrences: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for block in self.blocks:
            for rid in block.get("requirement_refs", []) or []:
                req_occurrences[str(rid)].append(
                    {
                        "text": block.get("text", ""),
                        "page": block.get("page_index"),
                        "section_id": block.get("section_id"),
                        "block_id": block.get("block_id"),
                        "block_label": block.get("block_label"),
                        "bbox": block.get("bbox"),
                    }
                )

        figure_map = {str(fig["figure_id"]): fig for fig in self.figures}
        table_map = {str(tbl["table_id"]): tbl for tbl in self.tables}

        section_rows: list[dict[str, Any]] = []
        for sec in self.sections:
            sid = str(sec["section_id"])
            sec_blocks = sorted(
                blocks_by_section.get(sid, []),
                key=lambda x: (int(x.get("page_index", 10**9)), int(x.get("source_block_id", 10**9))),
            )
            textish_blocks = [
                b for b in sec_blocks if str(b.get("block_label")) in {"text", "image_description", "figure_title", "table_title"}
            ]
            block_previews = [_preview_text(b.get("text", ""), max_words=block_preview_words) for b in textish_blocks if b.get("text")]
            local_requirement_ids = sorted({rid for b in sec_blocks for rid in (b.get("requirement_refs") or [])})
            figure_ids = sorted({fig_id for fig_id, fig in figure_map.items() if fig.get("section_id") == sid})
            table_ids = sorted({tbl_id for tbl_id, tbl in table_map.items() if tbl.get("section_id") == sid})
            section_text = "\n\n".join(b.get("text", "") for b in textish_blocks if b.get("text")).strip()
            section_rows.append(
                {
                    "section_id": sid,
                    "clause_id": sec.get("clause_id"),
                    "title": sec.get("title"),
                    "level": sec.get("level"),
                    "parent_clause_id": sec.get("parent_clause_id"),
                    "pages": sec.get("pages", []),
                    "block_count": len(sec_blocks),
                    "block_previews": block_previews,
                    "local_requirement_ids": local_requirement_ids,
                    "table_ids": table_ids,
                    "figure_ids": figure_ids,
                    "figure_captions": {fig_id: figure_map[fig_id].get("caption", "") for fig_id in figure_ids},
                    "table_captions": {tbl_id: table_map[tbl_id].get("caption") for tbl_id in table_ids},
                    **({"section_text": section_text} if include_section_text else {}),
                }
            )

        return {
            "meta": {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "schema_version": "phase1-shared-v1",
                "source_manifest": self.manifest,
                "total_pages": len(self.pages),
            },
            "sections": section_rows,
            "requirements": dict(sorted(req_occurrences.items())),
            "tables": self.tables,
            "figures": self.figures,
            "stats": {
                "total_sections": len(self.sections),
                "total_blocks": len(self.blocks),
                "total_text_units": len(self.text_units),
                "total_figures": len(self.figures),
                "total_tables": len(self.tables),
                "total_requirements": len(req_occurrences),
                "total_requirement_occurrences": sum(len(v) for v in req_occurrences.values()),
                "multi_page_tables": sum(1 for row in self.tables if len(row.get("page_indices", [])) > 1),
                "textified_figure_count": sum(1 for row in self.figures if row.get("from_image_description", False)),
            },
        }

    def save(self, path: str | Path, *, include_section_text: bool = True, block_preview_words: int = 8) -> Path:
        path = Path(path)
        payload = self.build(include_section_text=include_section_text, block_preview_words=block_preview_words)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False)
        return path
