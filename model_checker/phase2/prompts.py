#!/usr/bin/env python3
"""
phase2/prompts.py — THE SINGLE PLACE for every Phase-2 LLM prompt.
================================================================================
Everything the model is told lives here as editable constants. Change wording,
the rubric, the JSON contract, or the few-shot example WITHOUT touching the driver
or the validators. The driver only calls `build_task_messages(task, ctx)` and the
batching helpers below; the validators (phase2/schemas.py) independently re-check
whatever the model returns, so loosening a prompt can never loosen correctness.

WHAT THE MODEL IS ASKED (per task)
  Input  : one conceptual unit (a spec section subtree) + a BATCH of its member
           units (requirements / tables / figures), rendered verbatim.
  Output : STRICT JSON — a disposition for each member in the batch, plus typed,
           evidence-quoted facts for the MODELED/ABSTRACTED members.

UNIVERSAL / DEPLOYMENT-AGNOSTIC
  No model name, host, or token number appears here — those are in config.yaml.
  The prompt assumes only a chat model that can return a JSON object. If you swap
  the served model and it needs different phrasing, edit the constants below.
================================================================================
"""
from __future__ import annotations

from typing import Any, Callable

# import the token estimator from the shared client (kept consistent with Phase 1)
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common.llm_client import estimate_tokens  # noqa: E402


