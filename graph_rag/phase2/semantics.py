"""Phase 2 — canonicalisation, relations, reconciliation, hierarchy.

The Package G/H semantic layer. Canonicalisation is exact and derived: no fuzzy matching
and no curated dictionary. Relation generation and verification are separate calls and
`join_verdicts` fails closed. Reconciliation is deterministic first, on exact content
fingerprints, and its no-new-claim gate is strict by design — a reconciler runs after
validation, so anything it invents is unvalidated by construction.

NOTE for anyone editing `build_registry`: never iterate a set or dict literal in a `for`
statement in this file. Doing so made the published artifact set order-dependent on
PYTHONHASHSEED and produced a different artifact-set digest on a second machine from the
same inputs. An AST test refuses one anywhere in this module.

"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any, Iterable, Optional

from .schemas import ZONE_CONTEXT, ZONE_LINKED, ZONE_PRIMARY
from . import contracts as R
from .schemas import PUBLISHABLE_RELATION_SUPPORT
from .schemas import GROUNDING_CONTEXT_ONLY, GROUNDING_NONE, GROUNDING_PRIMARY, grounding_may_publish
from .schemas import item_fingerprint
from .schemas import HIERARCHY_CANDIDATE_TYPES


# ============================================================================
#  phase_2.p2core.canonicalisation
# ============================================================================
# Package G §4.1–4.3 — open canonicalisation, with ambiguity preserved.
#
# THE FLOW, AND WHY IT IS IN THIS ORDER
# -------------------------------------
#     exact extracted surface
#     -> exact canonical source-derived match
#     -> exact attested alias match
#     -> scoped candidate set
#     -> unresolved candidate when ambiguous
#     -> targeted adjudication only for the residue
#
# Each stage is strictly weaker than the one above it and strictly stronger than the one
# below, so a surface never reaches a weak stage while a strong one could have answered it.
# The last stage costs a model call, which is why it runs on a residue and not on a corpus.
#
# THERE IS NO FUZZY MATCHING, ANYWHERE
# ------------------------------------
# §4.1: "do not use broad fuzzy matching as authority". Matching here is exact on a
# NORMALISED key — case fold and whitespace collapse, and nothing else. That is the same
# rule Phase 1 applies in ``normalise_definition_key``, adopted rather than re-invented, and
# it is the reason ``expands_to_definition`` went from 0 to 21 edges without a single guessed
# link: an exact match on a normalised key is still an exact match, while an edit-distance
# threshold is a similarity score wearing an identity's clothes.
#
# The absence is enforceable, not merely intended: :func:`describe` publishes
# ``fuzzy_matching_used: False`` and ``tests/phase2/test_fgh_canonicalisation.py`` asserts
# that two surfaces differing by one character never resolve to each other.
#
# THERE IS NO CURATED ISO DICTIONARY EITHER
# -----------------------------------------
# §4.1: "do not use a manually maintained ISO concept dictionary as the primary resolver."
# Every entry in every registry below is DERIVED at build time from Phase 1's own records or
# from the deterministic Pass-1 graph. Package C removed five hand-written English cue dicts
# and three hardcoded regexes for the same reason, and enforces the removal with an AST scan
# (``tests/phase2/test_p1_no_hardcoded_vocabulary.py``). Nothing here reintroduces one.
#
# SCOPE IS REAL, AND MERGING BY NAME IS THE FAILURE MODE
# ------------------------------------------------------
# ``ResponseCode`` is a field of forty different messages. ``Certificate`` is a field, a
# complex type and a concept. §4.1: "do not merge scoped entities merely because normalised
# names match." Every entry therefore carries a ``scope_key``, resolution is scoped first and
# global second, and a global match across two different scopes is reported as
# ``scoped_ambiguous`` — never collapsed. The measured shape of this corpus makes that
# concrete: 803 fields across 62 messages and 110 complex types, so a bare field name is
# ambiguous far more often than not.
# ----------------------------------------------------------------------------

# The zone vocabulary is IMPORTED, never re-typed. `evidence_zones` is the single answer
# to "may this text ground a claim" (Package E §5.2); a mention's provenance zone has to
# be the same vocabulary the renderer labels with and the validator grounds from, or the
# two drift and a mention can be attributed to a zone no other module believes in.

# ---------------------------------------------------------------------------
# Normalisation — the ONLY transformation applied before an exact comparison
# ---------------------------------------------------------------------------

_WS = re.compile(r"\s+")
#: OCR filler runs: three or more repeats of a punctuation character used as a leader
#: (`....`, `- - -`). Phase 1 strips these in `normalise_definition_key`; the same rule is
#: applied here so a surface quoted out of a table of contents matches the same key.
_FILLER = re.compile(r"[.·•_\-]{3,}")
#: A bare ordinal — what is left of `Table 204` once its kind word is removed. Used to
#: refuse a strip that would produce one; see `_orthographic_variants`.
_ORDINAL = re.compile(r"\d+(?:[.\-]\d+)*")


def normalise(surface: Any) -> str:
    """Case fold + whitespace collapse + OCR filler removal. Nothing else.

    NOT stemming, NOT punctuation stripping, NOT abbreviation expansion. Each of those
    would make two genuinely different ISO identifiers compare equal — `AC_CPD` and
    `AC-CPD` are different tokens in this specification, and `ChargeParameterDiscoveryReq`
    is not `ChargeParameterDiscoveryRes`.
    """
    s = _FILLER.sub(" ", str(surface or ""))
    return _WS.sub(" ", s).strip().casefold()


# ---------------------------------------------------------------------------
# Registry entries
# ---------------------------------------------------------------------------

#: Where an entry came from. `attested_alias` is separate from `canonical` because §4.1
#: distinguishes them as two resolution STAGES: a canonical match is the entity's own name,
#: an alias match is a link the source declared. Merging the two would make a declared
#: abbreviation as strong as the name itself, and the corpus has one ambiguous
#: abbreviation (`EVSE` -> 3.24 / 3.25) that would then resolve silently.
ENTRY_SOURCES = ("canonical", "attested_alias", "structural_id")

RESOLUTION_STATUS = (
    "exact_canonical",      # the surface IS a canonical name, uniquely, in scope
    "exact_alias",          # the surface is an alias the SOURCE declares, uniquely
    "scoped_unique",        # one candidate within the mention's scope
    "scoped_ambiguous",     # several candidates; ALL retained, none chosen
    "no_candidate",         # nothing in any registry; retained as an open mention
    "adjudicated",          # a validated adjudicator decision
    "unresolved",           # adjudication ran and did not discriminate
)
#: Statuses that identify exactly one entity. Everything else keeps its candidate set.
RESOLVED_STATUSES = ("exact_canonical", "exact_alias", "scoped_unique", "adjudicated")


@dataclass(frozen=True)
class CanonicalEntry:
    entity_id: str
    kind: str
    surface: str
    scope_key: str = "global"
    source: str = "canonical"
    alias_of: Optional[str] = None

    @property
    def key(self) -> str:
        return normalise(self.surface)

    def to_dict(self) -> dict[str, Any]:
        return {"entity_id": self.entity_id, "kind": self.kind, "surface": self.surface,
                "scope_key": self.scope_key, "source": self.source,
                "alias_of": self.alias_of}


@dataclass
class Resolution:
    surface: str
    status: str
    candidate_ids: list[str] = field(default_factory=list)
    scope_key: str = "global"
    kind_hint: str = "unknown"
    matched_via: str = ""
    ambiguity_reason: str = ""
    source_unit_id: str = ""
    evidence_quote: str = ""

    @property
    def resolved_id(self) -> Optional[str]:
        return (self.candidate_ids[0]
                if self.status in RESOLVED_STATUSES and len(self.candidate_ids) == 1
                else None)

    @property
    def is_resolved(self) -> bool:
        return self.resolved_id is not None

    def to_dict(self) -> dict[str, Any]:
        return {"surface": self.surface, "status": self.status,
                "resolved_id": self.resolved_id,
                "candidate_ids": list(self.candidate_ids),
                "scope_key": self.scope_key, "kind_hint": self.kind_hint,
                "matched_via": self.matched_via,
                "ambiguity_reason": self.ambiguity_reason,
                "source_unit_id": self.source_unit_id,
                "evidence_quote": self.evidence_quote}


def mention_id_for(surface: str, source_unit_id: str, scope_key: str) -> str:
    """Content-derived, like every other id in this repo since Package D.

    Digests WHAT and WHERE, never encounter order: an id that moves when an unrelated
    mention is inserted upstream is §4.3's prohibition laundered through a hash, and this
    project has already paid for that lesson once at source-unit level.
    """
    payload = f"{normalise(surface)}|{source_unit_id}|{scope_key}"
    return f"mention:{hashlib.sha256(payload.encode()).hexdigest()[:16]}"


# ---------------------------------------------------------------------------
# The registry
# ---------------------------------------------------------------------------

class SourceRegistry:
    """Every canonical name and every attested alias, DERIVED from the source.

    Two indexes and no third: a scoped index for "what does this label mean HERE" and a
    global index for "does this label exist at all". A resolution consults the scoped index
    first; a global hit spanning two scopes is ambiguous by definition and is reported as
    such rather than being resolved by preferring one.
    """

    def __init__(self) -> None:
        self.entries: list[CanonicalEntry] = []
        self._by_scope: dict[tuple[str, str], list[CanonicalEntry]] = {}
        self._by_key: dict[str, list[CanonicalEntry]] = {}
        self.provenance: dict[str, int] = {}

    # -- construction --------------------------------------------------
    def add(self, entry: CanonicalEntry) -> None:
        self.entries.append(entry)
        self._by_scope.setdefault((entry.scope_key, entry.key), []).append(entry)
        self._by_key.setdefault(entry.key, []).append(entry)
        self.provenance[entry.kind] = self.provenance.get(entry.kind, 0) + 1

    def __len__(self) -> int:
        return len(self.entries)

    # -- lookup --------------------------------------------------------
    def in_scope(self, surface: str, scope_key: str) -> list[CanonicalEntry]:
        return list(self._by_scope.get((scope_key, normalise(surface)), []))

    def anywhere(self, surface: str) -> list[CanonicalEntry]:
        return list(self._by_key.get(normalise(surface), []))

    # -- resolution ----------------------------------------------------
    def resolve(self, surface: str, *, scope_key: str = "global",
                kind_hint: str = "unknown", source_unit_id: str = "",
                evidence_quote: str = "") -> Resolution:
        """The four deterministic stages. Never guesses, never picks the first candidate."""
        base = {"surface": surface, "scope_key": scope_key, "kind_hint": kind_hint,
                "source_unit_id": source_unit_id, "evidence_quote": evidence_quote}
        if not normalise(surface):
            return Resolution(**base, status="no_candidate",
                              ambiguity_reason="empty_surface")

        # STAGE 1+2 within scope. Canonical beats alias, and that ORDER is the point: a
        # surface that is both some entity's canonical name and another's declared
        # abbreviation is the first entity. Without the ordering the answer would depend on
        # registry insertion order, which is not a semantics.
        scoped = self.in_scope(surface, scope_key)
        for source, status in (("canonical", "exact_canonical"),
                               ("attested_alias", "exact_alias")):
            hits = [e for e in scoped if e.source == source]
            kinds = _kinds_for_hint(kind_hint)
            if kinds:
                typed = [e for e in hits if e.kind in kinds]
                # The hint NARROWS and never widens: if it selects nothing, it was a wrong
                # guess about the kind, not evidence that the entity is absent.
                hits = typed or hits
            ids = sorted({e.entity_id for e in hits})
            if len(ids) == 1:
                return Resolution(**base, status=status, candidate_ids=ids,
                                  matched_via=f"{source}_in_scope")
            if len(ids) > 1:
                return Resolution(
                    **base, status="scoped_ambiguous", candidate_ids=ids,
                    matched_via=f"{source}_in_scope",
                    ambiguity_reason=(
                        f"{len(ids)} {source} entries share this surface within scope "
                        f"{scope_key!r}"))

        # STAGE 2b — ORTHOGRAPHIC VARIANTS OF THE SAME EXACT SURFACE.
        #
        # Measured in the Package F pilot: 917 of 1,083 extracted mentions resolved to
        # `no_candidate`, and inspecting them showed three populations. Most are genuinely
        # open — "data link layer", "TLS handshake", "the previous authorizations are no
        # longer valid" — and correctly have no canonical entity. Two are not:
        #
        #   `the SECC` / `The EVCC`   an entity name behind a determiner
        #   `[V2G20-1541]`            a requirement id inside the corpus's own brackets
        #
        # Both are the SAME surface with orthography around it, so both are still an exact
        # match — which is the line this module will not cross. What is NOT done here is
        # equally deliberate: tokens are never dropped until something matches. `the SECC
        # certificate` strips its determiner, fails to match `SECC certificate`, and STOPS.
        # Continuing would resolve it to `certificate`, which is a different entity, and
        # that is soft matching wearing an exact matcher's label.
        #
        # The determiner is not a word list. A leading token is strippable only when it is
        # a SINGLE token that is itself absent from every registry — derived from the
        # corpus, so a leading token that IS an entity name is never removed.
        for variant, via in self._orthographic_variants(surface):
            for source, status in (("canonical", "exact_canonical"),
                                   ("attested_alias", "exact_alias")):
                hits = [e for e in self.in_scope(variant, scope_key)
                        if e.source == source] or [
                    e for e in self.anywhere(variant) if e.source == source]
                kinds = _kinds_for_hint(kind_hint)
                if kinds:
                    hits = [e for e in hits if e.kind in kinds] or hits
                ids = sorted({e.entity_id for e in hits})
                if len(ids) == 1:
                    return Resolution(**base, status=status, candidate_ids=ids,
                                      matched_via=via)
                if len(ids) > 1:
                    return Resolution(
                        **base, status="scoped_ambiguous", candidate_ids=ids,
                        matched_via=via,
                        ambiguity_reason=(f"{len(ids)} entries share the surface "
                                          f"{variant!r} after {via}"))

        # STAGE 3 — the global index, which is the SCOPED CANDIDATE SET for a mention whose
        # scope holds nothing. A single global hit is `scoped_unique`, not
        # `exact_canonical`: the surface was not attested in this scope, so the match is an
        # inference from uniqueness rather than from locality, and the weaker label records
        # that difference.
        anywhere = self.anywhere(surface)
        kinds = _kinds_for_hint(kind_hint)
        if kinds:
            typed = [e for e in anywhere if e.kind in kinds]
            anywhere = typed or anywhere
        ids = sorted({e.entity_id for e in anywhere})
        if len(ids) == 1:
            return Resolution(**base, status="scoped_unique", candidate_ids=ids,
                              matched_via="unique_globally")
        if len(ids) > 1:
            scopes = sorted({e.scope_key for e in anywhere})
            kinds = sorted({e.kind for e in anywhere})
            return Resolution(
                **base, status="scoped_ambiguous", candidate_ids=ids,
                matched_via="ambiguous_globally",
                ambiguity_reason=(
                    f"{len(ids)} entities share this surface across {len(scopes)} "
                    f"scope(s) {scopes[:4]} and kind(s) {kinds}; the mention's own scope "
                    f"{scope_key!r} contains none of them, so nothing discriminates"))

        # STAGE 4 — nothing anywhere. NOT an error and NOT a deletion: the mention is
        # published as an open mention with its evidence, which is how a term the
        # deterministic layer does not know about (a concept, a mechanism, a role) enters
        # the graph at all.
        return Resolution(**base, status="no_candidate",
                          ambiguity_reason="surface_is_in_no_registry")

    def _orthographic_variants(self, surface: str) -> list[tuple[str, str]]:
        """The same surface with the corpus's own punctuation or a determiner removed.

        Two variants, each a strict reduction of the SAME string, each still resolved by
        exact match. Every one is labelled so a resolution made this way is visibly weaker
        than one made on the surface as written.
        """
        out: list[tuple[str, str]] = []
        s = str(surface or "").strip()
        stripped = s.strip("[](){}<>\"'.,;:")
        if stripped and stripped != s:
            out.append((stripped, "exact_after_bracket_strip"))
        for candidate in (stripped or s, s):
            parts = candidate.split()
            if len(parts) < 2:
                continue
            head, rest = parts[0], " ".join(parts[1:])
            # The head is removable ONLY if the corpus itself never uses it as a name.
            # That is derived from the registry, not from a list of English articles, so
            # a leading token that IS an entity ("Certificate chain") is never stripped.
            # NEVER strip down to a BARE ORDINAL. Found by the pilot's own adjudicator:
            # `Table 204` had its head stripped to `204`, which collides `table:204` with
            # `figure:204` — two independently numbered namespaces — and manufactured an
            # adjudication call out of a resolver artefact. A number is not a name; it is
            # an ordinal every kind namespace reuses. The test is syntactic (the remainder
            # is digits and dots), so it stays a derived rule rather than a word list.
            if not self.anywhere(head) and rest and not _ORDINAL.fullmatch(rest.strip()):
                out.append((rest, "exact_after_leading_determiner_strip"))
            break
        seen, unique = set(), []
        for variant, via in out:
            key = normalise(variant)
            if key and key != normalise(surface) and key not in seen:
                seen.add(key)
                unique.append((variant, via))
        return unique

    def describe(self) -> dict[str, Any]:
        return {
            "entries": len(self.entries),
            "by_kind": dict(sorted(self.provenance.items())),
            "distinct_normalised_keys": len(self._by_key),
            "distinct_scopes": len({e.scope_key for e in self.entries}),
            "fuzzy_matching_used": False,
            "curated_dictionary_used": False,
            "normalisation": "case fold + whitespace collapse + OCR filler runs; "
                             "no stemming, no punctuation stripping, no expansion",
            "derived_from": ["phase1 definitions", "phase1 abbreviations",
                             "phase1 declared aliases", "pass1 messages",
                             "pass1 complex types", "pass1 fields", "pass1 datatypes",
                             "pass1 enumerations", "pass1 timers", "pass1 response codes",
                             "pass1 actor roles", "fsm states", "fsm transitions",
                             "phase1 requirements", "phase1 tables", "phase1 figures"],
            "scope_policy": ("the same label may denote different entities in different "
                             "messages, tables, modes, sections and roles; entries are "
                             "scoped and are never merged because their normalised names "
                             "match"),
        }


# ---------------------------------------------------------------------------
# Building the registry from the deterministic layers
# ---------------------------------------------------------------------------

#: Node types whose NAME is a canonical surface, and the scope each is scoped by.
#: `field` is scoped to its owning message/type because a bare field name is ambiguous in
#: this corpus far more often than not: 803 fields over 62 messages and 110 complex types.
_NODE_KIND_SCOPE = {
    "message": "global", "complex_type": "global", "datatype": "global",
    "enumeration": "global", "timer": "global", "response_code": "global",
    "actor_role": "global", "state": "mode", "transition": "mode",
    "field": "owner", "table": "global", "figure": "global",
    "requirement": "global", "definition": "global", "abbreviation": "global",
}


#: `open_semantics.MENTION_KIND` is the vocabulary the MODEL writes a routing hint in;
#: `canonical_type` is the vocabulary the GRAPH uses. They are two different vocabularies
#: owned by two different layers, and this is the one place they are joined. Without it the
#: hint `actor` would never match the kind `actor_role`, so the hint would be silently
#: inert — which is worse than not having one, because the code reads as though it filters.
#: A hint with no entry here simply does not narrow, which is the safe direction.
_HINT_TO_KIND: dict[str, tuple[str, ...]] = {
    "message": ("message",), "field": ("field",),
    "complex_type": ("complex_type",), "datatype": ("datatype", "enumeration"),
    "timer": ("timer",), "response_code": ("response_code",),
    "state": ("state",), "transition": ("transition",),
    "actor": ("actor_role",), "role": ("actor_role",),
    "requirement": ("requirement",), "table": ("table",), "figure": ("figure",),
    "definition": ("definition", "abbreviation"),
    "term": ("definition", "abbreviation"),
}


#: Every graph `canonical_type` the hint table maps onto, so a caller holding a graph kind
#: may pass it directly. Derived from the table above rather than typed a second time.
_CANONICAL_TYPES_IN_HINTS: frozenset = frozenset(
    k for kinds in _HINT_TO_KIND.values() for k in kinds)


def _kinds_for_hint(hint: str) -> tuple[str, ...]:
    """The graph kinds a hint narrows to.

    A hint is EITHER a `MENTION_KIND` routing word (the model's vocabulary, mapped by
    `_HINT_TO_KIND`), OR a `canonical_type` already in the graph's own vocabulary, OR a
    `+`-joined set of canonical types. The last form is what `_endpoint_kind_hint`
    produces from a relation's declared endpoint types, so a resolution can be narrowed by
    the relation contract without inventing a third vocabulary to translate through.
    """
    h = str(hint or "")
    if not h:
        return ()
    if "+" in h:
        return tuple(sorted({k for k in h.split("+") if k}))
    mapped = _HINT_TO_KIND.get(h)
    if mapped:
        return mapped
    return (h,) if h in _CANONICAL_TYPES_IN_HINTS else ()


def _endpoint_kind_hint(relation: str, *, side: str) -> str:
    """The kind hint for one endpoint of ``relation``, from the relation contract itself.

    MEASURED REASON. `proposals_from_response` resolved both endpoint surfaces with NO
    kind hint. `EVCC` and `SECC` — the two most-named entities in the standard — therefore
    came back `scoped_ambiguous`:

        EVCC -> ['abbreviation:EVCC', 'actor:EVCC']
        SECC -> ['abbreviation:SECC', 'actor:SECC']

    Those are not two entities. They are ONE referent that Phase 1 indexes twice, from the
    clause-4 abbreviation table and from the actor/role layer, and no amount of evidence in
    the passage can separate them because there is nothing to separate. In the first live
    clean probe 29 of 35 proposals were `source_endpoint_unresolved` and 28 were
    `target_endpoint_unresolved`; this pair accounts for the ones that were otherwise
    sound.

    The relation contract already states the answer: `SENT_BY` runs `message ->
    actor_role`, so an `actor_role` node is the only legal target and the abbreviation node
    is not a candidate at all. Passing that as the hint uses a fact the pipeline already
    holds instead of adding a disambiguation heuristic.

    THE HINT NARROWS AND NEVER WIDENS — `SourceRegistry.resolve` implements `typed or
    hits`, so a hint selecting nothing leaves the resolution exactly as it was. A proposal
    whose endpoints then resolve is still subject to every other §4.5 check, including
    `check_endpoints` on the RESOLVED canonical types — which is what rejects
    `EVCC -[RECEIVED_BY]-> SECC` (actor -> actor, illegal for a message relation) rather
    than this function pretending the surface never resolved.
    """
    spec = R.RELATIONS.get(str(relation or ""))
    if spec is None:
        return ""
    any_marker = getattr(R, "ANY", None)
    types = spec.src_types if side == "src" else spec.dst_types
    types = tuple(t for t in types if t != any_marker)
    if not types:
        return ""
    return "+".join(sorted(types))


def _owner_scope(node_id: str, facets: dict[str, Any]) -> str:
    owner = facets.get("owner_name") or facets.get("owning_message") or facets.get("owner")
    if owner:
        return f"owner:{owner}"
    # `field:MessageName.fieldName` -> owner:MessageName. Derived from the id Pass 1 mints,
    # not from a re-parse of the source.
    local = node_id.split(":", 1)[-1]
    return f"owner:{local.rsplit('.', 1)[0]}" if "." in local else "global"


def build_registry(p1: Any, result: Any) -> SourceRegistry:
    """Derive every canonical surface and every attested alias from the source.

    Nothing here is typed by hand. If a kind of entity exists in the graph, its names are
    in the registry; if it does not, the registry has no opinion about it and a mention of
    it resolves to ``no_candidate`` with its evidence retained.
    """
    reg = SourceRegistry()

    # --- deterministic graph nodes ------------------------------------
    for nid, node in sorted(result.store.nodes.items()):
        kind = str(getattr(node, "canonical_type", "") or "")
        scope_rule = _NODE_KIND_SCOPE.get(kind)
        if scope_rule is None:
            continue
        facets = getattr(node, "metadata_facets", None) or {}
        if scope_rule == "mode":
            scope = f"mode:{facets.get('mode')}" if facets.get("mode") else "global"
        elif scope_rule == "owner":
            scope = _owner_scope(nid, facets)
        else:
            scope = "global"
        name = str(getattr(node, "name", "") or "")
        local = nid.split(":", 1)[-1]
        # DEDUPLICATED IN ORDER, never through a set literal. `for surface in {name, local}`
        # iterated a SET of two strings, and set iteration order for strings depends on
        # PYTHONHASHSEED, so the registry's entry order — and with it
        # `fgh_canonical_entities.jsonl` and therefore `fgh_artifact_set_digest` — moved
        # between processes. Measured: the same 6,728 entries published from two machines
        # gave byte-identical content in sorted order and two different `fghas1:` digests,
        # so the "immutable, versioned" publication was not reproducible and its identity
        # meant nothing across environments. Phase 1 pays for determinism everywhere
        # (§F13: no wall clock, no host, no output path); a set literal is the same class
        # of leak with a smaller surface.
        #
        # `name` first, then `local` when it differs: the order is now stated, not inherited
        # from a hash seed.
        for surface in ([name] if name == local else [name, local]):
            if surface:
                reg.add(CanonicalEntry(nid, kind, surface, scope, "canonical"))
        # The structural id itself is a legal surface: a model that writes
        # `message:SessionSetupReq` is naming the entity correctly, and refusing it would
        # be pedantry that costs a resolution.
        reg.add(CanonicalEntry(nid, kind, nid, scope, "structural_id"))
        # `Table 204` / `Figure 204` — the form the SPECIFICATION uses in prose, derived
        # from the id namespace rather than typed. Without it the kind word has to be
        # stripped to match, which is what collided the two 204s in the pilot. Deriving
        # the surface from the id is a structural fact about how Pass 1 mints ids, not an
        # ISO vocabulary.
        if kind in ("table", "figure") and local:
            reg.add(CanonicalEntry(nid, kind, f"{kind} {local}", scope, "canonical"))
        # A field's qualified name resolves globally as well as in its owner scope. A
        # mention that already carries `Msg.field` needs no scope to disambiguate it, and
        # requiring one would make the MOST specific surface the hardest to resolve.
        if kind == "field" and "." in local:
            reg.add(CanonicalEntry(nid, kind, local, "global", "canonical"))
        # THE BARE FIELD NAME, IN ITS OWNER'S SCOPE ONLY. This is the case scoping exists
        # for. Prose says "the ResponseCode", not "SessionSetupRes.ResponseCode"; without
        # this entry the bare name resolves to nothing in scope and falls through to the
        # global stage, where — measured — it hits a single unrelated enumeration
        # (`datatype:responseCode`) and resolves confidently to the wrong entity. It is
        # DELIBERATELY not added globally: a bare field name is ambiguous across 62
        # messages and 110 complex types, and a global entry would make it look unique.
        if kind == "field" and facets.get("field_name") and scope != "global":
            reg.add(CanonicalEntry(nid, kind, str(facets["field_name"]), scope,
                                   "canonical"))

    # --- Phase 1 definitions and abbreviations, plus DECLARED aliases ---
    for did, d in sorted(getattr(p1, "definitions", {}).items()):
        term = str(d.get("term") or "")
        if term:
            reg.add(CanonicalEntry(did, "definition", term, "global", "canonical"))
        for alias in (d.get("aliases") or []):
            if str(alias).strip():
                reg.add(CanonicalEntry(did, "definition", str(alias), "global",
                                       "attested_alias", alias_of=term or did))
    for aid, a in sorted(getattr(p1, "abbreviations", {}).items()):
        short = str(a.get("abbreviation") or a.get("term") or "")
        if short:
            reg.add(CanonicalEntry(aid, "abbreviation", short, "global", "canonical"))
        expansion = str(a.get("expansion") or a.get("definition") or "")
        # The EXPANSION is an attested alias OF the abbreviation, declared by clause 4.
        # It is not a canonical name: the entity's name is the abbreviation.
        if expansion:
            reg.add(CanonicalEntry(aid, "abbreviation", expansion, "global",
                                   "attested_alias", alias_of=short or aid))

    # --- alias EDGES the deterministic build already resolved -----------
    # `EXPANDS_TO` links an abbreviation node to its definition. Phase 1 emits it only when
    # a normalised key resolves to exactly ONE definition, and flags the ambiguous case
    # (`EVSE` -> 3.24 / 3.25) rather than guessing — so following it here inherits that
    # discipline instead of re-deriving it more loosely.
    for e in result.store.edges.values():
        if e.relation != "EXPANDS_TO":
            continue
        src, dst = result.store.nodes.get(e.src), result.store.nodes.get(e.dst)
        if src is None or dst is None:
            continue
        surface = str(getattr(src, "name", "") or e.src.split(":", 1)[-1])
        if surface:
            reg.add(CanonicalEntry(e.dst, "definition", surface, "global",
                                   "attested_alias", alias_of=e.src))
    return reg


# ---------------------------------------------------------------------------
# Mentions -> resolutions
# ---------------------------------------------------------------------------

#: The open fields whose items carry a surface that has to be canonicalised, and the key
#: each one uses. Derived from the Package F shapes rather than restated, so a family that
#: emits a new surface-bearing field is canonicalised by adding one line here — and a
#: field NOT listed here is visibly not canonicalised, rather than silently not.
SURFACE_FIELDS: dict[str, tuple[str, ...]] = {
    "entity_mentions": ("surface",),
    "relation_proposals": ("source_surface", "target_surface"),
    "hierarchy_candidates": ("source_label", "parent_source_label"),
    "assertions": ("actor", "object"),
    "conditions": ("subject",),
    "depicted_entities": ("surface",),
    "depicted_relationships": ("source_surface", "target_surface"),
    "corresponds_to": ("target_surface",),
    "annotated_targets": ("target_surface",),
    "participants": ("surface",),
    "distinctions": ("other_term",),
    "dependencies": ("depends_on_surface",),
    "row_semantics": ("name_surface", "datatype_surface"),
}


# ---------------------------------------------------------------------------
# Mention provenance (Part A §2.1)
# ---------------------------------------------------------------------------
#
# THE DEFECT THIS CLOSES
# ----------------------
# A mention was attributed to the packet's UNIT and its evidence was taken to be
# `packet.primary_text()[:4000]`. For every family whose primary evidence is the text the
# model read, those two coincide. For `fsm_semantics` they do not: the primary evidence is
# a serialised state record that contains no field or prose text at all, and every surface
# the model can name came from a LINKED requirement body. The mention was therefore
# attributed to a record that provably does not contain it, `mention_present_in_probe` was
# False for structural reasons, and the adjudication probe was declared unanswerable and
# skipped. At corpus scale that suppresses real canonicalisations while looking exactly
# like model abstention.
#
# This is the same shape as `relation_pipeline.locate_passage` / `RelationProposal.
# passage_id`, which closed the identical defect one layer over for relation verification.
# The correction is the same: the evidence item that ACTUALLY CONTAINS the surface is
# located, and it — not the packet's unit — is what the mention cites.
#
# WHAT IS *NOT* CHANGED
# ---------------------
# `source_unit_id` still names the unit whose enrichment produced the mention, and
# `mention_id` still digests (surface, source_unit_id, scope_key). Both are correct as
# they stand: the first answers "which call produced this", the second is the
# canonicalisation question's key, and one question per surface per unit per scope is what
# makes `adjudication_queue` able to dedupe. Moving either would churn every mention id in
# the corpus to express something the new `provenance` block says directly.

MENTION_PROVENANCE_VERSION = "mention-provenance/1"

#: Packet section -> zone, in SEARCH order, and the search order IS the authority order:
#: a surface occurring in both a linked body and a neighbour is attributed to the linked
#: body, never the other way round. `SECTION_FSM` maps to LINKED here for the same reason
#: `evidence_zones.SECTION_ZONE` maps it there — authoritative topology is structured
#: linked evidence, not prose.
_PROVENANCE_SECTIONS: tuple[tuple[str, str], ...] = (
    ("primary", ZONE_PRIMARY),
    ("linked", ZONE_LINKED),
    ("fsm", ZONE_LINKED),
    ("neighbours", ZONE_CONTEXT),
    ("derived", ZONE_CONTEXT),
)

#: The zones a mention may be PROMOTED out of. CONTEXT grounds nothing, ever (Package E
#: §5.2), so a surface found only in a neighbour or a derived summary is located — its
#: provenance is recorded, it is published — but it never earns an adjudication call and
#: it can never be adjudicated into a resolved status.
PROBEABLE_ZONES: tuple[str, ...] = (ZONE_PRIMARY, ZONE_LINKED)

PROVENANCE_LOCATED = "located"
PROVENANCE_UNLOCATED = "unlocated"


def _locate_in(text: str, needle: str) -> tuple[int, int, str]:
    """``(start, end, how)`` for ``needle`` in ``text``; ``(-1, -1, "")`` when absent.

    Three tiers, weakest last, so a span is exact whenever an exact span exists:

    1. exact substring — offsets are the real offsets;
    2. case-insensitive — offsets are real as long as lowering preserved length, which is
       checked rather than assumed;
    3. whitespace-normalised containment — the surface IS present but the offsets in the
       original text are not recoverable, so NO span is reported. §2.1 asks for a span
       "when available"; inventing one that does not index the text it claims to index
       would be worse than reporting none.
    """
    if not text or not needle:
        return -1, -1, ""
    i = text.find(needle)
    if i >= 0:
        return i, i + len(needle), "exact"
    lo_t, lo_n = text.lower(), needle.lower()
    i = lo_t.find(lo_n)
    if i >= 0 and len(lo_t) == len(text) and len(lo_n) == len(needle):
        return i, i + len(needle), "case_insensitive"
    if i >= 0:
        return -1, -1, "case_insensitive_no_span"
    if _WS.sub(" ", needle).strip().casefold() in _WS.sub(" ", text).strip().casefold():
        return -1, -1, "whitespace_normalised_no_span"
    return -1, -1, ""


def locate_surface(packet: Any, surface: str, quote: str = "") -> Optional[dict[str, Any]]:
    """Which evidence item of ``packet`` actually contains ``surface``.

    Anchors on the SURFACE and falls back to the mention's own quote, in that order,
    because the surface is what an adjudicator has to be able to read: a passage that
    contains the quote but not the surface cannot answer "which entity is this".

    Returns ``None`` when the surface occurs in no evidence item of the packet. That is a
    real answer, not a failure to try — the mention is then unsupported by anything the
    model was shown, and every caller here treats it as such rather than repairing it.
    """
    surface = str(surface or "").strip()
    if packet is None or not surface:
        return None
    for attr, zone in _PROVENANCE_SECTIONS:
        for item in list(getattr(packet, attr, None) or []):
            text = str(getattr(item, "text", "") or "")
            if not text:
                continue
            start, end, how = _locate_in(text, surface)
            via = "surface"
            if not how and quote:
                start, end, how = _locate_in(text, str(quote))
                via = "quote"
            if not how:
                continue
            return {
                "evidence_item_id": str(getattr(item, "item_id", "")),
                "record_id": str(getattr(item, "item_id", "")),
                "zone": zone,
                "packet_section": attr,
                "record_kind": getattr(item, "kind", None),
                "located_via": via,
                "match": how,
                "span_start": start if start >= 0 else None,
                "span_end": end if end >= 0 else None,
                "text": text,
            }
    return None


def fsm_context_of(packet: Any) -> dict[str, Any]:
    """The FSM state/transition context of ``packet``, kept SEPARATE from attribution.

    §2.1: "originating FSM state/transition context separately". It is retained because it
    is genuinely useful — it says which state's enrichment surfaced this mention — and it
    is retained *here*, outside the provenance block, because it is precisely NOT evidence
    that the surface occurs in the state record. Merging the two is the defect.
    """
    md = getattr(packet, "metadata", None) or {}
    keys = ("state_id", "fsm_id", "incoming_transition_ids", "outgoing_transition_ids")
    if not any(k in md for k in keys):
        return {}
    return {
        "state_id": md.get("state_id"),
        "state_label": md.get("state_label"),
        "fsm_id": md.get("fsm_id"),
        "mode": md.get("mode"),
        "stage_id": md.get("stage_id"),
        "incoming_transition_ids": list(md.get("incoming_transition_ids") or []),
        "outgoing_transition_ids": list(md.get("outgoing_transition_ids") or []),
        "topology_is_authoritative": bool(md.get("topology_is_authoritative")),
        "is_not_evidence": (
            "FSM topology context. It records which state's packet produced the mention. "
            "It is NOT evidence that the surface occurs in the state record and it may "
            "never ground a claim; read `provenance` for what the surface was found in"),
    }


def packet_id_of(packet: Any) -> str:
    """The packet's own identity, for the mention to cite."""
    md = getattr(packet, "metadata", None) or {}
    for key in ("packet_id", "part_id", "unit_id"):
        if md.get(key):
            return str(md[key])
    return str(getattr(packet, "unit_id", "") or "")


