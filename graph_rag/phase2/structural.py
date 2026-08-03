"""Phase 2 — the deterministic Pass-1 build.

Input contract against phase1_output, the FSM contract, the protocol model, applicability
resolution, the entity/edge/stage builder and the output lineage. No LLM module is
importable from here and no model value can reach these records: everything published by
this layer is derived from Phase 1 artifacts and the FSM files.

"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional
import re
from typing import Any, Iterator, Optional
from typing import Any, Iterable, Optional
import os
import shutil
from dataclasses import dataclass
from collections import defaultdict

from .contracts import logical_path
from .contracts import ACCEPTED_PHASE1_EDGE_SCHEMA_VERSIONS, ACCEPTED_PHASE1_SCHEMA_VERSIONS, PHASE1_EDGE_KEYS, PHASE2_INPUT_CONTRACT_VERSION, REJECTED_PHASE1_EDGE_KEY_ALIASES
from .contracts import SourceVocabulary
from . import contracts as C
from . import contracts as R
from .contracts import PHASE2_INPUT_CONTRACT_VERSION, PHASE2_OUTPUT_SCHEMA_VERSION


# ============================================================================
#  phase_2.p2core.input_contract
# ============================================================================
# B0.1 — Versioned Phase 1 -> Phase 2 input contract.
#
# Validates that a Phase 1 output directory is a coherent, compatible, single-run artifact
# set before Phase 2 consumes it. Fails LOUDLY and specifically on: unknown schema version,
# missing required artifact, mixed artifacts (a file from a different Phase 1 run), malformed
# JSON, or an edge-schema key mismatch.
#
# No silent partial/stale consumption. This module does no interpretation and calls no LLM.
# ----------------------------------------------------------------------------

# Artifacts Phase 2 requires from Phase 1 (relative names under phase1_root).
REQUIRED_ARTIFACTS = (
    "manifest.json", "sections.jsonl", "source_units.jsonl", "tables.jsonl",
    "figures.jsonl", "definitions.jsonl", "edges.jsonl",
    "normative_units.jsonl", "requirements_index.jsonl",
)
# Artifacts that carry per-row lineage (source_digest and, from phase1-v3, build_id)
# we cross-check for mixing. Row-level lineage is genuinely used here, which is why
# Phase 1 keeps it on exactly these files instead of on every row of every artifact.
DIGEST_BEARING = ("sections.jsonl", "normative_units.jsonl", "pages.jsonl")

EXPECTED_EDGE_KEYS = PHASE1_EDGE_KEYS

# Minimum required fields per artifact row (presence check, not full schema).
REQUIRED_FIELDS = {
    "sections.jsonl": ("section_id",),
    "source_units.jsonl": ("source_unit_id",),
    "tables.jsonl": ("table_id",),
    "figures.jsonl": ("figure_id",),
    "definitions.jsonl": ("node_type",),
    "normative_units.jsonl": ("requirement_id", "node_id", "segments"),
    # phase1-v4 freezes the requirement section-association contract, so Phase 2
    # requires the fields it must read instead of re-deriving ownership.
    "requirements_index.jsonl": ("requirement_id", "role_status", "section_id",
                                 "section_source", "ownership_status"),
    "edges.jsonl": PHASE1_EDGE_KEYS,
}
# Artifacts that must contain at least one row.
MUST_BE_NONEMPTY = ("sections.jsonl", "normative_units.jsonl",
                    "requirements_index.jsonl", "edges.jsonl")

# The section_source values phase1-v4 may emit. Phase 2 does not interpret them, but
# an unknown value means the producer changed its ownership semantics without a version
# bump, which must fail at the boundary rather than downstream.
#
# `phase1_text_unit` is GONE, not renamed. It was precedence 3 -- "the section of the
# retrieval unit containing the authoritative definition block" -- and it reported 0 in
# every build because it was unreachable: the map it consulted was `{block_id:
# block.section_id}` and the candidate it backed up carries the same value, so precedence
# 1 had always already fired. Package D deleted the branch.
ACCEPTED_SECTION_SOURCES = frozenset({
    "phase1_normative_unit", "phase1_table_row",
    "phase1_documented_fallback", "unresolved",
})


class Phase1ContractError(ValueError):
    """Raised when the Phase 1 artifact set is missing, stale, mixed, or malformed."""


def normalize_phase1_edge(row: dict[str, Any], *, where: str = "edges.jsonl"
                          ) -> tuple[str, str, str]:
    """The ONE Phase 1 edge adapter. Returns ``(source, relation, target)``.

    This is a deliberate, documented boundary adapter, not a tolerance layer: it
    accepts exactly the canonical keys and raises on anything else. The historical
    failure mode this replaces was a silent fallback that read `src`/`rel`/`dst`,
    found nothing, and built an EMPTY adjacency map -- a Phase 2 graph with no
    traversal at all, which no downstream check could distinguish from a sparse one.
    """
    missing = [k for k in PHASE1_EDGE_KEYS if not row.get(k)]
    if missing:
        legacy = [k for k in REJECTED_PHASE1_EDGE_KEY_ALIASES if k in row]
        hint = (f" Found legacy key(s) {legacy}; phase1-v4 emits "
                f"{list(PHASE1_EDGE_KEYS)} and this boundary does not translate them."
                if legacy else "")
        raise Phase1ContractError(
            f"{where}: edge row missing required field(s) {missing}; "
            f"got keys {sorted(row)[:10]}.{hint}")
    return str(row["source"]), str(row["relation"]), str(row["target"])


@dataclass
class Phase1InputReport:
    phase1_root: str
    ok: bool
    schema_version: Optional[str]
    source_digest: Optional[str]
    artifact_digests: dict[str, str] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)   # non-fatal contract gaps (reported, not raised)

    def to_dict(self) -> dict[str, Any]:
        return {
            "input_contract_version": PHASE2_INPUT_CONTRACT_VERSION,
            "phase1_root": self.phase1_root,
            "ok": self.ok,
            "phase1_schema_version": self.schema_version,
            "source_digest": self.source_digest,
            "artifact_digests": self.artifact_digests,
            "problems": self.problems,
            "gaps": self.gaps,
        }


def _sha256_file_streamed(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return "sha256:" + h.hexdigest()


def _iter_jsonl(path: Path):
    with path.open(encoding="utf-8") as fh:
        for i, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError as exc:
                raise Phase1ContractError(f"{path.name}:{i} malformed JSON line: {exc}") from exc


def validate_phase1_input(phase1_root: str | Path, *, strict: bool = True) -> Phase1InputReport:
    """Validate a Phase 1 output dir. With strict=True, raise on the first fatal problem;
    otherwise accumulate problems into the report (ok=False)."""
    root = Path(phase1_root)
    problems: list[str] = []
    gaps: list[str] = []

    def fail(msg: str) -> None:
        problems.append(msg)
        if strict:
            raise Phase1ContractError(msg)

    if not root.is_dir():
        raise Phase1ContractError(f"phase1_root does not exist: {root}")

    # 1. required artifacts present
    for name in REQUIRED_ARTIFACTS:
        if not (root / name).is_file():
            fail(f"missing required Phase 1 artifact: {name}")

    manifest_path = root / "manifest.json"
    schema_version = source_digest = None
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise Phase1ContractError(f"manifest.json malformed: {exc}") from exc
        schema_version = manifest.get("schema_version")
        lineage = manifest.get("lineage") or {}
        source_digest = manifest.get("source_digest") or lineage.get("source_digest")
        build_id = lineage.get("build_id") or manifest.get("build_id")
        # 2. schema version compatibility -- checked FIRST and hard, so an
        #    unsupported version fails before Phase 2 reads a single record.
        if schema_version not in ACCEPTED_PHASE1_SCHEMA_VERSIONS:
            fail(f"incompatible Phase 1 schema_version={schema_version!r}; "
                 f"accepted={ACCEPTED_PHASE1_SCHEMA_VERSIONS}")
        if not source_digest:
            fail("manifest.json has no source_digest (cannot establish lineage)")
        # 2b. phase1-v3 lineage is MANDATORY, not a reported gap
        if not build_id:
            fail("manifest.json has no lineage.build_id; a phase1-v4 build always "
                 "declares a deterministic build identity")
        # 3. edge-schema declaration: one canonical versioned schema
        edge_schema = manifest.get("edge_schema") or {}
        edge_keys = tuple(edge_schema.get("keys") or ())
        if edge_keys != EXPECTED_EDGE_KEYS:
            fail(f"manifest edge_schema.keys={edge_keys} != expected {EXPECTED_EDGE_KEYS}")
        edge_schema_version = edge_schema.get("version")
        if edge_schema_version not in ACCEPTED_PHASE1_EDGE_SCHEMA_VERSIONS:
            fail(f"unsupported Phase 1 edge schema version {edge_schema_version!r}; "
                 f"accepted={ACCEPTED_PHASE1_EDGE_SCHEMA_VERSIONS}")
        # 3b. every artifact the manifest declares must still hash to what it says.
        #     Phase 2 recomputes the digests; it never trusts the declaration.
        declared_artifacts: dict[str, Any] = manifest.get("artifacts") or {}
        if not declared_artifacts:
            fail("manifest.json declares no per-artifact digests; a phase1-v4 build "
                 "always publishes the artifact digest table")
        for name, entry in sorted(declared_artifacts.items()):
            p = root / name
            if not p.is_file():
                fail(f"manifest declares artifact {name} but it is absent "
                     f"(partially regenerated output directory?)")
                continue
            actual = _sha256_file_streamed(p)
            if actual != entry.get("sha256"):
                fail(f"artifact digest mismatch for {name}: on disk {actual}, manifest "
                     f"declares {entry.get('sha256')} (tampered or stale artifact)")
            if entry.get("build_id") and entry["build_id"] != build_id:
                fail(f"mixed build: artifact {name} declares build_id "
                     f"{entry['build_id']} != manifest {build_id}")

    # 4. FULL validation of every required jsonl: every line parses, required fields
    #    present, non-empty where required, and (digest-bearing) every embedded digest
    #    matches. One pass per file.
    artifact_digests: dict[str, str] = {}
    row_counts: dict[str, int] = {}
    defined_in_index = 0
    for name in REQUIRED_ARTIFACTS:
        p = root / name
        if not p.is_file():
            continue
        artifact_digests[name] = _sha256_file_streamed(p)
        if not name.endswith(".jsonl"):
            continue
        n = 0
        with p.open(encoding="utf-8") as fh:
            for i, line in enumerate(fh, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)          # FULL scan, not just the first line
                except json.JSONDecodeError as exc:
                    fail(f"{name}:{i} malformed JSON: {exc}")
                    continue
                n += 1
                # required-field presence
                for fld in REQUIRED_FIELDS.get(name, ()):
                    if fld not in row:
                        fail(f"{name}:{i} missing required field '{fld}'")
                # lineage consistency on every row of lineage-bearing files
                if name in DIGEST_BEARING:
                    sd = row.get("source_digest")
                    if source_digest and sd and sd != source_digest:
                        fail(f"mixed artifacts: {name}:{i} source_digest={sd} != manifest "
                             f"{source_digest} (a file from a different Phase 1 run)")
                    bid = row.get("build_id")
                    if build_id and bid and bid != build_id:
                        fail(f"mixed artifacts: {name}:{i} build_id={bid} != manifest "
                             f"{build_id} (a file from a different Phase 1 run)")
                # edges: exactly one canonical schema, no legacy aliases
                if name == "edges.jsonl":
                    try:
                        normalize_phase1_edge(row, where=f"{name}:{i}")
                    except Phase1ContractError as exc:
                        fail(str(exc))
                if name == "requirements_index.jsonl":
                    if row.get("role_status") == "defined":
                        defined_in_index += 1
                    ss = row.get("section_source")
                    if ss is not None and ss not in ACCEPTED_SECTION_SOURCES:
                        fail(f"{name}:{i} unknown section_source {ss!r}; accepted="
                             f"{sorted(ACCEPTED_SECTION_SOURCES)}")
        row_counts[name] = n

    # 5. required-non-empty
    for name in MUST_BE_NONEMPTY:
        if name in row_counts and row_counts[name] == 0:
            fail(f"{name} is empty (Phase 1 must emit at least one row)")

    # 6. cross-artifact consistency: one normative unit per defined requirement
    nu_n = row_counts.get("normative_units.jsonl")
    if nu_n is not None and defined_in_index and nu_n != defined_in_index:
        fail(f"cross-artifact mismatch: normative_units rows={nu_n} != "
             f"requirements_index defined={defined_in_index}")

    # 7. non-fatal contract gaps (reported, never silently recomputed by Phase 2).
    #    The historical build_id / artifact-digest gaps are now HARD failures above;
    #    what remains is the declared-but-unresolved residual Phase 1 publishes.
    if manifest_path.is_file():
        vr = root / "validation_report.json"
        if not vr.is_file():
            gaps.append("Phase 1 validation_report.json absent; declared residuals "
                        "(unresolved NOTE boundaries, absent clause targets, unlinked "
                        "abbreviations) cannot be carried into Phase 2 provenance.")

    return Phase1InputReport(
        phase1_root=logical_path(root), ok=(not problems), schema_version=schema_version,
        source_digest=source_digest, artifact_digests=artifact_digests,
        problems=problems, gaps=gaps,
    )


# ============================================================================
#  phase_2.p2core.p1_source
# ============================================================================
# Phase 2 Pass 1 — the Phase 1 reader.
#
# A thin, typed, read-only view of `phase1_output/`. It copies and indexes; it does not
# interpret. Every rule that could be mistaken for interpretation is stated below.
#
# Contract points this module honours (from `phase_1/SCHEMA.md` and the project CLAUDE.md):
#
# * **Requirement roles are disjoint.** ``requirement_refs`` cites; ``defines_requirements`` /
#   ``requirement_defs`` owns. This module reads ownership from ``role_status == "defined"``
#   in ``requirements_index.jsonl`` and citations from ``requirement_refs``. It never reads
#   ``requirement_ids_mentioned`` for ownership.
# * **Section association comes from Phase 1, not from re-parsing the markdown.** Phase 1
#   Pass 3 froze ``section_id`` / ``section_source`` / ``ownership_status`` on every
#   requirement. Phase 2 reads those fields; it does not re-derive them.
# * **``is_semantic_evidence = false`` blocks are publication furniture.** They are read (the
#   containment layer is lossless) but are excluded from every citable text view, every
#   retrieval unit and every mention scan.
# * **Edges are read through ``normalize_phase1_edge``.** There is one edge schema.
# ----------------------------------------------------------------------------

# Blocks with these discourse roles carry no requirement-body semantics. Only
# `normative` blocks belong to a requirement body (Phase 1 Pass 2 invariant).
NON_EVIDENCE_DISCOURSE_ROLES = frozenset({"boilerplate"})


def iter_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                yield json.loads(line)


@dataclass
class Phase1Source:
    """An indexed, read-only view of one Phase 1 build."""
    root: Path
    manifest: dict[str, Any]

    sections: dict[str, dict] = field(default_factory=dict)
    tables: dict[str, dict] = field(default_factory=dict)
    figures: dict[str, dict] = field(default_factory=dict)
    definitions: dict[str, dict] = field(default_factory=dict)
    abbreviations: dict[str, dict] = field(default_factory=dict)
    requirements: dict[str, dict] = field(default_factory=dict)
    normative_units: dict[str, dict] = field(default_factory=dict)
    source_units: dict[str, dict] = field(default_factory=dict)
    blocks: dict[str, dict] = field(default_factory=dict)
    edges: list[tuple[str, str, str]] = field(default_factory=list)

    # --- lineage ------------------------------------------------------------
    @property
    def schema_version(self) -> str:
        return str(self.manifest.get("schema_version"))

    @property
    def source_digest(self) -> str:
        lin = self.manifest.get("lineage") or {}
        return str(self.manifest.get("source_digest") or lin.get("source_digest"))

    @property
    def build_id(self) -> str:
        lin = self.manifest.get("lineage") or {}
        return str(lin.get("build_id") or self.manifest.get("build_id"))

    @property
    def artifact_set_digest(self) -> str:
        return str(self.manifest.get("artifact_set_digest") or "")

    def lineage(self) -> dict[str, Any]:
        return {"phase1_schema_version": self.schema_version,
                "phase1_source_digest": self.source_digest,
                "phase1_build_id": self.build_id,
                "phase1_artifact_set_digest": self.artifact_set_digest}

    # --- derived indexes ----------------------------------------------------
    @property
    def defined_requirement_ids(self) -> set[str]:
        return {rid for rid, r in self.requirements.items()
                if r.get("role_status") == "defined"}

    @property
    def all_requirement_ids(self) -> set[str]:
        return set(self.requirements)

    def section_of(self, section_id: Optional[str]) -> dict[str, Any]:
        return self.sections.get(section_id or "", {})

    def clause_path(self, section_id: Optional[str]) -> Optional[str]:
        return self.section_of(section_id).get("clause_path")

    def section_title(self, section_id: Optional[str]) -> Optional[str]:
        return self.section_of(section_id).get("title")

    def ancestor_section_ids(self, section_id: Optional[str]) -> list[str]:
        sec = self.section_of(section_id)
        return [f"section:{c}" for c in (sec.get("ancestor_clause_ids") or [])]

    def requirement_body(self, requirement_id: str) -> str:
        """The complete verbatim normative body, or '' when Phase 1 has none.

        Read from ``normative_units.jsonl``, which is Phase 1's authoritative assembled
        body. Never re-assembled from blocks here.
        """
        nu = self.normative_units.get(requirement_id)
        return str((nu or {}).get("normative_text") or "")

    #: The leading requirement marker Phase 1 keeps verbatim in `normative_text`.
    #: Package E §5.6 removes it from the MODEL-FACING body only, and only when it is
    #: leading: an id cited mid-body is a citation and stays.
    _LEADING_MARKER = re.compile(r"^\s*\[(V2G20-\d+)\]\s*")

    def requirement_body_for_prompt(self, requirement_id: str) -> tuple[str, str]:
        """``(body_without_the_leading_marker, marker_removed)`` — §5.6.

        The canonical Phase 1 record is NOT modified: `normative_text` keeps the marker,
        because it is what the source wrote and a citation must be able to reproduce it.
        What changes is only what the model is shown, and only the LEADING marker, so the
        remaining body is byte-identical to Phase 1's.

        Why remove it at all: the marker is the unit's own id, and leaving it at the head
        of the evidence let a model satisfy a quote-grounded field by quoting the id --
        `"[V2G20-726]"` is verbatim-present in the body, so `verify_quote` accepted it,
        and a claim "grounded" in its own identifier is grounded in nothing. The id is
        passed separately as METADATA, where a claim can never ground.
        """
        body = self.requirement_body(requirement_id)
        m = self._LEADING_MARKER.match(body)
        if not m:
            return body, ""
        return body[m.end():], m.group(0)

    def block_is_evidence(self, block_id: str) -> bool:
        b = self.blocks.get(block_id) or {}
        if b.get("is_semantic_evidence") is False:
            return False
        return b.get("discourse_role") not in NON_EVIDENCE_DISCOURSE_ROLES


def load_phase1(root: str | Path, *, with_blocks: bool = True) -> Phase1Source:
    """Load and index a Phase 1 output directory.

    Assumes ``validate_phase1_input`` has already passed; this function does no
    contract checking of its own beyond what indexing requires.
    """
    p = Path(root)
    src = Phase1Source(root=p,
                       manifest=json.loads((p / "manifest.json").read_text(encoding="utf-8")))

    for row in iter_jsonl(p / "sections.jsonl"):
        src.sections[row["section_id"]] = row
    for row in iter_jsonl(p / "tables.jsonl"):
        src.tables[row["table_id"]] = row
    for row in iter_jsonl(p / "figures.jsonl"):
        src.figures[row["figure_id"]] = row
    for row in iter_jsonl(p / "definitions.jsonl"):
        # definitions.jsonl carries BOTH definition and abbreviation records, typed by
        # node_type. Keeping them apart here is what stops an abbreviation being read as
        # a definiens.
        if row.get("node_type") == "abbreviation":
            src.abbreviations[row.get("node_id") or row.get("term")] = row
        else:
            src.definitions[row.get("node_id") or row.get("clause_id")] = row
    for row in iter_jsonl(p / "requirements_index.jsonl"):
        src.requirements[row["requirement_id"]] = row
    for row in iter_jsonl(p / "normative_units.jsonl"):
        src.normative_units[row["requirement_id"]] = row
    for row in iter_jsonl(p / "source_units.jsonl"):
        src.source_units[row["source_unit_id"]] = row
    if with_blocks and (p / "blocks.jsonl").is_file():
        for row in iter_jsonl(p / "blocks.jsonl"):
            bid = row.get("block_id")
            if bid:
                # Keep only the fields Pass 1 uses; blocks.jsonl is 14 MB and the raw
                # HTML payloads are never read here.
                src.blocks[bid] = {
                    "block_id": bid,
                    "discourse_role": row.get("discourse_role"),
                    "is_semantic_evidence": row.get("is_semantic_evidence"),
                    "section_id": row.get("section_id"),
                    "text": row.get("text") or row.get("clean_text") or "",
                    "block_type": row.get("block_type") or row.get("kind"),
                    "line_no": row.get("source_line_no") or row.get("line_no"),
                }
    for i, row in enumerate(iter_jsonl(p / "edges.jsonl"), 1):
        src.edges.append(normalize_phase1_edge(row, where=f"edges.jsonl:{i}"))
    return src


# ============================================================================
#  phase_2.p2core.fsm_contract
# ============================================================================
# Phase 2 Pass 1 — the FSM input contract.
#
# `message_sequence_diagram/` is Phase 2's SECOND authoritative input, co-equal with
# `phase1_output/`. Phase 1 owns specification text; the FSM JSONs own **process
# topology** — states, transitions, entry/exit structure and the actor-labelled
# requirement references. Neither input is modified here.
#
# Design rules enforced by this module:
#
# * **The FSM directory is MANDATORY.** A missing directory, a missing mode file, a
#   malformed file or a self-inconsistent ``counts`` block raises. The historical
#   failure this replaces was `load_fsms` silently returning zero states when the
#   directory was absent, which no downstream check could distinguish from a spec
#   with no state machine.
# * **`optional_parallel_feature` records are not transitions.** AC id ``"33"`` and
#   DC id ``"41"`` carry no ``from``/``to``. They are parsed into their own
#   ``ParallelFeature`` record type attached by ``may_start_after`` label. They are
#   never turned into a transition between the literal state ``"None"``.
# * **`evcc_refs` / `secc_refs` are requirement-governance lists, NOT sender and
#   receiver.** They license exactly one attribution: ``GOVERNS(requirement ->
#   transition)`` with an ``actor`` property. Nothing in this module derives
#   ``SENT_BY``/``RECEIVED_BY``.
# * **Transition ``id`` is an enumeration, not a temporal order.** This module
#   exposes topology (``from``/``to``); ordering is derived from the state graph in
#   ``stages.py``. Nothing here sorts by id to mean "sequence".
# * **Unresolved references are retained verbatim.** ``V20G0-2645`` is an OCR typo in
#   the source. It is kept exactly as written with a ``likely_intended`` hint, and is
#   never silently corrected.
# * **``counts.note`` is authoritative self-declared uncertainty.** DC/WPT/ACDP declare
#   "best-effort transcription"; the note is carried into provenance verbatim so a
#   downstream consumer can see the input's own caveat.
# ----------------------------------------------------------------------------

FSM_INPUT_CONTRACT_VERSION = "p2-fsm-1"

# The FSM input contract is a list of FILENAMES, and the mode token is DERIVED from each
# filename's stem. Package C: the previous form was `{"AC": "ac_sequence.json", ...}`,
# which typed the ISO mode vocabulary into a Python module — the thing §3.2 forbids —
# while adding nothing, because the mapping is exactly the file-naming convention.
#
# A filename is a path, not ISO semantics. Keeping the list (rather than globbing) keeps
# the property the dict was there for: a MISSING file fails the build instead of quietly
# producing a three-mode graph. A fifth file in the directory is reported, not consumed.
REQUIRED_FSM_FILENAMES: tuple[str, ...] = (
    "ac_sequence.json",
    "acdp_sequence.json",
    "dc_sequence.json",
    "wpt_sequence.json",
)
_FSM_FILENAME_RE = re.compile(r"^(?P<stem>[a-z0-9]+)_sequence\.json$")


def mode_of_fsm_filename(filename: str) -> str:
    """`ac_sequence.json` -> `AC`. Filename grammar, not a lookup table."""
    m = _FSM_FILENAME_RE.match(str(filename))
    if not m:
        raise FsmContractError(
            f"{filename!r} does not follow the `<mode>_sequence.json` naming the FSM "
            f"input contract requires")
    return m.group("stem").upper()


REQUIRED_FSM_FILES: dict[str, str] = {
    mode_of_fsm_filename(n): n for n in REQUIRED_FSM_FILENAMES}
FSM_MODES = tuple(sorted(REQUIRED_FSM_FILES))

REQUIRED_TOP_KEYS = ("fsm_id", "title", "legend", "entry_point", "exit_point",
                     "states", "transitions", "counts")

# A `<prefix>_refs` list field. The prefix names the actor; the legend supplies the
# actor's spelling. Package C removed the literal EVCC/SECC pair that used to live here.
_REFS_FIELD_RE = re.compile(r"^(?P<prefix>[A-Za-z][A-Za-z0-9]*)_refs$")

# The only two transition shapes the source uses.
SEQUENTIAL_KEYS = ("id", "from", "to", "evcc_refs", "secc_refs")
PARALLEL_TYPE = "optional_parallel_feature"

# Requirement ids in this corpus are `V2G20-<digits>`. The pattern is used ONLY to
# decide whether an unresolved reference is malformed or merely absent; it never
# rewrites a token.
REQUIREMENT_ID_RE = re.compile(r"^V2G20-\d+$")
_REQ_CHARS_RE = re.compile(r"^([A-Z0-9]+)-(\d+)$")


class FsmContractError(ValueError):
    """Raised when the FSM input is absent, incomplete, malformed or self-inconsistent."""


# ---------------------------------------------------------------------------
# Record types
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class FsmState:
    mode: str
    state_local_id: str          # "ST7" — local to the file, NOT globally unique
    label: str

    @property
    def state_id(self) -> str:
        return f"state:{self.mode}:{self.label}"


@dataclass(frozen=True)
class FsmTransition:
    mode: str
    local_id: str                # verbatim `id` from the file, as a string
    from_local_id: str
    to_local_id: str
    evcc_refs: tuple[str, ...]
    secc_refs: tuple[str, ...]
    note: Optional[str] = None

    @property
    def transition_id(self) -> str:
        return f"transition:{self.mode}:{self.local_id}"

    @property
    def is_self_loop(self) -> bool:
        return self.from_local_id == self.to_local_id


@dataclass(frozen=True)
class ParallelFeature:
    """An `optional_parallel_feature` record. NOT a transition and never one."""
    mode: str
    local_id: str
    label: str
    may_start_after: str          # a state LABEL, not a local id
    services: tuple[str, ...]
    evcc_refs: tuple[str, ...]
    secc_refs: tuple[str, ...]
    note: Optional[str] = None

    @property
    def feature_id(self) -> str:
        return f"parallel_feature:{self.mode}:{self.label}"


@dataclass(frozen=True)
class FsmBoundary:
    """An entry or exit record. Also not a transition: one endpoint is a marker."""
    mode: str
    kind: str                     # "entry" | "exit"
    marker: str                   # "start_marker" | "end_marker"
    state_label: str
    evcc_refs: tuple[str, ...]
    secc_refs: tuple[str, ...]

    @property
    def boundary_id(self) -> str:
        return f"fsm_boundary:{self.mode}:{self.kind}"


@dataclass
class FsmDoc:
    mode: str
    filename: str
    fsm_id: str                   # "Figure 215" — verbatim; see `figure_in_phase1_corpus`
    title: str
    legend: dict[str, str]
    states: tuple[FsmState, ...]
    transitions: tuple[FsmTransition, ...]
    parallel_features: tuple[ParallelFeature, ...]
    entry: FsmBoundary
    exit: FsmBoundary
    counts: dict[str, Any]
    digest: str
    transcription_caveat: Optional[str] = None

    @property
    def node_id(self) -> str:
        return f"fsm:{self.mode}"

    def label_of(self, local_id: str) -> str:
        for s in self.states:
            if s.state_local_id == local_id:
                return s.label
        raise FsmContractError(f"{self.filename}: no state with local id {local_id!r}")

    def refs_fields(self) -> tuple[str, ...]:
        """The ``<prefix>_refs`` field names these records actually carry."""
        names: set[str] = set()
        for holder in (list(self.transitions) + list(self.parallel_features)
                       + [self.entry, self.exit]):
            names.update(a for a in vars(holder) if _REFS_FIELD_RE.match(a))
        return tuple(sorted(names))

    def actor_of_refs_field(self, field_name: str) -> Optional[str]:
        """Bind ``evcc_refs`` to the legend actor named ``EVCC``.

        Package C: the actor NAME is no longer typed into this file. The JSON field name
        is source structure and the legend supplies the value; the two are joined on the
        field's own prefix, case-insensitively. A refs field with no matching legend
        entry binds to nothing and is reported rather than guessed.
        """
        m = _REFS_FIELD_RE.match(field_name)
        if not m:
            return None
        want = m.group("prefix").lower()
        for value in self.legend.values():
            if str(value).strip().lower() == want:
                return str(value).strip()
        return None

    def all_refs(self) -> Iterable[tuple[str, str, str]]:
        """Yield ``(requirement_token, actor, owner_id)`` for every reference in the file.

        ``actor`` is taken from WHICH ``*_refs`` list the token appeared in, resolved
        through the FSM legend. That is the only actor attribution the FSM licenses, and
        it is exact. A refs field the legend does not name yields no attribution — the
        references are still yielded, with an empty actor, so nothing is dropped.
        """
        holders: list[tuple[Any, str]] = (
            [(t, t.transition_id) for t in self.transitions]
            + [(p, p.feature_id) for p in self.parallel_features]
            + [(b, b.boundary_id) for b in (self.entry, self.exit)])
        for holder, owner_id in holders:
            for fname in sorted(a for a in vars(holder) if _REFS_FIELD_RE.match(a)):
                actor = self.actor_of_refs_field(fname) or ""
                for r in getattr(holder, fname) or ():
                    yield r, actor, owner_id


@dataclass
class FsmInputReport:
    fsm_root: str
    ok: bool
    file_digests: dict[str, str] = field(default_factory=dict)
    counts: dict[str, Any] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)
    declared_caveats: dict[str, str] = field(default_factory=dict)
    unexpected_files: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "fsm_input_contract_version": FSM_INPUT_CONTRACT_VERSION,
            "fsm_root": self.fsm_root,
            "ok": self.ok,
            "file_digests": self.file_digests,
            "counts": self.counts,
            "problems": self.problems,
            "declared_caveats": self.declared_caveats,
            "unexpected_files": self.unexpected_files,
        }


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------

def _sha256_file(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def _strs(value: Any, where: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list):
        raise FsmContractError(f"{where}: expected a list, got {type(value).__name__}")
    out = []
    for v in value:
        if not isinstance(v, str) or not v.strip():
            raise FsmContractError(f"{where}: expected non-empty strings, got {v!r}")
        out.append(v)
    return tuple(out)


def load_fsm_doc(path: str | Path, mode: str) -> FsmDoc:
    """Parse and validate ONE FSM file. Raises `FsmContractError` on any violation."""
    p = Path(path)
    if not p.is_file():
        raise FsmContractError(f"FSM file for mode {mode} is missing: {p}")
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise FsmContractError(f"{p.name}: malformed JSON: {exc}") from exc
    if not isinstance(raw, dict):
        raise FsmContractError(f"{p.name}: top level must be an object")
    for key in REQUIRED_TOP_KEYS:
        if key not in raw:
            raise FsmContractError(f"{p.name}: missing required top-level key {key!r}")

    legend = raw["legend"]
    if not isinstance(legend, dict) or not legend:
        raise FsmContractError(f"{p.name}: legend must be a non-empty object")

    # --- states -----------------------------------------------------------
    states: list[FsmState] = []
    seen_local: set[str] = set()
    seen_label: set[str] = set()
    for i, s in enumerate(raw["states"]):
        if not isinstance(s, dict) or "id" not in s or "label" not in s:
            raise FsmContractError(f"{p.name}: states[{i}] needs 'id' and 'label'")
        lid, label = str(s["id"]), str(s["label"])
        if not lid or not label:
            raise FsmContractError(f"{p.name}: states[{i}] has an empty id or label")
        if lid in seen_local:
            raise FsmContractError(f"{p.name}: duplicate state id {lid!r}")
        if label in seen_label:
            # A duplicate label would collapse two states into one `state:<MODE>:<Label>`
            # id. Fail rather than silently merge.
            raise FsmContractError(f"{p.name}: duplicate state label {label!r}; the "
                                  f"state id form state:<MODE>:<Label> would collide")
        seen_local.add(lid)
        seen_label.add(label)
        states.append(FsmState(mode=mode, state_local_id=lid, label=label))

    # --- transitions and parallel features --------------------------------
    transitions: list[FsmTransition] = []
    features: list[ParallelFeature] = []
    seen_tids: set[str] = set()
    label_set = {s.label for s in states}
    for i, t in enumerate(raw["transitions"]):
        if not isinstance(t, dict) or "id" not in t:
            raise FsmContractError(f"{p.name}: transitions[{i}] needs an 'id'")
        tid = str(t["id"])
        if tid in seen_tids:
            raise FsmContractError(f"{p.name}: duplicate transition id {tid!r}")
        seen_tids.add(tid)
        ttype = t.get("type")
        if ttype == PARALLEL_TYPE:
            # No from/to by design. Anything claiming otherwise is a contract break.
            if "from" in t or "to" in t:
                raise FsmContractError(
                    f"{p.name}: transitions[{i}] is {PARALLEL_TYPE} and must not carry "
                    f"'from'/'to'; it is not a sequential transition")
            msa = str(t.get("may_start_after") or "")
            if msa not in label_set:
                raise FsmContractError(
                    f"{p.name}: {PARALLEL_TYPE} {tid!r} may_start_after={msa!r} is not a "
                    f"state label in this FSM")
            features.append(ParallelFeature(
                mode=mode, local_id=tid, label=str(t.get("label") or f"feature_{tid}"),
                may_start_after=msa, services=_strs(t.get("services"), f"{p.name}[{i}].services"),
                evcc_refs=_strs(t.get("evcc_refs"), f"{p.name}[{i}].evcc_refs"),
                secc_refs=_strs(t.get("secc_refs"), f"{p.name}[{i}].secc_refs"),
                note=t.get("note")))
            continue
        if ttype is not None:
            raise FsmContractError(f"{p.name}: transitions[{i}] unknown type {ttype!r}; "
                                   f"expected absent or {PARALLEL_TYPE!r}")
        for key in ("from", "to"):
            v = t.get(key)
            if not isinstance(v, str) or not v.strip():
                raise FsmContractError(
                    f"{p.name}: transitions[{i}] (id={tid!r}) has no usable {key!r}; a "
                    f"sequential transition must name a state. Endpoint-less records must "
                    f"declare type={PARALLEL_TYPE!r}.")
            if v == "None":
                raise FsmContractError(
                    f"{p.name}: transitions[{i}] {key}='None' — the literal string 'None' "
                    f"is not a state; this is the phantom-transition bug")
            if v not in seen_local:
                raise FsmContractError(
                    f"{p.name}: transitions[{i}] {key}={v!r} is not a declared state id")
        transitions.append(FsmTransition(
            mode=mode, local_id=tid, from_local_id=str(t["from"]), to_local_id=str(t["to"]),
            evcc_refs=_strs(t.get("evcc_refs"), f"{p.name}[{i}].evcc_refs"),
            secc_refs=_strs(t.get("secc_refs"), f"{p.name}[{i}].secc_refs"),
            note=t.get("note")))

    # --- entry / exit -----------------------------------------------------
    ep, xp = raw["entry_point"], raw["exit_point"]
    for name, obj in (("entry_point", ep), ("exit_point", xp)):
        if not isinstance(obj, dict):
            raise FsmContractError(f"{p.name}: {name} must be an object")
    entry_label = str(ep.get("target_state") or "")
    exit_label = str(xp.get("source_state") or "")
    if entry_label not in label_set:
        raise FsmContractError(f"{p.name}: entry_point.target_state={entry_label!r} is not "
                               f"a state label in this FSM")
    if exit_label not in label_set:
        raise FsmContractError(f"{p.name}: exit_point.source_state={exit_label!r} is not "
                               f"a state label in this FSM")
    entry = FsmBoundary(mode=mode, kind="entry", marker=str(ep.get("trigger") or "start_marker"),
                        state_label=entry_label,
                        evcc_refs=_strs(ep.get("evcc_refs"), f"{p.name}.entry.evcc_refs"),
                        secc_refs=_strs(ep.get("secc_refs"), f"{p.name}.entry.secc_refs"))
    exit_ = FsmBoundary(mode=mode, kind="exit", marker=str(xp.get("target") or "end_marker"),
                        state_label=exit_label,
                        evcc_refs=_strs(xp.get("evcc_refs"), f"{p.name}.exit.evcc_refs"),
                        secc_refs=_strs(xp.get("secc_refs"), f"{p.name}.exit.secc_refs"))

    # --- counts self-check ------------------------------------------------
    counts = raw["counts"]
    if not isinstance(counts, dict):
        raise FsmContractError(f"{p.name}: counts must be an object")
    declared_states = counts.get("total_states")
    declared_trans = counts.get("total_transitions")
    if declared_states != len(states):
        raise FsmContractError(f"{p.name}: counts.total_states={declared_states} != "
                               f"{len(states)} parsed states")
    # The declared total counts BOTH shapes: the file lists parallel features inside
    # `transitions`. Reconcile against the sum, and expose the split separately so a
    # consumer can never mistake 179 records for 179 sequential transitions.
    parsed_records = len(transitions) + len(features)
    if declared_trans != parsed_records:
        raise FsmContractError(
            f"{p.name}: counts.total_transitions={declared_trans} != {parsed_records} "
            f"parsed records ({len(transitions)} sequential + {len(features)} "
            f"{PARALLEL_TYPE})")

    return FsmDoc(
        mode=mode, filename=p.name, fsm_id=str(raw["fsm_id"]), title=str(raw["title"]),
        legend={str(k): str(v) for k, v in legend.items()},
        states=tuple(states), transitions=tuple(transitions),
        parallel_features=tuple(features), entry=entry, exit=exit_,
        counts=dict(counts), digest=_sha256_file(p),
        transcription_caveat=(str(counts.get("note")) if counts.get("note") else None),
    )


def validate_fsm_input(fsm_root: str | Path, *, strict: bool = True
                       ) -> tuple[FsmInputReport, dict[str, FsmDoc]]:
    """Validate the FSM directory and load all four modes.

    A missing or invalid directory FAILS the build. It never yields an empty model.
    """
    root = Path(fsm_root)
    problems: list[str] = []

    def fail(msg: str) -> None:
        problems.append(msg)
        if strict:
            raise FsmContractError(msg)

    if not root.is_dir():
        raise FsmContractError(
            f"FSM root does not exist: {root}. `message_sequence_diagram/` is a MANDATORY "
            f"Phase 2 input, held IN-REPO at graph_rag/message_sequence_diagram/; Phase 2 must not build a graph with "
            f"zero states instead of failing.")

    docs: dict[str, FsmDoc] = {}
    digests: dict[str, str] = {}
    caveats: dict[str, str] = {}
    for mode, filename in REQUIRED_FSM_FILES.items():
        path = root / filename
        if not path.is_file():
            fail(f"missing required FSM file for mode {mode}: {filename}")
            continue
        try:
            doc = load_fsm_doc(path, mode)
        except FsmContractError as exc:
            fail(str(exc))
            continue
        docs[mode] = doc
        digests[filename] = doc.digest
        if doc.transcription_caveat:
            caveats[mode] = doc.transcription_caveat

    known = set(REQUIRED_FSM_FILES.values())
    unexpected = sorted(p.name for p in root.iterdir()
                        if p.is_file() and p.suffix == ".json" and p.name not in known)

    # Cross-file consistency: the legend is the source of the actor vocabulary and must
    # agree across modes, otherwise `actor_role` has no single definition.
    legends = {m: json.dumps(d.legend, sort_keys=True) for m, d in docs.items()}
    if len(set(legends.values())) > 1:
        fail(f"FSM legends disagree across modes: {legends}. The actor vocabulary must be "
             f"identical in all four files or `actor_role` has no single definition.")

    counts = {
        "modes": sorted(docs),
        "fsm_files": len(docs),
        "states": sum(len(d.states) for d in docs.values()),
        "sequential_transitions": sum(len(d.transitions) for d in docs.values()),
        "parallel_features": sum(len(d.parallel_features) for d in docs.values()),
        "boundaries": 2 * len(docs),
        "per_mode": {m: {"states": len(d.states),
                         "sequential_transitions": len(d.transitions),
                         "parallel_features": len(d.parallel_features),
                         "fsm_id": d.fsm_id}
                     for m, d in sorted(docs.items())},
        "distinct_state_labels": len({s.label for d in docs.values() for s in d.states}),
    }
    report = FsmInputReport(fsm_root=logical_path(root), ok=(not problems), file_digests=digests,
                            counts=counts, problems=problems, declared_caveats=caveats,
                            unexpected_files=unexpected)
    return report, docs


# ---------------------------------------------------------------------------
# Reference resolution — resolved or explicitly unresolved, never corrected
# ---------------------------------------------------------------------------

@dataclass
class UnresolvedFsmRef:
    token: str                    # VERBATIM, exactly as the source wrote it
    mode: str
    owner_id: str
    actor: str
    reason: str                   # "malformed_id_pattern" | "not_in_phase1_corpus"
    likely_intended: Optional[str] = None   # a HINT only; never applied
    likely_intended_is_known_requirement: Optional[bool] = None

    def to_dict(self) -> dict[str, Any]:
        return {"token": self.token, "mode": self.mode, "owner_id": self.owner_id,
                "actor": self.actor, "reason": self.reason,
                "likely_intended": self.likely_intended,
                "likely_intended_is_known_requirement":
                    self.likely_intended_is_known_requirement,
                "note": "verbatim source token; never auto-corrected"}


# This document uses exactly ONE requirement-id prefix, so a garbled prefix has exactly
# one possible canonical reading — there is nothing to choose between.
ATTESTED_REQUIREMENT_PREFIX = "V2G20"


def _likely_intended(token: str, known: set[str]) -> tuple[Optional[str], Optional[bool]]:
    """Offer a HINT for a malformed id. Never fuzzy matching, and never applied.

    The rule has three parts, all exact:

    1. the token must be ``<prefix>-<digits>`` with the digit suffix intact;
    2. the prefix must have the SAME LENGTH as the single attested prefix ``V2G20``;
    3. every character of the prefix must be one that occurs in ``V2G20``
       (character-set containment, not edit distance).

    ``V20G0-2645`` passes: its characters are ``{V,2,0,G}`` ⊂ ``{V,2,G,0}``, so the only
    internal requirement id it can be reading is ``V2G20-2645``. ``ZZZZZ-1`` fails part 3
    and gets no hint at all. Because the corpus has one prefix, the reconstruction is
    unique by construction — there is no candidate to rank.

    The second return value says whether the reconstruction is itself a known Phase 1
    requirement, so a reader can tell "typo for a real requirement" from "typo for
    something that also does not exist" without the hint ever being used to resolve.
    """
    m = _REQ_CHARS_RE.match(token)
    if not m:
        return None, None
    prefix, digits = m.group(1), m.group(2)
    if prefix == ATTESTED_REQUIREMENT_PREFIX:
        return None, None
    if len(prefix) != len(ATTESTED_REQUIREMENT_PREFIX):
        return None, None
    if not set(prefix) <= set(ATTESTED_REQUIREMENT_PREFIX):
        return None, None
    candidate = f"{ATTESTED_REQUIREMENT_PREFIX}-{digits}"
    return candidate, candidate in known


def resolve_fsm_refs(docs: dict[str, FsmDoc], known_requirement_ids: set[str]
                     ) -> tuple[dict[str, list[tuple[str, str, str]]], list[UnresolvedFsmRef]]:
    """Resolve every FSM requirement reference against the Phase 1 requirement registry.

    Returns ``(resolved, unresolved)`` where ``resolved`` maps a requirement id to the
    list of ``(owner_id, actor, mode)`` triples that reference it. Coverage is a
    reported number: the FSM references a small, high-value slice of the corpus and is
    not a coverage mechanism for it.
    """
    resolved: dict[str, list[tuple[str, str, str]]] = {}
    unresolved: list[UnresolvedFsmRef] = []
    for mode in sorted(docs):
        doc = docs[mode]
        for token, actor, owner in doc.all_refs():
            if token in known_requirement_ids:
                resolved.setdefault(token, []).append((owner, actor, mode))
                continue
            reason = ("malformed_id_pattern" if not REQUIREMENT_ID_RE.match(token)
                      else "not_in_phase1_corpus")
            hint, hint_known = _likely_intended(token, known_requirement_ids)
            unresolved.append(UnresolvedFsmRef(
                token=token, mode=mode, owner_id=owner, actor=actor, reason=reason,
                likely_intended=hint, likely_intended_is_known_requirement=hint_known))
    return resolved, unresolved


# ============================================================================
#  phase_2.p2core.protocol_model
# ============================================================================
# Phase 2 Pass 1 — the deterministic protocol model.
#
# Messages, complex types, fields, response codes, timers and actor roles are read out of
# Phase 1's structured artifacts by rule. **No LLM is involved and none may be.** The
# controlling measurement is that this corpus states its own structure:
#
# * 172 tables are captioned ``Semantics and type definition for <Owner>``; the owner token
#   decides message vs complex type, and ``Owner`` ending in ``Req``/``Res`` is a message.
# * Those tables' rows have the header ``('Element Name', 'Type', 'Semantics')``, so field
#   name, datatype, the simple/complex distinction and the clause reference are all
#   structural. Asking a model for them would add nondeterminism and no information.
# * Tables 224–228 cross-tabulate response codes against the messages that may carry them.
# * The timer tables name their timers and, for the per-mode ones, the message the timeout
#   applies to.
#
# Three rules deserve their own statement because they look like interpretation and are not:
#
# 1. **OCR-spaced type names are collapsed, and the collapse is declared.** ``Signed
#    Certificate Chain Type`` becomes ``SignedCertificateChainType`` with
#    ``owner_status="ocr_spaced_type_name"`` and the verbatim caption retained. The rule is
#    mechanical (title-cased token run ending in ``Type``); it is not similarity matching.
# 2. **An in-band header row is recovered only on an exact literal match.** Phase 1 marks
#    two tables' headers ``positional``. Where a row's cells are *byte-equal* to a header
#    triple already attested by the resolved tables (or its first cell is byte-equal to
#    ``ResponseCode (Enumeration)``), that row is treated as a header band. Every recovered
#    column key must then itself be an attested entity name or the recovery is refused for
#    that table. Recoveries are counted and reported, never silent.
# 3. **No fuzzy matching, ever.** The corpus contains OCR truncations
#    (``FAILED_EVPowerProfileViolatio`` beside the full form). A token that is a strict
#    prefix of another attested token and is absent from the enumeration column is recorded
#    as ``truncated_variant_unresolved`` carrying BOTH tokens. It is never merged.
# ----------------------------------------------------------------------------

PROTOCOL_MODEL_VERSION = "p2-protocol-1"

# ---------------------------------------------------------------------------
# Caption / header patterns (source-attested literals only)
# ---------------------------------------------------------------------------

SEMANTICS_CAPTION_RE = re.compile(
    r"Semantics and type definition for\s+(?P<owner>.+?)\s*$")
# Trailing prose the source appends to some captions.
_CAPTION_TAIL_RE = re.compile(r"\s+message elements\s*$", re.IGNORECASE)
_CAPTION_LEAD_RE = re.compile(r"^[\s\-\u2013\u2014\u2022]*(?:the|a|an)?\s+", re.IGNORECASE)

# Header cell labels the source uses for the three semantics-table columns.
ELEMENT_NAME_KEYS = frozenset({"element name", "element/attribute name"})
TYPE_KEYS = frozenset({"type"})
SEMANTICS_KEYS = frozenset({"semantics"})

# The literal label the response-code overview tables use for their key column.
RESPONSE_CODE_COLUMN_LABEL = "ResponseCode (Enumeration)"

# Captions that make a table a timer/timeout table. Derived from the caption wording, not
# a hardcoded table-id list: if the source adds a timer table the builder finds it.
TIMER_CAPTION_RE = re.compile(
    r"\b(?:timer|timers|timeout|timeouts|performance time|performance times|"
    r"timing parameter|timing parameters)\b", re.IGNORECASE)
# Mode scoping comes from the caption's own leading mode token. Package C: the token
# SET is no longer typed here — `SourceVocabulary` reads it from the FSM files, so a
# fifth sequence diagram would be picked up without editing this module.

# A response-code token as the source writes it.
RESPONSE_CODE_RE = re.compile(r"^(?:OK|FAILED|WARNING)(?:_[A-Za-z0-9]+)*$")
# Some cells append a parenthetical scope note: "FAILED_AssociationError (ACDP only)".
_RC_PAREN_RE = re.compile(r"^(?P<code>\S+)\s*\((?P<note>[^)]*)\)\s*$")

# A timer name as the source writes it, optionally parameterised.
TIMER_NAME_RE = re.compile(r"^(?P<name>[A-Za-z][A-Za-z0-9_]*)(?:\((?P<param>[A-Za-z]+)\))?$")
_TIMERISH_RE = re.compile(r"(?:Timer|Timeout|Performance_Time)", re.IGNORECASE)

# `Type` cell shape. The source separates the parts with a LITERAL backslash-n escape
# inside the raw cell text, a real newline, or plain spaces — all three occur.
_CELL_SPLIT_RE = re.compile(r"\\n|\n|\r")
_CLAUSE_REF_RE = re.compile(r"[Rr]efer to\s+(?P<clause>\d+(?:\.\d+)*)")
_ANNEX_REF_RE = re.compile(r"[Rr]efer to\s+Annex\s+(?P<annex>[A-Z])")
_TYPE_NAME_RE = re.compile(
    r"(?P<name>[A-Za-z_][A-Za-z0-9_]*(?::[A-Za-z_][A-Za-z0-9_]*)?)")

_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_:.]*$")
_TITLE_TOKEN_RE = re.compile(r"^[A-Z][A-Za-z0-9_]*$")


# ---------------------------------------------------------------------------
# Records
# ---------------------------------------------------------------------------

@dataclass
class UnresolvedRecord:
    """Something found in the source that could not be resolved. Never dropped."""
    kind: str
    verbatim: str
    reason: str
    locator: dict[str, Any] = field(default_factory=dict)
    hint: Optional[str] = None
    related_tokens: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "verbatim": self.verbatim, "reason": self.reason,
                "locator": self.locator, "hint": self.hint,
                "related_tokens": self.related_tokens,
                "note": "verbatim source token; never merged or corrected"}


@dataclass
class MessageRec:
    name: str
    stem: str
    direction: str                # "request" | "response"
    table_ids: list[str] = field(default_factory=list)
    section_id: Optional[str] = None
    caption: Optional[str] = None
    owner_status: str = "caption_literal"
    aliases: list[str] = field(default_factory=list)

    @property
    def node_id(self) -> str:
        return f"message:{self.name}"


@dataclass
class ComplexTypeRec:
    name: str
    table_ids: list[str] = field(default_factory=list)
    section_id: Optional[str] = None
    caption: Optional[str] = None
    owner_status: str = "caption_literal"
    semantic_class: Optional[str] = None   # facet, e.g. "certificate"; never a node type

    @property
    def node_id(self) -> str:
        return f"type:{self.name}"


@dataclass
class TypeCell:
    """The parsed ``Type`` cell of one field row."""
    raw: str
    declared_kind: str            # complexType | simpleType | separate_namespace | none | unparsed
    type_name: Optional[str]
    is_enumeration: bool
    clause_ref: Optional[str]
    annex_ref: Optional[str]
    # OCR sometimes splits the type name across the cell's `\n` escape
    # ("responseCode" + "type"). Joining them would mint `responseCodetype`, which the
    # corpus never writes, so the tail is RETAINED SEPARATELY and the name is flagged
    # instead of being repaired.
    name_status: str = "literal"
    name_remainder: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {"raw": self.raw, "declared_kind": self.declared_kind,
                "type_name": self.type_name, "is_enumeration": self.is_enumeration,
                "clause_ref": self.clause_ref, "annex_ref": self.annex_ref,
                "name_status": self.name_status, "name_remainder": self.name_remainder}


@dataclass
class FieldRec:
    owner_node_id: str
    owner_name: str
    name: str                     # id-safe name
    name_verbatim: str            # exactly as the cell reads
    name_status: str              # caption_literal | ocr_spaced_identifier | punctuated
    type_cell: TypeCell
    semantics_text: str
    table_id: str
    row_index: int
    source_row_id: str
    section_id: Optional[str]
    header_resolution_status: str
    header_source: str            # phase1_resolved | phase2_in_band_literal_header

    @property
    def node_id(self) -> str:
        return f"field:{self.owner_name}.{self.name}"


@dataclass
class ResponseCodeRec:
    code: str
    table_ids: list[str] = field(default_factory=list)
    scope_notes: list[str] = field(default_factory=list)
    in_enumeration_column: bool = True

    @property
    def node_id(self) -> str:
        return f"response_code:{self.code}"


@dataclass
class TimerRec:
    name: str
    parameter: Optional[str]
    name_verbatim: str
    table_id: str
    row_index: int
    section_id: Optional[str]
    caption: Optional[str]
    modes: list[str] = field(default_factory=list)     # from the caption; [] means unknown
    actor_roles: list[str] = field(default_factory=list)
    value_text: Optional[str] = None
    semantics_text: Optional[str] = None
    message_names: list[str] = field(default_factory=list)

    @property
    def node_id(self) -> str:
        return f"timer:{self.name}"


@dataclass
class DatatypeRec:
    """A datatype named by the source's own ``Type`` column (Package C).

    Before Package C the ``Type`` cell was fully parsed — ``declared_kind``,
    ``type_name``, ``is_enumeration``, the clause reference — and then **only used when
    the name happened to match a complex type that had its own semantics table**. 329 of
    803 fields carried a parsed type name that reached no node, so ``FIELD_HAS_TYPE``
    covered 474 fields and the other 329 looked type-less in the graph. A datatype that
    the source names is a source-attested entity whether or not the document also gives
    it a table.

    ``owner_status`` is never guessed:

    ``defined_by_semantics_table``   a complex type with its own semantics table exists
                                    under this name (that record stays authoritative and
                                    no datatype node is minted)
    ``named_by_type_column``         the name is attested by >=1 Type cell only
    ``enumeration_named_by_type_column``  same, and the cell declares an enumeration
    """
    name: str
    declared_kind: str            # simpleType | complexType | separate_namespace | unparsed
    is_enumeration: bool = False
    owner_status: str = "named_by_type_column"
    clause_refs: list[str] = field(default_factory=list)
    annex_refs: list[str] = field(default_factory=list)
    attesting_rows: list[str] = field(default_factory=list)
    attesting_tables: list[str] = field(default_factory=list)
    verbatim_cells: list[str] = field(default_factory=list)

    @property
    def node_id(self) -> str:
        return f"datatype:{self.name}"


@dataclass
class ActorRec:
    name: str
    source: str                   # "fsm_legend"
    legend_key: Optional[str] = None
    expansion: Optional[str] = None

    @property
    def node_id(self) -> str:
        return f"actor:{self.name}"


@dataclass
class ProtocolModel:
    messages: dict[str, MessageRec] = field(default_factory=dict)
    complex_types: dict[str, ComplexTypeRec] = field(default_factory=dict)
    fields: list[FieldRec] = field(default_factory=list)
    response_codes: dict[str, ResponseCodeRec] = field(default_factory=dict)
    timers: dict[str, TimerRec] = field(default_factory=dict)
    datatypes: dict[str, DatatypeRec] = field(default_factory=dict)
    actors: dict[str, ActorRec] = field(default_factory=dict)
    unresolved: list[UnresolvedRecord] = field(default_factory=list)
    # (message_name, code) pairs marked "x" in a response-code overview table
    message_response_codes: list[tuple[str, str, str]] = field(default_factory=list)
    # (message_name, timer_name, table_id)
    message_timers: list[tuple[str, str, str]] = field(default_factory=list)
    stats: dict[str, Any] = field(default_factory=dict)
    header_recoveries: list[dict[str, Any]] = field(default_factory=list)

    def owner_node_id(self, owner: str) -> Optional[str]:
        if owner in self.messages:
            return self.messages[owner].node_id
        if owner in self.complex_types:
            return self.complex_types[owner].node_id
        return None


# ---------------------------------------------------------------------------
# Caption owner parsing
# ---------------------------------------------------------------------------

def parse_semantics_caption(caption: str) -> tuple[Optional[str], str, str]:
    """Return ``(owner_name, kind, status)`` for a semantics-table caption.

    ``kind`` is ``"message"``, ``"complex_type"`` or ``"unresolved"``. ``status`` records
    how the name was obtained so no normalisation is invisible.
    """
    m = SEMANTICS_CAPTION_RE.search(caption or "")
    if not m:
        return None, "unresolved", "caption_not_a_semantics_table"
    tail = _CAPTION_TAIL_RE.sub("", m.group("owner")).strip()
    tail = _CAPTION_LEAD_RE.sub("", tail).strip()
    if not tail:
        return None, "unresolved", "empty_owner_after_caption_normalisation"

    def classify(name: str, status: str) -> tuple[str, str, str]:
        kind = "message" if name.endswith(("Req", "Res")) else "complex_type"
        return name, kind, status

    if _IDENTIFIER_RE.match(tail) and " " not in tail:
        return classify(tail, "caption_literal")

    tokens = tail.split()
    # Mechanical OCR de-spacing: a run of title-cased/upper tokens ending in "Type".
    if (len(tokens) > 1 and tokens[-1].endswith("Type")
            and all(_TITLE_TOKEN_RE.match(t) for t in tokens)):
        return classify("".join(tokens), "ocr_spaced_type_name")
    return None, "unresolved", "owner_not_derivable_from_caption"


def _corroborate_owner_from_type_cells(
        table: dict[str, Any], p1: Phase1Source,
        attested_type_refs: dict[str, set[str]], owners_with_tables: set[str]
) -> tuple[Optional[str], str]:
    """Resolve an unresolvable caption owner from the corpus's own type references.

    Rule (deterministic, single-candidate-or-nothing): among the ``complexType`` names
    attested in ``Type`` cells elsewhere in the corpus, keep those whose ``refer to
    <clause>`` reference is this table's own section clause *or an ancestor of it*, and
    that do not already own a semantics table. If exactly one survives, that is the owner.
    Otherwise the caption stays unresolved.

    This is corroboration from the source, not similarity: no edit distance, no token
    overlap with the caption is used at all.
    """
    section_id = table.get("section_id")
    sec = p1.section_of(section_id)
    own_clause = str(sec.get("clause_id") or "")
    if not own_clause:
        return None, "no_section_clause_to_corroborate_against"
    chain = {own_clause} | {str(c) for c in (sec.get("ancestor_clause_ids") or [])}
    hits = sorted(name for name, clauses in attested_type_refs.items()
                  if name not in owners_with_tables and (clauses & chain))
    if len(hits) == 1:
        return hits[0], "corroborated_by_type_cell_clause_reference"
    return None, (f"corroboration_ambiguous:{len(hits)}_candidates" if hits
                  else "no_corroborating_type_cell_reference")


# ---------------------------------------------------------------------------
# Type cell parsing
# ---------------------------------------------------------------------------

def _cut_kind(text: str, n_significant: int) -> str:
    """Drop the first ``n_significant`` non-whitespace characters, keeping the rest verbatim."""
    seen = 0
    for i, ch in enumerate(text):
        if not ch.isspace():
            seen += 1
            if seen == n_significant:
                return text[i + 1:]
    return ""


def parse_type_cell(raw: Any) -> TypeCell:
    """Parse the fixed-shape ``Type`` cell. Structural only; no interpretation."""
    text = str(raw or "")
    parts = [p.strip() for p in _CELL_SPLIT_RE.split(text) if p.strip()]
    flat = " ".join(parts)
    low = flat.lower()

    if not flat or low in ("n/a", "na", "-"):
        return TypeCell(text, "none", None, False, None, None)
    if "separate namespace" in low:
        return TypeCell(text, "separate_namespace", None, False, None, None)

    # OCR occasionally splits the kind token itself ("simple Type:"). Match on the
    # space-free form and cut the same number of *characters* off the original, so the
    # remainder is still the verbatim tail.
    squashed = re.sub(r"\s+", "", flat).lower()
    if squashed.startswith("complextype"):
        kind, rest = "complexType", _cut_kind(flat, len("complextype"))
    elif squashed.startswith("simpletype"):
        kind, rest = "simpleType", _cut_kind(flat, len("simpletype"))
    else:
        kind, rest = "unparsed", flat
    rest = rest.lstrip(": ").strip()

    clause = _CLAUSE_REF_RE.search(flat)
    annex = _ANNEX_REF_RE.search(flat)
    # Cut the reference tail off before reading the type name: some cells are
    # concatenated without a separator ("complexType:DetailedCostTyperefer to Annex A").
    head = rest
    for cut in ("refer to", "Refer to", "REFER TO"):
        i = head.find(cut)
        if i >= 0:
            head = head[:i]
    is_enum = "enumeration" in head.lower() or "enumeration" in flat.lower()
    head = re.sub(r"\benumeration\b", " ", head, flags=re.IGNORECASE).strip()
    nm = _TYPE_NAME_RE.match(head)
    name = nm.group("name") if nm else None
    name_status, remainder = "literal", None
    if name:
        tail = head[nm.end():].strip()
        if tail:
            name_status, remainder = "split_across_cell_escape", tail
    return TypeCell(text, kind, name, is_enum,
                    clause.group("clause") if clause else None,
                    annex.group("annex") if annex else None,
                    name_status=name_status, name_remainder=remainder)


# ---------------------------------------------------------------------------
# Header resolution (Phase 1 resolved, or an exact in-band literal recovery)
# ---------------------------------------------------------------------------

def _column_index(header_keys: list[str], wanted: frozenset[str]) -> Optional[int]:
    for i, k in enumerate(header_keys):
        if str(k).strip().lower() in wanted:
            return i
    return None


def _attested_header_triples(tables: Iterable[dict[str, Any]]) -> set[tuple[str, ...]]:
    """Every header key tuple the RESOLVED semantics tables actually use."""
    out: set[tuple[str, ...]] = set()
    for t in tables:
        if t.get("header_resolution_status") != "resolved":
            continue
        keys = tuple(str(k) for k in (t.get("header_keys") or ()))
        if len(keys) == 3 and _column_index(list(keys), ELEMENT_NAME_KEYS) is not None:
            out.add(keys)
    return out


def recover_in_band_header(table: dict[str, Any], attested: set[tuple[str, ...]]
                           ) -> tuple[Optional[list[str]], Optional[int], str]:
    """Recover a positional table's header from an exact in-band literal row.

    Returns ``(header_keys, header_row_index, reason)``. A row qualifies only if its cells
    are byte-equal to a header tuple already attested by a resolved table. No heuristic,
    no substring, no case folding.
    """
    if table.get("header_resolution_status") == "resolved":
        return None, None, "already_resolved"
    for row in table.get("rows") or ():
        cells = tuple(str(c) for c in (row.get("cells") or ()))
        if cells in attested:
            return list(cells), row.get("row_index"), "exact_in_band_literal_header_row"
    return None, None, "no_exact_in_band_literal_header_row"


# ---------------------------------------------------------------------------
# Builders
# ---------------------------------------------------------------------------

def _semantics_tables(p1: Phase1Source) -> list[dict[str, Any]]:
    return [t for t in p1.tables.values()
            if SEMANTICS_CAPTION_RE.search(str(t.get("caption") or ""))]


def build_protocol_model(p1: Phase1Source, fsm_legend: Optional[dict[str, str]] = None,
                         *, vocabulary: Optional["SourceVocabulary"] = None
                         ) -> ProtocolModel:
    """Build the whole deterministic protocol model from Phase 1 (+ the FSM legend).

    ``vocabulary`` (Package C) supplies the mode tokens and actor names that used to be
    typed into this module as ``_MODE_TOKENS = ("ACDP", "WPT", "AC", "DC")`` and
    ``re.search(r"\b(EVCC|SECC)\b", ...)``. Both now come from the FSM files.
    """
    if vocabulary is None:
        # Legend-only fallback for the unit tests that build a model without FSM docs.
        # Mode tokens are EMPTY here, not guessed: a caller with no FSM input has no
        # authority to name modes, and a silently-guessed token set is exactly the bug
        # Package C removed.
        vocabulary = SourceVocabulary(
            mode_tokens=(),
            actor_names=tuple(sorted({str(v).strip()
                                      for v in (fsm_legend or {}).values()
                                      if str(v).strip()})),
            legend=dict(fsm_legend or {}))
    pm = ProtocolModel()
    sem_tables = sorted(_semantics_tables(p1), key=lambda t: t["table_id"])
    attested_headers = _attested_header_triples(sem_tables)

    # Pass A — index every complexType name referenced in a Type cell, with the clauses
    # those references point at. Used only to corroborate an unresolvable caption owner.
    attested_type_refs: dict[str, set[str]] = {}
    for t in sem_tables:
        for row in t.get("rows") or ():
            for cell in row.get("cells") or ():
                tc = parse_type_cell(cell)
                if tc.declared_kind == "complexType" and tc.type_name and tc.clause_ref:
                    attested_type_refs.setdefault(tc.type_name, set()).add(tc.clause_ref)

    # Pass B — owners from captions.
    owner_of_table: dict[str, tuple[str, str]] = {}   # table_id -> (owner, kind)
    first_pass: list[tuple[dict, Optional[str], str, str]] = []
    for t in sem_tables:
        owner, kind, status = parse_semantics_caption(str(t.get("caption") or ""))
        first_pass.append((t, owner, kind, status))
    owners_with_tables = {o for _, o, _, _ in first_pass if o}

    for t, owner, kind, status in first_pass:
        tid = t["table_id"]
        if owner is None:
            owner2, reason = _corroborate_owner_from_type_cells(
                t, p1, attested_type_refs, owners_with_tables)
            if owner2 is None:
                pm.unresolved.append(UnresolvedRecord(
                    kind="semantics_table_owner", verbatim=str(t.get("caption") or ""),
                    reason=f"{status}; {reason}", locator={"table_id": tid}))
                continue
            owner, status = owner2, reason
            kind = "message" if owner.endswith(("Req", "Res")) else "complex_type"
        owner_of_table[tid] = (owner, kind)
        if kind == "message":
            rec = pm.messages.get(owner)
            if rec is None:
                rec = MessageRec(name=owner, stem=owner[:-3],
                                 direction=("request" if owner.endswith("Req") else "response"),
                                 section_id=t.get("section_id"),
                                 caption=str(t.get("caption") or ""), owner_status=status)
                pm.messages[owner] = rec
            rec.table_ids.append(tid)
        else:
            rec = pm.complex_types.get(owner)
            if rec is None:
                rec = ComplexTypeRec(name=owner, section_id=t.get("section_id"),
                                     caption=str(t.get("caption") or ""), owner_status=status)
                pm.complex_types[owner] = rec
            rec.table_ids.append(tid)

    # Pass C — fields.
    seen_field_ids: set[str] = set()
    for t in sem_tables:
        tid = t["table_id"]
        if tid not in owner_of_table:
            continue
        owner, _kind = owner_of_table[tid]
        owner_node = pm.owner_node_id(owner)
        header_keys = [str(k) for k in (t.get("header_keys") or ())]
        header_source = "phase1_resolved"
        header_row_index: Optional[int] = None
        if _column_index(header_keys, ELEMENT_NAME_KEYS) is None:
            recovered, header_row_index, reason = recover_in_band_header(t, attested_headers)
            if recovered is None:
                pm.unresolved.append(UnresolvedRecord(
                    kind="semantics_table_header", verbatim=str(t.get("caption") or ""),
                    reason=reason, locator={"table_id": tid}))
                continue
            header_keys, header_source = recovered, "phase2_in_band_literal_header"
            pm.header_recoveries.append({
                "table_id": tid, "header_keys": recovered, "reason": reason,
                "header_row_index": header_row_index,
                "declared_by_phase1_as": t.get("header_resolution_status")})
        ei = _column_index(header_keys, ELEMENT_NAME_KEYS)
        ti = _column_index(header_keys, TYPE_KEYS)
        si = _column_index(header_keys, SEMANTICS_KEYS)

        for row in t.get("rows") or ():
            if row.get("row_index") == header_row_index:
                continue
            cells = [str(c) for c in (row.get("cells") or ())]
            cbh = row.get("cells_by_header") or {}

            def pick(idx: Optional[int]) -> str:
                if idx is None:
                    return ""
                key = header_keys[idx]
                if key in cbh:
                    return str(cbh[key] or "")
                return cells[idx] if idx < len(cells) else ""

            raw_name = pick(ei).strip()
            row_locator = {"table_id": tid, "row_index": row.get("row_index"),
                           "source_row_index": row.get("source_row_index")}
            if not raw_name:
                pm.unresolved.append(UnresolvedRecord(
                    kind="field_row", verbatim=" | ".join(cells)[:300],
                    reason="empty_element_name_cell", locator=row_locator))
                continue
            if raw_name.lower() in ("n/a", "na", "-"):
                pm.unresolved.append(UnresolvedRecord(
                    kind="field_row", verbatim=raw_name, reason="element_name_is_not_a_field",
                    locator=row_locator))
                continue
            name, name_status = _normalise_field_name(raw_name)
            if name is None:
                pm.unresolved.append(UnresolvedRecord(
                    kind="field_row", verbatim=raw_name, reason=name_status,
                    locator=row_locator))
                continue
            candidate = FieldRec(
                owner_node_id=owner_node or "", owner_name=owner, name=name,
                name_verbatim=raw_name, name_status=name_status,
                type_cell=parse_type_cell(pick(ti)), semantics_text=pick(si),
                table_id=tid, row_index=int(row.get("row_index") or 0),
                source_row_id=f"{tid}:row:{row.get('row_index')}",
                section_id=t.get("section_id"),
                header_resolution_status=str(t.get("header_resolution_status")),
                header_source=header_source)
            if candidate.node_id in seen_field_ids:
                # OCR sometimes splits one logical row across two <tr>s, which yields the
                # same field id twice with a fragment of the Type cell in each. Keep the
                # FIRST occurrence and declare the rest with both cell texts, rather than
                # emitting a duplicate node or silently overwriting the datatype.
                pm.unresolved.append(UnresolvedRecord(
                    kind="field_row", verbatim=raw_name,
                    reason="duplicate_field_id_in_owner", locator=row_locator,
                    related_tokens=[candidate.node_id, candidate.type_cell.raw[:200]]))
                continue
            seen_field_ids.add(candidate.node_id)
            pm.fields.append(candidate)

    _build_response_codes(p1, pm, attested_headers)
    _build_timers(p1, pm, vocabulary)
    _build_actors(pm, fsm_legend, p1)
    _build_datatypes(pm)

    pm.stats.update({
        "protocol_model_version": PROTOCOL_MODEL_VERSION,
        "semantics_tables_seen": len(sem_tables),
        "semantics_tables_consumed": len(owner_of_table),
        "messages": len(pm.messages),
        "complex_types": len(pm.complex_types),
        "fields": len(pm.fields),
        "response_codes": len(pm.response_codes),
        "message_response_code_pairs": len(pm.message_response_codes),
        "timers": len(pm.timers),
        "datatypes": len(pm.datatypes),
        "datatype_enumerations": sum(1 for d in pm.datatypes.values()
                                     if d.is_enumeration),
        "datatype_owner_status_histogram": _histogram(
            [d.owner_status for d in pm.datatypes.values()]),
        "fields_with_a_resolvable_type": sum(
            1 for f in pm.fields
            if (f.type_cell.type_name or "") in pm.complex_types
            or (f.type_cell.type_name or "") in pm.datatypes),
        "fields_without_a_type_name": sum(1 for f in pm.fields
                                          if not f.type_cell.type_name),
        "message_timer_pairs": len(pm.message_timers),
        "actors": len(pm.actors),
        "unresolved_records": len(pm.unresolved),
        "in_band_header_recoveries": len(pm.header_recoveries),
        "owner_status_histogram": _histogram(
            [m.owner_status for m in pm.messages.values()]
            + [c.owner_status for c in pm.complex_types.values()]),
        "field_name_status_histogram": _histogram([f.name_status for f in pm.fields]),
        "type_cell_kind_histogram": _histogram(
            [f.type_cell.declared_kind for f in pm.fields]),
        "unresolved_reason_histogram": _histogram([u.reason for u in pm.unresolved]),
    })
    return pm


def _histogram(values: Iterable[str]) -> dict[str, int]:
    out: dict[str, int] = {}
    for v in values:
        out[str(v)] = out.get(str(v), 0) + 1
    return dict(sorted(out.items()))


def _normalise_field_name(raw: str) -> tuple[Optional[str], str]:
    """Make an id-safe field name, declaring any normalisation.

    A cell holding a list of alternatives is not a field name and is refused.
    """
    if _IDENTIFIER_RE.match(raw):
        return raw, "caption_literal"
    if "\\n" in raw or "\n" in raw or raw.count("-") > 1:
        return None, "element_cell_holds_multiple_alternatives"
    collapsed = re.sub(r"\s+", "", raw)
    if _IDENTIFIER_RE.match(collapsed):
        # "SelectedScheduleTuple ID" -> "SelectedScheduleTupleID"; verbatim retained on
        # the record, so the normalisation is inspectable and not a silent correction.
        return collapsed, "ocr_spaced_identifier"
    stripped = re.sub(r"\s*\([^)]*\)\s*", "", raw).strip()
    if _IDENTIFIER_RE.match(stripped):
        return stripped, "parenthetical_removed"
    return None, "element_name_not_an_identifier"


# ---------------------------------------------------------------------------
# Response codes
# ---------------------------------------------------------------------------

def _build_response_codes(p1: Phase1Source, pm: ProtocolModel,
                          attested_headers: set[tuple[str, ...]]) -> None:
    """Response codes from the overview tables, plus the truncation declaration.

    The overview tables cross-tabulate code (rows) against message (columns) with an
    ``x`` mark, so ``HAS_RESPONSE_CODE`` is structural. Where the column keys are not
    available (Phase 1 could not resolve the header and no exact in-band literal header
    row exists) the codes are still emitted but the per-message applicability is reported
    as a coverage gap rather than guessed.
    """
    overview: list[dict[str, Any]] = [
        t for t in p1.tables.values()
        if RESPONSE_CODE_COLUMN_LABEL.lower() in str(t.get("caption") or "").lower()
        or any(RESPONSE_CODE_COLUMN_LABEL in str(k) for k in (t.get("header_keys") or ()))
        or any(str((r.get("cells") or [""])[0]) == RESPONSE_CODE_COLUMN_LABEL
               for r in (t.get("rows") or ()))]
    overview.sort(key=lambda t: t["table_id"])

    enum_column_codes: set[str] = set()
    for t in overview:
        tid = t["table_id"]
        header_keys = [str(k) for k in (t.get("header_keys") or ())]
        code_col = 0
        header_row_indexes: set[Any] = set()
        if not any(RESPONSE_CODE_COLUMN_LABEL in k for k in header_keys):
            # Exact literal in-band recovery: a row whose FIRST cell is byte-equal to the
            # source's own column label is a header band.
            recovered = None
            for row in t.get("rows") or ():
                cells = [str(c) for c in (row.get("cells") or ())]
                if cells and cells[0] == RESPONSE_CODE_COLUMN_LABEL:
                    header_row_indexes.add(row.get("row_index"))
                    if recovered is None:
                        recovered = cells
            if recovered is not None:
                # Gate: every recovered column key must be an attested message name.
                keys = recovered[1:]
                if keys and all(k in pm.messages for k in keys):
                    header_keys = recovered
                    pm.header_recoveries.append({
                        "table_id": tid, "header_keys": recovered,
                        "reason": "exact_in_band_literal_response_code_column_label",
                        "declared_by_phase1_as": t.get("header_resolution_status"),
                        "column_keys_all_attested_messages": True})
                else:
                    pm.unresolved.append(UnresolvedRecord(
                        kind="response_code_table_header", verbatim=str(t.get("caption") or ""),
                        reason="recovered_column_keys_are_not_all_attested_messages",
                        locator={"table_id": tid}, related_tokens=keys))
                    header_keys = []

        for row in t.get("rows") or ():
            if row.get("row_index") in header_row_indexes:
                continue
            cells = [str(c) for c in (row.get("cells") or ())]
            if not cells:
                continue
            raw_code = cells[code_col].strip()
            if not raw_code or raw_code == RESPONSE_CODE_COLUMN_LABEL:
                continue
            code, note = raw_code, None
            m = _RC_PAREN_RE.match(raw_code)
            if m:
                code, note = m.group("code"), m.group("note")
            if not RESPONSE_CODE_RE.match(code):
                continue
            enum_column_codes.add(code)
            rec = pm.response_codes.get(code)
            if rec is None:
                rec = ResponseCodeRec(code=code)
                pm.response_codes[code] = rec
            if tid not in rec.table_ids:
                rec.table_ids.append(tid)
            if note and note not in rec.scope_notes:
                rec.scope_notes.append(note)
            # per-message applicability from the 'x' marks
            for ci in range(1, len(cells)):
                if cells[ci].strip().lower() != "x":
                    continue
                if ci >= len(header_keys):
                    continue
                key = header_keys[ci]
                msg = key.split("|")[-1].strip()
                if msg in pm.messages:
                    pair = (msg, code, tid)
                    if pair not in pm.message_response_codes:
                        pm.message_response_codes.append(pair)

    # Codes attested elsewhere in the corpus (field cells, prose) but absent from any
    # enumeration column: emitted, flagged, and truncation-checked. Never merged.
    other: dict[str, list[str]] = {}
    for t in p1.tables.values():
        for row in t.get("rows") or ():
            for cell in row.get("cells") or ():
                for tok in re.findall(r"\b(?:OK|FAILED|WARNING)(?:_[A-Za-z0-9]+)*\b", str(cell)):
                    other.setdefault(tok, []).append(t["table_id"])
    for code, tids in sorted(other.items()):
        if code in pm.response_codes:
            continue
        pm.response_codes[code] = ResponseCodeRec(
            code=code, table_ids=sorted(set(tids)), in_enumeration_column=False)

    # Declare OCR truncations. The rule is a MID-WORD strict prefix: token A is a
    # truncation candidate of token B only when B continues past A with a LOWERCASE
    # letter, i.e. A cuts B inside a word.
    #
    #   OK                              -> OK_NewSessionEstablished     next char "_"  -> real code
    #   WARNING_ScheduleRenegotiation   -> ..._RenegotiationFailed      next char "F"  -> real code
    #   WARNING_ScheduleRenegotiati     -> ..._ScheduleRenegotiation    next char "o"  -> TRUNCATION
    #   FAILED_EVPowerProfileViolatio   -> ..._EVPowerProfileViolation   next char "n"  -> TRUNCATION
    #
    # Both tokens are retained; neither is merged, and the truncated form keeps its own
    # node so a query on the verbatim token still resolves to something.
    #
    # Enumeration-column membership deliberately does NOT gate this: the corpus's OCR
    # truncations appear INSIDE the enumeration columns of tables 225 and 227, so a rule
    # conditioned on that would have declared nothing at all.
    all_codes = set(pm.response_codes)
    for code in sorted(all_codes):
        longer = sorted(c for c in all_codes
                        if c != code and c.startswith(code) and len(c) > len(code)
                        and c[len(code)].islower() and c[len(code)].isascii())
        if longer:
            pm.unresolved.append(UnresolvedRecord(
                kind="response_code_variant", verbatim=code,
                reason="truncated_variant_unresolved", related_tokens=longer,
                locator={"table_ids": pm.response_codes[code].table_ids},
                hint=(longer[0] if len(longer) == 1 else None)))

    pm.stats.setdefault("response_code_enumeration_column_count", len(enum_column_codes))
    pm.stats.setdefault("response_code_overview_tables",
                        [t["table_id"] for t in overview])


# ---------------------------------------------------------------------------
# Timers
# ---------------------------------------------------------------------------

def _caption_modes(caption: str, vocabulary: "SourceVocabulary") -> list[str]:
    """Modes named by a table caption, longest token first so ACDP never reads as AC."""
    return vocabulary.modes_in(caption)


def _build_timers(p1: Phase1Source, pm: ProtocolModel,
                  vocabulary: "SourceVocabulary") -> None:
    tables = sorted((t for t in p1.tables.values()
                     if TIMER_CAPTION_RE.search(str(t.get("caption") or ""))),
                    key=lambda t: t["table_id"])
    name_keys = frozenset({"name", "element name", "parameter name"})
    for t in tables:
        tid = t["table_id"]
        header_keys = [str(k) for k in (t.get("header_keys") or ())]
        ni = _column_index(header_keys, name_keys)
        if ni is None:
            pm.unresolved.append(UnresolvedRecord(
                kind="timer_table", verbatim=str(t.get("caption") or ""),
                reason="no_name_column_resolved", locator={"table_id": tid}))
            continue
        modes = _caption_modes(str(t.get("caption") or ""), vocabulary)
        msg_i = _column_index(header_keys, frozenset({"messagetype", "message type"}))
        val_i = next((i for i, k in enumerate(header_keys)
                      if re.search(r"value", str(k), re.IGNORECASE)), None)
        sem_i = _column_index(header_keys, SEMANTICS_KEYS | {"definition"})
        # Package C: the column is an actor column when its header names an actor the
        # FSM legend declares. The pair of literals that used to be here is gone.
        actor_cols = [(i, k, a) for i, k in enumerate(header_keys)
                      for a in vocabulary.actors_in(k)]
        last_name: Optional[str] = None
        for row in t.get("rows") or ():
            cells = [str(c) for c in (row.get("cells") or ())]
            cbh = row.get("cells_by_header") or {}

            def pick(idx: Optional[int]) -> str:
                if idx is None:
                    return ""
                k = header_keys[idx]
                return str(cbh[k]) if k in cbh else (cells[idx] if idx < len(cells) else "")

            raw = pick(ni).strip()
            if raw == header_keys[ni]:      # an in-band repeated header row
                continue
            if not raw and last_name:
                raw = last_name             # a continuation row under the same timer
            # The cell escape splits `V2G_EVCC_Msg_Timeout` from `(MessageType)`.
            # Removing the escape reproduces the exact spelling the other timer tables
            # use, so the collapse is mechanical, not a guess.
            raw = re.sub(r"\\n|\n|\r", "", raw).strip()
            m = TIMER_NAME_RE.match(raw)
            if not m or not _TIMERISH_RE.search(raw):
                if raw:
                    pm.unresolved.append(UnresolvedRecord(
                        kind="timer_row", verbatim=raw,
                        reason="name_cell_is_not_a_timer_identifier",
                        locator={"table_id": tid, "row_index": row.get("row_index")}))
                continue
            name = m.group("name")
            last_name = raw
            rec = pm.timers.get(name)
            if rec is None:
                rec = TimerRec(name=name, parameter=m.group("param"), name_verbatim=raw,
                               table_id=tid, row_index=int(row.get("row_index") or 0),
                               section_id=t.get("section_id"),
                               caption=str(t.get("caption") or ""), modes=list(modes),
                               value_text=pick(val_i) or None,
                               semantics_text=pick(sem_i) or None)
                pm.timers[name] = rec
            else:
                for mo in modes:
                    if mo not in rec.modes:
                        rec.modes.append(mo)
            for i, _k, actor in actor_cols:
                if pick(i).strip().lower() == "x" and actor not in rec.actor_roles:
                    rec.actor_roles.append(actor)
            msg = pick(msg_i).strip()
            if msg and msg in pm.messages:
                if msg not in rec.message_names:
                    rec.message_names.append(msg)
                pair = (msg, name, tid)
                if pair not in pm.message_timers:
                    pm.message_timers.append(pair)
    pm.stats.setdefault("timer_tables", [t["table_id"] for t in tables])


# ---------------------------------------------------------------------------
# Datatypes and enumerations (Package C — from the already-parsed `Type` column)
# ---------------------------------------------------------------------------

def _build_datatypes(pm: ProtocolModel) -> None:
    """One record per datatype NAME the source's Type column writes.

    No inference: the name, the ``complexType``/``simpleType`` word, the ``enumeration``
    word and the clause reference are all cells the document wrote. A name that already
    belongs to a complex type with its own semantics table is NOT duplicated — that
    record stays the owner and is recorded here as ``defined_by_semantics_table`` so the
    accounting still covers it.
    """
    for f in pm.fields:
        name = f.type_cell.type_name
        if not name:
            continue
        if name in pm.complex_types:
            continue                    # the semantics table already owns this name
        rec = pm.datatypes.get(name)
        if rec is None:
            rec = DatatypeRec(
                name=name, declared_kind=f.type_cell.declared_kind,
                is_enumeration=bool(f.type_cell.is_enumeration),
                owner_status=("enumeration_named_by_type_column"
                              if f.type_cell.is_enumeration else
                              "named_by_type_column"))
            pm.datatypes[name] = rec
        # A later row may be the one that declares the enumeration. Widening is
        # monotone and evidenced; nothing is ever narrowed away.
        if f.type_cell.is_enumeration and not rec.is_enumeration:
            rec.is_enumeration = True
            rec.owner_status = "enumeration_named_by_type_column"
        if f.type_cell.declared_kind != rec.declared_kind and \
                rec.declared_kind in ("unparsed", "none"):
            rec.declared_kind = f.type_cell.declared_kind
        for bucket, value in ((rec.clause_refs, f.type_cell.clause_ref),
                              (rec.annex_refs, f.type_cell.annex_ref),
                              (rec.attesting_rows, f.source_row_id),
                              (rec.attesting_tables, f.table_id),
                              (rec.verbatim_cells, f.type_cell.raw)):
            if value and value not in bucket:
                bucket.append(value)


# ---------------------------------------------------------------------------
# Actor roles
# ---------------------------------------------------------------------------

def _build_actors(pm: ProtocolModel, legend: Optional[dict[str, str]],
                  p1: Phase1Source) -> None:
    """Actor roles come from the FSM legend — the corpus's only authoritative actor
    vocabulary — corroborated by Phase 1's abbreviation records where present.

    Nothing else is minted. An actor invented from prose would be exactly the
    "LLM invents roles" failure this builder exists to avoid, and a deterministic prose
    scan has the same defect with a different mechanism.
    """
    if not legend:
        return
    expansions = {str(a.get("abbreviation")): str(a.get("expansion") or "")
                  for a in p1.abbreviations.values()}
    for key, value in sorted(legend.items()):
        nm = str(value).strip()
        if not nm:
            continue
        pm.actors[nm] = ActorRec(name=nm, source="fsm_legend", legend_key=key,
                                 expansion=expansions.get(nm) or None)


# ============================================================================
#  phase_2.p2core.applicability_resolve
# ============================================================================
# Candidate-based applicability resolution (deterministic, evidence-bearing).
#
# Given a set of candidate assignments for ONE dimension (each with a source + optional
# evidence + confidence), resolve to an effective value with an explicit resolution status.
# All candidates are preserved. Absence is UNKNOWN, never a value; a weak/LLM candidate is
# `inferred` and can never override explicit evidence; disagreeing explicit candidates are
# `conflict`.
#
# No LLM here — the LLM only *proposes* candidates upstream; this resolver arbitrates them.
# ----------------------------------------------------------------------------

# Precedence of candidate sources (higher = stronger). Explicit local/section/table beat
# inherited ancestor; FSM sits between; LLM is weakest and only ever 'inferred'.
_PRECEDENCE = {
    "local_text": 5, "section_title": 4, "linked_table": 4,
    "fsm": 3, "ancestor_title": 2, "llm": 1,
}
_EXPLICIT_SOURCES = {"local_text", "section_title", "linked_table"}


def _norm_value(v: Any) -> list[str]:
    if v is None:
        return []
    if isinstance(v, str):
        return [v] if v else []
    return sorted({str(x) for x in v if x})


def resolve_dimension(dimension: str,
                      candidates: list[dict[str, Any]]) -> C.ApplicabilityDimension:
    """Resolve one dimension from its candidates.

    candidate = {value: str|list, source: <APPLICABILITY_SOURCES>, evidence: [Evidence]?,
                 confidence: float?, not_applicable: bool?}
    """
    # Preserve every candidate verbatim (normalized value only).
    preserved = [{"value": _norm_value(c.get("value")), "source": c.get("source"),
                  "confidence": c.get("confidence"),
                  "not_applicable": bool(c.get("not_applicable"))}
                 for c in candidates]
    evidence: list[C.Evidence] = []
    for c in candidates:
        for e in (c.get("evidence") or []):
            evidence.append(e if isinstance(e, C.Evidence)
                            else C.Evidence(**e))

    # explicit not-applicable wins over inference (but not over an explicit value)
    na = [c for c in candidates if c.get("not_applicable") and c.get("source") in _EXPLICIT_SOURCES]

    valued = [c for c in candidates if _norm_value(c.get("value"))]
    if not valued and not na:
        return C.ApplicabilityDimension(
            dimension=dimension, value=[], resolution_status="unknown", effective_value=[],
            evidence=evidence, resolution_reason="no candidate", candidates=preserved)

    if na and not any(c.get("source") in _EXPLICIT_SOURCES and _norm_value(c.get("value"))
                      for c in candidates):
        return C.ApplicabilityDimension(
            dimension=dimension, value=[], resolution_status="not_applicable",
            effective_value=[], evidence=evidence,
            resolution_reason="explicit not-applicable", candidates=preserved)

    # rank by source precedence
    def prec(c):
        return _PRECEDENCE.get(c.get("source"), 0)

    top = max(prec(c) for c in valued)
    winners = [c for c in valued if prec(c) == top]
    winner_values = {tuple(_norm_value(c.get("value"))) for c in winners}

    # explicit-vs-explicit disagreement -> conflict (never silently pick one)
    if len(winner_values) > 1 and top >= _PRECEDENCE["ancestor_title"]:
        merged = sorted({v for c in winners for v in _norm_value(c.get("value"))})
        return C.ApplicabilityDimension(
            dimension=dimension, value=merged, resolution_status="conflict",
            effective_value=[], evidence=evidence,
            source_type=winners[0].get("source"),
            resolution_reason=f"{len(winner_values)} disagreeing candidates at precedence {top}",
            candidates=preserved)

    value = sorted(next(iter(winner_values)))
    src = winners[0].get("source")
    conf = winners[0].get("confidence")
    if src in _EXPLICIT_SOURCES:
        status = "explicit"
    elif src == "fsm":
        status = "effective"
    elif src == "ancestor_title":
        status = "inherited"
    else:  # llm (weakest) -> inferred, never explicit
        status = "inferred"
        if conf is None:
            conf = 0.5
    dim = C.ApplicabilityDimension(
        dimension=dimension, value=value, resolution_status=status, effective_value=value,
        evidence=evidence, source_type=src, confidence=conf,
        resolution_reason=f"resolved from {src}", candidates=preserved)
    return dim.validate()


# ============================================================================
#  phase_2.p2core.applicability_pass1
# ============================================================================
# Phase 2 Pass 1 — deterministic applicability candidates.
#
# The arbiter is `applicability_resolve.resolve_dimension`. This module's only job is to
# produce the CANDIDATES it arbitrates, from sources that STATE applicability rather than
# imply it.
#
# Package C changed what "state" means, on the evidence of the real corpus.
#
# **Before.** Five hand-written dicts mapped English words to canonical values
# (``"conductive" -> CONDUCTIVE``, ``"discharging" -> BPT``, ``"Dynamic" -> DYNAMIC``) and
# were matched against *free prose* — a requirement body, a figure description, a table's
# ``Semantics`` cell. ``local_text`` outranks every other source, so a descriptive
# sentence could overrule the record's own structural position. On the frozen 14,774-node
# graph that produced **238 dimension resolutions backed only by an English word**, and
# inspection found real false facts published at ``resolution_status="explicit"`` — an
# ACDP field tagged ``CONDUCTIVE`` because its prose says "the conductive connection", and
# clause 2's bibliography line "IETF RFC 8200, Internet Protocol, Version 6" tagged
# ``service_variant = Internet``. See ``source_vocabulary`` for the full record.
#
# **After.** Two rules, no word lists:
#
# 1. **The vocabulary is derived, never typed.** :class:`~.source_vocabulary.SourceVocabulary`
#    reads the mode tokens out of ``message_sequence_diagram/`` at build time.
# 2. **The matching surface must be structural** — FSM membership, a section title, an
#    ancestor title, a table caption, or the record's own source identifier. Free prose is
#    never matched. An identifier is segmented by identifier grammar
#    (``BPT_Dynamic_AC_CLReqControlMode`` -> ``AC``), which is parsing, not interpretation.
#
# Dimensions with no structural surface in this corpus — ``connection``,
# ``directionality``, ``control``, ``service_variant`` — are declared **``not_computed``**
# and handed to Pass 2 as open, evidence-linked candidates. ``not_computed`` is a distinct
# state from ``unknown`` on purpose:
#
#     unknown       Pass 1 evaluated this dimension and the source was silent.
#     not_computed  Pass 1 did not evaluate this dimension at all.
#
# Collapsing those two is how 723 requirements once looked ``COMMON``. Neither ever
# carries a value, and nothing here converts silence into ``COMMON``.
#
# **The ACDP -> DC family collapse is gone.** Pass 1 used to publish
# ``transfer_family = DC`` for anything in the ACDP FSM. No source in this repository says
# ACDP is a DC variant: the FSM file's own title is "ACDP message sequence diagram", and
# the legend names only actors. That collapse was unsourced domain knowledge and it stays
# removed.
#
# **And the mode is no longer published AS the transfer family (2026-07-31).** Package C's
# replacement — "carry the mode token the source actually wrote, on ``transfer_family``" —
# fixed the unsourced inference by making a different unsourced claim: that an FSM mode IS
# an energy-transfer family. Two files already in this repository disagree.
# ``contracts.APPLICABILITY_DIMENSION_DOMAIN`` lists ACDP under ``connection``, and
# ``prompting/contracts.APPLICABILITY_DIMENSION_VALUES`` has always enumerated
# ``transfer_family`` as AC/DC/WPT. Publishing ``transfer_family = ["ACDP"]`` therefore
# contradicted the repository's own declared domain and broke every downstream consumer
# that filters on it.
#
# The authority split is now explicit and is the point of this module:
#
#     mode             DETERMINISTIC. The FSM mode token, verbatim, open domain, derived
#                      from `message_sequence_diagram/`. Authoritative.
#     transfer_family  DECLARED DOMAIN (AC/DC/WPT). Published only for a mode token the
#                      domain admits. An ACDP record gets `not_computed` with the reason,
#                      plus a deferred candidate carrying the mode token and its evidence.
#
# A mode token outside the transfer-family domain is refused, never translated. Pass 2 may
# propose ``ACDP subset-of DC`` as an evidence-linked candidate; Pass 1 may not assume it.
# ----------------------------------------------------------------------------

# Dimension names come from the frozen `contracts.APPLICABILITY_DIMENSIONS`.
DIM_MODE = "mode"
DIM_TRANSFER_FAMILY = "transfer_family"
DIM_CONNECTION = "connection"
DIM_DIRECTIONALITY = "directionality"
DIM_CONTROL = "control"
DIM_SERVICE_VARIANT = "service_variant"

PASS1_DIMENSIONS = (DIM_MODE, DIM_TRANSFER_FAMILY, DIM_CONNECTION, DIM_DIRECTIONALITY,
                    DIM_CONTROL, DIM_SERVICE_VARIANT)

#: Dimensions Pass 1 computes, because the source states them structurally.
COMPUTED_DIMENSIONS = (DIM_MODE, DIM_TRANSFER_FAMILY)

#: Reason attached to a `transfer_family` that a mode token could not establish.
TRANSFER_FAMILY_REFUSED_REASON = (
    "the record's only structural applicability evidence is an FSM mode token that the "
    "declared transfer_family domain does not admit. An FSM mode is not an "
    "energy-transfer family and this pass does not translate one into the other; the "
    "token is published on the `mode` dimension, which is authoritative for it, and "
    "carried here as a deferred candidate with its evidence for Pass 2 to adjudicate.")

#: Dimensions Pass 1 declares `not_computed`, with the reason it is not guessing.
DEFERRED_DIMENSIONS: dict[str, str] = {
    DIM_CONNECTION:
        "no structural surface: the source never labels a record with a connection "
        "value. Package C removed the English cue list that produced 66 resolutions, "
        "several of them contradicting the record's own section. Deferred to Pass 2 as "
        "an evidence-linked candidate. See the module docstring for the corpus cases.",
    DIM_DIRECTIONALITY:
        "no structural surface: the value is stated in identifiers and prose, not in a "
        "source field. Package C removed the cue list. Deferred to Pass 2 as an "
        "evidence-linked candidate.",
    DIM_CONTROL:
        "no structural surface: the value is stated in identifiers and prose, not in a "
        "source field. Package C removed the cue list. Deferred to Pass 2.",
    DIM_SERVICE_VARIANT:
        "no structural surface: the hand-listed enum tokens matched free prose and "
        "mis-tagged a normative-references bibliography line as a service variant. "
        "Deferred to Pass 2 as an evidence-linked candidate.",
}

#: Structural surfaces a candidate may be matched against. Free prose is NOT one.
STRUCTURAL_SURFACES = ("fsm", "section_title", "linked_table", "ancestor_title",
                       "source_identifier")

# `source_identifier` carries local, explicit strength: an identifier the source wrote is
# as explicit as a caption. It is mapped onto the arbiter's existing `local_text` slot so
# the precedence table does not need a parallel vocabulary.
_IDENTIFIER_SOURCE = "local_text"


def _cand(value: list[str], source: str, evidence: Optional[C.Evidence] = None,
          not_applicable: bool = False) -> dict[str, Any]:
    return {"value": value, "source": source,
            "evidence": [evidence] if evidence else [],
            "not_applicable": not_applicable}


def _evidence(unit_id: str, source_type: str, quote: str,
              section_id: Optional[str] = None) -> Optional[C.Evidence]:
    quote = (quote or "").strip()
    if not quote or source_type not in C.SOURCE_EVIDENCE_TYPES:
        return None
    return C.Evidence(source_unit_id=unit_id, source_type=source_type,
                      quote=quote[:400], section_id=section_id,
                      extraction_method="deterministic")


def build_candidates(*, vocabulary: SourceVocabulary, unit_id: str,
                     source_identifier: Optional[str] = None,
                     section_title: Optional[str] = None,
                     ancestor_titles: Iterable[str] = (),
                     table_caption: Optional[str] = None,
                     fsm_modes: Iterable[str] = (),
                     section_id: Optional[str] = None,
                     ) -> dict[str, list[dict[str, Any]]]:
    """Assemble per-dimension candidates for one record. Silence yields no candidate.

    ``vocabulary`` is required: there is no default token list to fall back to, which is
    the point. Note the absent parameter — Package C removed ``local_text``. A caller
    that wants a prose body considered must take that to Pass 2.
    """
    if vocabulary is None:                      # pragma: no cover - programming error
        raise TypeError("build_candidates requires a SourceVocabulary; Pass 1 has no "
                        "hardcoded applicability vocabulary to fall back to")
    out: dict[str, list[dict[str, Any]]] = {d: [] for d in PASS1_DIMENSIONS}

    modes = [str(m) for m in fsm_modes if str(m)]
    if modes:
        # The mode token the source wrote, verbatim. No family collapse (see module doc).
        out[DIM_MODE].append(_cand(sorted(set(modes)), "fsm"))

    if source_identifier:
        hits = vocabulary.modes_in_identifier(source_identifier)
        if hits:
            out[DIM_MODE].append(_cand(
                hits, _IDENTIFIER_SOURCE,
                _evidence(unit_id, "table_cell", str(source_identifier), section_id)))

    for text, source, ev_type in ((section_title, "section_title", "block"),
                                  (table_caption, "linked_table", "table_cell")):
        if not text:
            continue
        hits = vocabulary.modes_in(text)
        if hits:
            out[DIM_MODE].append(
                _cand(hits, source, _evidence(unit_id, ev_type, str(text), section_id)))

    for title in ancestor_titles:
        if not title:
            continue
        hits = vocabulary.modes_in(title)
        if hits:
            out[DIM_MODE].append(_cand(hits, "ancestor_title"))

    # `transfer_family` carries NO candidates of its own. It is projected from the
    # RESOLVED `mode` in `resolve_all`, never arbitrated separately -- see
    # `project_transfer_family` for why filtering the raw candidates instead is wrong.
    return out


_EXPLICIT_STRENGTH_SOURCES = ("local_text", "section_title", "linked_table")


def project_transfer_family(mode: Optional[C.ApplicabilityDimension],
                            mode_candidates: Optional[list[dict[str, Any]]] = None
                            ) -> C.ApplicabilityDimension:
    """Derive ``transfer_family`` from the RESOLVED ``mode``, never from raw candidates.

    Filtering the raw candidates and re-arbitrating looks equivalent and is not. Measured
    on the real graph, it silently made three requirements WORSE: ``V2G20-4022/4023/4024``
    carry ACDP in their own identifier — their strongest evidence — and once ACDP was
    filtered out of that candidate, a weaker *ancestor-title* candidate won and published
    ``transfer_family = [AC, DC] inherited``. The record's own source says ACDP; the
    projection inherited the two families it is not. Deriving from the resolved dimension
    makes that unreachable: the projection can only ever narrow what ``mode`` decided, so
    a record can never acquire a family its own strongest evidence did not support.

    Every outcome is derived, and each carries its reason:

    ``mode`` valueless (unknown / not_computed)   -> the same valueless status
    ``mode`` in conflict                          -> conflict, no effective value
    ``mode`` resolved, no admitted token          -> ``not_computed`` + the refusal reason
    ``mode`` resolved, some admitted              -> ``mode``'s own status, narrowed
    """
    domain = C.dimension_domain(DIM_TRANSFER_FAMILY) or ()
    if mode is None:
        return C.ApplicabilityDimension(
            dimension=DIM_TRANSFER_FAMILY, resolution_status="unknown",
            resolution_reason="no `mode` dimension was resolved for this record").validate()

    admit = lambda vals: sorted({v for v in vals if v in domain})   # noqa: E731
    dropped = sorted({v for v in list(mode.value) + list(mode.effective_value)
                      if v not in domain})
    projected_from = (f"projected from `mode` (status={mode.resolution_status}, "
                      f"value={list(mode.effective_value or mode.value)})")

    if mode.resolution_status in C.APPLICABILITY_VALUELESS:
        return C.ApplicabilityDimension(
            dimension=DIM_TRANSFER_FAMILY, value=[],
            resolution_status=mode.resolution_status, effective_value=[], evidence=[],
            resolution_reason=f"{projected_from}; a dimension with no value projects none",
            candidates=[]).validate()

    if mode.resolution_status == "conflict":
        # The structural sources disagree about WHICH mode this record is. The narrowed
        # value set is kept so the disagreement stays inspectable, but no effective value
        # is published: "the only family-admissible token happens to agree with itself"
        # is not a resolution of a conflict, it is the conflict with a token removed.
        return C.ApplicabilityDimension(
            dimension=DIM_TRANSFER_FAMILY, value=admit(mode.value),
            resolution_status="conflict", effective_value=[], evidence=list(mode.evidence),
            source_type=mode.source_type,
            resolution_reason=(f"{projected_from}. The mode sources disagree, so no "
                               f"transfer family is published even though the admitted "
                               f"tokens {admit(mode.value)} do not themselves disagree; "
                               f"tokens outside the declared domain: {dropped}. "
                               f"Original mode reason: {mode.resolution_reason}"),
            candidates=list(mode.candidates)).validate()

    admitted = admit(mode.effective_value)
    if not admitted:
        return C.ApplicabilityDimension(
            dimension=DIM_TRANSFER_FAMILY, value=[], resolution_status="not_computed",
            effective_value=[], evidence=[],
            resolution_reason=f"{TRANSFER_FAMILY_REFUSED_REASON} Refused tokens: {dropped}.",
            candidates=[dict(c) for c in (mode_candidates or mode.candidates)]).validate()

    reason = f"{projected_from}, narrowed to the declared transfer_family domain"
    if dropped:
        reason += (f"; {dropped} published on `mode` only, because the declared domain "
                   f"does not admit them and this pass does not translate a mode into a "
                   f"family")
    return C.ApplicabilityDimension(
        dimension=DIM_TRANSFER_FAMILY, value=admit(mode.value) or admitted,
        resolution_status=mode.resolution_status, effective_value=admitted,
        evidence=list(mode.evidence), source_type=mode.source_type,
        confidence=mode.confidence, resolution_reason=reason,
        candidates=list(mode.candidates)).validate()


def resolve_all(candidates: dict[str, list[dict[str, Any]]]
                ) -> list[C.ApplicabilityDimension]:
    """Resolve every Pass-1 dimension.

    Computed dimensions go through the arbiter. Deferred dimensions are emitted as
    ``not_computed`` carrying their reason and never a value.

    One addition to the arbiter's own precedence rule: ``resolve_dimension`` only reports
    a conflict when two candidates at the SAME precedence disagree, and this builder emits
    at most one candidate per source — so a identifier-vs-section disagreement would
    otherwise be silently resolved in favour of the identifier and the "conflicting
    evidence" negative state would be unreachable. Here, two explicit-strength sources
    with DISJOINT value sets are promoted to ``conflict``: the values are preserved,
    ``effective_value`` is emptied, and Phase 2 refuses to adjudicate between its sources.
    """
    out: list[C.ApplicabilityDimension] = []
    mode_candidates = candidates.get(DIM_MODE) or []
    for dim in PASS1_DIMENSIONS:
        if dim in DEFERRED_DIMENSIONS:
            out.append(C.ApplicabilityDimension(
                dimension=dim, value=[], resolution_status="not_computed",
                effective_value=[], evidence=[],
                resolution_reason=DEFERRED_DIMENSIONS[dim], candidates=[]).validate())
            continue
        if dim == DIM_TRANSFER_FAMILY:
            resolved_mode = next((d for d in out if d.dimension == DIM_MODE), None)
            out.append(project_transfer_family(resolved_mode, mode_candidates))
            continue
        cands = candidates.get(dim) or []
        resolved = resolve_dimension(dim, cands)
        by_source: dict[str, set[str]] = {}
        for c in cands:
            src = str(c.get("source"))
            if src not in _EXPLICIT_STRENGTH_SOURCES:
                continue
            vals = {str(v) for v in (c.get("value") or [])}
            if vals:
                by_source.setdefault(src, set()).update(vals)
        if len(by_source) >= 2 and resolved.resolution_status != "conflict":
            sets = list(by_source.values())
            disjoint = any(not (a & b) for i, a in enumerate(sets)
                           for b in sets[i + 1:])
            if disjoint:
                merged = sorted({v for vs in sets for v in vs})
                resolved = C.ApplicabilityDimension(
                    dimension=dim, value=merged, resolution_status="conflict",
                    effective_value=[], evidence=resolved.evidence,
                    source_type="+".join(sorted(by_source)),
                    resolution_reason=(
                        "family_conflict: explicit-strength sources disagree with "
                        "disjoint values ("
                        + "; ".join(f"{k}={sorted(v)}" for k, v in sorted(by_source.items()))
                        + "). Phase 2 records both and refuses to adjudicate."),
                    candidates=resolved.candidates).validate()
        out.append(resolved)
    return out


def flat_facets(dims: Iterable[C.ApplicabilityDimension]) -> dict[str, Any]:
    """Flat, filter-friendly projection for Phase 3. Non-values stay empty."""
    dims = list(dims)
    out: dict[str, Any] = {}
    for d in dims:
        out[d.dimension] = list(d.effective_value)
        out[f"{d.dimension}_status"] = d.resolution_status
    # `modes` is the legacy flat field Phase 3/4 already read, and it always MEANT the
    # FSM mode. It is a projection of the `mode` dimension, never a separate authority —
    # and no longer a projection of `transfer_family`, which is a different question with
    # a narrower answer set. That distinction is the whole point of the 2026-07-31 split:
    # `modes` keeps carrying ACDP, `transfer_family` never does.
    out["modes"] = list(next((d.effective_value for d in dims
                              if d.dimension == DIM_MODE), []))
    resolved = [d for d in dims if d.resolution_status
                not in ("unknown", "not_applicable", "not_computed")]
    out["applicability_scope"] = (
        "CONFLICT" if any(d.resolution_status == "conflict" for d in dims) else
        "UNRESOLVED" if not resolved else
        "EXPLICIT" if any(d.resolution_status == "explicit" for d in resolved) else
        "EFFECTIVE" if any(d.resolution_status == "effective" for d in resolved) else
        "INHERITED")
    return out


# ============================================================================
#  phase_2.p2core.pass1_build
# ============================================================================
# Phase 2 Pass 1 — the deterministic entity/edge/stage builder.
#
# One function, ``build_pass1``, turns the two authoritative inputs into the complete
# deterministic graph, the stage/process layer, the retrieval projection and the relation
# coverage accounting. **No LLM is imported, constructed or called anywhere in this file or
# anything it imports.**
#
# Invariants this module enforces rather than assumes:
#
# * **Every emitted edge has both endpoints in the emitted node set.** Endpoint closure is
#   checked by ``NodeStore.add_edge`` at insertion time, so a dangling edge cannot reach the
#   output and then be discovered by a gate.
# * **``evcc_refs``/``secc_refs`` license exactly one attribution.**
#   ``GOVERNS(requirement -> transition)`` with an ``actor`` property. No ``SENT_BY`` or
#   ``RECEIVED_BY`` is derived from them.
# * **``PRECEDES`` comes from the state graph, never from transition ids.** Transition ``id``
#   is an enumeration; ordering derived from it would be fabricated.
# * **``routing_text`` stays empty in Pass 1.** It is the LLM view. A deterministic summary
#   written into it would make the Pass-1/Pass-2 ablation meaningless and would let a
#   paraphrase become the retrievable representation of normative content.
# * **Six negative states stay distinguishable.** ``phase2_relation_coverage.json`` records,
#   per (unit, relation), whether a candidate space was constructed — so "no edge" can mean
#   "not evaluated" rather than "does not exist".
# ----------------------------------------------------------------------------

PASS1_BUILDER_VERSION = "p2-pass1-1"

RETRIEVAL_ROLES = ("narrow_anchor", "broad_anchor", "evidence_only", "traversal_only")

# Phase 1 edge relation -> (Phase 2 relation, dst kind hint). Only citation/reference
# relations are carried; a Phase 1 containment edge is re-derived structurally instead so
# Phase 2 owns its own containment semantics.
PHASE1_CITATION_MAP = {
    "references_requirement": "CITES",
    "references_clause": "CITES",
    "references_table": "CITES",
    "references_figure": "CITES",
    "table_row_references_requirement": "CITES",
    "expands_to_definition": "EXPANDS_TO",
}


class Pass1BuildError(RuntimeError):
    pass


# ---------------------------------------------------------------------------
# Node / edge store with endpoint closure enforced at insertion
# ---------------------------------------------------------------------------

@dataclass
class NodeStore:
    nodes: dict[str, C.Node] = field(default_factory=dict)
    edges: dict[str, C.Edge] = field(default_factory=dict)
    rejected_edges: list[dict[str, Any]] = field(default_factory=list)

    def add_node(self, node: C.Node) -> C.Node:
        if node.node_id in self.nodes:
            return self.nodes[node.node_id]
        node.validate()
        self.nodes[node.node_id] = node
        return node

    def type_of(self, node_id: str) -> Optional[str]:
        n = self.nodes.get(node_id)
        return n.canonical_type if n else None

    def add_edge(self, src: str, relation: str, dst: str, *,
                 authority: str = "deterministic_derived",
                 support_status: str = "explicit",
                 validation_status: str = "accepted",
                 evidence: Optional[list[C.Evidence]] = None,
                 properties: Optional[dict[str, Any]] = None) -> Optional[C.Edge]:
        """Add an edge, or record WHY it was refused. Never emits a dangling endpoint."""
        st, dt = self.type_of(src), self.type_of(dst)
        if st is None or dt is None:
            self.rejected_edges.append({
                "src": src, "relation": relation, "dst": dst,
                "reason": "missing_endpoint_node",
                "missing": [x for x, t in ((src, st), (dst, dt)) if t is None]})
            return None
        try:
            R.check_endpoints(relation, st, dt)
        except R.RelationError as exc:
            self.rejected_edges.append({"src": src, "relation": relation, "dst": dst,
                                        "reason": "illegal_endpoint_types",
                                        "detail": str(exc)})
            return None
        traversal = R.traversal_class_of(relation)
        key = f"{src}|{relation}|{dst}"
        existing = self.edges.get(key)
        if existing is not None:
            for ev in (evidence or []):
                existing.add_evidence(ev)
            if properties:
                props = existing.lineage.setdefault("properties", {}) if existing.lineage \
                    else {}
                if existing.lineage is None:
                    existing.lineage = {"properties": props}
                _merge_properties(props, properties)
            return existing
        edge = C.Edge(src=src, relation=relation, dst=dst, authority=authority,
                      support_status=support_status, validation_status=validation_status,
                      traversal_class=traversal, evidence=list(evidence or []),
                      lineage={"builder": PASS1_BUILDER_VERSION,
                               "properties": dict(properties or {})})
        # A recall-bearing accepted edge needs >=1 evidence (contracts.Edge.validate).
        # Structural FSM/containment edges are not recall-bearing and legitimately have
        # none; anything recall-bearing without evidence is a bug, so surface it.
        try:
            edge.validate()
        except C.SchemaError as exc:
            self.rejected_edges.append({"src": src, "relation": relation, "dst": dst,
                                        "reason": "edge_contract_violation",
                                        "detail": str(exc)})
            return None
        self.edges[key] = edge
        return edge


def _merge_properties(target: dict[str, Any], incoming: dict[str, Any]) -> None:
    for k, v in incoming.items():
        if isinstance(v, list):
            cur = target.setdefault(k, [])
            for item in v:
                if item not in cur:
                    cur.append(item)
        else:
            target.setdefault(k, v)


# ---------------------------------------------------------------------------
# Text views
# ---------------------------------------------------------------------------

def _lexical(*parts: Any) -> str:
    """Canonical name + attested aliases + ids, space-joined and de-duplicated."""
    seen: list[str] = []
    for p in parts:
        for item in (p if isinstance(p, (list, tuple, set)) else [p]):
            s = str(item or "").strip()
            if s and s not in seen:
                seen.append(s)
    return " ".join(seen)


def _render_table(table: dict[str, Any], max_rows: int = 40) -> tuple[str, int, int]:
    """Verbatim caption + resolved header + rows as ``header: value`` pairs.

    Phase 1's narrative ``summary`` is deliberately EXCLUDED: it is a paraphrase, and
    putting it in ``source_text`` would let a derived sentence back a citation.
    """
    lines = [str(table.get("caption") or "")]
    keys = [str(k) for k in (table.get("header_keys") or ())]
    if keys:
        lines.append("HEADER: " + " | ".join(keys))
    rows = table.get("rows") or []
    for row in rows[:max_rows]:
        cbh = row.get("cells_by_header") or {}
        if cbh:
            lines.append("; ".join(f"{k}: {v}" for k, v in cbh.items()))
        else:
            lines.append(" | ".join(str(c) for c in (row.get("cells") or ())))
    return "\n".join(l for l in lines if l), len(rows), min(len(rows), max_rows)


# ---------------------------------------------------------------------------
# Stage / process records
# ---------------------------------------------------------------------------

@dataclass
class StageCard:
    stage_id: str
    mode: str
    fsm_id: str
    state_id: str
    state_label: str
    message_ids: list[str] = field(default_factory=list)
    field_ids: list[str] = field(default_factory=list)
    response_code_ids: list[str] = field(default_factory=list)
    entry_transition_ids: list[str] = field(default_factory=list)
    exit_transition_ids: list[str] = field(default_factory=list)
    governing_requirement_ids: list[str] = field(default_factory=list)
    governing_requirements_by_actor: dict[str, list[str]] = field(default_factory=dict)
    actor_roles: list[str] = field(default_factory=list)
    timer_ids: list[str] = field(default_factory=list)
    predecessor_stage_ids: list[str] = field(default_factory=list)
    successor_stage_ids: list[str] = field(default_factory=list)
    self_loop_transition_ids: list[str] = field(default_factory=list)
    branch_transition_ids: list[str] = field(default_factory=list)
    parallel_features: list[dict[str, Any]] = field(default_factory=list)
    is_entry: bool = False
    is_exit: bool = False
    applicability: dict[str, Any] = field(default_factory=dict)
    evidence: list[dict[str, Any]] = field(default_factory=list)
    coverage_gaps: list[str] = field(default_factory=list)
    # Pass-2 (F8) narrative slots. Explicitly not_evaluated, never a deterministic stub.
    summary: Optional[str] = None
    purpose: Optional[str] = None
    normal_path: Optional[str] = None
    error_paths: list[str] = field(default_factory=list)
    guards: list[str] = field(default_factory=list)
    actions: list[str] = field(default_factory=list)
    entry_conditions: list[str] = field(default_factory=list)
    exit_conditions: list[str] = field(default_factory=list)
    narrative_status: str = "not_evaluated"
    authority: str = "derived_model_abstraction"

    def to_dict(self) -> dict[str, Any]:
        d = dict(self.__dict__)
        d["process_text"] = self.process_text()
        return d

    def process_text(self) -> str:
        """A deterministic rendering of the card's structure. Not a narrative."""
        lines = [
            f"Stage {self.state_label} in the {self.mode} charging process "
            f"({self.fsm_id}).",
            f"State: {self.state_id}.",
            f"Messages: {', '.join(self.message_ids) or 'none resolved'}.",
            f"Actors with governing requirements: "
            f"{', '.join(self.actor_roles) or 'none resolved'}.",
            f"Entry transitions: {len(self.entry_transition_ids)}; "
            f"exit transitions: {len(self.exit_transition_ids)}; "
            f"self-loops: {len(self.self_loop_transition_ids)}; "
            f"branching exits: {len(self.branch_transition_ids)}.",
            f"Governing requirements: {len(self.governing_requirement_ids)}.",
            f"Response codes reachable via its messages: {len(self.response_code_ids)}.",
            f"Timers named for its messages: {', '.join(self.timer_ids) or 'none'}.",
            f"Predecessor stages: {', '.join(self.predecessor_stage_ids) or 'none'}.",
            f"Successor stages: {', '.join(self.successor_stage_ids) or 'none'}.",
        ]
        if self.parallel_features:
            lines.append("Optional parallel features that may start after this stage: "
                         + ", ".join(p["label"] for p in self.parallel_features) + ".")
        if self.is_entry:
            lines.append("This is the FSM entry stage.")
        if self.is_exit:
            lines.append("This is the FSM exit stage.")
        if self.coverage_gaps:
            lines.append("Declared coverage gaps: " + "; ".join(self.coverage_gaps) + ".")
        return "\n".join(lines)


