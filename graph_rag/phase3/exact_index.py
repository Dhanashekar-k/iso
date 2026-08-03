"""Part D(1) — the exact-surface index.

``normalised key -> [typed matches]``.  Every value is a list, always, even for
a single match: choosing among matches is scope resolution, which is a query
decision and therefore Phase 4's.  Phase 3's job is to lose nothing.

Normalisation, in this order and for these reasons
--------------------------------------------------

1. **NFKC.**  The corpus contains full-width and compatibility forms.
2. **Whitespace collapse.**  ``"Table   204"`` and ``"Table 204"`` are one key.
3. **Trailing-punctuation trim**, looped: ``"Table 204 ) ."`` -> ``"Table 204"``.
   Leading punctuation is never stripped, so ``-400`` keeps its sign, ``0x2``
   its prefix and ``.5`` its point.
4. **casefold**, not ``lower`` — the corpus has non-ASCII surfaces.
5. **One leading article**, and only for the configured key classes
   (``definition_term``).  Stripping articles from identifiers would merge
   ``a`` the abbreviation with nothing useful.

Nothing else.  No stemming, no punctuation removal inside the string, no
separator folding: ``AC_ChargeLoopReq`` and ``AC_ChargeLoopRes`` differ by one
letter and must stay distinct, and ``ACDP_ConnectReq.Header`` is not ``Header``.

Separator variants are **additive**, emitted only for identifier classes, and
always beside the original surface.  Re-collapsing after substitution is
mandatory: Phase 2 publishes the attested alias ``___ access point``, whose
``_`` -> space form has four leading spaces; collapsed it becomes
``access point``, which collides with a definition term of the same name.  That
collision is *ambiguity*, which is the correct outcome — never a silent merge.
"""
from __future__ import annotations

import unicodedata
from collections import Counter
from typing import Any, Mapping, Sequence

from phase3.config import Phase3Config

EXACT_SCHEMA_VERSION = "p3-exact-index-2"

_TRAILING = ".,;:)]}"
_ARTICLES = ("the ", "a ", "an ")

#: Separator variants are emitted for these classes only.  A caption, a clause
#: path or a definition term is natural language: replacing its spaces with
#: underscores produces a key nothing will ever look up.
IDENTIFIER_CLASSES: tuple[str, ...] = (
    "abbreviation",
    "actor_role",
    "bare_field_name",
    "complex_type",
    "datatype",
    "enumeration",
    "fsm_id",
    "message_name",
    "mode",
    "mode_route",
    "protocol_routing_concept",
    "protocol_stage",
    "qualified_field_name",
    "requirement_id",
    "response_code",
    "state_name",
    "timer_name",
    "transition_id",
)


def normalise(surface: str, key_class: str = "", *, strip_articles_for: Sequence[str] = ("definition_term",)) -> str:
    text = unicodedata.normalize("NFKC", surface or "")
    text = " ".join(text.split())
    while text and text[-1] in _TRAILING:
        text = text[:-1].rstrip()
    text = text.casefold()
    if key_class in tuple(strip_articles_for):
        for article in _ARTICLES:
            if text.startswith(article):
                text = text[len(article) :].lstrip()
                break
    return text


def separator_variants(key: str, key_class: str) -> tuple[str, ...]:
    if key_class not in IDENTIFIER_CLASSES:
        return ()
    if not any(ch in key for ch in ("_", "-", " ")):
        return ()
    raw = (
        key.replace("_", "-"),
        key.replace("-", "_"),
        key.replace("_", " ").replace("-", " "),
        key.replace(" ", "_"),
        key.replace(" ", "-"),
    )
    out = {" ".join(v.split()) for v in raw}
    out.discard(key)
    out.discard("")
    return tuple(sorted(out))


