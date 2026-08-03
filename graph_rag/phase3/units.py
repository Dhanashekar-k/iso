"""Part B — one canonical retrieval-unit record per Phase 2 unit id.

Identity is adopted, never forked: all 13,753 Phase 2 ``unit_id`` values appear
unchanged, and a channel exclusion never deletes a unit.

What changed against the previous implementation
------------------------------------------------

*Six view files became three text fields.*  ``display_text`` was byte-identical
to ``evidence_text``; ``enrichment_text`` is not a retrieval surface of its own
but a component of the other two; ``bm25_field_spans`` addressed substrings of a
string that already duplicated its own inputs.  What remains is
``evidence_text`` (the only quotable string), ``lexical_text`` and
``embedding_text``, plus an explicit ``lexical_fields`` array that names and
weights each contribution.

*The BM25 double-count is gone.*  In the previous chain, span ``caption``
carried weight 2 and a second copy of the caption was appended from context at
weight 2, so caption text contributed 4x; table headers contributed 3x
(span ``headers`` at the default weight 1 plus ``table_headers`` at 2) because
the span names and the weight-table names disagreed.  ``lexical_fields`` is
built once, from named fields, so a field's weight is its weight.

*Citability gained its missing conjunct.*  The old predicate was
``authority == source and evidence_text and not non_semantic_block``.  A unit
with source text but no resolvable provenance link would have been directly
citable.  A resolvable source link is now required.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Any, Mapping

from phase3.config import Phase3Config
from phase3.inputs import InputBundle

UNITS_SCHEMA_VERSION = "p3-units-2"

#: Ordered field names and the order they appear in ``lexical_fields``.
LEXICAL_FIELD_ORDER = (
    "exact_terms",
    "section_title",
    "caption",
    "table_headers",
    "lexical_text",
    "local_text",
    "enrichment",
)

#: Unit types whose retrieval record is a derived abstraction rather than a
#: piece of the source document.  They are never directly citable regardless of
#: what text they carry.
ROUTING_ABSTRACTION_TYPES = frozenset({"stage", "mode_route", "fsm", "state", "transition"})

#: Unit types whose *dense* representation moves to the protocol-overview graph.
#: They keep their unit record, their exact surfaces and their BM25 document;
#: only the vector moves, so one concept does not occupy two rows of the matrix.
OVERVIEW_REPRESENTED_TYPES = frozenset({"stage", "mode_route"})

_NUMERIC_PATH = re.compile(r"^\d+(?:\.\d+)*$")
_TABLE_NUM = re.compile(r"^(?:Table\s+)?\d+$", re.IGNORECASE)
_FIGURE_NUM = re.compile(r"^(?:Figure\s+)?\d+$", re.IGNORECASE)
_MODES = ("AC", "ACDP", "DC", "WPT")

#: A versioned regex over *structured table cells only*.  Signs, decimal points,
#: hex prefixes, percent signs and unit suffixes must survive intact, so this is
#: a set of alternatives rather than one permissive number pattern.
_NUMERIC_TOKEN = re.compile(
    r"0[xX][0-9A-Fa-f]+"                      # 0x2
    r"|[-+]?\d+(?:\.\d+)?\s*%"                # 25 %, -3.5%
    r"|[-+]?\d+(?:\.\d+)?\s*(?:ms|s|min|h|V|A|W|kW|Wh|kWh|Hz|kHz|°C|K|%)\b"   # unit-bearing
    r"|[-+]?\d+(?:\.\d+)?"                    # -400, 1.5
)

# `%` is not a word character, so a trailing `\b` would never match after it;
# it needs its own alternative.
_UNIT_BEARING = re.compile(
    r"[-+]?\d+(?:\.\d+)?\s*(?:%|(?:ms|s|min|h|V|A|W|kW|Wh|kWh|Hz|kHz|°C|K)\b)"
)


def key_classes_for(unit_type: str, surface: str) -> tuple[str, ...]:
    """Classify a surface by what the unit *is*, never by guessing at the string.

    A surface may legitimately belong to two classes — the four mode letters are
    both a ``mode_route`` id and a ``mode`` — and both are emitted.
    """
    s = surface.strip()
    if unit_type == "requirement":
        return ("requirement_id",)
    if unit_type == "section":
        return ("section_id",) if _NUMERIC_PATH.match(s) else ("section_title_path",)
    if unit_type == "message":
        return ("message_name",)
    if unit_type == "field":
        return ("qualified_field_name",) if "." in s else ("bare_field_name",)
    if unit_type == "response_code":
        return ("response_code",)
    if unit_type == "timer":
        return ("timer_name",)
    if unit_type == "state":
        return ("state_name",)
    if unit_type == "stage":
        return ("protocol_stage",)
    if unit_type == "transition":
        return ("transition_id",)
    if unit_type == "table":
        return ("table_number",) if _TABLE_NUM.match(s) else ("table_caption",)
    if unit_type == "figure":
        return ("figure_number",) if _FIGURE_NUM.match(s) else ("figure_caption",)
    if unit_type == "definition":
        return ("definition_number",) if _NUMERIC_PATH.match(s) else ("definition_term",)
    if unit_type == "abbreviation":
        return ("abbreviation",)
    if unit_type == "complex_type":
        return ("complex_type",)
    if unit_type == "datatype":
        return ("datatype",)
    if unit_type == "enumeration":
        return ("enumeration",)
    if unit_type == "mode_route":
        return ("mode_route", "mode") if s in _MODES else ("mode_route",)
    if unit_type == "fsm":
        return ("mode",) if s in _MODES else ("fsm_id",)
    if unit_type == "actor_role":
        return ("actor_role",)
    return ()


class _SurfaceSet:
    """Accumulates exact surfaces, keyed by (surface, scope, key_class)."""

    def __init__(self) -> None:
        self._rows: dict[tuple[str, str, str], dict[str, Any]] = {}

    def add(
        self,
        surface: str,
        *,
        key_class: str,
        scope: Mapping[str, Any] | None = None,
        source: str,
        alias_of: str = "",
    ) -> None:
        text = (surface or "").strip()
        if not text:
            return
        scope_obj = dict(scope or {})
        scope_key = scope_obj.pop("scope_key", "global") if scope_obj else "global"
        marker = (text, scope_key, key_class)
        row = self._rows.get(marker)
        if row is None:
            row = {
                "surface": text,
                "key_class": key_class,
                "scope_key": scope_key,
                "scope": scope_obj,
                "surface_sources": [],
                "alias_of": alias_of or "",
            }
            self._rows[marker] = row
        if source not in row["surface_sources"]:
            row["surface_sources"] = sorted(row["surface_sources"] + [source])
        if alias_of and not row["alias_of"]:
            row["alias_of"] = alias_of

    def add_classified(self, unit_type: str, surface: str, *, source: str, alias_of: str = "",
                       scope: Mapping[str, Any] | None = None) -> None:
        for klass in key_classes_for(unit_type, (surface or "").strip()):
            self.add(surface, key_class=klass, scope=scope, source=source, alias_of=alias_of)

    def rows(self) -> list[dict[str, Any]]:
        return [self._rows[k] for k in sorted(self._rows)]


def _context_for(
    unit: Mapping[str, Any], bundle: InputBundle
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Context fields, resolved through the Phase 2 entity registry.

    Phase 2 entities carry section hierarchy, captions and table headers in
    ``metadata_facets``, so nothing here reopens ``sections.jsonl``,
    ``tables.jsonl`` or ``figures.jsonl``.
    """
    uid = unit["unit_id"]
    entity = bundle.entity_by_id.get(uid) or {}
    facets = entity.get("metadata_facets") or {}

    section_id = unit.get("section_id") or facets.get("section_id")
    section_entity = bundle.entity_by_id.get(section_id) if section_id else None
    section_facets = (section_entity or {}).get("metadata_facets") or {}

    section_title = (
        facets.get("section_title")
        or unit.get("section_title")
        or section_facets.get("section_title")
        or (section_entity or {}).get("name")
        or ""
    )
    clause_path = unit.get("clause_path") or facets.get("clause_path") or section_facets.get("clause_path") or ""

    ancestor_titles: list[str] = []
    for clause_id in section_facets.get("ancestor_clause_ids") or []:
        anc = bundle.entity_by_id.get(f"section:{clause_id}")
        title = ((anc or {}).get("metadata_facets") or {}).get("section_title") or (anc or {}).get("name")
        if title:
            ancestor_titles.append(str(title))

    caption = str(facets.get("caption") or "")
    headers = [str(h) for h in (facets.get("header_keys") or []) if str(h).strip()]
    header_status = facets.get("header_resolution_status")

    owning_table_id = facets.get("table_id")
    if owning_table_id:
        owner = bundle.entity_by_id.get(owning_table_id) or {}
        owner_facets = owner.get("metadata_facets") or {}
        if not caption:
            caption = str(owner_facets.get("caption") or "")
        if not headers:
            headers = [str(h) for h in (owner_facets.get("header_keys") or []) if str(h).strip()]
        if header_status is None:
            header_status = owner_facets.get("header_resolution_status")

    context = {
        "section_id": section_id,
        "section_title": str(section_title),
        "ancestor_titles": ancestor_titles,
        "clause_path": str(clause_path),
        "caption": caption,
        "table_headers": headers,
        "table_header_resolution_status": header_status,
        "table_id": owning_table_id,
        "stage_id": unit.get("stage_id"),
        "route_id": unit.get("route_id"),
        "fsm_id": unit.get("fsm_id"),
        "discourse_role": unit.get("discourse_role"),
    }
    return context, facets