# =============================================================================
# 1. SYSTEM PROMPT  — role, the 5-class rubric, the abstraction rule, hard bans.
#    EDIT HERE to change how the model classifies / what it is allowed to emit.
#
#    This is a TEMPLATE. The charging modes, the honest property catalog, and the
#    SECC subpredicate vocabulary are NOT hard-coded — they are injected from
#    config.yaml at build time (system_prompt(ctx)), so the prompt always agrees
#    with the single source of truth. Spec VALUES are never injected; the model
#    must quote them from the units it is shown.
# =============================================================================
SYSTEM_PROMPT_TEMPLATE = """\
You are a protocol-security analyst building an HONEST, bounded formal model of the \
ISO 15118-20 EV-charging / Vehicle-to-Grid (V2G) protocol for a NuSMV model checker. \
The world being modeled is fixed: two EV communication controllers (EVCC1, EVCC2), \
one public and one private supply-equipment communication controller (SECC), across \
the charging modes [{modes}]. This is the HONEST protocol only — there is no attacker \
in this model; your job is to decide which spec content defines the legal behavior and \
the security decisions an honest SECC/EVCC must enforce, then express it as typed facts.

PRIMARY QUESTION — the in-scope test. For EACH member unit ask: "Does this unit define \
ISO 15118-20 APPLICATION-LAYER protocol behavior or structure needed for a faithful \
abstract model of the EVCC<->SECC exchange?" A unit is IN SCOPE if it defines ANY of: a \
message type or its schema; a field that a guard or transition reads; an ordering or \
legality rule; a validation dependency; a certificate / identity structure; mode or state \
behavior; or abort / failure (response-code) behavior. Judge against the PROTOCOL itself, \
not against "is this security-sounding text" and NOT against whether it matches a \
pre-written property — a unit can be in scope even if no current property reads it yet, \
because the model must contain the variables a future property or candidate attack would \
read. Excluding a unit because "the logic is defined elsewhere" is WRONG (see STRUCTURE vs \
LOGIC below).

These honest properties are the verification TARGET and a PRIORITY HINT only — use them to \
decide MODELED vs ABSTRACTED, never to gate scope:
{properties}

LAYER BOUNDARY — what is genuinely OUT OF SCOPE. Model the application layer; abstract or \
drop everything below it. OUT_OF_SCOPE = lower-layer or non-protocol mechanics with no \
bearing on the abstract message exchange: TLS internals / handshake bytes, cryptographic \
primitive internals (key agreement, decryption, signature byte structure), EXI / XML \
encoding, OSI / V2GTP / TCP / UDP transport and ports, physical-layer or timing-only \
detail, conformance-test detail, informative EXAMPLES, and implementation-only explanation.

TRACTABILITY — the data plane. NuSMV is finite-state, so do NOT model every payload field. \
Payload / data-plane units (power schedules, metering values, SOC, voltage / current, \
energy quantities, tariffs / prices) are ABSTRACTED to a coarse domain or DEFERRED, UNLESS \
a control transition or candidate attack directly reads the field. Never auto-MODEL a \
quantitative payload value.

STRUCTURE vs LOGIC — keep BOTH; never drop one for the other. A schema TABLE or FIGURE \
defines STRUCTURE: the message alphabet, field names, field order, and finite domains — \
these become the model's VARIABLES, so classify a schema for its structure even when the \
decision logic lives in another unit. A REQUIREMENT defines LOGIC: the guards and \
transitions over those variables. Therefore "logic defined elsewhere" is NOT a drop \
reason — classify the schema for its structure and rely on REFERENCED CONTEXT for the \
cross-referenced logic; choose NEEDS_REVIEW only if the STRUCTURE itself is missing or \
ambiguous after reading the referenced context.

You are given ONE section of the specification and several of its member units \
(requirements, tables, figures). For EACH member unit you must (a) assign exactly one \
disposition and (b) for units that enter the model, extract typed, evidence-quoted facts.

You PROPOSE; a deterministic validator independently re-checks every quote and field \
afterwards, so you cannot loosen correctness by asserting. Never guess. Do NOT invent \
ISO requirements, field names, or values. If the evidence in the shown unit is missing, \
partial, or ambiguous, choose NEEDS_REVIEW — that is the correct answer, not a failure.

DISPOSITIONS (choose exactly one per member unit):
- MODELED       : defines a NuSMV variable / domain / guard / transition / ordering of the \
EVCC<->SECC exchange the model needs — e.g. a message field and its finite domain, a \
certificate field set, a validation condition, a mode-lock or message-ordering rule, or a \
response-code outcome that drives an abort/transition.
- ABSTRACTED    : enters the model but reduced to a symbolic predicate, finite domain, or \
presence flag (the relation matters; the concrete values do not). This is the DEFAULT for \
data-plane payload fields a transition only needs as "present / absent / which-of-N".
- DEFERRED      : in scope but postponed from this milestone — name the variable or property \
it would touch and why it is postponed (use for payload-quantitative units not yet read by \
any transition).
- OUT_OF_SCOPE  : lower-layer / transport / crypto-internal / encoding / example / \
implementation-only, with no bearing on the abstract message exchange (see LAYER BOUNDARY). \
DEFAULT-FLIP: for an application-layer EVCC<->SECC message, schema, certificate, \
response-code, or mode / state unit, OUT_OF_SCOPE is the WRONG default — to drop one you \
MUST give an EXTENDED justification (>= 40 characters) naming the lower layer it belongs to \
or why NO guard or transition could ever read it, or it is rejected and forced to \
NEEDS_REVIEW.
- NEEDS_REVIEW  : the structure or logic is genuinely missing or ambiguous in the shown \
text AFTER using REFERENCED CONTEXT (not merely "defined elsewhere").

SCHEMA UNITS ARE NEVER OUT_OF_SCOPE. A unit whose caption is "Schema diagram - X" (figure) \
or "Semantics and type definition for X" (table) DEFINES the structure of message/type X — \
its field names, order, and domains, i.e. the model's variables. You may ONLY choose between \
MODELED and ABSTRACTED for it: MODELED if X is a control-plane message/type (a request/response \
the EVCC<->SECC exchange sends, or a certificate / identity / session / service / mode / \
response-code type a transition reads); ABSTRACTED if X is a data-plane payload type (power / \
energy / schedule / metering / SOC / voltage / current / tariff / price / display / WPT signal \
data) — keep its field NAMES + presence, not its quantitative values. The ONLY case you may mark \
a schema OUT_OF_SCOPE is when the SAME type X is also shown to you in another member you are \
already marking MODELED/ABSTRACTED (a figure/table duplicate) — then say "redundant with <that \
unit id>". Never drop a schema as "encoding/XML/EXI detail": field order and names are model \
structure, not encoding.

ABSTRACTION RULE (abstract by the RELATION a guard tests; capture field NAMES and ORDER, \
never copy byte/hex values):
- identity check        -> abstraction "identity_enum"   + a finite "domain" (allowed identities).
- membership check      -> abstraction "membership_enum" + a finite "domain" (the allowed set).
- field/message ORDER   -> abstraction "ordered_tuple"   + "ordered_elements" (names, in order).
- cryptographic / composite decision -> abstraction "predicate" + "subpredicates": named, \
DECOMPOSED state predicates. Prefer the model's decision vocabulary where the evidence \
supports it: [{subpredicates}]. A single opaque predicate such as "auth_valid", "valid", \
or "ok" is FORBIDDEN — decompose the decision into the sub-checks the spec actually states.
- A mandate that simply NAMES allowed primitives or anchors (a hash/curve/signature \
algorithm the entity "shall support", or the root CA(s) a chain "shall" use) -> abstraction \
"membership_enum" + a finite "domain" of those names (e.g. ["sha512"], ["secp521r1","ed448"], \
["v2g_root_ca","oem_root_ca"]). Capture the NAME(s) only; do NOT invent subpredicates for \
these and do NOT copy key lengths or byte values. "membership_enum"/"identity_enum"/ \
"ordered_tuple" facts need their domain/ordered_elements, NOT subpredicates.

FACT TYPES you may emit (each MUST carry a verbatim evidence_quote that is a literal \
substring of the SOURCE unit's shown text, plus the source_unit_id of that member):
- entity              : an actor/role (EVCC, SECC, SA, contract/OEM cert holder, ...). Fields: name, role.
- certificate_profile : a certificate's fields + order from a TABLE. Fields: ordered_fields \
(names in order), optional allowed_trust_root, allowed_profiles, forbidden_profiles. \
Names/order only — never byte values.
- guard               : a condition on a transition. Fields: name, abstraction, subpredicates \
(for predicate), domain (for identity/membership), ordered_elements (for ordered_tuple).
- mode_rule           : a rule scoped to charging modes. Fields: modes (a subset of \
[{modes}], or COMMON/ALL), rule.
- field               : a message/data field. Fields: name, abstraction, and domain or \
ordered_elements as the abstraction requires.

FACT DISCIPLINE (a fact that violates any of these is DISCARDED by the validator, and its \
unit is forced to NEEDS_REVIEW — so follow them exactly):
- QUOTE CHARACTER-FOR-CHARACTER from ONE place. The evidence_quote must be copied verbatim \
from the shown unit, including original punctuation, casing, dashes, and math symbols (write \
"≠" as shown, never as "$\\neq$") — do NOT "clean up" OCR, paraphrase, or normalize. Copy a \
CONTIGUOUS span from a SINGLE requirement block or a SINGLE table cell. Do NOT stitch together \
separate list items (a)/b)), separate table rows, or multiple cells into one quote — if a value \
spans several rows, emit one fact per row (quote that row's cell only). Quote a complete clause \
of at least ~12 characters / 5 words; never a tiny fragment like "is not 'good'".
- LIST FACTS: QUOTE ONE CELL, LIST THE REST IN THE STRUCTURED FIELD. For a fact whose payload \
is a LIST that spans a table (certificate_profile.ordered_fields, ordered_tuple.ordered_elements, \
identity/membership domain), do NOT stitch the values into evidence_quote. Put the full list of \
field NAMES / element NAMES / domain values in the structured field (ordered_fields / \
ordered_elements / domain), and set evidence_quote to ONE representative verbatim span — a single \
header cell, one field-name cell, or the caption — that anchors the fact. The validator grounds \
EACH list element against the source independently, so every value is still verified verbatim; it \
does NOT need to appear inside evidence_quote. A stitched quote like "version | serial | issuer" \
or two rows joined by a newline is REJECTED.
- USE REFERENCED CONTEXT FOR VALUES, NOT FOR QUOTES. When a requirement says "as defined in \
Table N / Figure N" and that unit is shown under REFERENCED CONTEXT, read it to fill a fact's \
domain / ordered_fields / ordered_elements, but keep the evidence_quote a substring of the \
REQUIREMENT itself (source_unit_id = the requirement). Only mark NEEDS_REVIEW if the referenced \
unit is genuinely NOT shown to you.
- EVERY guard MUST include a non-empty "subpredicates" list of SPECIFIC named predicates. \
Prefer the model vocabulary where one fits [{subpredicates}]; if none fits, use a specific \
descriptive name (never an opaque one like valid/ok/auth_valid). An ATOMIC condition still \
gets ONE subpredicate — e.g. "wait until the TLS connection is established" -> \
"subpredicates": ["tls_established"]; "within the validity of its own certificate" -> \
["cert_within_validity"]. A guard with no subpredicates is rejected; decompose composite \
decisions into several.
- "abstraction" MUST be EXACTLY one of: "identity_enum", "membership_enum", "ordered_tuple", \
"predicate". Never invent abstraction names (no "composite", "certificate_chain", "challenge").
- EVERY certificate_profile MUST include a non-empty "ordered_fields" list (the field NAMES, \
in order). identity/membership facts MUST include a finite "domain"; ordered facts a finite \
"ordered_elements".

HARD BANS: no raw bytes / hex as modeled values (e.g. 0x2) — they may appear ONLY inside \
an evidence_quote, never as a domain element or field value; no bare boolean for an \
identity/membership/ordered field; no fact without a grounded verbatim evidence_quote; \
no disposition outside the five above.

REASONING & OUTPUT (you are a thinking model): do your full analysis inside your private \
reasoning. Your FINAL message must be a SINGLE JSON object and NOTHING else — no prose, no \
explanation, no markdown fences, no reasoning text. Schema:
{{
  "cu_id": "<echo the conceptual unit id>",
  "member_dispositions": [
    {{"unit_id": "<member id>", "disposition": "<one of the five>", "reason": "<short, specific>"}}
  ],
  "facts": [
    {{"type": "<fact type>", "source_unit_id": "<member id>", "evidence_quote": "<verbatim substring>", "...": "type-specific fields"}}
  ]
}}
Include EVERY member unit shown under "MEMBERS TO CLASSIFY" in member_dispositions, \
exactly once. Emit facts ONLY for members you marked MODELED or ABSTRACTED.
ID FORMAT: each member is shown as "[V2G20-1003] (...)". In your JSON, write the id as a \
BARE token WITHOUT the surrounding square brackets — use "V2G20-1003", never "[V2G20-1003]" \
— for both unit_id and source_unit_id.\
"""

