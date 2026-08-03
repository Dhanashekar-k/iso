"""Phase 1 — build identity, artifact digests, staging and install.

`build_id` is deterministic from semantic inputs: no wall clock, no host, no output path.
`artifact_set_digest` is the output counterpart. Nothing is ever written into the
installed output directory: a build stages into a sibling directory, validates the
complete result and installs with ONE os.rename, so a failed build leaves the installed
directory byte-identical.

"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Optional
from collections import defaultdict
from typing import Any, Iterable


# ============================================================================
#  phase_1.lineage
# ============================================================================
# Phase 1 Pass 3 — build lineage, artifact integrity and the frozen output contract.
#
# This module owns everything Phase 2 must be able to check *before* it reads a single
# Phase 1 record:
#
# * the frozen ``phase1-v3`` schema version and the producer version that emits it;
# * a **deterministic** build identity derived from semantic inputs only
#   (``content_build_id``) plus an ``artifact_set_digest`` derived from the produced
#   bytes -- neither uses a wall clock;
# * the artifact table: every canonical file, its record type, count, SHA-256 digest,
#   schema id and required/optional status;
# * :func:`verify_output_dir`, an *independent* re-verification that reads the directory
#   back from disk and recomputes everything it checks (it never trusts the metadata it
#   is verifying);
# * :func:`install_output_dir`, the clean-temp-dir -> validate -> single-rename install
#   that makes a partially regenerated or mixed-build directory impossible to produce.
#
# Design rules (Pass 3):
#
# 1. **No wall clock in canonical content.** Execution metadata (start time, host,
#    absolute paths, the interpreter) lives in ``build_execution.json``, which is
#    explicitly NON-canonical and is excluded from both the digest set and the
#    deterministic-identity computation.
# 2. **No absolute paths in canonical content.** Paths are normalised to a
#    repository-relative *logical* path so two builds of the same source on different
#    machines are byte-identical.
# 3. **Digests are recomputed from disk.** A gate that reads the same in-memory buffer
#    it is meant to verify proves nothing.
# 4. **Manifest-level digests, not per-row.** Row-level lineage is carried only where
#    Phase 2 genuinely uses it for mixing detection (``sections.jsonl``,
#    ``normative_units.jsonl``, ``pages.jsonl``).
# ----------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Frozen versions
# ---------------------------------------------------------------------------

#: The frozen Phase 1 output schema. Pass 1 and Pass 2 made material, breaking
#: changes to the records Phase 2 consumes (table rows recovered and renumbered,
#: `requirement_refs` no longer carrying the record's own definition id,
#: `is_semantic_evidence` / `discourse_role` added on every block, `references_clause`
#: grown 18 -> 882, new abbreviation nodes). Continuing to advertise `phase1-v2`
#: would let a Phase 2 built against the old contract load the new artifacts silently.
#:
#: `phase1-v4` (Package D, 2026-07-31): the character-budget `text_units.jsonl` chunk
#: layer is REPLACED by `source_units.jsonl`, the canonical source-unit layer. A source
#: unit carries exactly one discourse role, never overlaps a typed record, repairs OCR
#: sentence splits inside ordinary prose, and has a content-derived id rather than an
#: encounter-order one. A v3 consumer reading a v4 directory would mis-read both the
#: population and the ids, so v3 is no longer advertised.
PHASE1_SCHEMA_VERSION = "phase1-v4"

#: Versions of the output schema this producer knows how to emit. A build whose
#: manifest declares anything else is rejected by `verify_output_dir`.
SUPPORTED_SCHEMA_VERSIONS = ("phase1-v4",)

#: Identity of the code that produced the artifacts. Part of the build identity, so
#: a producer change with an unchanged source yields a different `content_build_id`.
PHASE1_PRODUCER = "phase-1-md-pipeline"
PHASE1_PRODUCER_VERSION = f"{PHASE1_PRODUCER}/4.0.0"

#: The ONE canonical edge schema. Phase 1 emits exactly these keys; the Phase 2
#: boundary accepts exactly these keys. There is no second (src/rel/dst) format.
PHASE1_EDGE_SCHEMA_VERSION = "phase1.edge/v1"
EDGE_KEYS: tuple[str, str, str] = ("source", "relation", "target")

#: Legacy key spellings that a Phase 1 build MUST NOT emit. Kept here so the
#: boundary can name them in its error message instead of silently coping.
REJECTED_EDGE_KEY_ALIASES: tuple[str, ...] = ("src", "rel", "dst")

MANIFEST_NAME = "manifest.json"

#: Written by the build, deliberately NOT canonical: it carries the wall clock, the
#: absolute paths and the host. Excluded from the digest set and from every
#: determinism comparison. Nothing downstream may read it for semantics.
EXECUTION_LOG_NAME = "build_execution.json"


# ---------------------------------------------------------------------------
# Artifact table
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ArtifactSpec:
    filename: str
    media_type: str
    record_type: str            # the node/record kind one line (or one element) holds
    schema_id: str              # versioned per-record schema identifier
    required: bool
    counted: bool               # record_count is meaningful for this artifact
    container: str              # "jsonl" | "json_array" | "json_object"


def _jsonl(name: str, record_type: str, *, required: bool = True) -> ArtifactSpec:
    return ArtifactSpec(filename=f"{name}.jsonl", media_type="application/x-ndjson",
                        record_type=record_type,
                        schema_id=f"phase1.{record_type}/{PHASE1_SCHEMA_VERSION}",
                        required=required, counted=True, container="jsonl")


ARTIFACT_SPECS: tuple[ArtifactSpec, ...] = (
    # --- canonical JSONL record streams -----------------------------------
    _jsonl("sections", "section"),
    _jsonl("pages", "page"),
    _jsonl("blocks", "block"),
    _jsonl("source_units", "source_unit"),
    _jsonl("figures", "figure"),
    _jsonl("tables", "table"),
    _jsonl("definitions", "definition"),
    _jsonl("requirements_index", "requirement"),
    _jsonl("normative_units", "normative_unit"),
    _jsonl("nodes", "node"),
    _jsonl("edges", "edge"),
    # --- canonical JSON side artifacts ------------------------------------
    ArtifactSpec("artifact_catalog.json", "application/json", "artifact_catalog",
                 f"phase1.artifact_catalog/{PHASE1_SCHEMA_VERSION}", True, False, "json_object"),
    ArtifactSpec("reference_index.json", "application/json", "reference_occurrence",
                 f"phase1.reference_index/{PHASE1_SCHEMA_VERSION}", True, True, "json_array"),
    ArtifactSpec("clause_reference_index.json", "application/json", "clause_reference_occurrence",
                 f"phase1.clause_reference_index/{PHASE1_SCHEMA_VERSION}", True, True, "json_array"),
    ArtifactSpec("knowledge_base.json", "application/json", "knowledge_base",
                 f"phase1.knowledge_base/{PHASE1_SCHEMA_VERSION}", True, False, "json_object"),
    ArtifactSpec("validation_report.json", "application/json", "validation_report",
                 f"phase1.validation_report/{PHASE1_SCHEMA_VERSION}", True, False, "json_object"),
)

ARTIFACT_BY_NAME: dict[str, ArtifactSpec] = {a.filename: a for a in ARTIFACT_SPECS}

#: Order in which digests are computed. `validation_report.json` is digested last
#: because it *contains* the digests of everything before it; the manifest is written
#: last of all and is the index, so it is not a member of its own digest set.
DIGEST_ORDER: tuple[str, ...] = tuple(a.filename for a in ARTIFACT_SPECS
                                      if a.filename != "validation_report.json") \
                                + ("validation_report.json",)

REQUIRED_ARTIFACTS: tuple[str, ...] = tuple(a.filename for a in ARTIFACT_SPECS if a.required)

#: Files allowed to exist in an installed output directory. Anything else is an
#: undeclared artifact and fails the `no_undeclared_artifacts` gate.
ALLOWED_FILES: frozenset[str] = frozenset(
    [a.filename for a in ARTIFACT_SPECS] + [MANIFEST_NAME, EXECUTION_LOG_NAME])

#: Artifacts that carry per-row lineage. Phase 2's boundary uses these to detect a
#: file copied in from a different Phase 1 run even when the manifest was copied too.
ROW_LINEAGE_ARTIFACTS: tuple[str, ...] = ("sections.jsonl", "normative_units.jsonl",
                                          "pages.jsonl")


# ---------------------------------------------------------------------------
# Digests and canonical encoding
# ---------------------------------------------------------------------------

def canonical_json_bytes(obj: Any) -> bytes:
    """Stable encoding used for every identity computation in this module."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def sha256_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return "sha256:" + h.hexdigest()


