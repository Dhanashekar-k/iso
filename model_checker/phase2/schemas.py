#!/usr/bin/env python3
"""
phase2/schemas.py — Phase 2 vocabulary, fact schemas, deterministic VALIDATORS,
and the coverage-guaranteed ledger builder.

This module is the GATE. The LLM (phase2/prompts.py + the driver) only PROPOSES
dispositions and facts; nothing here trusts the LLM. Every function fails toward
NEEDS_REVIEW / quarantine, never toward a fabricated pass.

Three jobs:
  1. validate_fact()        — schema + evidence-substring grounding + finiteness /
                              no-raw-bytes / no-bare-boolean checks (Plan §2.3).
  2. apply_disposition_gate() — the OUT_OF_SCOPE-on-high-relevance guard (Plan §2.3).
  3. build_ledger()         — iterate unit_inventory and emit EXACTLY one ledger row
                              per inventory id (coverage is structural, not LLM-trusted).

Nothing in here calls the network or reads config policy directly except through the
small `Policy` value object the driver fills from config.yaml.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable

# ---------------------------------------------------------------------------
# Vocabularies (the single definitions live in config.yaml; mirrored here as the
# code-level contract. The driver asserts these match config at startup.)
# ---------------------------------------------------------------------------
DISPOSITIONS = {"MODELED", "ABSTRACTED", "DEFERRED", "OUT_OF_SCOPE", "NEEDS_REVIEW"}
IN_MODEL = {"MODELED", "ABSTRACTED"}                 # only these may carry facts
FACT_TYPES = {"entity", "certificate_profile", "guard", "mode_rule", "field"}

# fact_type -> output file key under outputs.phase2.facts.*
FACT_FILE_KEY = {
    "entity": "entities",
    "certificate_profile": "certificate_profiles",
    "guard": "guards",
    "mode_rule": "mode_rules",
    "field": "fields",
}

# A guard/field abstraction must be one of these (Principle 3: abstract by the
# relation a guard tests). "predicate" is the only one allowed to be boolean-shaped,
# and even then it must be DECOMPOSED into named subpredicates (no opaque auth_valid).
ABSTRACTIONS = {"identity_enum", "membership_enum", "ordered_tuple", "predicate"}
NEEDS_FINITE_DOMAIN = {"identity_enum", "membership_enum"}  # must ship an allowed set

# Opaque / generic predicate names that defeat the "decompose the decision" rule.
OPAQUE_PREDICATES = {
    "auth_valid", "authvalid", "valid", "ok", "is_ok", "is_valid", "verified",
    "authorized", "authenticated", "good", "pass", "accept", "accepted", "true",
}

# a token that looks like a mimicked raw byte/octet VALUE (not allowed as a modeled
# value/domain element). Evidence QUOTES may contain these — only modeled values can't.
_RAW_BYTE_RE = re.compile(r"^\s*0x[0-9a-fA-F]+\s*$")
_LONG_HEX_RE = re.compile(r"^[0-9a-fA-F]{8,}$")

_WS_RE = re.compile(r"\s+")


def normalize_ws(s: str) -> str:
    return _WS_RE.sub(" ", (s or "")).strip()


def sanitize_id(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.:#-]+", "_", str(s)).strip("_") or "x"


def normalize_unit_ref(x: Any) -> str:
    """Coerce an LLM-returned unit reference to a BARE id.

    The model is shown each member as ``[V2G20-1003] (requirement; ...)`` and often
    copies the bracketed form back into ``unit_id`` / ``source_unit_id`` (e.g.
    ``"[V2G20-1003]"`` or the 1-element list ``["V2G20-1003"]``). Those formatting
    artifacts made correct answers fail the exact ``id in batch`` membership check
    (logged as "omitted member" / quarantined as source_outside_unit). Strip the
    surrounding brackets/quotes/whitespace so a correctly-identified unit is matched.

    Returns '' when the value cannot be reduced to a single token (e.g. a real
    multi-id reference) so the caller still fails closed rather than mis-attributing.
    """
    if isinstance(x, list):
        x = x[0] if len(x) == 1 else ""
    if not isinstance(x, str):
        return ""
    s = x.strip().strip("[]").strip().strip("'\"").strip()
    if "," in s:                 # a real multi-source reference: cannot attribute one quote
        return ""
    return s


# ---------------------------------------------------------------------------
# Policy — the slice of config.yaml the validators need (driver fills this).
# ---------------------------------------------------------------------------
@dataclass
class Policy:
    require_substring_grounding: bool = True
    normalize_whitespace: bool = True
    min_quote_chars: int = 12
    element_wise_grounding: bool = True
    element_min_grounding_chars: int = 3
    schema_must_be_in_scope: bool = True
    out_of_scope_min_reason_chars: int = 40
    generic_reasons: tuple[str, ...] = ()
    llm_judged_unit_types: tuple[str, ...] = ("requirement", "table", "figure")
    world_modes: tuple[str, ...] = ("AC", "DC", "WPT", "ACDP")
    secc_subpredicates: tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# Source-text index — maps an inventory unit id to the verbatim text a quote from
# that unit must be a substring of. Built ONCE by the driver from Phase-0 data.
# ---------------------------------------------------------------------------
def build_source_text_index(
    requirements: list[dict], tables: list[dict], figures: list[dict]
) -> dict[str, str]:
    idx: dict[str, str] = {}
    for r in requirements:
        idx[r["id"]] = " ".join(r.get("normative_blocks") or [])
    for t in tables:
        tid = t["table_id"]
        parts: list[str] = [t.get("caption") or "", t.get("summary") or ""]
        parts += [str(c) for c in (t.get("header") or [])]
        for i, row in enumerate(t.get("rows") or []):
            cells = row.get("cells") if isinstance(row, dict) else row
            cell_txt = " ".join(str(c) for c in (cells or []))
            idx[f"{tid}#row{i}"] = cell_txt
            parts.append(cell_txt)
        idx[tid] = " ".join(p for p in parts if p)
    for f in figures:
        fid = f["figure_id"]
        idx[fid] = " ".join(
            p for p in [f.get("caption") or "", f.get("detailed_description") or ""] if p
        )
    return idx


# Unicode punctuation that OCR (and the model "cleaning" it) swaps for ASCII equivalents.
_PUNCT_FOLD = {
    "–": "-", "—": "-", "‒": "-", "−": "-",        # dash variants
    "‘": "'", "’": "'", "‚": "'", "′": "'",        # single-quote variants
    "“": '"', "”": '"', "″": '"',                       # double-quote variants
    " ": " ", " ": " ", " ": " ", " ": " ",        # nbsp / thin spaces
}
# Renderer scaffolding the model may copy verbatim from a shown TABLE (header:/rowN: labels).
_SCAFFOLD_RE = re.compile(r"\b(?:header|row\d+)\s*:", re.IGNORECASE)


def _fold_punct(s: str) -> str:
    for k, v in _PUNCT_FOLD.items():
        s = s.replace(k, v)
    return s


def _ground_norm(s: str) -> str:
    """Aggressive normalization for the TOLERANT grounding fallback.

    Folds unicode punctuation to ASCII, drops the renderer's table scaffolding
    (header:/rowN:), keeps alphanumeric tokens only, lowercases. A quote grounds
    loosely iff its content-token SEQUENCE is a contiguous substring of the source's.
    This rescues quotes the model copied FAITHFULLY but that differ from the raw index
    only by (a) OCR punctuation/case or (b) the table serialization the model was shown.
    It does NOT admit paraphrases: the ordered alphanumeric tokens must still match
    contiguously, so reworded or invented evidence still fails.
    """
    s = _fold_punct(s or "")
    s = _SCAFFOLD_RE.sub(" ", s)
    s = re.sub(r"[^0-9A-Za-z]+", " ", s).lower()
    return _WS_RE.sub(" ", s).strip()


def quote_is_grounded(quote: str, source_text: str, pol: Policy) -> bool:
    if not quote or len(quote.strip()) < pol.min_quote_chars:
        return False
    if not pol.require_substring_grounding:
        return True
    q, s = quote, source_text or ""
    if pol.normalize_whitespace:
        q, s = normalize_ws(q), normalize_ws(s)
    if q and q in s:
        return True
    # Tolerant fallback: punctuation/case/table-serialization-insensitive token match.
    # Still requires >= min_quote_chars of content so a few tokens can't match by accident.
    qn, sn = _ground_norm(quote), _ground_norm(source_text)
    return bool(qn) and len(qn) >= pol.min_quote_chars and qn in sn


# ---------------------------------------------------------------------------
# 1. FACT validation
# ---------------------------------------------------------------------------
def _looks_like_raw_value(v: Any) -> bool:
    if not isinstance(v, str):
        return False
    return bool(_RAW_BYTE_RE.match(v) or _LONG_HEX_RE.match(v))


def _finite_str_list(v: Any) -> list[str] | None:
    """A finite, non-empty list of short string tokens, or None if invalid."""
    if not isinstance(v, list) or not v:
        return None
    out = []
    for x in v:
        if not isinstance(x, (str, int, float, bool)):
            return None
        out.append(str(x))
    return out


# The modeled payload of a LIST-bearing fact (the values that become NuSMV domain /
# ordered-tuple elements). These legitimately span several table cells/rows, so a single
# contiguous evidence_quote cannot contain them all.
def _modeled_elements(fact: dict) -> list[str] | None:
    for k in ("ordered_fields", "ordered_elements", "domain"):
        v = _finite_str_list(fact.get(k))
        if v:
            return v
    return None


def _elements_grounded(elements: list[str], source_text: str, pol: Policy) -> bool:
    """True iff EVERY element is an individually-grounded verbatim token-substring of the
    source (after the same OCR/table-serialization normalization quote_is_grounded uses).
    This is STRICTER per value than one stitched quote — each modeled value is traced to a
    verbatim source token, and paraphrase still fails — while allowing the list to span
    rows. Elements too short to ground safely (< element_min_grounding_chars normalized)
    make the whole fact fall back to the single-quote rule, erring toward precision."""
    sn = _ground_norm(source_text)
    if not sn:
        return False
    for el in elements:
        en = _ground_norm(str(el))
        if len(en) < pol.element_min_grounding_chars or en not in sn:
            return False
    return True


def validate_fact(
    fact: dict,
    *,
    allowed_source_ids: set[str],
    source_text_of: dict[str, str],
    pol: Policy,
) -> tuple[bool, dict, str]:
    """
    Return (ok, cleaned_fact, error). On failure the caller quarantines the fact AND
    downgrades the source unit to NEEDS_REVIEW (ungrounded evidence is a hard stop).
    """
    if not isinstance(fact, dict):
        return False, {"raw": fact}, "not_an_object"

    ftype = fact.get("type")
    if ftype not in FACT_TYPES:
        return False, dict(fact), f"invalid_fact_type:{ftype}"

    src = normalize_unit_ref(fact.get("source_unit_id"))
    if not src or src not in allowed_source_ids:
        return False, dict(fact), f"source_outside_unit:{fact.get('source_unit_id')}"

    quote = fact.get("evidence_quote") or ""
    src_text = source_text_of.get(src, "")
    grounded = quote_is_grounded(quote, src_text, pol)
    if not grounded and pol.element_wise_grounding:
        # Element-wise fallback for table-derived LIST facts: the values span cells/rows,
        # so the single quote often isn't a contiguous span. Accept iff every modeled
        # element grounds individually AND the quote is present as provenance (>= min
        # chars). Raw-value / finiteness checks in _validate_typed still run afterward,
        # so a hex domain that grounds element-wise is still rejected there.
        elems = _modeled_elements(fact)
        if (elems and len(normalize_ws(quote)) >= pol.min_quote_chars
                and _elements_grounded(elems, src_text, pol)):
            grounded = True
    if not grounded:
        return False, dict(fact), "evidence_quote_not_grounded"

    cleaned = dict(fact)
    cleaned["source_unit_id"] = src
    cleaned["evidence_quote"] = quote

    # type-specific schema + abstraction checks ---------------------------------
    err = _validate_typed(cleaned, pol)
    if err:
        return False, cleaned, err
    return True, cleaned, ""


def _validate_typed(f: dict, pol: Policy) -> str:
    t = f["type"]

    if t == "certificate_profile":
        fields = _finite_str_list(f.get("ordered_fields"))
        if not fields:
            return "cert_profile_missing_ordered_fields"
        if any(_looks_like_raw_value(x) for x in fields):
            return "cert_profile_field_is_raw_value"  # we keep field NAMES + order, not bytes
        # optional sets must be finite if present
        for k in ("forbidden_profiles", "allowed_profiles"):
            if k in f and _finite_str_list(f[k]) is None:
                return f"cert_profile_{k}_not_finite"
        return ""

    if t == "guard":
        abstr = f.get("abstraction")
        if abstr not in ABSTRACTIONS:
            return f"guard_bad_abstraction:{abstr}"
        # The "decompose the decision" rule applies ONLY to the boolean-shaped
        # `predicate` abstraction. For identity_enum / membership_enum the modeled
        # content is the finite DOMAIN (e.g. allowed hashes / curves / root CAs), and
        # for ordered_tuple it is the ORDERED ELEMENTS — those carry the relation, so
        # requiring subpredicates there wrongly rejected correctly-abstracted facts.
        if abstr == "predicate":
            subs = _finite_str_list(f.get("subpredicates")) or []
            named = [s for s in subs if s.strip().lower() not in OPAQUE_PREDICATES]
            if not named:
                return "guard_not_decomposed_or_opaque"
        elif abstr in NEEDS_FINITE_DOMAIN:
            dom = _finite_str_list(f.get("domain"))
            if not dom:
                return "guard_membership_identity_needs_finite_domain"  # no bare boolean
            if any(_looks_like_raw_value(x) for x in dom):
                return "guard_domain_is_raw_value"
        elif abstr == "ordered_tuple":
            if _finite_str_list(f.get("ordered_elements")) is None:
                return "guard_ordered_tuple_needs_ordered_elements"
        return ""

    if t == "field":
        abstr = f.get("abstraction")
        if abstr not in ABSTRACTIONS:
            return f"field_bad_abstraction:{abstr}"
        if not (f.get("name") and isinstance(f["name"], str)):
            return "field_missing_name"
        if abstr in NEEDS_FINITE_DOMAIN:
            dom = _finite_str_list(f.get("domain"))
            if not dom:
                return "field_needs_finite_domain"      # identity/membership -> enum, never bytes
            if any(_looks_like_raw_value(x) for x in dom):
                return "field_domain_is_raw_value"
        if abstr == "ordered_tuple" and _finite_str_list(f.get("ordered_elements")) is None:
            return "field_ordered_tuple_needs_ordered_elements"
        return ""

    if t == "mode_rule":
        modes = _finite_str_list(f.get("modes"))
        if not modes:
            return "mode_rule_missing_modes"
        allowed = set(pol.world_modes) | {"COMMON", "ALL"}
        if any(m not in allowed for m in modes):
            return "mode_rule_unknown_mode"
        if not (f.get("rule") and isinstance(f["rule"], str)):
            return "mode_rule_missing_rule"
        return ""

    if t == "entity":
        if not (f.get("name") and isinstance(f["name"], str)):
            return "entity_missing_name"
        if not (f.get("role") and isinstance(f["role"], str)):
            return "entity_missing_role"
        return ""

    return f"unhandled_fact_type:{t}"


# ---------------------------------------------------------------------------
# 2. Disposition gate — OUT_OF_SCOPE on a high-relevance content unit needs an
#    extended justification, else it is forced to NEEDS_REVIEW (Plan §2.3).
# ---------------------------------------------------------------------------
def gate_member_disposition(
    *, disposition: str, reason: str, high_relevance: bool, pol: Policy
) -> tuple[str, str]:
    """Return (possibly-corrected disposition, reason)."""
    if disposition not in DISPOSITIONS:
        return "NEEDS_REVIEW", f"invalid disposition from LLM: {disposition!r}"
    if disposition == "OUT_OF_SCOPE" and high_relevance:
        r = (reason or "").strip()
        if (len(r) < pol.out_of_scope_min_reason_chars
                or r.lower() in {g.lower() for g in pol.generic_reasons}):
            return ("NEEDS_REVIEW",
                    "OUT_OF_SCOPE on a high-relevance unit without extended justification "
                    f"(reason too short/generic: {r!r})")
    return disposition, reason


# ---------------------------------------------------------------------------
# 3. Ledger builder — iterate inventory so coverage is structural, not LLM-trusted.
# ---------------------------------------------------------------------------
def _derive_section_disposition(member_disps: list[str], high_relevance: bool) -> tuple[str, str]:
    """A section is a structural container; its disposition reflects its members."""
    s = set(member_disps)
    if not member_disps:
        if high_relevance:
            return "DEFERRED", ("empty structural section node; relevance from title only; "
                                "content (if any) lives in child sections judged separately")
        return "OUT_OF_SCOPE", "empty structural section node (no owned content)"
    if s & IN_MODEL:
        return "MODELED", "structural container of MODELED/ABSTRACTED member(s)"
    if "DEFERRED" in s:
        return "DEFERRED", "structural container; member(s) deferred"
    if "NEEDS_REVIEW" in s:
        return "NEEDS_REVIEW", "structural container; member(s) need review (member carries the block)"
    return "OUT_OF_SCOPE", "structural container; all members out of scope"


# --- deterministic schema detection (a message/type schema is STRUCTURE; it may not be
# dropped) -------------------------------------------------------------------------------
_SCHEMA_FIG_RE = re.compile(r"schema diagram\s*[–\-—:]*\s*(.+)", re.I)
_SCHEMA_TAB_RE = re.compile(r"semantics and type definition\s+(?:for\s+)?[-–]?\s*(.+)", re.I)


def schema_type_name(title_or_caption: str, unit_type: str) -> str | None:
    """If the unit IS a message/type schema, return its normalized TYPE NAME (so a figure
    'Schema diagram - X' and a table 'Semantics and type definition for X' map to the same
    key X), else None. Used to enforce 'a schema is never silently OUT_OF_SCOPE' while still
    allowing a redundant schema to be dropped when a same-type sibling is already modeled."""
    c = title_or_caption or ""
    m = _SCHEMA_FIG_RE.search(c) if unit_type == "figure" else (
        _SCHEMA_TAB_RE.search(c) if unit_type == "table" else None)
    if not m:
        return None
    norm = re.sub(r"[^a-z0-9]", "", m.group(1).lower())
    return norm or None


def build_ledger(
    *,
    inventory: list[dict],
    member_decisions: dict[str, dict],   # unit_id -> {disposition, reason, assigned_by, evidence_ids, fact_ids, cu_id}
    cu_by_section: dict[str, dict],      # section_id -> conceptual unit
    pol: Policy,
) -> tuple[list[dict], dict]:
    """
    Produce exactly one ledger row per inventory id. Structural rows (section,
    table_row) are derived deterministically; content rows come from gated LLM
    decisions, defaulting to NEEDS_REVIEW when the LLM omitted/failed a unit.
    """
    content_types = set(pol.llm_judged_unit_types)
    ledger: list[dict] = []

    for inv in inventory:
        uid = inv["unit_id"]
        utype = inv["unit_type"]
        high = bool(inv.get("high_relevance"))
        row = {
            "unit_id": uid,
            "unit_type": utype,
            "section_id": inv.get("section_id"),
            "high_relevance": high,
            "relevance_terms": inv.get("relevance_terms") or [],
            "evidence_ids": [],
            "fact_ids": [],
        }

        if utype == "table_row":
            parent = inv.get("parent_table_id")
            pd = member_decisions.get(parent)
            disp = pd["disposition"] if pd else "NEEDS_REVIEW"
            row.update({
                "disposition": disp,
                "assigned_by": "inherited_table",
                "reason": (f"inherits parent table {parent} disposition"
                           if pd else f"parent table {parent} not dispositioned by LLM"),
                "cu_id": pd.get("cu_id") if pd else None,
            })

        elif utype == "section":
            cu = cu_by_section.get(uid)
            member_ids: list[str] = []
            if cu:
                m = cu.get("members", {})
                member_ids = (m.get("requirements") or []) + (m.get("tables") or []) + (m.get("figures") or [])
            disps = [member_decisions[m]["disposition"] for m in member_ids if m in member_decisions]
            disp, reason = _derive_section_disposition(disps, high)
            row.update({
                "disposition": disp, "assigned_by": "structural_derivation",
                "reason": reason, "cu_id": cu.get("cu_id") if cu else None,
            })

        elif utype in content_types:
            md = member_decisions.get(uid)
            if md:
                row.update({
                    "disposition": md["disposition"],
                    "assigned_by": md.get("assigned_by", "llm"),
                    "reason": md.get("reason", ""),
                    "evidence_ids": md.get("evidence_ids", []),
                    "fact_ids": md.get("fact_ids", []),
                    "cu_id": md.get("cu_id"),
                })
            else:
                row.update({
                    "disposition": "NEEDS_REVIEW", "assigned_by": "fallback_needs_review",
                    "reason": "LLM produced no decision for this unit (task failed or omitted it)",
                    "cu_id": None,
                })
        else:
            # any other inventory type: record, never silently drop
            row.update({
                "disposition": "OUT_OF_SCOPE", "assigned_by": "structural_derivation",
                "reason": f"non-judged inventory type '{utype}'", "cu_id": None,
            })

        # A unit blocks the pipeline iff it is a high-relevance CONTENT unit left
        # at NEEDS_REVIEW. Structural rows never block (the offending member does).
        row["blocks_pipeline"] = bool(
            row["disposition"] == "NEEDS_REVIEW" and high and utype in content_types
        )
        ledger.append(row)

    # ---- deterministic SCHEMA-IN-SCOPE rule ----------------------------------------
    # A message/type schema is STRUCTURE (the model's variables + domains) and may NEVER
    # be silently OUT_OF_SCOPE. It MAY stay OOS only when a SAME-TYPE sibling (the table
    # for a figure, or vice-versa) is already MODELED/ABSTRACTED — then the structure is
    # captured and the duplicate is correctly dropped. Otherwise the structure is captured
    # NOWHERE, so flip the unit to NEEDS_REVIEW (re-classify MODELED for control-plane /
    # ABSTRACTED for data-plane). This removes LLM discretion to drop a schema and closes
    # the figure<->partner-table coverage holes deterministically.
    if pol.schema_must_be_in_scope:
        inv_by_id = {i["unit_id"]: i for i in inventory}
        schema_rows: list[tuple[dict, str]] = []
        type_disps: dict[str, set] = {}
        for r in ledger:
            i = inv_by_id.get(r["unit_id"], {})
            tn = schema_type_name(i.get("title_or_caption", ""), r["unit_type"])
            if tn:
                schema_rows.append((r, tn))
                type_disps.setdefault(tn, set()).add(r["disposition"])
        for r, tn in schema_rows:
            if r["disposition"] == "OUT_OF_SCOPE" and not (type_disps.get(tn, set()) & IN_MODEL):
                r["disposition"] = "NEEDS_REVIEW"
                r["assigned_by"] = "schema_in_scope_rule"
                r["reason"] = (
                    f"schema for type '{tn}' was OUT_OF_SCOPE but no same-type unit is "
                    f"MODELED/ABSTRACTED — message/type structure captured nowhere; re-classify "
                    f"MODELED (control-plane) or ABSTRACTED (data-plane)")
                r["blocks_pipeline"] = bool(
                    r.get("high_relevance") and r["unit_type"] in content_types)

    # ---- coverage self-check (defense in depth; should be impossible to fail) ----
    inv_ids = [i["unit_id"] for i in inventory]
    led_ids = [r["unit_id"] for r in ledger]
    from collections import Counter
    inv_set, led_count = set(inv_ids), Counter(led_ids)
    missing = sorted(inv_set - set(led_count))
    multi = sorted([u for u, n in led_count.items() if n > 1])
    extra = sorted(set(led_count) - inv_set)

    from collections import Counter as _C
    by_disp = dict(_C(r["disposition"] for r in ledger))
    blockers = [r for r in ledger if r["blocks_pipeline"]]
    summary = {
        "ledger_rows": len(ledger),
        "inventory_ids": len(inv_set),
        "coverage_ok": not (missing or multi or extra),
        "missing": missing[:10], "multi_owned": multi[:10], "extra": extra[:10],
        "by_disposition": by_disp,
        "blocking_units": len(blockers),
        "blocking_examples": [
            {"unit_id": b["unit_id"], "type": b["unit_type"], "reason": b["reason"]}
            for b in blockers[:25]
        ],
    }
    return ledger, summary