@dataclass
class ModeRouteRecord:
    """One FSM's state-graph route, or the derived cross-mode label set.

    Package C renamed this from ``ProcessRecord``. The record never held a *process* in
    any semantic sense — it holds the topology of one ``message_sequence_diagram/`` file
    (or, for the cross-cutting record, the set of state labels two or more files share).
    Calling that a "process" reserved the one word Package F needs for behaviour that is
    actually extracted from the specification text, and invited consumers to read
    ``process:AC`` as "the AC charging process" when it is "the AC sequence diagram's
    state graph".

    ``sequence_order`` replaces ``topological_order`` and is **empty for a record that
    has no sequence**. The cross-cutting record used to publish
    ``topological_order = sorted(stage_ids)`` — a lexical sort across four different
    FSMs, presented in ``route_text`` as ``A -> B -> C``. Nothing in the source orders
    states across modes, so that string asserted a protocol order the corpus never
    states. It is now ``order_status = "not_a_sequence"`` and the membership is
    published as an unordered set.
    """
    route_id: str
    mode: str
    fsm_id: str
    title: str
    stage_ids: list[str] = field(default_factory=list)
    entry_stage: Optional[str] = None
    exit_stage: Optional[str] = None
    actors: list[str] = field(default_factory=list)
    applicability: dict[str, Any] = field(default_factory=dict)
    sequence_order: list[str] = field(default_factory=list)
    order_status: str = "topological"
    provenance: dict[str, Any] = field(default_factory=dict)
    authority: str = "derived_model_abstraction"
    kind: str = "primary"
    shared_labels: list[str] = field(default_factory=list)
    coverage_gaps: list[str] = field(default_factory=list)

    #: Order statuses that describe a real per-FSM sequence.
    SEQUENCED = ("topological", "breadth_first_from_entry_cycles_present")

    @property
    def is_sequenced(self) -> bool:
        return self.order_status in self.SEQUENCED

    def route_text(self) -> str:
        lines = [f"{self.title} ({self.fsm_id}), mode {self.mode}."]
        if self.is_sequenced and self.sequence_order:
            lines.append(f"Stages ({len(self.stage_ids)}), in transition-topology order: "
                         + " -> ".join(s.split(":")[-1] for s in self.sequence_order)
                         + ".")
        else:
            lines.append(
                f"Stages ({len(self.stage_ids)}), as an UNORDERED set: "
                + ", ".join(sorted(s.split(":")[-1] for s in self.stage_ids))
                + ". The source states no ordering across these stages, so none is "
                  "published.")
        if self.entry_stage:
            lines.append(f"Entry stage: {self.entry_stage}.")
        if self.exit_stage:
            lines.append(f"Exit stage: {self.exit_stage}.")
        if self.actors:
            lines.append("Actors: " + ", ".join(self.actors) + ".")
        if self.shared_labels:
            lines.append("State labels shared with at least one other mode: "
                         + ", ".join(self.shared_labels) + ".")
        if self.coverage_gaps:
            lines.append("Declared coverage gaps: " + "; ".join(self.coverage_gaps) + ".")
        lines.append("This record is a derived model abstraction over FSM topology. It "
                     "is not ISO text and may not be cited as normative.")
        return "\n".join(lines)

    def to_dict(self) -> dict[str, Any]:
        d = {k: v for k, v in self.__dict__.items()}
        d["route_text"] = self.route_text()
        return d