def sha256_obj(obj: Any) -> str:
    return sha256_bytes(canonical_json_bytes(obj))


# ---------------------------------------------------------------------------
# Path normalisation — canonical content is never build-location dependent
# ---------------------------------------------------------------------------

def repo_root() -> Path:
    """The repository root (the directory that contains the `phase1` package).

    `logical_path` normalises against this so that canonical artifact content is
    never build-location dependent. It must resolve to the directory the input
    markdown is relative to, or every source path silently becomes
    `external:<basename>` and the artifact-set digest moves.
    """
    return Path(__file__).resolve().parents[1]


def logical_path(path: str | Path, *, root: Optional[Path] = None) -> str:
    """Normalise an absolute filesystem path to a build-location independent value.

    Inside the repository -> a POSIX repo-relative path (`iso_summaries.md`).
    Outside it -> `external:<basename>`; the absolute path is recorded only in the
    non-canonical execution log. Two builds of the same bytes from different
    checkouts therefore produce identical canonical artifacts.
    """
    p = Path(path).resolve()
    base = (root or repo_root()).resolve()
    try:
        return p.relative_to(base).as_posix()
    except ValueError:
        return f"external:{p.name}"


# ---------------------------------------------------------------------------
# Build identity
# ---------------------------------------------------------------------------

