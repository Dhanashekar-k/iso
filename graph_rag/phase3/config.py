"""The one Phase 3 configuration object.

Two rules govern what may live here.

1. **A setting that cannot change a canonical byte is not a semantic setting.**
   Batch size, device, worker counts and output location are runtime; they are
   recorded in the (non-canonical) build report and never enter the build id.
   The previous implementation put a Phase 4 *query* prefix into the Phase 3
   identity, which moved the build id without moving a single output byte.

2. **A semantic setting must be consumed.**  The previous configuration
   declared `graph.shared_identity` (no reader), `preserve_phase2_unit_ids`
   (ignored — ids were always preserved), `graph_type` (reported, never
   selected), pooling and compute dtype (recorded, never applied).  A manifest
   that claims an algorithm the code does not run is worse than no manifest.
   Every field below is read by a producer, and :meth:`semantic_payload`
   enumerates exactly the ones that can move an output byte.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

import settings
from phase3.artifacts import canonical_json, logical_path, normalise_path, sha256_text


class ConfigError(RuntimeError):
    """A configuration value is missing, unknown or unsupported."""


# --------------------------------------------------------------------------
# small typed readers
# --------------------------------------------------------------------------


def _req(block: Mapping[str, Any], key: str, where: str) -> Any:
    if key not in block:
        raise ConfigError(f"{where}.{key} is required")
    return block[key]


def _as_bool(value: Any, where: str) -> bool:
    if isinstance(value, bool):
        return value
    raise ConfigError(f"{where} must be a boolean, got {value!r}")


def _as_int(value: Any, where: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"{where} must be an integer, got {value!r}")
    return value


def _as_float(value: Any, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"{where} must be a number, got {value!r}")
    return float(value)


def _as_str_tuple(value: Any, where: str) -> tuple[str, ...]:
    if isinstance(value, str) or not isinstance(value, Sequence):
        raise ConfigError(f"{where} must be a list of strings, got {value!r}")
    return tuple(str(v) for v in value)


# --------------------------------------------------------------------------
# the config
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class EmbeddingContract:
    """Everything that determines what a vector means.

    ``revision`` is deliberately allowed to be empty in the file and refused at
    build time.  An unpinned model is not a research artifact: the same
    ``model_id`` returns different weights on different days.
    """

    model_id: str
    revision: str
    dimension: int
    max_tokens: int
    normalize: bool
    dtype: str
    document_prefix: str
    include_overview_documents: bool
    include_table_rows: bool

    def payload(self) -> dict[str, Any]:
        return {
            "model_id": self.model_id,
            "revision": self.revision,
            "dimension": self.dimension,
            "max_tokens": self.max_tokens,
            "normalize": self.normalize,
            "dtype": self.dtype,
            "document_prefix": self.document_prefix,
            "include_overview_documents": self.include_overview_documents,
            "include_table_rows": self.include_table_rows,
        }


@dataclass(frozen=True)
class Phase3Config:
    repo_root: Path
    config_path: Path
    schema_version: str
    output_root: Path

    # inputs
    phase1_output: Path
    phase2_deterministic: Path
    phase2_fgh: Path
    accepted_overlay: Path
    fsm_sequences: Path
    reject_archive_paths: bool
    accepted_versions: dict[str, tuple[str, ...]]

    # units
    context_header_enabled: bool
    context_path_components: int
    use_accepted_overlay: bool
    enrichment_fields: tuple[str, ...]
    enrichment_dispositions: tuple[str, ...]
    enrichment_require_primary_grounding: bool

    # graph
    include_mentions: bool
    mention_zones: tuple[str, ...]
    mention_require_upstream_resolution: bool
    deictic_blocklist: tuple[str, ...]
    non_expandable_relations: tuple[str, ...]
    collapse_normative_units: bool
    node_enrichment_fields: tuple[str, ...]

    # overview
    enable_state_family_groups: bool
    include_fsm_marker_links: bool

    # exact
    exact_normalization_version: str
    emit_separator_variants: bool
    strip_leading_articles_for: tuple[str, ...]
    include_table_cell_values: bool
    max_cell_key_chars: int
    min_cell_key_chars: int
    numeric_extraction_version: str

    # bm25
    bm25_tokenizer_version: str
    bm25_method: str
    bm25_k1: float
    bm25_b: float
    bm25_separate_partitions: bool
    bm25_field_weights: dict[str, int]
    bm25_materialise: bool

    # embeddings / vectors
    embedding: EmbeddingContract
    vector_backend: str
    optional_vector_backends: tuple[str, ...]

    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    # -- derived -----------------------------------------------------------

    @property
    def approved_input_paths(self) -> dict[str, Path]:
        return {
            "phase1_output": self.phase1_output,
            "phase2_deterministic": self.phase2_deterministic,
            "phase2_fgh": self.phase2_fgh,
            "accepted_overlay": self.accepted_overlay,
            "fsm_sequences": self.fsm_sequences,
        }

    def semantic_payload(self) -> dict[str, Any]:
        """Exactly the settings that can change a canonical output byte."""
        return {
            "schema_version": self.schema_version,
            "inputs": {
                **{
                    k: logical_path(v, self.repo_root)
                    for k, v in sorted(self.approved_input_paths.items())
                },
                "reject_archive_paths": self.reject_archive_paths,
            },
            "accepted_versions": {
                k: list(v) for k, v in sorted(self.accepted_versions.items())
            },
            "units": {
                "context_header_enabled": self.context_header_enabled,
                "context_path_components": self.context_path_components,
                "use_accepted_overlay": self.use_accepted_overlay,
                "enrichment_fields": list(self.enrichment_fields),
                "enrichment_dispositions": list(self.enrichment_dispositions),
                "enrichment_require_primary_grounding": self.enrichment_require_primary_grounding,
            },
            "graph": {
                "include_mentions": self.include_mentions,
                "mention_zones": list(self.mention_zones),
                "mention_require_upstream_resolution": self.mention_require_upstream_resolution,
                "deictic_blocklist": list(self.deictic_blocklist),
                "non_expandable_relations": list(self.non_expandable_relations),
                "collapse_normative_units": self.collapse_normative_units,
                "node_enrichment_fields": list(self.node_enrichment_fields),
            },
            "overview": {
                "enable_state_family_groups": self.enable_state_family_groups,
                "include_fsm_marker_links": self.include_fsm_marker_links,
            },
            "exact": {
                "normalization_version": self.exact_normalization_version,
                "emit_separator_variants": self.emit_separator_variants,
                "strip_leading_articles_for": list(self.strip_leading_articles_for),
                "include_table_cell_values": self.include_table_cell_values,
                "max_cell_key_chars": self.max_cell_key_chars,
                "min_cell_key_chars": self.min_cell_key_chars,
                "numeric_extraction_version": self.numeric_extraction_version,
            },
            "bm25": {
                "tokenizer_version": self.bm25_tokenizer_version,
                "method": self.bm25_method,
                "k1": self.bm25_k1,
                "b": self.bm25_b,
                "separate_partitions": self.bm25_separate_partitions,
                "field_weights": dict(sorted(self.bm25_field_weights.items())),
            },
            "embeddings": self.embedding.payload(),
            "vector": {"backend": self.vector_backend},
        }

    def config_digest(self) -> str:
        return sha256_text(canonical_json(self.semantic_payload()))


# --------------------------------------------------------------------------
# loading
# --------------------------------------------------------------------------

_KNOWN_BLOCKS = {
    "schema_version",
    "output_root",
    "inputs",
    "accepted_versions",
    "units",
    "graph",
    "overview",
    "exact",
    "bm25",
    "embeddings",
    "vector",
}


def load(
    explicit_config: str | Path | None = None,
    *,
    output_root: str | Path | None = None,
) -> Phase3Config:
    raw = settings.load_config(explicit_config)
    block = raw.get("phase3")
    if not isinstance(block, Mapping):
        raise ConfigError("config.yaml has no `phase3:` mapping")

    unknown = sorted(set(block) - _KNOWN_BLOCKS)
    if unknown:
        raise ConfigError(
            "unknown phase3 configuration keys (a setting nothing reads is a "
            f"decision nobody made): {unknown}"
        )

    config_path = Path(raw.get("_config_path") or settings.PACKAGE_CONFIG)
    repo_root = normalise_path(config_path.parent)

    def path_of(value: Any) -> Path:
        p = Path(str(value))
        return normalise_path(p if p.is_absolute() else repo_root / p)

    inputs = _req(block, "inputs", "phase3")
    versions = _req(block, "accepted_versions", "phase3")
    units = _req(block, "units", "phase3")
    graph = _req(block, "graph", "phase3")
    overview = _req(block, "overview", "phase3")
    exact = _req(block, "exact", "phase3")
    bm25 = _req(block, "bm25", "phase3")
    emb = _req(block, "embeddings", "phase3")
    vector = _req(block, "vector", "phase3")

    weights_raw = _req(bm25, "field_weights", "phase3.bm25")
    if not isinstance(weights_raw, Mapping):
        raise ConfigError("phase3.bm25.field_weights must be a mapping")
    weights = {str(k): _as_int(v, f"phase3.bm25.field_weights.{k}") for k, v in weights_raw.items()}

    method = str(_req(bm25, "method", "phase3.bm25"))
    if method not in ("lucene", "robertson"):
        raise ConfigError(f"phase3.bm25.method must be lucene or robertson, got {method!r}")
    if bm25.get("stemming") or bm25.get("stopwords"):
        raise ConfigError(
            "phase3.bm25 stemming/stopwords are refused: stemming shatters "
            "V2G20-1039 and a stopword list drops the normative operators "
            "(`shall`, `not`, `if`, `unless`) that carry the meaning here"
        )

    backend = str(_req(vector, "backend", "phase3.vector"))
    if backend != "numpy":
        raise ConfigError(
            "phase3.vector.backend must be `numpy`: the canonical vector "
            "representation is the matrix plus its row map.  A database may be "
            "materialised from it as a rebuildable experiment, never as the "
            "only copy."
        )

    contract = EmbeddingContract(
        model_id=str(_req(emb, "model_id", "phase3.embeddings")),
        revision=str(emb.get("revision") or ""),
        dimension=_as_int(_req(emb, "dimension", "phase3.embeddings"), "phase3.embeddings.dimension"),
        max_tokens=_as_int(_req(emb, "max_tokens", "phase3.embeddings"), "phase3.embeddings.max_tokens"),
        normalize=_as_bool(_req(emb, "normalize", "phase3.embeddings"), "phase3.embeddings.normalize"),
        dtype=str(_req(emb, "dtype", "phase3.embeddings")),
        document_prefix=str(emb.get("document_prefix") or ""),
        include_overview_documents=_as_bool(
            _req(emb, "include_overview_documents", "phase3.embeddings"),
            "phase3.embeddings.include_overview_documents",
        ),
        include_table_rows=_as_bool(
            _req(emb, "include_table_rows", "phase3.embeddings"),
            "phase3.embeddings.include_table_rows",
        ),
    )
    if contract.dtype != "float32":
        raise ConfigError("phase3.embeddings.dtype must be float32")

    cfg = Phase3Config(
        repo_root=repo_root,
        config_path=normalise_path(config_path),
        schema_version=str(_req(block, "schema_version", "phase3")),
        output_root=normalise_path(
            Path(output_root) if output_root else path_of(_req(block, "output_root", "phase3"))
        ),
        phase1_output=path_of(_req(inputs, "phase1_output", "phase3.inputs")),
        phase2_deterministic=path_of(_req(inputs, "phase2_deterministic", "phase3.inputs")),
        phase2_fgh=path_of(_req(inputs, "phase2_fgh", "phase3.inputs")),
        accepted_overlay=path_of(_req(inputs, "accepted_overlay", "phase3.inputs")),
        fsm_sequences=path_of(_req(inputs, "fsm_sequences", "phase3.inputs")),
        reject_archive_paths=_as_bool(
            _req(inputs, "reject_archive_paths", "phase3.inputs"),
            "phase3.inputs.reject_archive_paths",
        ),
        accepted_versions={
            str(k): _as_str_tuple(v, f"phase3.accepted_versions.{k}") for k, v in versions.items()
        },
        context_header_enabled=_as_bool(
            _req(units, "context_header_enabled", "phase3.units"), "phase3.units.context_header_enabled"
        ),
        context_path_components=_as_int(
            _req(units, "context_path_components", "phase3.units"),
            "phase3.units.context_path_components",
        ),
        use_accepted_overlay=_as_bool(
            _req(units, "use_accepted_overlay", "phase3.units"), "phase3.units.use_accepted_overlay"
        ),
        enrichment_fields=_as_str_tuple(
            _req(units, "enrichment_fields", "phase3.units"), "phase3.units.enrichment_fields"
        ),
        enrichment_dispositions=_as_str_tuple(
            _req(units, "enrichment_dispositions", "phase3.units"),
            "phase3.units.enrichment_dispositions",
        ),
        enrichment_require_primary_grounding=_as_bool(
            _req(units, "enrichment_require_primary_grounding", "phase3.units"),
            "phase3.units.enrichment_require_primary_grounding",
        ),
        include_mentions=_as_bool(
            _req(graph, "include_mentions", "phase3.graph"), "phase3.graph.include_mentions"
        ),
        mention_zones=_as_str_tuple(
            _req(graph, "mention_zones", "phase3.graph"), "phase3.graph.mention_zones"
        ),
        mention_require_upstream_resolution=_as_bool(
            _req(graph, "mention_require_upstream_resolution", "phase3.graph"),
            "phase3.graph.mention_require_upstream_resolution",
        ),
        deictic_blocklist=_as_str_tuple(
            _req(graph, "deictic_blocklist", "phase3.graph"), "phase3.graph.deictic_blocklist"
        ),
        non_expandable_relations=_as_str_tuple(
            _req(graph, "non_expandable_relations", "phase3.graph"),
            "phase3.graph.non_expandable_relations",
        ),
        collapse_normative_units=_as_bool(
            _req(graph, "collapse_normative_units", "phase3.graph"),
            "phase3.graph.collapse_normative_units",
        ),
        node_enrichment_fields=_as_str_tuple(
            _req(graph, "node_enrichment_fields", "phase3.graph"),
            "phase3.graph.node_enrichment_fields",
        ),
        enable_state_family_groups=_as_bool(
            _req(overview, "enable_state_family_groups", "phase3.overview"),
            "phase3.overview.enable_state_family_groups",
        ),
        include_fsm_marker_links=_as_bool(
            _req(overview, "include_fsm_marker_links", "phase3.overview"),
            "phase3.overview.include_fsm_marker_links",
        ),
        exact_normalization_version=str(_req(exact, "normalization_version", "phase3.exact")),
        emit_separator_variants=_as_bool(
            _req(exact, "emit_separator_variants", "phase3.exact"),
            "phase3.exact.emit_separator_variants",
        ),
        strip_leading_articles_for=_as_str_tuple(
            _req(exact, "strip_leading_articles_for", "phase3.exact"),
            "phase3.exact.strip_leading_articles_for",
        ),
        include_table_cell_values=_as_bool(
            _req(exact, "include_table_cell_values", "phase3.exact"),
            "phase3.exact.include_table_cell_values",
        ),
        max_cell_key_chars=_as_int(
            _req(exact, "max_cell_key_chars", "phase3.exact"), "phase3.exact.max_cell_key_chars"
        ),
        min_cell_key_chars=_as_int(
            _req(exact, "min_cell_key_chars", "phase3.exact"), "phase3.exact.min_cell_key_chars"
        ),
        numeric_extraction_version=str(_req(exact, "numeric_extraction_version", "phase3.exact")),
        bm25_tokenizer_version=str(_req(bm25, "tokenizer_version", "phase3.bm25")),
        bm25_method=method,
        bm25_k1=_as_float(_req(bm25, "k1", "phase3.bm25"), "phase3.bm25.k1"),
        bm25_b=_as_float(_req(bm25, "b", "phase3.bm25"), "phase3.bm25.b"),
        bm25_separate_partitions=_as_bool(
            _req(bm25, "separate_partitions", "phase3.bm25"), "phase3.bm25.separate_partitions"
        ),
        bm25_field_weights=weights,
        bm25_materialise=_as_bool(
            _req(bm25, "materialise", "phase3.bm25"), "phase3.bm25.materialise"
        ),
        embedding=contract,
        vector_backend=backend,
        optional_vector_backends=_as_str_tuple(
            vector.get("optional_backends") or [], "phase3.vector.optional_backends"
        ),
        raw=dict(block),
    )
    return cfg