# ---------------------------------------------------------------------------
# Result
# ---------------------------------------------------------------------------

@dataclass
class Pass1Result:
    store: NodeStore
    protocol: ProtocolModel
    stages: list[StageCard] = field(default_factory=list)
    mode_routes: list[ModeRouteRecord] = field(default_factory=list)
    vocabulary: Optional[SourceVocabulary] = None
    chains: list[dict[str, Any]] = field(default_factory=list)
    retrieval_units: list[dict[str, Any]] = field(default_factory=list)
    coverage: dict[str, Any] = field(default_factory=dict)
    unresolved: list[dict[str, Any]] = field(default_factory=list)
    stats: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# The builder
# ---------------------------------------------------------------------------

def build_pass1(p1: Phase1Source, fsm_docs: dict[str, FsmDoc]) -> Pass1Result:
    if not fsm_docs:
        raise Pass1BuildError(
            "build_pass1 called with no FSM documents. The FSM input is mandatory; a "
            "Phase 2 graph with zero states must never be produced silently.")
    store = NodeStore()
    lineage = p1.lineage()
    legend = next(iter(fsm_docs.values())).legend
    # Package C: every mode token and actor name Pass 1 uses is derived HERE, from the
    # FSM files, and passed down. No module below this line owns an ISO word list.
    vocab = SourceVocabulary.from_fsm_docs(fsm_docs)
    pm = build_protocol_model(p1, legend, vocabulary=vocab)
    res = Pass1Result(store=store, protocol=pm, vocabulary=vocab)
    res.unresolved.extend(u.to_dict() for u in pm.unresolved)

    _emit_sections(p1, store, lineage)
    _emit_requirements(p1, store, lineage, vocab)
    _emit_terms(p1, store, lineage)
    _emit_tables_figures_blocks(p1, store, lineage, vocab)
    _emit_protocol_entities(p1, pm, store, lineage, vocab, res)
    fsm_state_index, transition_index = _emit_fsm(p1, fsm_docs, store, lineage)
    governance = _emit_fsm_governance(fsm_docs, p1, store, res)
    _emit_phase1_citations(p1, store)
    mention_count = _emit_mentions(pm, fsm_docs, store)
    direction_counts = _emit_actor_direction(p1, pm, store, vocab)
    deferred_applicability = _emit_deferred_applicability_candidates(p1, store, vocab, res)
    stages, routes = _emit_stages_and_mode_routes(
        p1, pm, fsm_docs, store, governance, fsm_state_index, transition_index, res,
        vocab)
    res.stages, res.mode_routes = stages, routes
    res.chains = _build_chains(store, stages, pm)
    res.retrieval_units = _project_retrieval_units(store, stages, routes)
    res.coverage = _build_coverage(store, pm, fsm_docs, governance, res)
    res.stats = _build_stats(store, pm, fsm_docs, stages, routes, res)
    res.stats["source_vocabulary"] = vocab.to_dict()
    # Set AFTER `_build_stats`, which replaces `res.stats` wholesale.
    res.stats["fsm_refs_total"] = governance["total_distinct_tokens"]
    res.stats["fsm_refs_resolved_distinct"] = governance["resolved_distinct_tokens"]
    res.stats["grounded_mention_edges"] = mention_count
    res.stats["actor_direction"] = direction_counts
    res.stats["deferred_applicability_candidates"] = deferred_applicability
    return res