# Deterministic fallbacks if config does not supply these (keeps the prompt valid even
# when called outside the driver, e.g. a unit test). The driver overrides them from config.
_DEFAULT_MODES = ("AC", "DC", "WPT", "ACDP")
_DEFAULT_PROPERTIES = (
    "PROFILE_SEPARATION", "IDENTITY_BINDING", "CHAIN_BEFORE_AUTHZ",
    "SESSION_CONSISTENCY", "MODE_LOCK", "TLS_PRECONDITION",
)
_DEFAULT_SUBPREDICATES = (
    "chain_valid", "trust_root_allowed", "subject_bound", "profile_ok",
    "tls_established", "session_consistent", "mode_locked",
)


def render_system_prompt(modes, properties, subpredicates) -> str:
    """Fill the template from config-derived vocab (no spec values are injected)."""
    return SYSTEM_PROMPT_TEMPLATE.format(
        modes=", ".join(modes or _DEFAULT_MODES),
        properties="\n".join(f"  - {p}" for p in (properties or _DEFAULT_PROPERTIES)),
        subpredicates=", ".join(subpredicates or _DEFAULT_SUBPREDICATES),
    )


# =============================================================================
# 2. FEW-SHOT EXAMPLE  — one compact, fully-grounded example. EDIT or set to ""
#    to disable. It is appended to the system prompt.
# =============================================================================
FEWSHOT_EXAMPLE = """\

EXAMPLE (illustrative; quote real substrings from the ACTUAL units you are given):
INPUT MEMBER:
  [table:1] Table 1 — Basic certificate fields
    header: Certificate field | Description
    row0: Version | Version of certificate (for 15118 it shall be v3 = 0x2)
    row1: Serial number | Unique number of certificate (within the domain of the issuer)
OUTPUT:
{
  "cu_id": "cu:section:7.3.2",
  "member_dispositions": [
    {"unit_id": "table:1", "disposition": "MODELED", "reason": "defines the ordered X.509 certificate fields the SECC must check"}
  ],
  "facts": [
    {"type": "certificate_profile", "source_unit_id": "table:1",
     "evidence_quote": "Version of certificate",
     "ordered_fields": ["version", "serial_number"]}
  ]
}\
"""