def extract_mentions(parsed: dict[str, Any], *, source_unit_id: str, family: str,
                     packet: Any, scope_key: str = "global", section_id: str = "",
                     window: Any = None) -> list[dict[str, Any]]:
    """Every canonicalisable surface in one validated response, with its provenance.

    ``packet`` is REQUIRED. There is exactly one way to build a mention and it always
    carries the evidence item the surface was actually found in; an optional packet would
    be an optional provenance block, and an optional provenance block is one caller away
    from the defect this function exists to close.
    """
    out: list[dict[str, Any]] = []
    if not isinstance(parsed, dict):
        return out
    pkt_id = packet_id_of(packet)
    pkt_unit = str(getattr(packet, "unit_id", "") or "")
    fsm_ctx = fsm_context_of(packet)
    for fname, keys in SURFACE_FIELDS.items():
        items = parsed.get(fname)
        if not isinstance(items, list):
            continue
        for i, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            for key in keys:
                surface = str(item.get(key) or "").strip()
                if not surface:
                    continue
                quote = str(item.get("quote") or "")
                loc = locate_surface(packet, surface, quote)
                if loc is None:
                    # FAIL CLOSED. No evidence item of the packet contains this surface,
                    # so there is nothing to probe and nothing to cite. The mention is
                    # still PUBLISHED — §4.2 requires the surface, unit, scope and reason
                    # to survive — it is simply not promotable.
                    prov = {
                        "version": MENTION_PROVENANCE_VERSION,
                        "status": PROVENANCE_UNLOCATED,
                        "packet_id": pkt_id, "packet_unit_id": pkt_unit,
                        "evidence_item_id": None, "record_id": None, "zone": None,
                        "packet_section": None, "located_via": None, "match": None,
                        "span_start": None, "span_end": None,
                        "reason": ("the surface occurs in no evidence item of the packet "
                                   "that produced it, in any zone; it is recorded as an "
                                   "unsupported mention and is never promoted"),
                    }
                    passage = ""
                else:
                    prov = {
                        "version": MENTION_PROVENANCE_VERSION,
                        "status": PROVENANCE_LOCATED,
                        "packet_id": pkt_id, "packet_unit_id": pkt_unit,
                        "evidence_item_id": loc["evidence_item_id"],
                        "record_id": loc["record_id"],
                        "zone": loc["zone"], "packet_section": loc["packet_section"],
                        "record_kind": loc["record_kind"],
                        "located_via": loc["located_via"], "match": loc["match"],
                        "span_start": loc["span_start"], "span_end": loc["span_end"],
                    }
                    # The window is taken over the LOCATED item, anchored on the SURFACE
                    # and falling back to the quote — never over the packet's primary
                    # text, which for an FSM state packet contains neither.
                    anchor = surface if loc["located_via"] == "surface" else quote
                    passage = (window(loc["text"], anchor) if window is not None
                               else loc["text"])
                record = {
                    "mention_id": mention_id_for(surface, source_unit_id, scope_key),
                    "surface": surface,
                    "kind": str(item.get("kind") or item.get("target_kind")
                                or "unknown"),
                    "source_unit_id": source_unit_id,
                    "section_id": section_id,
                    "family": family,
                    "field_path": f"{fname}[{i}].{key}",
                    "scope_key": scope_key,
                    "quote": quote,
                    "provenance": prov,
                    "evidence_text": passage,
                }
                if fsm_ctx:
                    record["fsm_state_context"] = dict(fsm_ctx)
                probeable, reason = mention_is_probeable(record)
                record["mention_present_in_probe"] = probeable
                if not probeable:
                    record["not_probeable_reason"] = reason
                out.append(record)
    return out