# --- sections ---------------------------------------------------------------

def _emit_sections(p1: Phase1Source, store: NodeStore, lineage: dict) -> None:
    for sid, sec in sorted(p1.sections.items()):
        title = str(sec.get("title") or "")
        clause = str(sec.get("clause_path") or sec.get("clause_id") or "")
        node = C.Node(
            node_id=sid, canonical_type="section", name=title or clause,
            authority="source",
            source_text=title or None,
            lexical_text=_lexical(sec.get("clause_id"), clause, title),
            exact_terms=[t for t in (sec.get("clause_id"), clause) if t],
            metadata_facets={
                "section_id": sid, "section_title": title, "clause_path": clause,
                "clause_id": sec.get("clause_id"), "level": sec.get("level"),
                "parent_clause_id": sec.get("parent_clause_id"),
                "ancestor_clause_ids": sec.get("ancestor_clause_ids") or [],
                "ancestor_path": sec.get("ancestor_path"),
                "discourse_role": "heading",
                "source_artifact_id": sid, "source_artifact_kind": "phase1_section",
                "retrieval_role": "traversal_only", "authority": "source",
            },
            provenance=C.Provenance(source_ids=[sid], section_id=sid, clause_path=clause,
                                    source_digest=lineage["phase1_source_digest"]),
            lineage=dict(lineage))
        store.add_node(node)
    for sid, sec in sorted(p1.sections.items()):
        parent = sec.get("parent_clause_id")
        if parent:
            store.add_edge(sid, "DEFINED_IN", f"section:{parent}")