def _documents(
    units: Sequence[Mapping[str, Any]], overview_nodes: Sequence[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    """The two document populations, in one shape."""
    docs: list[dict[str, Any]] = []
    for u in units:
        if not u["channels"]["exact"]:
            continue
        docs.append(
            {
                "document_id": u["retrieval_unit_id"],
                "target_graph": "detailed",
                "target_id": u["retrieval_unit_id"],
                "node_type": u["unit_type"],
                "authority": u["authority"],
                "citable": u["citability"]["direct"],
                "surfaces": u["exact_surfaces"],
            }
        )
    for n in overview_nodes:
        docs.append(
            {
                "document_id": n["node_id"],
                "target_graph": "overview",
                "target_id": n["node_id"],
                "node_type": n["node_type"],
                "authority": n["authority"],
                "citable": False,
                "surfaces": n["exact_surfaces"],
            }
        )
    docs.sort(key=lambda d: d["document_id"])
    return docs


def build(
    cfg: Phase3Config,
    units: Sequence[Mapping[str, Any]],
    overview_nodes: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    documents = _documents(units, overview_nodes)
    index: dict[str, dict[tuple[Any, ...], dict[str, Any]]] = {}
    by_class: Counter[str] = Counter()
    surfaces_seen = 0
    variant_entries = 0

    def record(key: str, doc: Mapping[str, Any], surface: Mapping[str, Any], match_kind: str) -> None:
        bucket = index.setdefault(key, {})
        ident = (doc["document_id"], surface["key_class"], surface["scope_key"], match_kind)
        match = bucket.get(ident)
        if match is None:
            match = {
                "document_id": doc["document_id"],
                "target_graph": doc["target_graph"],
                "target_id": doc["target_id"],
                "node_type": doc["node_type"],
                "key_class": surface["key_class"],
                "scope_key": surface["scope_key"],
                "scope": surface.get("scope") or {},
                "authority": doc["authority"],
                "citable": doc["citable"],
                "match_kind": match_kind,
                "original_surfaces": [],
                "surface_sources": [],
                "alias_of": surface.get("alias_of") or "",
            }
            bucket[ident] = match
        if surface["surface"] not in match["original_surfaces"]:
            match["original_surfaces"] = sorted(match["original_surfaces"] + [surface["surface"]])
        for source in surface.get("surface_sources") or []:
            if source not in match["surface_sources"]:
                match["surface_sources"] = sorted(match["surface_sources"] + [source])
        if surface.get("alias_of") and not match["alias_of"]:
            match["alias_of"] = surface["alias_of"]

    for doc in documents:
        for surface in doc["surfaces"]:
            klass = surface["key_class"]
            key = normalise(
                surface["surface"], klass, strip_articles_for=cfg.strip_leading_articles_for
            )
            if not key:
                continue
            surfaces_seen += 1
            by_class[klass] += 1
            record(key, doc, surface, "canonical")
            if not cfg.emit_separator_variants:
                continue
            for variant in separator_variants(key, klass):
                record(variant, doc, surface, "separator_variant")
                variant_entries += 1

    def sort_key(m: Mapping[str, Any]) -> tuple[Any, ...]:
        return (
            m["document_id"],
            m["key_class"],
            m["scope_key"],
            ",".join(m["original_surfaces"]),
            m["match_kind"],
        )

    ordered = {k: sorted(index[k].values(), key=sort_key) for k in sorted(index)}
    ambiguous = {
        k: v for k, v in ordered.items() if len({m["document_id"] for m in v}) > 1
    }
    max_matches = max((len(v) for v in ordered.values()), default=0)
    most_ambiguous = sorted(
        ((len({m["document_id"] for m in v}), k) for k, v in ambiguous.items()), reverse=True
    )[:10]

    payload = {
        "index_kind": "phase3_exact_index",
        "schema_version": EXACT_SCHEMA_VERSION,
        "normalization_version": cfg.exact_normalization_version,
        "numeric_extraction_version": cfg.numeric_extraction_version,
        "emit_separator_variants": cfg.emit_separator_variants,
        "strip_leading_articles_for": list(cfg.strip_leading_articles_for),
        "identifier_classes": list(IDENTIFIER_CLASSES),
        "index": ordered,
    }
    report = {
        "schema_version": EXACT_SCHEMA_VERSION,
        "documents": len(documents),
        "documents_by_target_graph": dict(
            sorted(Counter(d["target_graph"] for d in documents).items())
        ),
        "keys": len(ordered),
        "matches": sum(len(v) for v in ordered.values()),
        "surfaces_indexed": surfaces_seen,
        "variant_entries": variant_entries,
        "ambiguous_keys": len(ambiguous),
        "max_documents_for_one_key": max((len({m["document_id"] for m in v}) for v in ordered.values()), default=0),
        "max_matches_for_one_key": max_matches,
        "most_ambiguous_keys": [{"key": k, "documents": n} for n, k in most_ambiguous],
        "keys_by_class": {k: by_class[k] for k in sorted(by_class)},
    }
    return {"payload": payload, "report": report}


def lookup(payload: Mapping[str, Any], surface: str, key_class: str = "") -> list[dict[str, Any]]:
    """A build-time probe.  All matches, no ranking, no scope resolution.

    It normalises with the *index's own* recorded policy rather than the
    function default, so a non-default configuration cannot build keys its own
    probe fails to retrieve.
    """
    key = normalise(
        surface, key_class, strip_articles_for=payload.get("strip_leading_articles_for", ())
    )
    return list(payload["index"].get(key, []))