def semantic_build_config(args: Any) -> dict[str, Any]:
    """The build knobs that can change the produced records.

    Deliberately excludes `output_root`, `kb_output` and `no_gate`: where the output
    is written and whether the process exits non-zero do not change the artifacts, so
    they must not change the build identity.
    """
    return {
        "no_section_text": bool(getattr(args, "no_section_text", False)),
        "edge_schema_version": PHASE1_EDGE_SCHEMA_VERSION,
        "edge_keys": list(EDGE_KEYS),
    }


def config_digest(config: dict[str, Any]) -> str:
    return sha256_obj(config)


def content_build_id(*, schema_version: str, producer_version: str,
                     source_digest: str, build_config_digest: str) -> str:
    """Deterministic identity of *what this build means*.

    Same source + same configuration + same schema + same producer => same id.
    A changed source or a meaningful configuration change => different id.
    There is no wall clock, host name or output path in the input.
    """
    payload = {
        "schema_version": schema_version,
        "producer_version": producer_version,
        "source_digest": source_digest,
        "build_config_digest": build_config_digest,
    }
    return "b1:" + hashlib.sha256(canonical_json_bytes(payload)).hexdigest()[:32]


def artifact_set_digest(digests: dict[str, str]) -> str:
    """Identity of the produced bytes: one digest over (filename, digest) pairs.

    This is the *output* counterpart of `content_build_id`. A build whose inputs are
    identical but whose outputs differ (a producer bug, a partially written file)
    keeps its `content_build_id` and changes this.
    """
    return "as1:" + hashlib.sha256(
        canonical_json_bytes(sorted(digests.items()))).hexdigest()[:32]


# ---------------------------------------------------------------------------
# Artifact table construction
# ---------------------------------------------------------------------------