# --- requirements -----------------------------------------------------------

def _emit_requirements(p1: Phase1Source, store: NodeStore, lineage: dict,
                       vocab: SourceVocabulary) -> None:
    for rid, req in sorted(p1.requirements.items()):
        nid = f"requirement:{rid}"
        body = p1.requirement_body(rid)
        section_id = req.get("section_id")
        clause = p1.clause_path(section_id)
        title = p1.section_title(section_id)
        dims = resolve_all(build_candidates(
            vocabulary=vocab, unit_id=nid, section_title=title,
            ancestor_titles=[p1.section_title(a) for a in
                             p1.ancestor_section_ids(section_id)],
            section_id=section_id))
        facets = flat_facets(dims)
        node = C.Node(
            node_id=nid, canonical_type="requirement", name=rid,
            authority="source",
            validation_status=("accepted" if req.get("role_status") == "defined"
                               else "unresolved"),
            conflict_status=("conflict" if req.get("ownership_status") == "unresolved"
                             else "none"),
            source_text=body or None,
            lexical_text=_lexical(rid),
            exact_terms=[rid],
            applicability=dims,
            metadata_facets={
                **facets,
                "requirement_id": rid,
                "role_status": req.get("role_status"),
                "ownership_status": req.get("ownership_status"),
                "section_id": section_id, "section_title": title, "clause_path": clause,
                "section_source": req.get("section_source"),
                "section_association_rule": req.get("section_association_rule"),
                "discourse_role": "normative",
                "source_artifact_id": req.get("source_artifact_id"),
                "source_artifact_kind": req.get("source_artifact_kind"),
                "normative_completeness": req.get("normative_completeness"),
                "segment_block_ids": req.get("segment_block_ids") or [],
                "retrieval_role": "narrow_anchor", "authority": "source",
                "has_phase1_body": bool(body),
            },
            provenance=C.Provenance(
                source_ids=list(req.get("segment_block_ids") or []) or [nid],
                section_id=section_id, clause_path=clause,
                source_digest=lineage["phase1_source_digest"]),
            lineage=dict(lineage))
        store.add_node(node)
    for rid, req in sorted(p1.requirements.items()):
        sid = req.get("section_id")
        if sid and sid in store.nodes:
            store.add_edge(f"requirement:{rid}", "DEFINED_IN", sid)


# --- definitions and abbreviations -----------------------------------------

def _emit_terms(p1: Phase1Source, store: NodeStore, lineage: dict) -> None:
    for key, d in sorted(p1.definitions.items()):
        nid = str(d.get("node_id") or f"definition:{d.get('clause_id')}")
        definiens = str(d.get("definiens") or "")
        term = str(d.get("term") or "")
        section_id = d.get("section_id")
        store.add_node(C.Node(
            node_id=nid, canonical_type="definition", name=term,
            aliases=[str(a) for a in (d.get("aliases") or [])],
            authority="source",
            validation_status=("accepted" if d.get("definition_status") in (None, "ok")
                               else "unresolved"),
            source_text=definiens or term or None,
            lexical_text=_lexical(term, d.get("aliases") or [], d.get("clause_id")),
            exact_terms=[t for t in [term, str(d.get("clause_id") or "")] if t]
            + [str(a) for a in (d.get("aliases") or [])],
            metadata_facets={
                "term": term, "clause_id": d.get("clause_id"),
                "term_status": d.get("term_status"),
                "definiens_status": d.get("definiens_status"),
                "definition_status": d.get("definition_status"),
                "entry_boundary_status": d.get("entry_boundary_status"),
                "section_id": section_id, "clause_path": p1.clause_path(section_id),
                "section_title": p1.section_title(section_id),
                "discourse_role": "normative",
                "source_artifact_id": nid, "source_artifact_kind": "phase1_definition",
                "retrieval_role": "narrow_anchor", "authority": "source"},
            provenance=C.Provenance(source_ids=[nid], section_id=section_id,
                                    clause_path=p1.clause_path(section_id),
                                    source_digest=lineage["phase1_source_digest"]),
            lineage=dict(lineage)))
    for key, a in sorted(p1.abbreviations.items()):
        nid = str(a.get("node_id") or f"abbreviation:{a.get('abbreviation')}")
        term = str(a.get("abbreviation") or "")
        expansion = str(a.get("expansion") or "")
        section_id = a.get("section_id")
        store.add_node(C.Node(
            node_id=nid, canonical_type="abbreviation", name=term,
            authority="source",
            validation_status=("accepted" if a.get("link_status") != "ambiguous"
                               else "unresolved"),
            source_text=expansion or None,
            lexical_text=_lexical(term, expansion),
            exact_terms=[term] if term else [],
            metadata_facets={
                "abbreviation": term, "expansion": expansion,
                "link_status": a.get("link_status"),
                "candidate_definition_ids": a.get("candidate_definition_ids") or [],
                "section_id": section_id, "clause_path": p1.clause_path(section_id),
                "discourse_role": "normative",
                "source_artifact_id": nid, "source_artifact_kind": "phase1_abbreviation",
                "retrieval_role": "traversal_only", "authority": "source"},
            provenance=C.Provenance(source_ids=[nid], section_id=section_id,
                                    source_digest=lineage["phase1_source_digest"]),
            lineage=dict(lineage)))
    for key, a in sorted(p1.abbreviations.items()):
        nid = str(a.get("node_id") or "")
        target = a.get("defines_definition_id")
        if nid and target:
            store.add_edge(nid, "EXPANDS_TO", str(target), evidence=[C.Evidence(
                source_unit_id=nid, source_type="abbreviation",
                quote=str(a.get("expansion") or a.get("abbreviation") or ""),
                extraction_method="deterministic")])
        sid = a.get("section_id")
        if nid and sid in store.nodes:
            store.add_edge(nid, "DEFINED_IN", sid)
    for key, d in sorted(p1.definitions.items()):
        nid = str(d.get("node_id") or "")
        sid = d.get("section_id")
        if nid and sid in store.nodes:
            store.add_edge(nid, "DEFINED_IN", sid)


# --- tables, rows, figures, blocks, text units -----------------------------

def _emit_tables_figures_blocks(p1: Phase1Source, store: NodeStore,
                                lineage: dict, vocab: SourceVocabulary) -> None:
    for tid, t in sorted(p1.tables.items()):
        caption = str(t.get("caption") or "")
        section_id = t.get("section_id")
        rendered, total_rows, shown = _render_table(t)
        dims = resolve_all(build_candidates(
            vocabulary=vocab, unit_id=tid, table_caption=caption,
            section_title=p1.section_title(section_id),
            ancestor_titles=[p1.section_title(a)
                             for a in p1.ancestor_section_ids(section_id)],
            section_id=section_id))
        store.add_node(C.Node(
            node_id=tid, canonical_type="table", name=caption,
            authority="source", source_text=rendered or caption or None,
            lexical_text=_lexical(t.get("caption_number"), caption),
            exact_terms=[str(t.get("caption_number") or "")] if t.get("caption_number") else [],
            applicability=dims,
            metadata_facets={
                **flat_facets(dims),
                "caption": caption, "caption_number": t.get("caption_number"),
                "header_keys": t.get("header_keys") or [],
                "header_resolution_status": t.get("header_resolution_status"),
                "row_count": total_rows, "rows_rendered_in_source_text": shown,
                "merge_status": t.get("merge_status"),
                "section_id": section_id, "clause_path": p1.clause_path(section_id),
                "section_title": p1.section_title(section_id),
                "discourse_role": "table",
                "source_artifact_id": tid, "source_artifact_kind": "phase1_table",
                "retrieval_role": "narrow_anchor", "authority": "source",
                "phase1_narrative_summary_excluded_from_source_text": True},
            provenance=C.Provenance(source_ids=list(t.get("source_block_ids") or [tid]),
                                    section_id=section_id,
                                    clause_path=p1.clause_path(section_id),
                                    source_digest=lineage["phase1_source_digest"]),
            lineage=dict(lineage)))
        for row in t.get("rows") or ():
            rid = f"{tid}:row:{row.get('row_index')}"
            cells = [str(c) for c in (row.get("cells") or ())]
            cbh = row.get("cells_by_header") or {}
            body = ("; ".join(f"{k}: {v}" for k, v in cbh.items()) if cbh
                    else " | ".join(cells))
            store.add_node(C.Node(
                node_id=rid, canonical_type="table_row", name=rid,
                authority="source", source_text=body or None,
                lexical_text=_lexical(*cells[:2]),
                metadata_facets={
                    "table_id": tid, "row_index": row.get("row_index"),
                    "row_role": row.get("row_role"),
                    "row_role_reason": row.get("row_role_reason"),
                    "header_resolution_status": row.get("header_resolution_status"),
                    "cells_by_header": cbh, "cells": cells,
                    "section_id": section_id, "clause_path": p1.clause_path(section_id),
                    "discourse_role": "table",
                    "source_artifact_id": rid, "source_artifact_kind": "phase1_table_row",
                    "retrieval_role": "evidence_only", "authority": "source"},
                provenance=C.Provenance(
                    source_ids=[str(row.get("source_block_id") or tid)],
                    section_id=section_id,
                    source_digest=lineage["phase1_source_digest"]),
                lineage=dict(lineage)))
        if section_id in store.nodes:
            store.add_edge(tid, "DEFINED_IN", section_id)

    for fid, f in sorted(p1.figures.items()):
        caption = str(f.get("caption") or "")
        desc = str(f.get("detailed_description") or "")
        section_id = f.get("section_id")
        # The caption is source structure; `detailed_description` is a GENERATED
        # description (Package E §5.12 says so explicitly) and can never be an
        # applicability surface.
        dims = resolve_all(build_candidates(
            vocabulary=vocab, unit_id=fid, table_caption=caption,
            section_title=p1.section_title(section_id),
            ancestor_titles=[p1.section_title(a)
                             for a in p1.ancestor_section_ids(section_id)],
            section_id=section_id))
        store.add_node(C.Node(
            node_id=fid, canonical_type="figure", name=caption,
            authority="source", source_text=(desc or caption) or None,
            lexical_text=_lexical(f.get("caption_number"), caption),
            exact_terms=[str(f.get("caption_number") or "")] if f.get("caption_number") else [],
            applicability=dims,
            metadata_facets={
                **flat_facets(dims),
                "caption": caption, "caption_number": f.get("caption_number"),
                "section_id": section_id, "clause_path": p1.clause_path(section_id),
                "section_title": p1.section_title(section_id),
                "discourse_role": "caption",
                "source_artifact_id": fid, "source_artifact_kind": "phase1_figure",
                "retrieval_role": "narrow_anchor", "authority": "source",
                "phase1_short_summary_excluded_from_source_text": True},
            provenance=C.Provenance(source_ids=list(f.get("source_block_ids") or [fid]),
                                    section_id=section_id,
                                    clause_path=p1.clause_path(section_id),
                                    source_digest=lineage["phase1_source_digest"]),
            lineage=dict(lineage)))
        if section_id in store.nodes:
            store.add_edge(fid, "DEFINED_IN", section_id)

    for bid, b in sorted(p1.blocks.items()):
        is_ev = p1.block_is_evidence(bid)
        text = str(b.get("text") or "")
        section_id = b.get("section_id")
        store.add_node(C.Node(
            node_id=bid, canonical_type="block", name=bid,
            authority="source",
            # A non-evidence block is retained losslessly but must never be quoted,
            # cited, retrieved or embedded, so it carries NO source_text.
            source_text=(text or None) if is_ev else None,
            lexical_text=("" if is_ev else "publication_furniture"),
            metadata_facets={
                "discourse_role": b.get("discourse_role"),
                "is_semantic_evidence": b.get("is_semantic_evidence"),
                "section_id": section_id, "clause_path": p1.clause_path(section_id),
                "source_artifact_id": bid, "source_artifact_kind": "phase1_block",
                "retrieval_role": "evidence_only", "authority": "source",
                "citable": bool(is_ev)},
            provenance=C.Provenance(source_ids=[bid], section_id=section_id,
                                    source_digest=lineage["phase1_source_digest"]),
            lineage=dict(lineage)))

    for tuid, tu in sorted(p1.source_units.items()):
        section_id = tu.get("section_id")
        text = str(tu.get("text") or tu.get("clean_text") or "")
        dims = resolve_all(build_candidates(
            vocabulary=vocab, unit_id=tuid, section_title=tu.get("section_title"),
            ancestor_titles=[p1.section_title(a)
                             for a in p1.ancestor_section_ids(section_id)],
            section_id=section_id))
        store.add_node(C.Node(
            node_id=tuid, canonical_type="source_unit", name=tuid,
            authority="source", source_text=text or None,
            lexical_text="",
            applicability=dims,
            metadata_facets={
                **flat_facets(dims),
                "section_id": section_id, "section_title": tu.get("section_title"),
                "clause_path": tu.get("clause_path"),
                "block_ids": tu.get("block_ids") or [],
                "defines_requirements": tu.get("defines_requirements") or [],
                "requirement_refs": tu.get("requirement_refs") or [],
                # PACKAGE F CORRECTION (2026-07-31). This was the LITERAL "normative" on
                # every source-unit node, and it was wrong for all 1,033 of them.
                #
                # The literal was defensible when this layer was `text_units.jsonl`: a text
                # unit was a character-budget chunk of running prose with no discourse role
                # of its own, and "normative" was a rough retrieval hint. Package D replaced
                # that layer with `source_units.jsonl`, whose DEFINING property is that
                # every unit carries exactly ONE discourse role — and the literal was not
                # updated with it. Measured on this corpus: 543 note, 397 ordinary_prose,
                # 73 definition_entry, 16 example and 4 note_unresolved units all published
                # `discourse_role = "normative"`. Not one of them is normative.
                #
                # This is not cosmetic. Phase 1's frozen invariant is that informative and
                # normative text are DISJOINT populations, and that only `normative` blocks
                # belong to a requirement body — Pass 2 spent a whole pass establishing it
                # (5 evidenced NOTE continuations out of 68 candidates, 4 declared
                # unresolved). A consumer reading this facet sees that invariant violated
                # on every row of the layer. Package F depends on it directly:
                # `open_semantics.ROLE_AUTHORITY` maps the role to an authority class, and
                # the entire non-normativity enforcement for the NOTE and EXAMPLE families
                # is that mapping.
                #
                # The value now comes from the canonical layer. `discourse_role` is a
                # frozen `phase1-v4` field on every source unit, so this is a COPY, not a
                # second derivation, and there is no second opinion left to drift.
                "discourse_role": tu.get("discourse_role"),
                "is_semantic_evidence": tu.get("is_semantic_evidence", True),
                "citable": tu.get("citable", True),
                "source_artifact_id": tuid, "source_artifact_kind": "phase1_source_unit",
                "retrieval_role": "narrow_anchor", "authority": "source"},
            provenance=C.Provenance(source_ids=list(tu.get("block_ids") or [tuid]),
                                    section_id=section_id,
                                    clause_path=tu.get("clause_path"),
                                    source_digest=lineage["phase1_source_digest"]),
            lineage=dict(lineage)))