def _numeric_surface(cell: str) -> tuple[str, str] | None:
    """``(surface, key_class)`` when a whole table cell *is* a value.

    Deliberately a full match, not a scan.  Scanning ``"An x.509v3 certificate.
    Number of occurrences is limited to three."`` yields the keys ``509`` and
    ``3``, which point at a sentence rather than at a value — that is
    "extracting numeric facts from arbitrary prose", which the project rules
    forbid.  A cell that is exactly ``-400``, ``0x2``, ``25 %`` or ``60 s`` is a
    structured value and is indexed as one.
    """
    token = " ".join((cell or "").split())
    if not token or not _NUMERIC_TOKEN.fullmatch(token):
        return None
    klass = "unit_bearing_numeric" if _UNIT_BEARING.fullmatch(token) else "numeric_value"
    return token, klass


def build(cfg: Phase3Config, bundle: InputBundle) -> dict[str, Any]:
    units: list[dict[str, Any]] = []
    stats: Counter[str] = Counter()
    by_type: Counter[str] = Counter()
    channel_counts: Counter[str] = Counter()
    surface_classes: Counter[str] = Counter()
    problems: list[dict[str, str]] = []
    longest = {"retrieval_unit_id": None, "chars": 0}

    for u in bundle.units:  # upstream file order; adoption stays verifiable
        uid = u["unit_id"]
        unit_type = u["unit_type"]
        authority = u.get("authority") or "unknown"
        is_non_semantic_block = uid in bundle.non_semantic_block_ids

        citable_field = u.get("citable_view") or "source_text"
        evidence_text = u.get(citable_field) or ""
        phase2_lexical = u.get("lexical_text") or ""
        process_text = u.get("process_text") or ""
        routing_text = u.get("routing_text") or ""

        local_text = evidence_text or process_text or routing_text or phase2_lexical
        local_source = (
            "evidence_text"
            if evidence_text
            else "process_text"
            if process_text
            else "routing_text"
            if routing_text
            else "lexical_text"
            if phase2_lexical
            else "empty"
        )

        context, facets = _context_for(u, bundle)
        enrichment = bundle.enrichment_by_unit.get(uid)
        enrichment_text = enrichment["text"] if enrichment else ""

        # -- exact surfaces -------------------------------------------------
        surfaces = _SurfaceSet()
        exact_terms = sorted({t for t in (u.get("exact_terms") or []) if t})
        aliases = sorted({a for a in (u.get("aliases") or []) if a})
        for term in exact_terms:
            surfaces.add_classified(unit_type, term, source="exact_term")
        for row in bundle.surfaces_by_entity.get(uid, []):
            source = "attested_alias" if row.get("source") == "attested_alias" else "canonical_surface"
            surfaces.add_classified(
                unit_type,
                row["surface"],
                source=source,
                alias_of=row.get("alias_of") or "",
                scope={"scope_key": row.get("scope_key") or "global"},
            )
        for alias in aliases:
            surfaces.add_classified(unit_type, alias, source="attested_alias")

        # The clause path is indexed once, on the section that owns it — not on
        # the thousands of units sitting under it.
        if unit_type == "section" and context["clause_path"]:
            surfaces.add(
                context["clause_path"], key_class="clause_path", source="derived_context"
            )

        # Structured table cells.  This is a projection of
        # phase2_entities.metadata_facets.{cells, cells_by_header}, not a new
        # extraction from prose: the previous implementation recorded these four
        # classes as "unsupported" while the data sat in the entity stream.
        if cfg.include_table_cell_values and unit_type == "table_row":
            table_id = facets.get("table_id")
            cells_by_header = facets.get("cells_by_header") or {}
            plain_cells = [c for c in (facets.get("cells") or []) if isinstance(c, str)]
            header_status = facets.get("header_resolution_status")
            # One row per cell.  The header, when Phase 2 resolved one, is part
            # of the scope rather than a second key class, so a value is not
            # indexed twice under two names.
            covered: set[str] = set()

            def add_cell(value: str, header: str | None) -> None:
                text = value.strip()
                if not text:
                    return
                scope = {
                    "scope_key": f"{table_id}|{header}" if header else str(table_id),
                    "table_id": table_id,
                    "row_id": uid,
                    "header": header,
                    "header_resolution_status": header_status,
                }
                if (
                    cfg.min_cell_key_chars <= len(text) <= cfg.max_cell_key_chars
                    and any(ch.isalnum() for ch in text)
                ):
                    surfaces.add(
                        text, key_class="table_cell_value", scope=scope, source="table_cell"
                    )
                numeric = _numeric_surface(text)
                if numeric is not None:
                    surfaces.add(
                        numeric[0], key_class=numeric[1], scope=scope, source="table_cell_value"
                    )

            for header in sorted(cells_by_header):
                value = cells_by_header[header]
                if isinstance(value, str):
                    covered.add(value.strip())
                    add_cell(value, header)
            for cell in plain_cells:
                if cell.strip() not in covered:
                    add_cell(cell, None)

        surface_rows = surfaces.rows()
        for row in surface_rows:
            surface_classes[row["key_class"]] += 1

        # -- source links and citability ------------------------------------
        source_ids = list((u.get("provenance") or {}).get("source_ids") or [])
        source_links: list[dict[str, Any]] = []
        resolvable = False
        for sid in source_ids:
            if sid in bundle.entity_by_id:
                kind, locator = "phase2_entity", bundle.block_locator_by_id.get(sid)
                resolvable = True
            elif sid in bundle.block_locator_by_id:
                kind, locator = "phase1_block", bundle.block_locator_by_id.get(sid)
                resolvable = True
            elif sid.endswith("_sequence.json") or sid in ("fsm_legend",):
                kind, locator = "fsm_input_document", None
            else:
                kind, locator = "unresolved", None
            source_links.append({"source_id": sid, "resolves_to": kind, "locator": locator})

        is_routing_abstraction = unit_type in ROUTING_ABSTRACTION_TYPES
        directly_citable = bool(
            authority == "source"
            and evidence_text
            and not is_non_semantic_block
            and resolvable
            and not is_routing_abstraction
        )
        if directly_citable:
            reason = "source_authority_with_resolved_evidence"
        elif authority != "source":
            reason = f"authority_is_{authority}"
        elif is_non_semantic_block:
            reason = "block_is_not_semantic_evidence"
        elif not evidence_text:
            reason = "no_evidence_text"
        elif is_routing_abstraction:
            reason = "routing_abstraction"
        else:
            reason = "no_resolvable_source_link"

        # -- lexical fields --------------------------------------------------
        lexical_fields: list[dict[str, Any]] = []

        def add_field(name: str, text: str) -> None:
            if text and text.strip():
                lexical_fields.append(
                    {"name": name, "text": text, "weight": int(cfg.bm25_field_weights.get(name, 1))}
                )

        add_field("exact_terms", " ".join(exact_terms))
        add_field("section_title", context["section_title"])
        add_field("caption", context["caption"])
        add_field("table_headers", " ".join(context["table_headers"]))
        if phase2_lexical and phase2_lexical != local_text:
            add_field("lexical_text", phase2_lexical)
        add_field("local_text", local_text)
        add_field("enrichment", enrichment_text)

        lexical_text = "\n".join(f["text"] for f in lexical_fields)

        # -- embedding text --------------------------------------------------
        header_line = ""
        if cfg.context_header_enabled:
            path_text = context["clause_path"] or context["section_title"]
            if path_text:
                parts = [p.strip() for p in str(path_text).split(">") if p.strip()]
                path_text = " > ".join(parts[-cfg.context_path_components :])
            header_line = " ".join(x for x in (f"[{unit_type}]", path_text) if x)
        embedding_text = "\n".join(
            p for p in (header_line, context["caption"], local_text, enrichment_text) if p
        )
        if len(embedding_text) > longest["chars"]:
            longest = {"retrieval_unit_id": uid, "chars": len(embedding_text)}

        # -- channels --------------------------------------------------------
        if is_non_semantic_block:
            channels = {
                "exact": False,
                "bm25": False,
                "dense": False,
                "evidence": False,
                "graph_only": True,
            }
        else:
            # Dense eligibility is Phase 2's `vector_indexable` decision, minus
            # the 69 stage/mode_route units that are represented once as
            # namespaced overview documents instead, plus the declared table-row
            # ablation.  It is never re-derived from the text.
            dense = bool(u.get("vector_indexable")) and unit_type not in OVERVIEW_REPRESENTED_TYPES
            if unit_type == "table_row":
                dense = cfg.embedding.include_table_rows
            channels = {
                "exact": bool(surface_rows),
                "bm25": bool(unit_type != "block" and lexical_fields),
                "dense": dense,
                "evidence": bool(evidence_text),
                "graph_only": False,
            }
            channels["graph_only"] = not any(
                channels[k] for k in ("exact", "bm25", "dense", "evidence")
            )
        for name, on in channels.items():
            if on:
                channel_counts[name] += 1

        applicability_status = {}
        for dim in u.get("applicability") or []:
            if isinstance(dim, Mapping) and dim.get("dimension"):
                applicability_status[str(dim["dimension"])] = dim.get("resolution_status")

        record = {
            "retrieval_unit_id": uid,
            "unit_type": unit_type,
            "authority": authority,
            "schema_version": UNITS_SCHEMA_VERSION,
            "citability": {
                "direct": directly_citable,
                "reason": reason,
                "citable_view": citable_field,
                "is_semantic_evidence": not is_non_semantic_block,
            },
            "evidence_text": evidence_text,
            "lexical_text": lexical_text,
            "embedding_text": embedding_text,
            "lexical_fields": lexical_fields,
            "exact_surfaces": surface_rows,
            "context": context,
            "applicability": {
                "scope": u.get("applicability_scope"),
                "mode": list(u.get("mode") or []),
                "dimension_status": {k: applicability_status[k] for k in sorted(applicability_status)},
            },
            "channels": channels,
            "retrieval_role": u.get("retrieval_role"),
            "graph_node_id": uid,
            "preferred_traversal_relations": list(u.get("preferred_traversal_relations") or []),
            "source_links": source_links,
            "enrichment": {
                "citable": False,
                "present": bool(enrichment),
                "fields": enrichment["fields"] if enrichment else {},
                "claims": enrichment["claims"] if enrichment else [],
            },
            "provenance": {
                "phase2_unit_id": uid,
                "source_artifact_kind": u.get("source_artifact_kind"),
                "source_digest": (u.get("provenance") or {}).get("source_digest"),
                "local_text_source": local_source,
                "validation_status": u.get("validation_status"),
            },
        }
        units.append(record)
        by_type[unit_type] += 1
        if directly_citable:
            stats["directly_citable"] += 1
        if enrichment:
            stats["with_enrichment"] += 1
        if reason == "no_resolvable_source_link":
            problems.append(
                {"gate": "P3-B4", "detail": f"source text without a resolvable source link: {uid}"}
            )

    report = {
        "schema_version": UNITS_SCHEMA_VERSION,
        "units": len(units),
        "by_unit_type": {k: by_type[k] for k in sorted(by_type)},
        "directly_citable": stats["directly_citable"],
        "units_with_enrichment": stats["with_enrichment"],
        "channels": {k: channel_counts[k] for k in sorted(channel_counts)},
        "exact_surfaces": sum(len(u["exact_surfaces"]) for u in units),
        "exact_surfaces_by_key_class": {k: surface_classes[k] for k in sorted(surface_classes)},
        "longest_embedding_text": longest,
        "citability_reasons": dict(
            sorted(Counter(u["citability"]["reason"] for u in units).items())
        ),
    }
    return {"units": units, "report": report, "problems": problems}
