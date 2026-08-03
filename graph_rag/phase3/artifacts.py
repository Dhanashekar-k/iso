"""Canonical serialisation, digests, identities and the one manifest.

Everything that turns a Python object into bytes on disk goes through this
module, so the bytes cannot drift by caller.  The rules, all load-bearing:

* ``canonical_json`` — ``sort_keys=True``, ``ensure_ascii=False``,
  ``separators=(",", ":")``.  Key order is therefore never a source of
  difference, and the corpus's em-dashes and arrows survive as UTF-8.
* JSONL — one ``canonical_json`` record per line, every line terminated with
  ``"\\n"`` including the last.  An empty record list is a zero-byte file.
* Every digest is computed by **reading the file back from disk**, never from
  the in-memory object that was serialised.  A serialiser bug that writes
  something other than what it hashed is then impossible.
* Paths that reach an artifact are relativised through ``logical_path`` so an
  artifact never records where the machine kept the repository.

There is no staging directory, no build lock and no install transaction.  The
previous implementation had all three because five separate build commands
wrote into one output tree from separate processes.  ``python -m phase3 build``
is one process; a temporary directory plus one rename is enough to make a
half-written tree impossible, and that is what :class:`OutputTree` does.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import phase3

# --------------------------------------------------------------------------
# serialisation
# --------------------------------------------------------------------------


def canonical_json(obj: Any) -> str:
    """The one compact form.  Used for digests and for every JSONL record."""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def pretty_json(obj: Any) -> str:
    """The one readable form, with exactly one trailing newline."""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, indent=2) + "\n"


# --------------------------------------------------------------------------
# digests
# --------------------------------------------------------------------------


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def digest_of(obj: Any) -> str:
    return sha256_text(canonical_json(obj))


# --------------------------------------------------------------------------
# paths
# --------------------------------------------------------------------------


def normalise_path(path: str | Path) -> Path:
    """Absolute and lexically normal, but **not** symlink-resolved.

    A symlinked output directory is a deployment detail.  Resolving symlinks
    would make the same logical build produce different recorded paths on two
    machines that mount the repository differently.
    """
    return Path(os.path.abspath(os.path.normpath(str(path))))


def logical_path(path: str | Path, root: str | Path) -> str:
    """Repository-relative POSIX string, or ``<external>/<leaf>``.

    The fallback keeps the leaf name only: an artifact must never carry a home
    directory, a temp directory or a job id.
    """
    root_p = normalise_path(root)
    p = normalise_path(path)
    try:
        return p.relative_to(root_p).as_posix()
    except ValueError:
        return f"<external>/{p.name}"


#: Anchored patterns, not substrings.  The corpus IS technical text: a naive
#: ``"C:\\"`` marker fires on a spec sentence that ends in a colon followed by
#: an escaped newline, and a naive ``/home`` marker fires on prose.
_MACHINE_PATTERNS: tuple[tuple[str, "re.Pattern[str]"], ...] = (
    ("posix_home_path", re.compile(r"(?<![\w.])/(?:home|Users)/[\w.\-]+")),
    ("posix_temp_path", re.compile(r"(?<![\w.])/(?:tmp|var/folders)/[\w.\-]+")),
    ("windows_path", re.compile(r"(?<![A-Za-z0-9_])[A-Za-z]:\\{1,2}[\w.\-]")),
    ("slurm_variable", re.compile(r"SLURM_[A-Z_]+")),
    ("cuda_device", re.compile(r"CUDA_VISIBLE_DEVICES")),
)


def scan_for_machine_values(text: str, repo_root: str | Path) -> list[dict[str, str]]:
    """Return the machine-specific strings found in ``text`` (empty is good)."""
    found: list[dict[str, str]] = []
    for name, pattern in _MACHINE_PATTERNS:
        for match in pattern.finditer(text):
            found.append({"kind": name, "value": match.group(0)})
    root = str(normalise_path(repo_root))
    if root in text:
        found.append({"kind": "repository_root", "value": root})
    return found


# --------------------------------------------------------------------------
# identities
# --------------------------------------------------------------------------


def build_id(semantic_inputs: Mapping[str, Any]) -> str:
    """``p3b1:<sha256>`` over producer/schema versions plus the semantic inputs.

    Nothing about the machine enters this value: no clock, host, absolute path,
    worker count, batch size, device or job id.  Two builds of the same inputs
    on two machines must produce the same string.
    """
    payload = {
        "producer_version": phase3.PRODUCER_VERSION,
        "schema_version": phase3.SCHEMA_VERSION,
        "inputs": dict(semantic_inputs),
    }
    return f"{phase3.BUILD_ID_PREFIX}:{sha256_text(canonical_json(payload))}"


def artifact_set_digest(artifact_digests: Mapping[str, str]) -> str:
    """``p3as1:<sha256>`` over ``{logical artifact name: sha256}``, key-sorted.

    The manifest itself is excluded: it records this value and is written last.
    Rebuildable caches are excluded because their bytes depend on a library
    version, not on the research content.
    """
    ordered = {k: artifact_digests[k] for k in sorted(artifact_digests)}
    return f"{phase3.ARTIFACT_SET_PREFIX}:{sha256_text(canonical_json(ordered))}"


# --------------------------------------------------------------------------
# the output tree
# --------------------------------------------------------------------------


class OutputTree:
    """Write into ``<root>.building`` and rename onto ``<root>`` at the end.

    One researcher, one build process.  ``publish()`` is a directory rename, so
    a crashed or killed build leaves the previous ``phase3_output/`` untouched
    and a ``phase3_output.building/`` that the next run replaces.
    """

    def __init__(self, root: str | Path, repo_root: str | Path) -> None:
        self.root = normalise_path(root)
        self.repo_root = normalise_path(repo_root)
        self.staging = self.root.with_name(self.root.name + ".building")
        self.digests: dict[str, str] = {}
        self.byte_counts: dict[str, int] = {}
        self.record_counts: dict[str, int] = {}
        self.rebuildable: set[str] = set()
        self.non_canonical: set[str] = set()

    # -- lifecycle ---------------------------------------------------------

    def open(self) -> "OutputTree":
        if self.staging.exists():
            shutil.rmtree(self.staging)
        self.staging.mkdir(parents=True)
        return self

    def publish(self) -> Path:
        if self.root.exists():
            retired = self.root.with_name(self.root.name + ".previous")
            if retired.exists():
                shutil.rmtree(retired)
            self.root.rename(retired)
        self.staging.rename(self.root)
        return self.root

    def path(self, name: str) -> Path:
        return self.staging / name

    # -- writers -----------------------------------------------------------

    def write_text(self, name: str, text: str, *, canonical: bool = True) -> str:
        path = self.staging / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        digest = sha256_file(path)
        self.digests[name] = digest
        self.byte_counts[name] = path.stat().st_size
        if not canonical:
            self.non_canonical.add(name)
        return digest

    def write_json(self, name: str, obj: Any, *, canonical: bool = True) -> str:
        return self.write_text(name, pretty_json(obj), canonical=canonical)

    def write_jsonl(
        self, name: str, records: Sequence[Mapping[str, Any]], *, canonical: bool = True
    ) -> str:
        body = "".join(f"{canonical_json(r)}\n" for r in records)
        digest = self.write_text(name, body, canonical=canonical)
        self.record_counts[name] = len(records)
        return digest

    def mark_rebuildable(self, name: str) -> None:
        """A directory or file that can be regenerated from canonical bytes."""
        self.rebuildable.add(name)

    # -- accounting --------------------------------------------------------

    def canonical_digests(self) -> dict[str, str]:
        return {
            k: v
            for k, v in self.digests.items()
            if k not in self.non_canonical and k not in self.rebuildable
        }

    def artifact_table(self) -> dict[str, dict[str, Any]]:
        table: dict[str, dict[str, Any]] = {}
        for name in sorted(self.digests):
            if name in self.non_canonical:
                klass = "non_canonical"
            elif name in self.rebuildable:
                klass = "rebuildable"
            else:
                klass = "canonical"
            entry: dict[str, Any] = {
                "sha256": self.digests[name],
                "bytes": self.byte_counts.get(name),
                "artifact_class": klass,
            }
            if name in self.record_counts:
                entry["records"] = self.record_counts[name]
            table[name] = entry
        return table


def read_jsonl(path: str | Path) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def read_json(path: str | Path) -> Any:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def iter_jsonl(path: str | Path) -> Iterable[dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                yield json.loads(line)