# --- protocol entities ------------------------------------------------------

def _emit_protocol_entities(p1: Phase1Source, pm: ProtocolModel, store: NodeStore,
                            lineage: dict, vocab: SourceVocabulary,
                            res: "Pass1Result") -> None:
    def dims_for(unit_id: str, *, caption: Optional[str] = None,
                 identifier: str = "", section_id: Optional[str] = None):
        """Package C: `identifier` replaced the free-prose `local` semantics cell.

        A source identifier (`BPT_Dynamic_AC_CLReqControlMode`) states the mode by its
        own grammar. A `Semantics` sentence only describes it, and matching English in
        that sentence is what tagged an ACDP field CONDUCTIVE.
        """
        return resolve_all(build_candidates(
            vocabulary=vocab, unit_id=unit_id, table_caption=caption,
            source_identifier=identifier,
            section_title=p1.section_title(section_id),
            ancestor_titles=[p1.section_title(a)
                             for a in p1.ancestor_section_ids(section_id)],
            section_id=section_id))

    # messages
    for name, m in sorted(pm.messages.items()):
        dims = dims_for(m.node_id, caption=m.caption, section_id=m.section_id)
        store.add_node(C.Node(
            node_id=m.node_id, canonical_type="message", name=name,
            aliases=list(m.aliases), authority="source",
            source_text=None,
            lexical_text=_lexical(name, m.aliases, m.stem),
            exact_terms=[name],
            applicability=dims,
            metadata_facets={
                **flat_facets(dims),
                "message_name": name, "stem": m.stem, "direction": m.direction,
                "table_ids": list(m.table_ids), "owner_status": m.owner_status,
                "section_id": m.section_id, "clause_path": p1.clause_path(m.section_id),
                "section_title": p1.section_title(m.section_id),
                "discourse_role": "table",
                "source_artifact_id": m.table_ids[0] if m.table_ids else None,
                "source_artifact_kind": "phase1_table_caption",
                "retrieval_role": "narrow_anchor", "authority": "source"},
            provenance=C.Provenance(source_ids=list(m.table_ids),
                                    section_id=m.section_id,
                                    clause_path=p1.clause_path(m.section_id),
                                    source_digest=lineage["phase1_source_digest"]),
            lineage=dict(lineage)))
    # complex types
    for name, ct in sorted(pm.complex_types.items()):
        dims = dims_for(ct.node_id, caption=ct.caption, section_id=ct.section_id)
        store.add_node(C.Node(
            node_id=ct.node_id, canonical_type="complex_type", name=name,
            authority="source",
            source_text=str(ct.caption or "") or None,
            lexical_text=_lexical(name),
            exact_terms=[name],
            applicability=dims,
            metadata_facets={
                **flat_facets(dims),
                "type_name": name, "table_ids": list(ct.table_ids),
                "owner_status": ct.owner_status, "semantic_class": ct.semantic_class,
                "section_id": ct.section_id, "clause_path": p1.clause_path(ct.section_id),
                "section_title": p1.section_title(ct.section_id),
                "discourse_role": "table",
                "source_artifact_id": ct.table_ids[0] if ct.table_ids else None,
                "source_artifact_kind": "phase1_table_caption",
                "retrieval_role": "narrow_anchor", "authority": "source"},
            provenance=C.Provenance(source_ids=list(ct.table_ids),
                                    section_id=ct.section_id,
                                    source_digest=lineage["phase1_source_digest"]),
            lineage=dict(lineage)))
    # datatypes and enumerations named by the Type column
    for name, dt in sorted(pm.datatypes.items()):
        first_row = dt.attesting_rows[0] if dt.attesting_rows else None
        dims = dims_for(dt.node_id, identifier=name)
        store.add_node(C.Node(
            node_id=dt.node_id,
            canonical_type="enumeration" if dt.is_enumeration else "datatype",
            name=name, authority="source",
            source_text=(dt.verbatim_cells[0] if dt.verbatim_cells else None),
            lexical_text=_lexical(name),
            exact_terms=[name],
            applicability=dims,
            metadata_facets={
                **flat_facets(dims),
                "datatype_name": name, "declared_kind": dt.declared_kind,
                "is_enumeration": dt.is_enumeration,
                "owner_status": dt.owner_status,
                "attesting_table_ids": list(dt.attesting_tables),
                "attesting_row_count": len(dt.attesting_rows),
                "clause_refs": list(dt.clause_refs),
                "annex_refs": list(dt.annex_refs),
                "discourse_role": "table",
                "source_artifact_id": first_row,
                "source_artifact_kind": "phase1_table_row",
                "retrieval_role": "narrow_anchor", "authority": "source",
                "definition_status":
                    "named_by_source_type_column_without_its_own_semantics_table"},
            provenance=C.Provenance(source_ids=list(dt.attesting_tables),
                                    source_digest=lineage["phase1_source_digest"]),
            lineage=dict(lineage)))
        for cr in dt.clause_refs:
            if f"section:{cr}" in store.nodes:
                store.add_edge(dt.node_id, "CITES", f"section:{cr}", evidence=[C.Evidence(
                    source_unit_id=first_row or dt.node_id, source_type="table_cell",
                    quote=(dt.verbatim_cells[0] if dt.verbatim_cells else name),
                    extraction_method="deterministic")])

    # fields
    for f in pm.fields:
        # The field's own name is the structural surface; `semantics_text` is prose.
        dims = dims_for(f.node_id, identifier=f.name_verbatim or f.name,
                        section_id=f.section_id,
                        caption=str(p1.tables.get(f.table_id, {}).get("caption") or ""))
        store.add_node(C.Node(
            node_id=f.node_id, canonical_type="field",
            name=f"{f.owner_name}.{f.name}", authority="source",
            source_text=f.semantics_text or None,
            lexical_text=_lexical(f"{f.owner_name}.{f.name}", f.name, f.name_verbatim,
                                  f.type_cell.type_name),
            exact_terms=[f"{f.owner_name}.{f.name}", f.name],
            applicability=dims,
            metadata_facets={
                **flat_facets(dims),
                "owner_node_id": f.owner_node_id, "owner_name": f.owner_name,
                "field_name": f.name, "field_name_verbatim": f.name_verbatim,
                "field_name_status": f.name_status,
                "type_cell": f.type_cell.to_dict(),
                "declared_kind": f.type_cell.declared_kind,
                "type_name": f.type_cell.type_name,
                "is_enumeration": f.type_cell.is_enumeration,
                "table_id": f.table_id, "row_index": f.row_index,
                "header_resolution_status": f.header_resolution_status,
                "header_source": f.header_source,
                "section_id": f.section_id, "clause_path": p1.clause_path(f.section_id),
                "section_title": p1.section_title(f.section_id),
                "discourse_role": "table",
                "source_artifact_id": f.source_row_id,
                "source_artifact_kind": "phase1_table_row",
                "retrieval_role": "narrow_anchor", "authority": "source"},
            provenance=C.Provenance(source_ids=[f.source_row_id, f.table_id],
                                    section_id=f.section_id,
                                    clause_path=p1.clause_path(f.section_id),
                                    source_digest=lineage["phase1_source_digest"]),
            lineage=dict(lineage)))
    # response codes
    for code, rc in sorted(pm.response_codes.items()):
        store.add_node(C.Node(
            node_id=rc.node_id, canonical_type="response_code", name=code,
            authority="source", source_text=code,
            lexical_text=_lexical(code),
            exact_terms=[code],
            metadata_facets={
                "code": code, "severity": code.split("_")[0],
                "table_ids": list(rc.table_ids), "scope_notes": list(rc.scope_notes),
                "in_enumeration_column": rc.in_enumeration_column,
                # Package C §3.3: every structural entity declares its ownership rather
                # than leaving it unstated. A response code is owned by the enumeration
                # column it is listed in; the messages that may CARRY it are a separate
                # HAS_RESPONSE_CODE relation and are not ownership.
                "owner_status": ("listed_in_response_code_enumeration_column"
                                 if rc.in_enumeration_column else
                                 "attested_by_overview_table_only"),
                "owner_kind": "enumeration_column",
                "discourse_role": "table",
                "source_artifact_id": rc.table_ids[0] if rc.table_ids else None,
                "source_artifact_kind": "phase1_table_cell",
                "retrieval_role": "narrow_anchor", "authority": "source"},
            provenance=C.Provenance(source_ids=list(rc.table_ids) or [rc.node_id],
                                    source_digest=lineage["phase1_source_digest"]),
            lineage=dict(lineage)))
    # timers
    for name, tm in sorted(pm.timers.items()):
        dims = dims_for(tm.node_id, caption=tm.caption,
                        identifier=tm.name_verbatim or name, section_id=tm.section_id)
        store.add_node(C.Node(
            node_id=tm.node_id, canonical_type="timer", name=name,
            authority="source",
            source_text=(tm.semantics_text or tm.value_text or name) or None,
            lexical_text=_lexical(name, tm.name_verbatim),
            exact_terms=[name],
            applicability=dims,
            metadata_facets={
                **flat_facets(dims),
                "timer_name": name, "parameter": tm.parameter,
                "name_verbatim": tm.name_verbatim, "value_text": tm.value_text,
                # Package C §3.3: the timer table row IS the owner. A message the timer
                # applies to is a USES_TIMER relation from an explicit MessageType cell,
                # not ownership, and a timer table with no MessageType column leaves the
                # message association explicitly unresolved rather than absent.
                "owner_status": ("owned_by_timer_table_row_with_message_column"
                                 if tm.message_names else
                                 "owned_by_timer_table_row_message_unresolved"),
                "owner_kind": "timer_table_row",
                "owner_node_id": tm.table_id,
                "declared_modes_from_caption": list(tm.modes),
                "actor_roles": list(tm.actor_roles),
                "message_names": list(tm.message_names),
                "table_id": tm.table_id, "row_index": tm.row_index,
                "section_id": tm.section_id, "clause_path": p1.clause_path(tm.section_id),
                "discourse_role": "table",
                "source_artifact_id": f"{tm.table_id}:row:{tm.row_index}",
                "source_artifact_kind": "phase1_table_row",
                "retrieval_role": "narrow_anchor", "authority": "source"},
            provenance=C.Provenance(source_ids=[tm.table_id], section_id=tm.section_id,
                                    source_digest=lineage["phase1_source_digest"]),
            lineage=dict(lineage)))
    # actor roles
    for name, a in sorted(pm.actors.items()):
        store.add_node(C.Node(
            node_id=a.node_id, canonical_type="actor_role", name=name,
            authority="fsm_derived",
            lexical_text=_lexical(name, a.expansion),
            exact_terms=[name],
            metadata_facets={
                "actor": name, "legend_key": a.legend_key, "expansion": a.expansion,
                "source": a.source, "retrieval_role": "traversal_only",
                "authority": "fsm_derived",
                "note": "the FSM legend is the corpus's only authoritative actor "
                        "vocabulary; no actor is minted from prose"},
            provenance=C.Provenance(source_ids=["fsm_legend"]),
            lineage=dict(lineage)))

    # --- deterministic protocol edges ---------------------------------------
    for f in pm.fields:
        ev = [C.Evidence(source_unit_id=f.source_row_id, source_type="table_row",
                         quote=f.name_verbatim, section_id=f.section_id,
                         locator={"table_id": f.table_id, "row_index": f.row_index},
                         extraction_method="deterministic")]
        if f.owner_node_id:
            store.add_edge(f.owner_node_id, "HAS_FIELD", f.node_id, evidence=ev,
                           properties={"table_id": f.table_id, "row_index": f.row_index,
                                       "header_source": f.header_source})
        if f.section_id in store.nodes:
            store.add_edge(f.node_id, "DEFINED_IN", f.section_id)
        # Package C: link to WHATEVER the Type cell names — the complex type when the
        # source gives it a semantics table, otherwise the datatype record minted from
        # the cell itself. The old rule required BOTH `declared_kind == "complexType"`
        # AND a matching semantics table, so 329 of 803 fields carried a parsed type
        # name that reached no node and looked type-less in the graph.
        tn = f.type_cell.type_name
        target = None
        if tn and tn in pm.complex_types:
            target = pm.complex_types[tn].node_id
            kind = "complexType_semantics_table"
        elif tn and tn in pm.datatypes:
            target = pm.datatypes[tn].node_id
            kind = pm.datatypes[tn].owner_status
        if target is not None:
            store.add_edge(f.node_id, "FIELD_HAS_TYPE", target,
                           evidence=[C.Evidence(
                               source_unit_id=f.source_row_id, source_type="table_cell",
                               quote=f.type_cell.raw, section_id=f.section_id,
                               extraction_method="deterministic")],
                           properties={"declared_kind": f.type_cell.declared_kind,
                                       "type_resolution": kind,
                                       "is_enumeration": bool(
                                           f.type_cell.is_enumeration)})
        elif tn:
            # Unreachable while `_build_datatypes` mints a record for every named type;
            # kept so a future change that narrows datatype minting DECLARES the loss
            # instead of silently returning to 474/803.
            res.unresolved.append({
                "kind": "field_type_reference", "verbatim": tn,
                "reason": "type_name_resolves_to_no_entity",
                "locator": {"field": f.node_id, "table_id": f.table_id,
                            "row_index": f.row_index},
                "note": "the Type cell names a type with no complex-type record and no "
                        "datatype record; the field is left explicitly untyped rather "
                        "than linked to a guess"})
        # the Type cell's own clause reference is a CITATION, not ownership
        if f.type_cell.clause_ref:
            target = f"section:{f.type_cell.clause_ref}"
            if target in store.nodes:
                store.add_edge(f.node_id, "CITES", target, evidence=[C.Evidence(
                    source_unit_id=f.source_row_id, source_type="table_cell",
                    quote=f.type_cell.raw, extraction_method="deterministic")])
    # response/request pairing by stem, both tables attested
    for name, m in sorted(pm.messages.items()):
        if m.direction != "response":
            continue
        req = pm.messages.get(m.stem + "Req")
        if req is None:
            continue
        store.add_edge(m.node_id, "RESPONSE_TO", req.node_id, evidence=[C.Evidence(
            source_unit_id=m.table_ids[0] if m.table_ids else m.node_id,
            source_type="table_cell", quote=str(m.caption or name),
            extraction_method="deterministic")],
            properties={"pairing_rule": "stem_match_with_both_tables_attested"})
    for msg, code, tid in pm.message_response_codes:
        store.add_edge(f"message:{msg}", "HAS_RESPONSE_CODE", f"response_code:{code}",
                       evidence=[C.Evidence(
                           source_unit_id=tid, source_type="table_cell",
                           quote=code, extraction_method="deterministic")],
                       properties={"overview_table": tid})
    for msg, timer, tid in pm.message_timers:
        store.add_edge(f"message:{msg}", "USES_TIMER", f"timer:{timer}",
                       evidence=[C.Evidence(
                           source_unit_id=tid, source_type="table_row",
                           quote=f"{timer} / {msg}", extraction_method="deterministic")],
                       properties={"timer_table": tid,
                                   "rule": "timer_table_row_names_the_message"})
    for name, ct in sorted(pm.complex_types.items()):
        if ct.section_id in store.nodes:
            store.add_edge(ct.node_id, "DEFINED_IN", ct.section_id)
    for name, m in sorted(pm.messages.items()):
        if m.section_id in store.nodes:
            store.add_edge(m.node_id, "DEFINED_IN", m.section_id)
    for name, tm in sorted(pm.timers.items()):
        if tm.section_id in store.nodes:
            store.add_edge(tm.node_id, "DEFINED_IN", tm.section_id)
    # a table row that produced a field MENTIONS it (evidence only, never a dependency)
    for f in pm.fields:
        if f.source_row_id in store.nodes:
            store.add_edge(f.source_row_id, "MENTIONS", f.node_id, evidence=[C.Evidence(
                source_unit_id=f.source_row_id, source_type="table_row",
                quote=f.name_verbatim, extraction_method="deterministic")],
                support_status="explicit")


# --- FSM --------------------------------------------------------------------

def _emit_fsm(p1: Phase1Source, docs: dict[str, FsmDoc], store: NodeStore,
              lineage: dict) -> tuple[dict[tuple[str, str], str], dict[str, Any]]:
    state_index: dict[tuple[str, str], str] = {}
    transition_index: dict[str, Any] = {}
    for mode in sorted(docs):
        doc = docs[mode]
        fsm_lineage = dict(lineage)
        fsm_lineage["fsm_file_digest"] = doc.digest
        store.add_node(C.Node(
            node_id=doc.node_id, canonical_type="fsm", name=doc.title,
            authority="fsm_derived",
            lexical_text=_lexical(mode, doc.fsm_id, doc.title),
            exact_terms=[mode, doc.fsm_id],
            metadata_facets={
                "mode": mode, "fsm_id": doc.fsm_id, "title": doc.title,
                "legend": doc.legend, "counts": doc.counts,
                "transcription_caveat": doc.transcription_caveat,
                "fsm_id_present_in_phase1_figures": doc.fsm_id in {
                    str(f.get("caption_number")) for f in p1.figures.values()},
                "source_file": doc.filename, "source_file_digest": doc.digest,
                "retrieval_role": "traversal_only", "authority": "fsm_derived"},
            provenance=C.Provenance(source_ids=[doc.filename]),
            lineage=fsm_lineage))
        for st in doc.states:
            state_index[(mode, st.label)] = st.state_id
            store.add_node(C.Node(
                node_id=st.state_id, canonical_type="state", name=st.label,
                authority="fsm_derived",
                lexical_text=_lexical(st.label, mode),
                exact_terms=[st.label],
                metadata_facets={
                    "mode": mode, "fsm_id": doc.fsm_id, "state_label": st.label,
                    "state_local_id": st.state_local_id,
                    "is_entry": st.label == doc.entry.state_label,
                    "is_exit": st.label == doc.exit.state_label,
                    "retrieval_role": "traversal_only", "authority": "fsm_derived",
                    "source_artifact_id": doc.filename,
                    "source_artifact_kind": "fsm_json"},
                provenance=C.Provenance(source_ids=[doc.filename]),
                lineage=fsm_lineage))
            store.add_edge(doc.node_id, "HAS_STATE", st.state_id, authority="fsm_derived")
        # sibling fan-out is deterministic and is what distinguishes a branch
        fanout: dict[str, list[str]] = {}
        for tr in doc.transitions:
            fanout.setdefault(tr.from_local_id, []).append(tr.transition_id)
        for tr in doc.transitions:
            from_label = doc.label_of(tr.from_local_id)
            to_label = doc.label_of(tr.to_local_id)
            siblings = sorted(fanout.get(tr.from_local_id, []))
            branch_kind = ("self_loop" if tr.is_self_loop
                           else "terminal" if to_label == doc.exit.state_label
                           else "not_evaluated")
            transition_index[tr.transition_id] = {
                "mode": mode, "from_label": from_label, "to_label": to_label,
                "transition": tr, "siblings": siblings}
            store.add_node(C.Node(
                node_id=tr.transition_id, canonical_type="transition",
                name=f"{mode}:{from_label}->{to_label}",
                authority="fsm_derived",
                lexical_text=_lexical(from_label, to_label, mode),
                metadata_facets={
                    "mode": mode, "fsm_id": doc.fsm_id,
                    "local_id": tr.local_id,
                    "from_state": state_index[(mode, from_label)],
                    "to_state": state_index[(mode, to_label)],
                    "from_state_label": from_label, "to_state_label": to_label,
                    "is_self_loop": tr.is_self_loop,
                    "sibling_transition_ids": siblings,
                    "sibling_fanout": len(siblings),
                    "is_branch": len(siblings) > 1,
                    "evcc_refs": list(tr.evcc_refs), "secc_refs": list(tr.secc_refs),
                    "note": tr.note,
                    # Pass 1 decides ONLY the two branch kinds the topology states.
                    "branch_kind": branch_kind,
                    "branch_kind_status": ("deterministic"
                                           if branch_kind != "not_evaluated" else
                                           "not_evaluated_until_pass2"),
                    "guards": [], "actions": [], "guards_status": "not_evaluated",
                    "retrieval_role": "traversal_only", "authority": "fsm_derived",
                    "source_artifact_id": doc.filename,
                    "source_artifact_kind": "fsm_json",
                    "transition_id_is_an_enumeration_not_an_order": True},
                provenance=C.Provenance(source_ids=[doc.filename]),
                lineage=fsm_lineage))
            store.add_edge(doc.node_id, "HAS_TRANSITION", tr.transition_id,
                           authority="fsm_derived")
            fev = [C.Evidence(source_unit_id=doc.filename, source_type="fsm",
                              quote=f"{tr.local_id}: {tr.from_local_id} -> "
                                    f"{tr.to_local_id}", extraction_method="fsm")]
            store.add_edge(tr.transition_id, "FROM_STATE",
                           state_index[(mode, from_label)], authority="fsm_derived",
                           evidence=fev)
            store.add_edge(tr.transition_id, "TO_STATE", state_index[(mode, to_label)],
                           authority="fsm_derived", evidence=fev)
    return state_index, transition_index


def _emit_fsm_governance(docs: dict[str, FsmDoc], p1: Phase1Source, store: NodeStore,
                         res: Pass1Result) -> dict[str, Any]:
    """GOVERNS(requirement -> transition) with a deterministic actor property.

    This is the ONLY attribution the FSM reference lists license. They are not sender or
    receiver fields, and nothing here reads them as such.
    """
    resolved, unresolved = resolve_fsm_refs(docs, p1.all_requirement_ids)
    for u in unresolved:
        res.unresolved.append({"kind": "fsm_requirement_reference", **u.to_dict()})
    n_edges = 0
    for rid, owners in sorted(resolved.items()):
        for owner_id, actor, mode in owners:
            if owner_id not in store.nodes:
                continue      # a parallel-feature or boundary owner: not a node
            e = store.add_edge(
                f"requirement:{rid}", "GOVERNS", owner_id, authority="fsm_derived",
                evidence=[C.Evidence(
                    source_unit_id=docs[mode].filename, source_type="fsm",
                    quote=rid, extraction_method="fsm",
                    locator={"owner_id": owner_id, "actor": actor})],
                properties={"actor": [actor], "mode": mode,
                            "derivation": "fsm_reference_list",
                            "not_sender_or_receiver": True})
            if e is not None:
                n_edges += 1
    # Package C: the accounting the deleted FLOOR_FSM_REFS_RESOLVED gate was reaching
    # for. `total` is the DISTINCT token population the FSM files actually name, so
    # `resolved + unresolved == total` is a closure statement, not a threshold.
    all_tokens = {t for d in docs.values() for t, _a, _o in d.all_refs()}
    return {"resolved": resolved, "unresolved": unresolved, "governs_edges": n_edges,
            "total_distinct_tokens": len(all_tokens),
            "resolved_distinct_tokens": len(resolved)}


def _emit_phase1_citations(p1: Phase1Source, store: NodeStore) -> None:
    """Carry Phase 1's citation edges. CITES is a citation, never a dependency."""
    for src, rel, dst in p1.edges:
        mapped = PHASE1_CITATION_MAP.get(rel)
        if mapped is None:
            continue
        s = src if src in store.nodes else _phase1_alias(src, store)
        d = dst if dst in store.nodes else _phase1_alias(dst, store)
        if s is None or d is None:
            continue
        store.add_edge(s, mapped, d, evidence=[C.Evidence(
            source_unit_id=s, source_type="block", quote=f"{rel} {dst}",
            extraction_method="deterministic")],
            properties={"phase1_relation": rel})


# --- grounded mentions and textually-evidenced actor direction --------------

_MENTION_TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_]*")
# The container types whose text may carry a mention. A block that Phase 1 marked
# `is_semantic_evidence = false` is publication furniture and is excluded.
_MENTION_SOURCE_TYPES = ("source_unit", "figure", "table_row", "block", "table")
# Minimum surface length for a mention target. Every canonical name in this corpus that
# MENTIONS should reach (message, timer, response code, state label, complex type) is a
# long distinctive identifier; the floor keeps a two-letter token from becoming an edge.
_MENTION_MIN_LEN = 4


def _emit_mentions(pm: ProtocolModel, docs: dict[str, FsmDoc], store: NodeStore) -> int:
    """Token-grounded ``MENTIONS`` edges: recall support, never a dependency.

    Matching is on the WHOLE-TOKEN stream, so ``AC`` can never match inside ``capacity``
    and ``Req`` can never match inside ``Required``. Every edge carries the containing
    unit's own text as its evidence quote, so the grounding is checkable after the fact.
    """
    index: dict[str, list[str]] = {}

    def register(surface: str, node_id: str) -> None:
        if len(surface) < _MENTION_MIN_LEN or node_id not in store.nodes:
            return
        index.setdefault(surface, [])
        if node_id not in index[surface]:
            index[surface].append(node_id)

    for name, m in pm.messages.items():
        register(name, m.node_id)
    for name, ct in pm.complex_types.items():
        register(name, ct.node_id)
    for name, tm in pm.timers.items():
        register(name, tm.node_id)
    for code, rc in pm.response_codes.items():
        register(code, rc.node_id)
    for doc in docs.values():
        for st in doc.states:
            register(st.label, st.state_id)

    n = 0
    for nid, node in sorted(store.nodes.items()):
        if node.canonical_type not in _MENTION_SOURCE_TYPES:
            continue
        text = node.source_text or ""
        if not text:
            continue          # covers non-evidence blocks: they carry no source_text
        hits: list[str] = []
        for tok in set(_MENTION_TOKEN_RE.findall(text)):
            for target in index.get(tok, ()):
                if target != nid and target not in hits:
                    hits.append(target)
        for target in sorted(hits):
            e = store.add_edge(nid, "MENTIONS", target, evidence=[C.Evidence(
                source_unit_id=nid,
                source_type=("table_row" if node.canonical_type == "table_row"
                             else "figure_description" if node.canonical_type == "figure"
                             else "table_cell" if node.canonical_type == "table"
                             else "block"),
                quote=text[:400],
                section_id=(node.metadata_facets or {}).get("section_id"),
                extraction_method="deterministic")],
                properties={"grounding": "whole_token_match",
                            "is_dependency": False})
            if e is not None:
                n += 1
    return n


# `the <Actor> shall send <Message>` / `... shall be sent by the <Actor>`. Nothing weaker
# is accepted: the FSM reference lists are NOT sender/receiver fields, so the only
# deterministic direction evidence in this corpus is an explicit verbatim span.
#
# Package C: the ACTOR ALTERNATION is compiled from the FSM legend at build time. The
# English verbs stay — "send"/"sent by"/"receive" is generic grammar, not an ISO domain
# vocabulary, and §3.2 forbids hardcoded *ISO* lists, not the language the clause is
# written in. What was forbidden, and is now gone, is the pair of ISO actor names.
_SEND_TEMPLATES = (
    (r"\bthe\s+(?P<actor>{actors})\s+shall\s+(?:then\s+)?send\s+"
     r"(?:a|an|the|its)?\s*(?P<msg>[A-Za-z][A-Za-z0-9_]*(?:Req|Res))\b", "SENT_BY"),
    (r"\b(?P<msg>[A-Za-z][A-Za-z0-9_]*(?:Req|Res))\b[^.]{{0,80}}?"
     r"\bshall\s+be\s+sent\s+by\s+(?:the\s+)?(?P<actor>{actors})\b", "SENT_BY"),
    (r"\bthe\s+(?P<actor>{actors})\s+(?:shall\s+)?(?:receives?|has\s+received)\s+"
     r"(?:a|an|the)?\s*(?P<msg>[A-Za-z][A-Za-z0-9_]*(?:Req|Res))\b", "RECEIVED_BY"),
)