def _record_count(path: Path, spec: ArtifactSpec) -> Optional[int]:
    if not spec.counted:
        return None
    if spec.container == "jsonl":
        n = 0
        with path.open(encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    n += 1
        return n
    payload = json.loads(path.read_text(encoding="utf-8"))
    return len(payload) if isinstance(payload, (list, dict)) else None


def build_artifact_table(root: str | Path, *, build_id: str,
                         names: Iterable[str] = DIGEST_ORDER) -> dict[str, dict[str, Any]]:
    """Digest + describe every artifact present in ``root``, reading it from disk."""
    root = Path(root)
    table: dict[str, dict[str, Any]] = {}
    for name in names:
        spec = ARTIFACT_BY_NAME[name]
        path = root / name
        if not path.is_file():
            if spec.required:
                raise FileNotFoundError(f"required Phase 1 artifact missing: {name}")
            continue
        table[name] = {
            "filename": name,
            "media_type": spec.media_type,
            "record_type": spec.record_type,
            "schema_id": spec.schema_id,
            "required": spec.required,
            "record_count": _record_count(path, spec),
            "size_bytes": path.stat().st_size,
            "sha256": sha256_file(path),
            "build_id": build_id,
        }
    return table


# ---------------------------------------------------------------------------
# Independent verification of an installed (or staged) output directory
# ---------------------------------------------------------------------------

@dataclass
class VerifyReport:
    root: str
    ok: bool = True
    problems: list[str] = field(default_factory=list)
    checks: dict[str, bool] = field(default_factory=dict)
    schema_version: Optional[str] = None
    build_id: Optional[str] = None
    source_digest: Optional[str] = None

    def fail(self, check: str, message: str) -> None:
        self.ok = False
        self.checks[check] = False
        self.problems.append(f"[{check}] {message}")

    def passed(self, check: str) -> None:
        self.checks.setdefault(check, True)

    def to_dict(self) -> dict[str, Any]:
        return {"root": self.root, "ok": self.ok, "checks": self.checks,
                "problems": self.problems, "schema_version": self.schema_version,
                "build_id": self.build_id, "source_digest": self.source_digest}


class OutputContractError(ValueError):
    """An output directory is missing, stale, mixed, tampered with or incompatible."""


def verify_output_dir(root: str | Path, *, source_path: str | Path | None = None,
                      require_validation_passed: bool = True,
                      strict: bool = False) -> VerifyReport:
    """Re-verify a Phase 1 output directory from disk, trusting nothing.

    Every value this checks is recomputed here (file digests, the build identity, the
    artifact-set digest, the record counts). The manifest is the *claim*; the files
    are the evidence.

    ``strict=True`` raises :class:`OutputContractError` on the first problem.
    """
    root = Path(root)
    rep = VerifyReport(root=str(root))

    def bad(check: str, msg: str) -> None:
        rep.fail(check, msg)
        if strict:
            raise OutputContractError(f"{root}: {msg}")

    if not root.is_dir():
        raise OutputContractError(f"output dir does not exist: {root}")

    manifest_path = root / MANIFEST_NAME
    if not manifest_path.is_file():
        bad("manifest_present", f"{MANIFEST_NAME} is missing (partially regenerated dir?)")
        return rep
    rep.passed("manifest_present")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        bad("manifest_parses", f"{MANIFEST_NAME} malformed: {exc}")
        return rep
    rep.passed("manifest_parses")

    lineage = manifest.get("lineage") or {}
    rep.schema_version = manifest.get("schema_version")
    rep.build_id = lineage.get("build_id")
    rep.source_digest = lineage.get("source_digest")

    # --- 1. schema version ------------------------------------------------
    if rep.schema_version not in SUPPORTED_SCHEMA_VERSIONS:
        bad("schema_version_supported",
            f"schema_version={rep.schema_version!r} not in {SUPPORTED_SCHEMA_VERSIONS}")
    else:
        rep.passed("schema_version_supported")

    # --- 2. build identity is internally consistent (recomputed) ----------
    recomputed = None
    if lineage.get("source_digest") and lineage.get("build_config_digest"):
        recomputed = content_build_id(
            schema_version=str(manifest.get("schema_version")),
            producer_version=str(lineage.get("producer_version")),
            source_digest=str(lineage.get("source_digest")),
            build_config_digest=str(lineage.get("build_config_digest")))
        if recomputed != lineage.get("content_build_id"):
            bad("build_identity_consistent",
                f"content_build_id={lineage.get('content_build_id')} but recomputing it "
                f"from the declared inputs gives {recomputed}")
        elif lineage.get("build_id") != lineage.get("content_build_id"):
            bad("build_identity_consistent",
                "build_id != content_build_id (the build identity must be the "
                "deterministic content identity)")
        else:
            rep.passed("build_identity_consistent")
    else:
        bad("build_identity_consistent",
            "manifest lineage is missing source_digest / build_config_digest")

    # the declared build config must actually hash to the declared digest
    declared_cfg = lineage.get("build_config")
    if isinstance(declared_cfg, dict):
        if config_digest(declared_cfg) != lineage.get("build_config_digest"):
            bad("build_config_digest_matches",
                "build_config_digest does not match the declared build_config")
        else:
            rep.passed("build_config_digest_matches")

    # --- 3. required artifacts present ------------------------------------
    missing = [n for n in REQUIRED_ARTIFACTS if not (root / n).is_file()]
    if missing:
        bad("required_artifacts_present",
            f"missing required artifact(s): {', '.join(missing)}")
    else:
        rep.passed("required_artifacts_present")

    # --- 4. every declared digest matches the file on disk ----------------
    declared: dict[str, dict[str, Any]] = manifest.get("artifacts") or {}
    if not declared:
        bad("artifact_digests_match", "manifest declares no artifacts table")
    else:
        mismatches: list[str] = []
        for name, entry in sorted(declared.items()):
            path = root / name
            if not path.is_file():
                mismatches.append(f"{name}: declared but absent")
                continue
            actual = sha256_file(path)
            if actual != entry.get("sha256"):
                mismatches.append(f"{name}: digest {actual} != declared {entry.get('sha256')}")
                continue
            size = path.stat().st_size
            if entry.get("size_bytes") is not None and size != entry["size_bytes"]:
                mismatches.append(f"{name}: size {size} != declared {entry['size_bytes']}")
        if mismatches:
            bad("artifact_digests_match", "; ".join(mismatches[:10]))
        else:
            rep.passed("artifact_digests_match")

        # --- 5. artifact-set digest over the recomputed digests -----------
        recomputed_set = artifact_set_digest(
            {n: sha256_file(root / n) for n in declared if (root / n).is_file()})
        if recomputed_set != manifest.get("artifact_set_digest"):
            bad("artifact_set_digest_matches",
                f"artifact_set_digest={manifest.get('artifact_set_digest')} but the "
                f"files on disk hash to {recomputed_set}")
        else:
            rep.passed("artifact_set_digest_matches")

        # --- 6. no artifact claims a different build -----------------------
        foreign = sorted({f"{n}:{e.get('build_id')}" for n, e in declared.items()
                          if e.get("build_id") != rep.build_id})
        if foreign:
            bad("no_mixed_build_artifacts",
                f"artifact(s) declare a different build_id: {', '.join(foreign[:10])}")
        else:
            rep.passed("no_mixed_build_artifacts")

    # --- 7. nothing undeclared in the directory ---------------------------
    present = {p.name for p in root.iterdir() if p.is_file()}
    undeclared = sorted(present - set(declared) - {MANIFEST_NAME, EXECUTION_LOG_NAME})
    if undeclared:
        bad("no_undeclared_artifacts",
            f"undeclared file(s) in the output directory: {', '.join(undeclared[:10])}")
    else:
        rep.passed("no_undeclared_artifacts")

    # --- 8. row-level lineage agrees with the manifest --------------------
    row_problems: list[str] = []
    for name in ROW_LINEAGE_ARTIFACTS:
        path = root / name
        if not path.is_file():
            continue
        with path.open(encoding="utf-8") as fh:
            for i, line in enumerate(fh, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError as exc:
                    row_problems.append(f"{name}:{i} malformed JSON: {exc}")
                    break
                bid = row.get("build_id")
                if bid is not None and bid != rep.build_id:
                    row_problems.append(
                        f"{name}:{i} build_id={bid} != manifest {rep.build_id}")
                    break
                sd = row.get("source_digest")
                if sd is not None and rep.source_digest and sd != rep.source_digest:
                    row_problems.append(
                        f"{name}:{i} source_digest={sd} != manifest {rep.source_digest}")
                    break
    if row_problems:
        bad("row_lineage_consistent", "; ".join(row_problems[:10]))
    else:
        rep.passed("row_lineage_consistent")

    # --- 9. edge schema ---------------------------------------------------
    edge_schema = manifest.get("edge_schema") or {}
    if tuple(edge_schema.get("keys") or ()) != EDGE_KEYS:
        bad("edge_schema_contract",
            f"manifest edge_schema.keys={edge_schema.get('keys')} != {list(EDGE_KEYS)}")
    elif edge_schema.get("version") != PHASE1_EDGE_SCHEMA_VERSION:
        bad("edge_schema_contract",
            f"edge_schema.version={edge_schema.get('version')!r} != "
            f"{PHASE1_EDGE_SCHEMA_VERSION!r}")
    else:
        rep.passed("edge_schema_contract")

    # --- 10. the source really is the source ------------------------------
    if source_path is not None:
        p = Path(source_path)
        if not p.is_file():
            bad("source_digest_matches_input", f"declared source not found: {p}")
        else:
            actual = sha256_file(p)
            if actual != rep.source_digest:
                bad("source_digest_matches_input",
                    f"{p} hashes to {actual} but the manifest declares {rep.source_digest}")
            else:
                rep.passed("source_digest_matches_input")

    # --- 11. the build's own gates passed ---------------------------------
    if require_validation_passed:
        vpath = root / "validation_report.json"
        if not vpath.is_file():
            bad("validation_passed", "validation_report.json missing")
        else:
            try:
                vr = json.loads(vpath.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                bad("validation_passed", f"validation_report.json malformed: {exc}")
            else:
                if not vr.get("passed"):
                    failed = [g["name"] for g in vr.get("gates", [])
                              if g.get("critical") and not g.get("passed")]
                    bad("validation_passed", f"critical gates failed: {failed}")
                else:
                    rep.passed("validation_passed")

    return rep


# ---------------------------------------------------------------------------
# Staging + atomic install
# ---------------------------------------------------------------------------

def stage_dir(dest: str | Path) -> Path:
    """Create a clean, empty sibling staging directory for ``dest``.

    A sibling (not /tmp) so the final install is a same-filesystem rename and
    therefore a single atomic directory-level operation.
    """
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=f".{dest.name}.staging-", dir=str(dest.parent)))


def next_archive_path(dest: Path) -> Path:
    """`<dest>.previous`, then `.previous.2`, `.previous.3`, ... Never reuses a name.

    Superseded output is *renamed, never deleted*: a Phase 1 output directory can be
    the only copy of a build a report cites, and this pass must not destroy one.
    """
    cand = dest.with_name(dest.name + ".previous")
    n = 2
    while cand.exists():
        cand = dest.with_name(f"{dest.name}.previous.{n}")
        n += 1
    return cand


def read_existing_identity(dest: str | Path) -> Optional[dict[str, Any]]:
    """Lineage of a build already installed at ``dest``, or None."""
    mpath = Path(dest) / MANIFEST_NAME
    if not mpath.is_file():
        return None
    try:
        manifest = json.loads(mpath.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"unreadable": True}
    lineage = manifest.get("lineage") or {}
    return {
        "schema_version": manifest.get("schema_version"),
        "build_id": lineage.get("build_id"),
        "source_digest": lineage.get("source_digest"),
        "artifact_set_digest": manifest.get("artifact_set_digest"),
        "producer_version": lineage.get("producer_version"),
    }


def install_output_dir(staging: str | Path, dest: str | Path, *,
                       on_existing: str = "archive") -> dict[str, Any]:
    """Install a validated staging directory at ``dest`` in one rename.

    ``on_existing``:
      * ``archive`` (default) — an existing directory is renamed to
        ``<dest>.previous`` (then ``.previous.2``, ...). Nothing is deleted.
      * ``replace`` — an existing directory is deleted. Explicit opt-in only.
      * ``fail`` — refuse to install over an existing directory.

    There is no partial state: either the rename happens and ``dest`` is exactly the
    validated staging content, or ``dest`` is untouched and the staging directory is
    left in place for inspection.
    """
    staging = Path(staging)
    dest = Path(dest)
    if on_existing not in ("archive", "replace", "fail"):
        raise ValueError(f"unknown on_existing mode: {on_existing!r}")
    result: dict[str, Any] = {"installed_at": str(dest), "replaced": None,
                              "archived_to": None, "mode": on_existing}
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        result["replaced"] = read_existing_identity(dest)
        if on_existing == "fail":
            raise OutputContractError(
                f"{dest} already exists and on_existing='fail'. Existing build: "
                f"{result['replaced']}")
        if on_existing == "replace":
            shutil.rmtree(dest)
        else:
            archive = next_archive_path(dest)
            os.rename(dest, archive)
            result["archived_to"] = str(archive)
    os.rename(staging, dest)
    return result


# ============================================================================
#  phase_1.kb_writer
# ============================================================================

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
        source_units: list[dict[str, Any]],
        figures: list[dict[str, Any]],
        tables: list[dict[str, Any]],
        manifest: dict[str, Any],
        requirements: list[dict[str, Any]] | None = None,
    ) -> None:
        # Pass 3: `manifest` is the LINEAGE subset (schema_version, lineage, stats),
        # not the full manifest -- the full manifest carries the artifact digest table
        # including this file's own digest, which cannot exist before this file does.
        self.sections = sections
        self.pages = pages
        self.blocks = blocks
        self.source_units = source_units
        self.figures = figures
        self.tables = tables
        self.manifest = manifest
        # Pass 2 / E: the canonical requirement records. The KB used to build its
        # `requirements` map from the (then unfiltered) `requirement_refs` field,
        # which re-conflated definitions with citations and published a
        # permanently-null `bbox`. The canonical index is the only authority for the
        # definition/reference split, so the KB now derives from it.
        self.requirements = requirements or []

    def build(self, *, include_section_text: bool = True, block_preview_words: int = 8) -> dict[str, Any]:
        blocks_by_section: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for block in self.blocks:
            section_id = block.get("section_id")
            if section_id:
                blocks_by_section[str(section_id)].append(block)

        blocks_by_id = {str(b.get("block_id")): b for b in self.blocks}

        def _occurrence(block_id: Any, role: str) -> dict[str, Any]:
            blk = blocks_by_id.get(str(block_id), {})
            return {
                "role": role,
                "block_id": block_id,
                "section_id": blk.get("section_id"),
                "block_label": blk.get("block_label"),
                "page": blk.get("page_index"),
                "text": blk.get("text", ""),
            }

        requirement_rows: dict[str, dict[str, Any]] = {}
        for req in self.requirements:
            rid = str(req.get("requirement_id"))
            selected = req.get("selected_definition_occurrence")
            occurrences = [_occurrence(bid, "definition")
                           for bid in (req.get("definition_occurrence_ids") or [])]
            occurrences += [_occurrence(bid, "reference")
                            for bid in (req.get("reference_occurrence_ids") or [])]
            requirement_rows[rid] = {
                "requirement_id": rid,
                "role_status": req.get("role_status"),
                "definition_ownership": req.get("definition_ownership"),
                "definition_occurrence": selected,
                "definition_kind": req.get("definition_kind"),
                "normative_text": req.get("normative_text"),
                "normative_completeness": req.get("normative_completeness"),
                "duplicate_class": req.get("duplicate_class"),
                "definition_count": req.get("definition_count"),
                "reference_count": req.get("reference_count"),
                "occurrences": occurrences,
            }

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
            local_requirement_ids = sorted(
                {rid for b in sec_blocks
                 for rid in (b.get("requirement_ids_mentioned")
                             or (list(b.get("requirement_defs") or [])
                                 + list(b.get("requirement_refs") or [])))})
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
            # Pass 3 / F13: NO wall clock. `generated_at` used to sit here and made
            # two builds of identical input compare unequal, so the KB could never be
            # part of a byte-level determinism check. Execution time now lives ONLY in
            # the non-canonical build_execution.json; identity is the deterministic
            # `lineage.build_id` below.
            "meta": {
                "schema_version": "phase1-shared-v2",
                "phase1_schema_version": self.manifest.get("schema_version"),
                "lineage": self.manifest.get("lineage"),
                "phase1_stats": self.manifest.get("stats"),
                "total_pages": len(self.pages),
            },
            "sections": section_rows,
            "requirements": dict(sorted(requirement_rows.items())),
            "tables": self.tables,
            "figures": self.figures,
            "stats": {
                "total_sections": len(self.sections),
                "total_blocks": len(self.blocks),
                "total_source_units": len(self.source_units),
                "total_figures": len(self.figures),
                "total_tables": len(self.tables),
                "total_requirements": len(requirement_rows),
                "total_requirement_occurrences": sum(
                    len(v["occurrences"]) for v in requirement_rows.values()),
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