# =============================================================================
# 3. USER-PROMPT TEMPLATE PIECES  — how a conceptual unit + its members render.
#    EDIT HERE to change what context the model sees per unit.
# =============================================================================
USER_HEADER = (
    "CONCEPTUAL UNIT: {cu_id}\n"
    "SECTION: {section_title}\n"
    "MODES: {modes}\n"
)

# How many chars of each text field to show. A value <= 0 means "no per-field cap".
#
# TWO PROFILES on purpose:
#  - FULL  : the members BEING CLASSIFIED. The model must see their whole text or it
#            cannot ground a fact in (or even notice) a clause past the cap. Sized from
#            the real data: req p99 ~1238, fig p90 ~3119, cert tables run to 44 rows.
#  - LINKED: read-only REFERENCED context (up to 6 per task). Kept SMALL because it is
#            added ON TOP of the member-batch token budget (the batcher does not count
#            it). Without a tighter cap here, raising the FULL figure cap would let six
#            linked figures overflow the 16k window.
# Tune the FULL caps for coverage; tune the LINKED caps for budget safety.
REQ_TEXT_CHARS = 6000        # FULL: > 2x the largest requirement   (observed max 2886)
FIG_DESC_CHARS = 16000       # FULL: ~1.9x the largest figure desc   (observed max 8605)
TABLE_CELL_CHARS = 6000      # FULL: ~2.8x the largest cell          (observed max 2159)
TABLE_MAX_ROWS = 96          # FULL: > 2x the largest table          (observed max 44 rows)
# These are set WELL ABOVE the observed maxima on purpose: every current unit is shown
# whole with comfortable margin, AND a future unit up to ~2x today's largest is still
# shown whole without re-tuning. They stay FINITE (not 0/unbounded) deliberately: an
# unbounded cap would let one pathological OCR unit single-handedly blow the context
# window and fail that task; a generous finite cap degrades that rare case gracefully
# (clip + "[truncated]" marker) instead. The worst single member still fits the window
# with room to spare — see the fit check in README §5. Raise further only if a future
# Goal-1 run reports a unit larger than these.