def _direction_patterns(vocab: SourceVocabulary) -> list[tuple[Any, str]]:
    alternation = vocab.actor_alternation()
    if not alternation:
        return []
    return [(re.compile(tpl.format(actors=alternation)), rel)
            for tpl, rel in _SEND_TEMPLATES]


def _emit_actor_direction(p1: Phase1Source, pm: ProtocolModel, store: NodeStore,
                          vocab: SourceVocabulary) -> dict[str, int]:
    """``SENT_BY`` / ``RECEIVED_BY`` only where a requirement body states it verbatim.

    The returned counters are **evidence OCCURRENCES, not edges.** ``store.add_edge``
    returns the existing edge when the same ``(src, relation, dst)`` triple is seen again
    and merges the new evidence onto it, so one canonical edge can be counted here many
    times — once per verbatim span that attests it. The graph counts live in a different
    place and mean a different thing:

    * ``stats["actor_direction"]["SENT_BY_occurrences"]`` — verbatim spans accepted.
    * ``stats["edges_by_relation"]["SENT_BY"]`` — DEDUPLICATED canonical edges.

    On the frozen corpus that is 99 occurrences over 29 edges and 11 occurrences over 8
    edges. Reading the occurrence figure as an edge count overstates the graph by ~3x,
    which is why the keys are suffixed rather than left bare.
    """
    patterns = _direction_patterns(vocab)
    counts = {"SENT_BY_occurrences": 0, "RECEIVED_BY_occurrences": 0,
              "spans_scanned": 0,
              "actor_vocabulary": list(vocab.actor_names),
              "actor_vocabulary_source": "fsm_legend",
              "counter_semantics": "evidence occurrences accepted, NOT deduplicated "
                                   "edges; see stats.edges_by_relation for edge counts"}
    for rid in sorted(p1.defined_requirement_ids):
        body = p1.requirement_body(rid)
        if not body:
            continue
        counts["spans_scanned"] += 1
        for rx, relation in patterns:
            for m in rx.finditer(body):
                msg, actor = m.group("msg"), m.group("actor")
                if msg not in pm.messages or actor not in pm.actors:
                    continue
                e = store.add_edge(
                    f"message:{msg}", relation, f"actor:{actor}",
                    evidence=[C.Evidence(
                        source_unit_id=f"requirement:{rid}",
                        source_type="normative_text", quote=m.group(0),
                        extraction_method="deterministic")],
                    properties={"evidenced_by_requirement": [f"requirement:{rid}"],
                                "rule": "explicit_verbatim_send_or_receive_span",
                                "derived_from_fsm_ref_lists": False})
                if e is not None:
                    counts[f"{relation}_occurrences"] += 1
    return counts


def _emit_deferred_applicability_candidates(
        p1: Phase1Source, store: NodeStore, vocab: SourceVocabulary,
        res: Pass1Result) -> dict[str, Any]:
    """Record a mode token that a record's own PROSE names but its structure does not.

    Package C stopped free prose from SETTING applicability, because a bare token in a
    descriptive sentence produced false facts at ``explicit`` strength. Dropping the
    signal entirely would be the opposite error, and §3.1 is explicit about the remedy:
    *"When semantic judgement is required, emit an unresolved candidate with evidence for
    Pass 2 rather than guessing."*

    The corpus case that forced this: ``V2G20-1213`` sits in an **AC** section and its
    body says *"The following shall also apply for DC BPT (refer to 8.3.5.5.7)."* Pass 1
    publishes the structural fact — ``transfer_family = AC``, from the section title —
    and records ``DC`` here, with the sentence that names it, as a candidate for Pass 2.
    Neither the value nor an edge is emitted. Before Package C this pair resolved to
    ``conflict`` and the requirement carried NO effective value at all, so a query
    filtered by AC could not see a requirement that its own section says is AC.
    """
    counts = {"records_scanned": 0, "candidates": 0,
              "note": "a prose-only mode token is a CANDIDATE for Pass 2, never a "
                      "Pass 1 value and never an edge"}
    sources: list[tuple[str, str, str]] = []
    for rid in sorted(p1.defined_requirement_ids):
        body = p1.requirement_body(rid)
        if body:
            sources.append((f"requirement:{rid}", body, "normative_text"))
    for tuid, tu in sorted(p1.source_units.items()):
        text = str(tu.get("text") or tu.get("clean_text") or "")
        if text:
            sources.append((tuid, text, "block"))

    for unit_id, text, ev_type in sources:
        node = store.nodes.get(unit_id)
        if node is None:
            continue
        counts["records_scanned"] += 1
        # Compared against the `mode` dimension, which is what a mode token in prose is
        # evidence about. Comparing it against `transfer_family` made every ACDP record's
        # own prose look like a new deferred signal once the two were separated.
        published = {v for d in node.applicability
                     if d.dimension == "mode" for v in d.effective_value}
        for token in vocab.modes_in(text):
            if token in published:
                continue
            counts["candidates"] += 1
            res.unresolved.append({
                "kind": "applicability_prose_signal",
                "verbatim": token,
                "reason": "mode_token_in_prose_only",
                "locator": {"unit_id": unit_id, "dimension": "mode",
                            "evidence_type": ev_type,
                            "published_structural_value": sorted(published)},
                "quote": _first_span_with(text, token),
                "note": "the record's own prose names this mode but its structural "
                        "sources (section title, ancestry, caption, identifier) do not. "
                        "Pass 1 publishes no value from prose; Pass 2 arbitrates with "
                        "evidence."})
    return counts


def _first_span_with(text: str, token: str, width: int = 220) -> str:
    """The first sentence-ish span containing a whole-token occurrence."""
    m = re.search(rf"(?<![A-Za-z0-9]){re.escape(token)}(?![A-Za-z0-9])", text)
    if not m:
        return ""
    start = text.rfind(".", 0, m.start())
    start = 0 if start < 0 else start + 1
    end = text.find(".", m.end())
    end = len(text) if end < 0 else end + 1
    return text[start:end].strip()[:width]


def _phase1_alias(node_id: str, store: NodeStore) -> Optional[str]:
    """Map a Phase 1 endpoint spelling to a Phase 2 node id, or None."""
    if node_id in store.nodes:
        return node_id
    if node_id.startswith("V2G20-") and f"requirement:{node_id}" in store.nodes:
        return f"requirement:{node_id}"
    return None


# --- stages and mode routes -------------------------------------------------

def _refs_with_actor(holder: Any, doc: FsmDoc) -> list[tuple[str, str]]:
    """``(requirement_token, actor)`` for one FSM record's ``*_refs`` fields.

    The actor is resolved through ``FsmDoc.actor_of_refs_field``, i.e. through the file's
    own ``legend``. Package C removed the ``[(r, "EVCC") ...] + [(r, "SECC") ...]``
    literal that used to be here; if a future FSM file renames its actors, the binding
    follows the source instead of silently mis-attributing every requirement.
    """
    out: list[tuple[str, str]] = []
    for fname in doc.refs_fields():
        actor = doc.actor_of_refs_field(fname) or ""
        for token in (getattr(holder, fname, None) or ()):
            out.append((str(token), actor))
    return out

def _emit_stages_and_mode_routes(
        p1: Phase1Source, pm: ProtocolModel, docs: dict[str, FsmDoc], store: NodeStore,
        governance: dict[str, Any], state_index: dict[tuple[str, str], str],
        transition_index: dict[str, Any], res: Pass1Result, vocab: SourceVocabulary
) -> tuple[list[StageCard], list[ModeRouteRecord]]:
    stages: list[StageCard] = []
    routes: list[ModeRouteRecord] = []
    stage_of_state: dict[str, str] = {}
    label_modes: dict[str, set[str]] = {}
    for mode in sorted(docs):
        for st in docs[mode].states:
            label_modes.setdefault(st.label, set()).add(mode)

    for mode in sorted(docs):
        doc = docs[mode]
        entry_by_state: dict[str, list[str]] = {}
        exit_by_state: dict[str, list[str]] = {}
        for tr in doc.transitions:
            exit_by_state.setdefault(tr.from_local_id, []).append(tr.transition_id)
            entry_by_state.setdefault(tr.to_local_id, []).append(tr.transition_id)

        for st in doc.states:
            stage_id = f"stage:{mode}:{st.label}"
            stage_of_state[st.state_id] = stage_id
            card = StageCard(stage_id=stage_id, mode=mode, fsm_id=doc.fsm_id,
                             state_id=st.state_id, state_label=st.label)
            card.entry_transition_ids = sorted(entry_by_state.get(st.state_local_id, []))
            card.exit_transition_ids = sorted(exit_by_state.get(st.state_local_id, []))
            card.self_loop_transition_ids = sorted(
                t.transition_id for t in doc.transitions
                if t.is_self_loop and t.from_local_id == st.state_local_id)
            if len(card.exit_transition_ids) > 1:
                card.branch_transition_ids = list(card.exit_transition_ids)
            card.is_entry = st.label == doc.entry.state_label
            card.is_exit = st.label == doc.exit.state_label

            # --- messages: FSM label -> <Label>Req / <Label>Res, canonical id follows
            # the TABLE caption spelling; the FSM label is recorded as an attested alias.
            for suffix in ("Req", "Res"):
                cand = st.label + suffix
                hit = pm.messages.get(cand)
                if hit is None:
                    ci = {m.lower(): m for m in pm.messages}
                    real = ci.get(cand.lower())
                    if real:
                        hit = pm.messages[real]
                        node = store.nodes.get(hit.node_id)
                        if node and cand not in node.aliases:
                            node.aliases.append(cand)
                            node.metadata_facets.setdefault(
                                "attested_fsm_label_aliases", []).append(cand)
                            node.lexical_text = _lexical(node.lexical_text, cand)
                if hit is None:
                    card.coverage_gaps.append(
                        f"no message table attested for FSM label form {cand}")
                    continue
                card.message_ids.append(hit.node_id)

            # field / response-code / timer roll-up via the already-emitted edges
            for mid in card.message_ids:
                for rel, bucket in (("HAS_FIELD", card.field_ids),
                                    ("HAS_RESPONSE_CODE", card.response_code_ids),
                                    ("USES_TIMER", card.timer_ids)):
                    for e in store.edges.values():
                        if e.src == mid and e.relation == rel and e.dst not in bucket:
                            bucket.append(e.dst)
            card.field_ids.sort()
            card.response_code_ids.sort()
            card.timer_ids.sort()

            # --- governing requirements: union over entry+exit transitions, with actor
            by_actor: dict[str, list[str]] = {}
            for tid in sorted(set(card.entry_transition_ids + card.exit_transition_ids)):
                info = transition_index.get(tid)
                if not info:
                    continue
                tr = info["transition"]
                # Package C: which refs list a token came from decides the actor, and
                # the actor's SPELLING comes from the FSM legend, never from a literal.
                for token, actor in _refs_with_actor(tr, docs[info["mode"]]):
                    rid = f"requirement:{token}"
                    if rid not in store.nodes or not actor:
                        continue
                    by_actor.setdefault(actor, [])
                    if rid not in by_actor[actor]:
                        by_actor[actor].append(rid)
                    if rid not in card.governing_requirement_ids:
                        card.governing_requirement_ids.append(rid)
            card.governing_requirements_by_actor = {k: sorted(v)
                                                    for k, v in sorted(by_actor.items())}
            card.governing_requirement_ids.sort()
            card.actor_roles = sorted(by_actor)

            for pf in doc.parallel_features:
                if pf.may_start_after == st.label:
                    card.parallel_features.append({
                        "feature_id": pf.feature_id, "label": pf.label,
                        "local_id": pf.local_id, "services": list(pf.services),
                        "may_start_after": pf.may_start_after,
                        "evcc_refs": list(pf.evcc_refs), "secc_refs": list(pf.secc_refs),
                        "note": pf.note,
                        "record_kind": "optional_parallel_feature",
                        "is_transition": False})

            dims = resolve_all(build_candidates(
                vocabulary=vocab, unit_id=stage_id, fsm_modes=[mode],
                source_identifier=st.label))
            card.applicability = flat_facets(dims)
            card.evidence = [{"source_unit_id": doc.filename, "source_type": "fsm",
                              "digest": doc.digest,
                              "quote": f"state {st.state_local_id}: {st.label}"}] + [
                {"source_unit_id": rid, "source_type": "normative_text",
                 "section_id": (store.nodes[rid].metadata_facets or {}).get("section_id")}
                for rid in card.governing_requirement_ids]
            if not card.entry_transition_ids and not card.is_entry:
                card.coverage_gaps.append("no entry transition and not the FSM entry state")
            if not card.exit_transition_ids and not card.is_exit:
                card.coverage_gaps.append("no exit transition and not the FSM exit state")
            for tid in card.exit_transition_ids:
                info = transition_index.get(tid) or {}
                tr = info.get("transition")
                if tr is not None and not (tr.evcc_refs or tr.secc_refs):
                    card.coverage_gaps.append(
                        f"no governing requirement referenced for exit transition {tid}")
            if not card.message_ids:
                card.coverage_gaps.append("no message resolved for this state label")
            if doc.transcription_caveat and "Best-effort" in doc.transcription_caveat:
                card.coverage_gaps.append(
                    f"source declares best-effort transcription for {doc.fsm_id}")
            stages.append(card)

            store.add_node(C.Node(
                node_id=stage_id, canonical_type="stage", name=f"{mode}:{st.label}",
                authority="derived_model_abstraction",
                lexical_text=_lexical(st.label, mode, f"{mode} {st.label}"),
                exact_terms=[st.label],
                applicability=dims,
                metadata_facets={
                    **card.applicability,
                    "mode": mode, "fsm_id": doc.fsm_id, "state_id": st.state_id,
                    "stage_id": stage_id, "route_id": f"mode_route:{mode}",
                    "state_label": st.label,
                    "message_ids": card.message_ids,
                    "governing_requirement_count": len(card.governing_requirement_ids),
                    "actor_roles": card.actor_roles,
                    "is_entry": card.is_entry, "is_exit": card.is_exit,
                    "parallel_feature_count": len(card.parallel_features),
                    "coverage_gaps": card.coverage_gaps,
                    "narrative_status": "not_evaluated",
                    "retrieval_role": "broad_anchor",
                    "authority": "derived_model_abstraction",
                    "source_artifact_id": doc.filename,
                    "source_artifact_kind": "fsm_json"},
                provenance=C.Provenance(source_ids=[doc.filename]),
                lineage={"builder": PASS1_BUILDER_VERSION,
                         "fsm_file_digest": doc.digest}))

    # stage-level structural edges
    for card in stages:
        for mid in card.message_ids:
            store.add_edge(mid, "BELONGS_TO_STAGE", card.stage_id, evidence=[C.Evidence(
                source_unit_id=card.stage_id, source_type="fsm",
                quote=card.state_label, extraction_method="fsm")],
                properties={"rule": "fsm_state_label_to_message_name_join"})
        for rid in card.governing_requirement_ids:
            store.add_edge(rid, "BELONGS_TO_STAGE", card.stage_id, evidence=[C.Evidence(
                source_unit_id=card.stage_id, source_type="fsm",
                quote=rid.split(":")[-1], extraction_method="fsm")])
        for tid in set(card.entry_transition_ids + card.exit_transition_ids):
            store.add_edge(tid, "BELONGS_TO_STAGE", card.stage_id, evidence=[C.Evidence(
                source_unit_id=card.stage_id, source_type="fsm", quote=tid,
                extraction_method="fsm")])
        for tmid in card.timer_ids:
            store.add_edge(card.stage_id, "USES_TIMER", tmid, evidence=[C.Evidence(
                source_unit_id=card.stage_id, source_type="table_row",
                quote=tmid.split(":")[-1], extraction_method="deterministic")],
                properties={"rule": "inherited_from_stage_message_timer_table_row"})
        store.add_edge(card.state_id, "BELONGS_TO_STAGE", card.stage_id,
                       evidence=[C.Evidence(
                           source_unit_id=card.stage_id, source_type="fsm",
                           quote=card.state_label, extraction_method="fsm")],
                       properties={"rule": "one_stage_per_(mode,state)_pair"})

    # PRECEDES from the transition topology, never from transition ids
    by_stage = {c.stage_id: c for c in stages}
    for tid, info in sorted(transition_index.items()):
        tr = info["transition"]
        if tr.is_self_loop:
            continue
        src = f"stage:{info['mode']}:{info['from_label']}"
        dst = f"stage:{info['mode']}:{info['to_label']}"
        if src in by_stage and dst in by_stage:
            e = store.add_edge(src, "PRECEDES", dst, evidence=[C.Evidence(
                source_unit_id=f"fsm:{info['mode']}", source_type="fsm",
                quote=f"{tr.from_local_id} -> {tr.to_local_id}",
                extraction_method="fsm")],
                properties={"via_transition_ids": [tid],
                            "derived_from": "state_transition_topology",
                            "not_derived_from_transition_id_order": True})
            if e is not None:
                if dst not in by_stage[src].successor_stage_ids:
                    by_stage[src].successor_stage_ids.append(dst)
                if src not in by_stage[dst].predecessor_stage_ids:
                    by_stage[dst].predecessor_stage_ids.append(src)
    for c in stages:
        c.successor_stage_ids.sort()
        c.predecessor_stage_ids.sort()

    # mode routes
    for mode in sorted(docs):
        doc = docs[mode]
        mode_stages = [c for c in stages if c.mode == mode]
        order, order_status = _topological_order(mode_stages, doc)
        shared = sorted(l for l in {c.state_label for c in mode_stages}
                        if len(label_modes.get(l, set())) > 1)
        rec = ModeRouteRecord(
            route_id=f"mode_route:{mode}", mode=mode, fsm_id=doc.fsm_id,
            title=doc.title, stage_ids=sorted(c.stage_id for c in mode_stages),
            entry_stage=f"stage:{mode}:{doc.entry.state_label}",
            exit_stage=f"stage:{mode}:{doc.exit.state_label}",
            actors=sorted({a for c in mode_stages for a in c.actor_roles}),
            sequence_order=order, order_status=order_status,
            shared_labels=shared,
            provenance={"fsm_file": doc.filename, "fsm_file_digest": doc.digest,
                        "counts": doc.counts,
                        "transcription_caveat": doc.transcription_caveat})
        if doc.transcription_caveat and "Best-effort" in doc.transcription_caveat:
            rec.coverage_gaps.append(
                f"source declares best-effort transcription for {doc.fsm_id}")
        if order_status == "breadth_first_from_entry_cycles_present":
            rec.coverage_gaps.append(
                "the state graph contains a cycle, so no total topological order exists; "
                "stage_ids are ordered breadth-first from the entry stage over the "
                "transition topology, and the order is NOT a total temporal order")
        dims = resolve_all(build_candidates(
            vocabulary=vocab, unit_id=rec.route_id, fsm_modes=[mode]))
        rec.applicability = flat_facets(dims)
        routes.append(rec)
        store.add_node(C.Node(
            node_id=rec.route_id, canonical_type="mode_route", name=doc.title,
            authority="derived_model_abstraction",
            lexical_text=_lexical(mode, doc.title, doc.fsm_id),
            exact_terms=[mode],
            applicability=dims,
            metadata_facets={
                **rec.applicability, "mode": mode, "fsm_id": doc.fsm_id,
                "route_id": rec.route_id, "stage_count": len(rec.stage_ids),
                "entry_stage": rec.entry_stage, "exit_stage": rec.exit_stage,
                "actors": rec.actors, "order_status": order_status,
                "shared_state_labels": shared, "coverage_gaps": rec.coverage_gaps,
                "kind": "primary", "retrieval_role": "broad_anchor",
                "authority": "derived_model_abstraction",
                "source_artifact_id": doc.filename, "source_artifact_kind": "fsm_json"},
            provenance=C.Provenance(source_ids=[doc.filename]),
            lineage={"builder": PASS1_BUILDER_VERSION, "fsm_file_digest": doc.digest}))
        for sid in rec.stage_ids:
            store.add_edge(sid, "PART_OF_MODE_ROUTE", rec.route_id)

    # cross-cutting routes, computed from the shared-label sets, never listed by hand
    shared_all = sorted(l for l, modes in label_modes.items() if len(modes) >= 2)
    if shared_all:
        rec = ModeRouteRecord(
            route_id="mode_route:CROSS_CUTTING", mode="CROSS_CUTTING",
            fsm_id="derived", title="Cross-cutting route over state labels shared by "
                                   "two or more modes",
            stage_ids=sorted(c.stage_id for c in stages if c.state_label in
                             set(shared_all)),
            actors=sorted({a for c in stages for a in c.actor_roles}),
            shared_labels=shared_all, kind="cross_cutting",
            order_status="not_a_sequence",
            provenance={"rule": "state labels present in >= 2 FSM files",
                        "label_modes": {l: sorted(m) for l, m in sorted(label_modes.items())
                                        if len(m) >= 2}})
        # NO sequence: these stages come from four different FSMs and the source
        # orders states only within one FSM. The previous build published
        # `sorted(stage_ids)` here and rendered it as `A -> B -> C`.
        rec.sequence_order = []
        dims = resolve_all(build_candidates(
            vocabulary=vocab, unit_id=rec.route_id, fsm_modes=sorted(docs)))
        rec.applicability = flat_facets(dims)
        routes.append(rec)
        store.add_node(C.Node(
            node_id=rec.route_id, canonical_type="mode_route", name=rec.title,
            authority="derived_model_abstraction",
            lexical_text=_lexical("cross cutting", *shared_all),
            applicability=dims,
            metadata_facets={
                **rec.applicability, "route_id": rec.route_id, "kind": "cross_cutting",
                "order_status": rec.order_status,
                "shared_state_labels": shared_all, "stage_count": len(rec.stage_ids),
                "retrieval_role": "broad_anchor",
                "authority": "derived_model_abstraction",
                "derivation": "computed from the FSM label sets, never hand-listed"},
            provenance=C.Provenance(source_ids=sorted(d.filename for d in docs.values())),
            lineage={"builder": PASS1_BUILDER_VERSION}))
        for sid in rec.stage_ids:
            store.add_edge(sid, "PART_OF_MODE_ROUTE", rec.route_id)

    # messages with a field table but no FSM state: an honest gap, not a fabricated stage
    staged = {m for c in stages for m in c.message_ids}
    for name, m in sorted(pm.messages.items()):
        if m.node_id in staged:
            continue
        res.unresolved.append({
            "kind": "message_stage_membership", "verbatim": name,
            "reason": "not_in_fsm_topology", "locator": {"table_ids": m.table_ids},
            "note": "the message has a Phase 1 field table but no FSM state; "
                    "BELONGS_TO_STAGE is unresolved rather than invented"})
    return stages, routes


def _topological_order(stages: list[StageCard], doc: FsmDoc) -> tuple[list[str], str]:
    """Order the stages from the STATE GRAPH, seeded at the FSM entry state.

    A Kahn total order is attempted first. Real FSMs in this corpus contain cycles
    (AC has Authorization <-> CertificateInstallation), so a total topological order does
    not exist for every mode. When it does not, the order falls back to breadth-first
    traversal from the entry stage over the successor relation — still derived entirely
    from the topology — and ``order_status`` says so. It is NEVER linearised by transition
    id: the ids are an enumeration and an order taken from them would be fabricated.

    Self-loops carry no ordering information and are excluded from the in-degree count.
    """
    ids = [c.stage_id for c in stages]
    id_set = set(ids)
    succ = {c.stage_id: sorted(s for s in c.successor_stage_ids
                               if s != c.stage_id and s in id_set)
            for c in stages}
    entry = f"stage:{doc.mode}:{doc.entry.state_label}"

    # --- attempt a total topological order --------------------------------
    indeg = {i: 0 for i in ids}
    for outs in succ.values():
        for d in outs:
            indeg[d] += 1
    ready = sorted(i for i in ids if indeg[i] == 0)
    if entry in ready:
        ready = [entry] + [i for i in ready if i != entry]
    order: list[str] = []
    seen: set[str] = set()
    while ready:
        cur = ready.pop(0)
        seen.add(cur)
        order.append(cur)
        newly = []
        for d in succ[cur]:
            if d in seen:
                continue
            indeg[d] -= 1
            if indeg[d] <= 0 and d not in ready:
                newly.append(d)
        ready = ready + sorted(newly)
    if len(order) == len(ids):
        return order, "topological"

    # --- cycles present: breadth-first from the entry stage ---------------
    order, seen = [], set()
    queue = [entry] if entry in id_set else sorted(ids)[:1]
    while queue:
        cur = queue.pop(0)
        if cur in seen:
            continue
        seen.add(cur)
        order.append(cur)
        queue.extend(d for d in succ[cur] if d not in seen)
    unreachable = sorted(i for i in ids if i not in seen)
    return order + unreachable, "breadth_first_from_entry_cycles_present"


# --- dependency chains ------------------------------------------------------

def _build_chains(store: NodeStore, stages: list[StageCard],
                  pm: ProtocolModel) -> list[dict[str, Any]]:
    """Pre-assembled answer paths, regenerated from the graph. Never hand-written.

    Only the chain families whose every hop is deterministic in Pass 1 are emitted. The
    guard-dependent families (`precondition_chain`, `outcome_chain` error branches) need
    F4 guards and are therefore declared `not_evaluated` in the coverage report rather
    than emitted half-built.
    """
    chains: list[dict[str, Any]] = []
    by_stage = {c.stage_id: c for c in stages}
    for card in stages:
        if card.timer_ids:
            chains.append({
                "chain_id": f"stage_timer_chain:{card.stage_id}",
                "kind": "stage_timer_chain", "anchor": card.stage_id,
                "authority": "derived_model_abstraction",
                "edges": [{"src": card.stage_id, "relation": "USES_TIMER", "dst": t}
                          for t in card.timer_ids],
                "evidence": [e for e in card.evidence[:1]],
                "gaps": ["timer_expiry guards on exit transitions require Pass 2 (F4)"],
                "process_text": (
                    f"Timers reachable from stage {card.state_label} ({card.mode}): "
                    + ", ".join(t.split(':')[-1] for t in card.timer_ids) + ". "
                    "Guard-level timer-expiry attribution is not evaluated in Pass 1.")})
        if card.response_code_ids:
            chains.append({
                "chain_id": f"constraint_chain:{card.stage_id}",
                "kind": "constraint_chain", "anchor": card.stage_id,
                "authority": "derived_model_abstraction",
                "edges": [{"src": m, "relation": "HAS_RESPONSE_CODE", "dst": rc}
                          for m in card.message_ids for rc in card.response_code_ids
                          if f"{m}|HAS_RESPONSE_CODE|{rc}" in store.edges],
                "gaps": ["value_constraints on fields require Pass 2 (F3)"],
                "process_text": (
                    f"Response codes reachable from stage {card.state_label} "
                    f"({card.mode}) via its messages: "
                    + ", ".join(rc.split(':')[-1] for rc in card.response_code_ids) + ".")})
    for code in sorted(pm.response_codes):
        msgs = sorted(e.src for e in store.edges.values()
                      if e.relation == "HAS_RESPONSE_CODE"
                      and e.dst == f"response_code:{code}")
        if not msgs:
            continue
        stage_ids = sorted({e.dst for e in store.edges.values()
                            if e.relation == "BELONGS_TO_STAGE" and e.src in msgs})
        chains.append({
            "chain_id": f"outcome_chain:{code}", "kind": "outcome_chain",
            "anchor": f"response_code:{code}",
            "authority": "derived_model_abstraction",
            "edges": [{"src": m, "relation": "HAS_RESPONSE_CODE",
                       "dst": f"response_code:{code}"} for m in msgs]
            + [{"src": m, "relation": "BELONGS_TO_STAGE", "dst": s}
               for m in msgs for s in stage_ids
               if f"{m}|BELONGS_TO_STAGE|{s}" in store.edges],
            "gaps": ["error-branch exit transitions require Pass 2 (F4 branch_kind)"],
            "process_text": (
                f"Response code {code} may be carried by: "
                + ", ".join(m.split(':')[-1] for m in msgs)
                + (". Stages: " + ", ".join(s.split(':')[-1] for s in stage_ids)
                   if stage_ids else ". No FSM stage resolved.") + ".")})
    return chains