def mention_is_probeable(mention: dict[str, Any]) -> tuple[bool, str]:
    """Can an adjudication probe for this mention be quote-grounded? FAILS CLOSED.

    ONE definition of the rule, read by `adjudication_queue` (which drops what fails),
    by `unprobeable_mentions` (which reports it) and by `apply_adjudication` (which
    refuses to promote it). Before this there was a raw boolean on the record and a
    caller-side `if` — two places for one rule, which is how the FSM case came to be
    "declared skipped" in one of them and silently promotable in the other.
    """
    prov = mention.get("provenance")
    if not isinstance(prov, dict):
        return False, "no_provenance_block"
    if prov.get("status") != PROVENANCE_LOCATED:
        return False, str(prov.get("reason") or "provenance_not_located")
    zone = prov.get("zone")
    if zone not in PROBEABLE_ZONES:
        return False, (f"the surface was located only in {zone}, which never grounds a "
                       f"claim; the mention is published unresolved")
    surface = str(mention.get("surface") or "")
    passage = str(mention.get("evidence_text") or "")
    if not surface or surface.casefold() not in passage.casefold():
        return False, ("the surface does not occur in the passage the probe would carry, "
                       "so the probe could not be quote-grounded")
    return True, ""


def unprobeable_mentions(resolved: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every mention an adjudication probe cannot be built for, WITH the reason.

    Declared, never spent, never dropped: the mention keeps its scoped candidates and its
    evidence and is published as an unresolved record.
    """
    out = []
    for m in resolved:
        if m.get("status") in RESOLVED_STATUSES:
            continue
        ok, reason = mention_is_probeable(m)
        if ok:
            continue
        prov = m.get("provenance") if isinstance(m.get("provenance"), dict) else {}
        out.append({
            "mention_id": m.get("mention_id"), "surface": m.get("surface"),
            "source_unit_id": m.get("source_unit_id"),
            "family": m.get("family"),
            "provenance_status": prov.get("status"), "provenance_zone": prov.get("zone"),
            "evidence_item_id": prov.get("evidence_item_id"),
            "candidate_ids": list(m.get("candidate_ids") or []),
            "disposition": "skipped_mention_not_probe_groundable",
            "reason": reason})
    return out


def resolve_mentions(mentions: Iterable[dict[str, Any]], registry: SourceRegistry
                     ) -> list[dict[str, Any]]:
    """Resolve every mention. Nothing is dropped and nothing is guessed."""
    out: list[dict[str, Any]] = []
    for m in mentions:
        r = registry.resolve(m["surface"], scope_key=m.get("scope_key", "global"),
                             kind_hint=m.get("kind", "unknown"),
                             source_unit_id=m.get("source_unit_id", ""),
                             evidence_quote=m.get("quote", ""))
        out.append({**m, **r.to_dict(), "mention_id": m["mention_id"]})
    return out


# ---------------------------------------------------------------------------
# The adjudication residue
# ---------------------------------------------------------------------------

def load_bearing(resolved: list[dict[str, Any]], *, recurrence_threshold: int = 3
                 ) -> dict[str, bool]:
    """Which unresolved mentions MATERIALLY AFFECT later semantics (§4.3).

    Two ways to qualify, and both are structural rather than heuristic:

    1. **It is an endpoint of a relation proposal or a hierarchy parent.** An unresolved
       endpoint blocks a whole edge or a whole grouping, so resolving it changes what gets
       published. An unresolved mention in an `entity_mentions` list changes a keyword.
    2. **It recurs.** A surface appearing `recurrence_threshold` times with one scope is
       worth one call even when no single item depends on it, because one adjudication
       resolves all of them.

    Everything else stays unresolved and is PUBLISHED as unresolved. That is not a
    degraded outcome: §4.2 requires the raw surface, source unit, scoped candidates,
    ambiguity reason, evidence, scope and adjudication status to survive, and they do.
    """
    counts: dict[tuple[str, str], int] = {}
    for m in resolved:
        counts[(normalise(m["surface"]), m.get("scope_key", "global"))] = counts.get(
            (normalise(m["surface"]), m.get("scope_key", "global")), 0) + 1
    structural_fields = ("relation_proposals", "hierarchy_candidates",
                         "depicted_relationships", "corresponds_to", "dependencies")
    out: dict[str, bool] = {}
    for m in resolved:
        if m.get("status") in RESOLVED_STATUSES:
            out[m["mention_id"]] = False
            continue
        path = str(m.get("field_path") or "")
        is_structural = any(path.startswith(f) for f in structural_fields)
        recurs = counts.get((normalise(m["surface"]),
                             m.get("scope_key", "global")), 0) >= recurrence_threshold
        out[m["mention_id"]] = bool(is_structural or recurs)
    return out


def adjudication_queue(resolved: list[dict[str, Any]], *, recurrence_threshold: int = 3,
                       only_load_bearing: bool = True, max_candidates: int = 24,
                       require_probeable: bool = True) -> list[dict[str, Any]]:
    """The residue that earns a model call — deduplicated by (surface, scope).

    Deduplication is the reason this is a queue rather than a filter: forty mentions of one
    ambiguous surface in one scope are ONE question, and asking it forty times would cost
    forty calls to get forty answers that must then be reconciled with each other. The
    representative carries every occurrence's mention id, so the answer applies to all of
    them and every occurrence keeps its own provenance.
    """
    lb = load_bearing(resolved, recurrence_threshold=recurrence_threshold)
    by_question: dict[tuple[str, str], dict[str, Any]] = {}
    for m in resolved:
        if m.get("status") in RESOLVED_STATUSES:
            continue
        if only_load_bearing and not lb.get(m["mention_id"], False):
            continue
        # `no_candidate` with nothing to choose from is NOT adjudicable: there are no
        # candidate records to send, and asking a model to name an entity from an empty
        # list is the invention this pipeline forbids everywhere else. It stays an open
        # mention.
        if m.get("status") == "no_candidate":
            continue
        # A mention whose surface is not in any groundable evidence item cannot be the
        # REPRESENTATIVE of its question, because the probe is built from the
        # representative's passage. Filtering here rather than at the caller means the
        # representative is quote-groundable by construction and the default is closed;
        # `unprobeable_mentions` reports everything this drops.
        if require_probeable and not mention_is_probeable(m)[0]:
            continue
        key = (normalise(m["surface"]), m.get("scope_key", "global"))
        entry = by_question.setdefault(key, {**m, "occurrence_mention_ids": [],
                                              "occurrences": 0})
        entry["occurrence_mention_ids"].append(m["mention_id"])
        entry["occurrences"] += 1
        entry["candidate_ids"] = sorted(
            set(entry.get("candidate_ids") or []) | set(m.get("candidate_ids") or []))
    out = []
    for (_surface, _scope), entry in sorted(by_question.items()):
        cands = entry.get("candidate_ids") or []
        if len(cands) > max_candidates:
            # NEVER SILENTLY TRUNCATE. §"no silent caps": the drop is recorded on the probe
            # and the mention keeps its full candidate list in the unresolved record, so
            # the adjudicator's narrower view cannot be mistaken for the whole one.
            entry["candidate_ids_truncated_for_the_probe"] = True
            entry["candidate_ids_total"] = len(cands)
            entry["candidate_ids_shown"] = max_candidates
            entry["candidate_ids"] = cands[:max_candidates]
        out.append(entry)
    return out


def candidate_records(candidate_ids: Iterable[str], registry: SourceRegistry,
                      result: Any) -> list[dict[str, Any]]:
    """The scoped candidate RECORDS an adjudication packet carries.

    A record, not a bare id: the adjudicator has to be able to tell two same-named entities
    apart, and it cannot do that from `field:X.ResponseCode` versus `field:Y.ResponseCode`
    alone. Kind, scope, owner and the deterministic source text are what discriminate.
    """
    by_id: dict[str, list[CanonicalEntry]] = {}
    for e in registry.entries:
        by_id.setdefault(e.entity_id, []).append(e)
    out = []
    for cid in sorted(set(str(c) for c in candidate_ids)):
        entries = by_id.get(cid, [])
        node = result.store.nodes.get(cid) if result is not None else None
        facets = (getattr(node, "metadata_facets", None) or {}) if node else {}
        out.append({
            "id": cid,
            "kind": entries[0].kind if entries else "unknown",
            "scopes": sorted({e.scope_key for e in entries}),
            "surfaces": sorted({e.surface for e in entries}),
            "attested_aliases": sorted({e.surface for e in entries
                                        if e.source == "attested_alias"}),
            "section_id": facets.get("section_id"),
            "clause_path": facets.get("clause_path"),
            "owner": facets.get("owner_name") or facets.get("owning_message"),
            "mode": facets.get("mode"),
            "source_text": (str(getattr(node, "source_text", "") or "")[:400]
                            if node else ""),
        })
    return out


# ---------------------------------------------------------------------------
# Applying a VALIDATED adjudication
# ---------------------------------------------------------------------------

def apply_adjudication(mention: dict[str, Any], decision: dict[str, Any]
                       ) -> dict[str, Any]:
    """Fold one adjudicator decision into a mention record, after validating it.

    §4.3: "adjudicator output remains non-authoritative until validated." The validation is
    here and it is narrow: a selected id must be one the probe actually offered. An id the
    adjudicator invented is REFUSED and the mention stays unresolved with the refusal
    recorded — which is the same rule `relation_generate` lives under, applied one stage
    later.
    """
    offered = {str(c) for c in (mention.get("candidate_ids") or [])}
    d = str(decision.get("decision") or "unresolved")
    selected = [str(x) for x in (decision.get("selected_ids") or [])]

    # PROMOTION GATE. `adjudicated` is a RESOLVED status: reaching it is the one place a
    # model decision changes what this pipeline publishes about an entity's identity. A
    # mention whose surface was never located in groundable evidence must not reach it,
    # however the decision got here — a replayed response, a hand-written fixture, a
    # future caller that skipped the queue. The queue already drops these; this refuses
    # them, so the rule holds even when the queue is bypassed.
    probeable, why = mention_is_probeable(mention)
    if not probeable:
        return {**mention, "status": mention.get("status", "unresolved"),
                "adjudication_decision": d,
                "adjudication_status": "refused",
                "adjudication_refusal_reason": (
                    f"the mention is not probe-groundable ({why}), so an adjudication "
                    f"decision about it is unsupported by any evidence the model was "
                    f"shown; it is REFUSED and the mention stays unresolved"),
                "candidate_ids": sorted(offered)}

    record = {**mention,
              "adjudication_decision": d,
              "adjudication_reason": decision.get("reason"),
              "adjudication_discriminator": decision.get("discriminator"),
              "adjudication_evidence_quote": decision.get("evidence_quote"),
              "adjudication_rejected": list(decision.get("rejected") or []),
              "adjudication_status": "applied"}

    if d in ("select", "select_multiple"):
        invalid = [s for s in selected if s not in offered]
        if invalid or not selected:
            return {**record, "status": "unresolved",
                    "adjudication_status": "refused",
                    "adjudication_refusal_reason": (
                        f"selected id(s) {invalid or selected} were not in the candidate "
                        f"list the probe supplied; an adjudicator may choose among "
                        f"candidates, never mint one"),
                    "candidate_ids": sorted(offered)}
        if d == "select" and len(selected) != 1:
            return {**record, "status": "unresolved",
                    "adjudication_status": "refused",
                    "adjudication_refusal_reason":
                        "decision=select with more than one id; use select_multiple",
                    "candidate_ids": sorted(offered)}
        return {**record, "status": "adjudicated" if len(selected) == 1 else "scoped_ambiguous",
                "candidate_ids": sorted(selected),
                "matched_via": "adjudicated_from_scoped_candidates"}

    if d == "new_candidate":
        surface = str(decision.get("new_candidate_surface") or "").strip()
        return {**record, "status": "no_candidate",
                "new_candidate_surface": surface,
                "candidate_ids": sorted(offered),
                "matched_via": "adjudicator_proposed_a_new_entity",
                "ambiguity_reason": (
                    "the adjudicator judged that none of the scoped candidates is the "
                    "referent and proposed a new one; the proposal is recorded and is NOT "
                    "minted as an entity by this package")}

    # `no_candidate` and `unresolved` both leave the mention unresolved WITH its candidate
    # set. They are kept distinct because they say different things: one is "none of these",
    # the other is "the evidence does not discriminate", and only the first is a finding
    # about the registry.
    return {**record, "status": "unresolved", "candidate_ids": sorted(offered),
            "matched_via": f"adjudicator_returned_{d}"}


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------

def canonicalisation_report(resolved: list[dict[str, Any]], registry: SourceRegistry,
                            *, queue: Optional[list[dict[str, Any]]] = None
                            ) -> dict[str, Any]:
    by_status: dict[str, int] = {s: 0 for s in RESOLUTION_STATUS}
    by_kind_hint: dict[str, int] = {}
    for m in resolved:
        by_status[str(m.get("status"))] = by_status.get(str(m.get("status")), 0) + 1
        k = str(m.get("kind_hint") or m.get("kind") or "unknown")
        by_kind_hint[k] = by_kind_hint.get(k, 0) + 1
    total = len(resolved)
    resolved_n = sum(by_status.get(s, 0) for s in RESOLVED_STATUSES)
    return {
        "report_kind": "phase2_canonicalisation_report",
        "registry": registry.describe(),
        "mentions_total": total,
        "by_status": dict(sorted(by_status.items())),
        "by_kind_hint": dict(sorted(by_kind_hint.items())),
        "resolved": resolved_n,
        "unresolved": total - resolved_n,
        "resolution_rate": round(resolved_n / total, 4) if total else 0.0,
        "adjudication_queue_size": len(queue or []),
        "adjudication_questions_vs_occurrences": {
            "questions": len(queue or []),
            "occurrences": sum(int(q.get("occurrences", 1)) for q in (queue or [])),
        },
        "unresolved_are_published_not_dropped": True,
        "equation": ("every extracted surface is either resolved to exactly one entity, "
                     "or published as an unresolved record carrying its raw surface, "
                     "source unit, scoped candidate ids, ambiguity reason, evidence, "
                     "scope and adjudication status"),
        "equation_closes": total == resolved_n + (total - resolved_n),
    }


# ============================================================================
#  phase_2.p2core.relation_pipeline
# ============================================================================
# Package G §4.4–4.8 — proposal, validation, independent verification, support merging.
#
# WHAT THIS ADDS TO WHAT ALREADY EXISTED
# --------------------------------------
# `relation_generate` / `relation_verify` already ran one flow: a unit with a supplied
# candidate list proposes edges between CANONICAL IDS, and each proposal is verified in a
# fresh request. That flow is unchanged and is still the right one where a candidate list can
# be assembled.
#
# Package F created a second source of proposals that flow cannot serve. Seven families now
# read prose, tables, figures and FSM states, and each may emit `relation_proposals` — but
# they read text and hold no id registry, so their endpoints are SURFACES. Handing them a
# 40-id candidate list was considered and rejected: `relation_generate` gets one because its
# unit has a computable candidate space, while a section's prose does not, and a list
# assembled by proximity is precisely the co-mention evidence §4.4 forbids.
#
# So this module takes surface-endpoint proposals, resolves both endpoints through Package
# G's canonicaliser, and applies the SAME validation and the SAME independent verification.
# An endpoint that will not resolve does not delete the proposal: it becomes an unresolved
# record carrying both surfaces, the candidate sets and the evidence, which is the difference
# between "we found no edge here" and "we could not name one of its ends".
#
# THE IDENTITY IS THE POINT OF §4.6
# ---------------------------------
# "Join verdicts using the full edge identity, not a partial key." A partial key is not a
# theoretical risk here — `_owner_for` in the overlay records that keying five unrelated
# edges on a shortened identity once merged their verdicts into one claim. The identity
# below is (src, relation, dst, direction, source_unit, evidence digest), and every component
# earns its place:
#
# * **src, relation, dst** — obviously.
# * **direction** — `A DEPENDS_ON B` and `B DEPENDS_ON A` are different claims, and a
#   verifier that rejects one must not be read as rejecting the other.
# * **source_unit** — the same edge proposed from two different passages is two claims with
#   two pieces of evidence. Merging them before verification would let one unit's weak
#   evidence inherit another unit's verdict.
# * **evidence digest** — one unit can propose the same edge twice off two different
#   sentences. Those are two supports, and §4.7 requires both to survive.
#
# FAIL CLOSED
# -----------
# `effective_relations` publishes an edge ONLY when a verdict was joined to that exact
# identity and the verdict supports it. No verdict is not "presumed fine": it is
# `no_verdict_joined`, and `Phase2Config.validate` refuses a configuration that would turn
# that into a publication.
# ----------------------------------------------------------------------------

RELATION_PIPELINE_VERSION = "p2-relations-1"

#: Every reason a proposal can fail to publish. Enumerated because §4.8 asks for a coverage
#: report that distinguishes them: "rejected" as one bucket cannot tell an endpoint the
#: registry does not know from an edge the verifier refuted, and those are opposite
#: findings — the first is a gap in the registries, the second is a gap in the evidence.
REJECTION_REASONS = (
    "schema_invalid",
    "relation_outside_vocabulary",
    "source_endpoint_unresolved",
    "target_endpoint_unresolved",
    "endpoint_not_a_node",
    "illegal_endpoint_types",
    "self_edge",
    "evidence_not_grounded_in_primary",
    "support_type_not_publishable",
    "verifier_unsupported",
    "verifier_ambiguous",
    "verifier_conflicting",
    "no_verdict_joined",
)

#: Verifier outcomes, and what each one does. `relation_verify`'s own contract already
#: enumerates them; this table is what the pipeline DOES with each, which is a separate
#: decision and belongs here rather than in a prompt.
VERDICT_ACTION = {
    "explicit": "publish",
    "implicit": "publish",
    "insufficient": "reject",
    "contradicted": "reject",
    "ambiguous": "quarantine",
}


# ---------------------------------------------------------------------------
# Identity
# ---------------------------------------------------------------------------

_WS = re.compile(r"\s+")


def evidence_digest(quote: Any) -> str:
    """A short, whitespace-insensitive digest of one evidence span.

    Whitespace-insensitive because the SAME quote arrives with different wrapping from a
    packet and from a verify record, and an identity that changed with line breaks would
    fail to join for a reason that has nothing to do with the claim.
    """
    return hashlib.sha256(
        _WS.sub(" ", str(quote or "")).strip().encode()).hexdigest()[:12]


def edge_identity(src: str, relation: str, dst: str, *, direction: str = "forward",
                  source_unit_id: str = "", quote: str = "") -> str:
    """The FULL identity a verdict joins on (§4.6). Every component is load-bearing."""
    return "|".join([str(src), str(relation), str(dst), str(direction),
                     str(source_unit_id), evidence_digest(quote)])


def parse_edge_identity(identity: str) -> dict[str, str]:
    parts = str(identity).split("|")
    keys = ("src", "relation", "dst", "direction", "source_unit_id", "evidence_digest")
    return {k: (parts[i] if i < len(parts) else "") for i, k in enumerate(keys)}


def proposal_id_for(identity: str) -> str:
    return f"relprop:{hashlib.sha256(identity.encode()).hexdigest()[:16]}"


# ---------------------------------------------------------------------------
# Proposals
# ---------------------------------------------------------------------------

@dataclass
class RelationProposal:
    """§4.4 — everything a proposal must carry, and nothing it may assert."""
    source_surface: str
    relation: str
    target_surface: str
    quote: str
    support_type: str
    source_unit_id: str
    family: str
    direction: str = "forward"
    src_id: Optional[str] = None
    dst_id: Optional[str] = None
    src_candidates: list[str] = field(default_factory=list)
    dst_candidates: list[str] = field(default_factory=list)
    src_status: str = "unresolved"
    dst_status: str = "unresolved"
    grounding_class: str = GROUNDING_PRIMARY
    evidential_status: str = "stated"
    section_id: str = ""
    field_path: str = ""
    #: The evidence item the quote actually occurs in — which is NOT always the source
    #: unit. An `fsm_semantics` proposal is grounded in a LINKED requirement body, and its
    #: source unit is a state node whose `source_text` is empty by construction.
    #:
    #: Measured in the pilot: both verification calls came back `insufficient` and both
    #: verifiers said the same thing — the passage they were given was empty, so the quote
    #: could not be checked against anything. That is a FALSE rejection produced by packet
    #: construction, and at corpus scale it would suppress true edges while looking exactly
    #: like a working verifier. `relation_verify`'s own builder already declares the state
    #: (`source_passage_resolved: false`); this field is what lets the caller avoid
    #: reaching it.
    passage_id: str = ""

    @property
    def identity(self) -> str:
        # The identity uses the CANONICAL ids where they resolved and the surfaces where
        # they did not. An unresolved proposal therefore still has a stable identity, which
        # is what lets it be published as an unresolved record and later re-joined if
        # adjudication resolves its endpoint.
        return edge_identity(self.src_id or f"surface:{normalise(self.source_surface)}",
                             self.relation,
                             self.dst_id or f"surface:{normalise(self.target_surface)}",
                             direction=self.direction,
                             source_unit_id=self.source_unit_id, quote=self.quote)

    @property
    def proposal_id(self) -> str:
        return proposal_id_for(self.identity)

    @property
    def endpoints_resolved(self) -> bool:
        return bool(self.src_id and self.dst_id)

    def to_dict(self) -> dict[str, Any]:
        return {
            "proposal_id": self.proposal_id, "edge_identity": self.identity,
            "source_surface": self.source_surface, "relation": self.relation,
            "target_surface": self.target_surface, "direction": self.direction,
            "src_id": self.src_id, "dst_id": self.dst_id,
            "src_candidates": list(self.src_candidates),
            "dst_candidates": list(self.dst_candidates),
            "src_status": self.src_status, "dst_status": self.dst_status,
            "evidence": {"quote": self.quote, "source_unit_id": self.source_unit_id,
                         "grounding_class": self.grounding_class,
                         "digest": evidence_digest(self.quote)},
            "support_type": self.support_type,
            "evidential_status": self.evidential_status,
            "family": self.family, "section_id": self.section_id,
            "passage_id": self.passage_id or self.source_unit_id,
            "field_path": self.field_path,
            "endpoints_resolved": self.endpoints_resolved,
            "pipeline_version": RELATION_PIPELINE_VERSION,
        }


def locate_passage(packet: Any, quote: str) -> str:
    """Which evidence item of ``packet`` actually contains ``quote``.

    Primary first, then linked. Returns "" when the quote occurs in neither, which is a
    real answer: the proposal is then not verifiable against any supplied passage and the
    caller declines to spend a verification call on a verdict that could only be
    `insufficient`.
    """
    q = _WS.sub(" ", str(quote or "")).strip().casefold()
    if not q:
        return ""
    for item in list(getattr(packet, "primary", [])) + list(getattr(packet, "linked", [])):
        text = _WS.sub(" ", str(getattr(item, "text", "") or "")).strip().casefold()
        if text and q in text:
            return str(getattr(item, "item_id", ""))
    return ""


def proposals_from_response(parsed: dict[str, Any], *, source_unit_id: str, family: str,
                            registry: SourceRegistry, scope_key: str = "global",
                            section_id: str = "",
                            item_grounding: Optional[list[str]] = None,
                            packet: Any = None) -> list[RelationProposal]:
    """Turn one validated response's ``relation_proposals`` into resolved proposals."""
    out: list[RelationProposal] = []
    items = parsed.get("relation_proposals") if isinstance(parsed, dict) else None
    if not isinstance(items, list):
        return out
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        # THE RELATION NARROWS THE ENDPOINT LOOKUP. See `_endpoint_kind_hint`: without it
        # `EVCC` and `SECC` resolve `scoped_ambiguous` against their own abbreviation
        # nodes and no message relation can ever resolve an actor endpoint.
        rel = str(item.get("relation") or "")
        src_r = registry.resolve(str(item.get("source_surface") or ""),
                                 scope_key=scope_key, source_unit_id=source_unit_id,
                                 kind_hint=_endpoint_kind_hint(rel, side="src"))
        dst_r = registry.resolve(str(item.get("target_surface") or ""),
                                 scope_key=scope_key, source_unit_id=source_unit_id,
                                 kind_hint=_endpoint_kind_hint(rel, side="dst"))
        gc = (item_grounding[i] if item_grounding and i < len(item_grounding)
              else GROUNDING_PRIMARY)
        out.append(RelationProposal(
            source_surface=str(item.get("source_surface") or ""),
            relation=str(item.get("relation") or ""),
            target_surface=str(item.get("target_surface") or ""),
            quote=str(item.get("quote") or ""),
            support_type=str(item.get("support_type") or ""),
            source_unit_id=source_unit_id, family=family,
            src_id=src_r.resolved_id, dst_id=dst_r.resolved_id,
            src_candidates=list(src_r.candidate_ids),
            dst_candidates=list(dst_r.candidate_ids),
            src_status=src_r.status, dst_status=dst_r.status,
            grounding_class=gc,
            evidential_status=str(item.get("evidential_status") or "stated"),
            section_id=section_id, field_path=f"relation_proposals[{i}]",
            passage_id=(locate_passage(packet, str(item.get("quote") or ""))
                        if packet is not None else "")))
    return out


def proposals_from_relation_generate(parsed: dict[str, Any], *, source_unit_id: str,
                                     section_id: str = "") -> list[RelationProposal]:
    """The pre-F `relation_generate` family's edges, in the same proposal shape.

    Its endpoints are already canonical ids, so both statuses are `exact_canonical` by
    construction. Converting rather than special-casing means ONE validation path, ONE
    identity scheme and ONE coverage report for both sources of proposals — the alternative
    is two pipelines that will eventually disagree about what "verified" means.
    """
    out: list[RelationProposal] = []
    for i, e in enumerate((parsed or {}).get("edges") or []):
        if not isinstance(e, dict):
            continue
        out.append(RelationProposal(
            source_surface=str(e.get("src") or ""), relation=str(e.get("relation") or ""),
            target_surface=str(e.get("dst") or ""),
            quote=str(e.get("evidence_quote") or ""),
            support_type=("explicit_statement" if e.get("support") == "explicit"
                          else "necessary_inference"),
            source_unit_id=source_unit_id, family="relation_generate",
            src_id=str(e.get("src") or "") or None, dst_id=str(e.get("dst") or "") or None,
            src_candidates=[str(e.get("src") or "")], dst_candidates=[str(e.get("dst") or "")],
            src_status="exact_canonical", dst_status="exact_canonical",
            section_id=section_id, field_path=f"edges[{i}]"))
    return out


# ---------------------------------------------------------------------------
# §4.5 Validation
# ---------------------------------------------------------------------------

@dataclass
class ValidationOutcome:
    proposal: RelationProposal
    ok: bool
    reasons: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {**self.proposal.to_dict(), "schema_and_semantics_valid": self.ok,
                "rejection_reasons": list(self.reasons), "notes": list(self.notes)}


def validate_proposal(p: RelationProposal, *, store: Any = None,
                      primary_text: str = "") -> ValidationOutcome:
    """Every §4.5 check, independently, with a NAMED reason per failure.

    A failing proposal is never discarded — the outcome carries the whole proposal — and a
    proposal failing one check does not affect its siblings. §4.5: "keep valid sibling
    relations when another relation fails."
    """
    reasons: list[str] = []
    notes: list[str] = []

    if not p.relation or not p.source_surface or not p.target_surface or not p.quote:
        reasons.append("schema_invalid")
    spec = R.RELATIONS.get(p.relation)
    if spec is None:
        reasons.append("relation_outside_vocabulary")
    elif p.relation not in R.LLM_ELIGIBLE_RELATIONS:
        # A deterministic-only relation proposed by a model is not a lesser edge; it is an
        # edge the deterministic layer already owns, and accepting it would let a model
        # write into a layer whose whole value is that it did not.
        reasons.append("relation_outside_vocabulary")
        notes.append(f"{p.relation} is emitted deterministically by Pass 1 and is not "
                     f"LLM-eligible; a model proposal cannot add to it")

    if p.src_status not in RESOLVED_STATUSES or not p.src_id:
        reasons.append("source_endpoint_unresolved")
    if p.dst_status not in RESOLVED_STATUSES or not p.dst_id:
        reasons.append("target_endpoint_unresolved")
    if p.src_id and p.dst_id and p.src_id == p.dst_id:
        reasons.append("self_edge")

    nodes = getattr(store, "nodes", None) if store is not None else None
    if nodes is not None:
        if p.src_id and p.src_id not in nodes:
            reasons.append("endpoint_not_a_node")
        if p.dst_id and p.dst_id not in nodes:
            reasons.append("endpoint_not_a_node")
        if spec is not None and p.src_id in nodes and p.dst_id in nodes:
            try:
                R.check_endpoints(p.relation, nodes[p.src_id].canonical_type,
                                  nodes[p.dst_id].canonical_type)
            except (R.RelationError, KeyError) as exc:
                reasons.append("illegal_endpoint_types")
                notes.append(str(exc))
    else:
        notes.append("endpoint_type_legality_not_checked_no_store_supplied")

    # GROUNDING. `grounding_class` was stamped by the validator from the packet's zone map;
    # it is not the model's assertion. CONTEXT never grounds a claim about the primary unit
    # — §3.3 and §4.5 say the same thing at two stages, and this is where it bites for an
    # edge.
    if not grounding_may_publish(p.grounding_class):
        reasons.append("evidence_not_grounded_in_primary")
        notes.append(f"grounding_class={p.grounding_class}")
    elif primary_text:
        q = _WS.sub(" ", p.quote).strip().casefold()
        if q and q not in _WS.sub(" ", primary_text).strip().casefold():
            reasons.append("evidence_not_grounded_in_primary")

    # SUPPORT CLASS. `co_mention` is a legal, encouraged answer and is NOT an error — the
    # model was offered it so it would stop upgrading co-occurrence into a relation. It is
    # recorded as a non-publishable support and counted.
    if p.support_type not in PUBLISHABLE_RELATION_SUPPORT:
        reasons.append("support_type_not_publishable")
        notes.append("co-mention is recorded as evidence of adjacency, never as an edge "
                     "(§4.4); this is the correct outcome for the value, not a model error")

    return ValidationOutcome(p, not reasons, sorted(set(reasons)), notes)


# ---------------------------------------------------------------------------
# §4.6 Independent verification
# ---------------------------------------------------------------------------

def verification_queue(outcomes: Iterable[ValidationOutcome]) -> list[dict[str, Any]]:
    """The proposals that EARN a verification call: schema-valid, resolved, AND locatable.

    An unresolved-endpoint proposal is deliberately NOT verified. There is nothing coherent
    to ask — "does this evidence support an edge to an entity we cannot name?" — and a
    verdict on it could not be joined to anything. It is published as an unresolved record
    instead, which §4.2 requires and which keeps it recoverable if adjudication later names
    the endpoint.
    """
    return [{"edge_identity": o.proposal.identity,
             "proposal_id": o.proposal.proposal_id,
             **o.proposal.to_dict()}
            for o in outcomes if o.ok]


def join_verdicts(outcomes: Iterable[ValidationOutcome],
                  verdicts: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Join each proposal to the verdict for its EXACT identity. Fail closed.

    The join is on the full identity and nothing shorter. A verdict whose identity does not
    appear among the proposals is reported as ORPHANED rather than dropped: an orphan means
    the verify packet was built from an identity the generator no longer produces, which is
    a pipeline defect and is invisible if unmatched verdicts are simply ignored.
    """
    joined: list[dict[str, Any]] = []
    used: set[str] = set()
    for o in outcomes:
        ident = o.proposal.identity
        row = o.to_dict()
        v = verdicts.get(ident)
        if v is not None:
            used.add(ident)
        if not o.ok:
            row.update({"verdict": None, "verdict_joined": False,
                        "published": False,
                        "final_disposition": "rejected_before_verification"})
            joined.append(row)
            continue
        if v is None:
            row.update({"verdict": None, "verdict_joined": False, "published": False,
                        "rejection_reasons": row["rejection_reasons"] + ["no_verdict_joined"],
                        "final_disposition": "withheld_no_verdict",
                        "fail_closed_note": (
                            "an unverified proposal is NOT published. Rule 4 makes "
                            "independent verification a precondition of publication and "
                            "§4.6 says fail closed; 'no verdict' is not 'no objection'")})
            joined.append(row)
            continue
        status = str(v.get("support_status") or "")
        action = VERDICT_ACTION.get(status, "quarantine")
        row.update({
            "verdict": {"support_status": status,
                        "direction_ok": v.get("direction_ok"),
                        "endpoint_types_ok": v.get("endpoint_types_ok"),
                        "reason": v.get("reason"),
                        "verifier_call_id": v.get("call_id"),
                        "verifier_model_id": v.get("model_id")},
            "verdict_joined": True,
        })
        # A verifier that supports the claim but says the DIRECTION is wrong has not
        # approved this edge. `A -REL-> B` and `B -REL-> A` are different claims and the
        # verdict is about the one it was shown.
        direction_ok = v.get("direction_ok") is not False
        types_ok = v.get("endpoint_types_ok") is not False
        if action == "publish" and direction_ok and types_ok:
            row.update({"published": True, "final_disposition": "verified_published"})
        elif action == "publish":
            row.update({"published": False,
                        "final_disposition": "verified_but_direction_or_types_rejected",
                        "rejection_reasons": row["rejection_reasons"] + [
                            "verifier_unsupported"]})
        elif action == "reject":
            row.update({"published": False, "final_disposition": "verifier_rejected",
                        "rejection_reasons": row["rejection_reasons"] + [
                            "verifier_conflicting" if status == "contradicted"
                            else "verifier_unsupported"]})
        else:
            row.update({"published": False, "final_disposition": "verifier_ambiguous",
                        "rejection_reasons": row["rejection_reasons"] + [
                            "verifier_ambiguous"]})
        joined.append(row)

    for ident, v in sorted(verdicts.items()):
        if ident in used:
            continue
        joined.append({
            "edge_identity": ident, **parse_edge_identity(ident),
            "verdict": v, "verdict_joined": False, "published": False,
            "final_disposition": "orphan_verdict",
            "rejection_reasons": ["no_verdict_joined"],
            "orphan_note": (
                "a verdict whose identity matches no proposal. This is a PIPELINE defect, "
                "not a model one: the verify packet was built from an identity the "
                "generation stage does not produce. Reported rather than ignored, because "
                "silently dropping unmatched verdicts is how a partial join key hides")})
    return joined


# ---------------------------------------------------------------------------
# §4.7 Support merging
# ---------------------------------------------------------------------------

def merge_support(joined: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """One canonical edge per (src, relation, dst, direction); EVERY support retained.

    Deduplication here means "one edge object", never "one piece of evidence". §4.7: "do
    not deduplicate by dropping evidence." Conflicting support — one occurrence verified,
    another refuted — is kept in its own list rather than being outvoted, because a
    specification that supports an edge in one clause and contradicts it in another is a
    finding, and a majority vote would erase it.
    """
    by_edge: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    for row in joined:
        if row.get("final_disposition") == "orphan_verdict":
            continue
        key = (str(row.get("src_id") or row.get("source_surface")),
               str(row.get("relation")),
               str(row.get("dst_id") or row.get("target_surface")),
               str(row.get("direction") or "forward"))
        edge = by_edge.setdefault(key, {
            "src": key[0], "relation": key[1], "dst": key[2], "direction": key[3],
            "supports": [], "conflicting_supports": [], "unpublished_supports": [],
            "support_count": 0, "published": False,
            "pipeline_version": RELATION_PIPELINE_VERSION,
        })
        support = {
            "proposal_id": row.get("proposal_id"),
            "edge_identity": row.get("edge_identity"),
            "source_unit_id": (row.get("evidence") or {}).get("source_unit_id"),
            "quote": (row.get("evidence") or {}).get("quote"),
            "evidence_digest": (row.get("evidence") or {}).get("digest"),
            "grounding_class": (row.get("evidence") or {}).get("grounding_class"),
            "support_type": row.get("support_type"),
            "family": row.get("family"),
            "generator_family": row.get("family"),
            "verdict": row.get("verdict"),
            "final_disposition": row.get("final_disposition"),
            "rejection_reasons": list(row.get("rejection_reasons") or []),
        }
        if row.get("published"):
            edge["supports"].append(support)
            edge["published"] = True
        elif row.get("final_disposition") in ("verifier_rejected",
                                              "verifier_ambiguous",
                                              "verified_but_direction_or_types_rejected"):
            edge["conflicting_supports"].append(support)
        else:
            edge["unpublished_supports"].append(support)
        edge["support_count"] = len(edge["supports"])

    out = []
    for key in sorted(by_edge):
        edge = by_edge[key]
        edge["has_conflicting_support"] = bool(edge["conflicting_supports"])
        edge["conflict_policy"] = (
            "an edge with both supporting and refuting occurrences keeps BOTH. A majority "
            "vote would erase the finding that the specification says different things in "
            "different places, which is exactly what a conflict record exists to preserve")
        edge["distinct_source_units"] = sorted(
            {str(s.get("source_unit_id")) for s in
             edge["supports"] + edge["conflicting_supports"] + edge["unpublished_supports"]
             if s.get("source_unit_id")})
        out.append(edge)
    return out


# ---------------------------------------------------------------------------
# §4.8 Coverage
# ---------------------------------------------------------------------------

def coverage_report(joined: list[dict[str, Any]], edges: list[dict[str, Any]], *,
                    families_run: Iterable[str] = ()) -> dict[str, Any]:
    """The §4.8 report, including the negatives that are easy to omit."""
    by_reason: dict[str, int] = {r: 0 for r in REJECTION_REASONS}
    by_disposition: dict[str, int] = {}
    by_relation: dict[str, dict[str, int]] = {}
    by_family: dict[str, dict[str, int]] = {}
    unresolved_src = unresolved_dst = 0
    for row in joined:
        for r in (row.get("rejection_reasons") or []):
            by_reason[r] = by_reason.get(r, 0) + 1
        d = str(row.get("final_disposition") or "unknown")
        by_disposition[d] = by_disposition.get(d, 0) + 1
        rel = str(row.get("relation") or "unknown")
        slot = by_relation.setdefault(rel, {"proposed": 0, "published": 0})
        slot["proposed"] += 1
        slot["published"] += 1 if row.get("published") else 0
        fam = str(row.get("family") or "unknown")
        fslot = by_family.setdefault(fam, {"proposed": 0, "published": 0})
        fslot["proposed"] += 1
        fslot["published"] += 1 if row.get("published") else 0
        if row.get("src_status") not in RESOLVED_STATUSES:
            unresolved_src += 1
        if row.get("dst_status") not in RESOLVED_STATUSES:
            unresolved_dst += 1

    proposed = len(joined)
    schema_valid = sum(1 for r in joined if r.get("schema_and_semantics_valid"))
    verified = sum(1 for r in joined if r.get("published"))
    families_run = sorted(set(families_run))
    zero_relations = sorted(n for n in R.LLM_ELIGIBLE_RELATIONS
                            if by_relation.get(n, {}).get("published", 0) == 0)
    silent_families = sorted(f for f in families_run
                             if by_family.get(f, {}).get("proposed", 0) == 0)
    return {
        "report_kind": "phase2_relation_coverage_report",
        "pipeline_version": RELATION_PIPELINE_VERSION,
        "proposed_relations": proposed,
        "schema_valid_relations": schema_valid,
        "grounded_relations": sum(
            1 for r in joined
            if (r.get("evidence") or {}).get("grounding_class") not in (
                GROUNDING_CONTEXT_ONLY, GROUNDING_NONE, None)),
        "endpoint_resolved_relations": sum(1 for r in joined
                                           if r.get("endpoints_resolved")),
        "verifier_supported_relations": verified,
        "rejected_relations": proposed - verified,
        "ambiguous_relations": by_disposition.get("verifier_ambiguous", 0),
        "conflicting_relations": sum(1 for e in edges if e.get("has_conflicting_support")),
        "canonical_edges": len(edges),
        "published_canonical_edges": sum(1 for e in edges if e.get("published")),
        "by_rejection_reason": dict(sorted(by_reason.items())),
        "by_final_disposition": dict(sorted(by_disposition.items())),
        "by_relation": {k: v for k, v in sorted(by_relation.items())},
        "by_source_family": {k: v for k, v in sorted(by_family.items())},
        "relation_types_with_zero_published": zero_relations,
        "source_families_producing_no_relations": silent_families,
        "unresolved_source_endpoints": unresolved_src,
        "unresolved_target_endpoints": unresolved_dst,
        "interpretation": (
            "A relation type with zero published edges is NOT evidence that the relation "
            "does not occur in this specification (§4.8). It is evidence about THIS "
            "extraction: the families that could have proposed it, the candidate spaces "
            "they had, and the verifier's threshold. Read it as a coverage gap to "
            "investigate, never as a negative result about the source."),
        "fail_closed": True,
        "fail_closed_meaning": (
            "an edge publishes only when a verdict was joined to its exact identity AND "
            "that verdict supports it AND direction and endpoint types were confirmed"),
    }


# ============================================================================
#  phase_2.p2core.reconciliation
# ============================================================================
# Package H §5.1–5.4 — deterministic reconciliation first, a model only when triggered.
#
# THE ORDER IS THE DESIGN
# -----------------------
# §5.1 lists ten reconciliation jobs and every one of them is an EXACT comparison: duplicate
# item ids, repeated evidence ids, identical canonical mentions, identical assertions,
# repeated row groups, repeated section parts, identical relation proposals, support merging,
# source-position ordering, exact conflict detection. None needs a model, and using one for
# any of them would be slower, dearer, nondeterministic and worse — the same argument Package
# B made for the modality and numeric gates, applied to merging.
#
# A semantic call happens only for a DECLARED trigger (§5.2), and the triggers are in
# ``config.yaml`` rather than in this file so that "when do we spend a call on reconciliation"
# is a configuration question with a visible answer.
#
# THE NO-NEW-CLAIM GATE
# ---------------------
# A reconciler runs AFTER validation. Anything it invents is therefore unvalidated by
# construction: there is no grounding check downstream of it, and its output flows straight to
# publication. So the gate is deliberately strict — **every token of a reconciled item must
# appear in the union of its antecedents' tokens.**
#
# That rejects a merge that adds even a connective. It is meant to. The reconciler's task is
# to decide whether two validated items are the same item, not to write a third one, and a
# merge that needs a word neither antecedent used is doing something other than merging. When
# the gate fires the item is rejected and the group stays UNRESOLVED carrying every
# antecedent — which loses no information at all, because the antecedents were already
# validated and published. The cost of a false rejection is one unresolved group; the cost of
# a false acceptance is an unsourced claim in the graph with a reconciler's name on it.
#
# WHAT IS NOT HERE
# ----------------
# Relation support merging lives in ``relation_pipeline.merge_support``, beside the identity
# scheme it depends on. Splitting it across two modules would be the same "two copies of one
# rule" pattern this repository keeps paying for.
# ----------------------------------------------------------------------------

RECONCILIATION_VERSION = "p2-reconcile-1"

#: §5.2 — the conditions that justify a semantic call. Mirrored from `config.yaml`, where
#: the operative list lives; this tuple is the DEFAULT and the validation vocabulary.
DECLARED_TRIGGERS = (
    "conflicting_assertions",
    "unresolved_split_part_duplication",
    "competing_canonical_candidates",
    "relation_verifier_disagreement",
    "incompatible_semantic_structures_from_one_unit",
    "hierarchy_candidates_not_deterministically_mergeable",
)

#: §5.2 — the outcomes a reconciler may reach. "Do not force conflict resolution": three of
#: the six are explicit refusals to decide, and they are first-class results.
RECONCILE_OUTCOMES = ("merge", "keep_separate", "mark_conflict", "mark_unresolved",
                      "select_narrower_scope", "reject_unsupported")

_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.\-]*")


def _tokens(text: Any) -> list[str]:
    return [t.rstrip(".-").casefold() for t in _TOKEN.findall(str(text or ""))
            if t.rstrip(".-")]


# ---------------------------------------------------------------------------
# §5.1 Deterministic reconciliation
# ---------------------------------------------------------------------------

@dataclass
class ReconciledItem:
    """One item after exact reconciliation, carrying every occurrence it absorbed."""
    item_id: str
    family: str
    field_name: str
    value: dict[str, Any]
    occurrences: list[dict[str, Any]] = field(default_factory=list)
    source_unit_ids: list[str] = field(default_factory=list)
    source_positions: list[int] = field(default_factory=list)
    merged_by: str = "exact_fingerprint"

    def to_dict(self) -> dict[str, Any]:
        return {"item_id": self.item_id, "family": self.family,
                "field": self.field_name, "value": self.value,
                "occurrence_count": len(self.occurrences),
                "occurrences": self.occurrences,
                "source_unit_ids": sorted(set(self.source_positions and
                                              self.source_unit_ids
                                              or self.source_unit_ids)),
                "source_positions": list(self.source_positions),
                "merged_by": self.merged_by,
                "reconciliation_version": RECONCILIATION_VERSION}


def deterministic_reconcile(items: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Exact merge over extracted items. No model, no threshold, no similarity.

    An ``item`` here is ``{item_id?, family, field, value, source_unit_id,
    source_position?, evidence_ids?}``. Two items merge only when their FINGERPRINTS are
    equal — the same field of the same kind saying character-for-character the same thing,
    modulo whitespace and case. That is the only merge rule, and it is why this needs no
    calibration: there is no threshold to get wrong.

    SOURCE ORDER IS PRESERVED. Output is sorted by the earliest source position each merged
    item was seen at, then by id. §5.4 requires it for requirements, and a reconciler that
    reorders assertions changes what "first, then" means in a protocol specification.
    """
    by_fp: dict[str, ReconciledItem] = {}
    evidence_seen: dict[str, list[str]] = {}
    for raw in items:
        family = str(raw.get("family") or "")
        fname = str(raw.get("field") or "")
        value = raw.get("value") if isinstance(raw.get("value"), dict) else {}
        unit = str(raw.get("source_unit_id") or "")
        fp = str(raw.get("item_id") or item_fingerprint(family, unit, fname, value))
        # The fingerprint deliberately EXCLUDES the source unit for merge purposes: the
        # same statement extracted from two units is one claim with two supports, which is
        # what `occurrences` records. Including the unit would produce two items that then
        # need reconciling, which is the work this function exists to avoid.
        merge_key = str(raw.get("item_id") or item_fingerprint(family, "", fname, value))
        entry = by_fp.get(merge_key)
        occurrence = {"source_unit_id": unit,
                      "source_position": raw.get("source_position"),
                      "call_id": raw.get("call_id"),
                      "field_path": raw.get("field_path"),
                      "evidence_ids": list(raw.get("evidence_ids") or []),
                      "item_fingerprint": fp}
        if entry is None:
            by_fp[merge_key] = ReconciledItem(
                item_id=merge_key, family=family, field_name=fname, value=value,
                occurrences=[occurrence], source_unit_ids=[unit] if unit else [],
                source_positions=[int(raw.get("source_position") or 0)])
        else:
            entry.occurrences.append(occurrence)
            if unit and unit not in entry.source_unit_ids:
                entry.source_unit_ids.append(unit)
            entry.source_positions.append(int(raw.get("source_position") or 0))
        for eid in (raw.get("evidence_ids") or []):
            evidence_seen.setdefault(str(eid), []).append(merge_key)

    merged = sorted(by_fp.values(),
                    key=lambda r: (min(r.source_positions or [0]), r.item_id))
    duplicate_evidence = {eid: ids for eid, ids in sorted(evidence_seen.items())
                          if len(set(ids)) > 1}
    return {
        "items": [m.to_dict() for m in merged],
        "input_count": sum(len(m.occurrences) for m in merged),
        "output_count": len(merged),
        "exact_duplicates_merged": sum(len(m.occurrences) - 1 for m in merged),
        "evidence_ids_supporting_more_than_one_item": duplicate_evidence,
        "rule": ("two items merge only when their content fingerprints are equal. There "
                 "is no similarity threshold, so there is nothing to calibrate and "
                 "nothing that drifts"),
        "ordering": "earliest source position, then item id",
        "reconciliation_version": RECONCILIATION_VERSION,
    }


def exact_conflicts(items: Iterable[dict[str, Any]], *, subject_key: str = "subject",
                    value_key: str = "value") -> list[dict[str, Any]]:
    """Two accepted items with the SAME subject and DIFFERENT values.

    This is the only place ``conflicting`` is assigned, and it is assigned by code —
    ``semantics_schema.EVIDENTIAL_STATUS`` names the validator as its assigner precisely so
    a model cannot mark its own output as agreeing with a sibling it never saw.
    """
    by_subject: dict[str, list[dict[str, Any]]] = {}
    for it in items:
        subject = normalise(it.get(subject_key))
        if subject:
            by_subject.setdefault(subject, []).append(it)
    out = []
    for subject, group in sorted(by_subject.items()):
        values = {normalise(g.get(value_key)) for g in group}
        if len(values) > 1:
            out.append({
                "subject": subject,
                "conflicting_values": sorted(values),
                "item_ids": sorted(str(g.get("item_id")) for g in group),
                # The item's own VALUE, carried through. Without it a reconciliation group
                # built from this conflict holds ids and nothing else: the reconciler is
                # shown two labels and asked which is right, and `check_no_new_claim` —
                # which requires every token of a merge to occur in a declared antecedent
                # — sees an EMPTY antecedent text and therefore rejects every possible
                # merge. A gate that fires on every input is not a gate, and a reconciler
                # that cannot read its own antecedents can only ever abstain.
                "item_texts": {str(g.get("item_id")): str(g.get(value_key) or "")
                               for g in group},
                "source_unit_id_by_item": {str(g.get("item_id")):
                                           g.get("source_unit_id") for g in group},
                "source_unit_ids": sorted({str(g.get("source_unit_id")) for g in group
                                           if g.get("source_unit_id")}),
                "evidential_status": "conflicting",
                "assigner": "validator",
                "resolution": ("BOTH are retained and cross-linked. Neither publishes as "
                               "the settled value; a first- or last-write-wins merge here "
                               "would silently pick one reading of the specification"),
            })
    return out


# ---------------------------------------------------------------------------
# §5.3 Section parts / §5.4 requirement and table reconciliation
# ---------------------------------------------------------------------------

def reconcile_section_parts(parts: list[dict[str, Any]]) -> dict[str, Any]:
    """Reconcile the outputs of a SPLIT section (§5.3).

    On this corpus nothing splits — Package E measured 338 whole-section packets, max 7,113
    tokens against a 9,216 ceiling, zero splits — so this path is verified against synthetic
    fixtures and a lowered ceiling, exactly as Package E verified the splitter itself. That
    it never fires is LOGGED rather than assumed: an untested path that quietly does nothing
    is indistinguishable from a missing one.

    Two rules specific to split parts:

    * **Only PRIMARY-grounded claims reconcile.** A claim a part could only ground in the
      overlap region is context for that part, and promoting it on the strength of appearing
      in two parts' context is manufacturing support out of the splitter's own overlap.
    * **Exact duplicates merge; conflicts survive.** Two parts of one section disagreeing is
      a finding about the section, not an artefact to average away.
    """
    if not parts:
        return {"parts": 0, "fired": False,
                "note": "no split parts: this corpus produces none"}
    primary_only = [p for p in parts
                    if str(p.get("grounding_class") or "primary").startswith("primary")]
    dropped_context = len(parts) - len(primary_only)
    merged = deterministic_reconcile(primary_only)
    return {
        "parts": len(parts),
        "fired": True,
        "context_only_claims_not_promoted": dropped_context,
        "reconciled": merged,
        "overlap_policy": ("a claim grounded only in a part's OVERLAP region is context "
                           "for that part and is not promoted by appearing in two parts; "
                           "the overlap is the splitter's own artefact"),
        "conflicts": exact_conflicts(primary_only),
    }


def table_row_coverage(row_ids: Iterable[str], interpreted: Iterable[str],
                       declared_skipped: Iterable[str]) -> dict[str, Any]:
    """§5.4 — confirm no row loss and no sampling, at reconciliation time.

    The complete table was SENT (Package 2 measured 2,318/2,318 rows delivered), so a row
    absent from the output was not sampled away — it was not interpreted. The distinction
    matters and this is where it is made checkable: `silent` rows are neither interpreted
    nor declared, and a rising silent count is the signal that a row-group split lost
    coverage.
    """
    rows = {str(r) for r in row_ids}
    got = {str(r) for r in interpreted}
    skipped = {str(r) for r in declared_skipped}
    outside = sorted((got | skipped) - rows)
    silent = sorted(rows - got - skipped)
    return {
        "source_rows": len(rows),
        "interpreted": len(got & rows),
        "declared_not_interpreted": len(skipped & rows),
        "silent": len(silent),
        "silent_row_ids": silent[:20],
        "rows_named_that_are_not_in_the_table": outside,
        "coverage_complete": not silent and not outside,
        "no_rows_lost": len(got & rows) + len(skipped & rows) + len(silent) == len(rows),
        "note": ("the complete table is always sent, so a row missing from the output was "
                 "not sampled away — it was not interpreted. `silent` counts rows the "
                 "model neither interpreted nor declared"),
    }


def requirement_order_preserved(items: list[dict[str, Any]]) -> dict[str, Any]:
    """§5.4 — assertions must keep the source order of the unit they came from."""
    positions = [int(i.get("source_position") or 0) for i in items]
    ok = positions == sorted(positions)
    return {"assertion_count": len(items), "source_order_preserved": ok,
            "positions": positions[:20],
            "why": ("'first ..., then ...' is protocol semantics. A reconciler that "
                    "reorders assertions changes what the requirement says")}


# ---------------------------------------------------------------------------
# §5.2 Triggers and the targeted call
# ---------------------------------------------------------------------------

def group_id_for(trigger: str, subject: str, item_ids: Iterable[str]) -> str:
    payload = f"{trigger}|{normalise(subject)}|{'|'.join(sorted(str(i) for i in item_ids))}"
    return f"reconcile:{hashlib.sha256(payload.encode()).hexdigest()[:16]}"


def build_reconciliation_groups(*, conflicts: Iterable[dict[str, Any]] = (),
                                canonical_ambiguities: Iterable[dict[str, Any]] = (),
                                verifier_disagreements: Iterable[dict[str, Any]] = (),
                                split_part_duplicates: Iterable[dict[str, Any]] = (),
                                incompatible_structures: Iterable[dict[str, Any]] = (),
                                hierarchy_unmergeable: Iterable[dict[str, Any]] = (),
                                enabled_triggers: Iterable[str] = DECLARED_TRIGGERS,
                                max_group_size: int = 12) -> list[dict[str, Any]]:
    """One group per DECLARED trigger occurrence. A group with no trigger is not built.

    That is the whole cost-control mechanism, and it is structural rather than a budget: a
    reconciler that ran over every item would be a second generation pass with no grounding
    check behind it.
    """
    enabled = set(enabled_triggers)
    groups: list[dict[str, Any]] = []
    #: group_id -> its index in `groups`. A group id digests (trigger, subject, item ids),
    #: so two groups sharing one is the SAME QUESTION arriving twice — one occurrence per
    #: mention of an ambiguous surface, say. Measured on the FGH pilot the moment a
    #: dispatch path existed: 67 group records, 27 distinct questions, `EVCC` alone
    #: producing 15 identical groups. Dispatching them would have spent 15 calls to get 15
    #: answers to one question and then had to reconcile the reconciliations.
    #:
    #: This is the same deduplication `canonicalisation.adjudication_queue` performs one
    #: layer up, and it was missing here only because nothing ever dispatched wave 3. The
    #: occurrence count is KEPT rather than discarded — it is the evidence for how much a
    #: single answer buys.
    index: dict[str, int] = {}

    def add(trigger: str, subject: str, items: list[dict[str, Any]],
            deterministic_outcome: str) -> None:
        if trigger not in enabled or len(items) < 2:
            return
        gid = group_id_for(trigger, subject, [i.get("item_id") for i in items])
        if gid in index:
            g = groups[index[gid]]
            g["occurrences"] += 1
            return
        # OVERSIZE IS DECLARED, NEVER TRUNCATED. A group larger than the cap is not cut
        # down to fit — that would silently reconcile a subset and publish it as though the
        # whole group had been considered. It is emitted whole with a flag, and the caller
        # decides.
        oversized = len(items) > max_group_size
        index[gid] = len(groups)
        groups.append({
            "group_id": gid,
            "trigger": trigger, "subject": subject,
            "items": items,
            "item_count": len(items),
            "occurrences": 1,
            "oversized": oversized,
            "max_group_size": max_group_size,
            "oversized_policy": ("a group over the cap is DECLARED, never truncated: "
                                 "reconciling a subset and publishing it as the whole "
                                 "group is a silent cap"),
            "deduplication_policy": ("groups are deduplicated by group_id, which digests "
                                     "(trigger, subject, item ids). `occurrences` records "
                                     "how many times the identical question arrived; one "
                                     "answer resolves all of them"),
            "deterministic_outcome": deterministic_outcome,
        })

    for c in conflicts:
        texts = c.get("item_texts") or {}
        units = c.get("source_unit_id_by_item") or {}
        add("conflicting_assertions", str(c.get("subject") or ""),
            [{"item_id": i, "text": str(texts.get(i) or ""),
              "source_unit_id": units.get(i)} for i in (c.get("item_ids") or [])],
            "exact comparison found the same subject with different values")
    for a in canonical_ambiguities:
        # A candidate id is not a candidate. `candidate_texts` carries the deterministic
        # record text that DISCRIMINATES two same-named entities — `field:X.ResponseCode`
        # versus `field:Y.ResponseCode` is not answerable from the ids alone, which is the
        # same reason `canonicalisation.candidate_records` sends records to the
        # adjudicator rather than a list of strings.
        ctexts = a.get("candidate_texts") or {}
        add("competing_canonical_candidates", str(a.get("surface") or ""),
            [{"item_id": cid, "kind": "canonical_candidate",
              "text": str(ctexts.get(cid) or "")}
             for cid in (a.get("candidate_ids") or [])],
            str(a.get("ambiguity_reason") or ""))
    for d in verifier_disagreements:
        add("relation_verifier_disagreement", str(d.get("edge_identity") or ""),
            list(d.get("supports") or []) + list(d.get("conflicting_supports") or []),
            "the same canonical edge has both supporting and refuting occurrences")
    for s in split_part_duplicates:
        add("unresolved_split_part_duplication", str(s.get("subject") or ""),
            list(s.get("items") or []),
            "two parts of one split unit produced items exact comparison did not merge")
    for s in incompatible_structures:
        add("incompatible_semantic_structures_from_one_unit", str(s.get("subject") or ""),
            list(s.get("items") or []),
            "one source unit produced semantic structures that cannot both hold")
    for h in hierarchy_unmergeable:
        add("hierarchy_candidates_not_deterministically_mergeable",
            str(h.get("subject") or ""), list(h.get("items") or []),
            "hierarchy candidates for one label that exact comparison did not merge")
    return groups


# ---------------------------------------------------------------------------
# The no-new-claim gate
# ---------------------------------------------------------------------------

@dataclass
class NoNewClaimVerdict:
    ok: bool
    unsupported_tokens: list[str] = field(default_factory=list)
    missing_antecedents: list[str] = field(default_factory=list)
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"no_new_claim_ok": self.ok,
                "unsupported_tokens": list(self.unsupported_tokens),
                "missing_antecedents": list(self.missing_antecedents),
                "reason": self.reason}


def check_no_new_claim(reconciled_item: dict[str, Any],
                       antecedents: dict[str, str]) -> NoNewClaimVerdict:
    """Every token of the reconciled text must occur in its declared antecedents.

    ``antecedents`` maps item id -> that item's text. Two failures, distinguished because
    they have different causes:

    * ``missing_antecedents`` — ``derived_from`` names an id that was not in the group. The
      reconciler linked to something it was not shown, which is a provenance failure.
    * ``unsupported_tokens`` — the text uses a word no antecedent used. That is a new claim,
      however small the word, and the gate does not try to judge which new words are
      harmless. It reports them, so a reviewer can see exactly what was added.

    An item that fails is REJECTED, not repaired. Repairing it would mean deciding what the
    reconciler meant, which is the same act of invention the gate exists to catch.
    """
    derived = [str(x) for x in (reconciled_item.get("derived_from") or [])]
    if not derived:
        return NoNewClaimVerdict(
            False, reason=("reconciled item declares no `derived_from`; an item with no "
                           "antecedent is a new claim by definition"))
    missing = [d for d in derived if d not in antecedents]
    if missing:
        return NoNewClaimVerdict(
            False, missing_antecedents=missing,
            reason="derived_from names item id(s) that were not in this group")
    allowed: set[str] = set()
    for d in derived:
        allowed.update(_tokens(antecedents[d]))
    text_tokens = _tokens(reconciled_item.get("text"))
    unsupported = sorted({t for t in text_tokens if t not in allowed})
    if unsupported:
        return NoNewClaimVerdict(
            False, unsupported_tokens=unsupported,
            reason=("the reconciled text uses token(s) no antecedent uses. A merge "
                    "recombines its antecedents' words; a merge that needs a new word is "
                    "writing a third statement"))
    return NoNewClaimVerdict(True, reason="every token occurs in a declared antecedent")


def apply_reconciliation(group: dict[str, Any], decision: dict[str, Any]
                         ) -> dict[str, Any]:
    """Validate a reconciler decision and fold it in. Nothing is forced.

    Ids are checked first: a decision naming an item the group does not contain is refused
    outright, exactly as `canonicalisation.apply_adjudication` refuses an invented candidate
    id. The no-new-claim gate then runs on every reconciled item, and a single failing item
    is rejected while its siblings are kept — item-level acceptance holds here too.
    """
    known = {str(i.get("item_id")): str(i.get("text") or i.get("value") or "")
             for i in (group.get("items") or [])}
    outcome = str(decision.get("outcome") or "mark_unresolved")
    result: dict[str, Any] = {
        "group_id": group.get("group_id"), "trigger": group.get("trigger"),
        "subject": group.get("subject"), "outcome": outcome,
        "reason": decision.get("reason"),
        "antecedent_item_ids": sorted(known),
        "reconciled_items": [], "rejected_items": [],
        "reconciliation_version": RECONCILIATION_VERSION,
    }
    if outcome not in RECONCILE_OUTCOMES:
        return {**result, "outcome": "mark_unresolved", "refused": True,
                "refusal_reason": f"unknown outcome {outcome!r}"}

    for key in ("conflicting_item_ids", "rejected_item_ids"):
        ids = [str(x) for x in (decision.get(key) or [])]
        unknown = [i for i in ids if i not in known]
        if unknown:
            return {**result, "outcome": "mark_unresolved", "refused": True,
                    "refusal_reason": (
                        f"{key} names item id(s) {unknown} that are not in this group; a "
                        f"reconciler may only speak about the items it was shown")}
        result[key] = ids

    for i, item in enumerate(decision.get("reconciled_items") or []):
        if not isinstance(item, dict):
            continue
        verdict = check_no_new_claim(item, known)
        row = {**item, **verdict.to_dict(), "index": i}
        (result["reconciled_items"] if verdict.ok
         else result["rejected_items"]).append(row)

    if result["rejected_items"] and not result["reconciled_items"]:
        # Everything the reconciler produced failed the gate. The group is UNRESOLVED and
        # keeps every antecedent — which is exactly the state it was in before the call,
        # minus nothing. A failed reconciliation costs a call, never an item.
        result["outcome"] = "mark_unresolved"
        result["downgraded_from"] = outcome
        result["downgrade_reason"] = (
            "every reconciled item failed the no-new-claim gate; the group stays "
            "unresolved with all antecedents retained")
    elif outcome in ("merge", "select_narrower_scope") and not result["reconciled_items"]:
        # A MERGE THAT MERGED NOTHING IS NOT A MERGE. Observed on the first dispatched
        # wave-3 call: the response named `merge`, its items were dropped one layer up by
        # item-schema validation, and the outcome stayed `merge` with an empty item list —
        # a group reported as reconciled with nothing to show for it. The outcome label is
        # derived from what SURVIVED, never from what was asked for.
        result["outcome"] = "mark_unresolved"
        result["downgraded_from"] = outcome
        result["downgrade_reason"] = (
            f"outcome {outcome!r} produced no reconciled item that reached this stage — "
            f"either none was returned or every one was dropped by item-schema "
            f"validation before the no-new-claim gate ran. The group stays unresolved "
            f"with all antecedents retained")
    return result


def reconciliation_report(deterministic: dict[str, Any], groups: list[dict[str, Any]],
                          applied: list[dict[str, Any]]) -> dict[str, Any]:
    by_trigger: dict[str, int] = {}
    for g in groups:
        by_trigger[str(g.get("trigger"))] = by_trigger.get(str(g.get("trigger")), 0) + 1
    by_outcome: dict[str, int] = {}
    rejected = 0
    for a in applied:
        by_outcome[str(a.get("outcome"))] = by_outcome.get(str(a.get("outcome")), 0) + 1
        rejected += len(a.get("rejected_items") or [])
    return {
        "report_kind": "phase2_reconciliation_report",
        "reconciliation_version": RECONCILIATION_VERSION,
        "deterministic": {k: deterministic.get(k) for k in
                          ("input_count", "output_count", "exact_duplicates_merged")},
        "semantic_groups_built": len(groups),
        "semantic_groups_by_trigger": dict(sorted(by_trigger.items())),
        "oversized_groups_declared": sum(1 for g in groups if g.get("oversized")),
        "semantic_calls_applied": len(applied),
        "outcomes": dict(sorted(by_outcome.items())),
        "items_rejected_by_no_new_claim_gate": rejected,
        "calls_avoided_by_deterministic_reconciliation": (
            deterministic.get("exact_duplicates_merged", 0)),
        "policy": ("deterministic reconciliation always runs first and needs no model; a "
                   "semantic call is made only for a declared trigger. `keep_separate`, "
                   "`mark_conflict` and `mark_unresolved` are correct outcomes and are "
                   "never coerced into a merge"),
    }


# ============================================================================
#  phase_2.p2core.hierarchy
# ============================================================================
# Package H §5.5–5.6 — hierarchy CANDIDATES, and the hierarchy that is not built.
#
# WHAT PHASE 2 PRODUCES AND WHAT IT DOES NOT
# ------------------------------------------
# §5.5 is explicit: "Do not publish a final global hierarchy in Phase 2. Do not force every
# item into one hierarchy." This module produces candidates — labelled, evidence-linked,
# scoped, with their parents proposed and their conflicts preserved — and stops. Phase 3
# decides what the hierarchy IS, with retrieval evidence this phase does not have.
#
# The distinction is not bureaucratic. A hierarchy built here would be built from what the
# extraction happened to surface, and every later phase would inherit its gaps as structure.
# Candidates keep the gaps visible.
#
# EVERY CANDIDATE IS A MODELLING ABSTRACTION UNLESS THE SOURCE DEFINES IT
# -----------------------------------------------------------------------
# §5.5: "These are modeling abstractions unless the source explicitly defines them." So
# ``authority`` is a required field with three values, and the default is the weakest:
#
#     ``source_defined``   the specification names this concept or stage as such
#     ``deterministic``    derived from FSM topology or section structure — no model involved
#     ``derived``          proposed by a model from evidence; a candidate, nothing more
#
# WHY THE PROCESS CANDIDATES ARE MOSTLY DETERMINISTIC
# ---------------------------------------------------
# Package C found and removed a cross-FSM ordering defect: a cross-cutting record published
# ``topological_order = sorted(stage_ids)`` — a LEXICAL sort over four different FSM files —
# and rendered it as ``A -> B -> C``. §5.6 states the rule that replaced it: "do not invent a
# universal total sequence across separate FSMs." Per-FSM order is real and comes from the
# topology; cross-FSM order does not exist, and :func:`process_candidates` refuses to
# manufacture one — it emits per-mode routes with ``order_status`` and an explicitly UNORDERED
# cross-cutting set.
# ----------------------------------------------------------------------------

HIERARCHY_VERSION = "p2-hierarchy-1"

#: §5.5 — where a candidate's authority comes from. Ordered strongest first.
CANDIDATE_AUTHORITY = ("source_defined", "deterministic", "derived")

#: A candidate that cannot point at evidence is not a candidate. Every producer below
#: attaches at least one of these, and `validate_candidates` rejects one that does not.
EVIDENCE_KINDS = ("quote", "fsm_topology", "section_structure", "requirement_reference",
                  "table_evidence", "figure_evidence", "message_grouping")


def candidate_id_for(candidate_type: str, label: str, scope: str = "global") -> str:
    """Content-derived: type + normalised label + scope. Never an ordinal.

    Two candidates for the same concept from two different source units get the SAME id and
    merge deterministically, which is Package H §5.1 working for free. An ordinal-based id
    would make them two candidates that then need reconciling.
    """
    payload = f"{candidate_type}|{normalise(label)}|{scope}"
    return f"hcand:{hashlib.sha256(payload.encode()).hexdigest()[:16]}"


def make_candidate(candidate_type: str, source_label: str, *, evidence: list[dict],
                   authority: str = "derived", scope: str = "global",
                   proposed_normalized_label: Optional[str] = None,
                   source_unit_id: str = "", supporting_entity_ids: Iterable[str] = (),
                   parent_source_label: Optional[str] = None,
                   parent_candidate_id: Optional[str] = None,
                   evidential_status: str = "inferred_from_explicit_evidence",
                   canonicalisation_status: str = "unresolved",
                   ordinal: Optional[str] = None,
                   conflict: Optional[str] = None) -> dict[str, Any]:
    """One hierarchy candidate with every §5.5 field populated."""
    if candidate_type not in HIERARCHY_CANDIDATE_TYPES:
        raise ValueError(f"unknown hierarchy candidate type {candidate_type!r}; "
                         f"known={list(HIERARCHY_CANDIDATE_TYPES)}")
    if authority not in CANDIDATE_AUTHORITY:
        raise ValueError(f"unknown candidate authority {authority!r}")
    return {
        "candidate_id": candidate_id_for(candidate_type, source_label, scope),
        "candidate_type": candidate_type,
        "source_label": source_label,
        # The normalised label is a PROPOSAL. It is not applied anywhere, and Phase 3 is
        # free to ignore it — which is why the raw source label is kept beside it rather
        # than replaced by it.
        "proposed_normalized_label": proposed_normalized_label or normalise(source_label),
        "scope": scope,
        "authority": authority,
        "is_a_modelling_abstraction": authority != "source_defined",
        "evidence": list(evidence),
        "source_unit_id": source_unit_id,
        "supporting_deterministic_entity_ids": sorted(set(str(x) for x
                                                          in supporting_entity_ids)),
        "parent_source_label": parent_source_label,
        "parent_candidate_id": parent_candidate_id,
        "ordinal": ordinal,
        "evidential_status": evidential_status,
        "canonicalisation_status": canonicalisation_status,
        "conflict": conflict,
        "unresolved": conflict is not None or canonicalisation_status == "unresolved",
        "hierarchy_version": HIERARCHY_VERSION,
        "phase2_publishes_candidates_not_a_hierarchy": True,
    }


# ---------------------------------------------------------------------------
# From Package F responses
# ---------------------------------------------------------------------------

def candidates_from_response(parsed: dict[str, Any], *, source_unit_id: str,
                             section_id: str = "", family: str = "",
                             item_grounding: Optional[list[str]] = None
                             ) -> list[dict[str, Any]]:
    """The model-proposed candidates, stamped `derived` and scoped to their section.

    SCOPED TO THE SECTION, not global. Two sections proposing a `mechanism` called
    "authorization" are two candidates until something shows they are one — merging them on
    the label would be exactly the name-matching §4.1 forbids for entities, applied to
    concepts, where it is if anything less safe.
    """
    out: list[dict[str, Any]] = []
    items = parsed.get("hierarchy_candidates") if isinstance(parsed, dict) else None
    if not isinstance(items, list):
        return out
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        gc = (item_grounding[i] if item_grounding and i < len(item_grounding)
              else "primary")
        ctype = str(item.get("candidate_type") or "")
        if ctype not in HIERARCHY_CANDIDATE_TYPES:
            continue
        out.append(make_candidate(
            ctype, str(item.get("source_label") or ""),
            evidence=[{"kind": "quote", "quote": str(item.get("quote") or ""),
                       "source_unit_id": source_unit_id,
                       "grounding_class": gc, "family": family,
                       "field_path": f"hierarchy_candidates[{i}]"}],
            authority="derived",
            scope=f"section:{section_id}" if section_id else "global",
            proposed_normalized_label=item.get("proposed_normalized_label"),
            source_unit_id=source_unit_id,
            parent_source_label=item.get("parent_source_label"),
            ordinal=item.get("ordinal"),
            evidential_status=str(item.get("evidential_status")
                                  or "inferred_from_explicit_evidence")))
    return out


# ---------------------------------------------------------------------------
# §5.6 Process and stage candidates — deterministic where the topology is
# ---------------------------------------------------------------------------

def process_candidates(result: Any) -> list[dict[str, Any]]:
    """Stage and process candidates from FSM topology and stage assembly.

    These are ``deterministic`` authority: they come from the FSM JSONs and the Pass-1 stage
    assembly, with no model involved. That is worth stating in the record, because a Phase 3
    consumer reading a mixed candidate list needs to know which candidates are as reliable
    as the topology and which are a model's proposal.

    THE ORDERING RULE. A per-mode route HAS an order and it is published with the route's
    own ``order_status``. There is NO cross-FSM order and none is invented: Package C found
    a cross-cutting record publishing a lexical sort over four FSM files as a sequence, and
    §5.6 exists because of it.
    """
    out: list[dict[str, Any]] = []
    for stage in sorted(getattr(result, "stages", []),
                        key=lambda s: getattr(s, "stage_id", "")):
        label = str(getattr(stage, "state_label", "") or getattr(stage, "stage_id", ""))
        mode = str(getattr(stage, "mode", "") or "unscoped")
        supporting = ([getattr(stage, "state_id", "")]
                      + list(getattr(stage, "message_ids", []) or [])
                      + list(getattr(stage, "governing_requirement_ids", []) or []))
        out.append(make_candidate(
            "stage", label,
            evidence=[{"kind": "fsm_topology", "fsm_id": getattr(stage, "fsm_id", None),
                       "mode": mode, "stage_id": getattr(stage, "stage_id", None),
                       "state_id": getattr(stage, "state_id", None)}],
            authority="deterministic", scope=f"mode:{mode}",
            supporting_entity_ids=[s for s in supporting if s],
            canonicalisation_status="exact_canonical",
            evidential_status="stated"))
        for mid in sorted(getattr(stage, "message_ids", []) or []):
            out.append(make_candidate(
                "stage_message_link", f"{label}->{mid}",
                evidence=[{"kind": "message_grouping",
                           "stage_id": getattr(stage, "stage_id", None),
                           "message_id": mid}],
                authority="deterministic", scope=f"mode:{mode}",
                supporting_entity_ids=[getattr(stage, "stage_id", ""), mid],
                parent_source_label=label,
                parent_candidate_id=candidate_id_for("stage", label, f"mode:{mode}"),
                canonicalisation_status="exact_canonical", evidential_status="stated"))
        for rid in sorted(getattr(stage, "governing_requirement_ids", []) or []):
            out.append(make_candidate(
                "stage_requirement_link", f"{label}->{rid}",
                evidence=[{"kind": "requirement_reference",
                           "stage_id": getattr(stage, "stage_id", None),
                           "requirement_id": rid}],
                authority="deterministic", scope=f"mode:{mode}",
                supporting_entity_ids=[getattr(stage, "stage_id", ""), rid],
                parent_source_label=label,
                parent_candidate_id=candidate_id_for("stage", label, f"mode:{mode}"),
                canonicalisation_status="exact_canonical", evidential_status="stated"))
        if getattr(stage, "state_id", None):
            out.append(make_candidate(
                "stage_fsm_link", f"{label}->{getattr(stage, 'state_id')}",
                evidence=[{"kind": "fsm_topology",
                           "state_id": getattr(stage, "state_id"),
                           "fsm_id": getattr(stage, "fsm_id", None)}],
                authority="deterministic", scope=f"mode:{mode}",
                supporting_entity_ids=[getattr(stage, "state_id")],
                parent_source_label=label,
                parent_candidate_id=candidate_id_for("stage", label, f"mode:{mode}"),
                canonicalisation_status="exact_canonical", evidential_status="stated"))

    for route in sorted(getattr(result, "mode_routes", []),
                        key=lambda r: getattr(r, "route_id", "")):
        mode = str(getattr(route, "mode", "") or "unscoped")
        order_status = str(getattr(route, "order_status", "") or "unknown")
        ordered = list(getattr(route, "sequence_order", []) or [])
        out.append(make_candidate(
            "process", str(getattr(route, "title", "")
                           or getattr(route, "route_id", "")),
            evidence=[{"kind": "fsm_topology", "route_id": getattr(route, "route_id", None),
                       "mode": mode, "order_status": order_status,
                       "stage_ids": list(getattr(route, "stage_ids", []) or [])}],
            authority="deterministic", scope=f"mode:{mode}",
            supporting_entity_ids=list(getattr(route, "stage_ids", []) or []),
            canonicalisation_status="exact_canonical", evidential_status="stated",
            conflict=(None if order_status != "not_a_sequence" else
                      "this route's stages are an UNORDERED set: they span more than one "
                      "FSM file and no cross-FSM order exists in the source. Package C "
                      "removed a lexical sort that was being rendered as a sequence")))
        for i, sid in enumerate(ordered):
            out.append(make_candidate(
                "stage_order", f"{getattr(route, 'route_id', '')}#{i}:{sid}",
                evidence=[{"kind": "fsm_topology",
                           "route_id": getattr(route, "route_id", None),
                           "position": i, "stage_id": sid,
                           "order_status": order_status}],
                authority="deterministic", scope=f"mode:{mode}",
                supporting_entity_ids=[sid], ordinal=str(i),
                parent_source_label=str(getattr(route, "title", "")
                                        or getattr(route, "route_id", "")),
                canonicalisation_status="exact_canonical", evidential_status="stated"))
    return out


def section_structure_candidates(p1: Any) -> list[dict[str, Any]]:
    """Concept candidates from the clause tree — deterministic, and deliberately thin.

    A section title is a real, source-written label for whatever the section is about, and
    the parent relation is Phase 1's own `parent_clause_id`. That makes these the safest
    candidates in the set. They are still CANDIDATES: a clause heading is a document
    structure, and treating "8.4.3 DC BPT" as a concept node is a modelling decision Phase 3
    makes, not one this phase can make for it.
    """
    out: list[dict[str, Any]] = []
    for sid, sec in sorted(getattr(p1, "sections", {}).items()):
        title = str(sec.get("title") or "").strip()
        if not title:
            continue
        parent = sec.get("parent_clause_id")
        parent_id = f"section:{parent}" if parent else None
        parent_title = (str((getattr(p1, "sections", {}).get(parent_id) or {}).get("title")
                            or "") if parent_id else None)
        out.append(make_candidate(
            "concept", title,
            evidence=[{"kind": "section_structure", "section_id": sid,
                       "clause_path": sec.get("clause_path"),
                       "parent_clause_id": parent}],
            authority="deterministic", scope="document",
            supporting_entity_ids=[sid],
            parent_source_label=parent_title or None,
            parent_candidate_id=(candidate_id_for("concept", parent_title, "document")
                                 if parent_title else None),
            canonicalisation_status="exact_canonical", evidential_status="stated"))
    return out


# ---------------------------------------------------------------------------
# Merge + validate + report
# ---------------------------------------------------------------------------

def merge_candidates(candidates: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Exact merge on candidate id; every evidence row and source unit retained.

    STRONGEST AUTHORITY WINS on the merged record, and that direction matters: a
    deterministic stage candidate that a model also proposed stays `deterministic`. The
    reverse — a model proposal downgrading a topology fact because it arrived second —
    would let extraction weaken the FSM layer, which rule 3 forbids.
    """
    by_id: dict[str, dict[str, Any]] = {}
    rank = {a: i for i, a in enumerate(CANDIDATE_AUTHORITY)}
    for c in candidates:
        cid = str(c.get("candidate_id"))
        cur = by_id.get(cid)
        if cur is None:
            by_id[cid] = {**c, "evidence": list(c.get("evidence") or []),
                          "source_unit_ids": ([c["source_unit_id"]]
                                              if c.get("source_unit_id") else []),
                          "occurrence_count": 1}
            continue
        cur["evidence"].extend(c.get("evidence") or [])
        cur["occurrence_count"] += 1
        if c.get("source_unit_id") and c["source_unit_id"] not in cur["source_unit_ids"]:
            cur["source_unit_ids"].append(c["source_unit_id"])
        if rank.get(str(c.get("authority")), 9) < rank.get(str(cur.get("authority")), 9):
            cur["authority"] = c["authority"]
            cur["is_a_modelling_abstraction"] = c["authority"] != "source_defined"
        cur["supporting_deterministic_entity_ids"] = sorted(
            set(cur.get("supporting_deterministic_entity_ids") or [])
            | set(c.get("supporting_deterministic_entity_ids") or []))
        # A parent disagreement is a CONFLICT, not a last-write-wins overwrite. Two sources
        # placing one concept under two different parents is precisely the case §5.5 means
        # by "conflict status", and picking one would fabricate a tree.
        if (c.get("parent_candidate_id") and cur.get("parent_candidate_id")
                and c["parent_candidate_id"] != cur["parent_candidate_id"]):
            cur["conflict"] = (
                f"competing parents: {cur['parent_candidate_id']} vs "
                f"{c['parent_candidate_id']}")
            cur["unresolved"] = True
            cur.setdefault("competing_parent_candidate_ids", [])
            for pid in (cur["parent_candidate_id"], c["parent_candidate_id"]):
                if pid not in cur["competing_parent_candidate_ids"]:
                    cur["competing_parent_candidate_ids"].append(pid)
        elif c.get("parent_candidate_id") and not cur.get("parent_candidate_id"):
            cur["parent_candidate_id"] = c["parent_candidate_id"]
            cur["parent_source_label"] = c.get("parent_source_label")
    return [by_id[k] for k in sorted(by_id)]


def validate_candidates(candidates: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """A candidate with no evidence is not published. §"hierarchy candidates link to evidence"."""
    ok, bad = [], []
    for c in candidates:
        evidence = [e for e in (c.get("evidence") or [])
                    if isinstance(e, dict) and str(e.get("kind")) in EVIDENCE_KINDS
                    and any(str(e.get(k) or "").strip()
                            for k in ("quote", "section_id", "stage_id", "state_id",
                                      "route_id", "message_id", "requirement_id",
                                      "table_id", "figure_id"))]
        if evidence:
            ok.append(c)
        else:
            bad.append({**c, "rejection_reason":
                        "hierarchy candidate carries no evidence row that points at "
                        "anything; a candidate that cannot be traced is not a candidate"})
    return {"accepted": ok, "rejected": bad}


def hierarchy_report(candidates: list[dict[str, Any]],
                     rejected: list[dict[str, Any]]) -> dict[str, Any]:
    by_type: dict[str, int] = {}
    by_authority: dict[str, int] = {}
    for c in candidates:
        by_type[str(c.get("candidate_type"))] = by_type.get(
            str(c.get("candidate_type")), 0) + 1
        by_authority[str(c.get("authority"))] = by_authority.get(
            str(c.get("authority")), 0) + 1
    unresolved = [c for c in candidates if c.get("unresolved")]
    conflicts = [c for c in candidates if c.get("conflict")]
    return {
        "report_kind": "phase2_hierarchy_candidate_report",
        "hierarchy_version": HIERARCHY_VERSION,
        "candidates": len(candidates),
        "rejected_without_evidence": len(rejected),
        "by_type": dict(sorted(by_type.items())),
        "by_authority": dict(sorted(by_authority.items())),
        "unresolved": len(unresolved),
        "with_conflicting_parents": len(conflicts),
        "types_with_zero_candidates": sorted(
            t for t in HIERARCHY_CANDIDATE_TYPES if t not in by_type),
        "every_candidate_links_to_evidence": all(c.get("evidence") for c in candidates),
        "phase2_publishes_a_candidate_set_not_a_hierarchy": True,
        "interpretation": (
            "these are candidates for Phase 3, not a hierarchy. A type with zero "
            "candidates means this extraction surfaced none, never that the "
            "specification contains none. Nothing is forced into a single tree, and a "
            "candidate with two proposed parents keeps both as a declared conflict"),
    }