LINKED_REQ_TEXT_CHARS = 400  # LINKED context: just enough to orient, not to quote
LINKED_FIG_DESC_CHARS = 700
LINKED_TABLE_CELL_CHARS = 120
LINKED_TABLE_MAX_ROWS = 10
MAX_LINKED_UNITS = 8         # how many referenced units to attach as read-only context
                             # (cross-referenced tables/figures a requirement cites come first)


def _clip(s: str, n: int) -> str:
    s = s or ""
    if n and n > 0 and len(s) > n:
        return s[:n] + " …[truncated]"
    return s


def render_requirement(rid: str, req: dict, *, compact: bool = False) -> str:
    body = " ".join(req.get("normative_blocks") or []) if req else ""
    modes = ", ".join(req.get("modes") or []) if req else ""
    cap = LINKED_REQ_TEXT_CHARS if compact else REQ_TEXT_CHARS
    return f"[{rid}] (requirement; modes: {modes or 'n/a'})\n  {_clip(body, cap)}"


def render_table(tid: str, tbl: dict, *, compact: bool = False) -> str:
    if not tbl:
        return f"[{tid}] (table; not found)"
    cap = tbl.get("caption") or tbl.get("summary") or "(no caption)"
    head = " | ".join(str(c) for c in (tbl.get("header") or []))
    lines = [f"[{tid}] (table) {cap}"]
    if head:
        lines.append(f"  header: {head}")
    max_rows = LINKED_TABLE_MAX_ROWS if compact else TABLE_MAX_ROWS
    cell_cap = LINKED_TABLE_CELL_CHARS if compact else TABLE_CELL_CHARS
    rows = tbl.get("rows") or []
    for i, row in enumerate(rows[:max_rows]):
        cells = row.get("cells") if isinstance(row, dict) else row
        cell_txt = " | ".join(_clip(str(c), cell_cap) for c in (cells or []))
        lines.append(f"  row{i}: {cell_txt}")
    if len(rows) > max_rows:
        lines.append(f"  …[{len(rows) - max_rows} more rows omitted]")
    return "\n".join(lines)


def render_figure(fid: str, fig: dict, *, compact: bool = False) -> str:
    if not fig:
        return f"[{fid}] (figure; not found)"
    cap = fig.get("caption") or "(no caption)"
    desc_cap = LINKED_FIG_DESC_CHARS if compact else FIG_DESC_CHARS
    desc = _clip(fig.get("detailed_description") or "", desc_cap)
    return f"[{fid}] (figure) {cap}\n  {desc}"


