"""Phase 2 — resolved configuration.

Defaults < config.yaml < PHASE2_* env < CLI. A path in the config file resolves against
the config file's directory; a CLI path against the working directory. `validate()`
refuses a family disabled without a recorded reason, and refuses a configuration that
would stop `join_verdicts` failing closed.

"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Optional

# Config discovery and parsing live in `new/settings.py` — the one loader.
from settings import CONFIG_NAMES, find_config
from settings import load_yaml as _load_yaml
from settings import PACKAGE_CONFIG as _PACKAGE_CONFIG

#: Base for a relative path when NO config file was read.
PACKAGE_DIR = _PACKAGE_CONFIG.parent


# ============================================================================
#  phase_2.p2core.phase2_config
# ============================================================================
# The single place Phase 2's context, chunking and model settings are defined.
#
# WHY THIS EXISTS
# ---------------
# Before this module, the numbers that decide whether a Phase 2 run fits its endpoint were
# scattered across at least five files and disagreed with each other: `concurrency` was 8 in
# `pass2_run`, 1 in the only caller, 16/12/8 in `llm_async`, 72/48/24 in
# `production_endpoint` and 32 in `config.yaml`; `max_tokens` was 20,000 on the wire while
# the prompt reserved 1,500. None of them was authoritative, and `config.yaml`'s `llm:`
# block was read only by the superseded pipeline.
#
# Everything that governs size, chunking and inference now resolves through
# :class:`Phase2Config`, in one documented precedence order:
#
#     built-in defaults  <  config.yaml  <  environment  <  CLI arguments
#
# Values are DATA, not code constants. Nothing here is buried in a prompt builder.
#
# WHAT THIS DELIBERATELY DOES NOT CHANGE
# --------------------------------------
# Phase 1's 4,000-character retrieval-unit ceiling is Phase 1's, is frozen at `phase1-v4`,
# and is mirrored here read-only as ``phase1_source_unit_max_chars`` so Phase 2 can *assert*
# it rather than re-decide it. No defect was found in it, so it is not touched.
#
# The canonical Pass-1 build does not read this module. Adding it changed no frozen
# artifact — verified by `tests/phase2/test_p2_pass1_baseline.py`.
# ----------------------------------------------------------------------------

# The declared families, in the registry's order. `enabled_families` selects from this
# set; an unknown name is an error rather than a silent no-op. DERIVED from the registry
# rather than re-typed: a family added to the registry and forgotten here would be
# unschedulable, and the failure would look like "the family made no calls".
def _all_families() -> tuple[str, ...]:
    from .prompts import FAMILY_NAMES
    return tuple(FAMILY_NAMES)


ALL_FAMILIES = _all_families()


@dataclass
class ChunkingConfig:
    """Splitting policy for source material that does not already fit a packet.

    Every ceiling is a CHARACTER figure because splitting happens on source text before
    rendering. The FINAL check is always token-based on the complete rendered packet
    (:class:`LLMConfig.max_input_tokens`) — characters decide *how* to split, tokens
    decide *whether it fits*.
    """

    #: Phase 1's frozen retrieval-unit ceiling. Mirrored, never enforced by Phase 2.
    phase1_source_unit_max_chars: int = 4000

    source_unit_max_chars: int = 4000
    text_overlap_chars: int = 400

    section_context_chunk_chars: int = 6000
    section_context_overlap_chars: int = 600

    figure_description_chunk_chars: int = 6000
    figure_description_overlap_chars: int = 600

    table_row_context_max_chars: int = 8000

    #: A table is processed row-by-row rather than whole only when the whole table does
    #: not fit. Rows are NEVER sampled, batched away or summarised — see
    #: `phase_2/prompting/chunking.py`.
    table_whole_first: bool = True

    def validate(self) -> list[str]:
        errs = []
        for name in ("source_unit_max_chars", "section_context_chunk_chars",
                     "figure_description_chunk_chars", "table_row_context_max_chars"):
            if getattr(self, name) <= 0:
                errs.append(f"chunking.{name} must be positive")
        pairs = [("text_overlap_chars", "source_unit_max_chars"),
                 ("section_context_overlap_chars", "section_context_chunk_chars"),
                 ("figure_description_overlap_chars", "figure_description_chunk_chars")]
        for ov, size in pairs:
            o, s = getattr(self, ov), getattr(self, size)
            if o < 0:
                errs.append(f"chunking.{ov} must not be negative")
            if o >= s:
                errs.append(
                    f"chunking.{ov}={o} must be smaller than chunking.{size}={s}, "
                    f"otherwise chunking cannot make progress")
        return errs


@dataclass
class LLMConfig:
    """Endpoint, model and the token budget the packets are measured against."""

    #: How a rendered prompt reaches a model. `http` is the served Qwen endpoint;
    #: `file` writes packets to disk and reads answers back (for a model with no route
    #: to this process); `mock` is for tests. Configured, not retyped per run.
    transport: str = "http"
    endpoint: str = "http://localhost:8000/v1"
    model: str = "Qwen/Qwen2.5-72B-Instruct"
    concurrency: int = 8
    timeout_seconds: int = 180
    max_retries: int = 3
    retry_base_seconds: int = 2

    # Deterministic extraction. These are sent EXPLICITLY on every request — the model
    # repository's generation defaults (Qwen2.5 ships temperature 0.7 / top_p 0.8) would
    # otherwise apply and make the run irreproducible.
    temperature: float = 0.0
    top_p: float = 1.0
    seed: Optional[int] = 0

    max_context_tokens: int = 12288
    max_input_tokens: int = 9216
    #: The output reservation for a family with no explicit budget below.
    max_output_tokens: int = 2048
    context_safety_margin_tokens: int = 1024

    #: PER-FAMILY output budgets. A `table_semantics` answer is one item per row of a
    #: 62-row table; an `applicability_cue` answer is a handful of dimensions. Giving both
    #: the same reservation either truncates the first — which arrives as a schema failure
    #: and hides its own cause — or reserves context the second will never use and shrinks
    #: the input ceiling for every packet.
    #:
    #: The reservation used to be a dataclass default of 1,500 in `schemas.SizeBudget`,
    #: unconnected to `max_output_tokens` and unreachable from configuration, so requests
    #: recorded `reserved_output_tokens: 1500` no matter what the deployment was set to.
    #:
    #: A family absent from this mapping uses `max_output_tokens`. Values here are part of
    #: `describe()`, so changing one moves the config digest and a result produced under
    #: the old budget is not silently reused under the new one.
    family_max_output_tokens: dict[str, int] = field(default_factory=dict)

    def output_tokens_for(self, family: Optional[str]) -> int:
        """The output reservation for one family. One function, every caller."""
        if family and family in self.family_max_output_tokens:
            return int(self.family_max_output_tokens[family])
        return int(self.max_output_tokens)

    def input_ceiling_for(self, family: Optional[str] = None) -> int:
        """The input ceiling a packet of THIS family is measured against.

            estimated input + reserved output + safety margin <= context limit

        A family with a larger answer therefore gets a smaller input allowance, which is
        the arithmetic being enforced rather than asserted.
        """
        return min(self.max_input_tokens,
                   self.max_context_tokens - self.output_tokens_for(family)
                   - self.context_safety_margin_tokens)

    def validate(self) -> list[str]:
        errs = []
        if self.concurrency < 1:
            errs.append("llm.concurrency must be at least 1")
        if self.max_retries < 0:
            errs.append("llm.max_retries must not be negative")
        if self.transport not in ("http", "file", "mock"):
            errs.append(f"llm.transport={self.transport!r} must be one of "
                        f"http|file|mock")
        if self.temperature != 0.0:
            errs.append(
                f"llm.temperature={self.temperature} — Phase 2 is an extraction pass and "
                f"must be deterministic; set 0.0 or state why in the run report")
        budget = (self.max_input_tokens + self.max_output_tokens
                  + self.context_safety_margin_tokens)
        if budget > self.max_context_tokens:
            errs.append(
                f"llm budget does not close: max_input_tokens={self.max_input_tokens} + "
                f"max_output_tokens={self.max_output_tokens} + "
                f"context_safety_margin_tokens={self.context_safety_margin_tokens} = "
                f"{budget} exceeds max_context_tokens={self.max_context_tokens}")
        # The same arithmetic per family. A family budget that leaves no room for input is
        # a configuration error, and it must be caught here rather than as a run of 400s.
        for fam, tokens in sorted(self.family_max_output_tokens.items()):
            if int(tokens) < 1:
                errs.append(f"llm.family_max_output_tokens.{fam} must be at least 1")
                continue
            room = (self.max_context_tokens - int(tokens)
                    - self.context_safety_margin_tokens)
            if room < 1:
                errs.append(
                    f"llm.family_max_output_tokens.{fam}={tokens} leaves {room} tokens "
                    f"for input against max_context_tokens={self.max_context_tokens} "
                    f"and context_safety_margin_tokens="
                    f"{self.context_safety_margin_tokens}")
        return errs

    @property
    def effective_input_ceiling(self) -> int:
        """The ceiling a rendered packet is actually checked against.

        This is the smaller of the declared input budget and what is left of the context
        window after the answer and the safety margin are reserved. Enforcing the declared
        figure alone would let a packet pass preflight and still be truncated at inference
        time when the model writes a long answer.
        """
        return min(self.max_input_tokens,
                   self.max_context_tokens - self.max_output_tokens
                   - self.context_safety_margin_tokens)


@dataclass
class ModelRoleConfig:
    """One model ROLE's endpoint, identity and generation settings.

    Package F §3.10 requires four separately configurable roles — generator, verifier,
    canonicalisation adjudicator, targeted reconciler. They may share a deployed model and
    by default they do (``model=None`` inherits ``llm.model``), but their CONTRACTS are
    distinct and so is their generation budget: a multi-item extraction needs 3,072 output
    tokens and a one-line verdict needs 1,024, and giving the verifier the generator's
    budget invites it to reason at length about a decision that should be short.

    ``greedy_decoding_supported`` is DECLARED, not assumed. §7: "do not assume all
    reasoning models accept greedy decoding or identical sampling configuration." Several
    serving stacks reject ``temperature=0`` for a thinking model outright, and the existing
    ``LLMConfig.validate`` hard-requires 0.0 — so without this flag, deploying such a model
    would mean either an unrunnable config or a silently weakened determinism rule. With it
    false, a non-zero temperature is admissible AND a reason is mandatory.
    """
    model: Optional[str] = None
    endpoint: Optional[str] = None
    temperature: float = 0.0
    top_p: float = 1.0
    seed: Optional[int] = 0
    greedy_decoding_supported: bool = True
    max_output_tokens: int = 2048
    non_greedy_reason: str = ""

    def resolve(self, llm: "LLMConfig") -> dict[str, Any]:
        """The concrete request settings for this role, with ``llm`` as the fallback."""
        return {"model": self.model or llm.model,
                "endpoint": self.endpoint or llm.endpoint,
                "temperature": self.temperature, "top_p": self.top_p, "seed": self.seed,
                "max_output_tokens": self.max_output_tokens,
                "greedy_decoding_supported": self.greedy_decoding_supported,
                "inherits_model_from_llm_block": self.model is None}

    def validate(self, role: str, llm: "LLMConfig") -> list[str]:
        errs: list[str] = []
        if self.max_output_tokens < 1:
            errs.append(f"model_roles.{role}.max_output_tokens must be at least 1")
        if self.greedy_decoding_supported and self.temperature != 0.0:
            errs.append(
                f"model_roles.{role}.temperature={self.temperature} while "
                f"greedy_decoding_supported is true — Phase 2 is an extraction pass and "
                f"must be reproducible. Set 0.0, or set greedy_decoding_supported=false "
                f"AND record why in non_greedy_reason")
        if not self.greedy_decoding_supported and not self.non_greedy_reason.strip():
            errs.append(
                f"model_roles.{role}.greedy_decoding_supported is false with no "
                f"non_greedy_reason; a role that has given up determinism must say why, "
                f"or the run report cannot explain its own irreproducibility")
        budget = (llm.max_input_tokens + self.max_output_tokens
                  + llm.context_safety_margin_tokens)
        if budget > llm.max_context_tokens:
            errs.append(
                f"model_roles.{role} budget does not close: max_input_tokens="
                f"{llm.max_input_tokens} + role max_output_tokens="
                f"{self.max_output_tokens} + margin="
                f"{llm.context_safety_margin_tokens} = {budget} exceeds "
                f"max_context_tokens={llm.max_context_tokens}")
        return errs


MODEL_ROLES = ("generator", "verifier", "adjudicator", "reconciler")


@dataclass
class FGHConfig:
    """Package F/G/H policy: publication, canonicalisation, relations, reconciliation.

    Every value here is a POLICY the code reads, never a threshold for a similarity
    matcher — Package G has no fuzzy matching to tune, by design (§4.1: "do not use broad
    fuzzy matching as authority").
    """
    publication_root: str = "phase2_output/fgh"
    artifact_set_version: str = "fgh-1"

    # canonicalisation
    adjudicate_only_load_bearing: bool = True
    max_candidates_per_probe: int = 24
    recurrence_threshold: int = 3

    # relations
    require_verifier_verdict: bool = True
    publishing_support_status: tuple[str, ...] = ("explicit", "implicit")

    # reconciliation
    reconciliation_triggers: tuple[str, ...] = (
        "conflicting_assertions", "unresolved_split_part_duplication",
        "competing_canonical_candidates", "relation_verifier_disagreement",
        "incompatible_semantic_structures_from_one_unit",
        "hierarchy_candidates_not_deterministically_mergeable")
    max_group_size: int = 12

    # pilot
    pilot_per_family: int = 2
    pilot_run_root: str = "phase2_output/pilot"
    pilot_require_full_family_coverage: bool = True
    #: How many `targeted_reconcile` groups the pilot DISPATCHES (Part A §2.2). Bounded on
    #: purpose: reconciliation is the one wave whose input scales with everything upstream,
    #: and the F/G/H pilot built 67 groups out of 25 generation calls. Setting it to 0
    #: reproduces that pilot's behaviour — build every group, dispatch none — which is
    #: exactly how the family came to ship implemented, unit-tested and never once run
    #: against a model.
    pilot_reconcile_calls: int = 4

    # resume
    reuse_transport_failures: bool = False
    reuse_schema_failures: bool = True

    def validate(self) -> list[str]:
        errs: list[str] = []
        if self.max_candidates_per_probe < 2:
            errs.append("fgh.canonicalisation.max_candidates_per_probe must be at least "
                        "2: adjudication with one candidate is not a choice")
        if self.recurrence_threshold < 1:
            errs.append("fgh.canonicalisation.recurrence_threshold must be positive")
        if self.max_group_size < 2:
            errs.append("fgh.reconciliation.max_group_size must be at least 2: a group of "
                        "one has nothing to reconcile")
        if self.pilot_per_family < 1:
            errs.append("fgh.pilot.per_family must be at least 1")
        if self.pilot_reconcile_calls < 0:
            errs.append("fgh.pilot.reconcile_calls cannot be negative")
        if not self.require_verifier_verdict:
            errs.append(
                "fgh.relations.require_verifier_verdict is false. Rule 4 of the Phase 2 "
                "contract makes independent verification a precondition of publication, "
                "and §4.6 says fail closed. Publishing an unverified proposal is not a "
                "configuration option")
        if self.reuse_transport_failures:
            errs.append(
                "fgh.resume.reuse_transport_failures is true. A transport failure is a "
                "request that did not complete, not an empty extraction; reusing it on "
                "resume converts a retryable gap into a permanent one")
        bad = [s for s in self.publishing_support_status
               if s not in ("explicit", "implicit", "insufficient", "contradicted",
                            "ambiguous")]
        if bad:
            errs.append(f"fgh.relations.publishing_support_status has unknown value(s) "
                        f"{bad}")
        if any(s in self.publishing_support_status
               for s in ("insufficient", "contradicted")):
            errs.append(
                "fgh.relations.publishing_support_status admits a REJECTION verdict; "
                "`insufficient` and `contradicted` are the verifier saying the evidence "
                "does not establish the edge")
        return errs


@dataclass
class PathsConfig:
    """The four stable roots a Phase 2 command needs, so no run repeats them.

    PATH-RESOLUTION POLICY (one policy, documented, no shell dependence):

        a path written in config.yaml resolves against the CONFIG FILE's own
        directory; a path given on the command line resolves against the current
        working directory.

    That is the policy `grag_config.resolve_path` already applies for Phase 3, adopted
    here verbatim rather than invented a second time. It means `python -m
    phase_2.run_pass2` produces the same run from the repository root, from `phase_2/`,
    or from anywhere else — while `--run-root ./scratch` still means what a shell user
    expects.
    """

    phase1_root: str = "phase1_output"
    fsm_root: str = "inputs/message_sequence_diagram"
    phase2_root: str = "phase2_output/deterministic"
    run_root: str = "phase2_output/full_run"

    def resolve(self, config_dir: Optional[Path]) -> dict[str, Path]:
        base = Path(config_dir) if config_dir else PACKAGE_DIR
        out = {}
        for name in ("phase1_root", "fsm_root", "phase2_root", "run_root"):
            v = Path(getattr(self, name))
            out[name] = v if v.is_absolute() else (base / v)
        return out


@dataclass
class Phase2Config:
    chunking: ChunkingConfig = field(default_factory=ChunkingConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    paths: PathsConfig = field(default_factory=PathsConfig)
    #: Package F §3.10 — four roles, four contracts, one place they are configured.
    model_roles: dict[str, ModelRoleConfig] = field(
        default_factory=lambda: {r: ModelRoleConfig() for r in MODEL_ROLES})
    #: Package F/G/H policy.
    fgh: FGHConfig = field(default_factory=FGHConfig)

    #: Directory of the config.yaml this was loaded from; the base every relative
    #: config path resolves against. None when no file was read.
    config_dir: Optional[Path] = None

    #: Which prompt families a full run executes. Default is every declared family.
    #: Package 3's ablation is a research result about *value*, not an enablement
    #: decision — a family is disabled here only with a recorded reason.
    enabled_families: tuple[str, ...] = ALL_FAMILIES
    disabled_family_reasons: dict[str, str] = field(default_factory=dict)

    #: Provenance of every value, so a report can show where a number came from.
    sources: dict[str, str] = field(default_factory=dict)

    # -- validation -------------------------------------------------------
    def validate(self) -> list[str]:
        errs = self.chunking.validate() + self.llm.validate() + self.fgh.validate()
        # A typo in a per-family output budget would otherwise be silent: the family keeps
        # the default reservation and the operator believes they raised it. Checked here
        # rather than in LLMConfig because this is where the family registry is known.
        for fam in sorted(self.llm.family_max_output_tokens):
            if fam not in ALL_FAMILIES:
                errs.append(
                    f"llm.family_max_output_tokens.{fam} is not a declared prompt "
                    f"family; declared families are {list(ALL_FAMILIES)}")
        for role in MODEL_ROLES:
            cfg = self.model_roles.get(role)
            if cfg is None:
                errs.append(f"model_roles.{role} is missing; Package F declares four "
                            f"roles and an absent one has no contract to run under")
                continue
            errs.extend(cfg.validate(role, self.llm))
        resolved = self.resolved_paths()
        for name in ("phase1_root", "fsm_root"):
            if not resolved[name].exists():
                errs.append(f"paths.{name} resolves to {resolved[name]}, which does not "
                            f"exist; config paths resolve against the config file's "
                            f"directory, not the shell's working directory")
        unknown = [f for f in self.enabled_families if f not in ALL_FAMILIES]
        if unknown:
            errs.append(f"enabled_families contains unknown family names: {unknown}; "
                        f"known families are {list(ALL_FAMILIES)}")
        if not self.enabled_families:
            errs.append("enabled_families is empty — a run would make zero calls")
        for f in ALL_FAMILIES:
            if f not in self.enabled_families and f not in self.disabled_family_reasons:
                errs.append(
                    f"family {f!r} is disabled without a recorded reason; a silently "
                    f"disabled family is indistinguishable from a lost one")
        return errs

    def resolved_paths(self) -> dict[str, Path]:
        return self.paths.resolve(self.config_dir)

    def describe(self) -> dict[str, Any]:
        return {
            "chunking": asdict(self.chunking),
            "paths": asdict(self.paths),
            "resolved_paths": {k: str(v) for k, v in self.resolved_paths().items()},
            "path_resolution_policy": (
                "a path in config.yaml resolves against the config file's directory; a "
                "path on the command line resolves against the current working "
                "directory"),
            "llm": {**asdict(self.llm),
                    "effective_input_ceiling_tokens": self.llm.effective_input_ceiling},
            "model_roles": {r: {**asdict(c), "resolved": c.resolve(self.llm)}
                            for r, c in sorted(self.model_roles.items())},
            "model_role_policy": (
                "four roles, four contracts, four independent judgements. They may share "
                "a deployed model; they may not share a contract. `model: null` inherits "
                "llm.model, so a single-endpoint deployment needs no repetition"),
            "fgh": asdict(self.fgh),
            "enabled_families": list(self.enabled_families),
            "disabled_families": {f: self.disabled_family_reasons.get(f, "")
                                  for f in ALL_FAMILIES
                                  if f not in self.enabled_families},
            "value_sources": dict(sorted(self.sources.items())),
            "precedence": "defaults < config.yaml < environment < CLI",
        }


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------

_ENV_PREFIX = "PHASE2_"

#: env var name -> (section, field, caster)
_ENV_MAP = {
    "PHASE2_LLM_ENDPOINT": ("llm", "endpoint", str),
    "PHASE2_LLM_TRANSPORT": ("llm", "transport", str),
    "PHASE2_RUN_ROOT": ("paths", "run_root", str),
    "PHASE2_PHASE1_ROOT": ("paths", "phase1_root", str),
    "PHASE2_FSM_ROOT": ("paths", "fsm_root", str),
    "PHASE2_PHASE2_ROOT": ("paths", "phase2_root", str),
    "PHASE2_LLM_MODEL": ("llm", "model", str),
    "PHASE2_LLM_CONCURRENCY": ("llm", "concurrency", int),
    "PHASE2_LLM_TIMEOUT_SECONDS": ("llm", "timeout_seconds", int),
    "PHASE2_LLM_MAX_RETRIES": ("llm", "max_retries", int),
    "PHASE2_LLM_MAX_INPUT_TOKENS": ("llm", "max_input_tokens", int),
    "PHASE2_LLM_MAX_OUTPUT_TOKENS": ("llm", "max_output_tokens", int),
    "PHASE2_LLM_MAX_CONTEXT_TOKENS": ("llm", "max_context_tokens", int),
}


#: The config file every Phase 2 command reads when `--config` is not given. Discovery
#: walks up from the current directory and then from THIS FILE's repository root, so the
#: ordinary `python -m phase_2.run_pass2` works from anywhere inside the checkout.






def load_config(config_path: Optional[str | Path] = None, *,
                env: Optional[dict[str, str]] = None,
                overrides: Optional[dict[str, Any]] = None) -> Phase2Config:
    """Resolve the Phase 2 configuration.

    ``overrides`` carries CLI values as ``{"llm.concurrency": 4}`` style dotted keys and
    wins over everything. A ``None`` override is ignored, so an unset argparse default
    never silently overwrites a configured value.
    """
    cfg = Phase2Config()
    for k in list(asdict(cfg.chunking)) :
        cfg.sources[f"chunking.{k}"] = "default"
    for k in list(asdict(cfg.llm)):
        cfg.sources[f"llm.{k}"] = "default"
    for k in list(asdict(cfg.paths)):
        cfg.sources[f"paths.{k}"] = "default"
    cfg.sources["enabled_families"] = "default"

    # -- config.yaml ---------------------------------------------------
    # `None` means "discover it", not "use no configuration". Requiring --config for the
    # ordinary run is exactly the repetition this is meant to remove; pass
    # `config_path=False` to load pure defaults (the tests do).
    p = find_config(config_path) if config_path is not False else None
    if p:
        doc = _load_yaml(p)
        block = (doc.get("phase2") or {}) if isinstance(doc, dict) else {}
        # `llm:` and `chunking:` are read from phase2.* first and then from the top level,
        # so an existing top-level `llm:` block keeps working.
        cfg.config_dir = p.resolve().parent
        # `phase2.paths.*` first; then the long-standing flat `phase2.phase1_root` /
        # `phase2.fsm_dir` / `phase2.output_root` keys, which already exist in
        # config.yaml and must keep working rather than being duplicated.
        legacy = {"phase1_root": block.get("phase1_root"),
                  "fsm_root": block.get("fsm_dir") or block.get("fsm_root"),
                  "phase2_root": block.get("output_root") or block.get("phase2_root"),
                  "run_root": block.get("run_root")}
        explicit = block.get("paths") if isinstance(block.get("paths"), dict) else {}
        for key in ("phase1_root", "fsm_root", "phase2_root", "run_root"):
            value = explicit.get(key, legacy.get(key))
            if value:
                setattr(cfg.paths, key, str(value))
                cfg.sources[f"paths.{key}"] = str(p)
        for section, obj in (("chunking", cfg.chunking), ("llm", cfg.llm)):
            merged: dict[str, Any] = {}
            top = doc.get(section) if isinstance(doc, dict) else None
            if isinstance(top, dict):
                merged.update(top)
            sub = block.get(section) if isinstance(block, dict) else None
            if isinstance(sub, dict):
                merged.update(sub)
            for key, value in merged.items():
                if hasattr(obj, key) and value is not None:
                    setattr(obj, key, _cast_like(getattr(obj, key), value))
                    cfg.sources[f"{section}.{key}"] = str(p)
        # -- model roles (Package F §3.10) ---------------------------------
        roles = block.get("model_roles")
        if isinstance(roles, dict):
            for role, values in roles.items():
                if role not in MODEL_ROLES:
                    raise KeyError(
                        f"unknown model role {role!r} in config.yaml; the declared roles "
                        f"are {list(MODEL_ROLES)}. A role with no code reading it would "
                        f"be configured and never applied")
                target = cfg.model_roles.setdefault(role, ModelRoleConfig())
                for key, value in (values or {}).items():
                    if not hasattr(target, key):
                        raise KeyError(f"unknown key model_roles.{role}.{key}")
                    # `model`, `endpoint` and `seed` are Optional and None is MEANINGFUL
                    # for them ("inherit"), so they are set even when null. Every other
                    # key keeps the built-in default when null.
                    if value is None and key not in ("model", "endpoint", "seed"):
                        continue
                    current = getattr(target, key)
                    setattr(target, key, value if value is None
                            else _cast_like(current, value))
                    cfg.sources[f"model_roles.{role}.{key}"] = str(p)

        # -- Package F/G/H policy ------------------------------------------
        fgh = block.get("fgh")
        if isinstance(fgh, dict):
            _load_fgh(cfg, fgh, str(p))

        fams = block.get("enabled_families")
        if isinstance(fams, list) and fams:
            cfg.enabled_families = tuple(str(x) for x in fams)
            cfg.sources["enabled_families"] = str(p)
        reasons = block.get("disabled_family_reasons")
        if isinstance(reasons, dict):
            cfg.disabled_family_reasons.update({str(k): str(v) for k, v in reasons.items()})

    # -- environment ---------------------------------------------------
    e = os.environ if env is None else env
    for var, (section, key, cast) in _ENV_MAP.items():
        if e.get(var):
            setattr(getattr(cfg, section), key, cast(e[var]))
            cfg.sources[f"{section}.{key}"] = f"env:{var}"

    # -- CLI -----------------------------------------------------------
    for dotted, value in (overrides or {}).items():
        if value is None:
            continue
        section, _, key = dotted.partition(".")
        if section == "enabled_families":
            cfg.enabled_families = tuple(value)
            cfg.sources["enabled_families"] = "cli"
            continue
        obj = getattr(cfg, section, None)
        if obj is None or not hasattr(obj, key):
            raise KeyError(f"unknown configuration key {dotted!r}")
        setattr(obj, key, _cast_like(getattr(obj, key), value))
        cfg.sources[dotted] = "cli"

    return cfg


#: config.yaml key path -> FGHConfig attribute. Explicit rather than derived from the
#: dataclass field names, because the YAML is grouped by concern (`canonicalisation:`,
#: `relations:`, `pilot:`) and the dataclass is flat. A mapping you can read beats a
#: nesting convention you have to infer, and an unknown key raises rather than being
#: silently ignored — a mistyped policy key that does nothing is the worst outcome here.
_FGH_KEYS: dict[tuple[str, ...], str] = {
    ("publication_root",): "publication_root",
    ("artifact_set_version",): "artifact_set_version",
    ("canonicalisation", "adjudicate_only_load_bearing"): "adjudicate_only_load_bearing",
    ("canonicalisation", "max_candidates_per_probe"): "max_candidates_per_probe",
    ("canonicalisation", "recurrence_threshold"): "recurrence_threshold",
    ("relations", "require_verifier_verdict"): "require_verifier_verdict",
    ("relations", "publishing_support_status"): "publishing_support_status",
    ("reconciliation", "triggers"): "reconciliation_triggers",
    ("reconciliation", "max_group_size"): "max_group_size",
    ("pilot", "per_family"): "pilot_per_family",
    ("pilot", "run_root"): "pilot_run_root",
    ("pilot", "require_full_family_coverage"): "pilot_require_full_family_coverage",
    ("pilot", "reconcile_calls"): "pilot_reconcile_calls",
    ("resume", "reuse_transport_failures"): "reuse_transport_failures",
    ("resume", "reuse_schema_failures"): "reuse_schema_failures",
}


def _load_fgh(cfg: "Phase2Config", block: dict[str, Any], origin: str) -> None:
    """Apply the ``phase2.fgh`` block, refusing any key no code reads."""
    seen: set[tuple[str, ...]] = set()

    def walk(node: Any, prefix: tuple[str, ...]) -> None:
        if not isinstance(node, dict):
            return
        for key, value in node.items():
            path = prefix + (str(key),)
            if isinstance(value, dict):
                walk(value, path)
                continue
            attr = _FGH_KEYS.get(path)
            if attr is None:
                raise KeyError(
                    f"unknown configuration key phase2.fgh.{'.'.join(path)}; known keys "
                    f"are {sorted('.'.join(k) for k in _FGH_KEYS)}")
            seen.add(path)
            current = getattr(cfg.fgh, attr)
            if isinstance(current, tuple):
                setattr(cfg.fgh, attr, tuple(str(x) for x in (value or ())))
            elif value is not None:
                setattr(cfg.fgh, attr, _cast_like(current, value))
            cfg.sources[f"fgh.{attr}"] = origin

    walk(block, ())


def _cast_like(current: Any, value: Any) -> Any:
    if current is None:
        return value
    if isinstance(current, bool):
        return value if isinstance(value, bool) else str(value).lower() in ("1", "true", "yes")
    if isinstance(current, int) and not isinstance(value, bool):
        return int(value)
    if isinstance(current, float):
        return float(value)
    if isinstance(current, str):
        return str(value)
    return value


def write_resolved(path: Path, cfg: Phase2Config) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg.describe(), indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")