# --- retrieval projection ---------------------------------------------------

_BROAD = {"stage", "mode_route"}
_NO_VECTOR = {"abbreviation", "actor_role", "fsm", "state", "table_row", "block"}


def _project_retrieval_units(store: NodeStore, stages: list[StageCard],
                             routes: list[ModeRouteRecord]) -> list[dict[str, Any]]:
    """One retrieval record per node, with the four text views kept distinct.

    ``routing_text`` is empty for every record: it is the LLM view and Pass 1 has no LLM.
    """
    process_text_by_id: dict[str, str] = {c.stage_id: c.process_text() for c in stages}
    process_text_by_id.update({r.route_id: r.route_text() for r in routes})
    units: list[dict[str, Any]] = []
    for nid, node in sorted(store.nodes.items()):
        facets = dict(node.metadata_facets or {})
        ptext = process_text_by_id.get(nid, "")
        units.append({
            "unit_id": nid,
            "unit_type": node.canonical_type,
            "name": node.name,
            "aliases": list(node.aliases),
            "authority": node.authority,
            "validation_status": node.validation_status,
            "conflict_status": node.conflict_status,
            # --- the four views, mandatory and distinct ---------------------
            "source_text": node.source_text or "",
            "routing_text": "",
            "lexical_text": node.lexical_text or "",
            "process_text": ptext,
            "citable_view": "source_text",
            "views_present": [v for v, t in (("source_text", node.source_text),
                                             ("routing_text", None),
                                             ("lexical_text", node.lexical_text),
                                             ("process_text", ptext)) if t],
            # --- routing / filtering metadata ------------------------------
            "section_id": facets.get("section_id"),
            "section_title": facets.get("section_title"),
            "clause_path": facets.get("clause_path"),
            "discourse_role": facets.get("discourse_role"),
            "source_artifact_id": facets.get("source_artifact_id"),
            "source_artifact_kind": facets.get("source_artifact_kind"),
            "mode": facets.get("modes") or [],
            "fsm_id": facets.get("fsm_id"),
            "stage_id": facets.get("stage_id"),
            "route_id": facets.get("route_id"),
            "applicability": [d.to_dict() for d in node.applicability],
            "applicability_scope": facets.get("applicability_scope", "UNRESOLVED"),
            "retrieval_role": facets.get(
                "retrieval_role",
                "broad_anchor" if node.canonical_type in _BROAD else "evidence_only"),
            "exact_terms": list(node.exact_terms),
            "vector_indexable": node.canonical_type not in _NO_VECTOR,
            "preferred_traversal_relations": _preferred_relations(node.canonical_type),
            "required_evidence_types": _required_evidence(node.canonical_type),
            "query_facets": [],
            "provenance": node.provenance.to_dict() if node.provenance else None,
        })
    return units


def _preferred_relations(node_type: str) -> list[str]:
    out = sorted(n for n, s in R.RELATIONS.items()
                 if s.pass1_eligible
                 and (R.ANY in s.src_types or node_type in s.src_types
                      or R.ANY in s.dst_types or node_type in s.dst_types))
    return out


def _required_evidence(node_type: str) -> list[str]:
    return {
        "requirement": ["normative_text"],
        "field": ["table_cell", "table_row"],
        "table": ["table_cell"], "table_row": ["table_row"],
        "figure": ["figure_description"],
        "definition": ["definition"], "abbreviation": ["abbreviation"],
        "response_code": ["table_cell"], "timer": ["table_row"],
        "state": ["fsm"], "transition": ["fsm"], "fsm": ["fsm"],
        "stage": ["fsm", "normative_text"], "mode_route": ["fsm"],
        "message": ["table_cell"], "complex_type": ["table_cell"],
        "block": ["block"], "section": ["block"], "source_unit": ["block"],
        "actor_role": ["fsm"],
    }.get(node_type, [])


# --- coverage accounting (the six negative states) --------------------------

def _build_coverage(store: NodeStore, pm: ProtocolModel, docs: dict[str, FsmDoc],
                    governance: dict[str, Any], res: Pass1Result) -> dict[str, Any]:
    """`phase2_relation_coverage.json`.

    Records, per relation, whether Pass 1 constructed a candidate space at all. This is
    what lets a Phase 4 reflection agent tell **"not evaluated"** from **"does not
    exist"** — without it, a missing edge is indistinguishable from an absent fact.
    """
    emitted: dict[str, int] = {}
    for e in store.edges.values():
        emitted[e.relation] = emitted.get(e.relation, 0) + 1
    per_relation: dict[str, Any] = {}
    for name, spec in sorted(R.RELATIONS.items()):
        if spec.pass1_eligible:
            state = "evaluated_deterministically"
            space = _candidate_space_note(name, pm, docs, store)
        else:
            state = "not_evaluated"
            space = "not_constructed"
        per_relation[name] = {
            "relation": name, "derivation": spec.derivation,
            "traversal_class": spec.traversal_class,
            "pass1_state": state, "candidate_space": space,
            "edges_emitted": emitted.get(name, 0),
            "requires_independent_verification": spec.requires_verification,
            "deferred_to": None if spec.pass1_eligible else "pass2",
        }
    return {
        "coverage_version": "p2-coverage-1",
        "pass": 1,
        "semantics": {
            "missing_evidence": "abstentions[] on an envelope (Pass 2 only)",
            "unresolved_extraction":
                "validation_status=unresolved|quarantined plus the verbatim token",
            "not_applicable": "resolution_status=not_applicable with an empty value",
            "conflicting_evidence": "conflict_status=conflict plus conflicts[]",
            "unprocessed_candidate_space": "candidate_space=not_constructed here",
            "genuinely_absent":
                "candidate space constructed and non-empty, generation ran, nothing "
                "survived — NOT achievable in Pass 1 for any llm-derived relation",
        },
        "relations": per_relation,
        "pass1_relation_names": list(R.PASS1_RELATIONS),
        "deferred_relation_names": list(R.LLM_RELATIONS),
        "rejected_relations": R.REJECTED_RELATIONS,
        "entity_types_deferred": {
            "condition": "minted only on resolution failure in Pass 2; capped by a gate"},
        "unresolved_record_count": len(res.unresolved),
        "rejected_edge_count": len(store.rejected_edges),
    }


def _candidate_space_note(relation: str, pm: ProtocolModel, docs: dict[str, FsmDoc],
                          store: NodeStore) -> str:
    n = {
        "HAS_FIELD": len(pm.fields),
        "FIELD_HAS_TYPE": sum(1 for f in pm.fields
                              if f.type_cell.declared_kind == "complexType"),
        "HAS_RESPONSE_CODE": len(pm.message_response_codes),
        "RESPONSE_TO": sum(1 for m in pm.messages.values() if m.direction == "response"),
        "USES_TIMER": len(pm.message_timers),
        "GOVERNS": sum(len(d.transitions) for d in docs.values()),
        "SENT_BY": 0, "RECEIVED_BY": 0,
    }.get(relation)
    if relation in ("SENT_BY", "RECEIVED_BY"):
        emitted = sum(1 for e in store.edges.values() if e.relation == relation)
        return (f"requirement_bodies_scanned_for_explicit_send_receive_spans; "
                f"{emitted}_edges_evidenced. The FSM evcc_refs/secc_refs lists were NOT "
                f"used: they are requirement-governance lists, not direction fields.")
    return f"{n}_candidates" if n is not None else "structural_enumeration"


# --- stats ------------------------------------------------------------------

def _build_stats(store: NodeStore, pm: ProtocolModel, docs: dict[str, FsmDoc],
                 stages: list[StageCard], routes: list[ModeRouteRecord],
                 res: Pass1Result) -> dict[str, Any]:
    by_type: dict[str, int] = {}
    for n in store.nodes.values():
        by_type[n.canonical_type] = by_type.get(n.canonical_type, 0) + 1
    by_rel: dict[str, int] = {}
    for e in store.edges.values():
        by_rel[e.relation] = by_rel.get(e.relation, 0) + 1
    empty_views = [u["unit_id"] for u in res.retrieval_units if not u["views_present"]]
    return {
        "builder_version": PASS1_BUILDER_VERSION,
        "nodes": len(store.nodes),
        "edges": len(store.edges),
        "nodes_by_type": dict(sorted(by_type.items())),
        "edges_by_relation": dict(sorted(by_rel.items())),
        "rejected_edges": len(store.rejected_edges),
        "stages": len(stages),
        "mode_routes": len(routes),
        "primary_mode_routes": sum(1 for r in routes if r.kind == "primary"),
        "chains": len(res.chains),
        "retrieval_units": len(res.retrieval_units),
        "nodes_with_all_text_views_empty": len(empty_views),
        "nodes_with_all_text_views_empty_ids": empty_views[:20],
        "parallel_feature_records": sum(len(d.parallel_features) for d in docs.values()),
        "fsm_boundary_records": 2 * len(docs),
        "unresolved_records": len(res.unresolved),
        "protocol": pm.stats,
        "stage_coverage_gaps": sum(len(c.coverage_gaps) for c in stages),
        "stages_with_no_message": sum(1 for c in stages if not c.message_ids),
        "stages_with_no_governing_requirement":
            sum(1 for c in stages if not c.governing_requirement_ids),
    }


# ============================================================================
#  phase_2.p2core.pass1_lineage
# ============================================================================
# Phase 2 Pass 1 — build identity, artifact spec, atomic install, output verification.
#
# Same discipline Phase 1 Pass 3 froze, applied to Phase 2:
#
# * ``build_id`` is **deterministic from semantic inputs only** — the Phase 1 build identity,
#   the four FSM file digests, the builder/contract versions and the build config. No wall
#   clock, no hostname, no output path. Two builds of the same inputs from different
#   directories are byte-identical in every canonical artifact.
# * **Nothing is ever written into the installed output directory.** The build stages into a
#   sibling directory, validates the complete result, then installs with ONE ``os.rename``.
#   A failed or interrupted build leaves the installed directory byte-identical.
# * ``manifest.json`` is written **last**, after the validation report, so its artifact table
#   can cover the validation report itself.
# * ``build_execution.json`` is the ONLY non-canonical output. It is excluded from the digest
#   set and must never be read for semantics.
# ----------------------------------------------------------------------------

PHASE2_SCHEMA_VERSION = "phase2-p1"
PHASE2_PRODUCER = "phase_2.build_phase2"
PHASE2_PRODUCER_VERSION = "phase-2-pass1/1.0.0"

# name -> (record_type, required, canonical)
ARTIFACT_SPEC: dict[str, tuple[str, bool, bool]] = {
    "phase2_input_report.json":      ("input_report", True, True),
    "phase2_entities.jsonl":         ("entity", True, True),
    "phase2_structural_edges.jsonl": ("edge", True, True),
    "phase2_stages.jsonl":           ("stage", True, True),
    "phase2_mode_routes.jsonl":      ("mode_route", True, True),
    "phase2_dependency_chains.jsonl": ("chain", True, True),
    "phase2_retrieval_units.jsonl":  ("retrieval_unit", True, True),
    "phase2_relation_coverage.json":  ("relation_coverage", True, True),
    "phase2_unresolved.jsonl":       ("unresolved", True, True),
    "phase2_prompt_contracts.json":  ("prompt_contract", True, True),
    "phase2_validation_report.json": ("validation_report", True, True),
    "phase2_manifest.json":          ("manifest", True, True),
    "build_execution.json":          ("build_execution", False, False),
}
CANONICAL_ARTIFACTS = tuple(n for n, (_, _, canon) in ARTIFACT_SPEC.items() if canon)
PASS1_REQUIRED_ARTIFACTS = tuple(n for n, (_, req, _) in ARTIFACT_SPEC.items() if req)
NON_CANONICAL_OUTPUTS = tuple(n for n, (_, _, canon) in ARTIFACT_SPEC.items()
                              if not canon)

_MEDIA = {".jsonl": "application/x-ndjson", ".json": "application/json"}


class Pass1LineageError(RuntimeError):
    pass


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return "sha256:" + h.hexdigest()


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def build_config_digest(config: dict[str, Any]) -> str:
    return "bc1:" + hashlib.sha256(canonical_json(config).encode()).hexdigest()[:32]


def content_build_id(*, phase1_build_id: str, phase1_source_digest: str,
                     fsm_file_digests: dict[str, str],
                     build_config: dict[str, Any]) -> str:
    """Deterministic from semantic inputs. No clock, no host, no output path."""
    payload = {
        "schema_version": PHASE2_SCHEMA_VERSION,
        "producer_version": PHASE2_PRODUCER_VERSION,
        "builder_version": PASS1_BUILDER_VERSION,
        "protocol_model_version": PROTOCOL_MODEL_VERSION,
        "input_contract_version": PHASE2_INPUT_CONTRACT_VERSION,
        "fsm_input_contract_version": FSM_INPUT_CONTRACT_VERSION,
        "output_schema_version": PHASE2_OUTPUT_SCHEMA_VERSION,
        "phase1_build_id": phase1_build_id,
        "phase1_source_digest": phase1_source_digest,
        "fsm_file_digests": dict(sorted(fsm_file_digests.items())),
        "build_config_digest": build_config_digest(build_config),
    }
    return "p2b1:" + hashlib.sha256(canonical_json(payload).encode()).hexdigest()[:32]


def artifact_set_digest(digests: dict[str, str]) -> str:
    """The output counterpart of ``build_id``, over the CANONICAL artifacts only."""
    payload = {k: v for k, v in sorted(digests.items()) if k in CANONICAL_ARTIFACTS}
    return "p2as1:" + hashlib.sha256(canonical_json(payload).encode()).hexdigest()[:32]


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------

def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> int:
    n = 0
    with Path(path).open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")
            n += 1
    return n


def write_json(path: Path, obj: Any) -> None:
    Path(path).write_text(
        json.dumps(obj, sort_keys=True, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8")


def artifact_table(root: Path, build_id: str,
                  names: Iterable[str]) -> dict[str, dict[str, Any]]:
    """Digest every artifact by READING IT BACK FROM DISK, never from memory."""
    out: dict[str, dict[str, Any]] = {}
    for name in sorted(names):
        p = Path(root) / name
        if not p.is_file():
            continue
        record_type, required, canonical = ARTIFACT_SPEC[name]
        count = None
        if p.suffix == ".jsonl":
            with p.open(encoding="utf-8") as fh:
                count = sum(1 for line in fh if line.strip())
        out[name] = {
            "filename": name,
            "media_type": _MEDIA.get(p.suffix, "application/octet-stream"),
            "record_type": record_type,
            "schema_id": f"phase2.{record_type}/{PHASE2_SCHEMA_VERSION}",
            "required": required,
            "canonical": canonical,
            "record_count": count,
            "size_bytes": p.stat().st_size,
            "sha256": sha256_file(p),
            "build_id": build_id,
        }
    return out


# ---------------------------------------------------------------------------
# Verification of a finished directory (independent of the builder)
# ---------------------------------------------------------------------------

@dataclass
class OutputVerification:
    ok: bool
    checks: list[dict[str, Any]]
    problems: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "checks_passed": sum(1 for c in self.checks if c["ok"]),
                "checks_total": len(self.checks), "checks": self.checks,
                "problems": self.problems}


def verify_output_dir(root: str | Path) -> OutputVerification:
    """Re-read a finished output directory and check it against its own manifest.

    Deliberately independent of the build: it reads only what is on disk, so it can be
    run on an installed directory in a later session or a different checkout.
    """
    root = Path(root)
    checks: list[dict[str, Any]] = []
    problems: list[str] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"check": name, "ok": bool(ok), "detail": detail})
        if not ok:
            problems.append(f"{name}: {detail}")

    check("output_dir_exists", root.is_dir(), str(root))
    if not root.is_dir():
        return OutputVerification(False, checks, problems)

    mpath = root / "phase2_manifest.json"
    check("manifest_present", mpath.is_file(), "phase2_manifest.json")
    if not mpath.is_file():
        return OutputVerification(False, checks, problems)
    try:
        manifest = json.loads(mpath.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        check("manifest_parses", False, str(exc))
        return OutputVerification(False, checks, problems)
    check("manifest_parses", True)

    check("schema_version_supported",
          manifest.get("schema_version") == PHASE2_SCHEMA_VERSION,
          f"{manifest.get('schema_version')!r} vs {PHASE2_SCHEMA_VERSION!r}")

    missing = [n for n in PASS1_REQUIRED_ARTIFACTS if not (root / n).is_file()]
    check("required_artifacts_present", not missing, f"missing={missing}")

    declared: dict[str, Any] = manifest.get("artifacts") or {}
    check("artifact_table_present", bool(declared), f"{len(declared)} entries")

    bad = []
    for name, entry in sorted(declared.items()):
        p = root / name
        if not p.is_file():
            bad.append(f"{name}: declared but absent")
            continue
        actual = sha256_file(p)
        if actual != entry.get("sha256"):
            bad.append(f"{name}: on disk {actual} != declared {entry.get('sha256')}")
    check("artifact_digests_match", not bad, "; ".join(bad))

    build_id = manifest.get("build_id")
    mixed = [n for n, e in sorted(declared.items())
             if e.get("build_id") and e["build_id"] != build_id]
    check("no_mixed_build_artifacts", not mixed, f"mixed={mixed}")

    known = set(ARTIFACT_SPEC)
    extra = sorted(p.name for p in root.iterdir()
                   if p.is_file() and p.name not in known)
    check("no_undeclared_artifacts", not extra, f"undeclared={extra}")

    expected_asd = artifact_set_digest({n: e.get("sha256", "")
                                        for n, e in declared.items()})
    check("artifact_set_digest_matches",
          manifest.get("artifact_set_digest") == expected_asd,
          f"{manifest.get('artifact_set_digest')} vs recomputed {expected_asd}")

    nc = manifest.get("non_canonical_outputs") or []
    check("non_canonical_outputs_declared",
          sorted(nc) == sorted(NON_CANONICAL_OUTPUTS), f"{nc}")
    check("build_execution_excluded_from_digest_set",
          all(n not in CANONICAL_ARTIFACTS for n in NON_CANONICAL_OUTPUTS))

    vr = root / "phase2_validation_report.json"
    if vr.is_file():
        try:
            report = json.loads(vr.read_text(encoding="utf-8"))
            check("validation_report_passed", bool(report.get("passed")),
                  f"critical_failed={report.get('critical_failed')}")
        except json.JSONDecodeError as exc:
            check("validation_report_parses", False, str(exc))
    else:
        check("validation_report_present", False, "phase2_validation_report.json")

    lin = manifest.get("lineage") or {}
    check("lineage_binds_both_inputs",
          bool(lin.get("phase1_build_id")) and bool(lin.get("fsm_file_digests")),
          f"phase1_build_id={lin.get('phase1_build_id')!r}, "
          f"fsm_digests={len(lin.get('fsm_file_digests') or {})}")

    return OutputVerification(not problems, checks, problems)


# ---------------------------------------------------------------------------
# Staging and atomic install
# ---------------------------------------------------------------------------

def staging_dir_for(output_root: str | Path, build_id: str) -> Path:
    """A SIBLING of the output root, so the install is a rename on one filesystem."""
    out = Path(output_root)
    return out.parent / f"{out.name}.staging-{build_id.replace(':', '_')}"


def install(staging: Path, output_root: Path, *, on_existing: str = "archive") -> dict:
    """Install a validated staging directory with ONE rename.

    ``on_existing``: ``archive`` (default) renames the previous build to
    ``<root>.previous`` and NEVER deletes it; ``replace`` deletes it; ``fail`` refuses.
    """
    staging, output_root = Path(staging), Path(output_root)
    if not staging.is_dir():
        raise Pass1LineageError(f"staging directory missing: {staging}")
    result: dict[str, Any] = {"installed": str(output_root), "previous": None,
                              "on_existing": on_existing}
    if output_root.exists():
        if on_existing == "fail":
            raise Pass1LineageError(
                f"{output_root} exists and --on-existing=fail; refusing to touch it")
        prev = output_root.parent / f"{output_root.name}.previous"
        if on_existing == "archive":
            if prev.exists():
                shutil.rmtree(prev)
            os.rename(output_root, prev)
            result["previous"] = str(prev)
        elif on_existing == "replace":
            shutil.rmtree(output_root)
        else:
            raise Pass1LineageError(f"unknown --on-existing value {on_existing!r}")
    os.rename(staging, output_root)
    return result


# ============================================================================
#  phase_2.loaders
# ============================================================================
# Loaders & IO: Phase 1 graph, FSM sequence diagrams, JSONL helpers.
# ----------------------------------------------------------------------------

WHITESPACE_RE = re.compile(r"\s+")

JSONL_FILES = {
    "sections": "sections.jsonl",
    "pages": "pages.jsonl",
    "blocks": "blocks.jsonl",
    "source_units": "source_units.jsonl",
    "figures": "figures.jsonl",
    "tables": "tables.jsonl",
    "edges": "edges.jsonl",
}


def norm_text(text: Any) -> str:
    return WHITESPACE_RE.sub(" ", str(text or "")).strip()


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with Path(path).open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def _loader_write_jsonl(path: Path, rows: Iterable[dict[str, Any]], *, unique_key: Optional[str] = None) -> int:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    seen: set[str] = set()
    count = 0
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            if unique_key:
                v = row.get(unique_key)
                if v is None or str(v) in seen:
                    continue
                seen.add(str(v))
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            count += 1
    return count


def _loader_write_json(path: Path, obj: Any) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def build_lookup(rows: Iterable[dict[str, Any]], key: str) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        val = norm_text(row.get(key))
        if val:
            out[val] = row
    return out


# ---------------------------------------------------------------------------
# Phase 1 graph
# ---------------------------------------------------------------------------

class Phase1Graph:
    def __init__(self, phase1_root: Path) -> None:
        self.phase1_root = Path(phase1_root)
        self._raw: dict[str, list[dict[str, Any]]] = {}
        for key, filename in JSONL_FILES.items():
            path = self.phase1_root / filename
            if not path.exists():
                raise FileNotFoundError(path)
            self._raw[key] = read_jsonl(path)

        self.blocks_by_id = build_lookup(self._raw["blocks"], "block_id")
        self.source_units_by_id = build_lookup(self._raw["source_units"], "source_unit_id")
        self.tables_by_id = build_lookup(self._raw["tables"], "table_id")
        self.figures_by_id = build_lookup(self._raw["figures"], "figure_id")
        self.sections_by_id = build_lookup(self._raw["sections"], "section_id")

        # clause_id -> section row
        self.section_by_clause: dict[str, dict[str, Any]] = {}
        for s in self._raw["sections"]:
            cid = norm_text(s.get("clause_id"))
            if cid:
                self.section_by_clause[cid] = s

        # Phase 1 Pass 3 froze ONE canonical edge schema (source/relation/target).
        # The dual-format tolerance is gone: every row goes through the single
        # documented boundary adapter, which RAISES on a missing or legacy-spelled
        # field. A key mismatch can therefore no longer survive as an empty adjacency.
        self.outgoing_adj: dict[str, list[tuple[str, str]]] = defaultdict(list)
        self.incoming_adj: dict[str, list[tuple[str, str]]] = defaultdict(list)
        for i, edge in enumerate(self._raw["edges"], 1):
            src, rel, dst = normalize_phase1_edge(edge, where=f"edges.jsonl:{i}")
            src, rel, dst = norm_text(src), norm_text(rel), norm_text(dst)
            self.outgoing_adj[src].append((rel, dst))
            self.incoming_adj[dst].append((rel, src))
        if self._raw["edges"] and not self.outgoing_adj:
            raise Phase1ContractError(
                f"Phase 1 edges.jsonl has {len(self._raw['edges'])} rows but produced "
                f"no adjacency. Refusing to load an empty graph.")

    @property
    def sections(self) -> list[dict[str, Any]]:
        return self._raw["sections"]

    @property
    def blocks(self) -> list[dict[str, Any]]:
        return self._raw["blocks"]

    @property
    def source_units(self) -> list[dict[str, Any]]:
        return self._raw["source_units"]

    @property
    def figures(self) -> list[dict[str, Any]]:
        return self._raw["figures"]

    @property
    def tables(self) -> list[dict[str, Any]]:
        return self._raw["tables"]

    def section_title(self, section_id: Optional[str]) -> Optional[str]:
        rec = self.sections_by_id.get(section_id or "")
        return norm_text(rec.get("title")) if rec else None


# ---------------------------------------------------------------------------
# FSM sequence diagrams (all four modes)
# ---------------------------------------------------------------------------

@dataclass
class FSMTransition:
    fsm_id: str
    mode: str
    tid: Any
    from_label: str
    to_label: str
    evcc_refs: list[str] = field(default_factory=list)
    secc_refs: list[str] = field(default_factory=list)
    is_self_loop: bool = False


@dataclass
class FSM:
    mode: str
    fsm_id: str
    title: str
    states: dict[str, str] = field(default_factory=dict)        # id -> label
    transitions: list[FSMTransition] = field(default_factory=list)
    entry_state: Optional[str] = None
    exit_state: Optional[str] = None


class FSMStore:
    MODE_KEYWORDS = {"acdp": "ACDP", "wpt": "WPT", "ac": "AC", "dc": "DC"}  # acdp before ac

    def __init__(self, fsm_dir: Optional[Path] = None) -> None:
        self.fsms: list[FSM] = []
        if fsm_dir and Path(fsm_dir).is_dir():
            for path in sorted(Path(fsm_dir).glob("*_sequence.json")):
                try:
                    self._load(json.loads(path.read_text(encoding="utf-8")), path.name)
                except Exception as exc:  # noqa: BLE001
                    print(f"[FSM] failed to load {path}: {exc}", flush=True)

    @property
    def loaded(self) -> bool:
        return bool(self.fsms)

    def _infer_mode(self, filename: str, data: dict[str, Any]) -> str:
        hay = (filename + " " + str(data.get("title", ""))).lower()
        for kw, mode in self.MODE_KEYWORDS.items():
            if kw in hay:
                return mode
        return "COMMON"

    def _load(self, data: dict[str, Any], filename: str) -> None:
        mode = self._infer_mode(filename, data)
        fsm = FSM(mode=mode, fsm_id=str(data.get("fsm_id") or data.get("title") or filename),
                  title=str(data.get("title", "")))
        for st in data.get("states", []):
            sid, label = st.get("id", ""), st.get("label", "")
            if label:
                fsm.states[sid] = label
        for tr in data.get("transitions", []):
            # skip non-standard typed transitions (e.g. optional_parallel_feature)
            if isinstance(tr.get("id"), str) and tr.get("type"):
                continue
            frm = fsm.states.get(tr.get("from", ""), tr.get("from", ""))
            to = fsm.states.get(tr.get("to", ""), tr.get("to", ""))
            fsm.transitions.append(FSMTransition(
                fsm_id=fsm.fsm_id, mode=mode, tid=tr.get("id", ""),
                from_label=frm, to_label=to,
                evcc_refs=[r for r in tr.get("evcc_refs", []) if r],
                secc_refs=[r for r in tr.get("secc_refs", []) if r],
                is_self_loop=(frm == to),
            ))
        entry = data.get("entry_point", {}) or {}
        exit_pt = data.get("exit_point", {}) or {}
        fsm.entry_state = entry.get("target_state")
        fsm.exit_state = exit_pt.get("source_state")
        self.fsms.append(fsm)

    def requirement_modes(self) -> dict[str, set[str]]:
        """requirement_id -> set of modes it participates in (from evcc/secc refs)."""
        out: dict[str, set[str]] = defaultdict(set)
        for fsm in self.fsms:
            for tr in fsm.transitions:
                for rid in tr.evcc_refs + tr.secc_refs:
                    out[rid].add(fsm.mode)
        return out

    def state_modes(self) -> dict[str, set[str]]:
        out: dict[str, set[str]] = defaultdict(set)
        for fsm in self.fsms:
            for label in fsm.states.values():
                out[label].add(fsm.mode)
        return out

    def summary(self) -> str:
        return ("FSMStore: " + ", ".join(
            f"{f.mode}({len(f.states)}s/{len(f.transitions)}t)" for f in self.fsms))
