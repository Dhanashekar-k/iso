"""Deterministic structural scope: inherit routing metadata, never semantic content.

WHY THIS MODULE EXISTS — the measured finding, not the assumed one
------------------------------------------------------------------
The completed 9,231-call run recorded 2,333 `records_missing_required_fields`, of which
**2,312 were `applicability_cue.dimensions`**. The hypothesis under investigation was that
parent/grandparent/section/message/stage/FSM/mode-route metadata was available and the
resolver simply failed to walk it.

Measured against the real graph, that hypothesis is **false**, and the evidence is
one-sided:

* `build_candidates()` DOES walk the whole ancestor chain — `ancestor_titles=[p1.section_title(a)
  for a in p1.ancestor_section_ids(section_id)]` — at four call sites. Inheritance works:
  408 requirements, 92 tables, 80 figures and 138 source units resolved `mode` *explicit*,
  and 57 more resolved *inherited*.
* Of the 2,312 records, **2,251 (97.4%) have no mode token in their own title, in any
  ancestor title, in their identifier or caption, and no stage / FSM / mode-route /
  message ownership edge.** Not one of them.
* Phase 1's ancestor chains are complete. Checked every section: **zero** of the 2,251
  sits under a clause whose title carries a mode token. There is no missed inheritance.
* 907 of the 2,251 (40.3%) sit under a section whose title is literally *Common* or
  *General* — `8.3.5.3.6 Common`, `7.3.1 General`, `7.9.2.5.1 Common requirements for …`.
  The document says outright that this content is shared.
* Of the 61 records that DO have an ownership route, 56 own or are governed by transitions
  in **three or four of the four FSMs at once** (37 × AC+ACDP+DC+WPT, 19 × AC+DC+WPT).
  That is not a mode-specific scope either; it is universality expressed structurally.

So the defect is NOT a broken hierarchy walk. It is a **representational gap**: the
contract had no way to say *"this content is common to every mode"*, so mode-agnostic
content fell through to `unknown`, was planned as a last-resort `applicability_cue` LLM
call, was correctly refused by the model — the text genuinely does not state a transfer
family — and was then counted as a missing required field. 2,312 records were reported as
a defect while carrying the correct answer in the worst possible shape: silence.

`C.APPLICABILITY_RESOLUTION` has included `"common"` as a legal status all along. Nothing
ever produced it. This module does.

WHAT IT MAY AND MAY NOT DO
--------------------------
It resolves **structural routing metadata** only — "this table belongs to a DC message",
"this requirement governs transitions in all four FSMs". Every value it produces carries
`extraction_method="structural_inheritance"` and names the node it came from. It never
writes a quote, and an inherited value is never presented as something the child's own
text states. Evidence-grounded semantic claims are untouched by this file.

A `common` outcome publishes **no value at all** (`values == []`). That is deliberate and
it is what makes the tiering below safe: the marker vocabulary can annotate *why* a unit
is common but can never cause a wrong mode to be published, because no mode is published.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Optional, Sequence

from . import contracts as C

#: The dimension this module resolves, and the one projected from it. `mode` is the
#: authoritative structural dimension; `transfer_family` is narrowed from it exactly as
#: `structural.project_transfer_family` does, so the two paths cannot disagree.
DIM_MODE = "mode"
DIM_TRANSFER_FAMILY = "transfer_family"

SCOPE_POLICY_VERSION = "scope-inherit-1"

# --- outcome statuses ------------------------------------------------------
STATUS_RESOLVED = "resolved"        #: a specific scope, inherited or owned
STATUS_COMMON = "common"            #: POSITIVE evidence of universality; publishes NO value
STATUS_CONFLICT = "conflict"        #: independent equal-strength routes disagree
STATUS_UNKNOWN = "unknown"          #: evaluated; NO scope signal of any kind was found
STATUS_UNRESOLVED = "unresolved"    #: evaluated, a signal existed but decided nothing

#: THE DISTINCTION THIS MODULE EXISTS TO KEEP. `common` is a CLAIM — "this applies to every
#: mode" — and a claim needs evidence. `unknown` is the absence of one.
#:
#: An earlier version of this file classified 1,344 records as common-by-absence:
#: no local token, no scoped ancestor, no ownership route, therefore universal. That
#: inference is invalid. Absence of a scope signal is evidence that scope is NOT
#: ESTABLISHED, never evidence that the record applies everywhere. The two are different
#: downstream: a `common` record legitimately answers a mode-filtered query, while an
#: `unknown` record must be carried as NON-EXCLUDING evidence — never asserted as
#: universal, and never hard-filtered out either.
#:
#: `common` is now reachable ONLY through positive evidence. See `COMMON_TIERS`.
UNIVERSAL_EVIDENCE_REQUIRED = (
    "`common` asserts applicability to every mode and therefore requires positive "
    "structural evidence. Absence of a scope signal is `unknown`.")

# --- resolution methods, strongest first ----------------------------------
# This IS the precedence order. `_METHOD_RANK` is derived from it, so the ordering is
# stated once and cannot drift between the docstring and the code.
METHOD_ORDER = (
    "local_explicit_identifier",      # 1. the unit's own id says the mode
    "local_caption_override",         # 2. its own caption/title says the mode
    "own_section_title",              # 3. the section it lives in says the mode
    "nearest_scoped_ancestor",        # 4. the nearest ancestor section that says one
    "owning_message_or_type",         # 5. deterministic message/type/field ownership
    "stage_or_fsm_ownership",         # 6. deterministic stage/FSM/mode-route ownership
)
_METHOD_RANK = {m: len(METHOD_ORDER) - i for i, m in enumerate(METHOD_ORDER)}
# THE TWO LOCAL METHODS SHARE A RANK. Both are the unit speaking about itself, so neither
# outranks the other and a disagreement between them is a real contradiction in the source
# — `AC_ChargeLoopReq_...` captioned "DC specific limits" — not a precedence question.
# Everything else is a strict total order, which is what makes "nearer wins" unambiguous.
_METHOD_RANK["local_caption_override"] = _METHOD_RANK["local_explicit_identifier"]

#: Ownership edges and which side of them names the owner. Read off the real graph:
#: `requirement --GOVERNS--> transition:<MODE>:n`, `<unit> --BELONGS_TO_STAGE--> stage`,
#: `stage --PART_OF_MODE_ROUTE--> mode_route`, `type --HAS_FIELD--> field`.
_OWNERSHIP_OUT = {
    "GOVERNS": "stage_or_fsm_ownership",
    "BELONGS_TO_STAGE": "stage_or_fsm_ownership",
    "PART_OF_MODE_ROUTE": "stage_or_fsm_ownership",
}
_OWNERSHIP_IN = {
    "HAS_FIELD": "owning_message_or_type",
    "HAS_STATE": "stage_or_fsm_ownership",
    "HAS_TRANSITION": "stage_or_fsm_ownership",
}

#: Relations that are a CROSS-REFERENCE, never ownership. Listed so the exclusion is a
#: stated decision rather than the accident of which relations the loops above happen to
#: name. `MENTIONS` and `CITES` are how a common clause points at a mode-specific one;
#: treating either as ownership would give every general requirement the scope of whatever
#: it happened to cite, which is the single most damaging thing this module could do.
NON_OWNERSHIP_RELATIONS = ("MENTIONS", "CITES", "DEFINED_IN", "PRECEDES", "RESPONSE_TO",
                           "EXPANDS_TO", "SENT_BY", "RECEIVED_BY", "USES_TIMER",
                           "HAS_RESPONSE_CODE", "FROM_STATE", "TO_STATE",
                           "FIELD_HAS_TYPE")

#: EXPLICIT UNIVERSAL markers. A phrase that ASSERTS applicability to every mode. These
#: resolve `common` wherever they appear, because they are a statement about scope rather
#: than a heading style.
EXPLICIT_UNIVERSAL_MARKERS = (
    "all modes", "any mode", "all transfer families", "all energy transfer modes",
    "applies to all energy transfer modes", "common to ac, dc, wpt and acdp",
    "common to all modes", "mode independent", "mode-independent",
)
_UNIVERSAL_RE = re.compile("|".join(re.escape(m) for m in EXPLICIT_UNIVERSAL_MARKERS),
                           re.IGNORECASE)

#: CONTEXTUAL markers. `Common` is a heading word, not a universality claim, and what it
#: means depends entirely on what it sits under:
#:
#:     AC charging > Common requirements        -> AC       (not universal)
#:     WPT > Common message definitions         -> WPT
#:     Global protocol root > Common …          -> common   (global scope confirmed)
#:
#: The first two never reach this code — a mode token anywhere in the chain produces a
#: `nearest_scoped_ancestor` candidate that outranks any lexical marker, which is the
#: precedence rule "a lexical marker must never override a nearer mode-specific ancestor"
#: enforced structurally rather than by a special case. Reaching here means the whole
#: ancestor chain is mode-free, so `Common` is being read at global scope and does assert
#: shared applicability.
CONTEXTUAL_COMMON_MARKERS = ("common",)
_CONTEXTUAL_RE = re.compile(r"\b(?:%s)\b" % "|".join(CONTEXTUAL_COMMON_MARKERS),
                            re.IGNORECASE)

#: `General` / `Generic` are NOT here, and that is the correction.
#:
#: `General` is a document-structure word meaning "the introductory subsection of whatever
#: this is", not a claim that the content applies to every mode. `7.3.1 General` under
#: `7.3 Security concept` says the subsection is introductory; it says nothing about
#: transfer families. Treating it as universal manufactures a scope claim out of a heading
#: convention — the same error as treating absence of scope as universality, one level up.
#: A `General` section with no other positive signal is `unknown`.
NON_UNIVERSAL_HEADING_WORDS = ("general", "generic", "overview", "introduction")
_HEADING_WORD_RE = re.compile(r"\b(?:%s)\b" % "|".join(NON_UNIVERSAL_HEADING_WORDS),
                              re.IGNORECASE)

COMMON_TIER_EXPLICIT_UNIVERSAL = "common_explicit_universal_statement"
COMMON_TIER_MARKER = "common_globally_scoped_marker"
COMMON_TIER_UNIVERSAL = "common_by_universal_ownership"
COMMON_TIER_MODE_ROUTE_UNION = "common_by_mode_route_union"
#: The ONLY ways to reach `common`. Every one is positive evidence; there is deliberately
#: no absence-based tier, and `test_absence_is_never_common` asserts that this stays true.
COMMON_TIERS = (COMMON_TIER_EXPLICIT_UNIVERSAL, COMMON_TIER_MARKER,
                COMMON_TIER_UNIVERSAL, COMMON_TIER_MODE_ROUTE_UNION)
#: Recorded on an `unknown` produced by a heading word that only looks universal.
METHOD_NON_UNIVERSAL_HEADING = "heading_word_is_not_a_universality_claim"

#: What an unscoped record gets instead. Named so the contract is greppable.
METHOD_NO_SCOPE_SIGNAL = "no_scope_signal"


@dataclass(frozen=True)
class ScopeResolution:
    """One dimension's structural answer for one unit, with stable provenance.

    `values` is EMPTY for `common`, `conflict` and `unresolved`. Only `resolved`
    publishes, and what it publishes is always a subset of the tokens the named source
    nodes actually carry.
    """
    dimension: str
    values: tuple[str, ...] = ()
    status: str = STATUS_UNRESOLVED
    resolution_method: str = "none"
    source_node_ids: tuple[str, ...] = ()
    distance: Optional[int] = None
    local_override: bool = False
    conflict: bool = False
    competing: tuple[tuple[str, ...], ...] = ()
    #: Never a quote. An inherited value is structural metadata and saying so in the
    #: record is what stops a downstream reader treating it as something the unit's own
    #: text states.
    extraction_method: str = "structural_inheritance"
    policy_version: str = SCOPE_POLICY_VERSION
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "dimension": self.dimension,
            "values": list(self.values),
            "status": self.status,
            "resolution_method": self.resolution_method,
            "source_node_ids": list(self.source_node_ids),
            "distance": self.distance,
            "local_override": self.local_override,
            "conflict": self.conflict,
            "competing_values": [list(c) for c in self.competing],
            "extraction_method": self.extraction_method,
            "policy_version": self.policy_version,
            "note": self.note,
        }


@dataclass
class SectionIndex:
    """Section id -> title, and the ANCESTOR CHAIN NEAREST FIRST.

    Nearest-first is the whole reason this exists as its own object: Phase 1 stores
    `ancestor_clause_ids` root-first, and "nearest ancestor wins" written against a
    root-first list silently means "outermost ancestor wins".
    """
    titles: dict[str, str] = field(default_factory=dict)
    chains: dict[str, list[str]] = field(default_factory=dict)

    @classmethod
    def from_phase1_rows(cls, rows: Iterable[Mapping[str, Any]]) -> "SectionIndex":
        titles: dict[str, str] = {}
        chains: dict[str, list[str]] = {}
        for s in rows:
            sid = str(s.get("section_id") or "")
            if not sid:
                continue
            titles[sid] = str(s.get("title") or "")
            anc = [str(c) for c in (s.get("ancestor_clause_ids") or [])]
            chains[sid] = [f"section:{c}" for c in reversed(anc)]   # NEAREST FIRST
        return cls(titles=titles, chains=chains)

    def title(self, section_id: Optional[str]) -> str:
        return self.titles.get(str(section_id or ""), "")

    def chain(self, section_id: Optional[str]) -> list[str]:
        return list(self.chains.get(str(section_id or ""), []))


def _modes_in_title(vocabulary: Any, text: Any) -> list[str]:
    """Whole-token mode hits in a STRUCTURAL surface.

    Delegates to the source-derived vocabulary, so `AC` inside `ACDP`, inside a urn or
    inside `capacity` is a fragment and never a scope — the guard the applicability work
    already established, reused rather than re-implemented.
    """
    try:
        return list(vocabulary.modes_in(text))
    except Exception:                                    # noqa: BLE001 - defensive
        return []


def _node_modes(store: Any, node_id: str) -> list[str]:
    """The mode tokens a graph node authoritatively carries."""
    node = getattr(store, "nodes", {}).get(node_id)
    if node is None:
        return []
    f = getattr(node, "metadata_facets", None) or {}
    vals = f.get("modes") or ([f["mode"]] if f.get("mode") else [])
    return sorted({str(v) for v in vals if str(v)})


def ownership_scopes(store: Any, node_id: str, *,
                     adjacency: Optional[tuple[Mapping, Mapping]] = None
                     ) -> dict[str, dict[str, Any]]:
    """Deterministic ownership routes for one unit -> {method: {modes, via}}.

    Only the relations in `_OWNERSHIP_OUT` / `_OWNERSHIP_IN` count. Everything in
    `NON_OWNERSHIP_RELATIONS` is excluded by name: a clause that CITES an AC clause is not
    an AC clause, and a message that PRECEDES a DC message is not a DC message.
    """
    if adjacency is None:
        adjacency = build_adjacency(store)
    out_e, in_e = adjacency
    routes: dict[str, dict[str, Any]] = {}

    def add(method: str, other: str) -> None:
        modes = _node_modes(store, other)
        if not modes:
            return
        slot = routes.setdefault(method, {"modes": set(), "via": set()})
        slot["modes"].update(modes)
        slot["via"].add(other)

    for rel, dst in out_e.get(node_id, ()):
        if rel in _OWNERSHIP_OUT:
            add(_OWNERSHIP_OUT[rel], dst)
    for rel, src in in_e.get(node_id, ()):
        if rel in _OWNERSHIP_IN:
            add(_OWNERSHIP_IN[rel], src)
    return {k: {"modes": sorted(v["modes"]), "via": sorted(v["via"])}
            for k, v in routes.items()}


def build_adjacency(store: Any) -> tuple[dict, dict]:
    """`(out_edges, in_edges)` as `{node_id: [(relation, other), ...]}`. Built once."""
    out_e: dict[str, list[tuple[str, str]]] = {}
    in_e: dict[str, list[tuple[str, str]]] = {}
    for e in getattr(store, "edges", {}).values():
        out_e.setdefault(e.src, []).append((e.relation, e.dst))
        in_e.setdefault(e.dst, []).append((e.relation, e.src))
    return out_e, in_e


def resolve_mode_scope(node_id: str, *, store: Any, sections: SectionIndex,
                       vocabulary: Any, all_modes: Sequence[str],
                       adjacency: Optional[tuple[Mapping, Mapping]] = None,
                       ) -> ScopeResolution:
    """The single deterministic answer for one unit's `mode` scope.

    Precedence, strongest first, exactly as `METHOD_ORDER` states it:

        1. the unit's own identifier            local_explicit_identifier
        2. the unit's own caption/title         local_caption_override
        3. its own section's title              own_section_title
        4. the nearest scoped ancestor          nearest_scoped_ancestor
        5. owning message / type                owning_message_or_type
        6. owning stage / FSM / mode route      stage_or_fsm_ownership

    A LOCAL finding at any of 1–3 overrides every ancestor, and a NEARER ancestor
    overrides a farther one — the grandparent is consulted only because the parent said
    nothing, which is the case the chain walk exists for.

    Two independent routes of the SAME rank that disagree are a `conflict`, never a
    choice. Routes of DIFFERENT rank do not conflict: that is what precedence means.
    """
    node = getattr(store, "nodes", {}).get(node_id)
    facets = (getattr(node, "metadata_facets", None) or {}) if node is not None else {}
    section_id = facets.get("section_id")

    # PRECEDENCE 1 SHARES ITS RANK WITH A LOCAL EXPLICIT MODE: an explicit ALL-MODES
    # STATEMENT is checked before the mode-token walk. `Common to AC, DC, WPT and ACDP`
    # contains four mode tokens, so a token scan would read it as a four-way scope; it is
    # a sentence asserting universality, and the sentence outranks its own vocabulary.
    chain0 = sections.chain(section_id)
    _u, _tier = _universal_marker(section_id, sections, chain0)
    if _u is not None and _tier == COMMON_TIER_EXPLICIT_UNIVERSAL:
        return ScopeResolution(
            dimension=DIM_MODE, values=(), status=STATUS_COMMON,
            resolution_method=COMMON_TIER_EXPLICIT_UNIVERSAL, source_node_ids=(_u,),
            note=(f"section {_u} is titled {sections.title(_u)!r} — an explicit "
                  f"universal statement, which outranks a token scan of its own words."))

    candidates: list[tuple[str, list[str], list[str], Optional[int]]] = []

    ident = facets.get("requirement_id") or facets.get("source_artifact_id") or ""
    if ident:
        try:
            hits = sorted(vocabulary.modes_in_identifier(ident))
        except Exception:                                # noqa: BLE001
            hits = []
        if hits:
            candidates.append(("local_explicit_identifier", hits, [node_id], 0))

    caption = facets.get("caption") or facets.get("title") or ""
    hits = _modes_in_title(vocabulary, caption)
    if hits:
        candidates.append(("local_caption_override", hits, [node_id], 0))

    own_title = sections.title(section_id)
    hits = _modes_in_title(vocabulary, own_title)
    if hits and section_id:
        candidates.append(("own_section_title", hits, [str(section_id)], 0))

    chain = sections.chain(section_id)
    for depth, anc in enumerate(chain, start=1):         # NEAREST FIRST
        hits = _modes_in_title(vocabulary, sections.title(anc))
        if hits:
            candidates.append(("nearest_scoped_ancestor", hits, [anc], depth))
            break                                        # nearer beats farther: stop
    routes = ownership_scopes(store, node_id, adjacency=adjacency)
    for method, info in sorted(routes.items()):
        candidates.append((method, info["modes"], info["via"], None))

    if not candidates:
        marker, tier = _universal_marker(section_id, sections, chain)
        if marker is not None:
            kind = ("an explicit universal statement"
                    if tier == COMMON_TIER_EXPLICIT_UNIVERSAL
                    else "a `Common` heading read at GLOBAL scope (no ancestor in this "
                         "chain carries a mode token, so it is not `AC > Common`)")
            return ScopeResolution(
                dimension=DIM_MODE, values=(), status=STATUS_COMMON,
                resolution_method=tier, source_node_ids=(marker,),
                note=(f"section {marker} is titled {sections.title(marker)!r} — {kind}. "
                      f"POSITIVE evidence."))
        heading = _heading_word_only(section_id, sections, chain)
        if heading is not None:
            return ScopeResolution(
                dimension=DIM_MODE, values=(), status=STATUS_UNKNOWN,
                resolution_method=METHOD_NON_UNIVERSAL_HEADING, source_node_ids=(),
                note=(f"section {heading} is titled {sections.title(heading)!r}. "
                      f"`General`/`Overview` is a document-structure word meaning "
                      f"\"the introductory subsection of whatever this is\" — it is not "
                      f"a claim that the content applies to every transfer mode. Scope "
                      f"is NOT established. Non-excluding evidence downstream."))
        # NO SIGNAL AT ALL -> `unknown`. Not `common`. See UNIVERSAL_EVIDENCE_REQUIRED.
        return ScopeResolution(
            dimension=DIM_MODE, values=(), status=STATUS_UNKNOWN,
            resolution_method=METHOD_NO_SCOPE_SIGNAL, source_node_ids=(),
            note=("no mode token in this unit's identifier, caption, own section title "
                  "or ANY ancestor title, and no ownership edge. Scope is NOT "
                  "ESTABLISHED — which is not the same as applying to every mode. "
                  "Retrieval must carry this as non-excluding evidence: never asserted "
                  "as universal, never hard-filtered out."))

    best_rank = max(_METHOD_RANK.get(m, 0) for m, _, _, _ in candidates)
    top = [c for c in candidates if _METHOD_RANK.get(c[0], 0) == best_rank]
    distinct = {tuple(sorted(set(v))) for _, v, _, _ in top}
    method, values, srcs, dist = top[0]
    srcs = sorted({s for _, _, ss, _ in top for s in ss})
    values = sorted({v for _, vs, _, _ in top for v in vs})

    if len(distinct) > 1:
        return ScopeResolution(
            dimension=DIM_MODE, values=(), status=STATUS_CONFLICT,
            resolution_method=method, source_node_ids=tuple(srcs), distance=dist,
            conflict=True, competing=tuple(sorted(distinct)),
            note=("two independent routes of equal precedence name different scopes; "
                  "no value is published, because choosing between them would be a "
                  "guess wearing a resolution's label"))

    # UNIVERSAL OWNERSHIP IS COMMONALITY, NOT A FOUR-WAY SCOPE. A requirement that governs
    # transitions in every FSM is not AC-and-DC-and-WPT-and-ACDP-specific; it applies
    # everywhere, and publishing all four tokens would let a mode filter match it four
    # times while a `common` record is matched once, correctly.
    if (values and set(all_modes) and set(values) >= set(all_modes)
            and method in ("owning_message_or_type", "stage_or_fsm_ownership")):
        return ScopeResolution(
            dimension=DIM_MODE, values=(), status=STATUS_COMMON,
            resolution_method=COMMON_TIER_UNIVERSAL, source_node_ids=tuple(srcs),
            note=(f"owned by / governs nodes covering every FSM mode "
                  f"{sorted(set(all_modes))}; universality PROVEN by ownership, not "
                  f"inferred from silence"))

    return ScopeResolution(
        dimension=DIM_MODE, values=tuple(values), status=STATUS_RESOLVED,
        resolution_method=method, source_node_ids=tuple(srcs), distance=dist,
        local_override=method in ("local_explicit_identifier", "local_caption_override",
                                  "own_section_title"),
        note=f"structural routing metadata inherited from {srcs}; not stated by this unit")


def _universal_marker(section_id, sections: SectionIndex,
                      chain: Sequence[str]) -> tuple[Optional[str], Optional[str]]:
    """`(section_id, tier)` for the nearest title that establishes shared scope, or None.

    Two tiers, and the order is the point:

    1. an EXPLICIT UNIVERSAL statement (*All modes*, *applies to all energy transfer
       modes*) — a claim about scope, honoured wherever it appears;
    2. a CONTEXTUAL `Common` heading read at GLOBAL scope — honoured only because this
       function is unreachable when any ancestor carries a mode token.

    `General` and friends return nothing. See `NON_UNIVERSAL_HEADING_WORDS`.
    """
    ids = ([str(section_id)] if section_id else []) + list(chain)
    for sid in ids:                                   # nearest first
        if _UNIVERSAL_RE.search(sections.title(sid) or ""):
            return sid, COMMON_TIER_EXPLICIT_UNIVERSAL
    for sid in ids:
        if _CONTEXTUAL_RE.search(sections.title(sid) or ""):
            return sid, COMMON_TIER_MARKER
    return None, None


def _heading_word_only(section_id, sections: SectionIndex,
                       chain: Sequence[str]) -> Optional[str]:
    """The nearest title carrying a heading word that is NOT a universality claim."""
    for sid in ([str(section_id)] if section_id else []) + list(chain):
        if _HEADING_WORD_RE.search(sections.title(sid) or ""):
            return sid
    return None


def project_transfer_family(mode: ScopeResolution) -> ScopeResolution:
    """Narrow a resolved `mode` to the declared `transfer_family` domain.

    Mirrors `structural.project_transfer_family`: the projection can only ever NARROW what
    `mode` decided, so a unit can never acquire a family its own strongest evidence did
    not support. `ACDP` is a connection variant and is not a transfer family, so a
    pure-ACDP mode projects to no family — `not_computed` in Pass 1's vocabulary, and here
    an explicit `unresolved` carrying the reason.
    """
    domain = set(C.dimension_domain(DIM_TRANSFER_FAMILY) or ())
    base = dict(dimension=DIM_TRANSFER_FAMILY,
                resolution_method=mode.resolution_method,
                source_node_ids=mode.source_node_ids, distance=mode.distance,
                local_override=mode.local_override)
    if mode.status != STATUS_RESOLVED:
        return ScopeResolution(**base, values=(), status=mode.status,
                               conflict=mode.conflict, competing=mode.competing,
                               note=f"projected from `mode` (status={mode.status})")
    admitted = tuple(sorted(set(mode.values) & domain))
    dropped = sorted(set(mode.values) - domain)
    if not admitted:
        return ScopeResolution(
            **base, values=(), status=STATUS_UNRESOLVED,
            note=(f"`mode`={list(mode.values)} resolved, but no token is in the declared "
                  f"transfer_family domain {sorted(domain)}; dropped {dropped}"))
    return ScopeResolution(
        **base, values=admitted, status=STATUS_RESOLVED,
        note=(f"narrowed from `mode`={list(mode.values)}"
              + (f"; tokens outside the domain dropped: {dropped}" if dropped else "")))


def resolve_unit_scope(node_id: str, *, store: Any, sections: SectionIndex,
                       vocabulary: Any, all_modes: Sequence[str],
                       adjacency: Optional[tuple[Mapping, Mapping]] = None,
                       ) -> dict[str, ScopeResolution]:
    """Both dimensions for one unit. THE entry point; everything else is internal."""
    mode = resolve_mode_scope(node_id, store=store, sections=sections,
                              vocabulary=vocabulary, all_modes=all_modes,
                              adjacency=adjacency)
    return {DIM_MODE: mode, DIM_TRANSFER_FAMILY: project_transfer_family(mode)}


#: Statuses that POSITIVELY establish scope. Only these may retire an LLM call.
#: `unknown` is emphatically not among them: an unscoped unit's own prose is exactly the
#: evidence Pass 1 deliberately declined to read (Package C removed `local_text` from
#: `build_candidates`), so the last-resort family is still the designed path for it.
POSITIVELY_RESOLVED = (STATUS_RESOLVED, STATUS_COMMON)


def is_positively_resolved(res: Mapping[str, ScopeResolution]) -> bool:
    """True when the STRUCTURE has established this unit's scope with positive evidence.

    `conflict` is deliberately excluded as well as `unknown`: a contradiction between two
    equal-strength structural routes is precisely a case where a reading of the unit's own
    text could break the tie, so the call is still worth making.
    """
    m = res.get(DIM_MODE)
    return bool(m and m.status in POSITIVELY_RESOLVED)


def is_deterministically_settled(res: Mapping[str, ScopeResolution]) -> bool:
    """Retained name, narrowed meaning: POSITIVE resolution only.

    It used to return True for `unknown` as well, which is how 1,344 unscoped records were
    quietly retired as though they had been answered.
    """
    return is_positively_resolved(res)