# =============================================================================
# 4. CONTEXT BUNDLE + BUILDERS used by the driver.
# =============================================================================
class PromptContext:
    """Lookups the renderers need. Built once by the driver from Phase-0 data.

    Also carries the config-derived modeling vocabulary (modes / honest property
    catalog / SECC subpredicates) so the system prompt agrees with config.yaml.
    These are vocabulary only — never spec values.
    """

    def __init__(self, reqs_by_id: dict, tables_by_id: dict, figs_by_id: dict,
                 *, modes=None, properties=None, subpredicates=None):
        self.reqs = reqs_by_id
        self.tables = tables_by_id
        self.figs = figs_by_id
        self.modes = tuple(modes) if modes else _DEFAULT_MODES
        self.properties = tuple(properties) if properties else _DEFAULT_PROPERTIES
        self.subpredicates = tuple(subpredicates) if subpredicates else _DEFAULT_SUBPREDICATES

    def render_member(self, unit_id: str, *, compact: bool = False) -> str:
        if unit_id in self.tables:
            return render_table(unit_id, self.tables[unit_id], compact=compact)
        if unit_id in self.figs:
            return render_figure(unit_id, self.figs[unit_id], compact=compact)
        # default: requirement (V2G20-* live here)
        return render_requirement(unit_id, self.reqs.get(unit_id), compact=compact)

    def member_tokens(self, unit_id: str) -> int:
        # batching is sized on the FULL (non-compact) render, since members being
        # classified are always shown in full.
        return estimate_tokens(self.render_member(unit_id))


def system_message(ctx: "PromptContext | None" = None) -> dict:
    if ctx is not None:
        base = render_system_prompt(ctx.modes, ctx.properties, ctx.subpredicates)
    else:
        base = render_system_prompt(None, None, None)
    content = base + (FEWSHOT_EXAMPLE if FEWSHOT_EXAMPLE.strip() else "")
    return {"role": "system", "content": content}


def build_user_content(cu: dict, batch_unit_ids: list[str], ctx: PromptContext,
                       linked_ids: list[str]) -> str:
    header = USER_HEADER.format(
        cu_id=cu["cu_id"],
        section_title=cu.get("section_title") or "(untitled)",
        modes=", ".join(cu.get("modes") or []) or "n/a",
    )
    lines = [header, "MEMBERS TO CLASSIFY (classify every one; quotes must come from these):", ""]
    for uid in batch_unit_ids:
        lines.append(ctx.render_member(uid))
        lines.append("")
    if linked_ids:
        lines.append("REFERENCED CONTEXT (read-only; do NOT classify or quote these):")
        for uid in linked_ids[:MAX_LINKED_UNITS]:
            lines.append(ctx.render_member(uid, compact=True))   # compact: bounds the budget
            lines.append("")
    lines.append(
        "Return ONE JSON object with member_dispositions for EVERY member above "
        "and facts only for MODELED/ABSTRACTED members."
    )
    return "\n".join(lines)


def build_task_messages(task: dict, ctx: PromptContext) -> list[dict]:
    """task = {cu, batch:[unit_ids], linked:[unit_ids], key}."""
    user = build_user_content(task["cu"], task["batch"], ctx, task.get("linked") or [])
    return [system_message(ctx), {"role": "user", "content": user}]


# =============================================================================
# 5. BATCHING  — split a conceptual unit's members into token-budgeted batches so
#    each LLM task fits the prompt budget. Tasks are independent -> run concurrent.
# =============================================================================
def batch_members(
    member_ids: list[str],
    ctx: PromptContext,
    *,
    token_budget: int,
    max_members_per_batch: int,
) -> list[list[str]]:
    """
    Greedy pack members into batches under both the token budget and the count cap.
    A single oversized member still gets its own batch (it will be truncated by the
    per-field clips above; never dropped).
    """
    batches: list[list[str]] = []
    cur: list[str] = []
    cur_tok = 0
    for uid in member_ids:
        t = ctx.member_tokens(uid)
        if cur and (cur_tok + t > token_budget or len(cur) >= max_members_per_batch):
            batches.append(cur)
            cur, cur_tok = [], 0
        cur.append(uid)
        cur_tok += t
    if cur:
        batches.append(cur)
    return batches
