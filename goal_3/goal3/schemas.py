"""Typed data contract for the Goal 3 pipeline.

Plain dataclasses (small dependency surface). LLM output is UNTRUSTED, so every
``from_dict`` coerces defensively and every structural invariant is checked
explicitly — failures should be loud and specific.

The five-way distinction from the project rules is encoded directly in
:class:`AttackHypothesis` (iso_defined / modeling_abstraction / implementation_
assumption / candidate_vulnerability / formally_checked_result) so the generator
is structurally forced to keep them apart.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

# ---------------------------------------------------------------------------
# Controlled vocabularies
# ---------------------------------------------------------------------------

MODES = ("AC", "DC", "WPT", "ACDP", "COMMON")

SECURITY_PROPERTIES = frozenset({
    "confidentiality", "integrity", "authentication", "authorization",
    "freshness", "availability", "safety", "non_repudiation", "unclear",
})

# Dolev-Yao attacker capabilities (the abstraction Goal 3 reasons in).
DY_CAPABILITIES = frozenset({
    "observe", "block", "drop", "delay", "reorder", "replay",
    "inject", "modify", "redirect", "impersonate",
})

# Evaluator verdicts. The first four are TERMINAL for a unit; "needs_more_evidence"
# keeps the inner loop going.
VERDICTS = frozenset({
    "supported",                 # evidence supports the candidate's preconditions
    "rejected",                  # spec evidence blocks/refutes the candidate
    "implementation_dependent",  # outcome hinges on behavior ISO leaves open
    "inconclusive",             # search exhausted without a determination
    "needs_more_evidence",       # keep looping with revised queries
})


class ValidationError(ValueError):
    """Raised when an LLM-derived object violates a structural invariant."""


# ---------------------------------------------------------------------------
# Defensive coercion helpers
# ---------------------------------------------------------------------------

def _as_str(x: Any, default: str = "") -> str:
    if x is None:
        return default
    return x.strip() if isinstance(x, str) else str(x)


def _as_str_list(x: Any) -> List[str]:
    if x is None:
        return []
    if isinstance(x, str):
        return [x.strip()] if x.strip() else []
    if isinstance(x, (list, tuple, set)):
        out: List[str] = []
        for s in x:
            if s is None:
                continue
            v = s.strip() if isinstance(s, str) else str(s)
            if v:
                out.append(v)
        return out
    return [str(x)]


def _norm_mode(m: Any) -> str:
    s = _as_str(m).upper()
    return s


def _norm_property(p: Any) -> str:
    s = _as_str(p, "unclear").lower().replace("-", "_").replace(" ", "_")
    return s if s in SECURITY_PROPERTIES else "unclear"


# ===========================================================================
# CVE threat-pattern abstraction (from the CVE adapter)
# ===========================================================================

@dataclass
class CVEThreatPattern:
    """Textual, source-protocol threat-pattern abstraction derived from a CVE.

    This is a PLANNING SEED only. It describes the source protocol's vulnerability
    pattern; it is NOT evidence that ISO 15118-20 shares the weakness.
    """
    cve_id: str = ""
    source: str = ""                       # "web_tavily" | "pasted_text"
    affected_component: List[str] = field(default_factory=list)
    vulnerability_type: str = ""
    attack_surface: str = ""
    protocol_phase: str = ""
    attacker_prerequisites: List[str] = field(default_factory=list)
    attacker_capabilities: List[str] = field(default_factory=list)   # DY-style, free text ok
    honest_protocol_actions: List[str] = field(default_factory=list)
    attacker_actions: List[str] = field(default_factory=list)
    interleaving: List[str] = field(default_factory=list)            # attacker vs honest action order
    vulnerable_preconditions: List[str] = field(default_factory=list)
    affected_security_property: List[str] = field(default_factory=list)
    source_protocol_assumptions: List[str] = field(default_factory=list)
    abstract_pattern: str = ""             # one-paragraph transferable summary
    unknowns: List[str] = field(default_factory=list)
    evidence_strength: str = "unknown"
    raw_threat_ir: Dict[str, Any] = field(default_factory=dict)  # full ThreatIR for provenance

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def summary_text(self) -> str:
        """A compact textual seed for the planner prompt."""
        def block(title: str, items: List[str]) -> str:
            if not items:
                return ""
            return f"{title}:\n" + "\n".join(f"  - {i}" for i in items) + "\n"
        parts = [f"CVE: {self.cve_id or 'pasted description'} (source: {self.source})"]
        if self.vulnerability_type:
            parts.append(f"Vulnerability type: {self.vulnerability_type}")
        if self.attack_surface:
            parts.append(f"Attack surface: {self.attack_surface}")
        if self.protocol_phase:
            parts.append(f"Protocol phase: {self.protocol_phase}")
        if self.abstract_pattern:
            parts.append(f"Abstract transferable pattern: {self.abstract_pattern}")
        body = "\n".join(parts) + "\n"
        body += block("Attacker capabilities (source protocol)", self.attacker_capabilities)
        body += block("Attacker actions", self.attacker_actions)
        body += block("Honest protocol actions", self.honest_protocol_actions)
        body += block("Attacker/honest interleaving", self.interleaving)
        body += block("Vulnerable preconditions", self.vulnerable_preconditions)
        body += block("Source-protocol assumptions", self.source_protocol_assumptions)
        body += block("Affected security property", self.affected_security_property)
        body += block("Unknowns", self.unknowns)
        return body.strip()


# ===========================================================================
# Planner output
# ===========================================================================

@dataclass
class CandidateDirection:
    """One independent, mode-scoped investigation direction. A HYPOTHESIS to
    investigate, never a conclusion."""
    candidate_id: str
    title: str = ""
    mode: str = ""                          # single mode this unit runs in
    security_property: str = "unclear"
    hypothesis: str = ""                    # the candidate to investigate
    candidate_queries: List[str] = field(default_factory=list)   # retrieval queries
    expected_evidence: List[str] = field(default_factory=list)
    possible_blocking_guards: List[str] = field(default_factory=list)
    reasoning: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Dict[str, Any], *, mode: str, idx: int) -> "CandidateDirection":
        cid = _as_str(d.get("candidate_id")) or f"{mode.lower()}_cand_{idx:02d}"
        return cls(
            candidate_id=cid,
            title=_as_str(d.get("title")),
            mode=mode.upper(),
            security_property=_norm_property(d.get("security_property")),
            hypothesis=_as_str(d.get("hypothesis") or d.get("planner_direction")),
            candidate_queries=_as_str_list(d.get("candidate_queries") or d.get("queries")),
            expected_evidence=_as_str_list(d.get("expected_evidence")),
            possible_blocking_guards=_as_str_list(d.get("possible_blocking_guards")),
            reasoning=_as_str(d.get("reasoning")),
        )


@dataclass
class PlannerResult:
    user_query: str = ""
    cve_seeded: bool = False
    query_interpretation: str = ""
    explicit_mode_found: bool = False
    modes_to_run: List[str] = field(default_factory=list)
    # candidate directions grouped under their mode (outer loop processes by mode)
    candidates_by_mode: Dict[str, List[CandidateDirection]] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "user_query": self.user_query,
            "cve_seeded": self.cve_seeded,
            "query_interpretation": self.query_interpretation,
            "explicit_mode_found": self.explicit_mode_found,
            "modes_to_run": list(self.modes_to_run),
            "candidates_by_mode": {
                m: [c.to_dict() for c in cs] for m, cs in self.candidates_by_mode.items()
            },
        }

    def validate(self, supported: List[str], max_per_mode: int) -> None:
        sm = set(supported)
        if not self.modes_to_run:
            raise ValidationError("modes_to_run is empty")
        for m in self.modes_to_run:
            if m not in sm:
                raise ValidationError(f"mode {m!r} not in supported {sorted(sm)}")
        seen_ids: set[str] = set()
        for m, cands in self.candidates_by_mode.items():
            if m not in self.modes_to_run:
                raise ValidationError(f"candidates for mode {m!r} not in modes_to_run")
            if len(cands) > max_per_mode:
                raise ValidationError(
                    f"mode {m}: {len(cands)} candidates > max_per_mode={max_per_mode}")
            for c in cands:
                if c.mode != m:
                    raise ValidationError(
                        f"candidate {c.candidate_id}: mode {c.mode!r} != group {m!r}")
                if not c.candidate_queries:
                    raise ValidationError(
                        f"candidate {c.candidate_id}: no candidate_queries (search is "
                        "required — a planner direction without queries cannot retrieve)")
                if c.candidate_id in seen_ids:
                    raise ValidationError(f"duplicate candidate_id {c.candidate_id!r}")
                seen_ids.add(c.candidate_id)


# ===========================================================================
# Retriever output (normalized from graph_rag.run_pipeline)
# ===========================================================================

@dataclass
class EvidenceItem:
    node_id: str = ""
    node_type: str = ""
    modes: List[str] = field(default_factory=list)
    score: float = 0.0
    text_preview: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RetrievalResult:
    query: str = ""
    mode: Optional[str] = None
    available: bool = True              # False -> retriever could not run at all
    used_llm: bool = False             # True = full self-reflection; False = graph-only
    sufficient: Optional[bool] = None  # from graph_rag self-reflection (None if graph-only)
    evidence: List[EvidenceItem] = field(default_factory=list)
    grounded_answer: str = ""          # graph_rag's grounded synthesis (if use_llm)
    citations: List[str] = field(default_factory=list)
    coverage_gaps: List[str] = field(default_factory=list)
    per_sub_question: List[Dict[str, Any]] = field(default_factory=list)
    next_query_hint: str = ""          # graph_rag's own gap query, if any
    note: str = ""                     # human-readable status / degradation note

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        return d

    def evidence_text(self, limit: int = 40) -> str:
        if not self.evidence:
            return "(no evidence retrieved)"
        rows = []
        for e in self.evidence[:limit]:
            modes = ",".join(e.modes) if e.modes else "?"
            rows.append(f"[{e.node_id} | {e.node_type} | modes={modes}] {e.text_preview}")
        return "\n".join(rows)


# ===========================================================================
# Generator output — the textual Dolev-Yao-style candidate attack hypothesis
# ===========================================================================

@dataclass
class AttackHypothesis:
    """Evidence-grounded, textual candidate attack. The five-way distinction is
    explicit so analysis never collapses spec fact, abstraction, assumption,
    candidate, and (future) formal result into one claim."""
    mode: str = ""
    candidate_id: str = ""
    title: str = ""
    security_property: str = "unclear"

    # Dolev-Yao attacker model used for THIS candidate
    attacker_capabilities: List[str] = field(default_factory=list)  # subset of DY_CAPABILITIES (+free text)
    attacker_can_observe: List[str] = field(default_factory=list)
    attacker_can_block: List[str] = field(default_factory=list)
    attacker_can_replay: List[str] = field(default_factory=list)
    attacker_can_inject: List[str] = field(default_factory=list)

    honest_actions: List[str] = field(default_factory=list)         # honest EVCC/SECC steps
    attack_narrative: str = ""                                      # sequential textual attack
    attack_sequence: List[str] = field(default_factory=list)        # ordered steps (interleaved)

    # The five-way distinction
    iso_defined_behavior: List[str] = field(default_factory=list)   # must cite evidence
    modeling_abstraction: List[str] = field(default_factory=list)
    implementation_assumptions: List[str] = field(default_factory=list)
    candidate_vulnerability: str = ""
    formally_checked_result: str = "not_checked"                    # Goal 2 is a later stage

    supporting_evidence: List[str] = field(default_factory=list)    # node_ids / quotes that support
    weakening_evidence: List[str] = field(default_factory=list)     # node_ids / quotes that block
    missing_evidence: List[str] = field(default_factory=list)
    assumes_crypto_break: bool = False
    confidence_label: str = "Unclear"      # Certain | Likely | Unclear | Guessing

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Dict[str, Any], *, mode: str, candidate_id: str) -> "AttackHypothesis":
        return cls(
            mode=mode.upper(),
            candidate_id=candidate_id,
            title=_as_str(d.get("title")),
            security_property=_norm_property(d.get("security_property")),
            attacker_capabilities=_as_str_list(d.get("attacker_capabilities")),
            attacker_can_observe=_as_str_list(d.get("attacker_can_observe")),
            attacker_can_block=_as_str_list(d.get("attacker_can_block")),
            attacker_can_replay=_as_str_list(d.get("attacker_can_replay")),
            attacker_can_inject=_as_str_list(d.get("attacker_can_inject")),
            honest_actions=_as_str_list(d.get("honest_actions")),
            attack_narrative=_as_str(d.get("attack_narrative")),
            attack_sequence=_as_str_list(d.get("attack_sequence")),
            iso_defined_behavior=_as_str_list(d.get("iso_defined_behavior")),
            modeling_abstraction=_as_str_list(d.get("modeling_abstraction")),
            implementation_assumptions=_as_str_list(d.get("implementation_assumptions")),
            candidate_vulnerability=_as_str(d.get("candidate_vulnerability")),
            formally_checked_result=_as_str(d.get("formally_checked_result"), "not_checked"),
            supporting_evidence=_as_str_list(d.get("supporting_evidence")),
            weakening_evidence=_as_str_list(d.get("weakening_evidence")),
            missing_evidence=_as_str_list(d.get("missing_evidence")),
            assumes_crypto_break=bool(d.get("assumes_crypto_break", False)),
            confidence_label=_as_str(d.get("confidence_label"), "Unclear"),
        )


# ===========================================================================
# Evaluator output
# ===========================================================================

@dataclass
class EvaluatorResult:
    verdict: str = "needs_more_evidence"
    rationale: str = ""
    threat_model_correct: Optional[bool] = None
    unsupported_parts: List[str] = field(default_factory=list)
    mixes_modes: bool = False
    assumes_crypto_break_unstated: bool = False
    revised_candidate_queries: List[str] = field(default_factory=list)
    confidence_label: str = "Unclear"

    @property
    def terminal(self) -> bool:
        return self.verdict in {"supported", "rejected",
                                "implementation_dependent", "inconclusive"}

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "EvaluatorResult":
        v = _as_str(d.get("verdict"), "needs_more_evidence").lower().replace("-", "_").replace(" ", "_")
        if v not in VERDICTS:
            v = "needs_more_evidence"
        tmc = d.get("threat_model_correct")
        if isinstance(tmc, str):
            tmc = tmc.strip().lower() in {"true", "yes", "correct"}
        return cls(
            verdict=v,
            rationale=_as_str(d.get("rationale")),
            threat_model_correct=tmc if isinstance(tmc, bool) else None,
            unsupported_parts=_as_str_list(d.get("unsupported_parts")),
            mixes_modes=bool(d.get("mixes_modes", False)),
            assumes_crypto_break_unstated=bool(d.get("assumes_crypto_break_unstated", False)),
            revised_candidate_queries=_as_str_list(d.get("revised_candidate_queries")),
            confidence_label=_as_str(d.get("confidence_label"), "Unclear"),
        )


# ===========================================================================
# Per-unit and full-run results
# ===========================================================================

@dataclass
class UnitResult:
    """Result of one (mode, candidate) investigation after the inner loop."""
    mode: str
    candidate_id: str
    title: str = ""
    rounds: int = 0
    final_verdict: str = "inconclusive"
    hypothesis: Optional[Dict[str, Any]] = None
    evaluation: Optional[Dict[str, Any]] = None
    retrieval_trace: List[Dict[str, Any]] = field(default_factory=list)
    stop_reason: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RunResult:
    user_query: str = ""
    cve_id: str = ""
    planner: Optional[Dict[str, Any]] = None
    units: List[UnitResult] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "user_query": self.user_query,
            "cve_id": self.cve_id,
            "planner": self.planner,
            "units": [u.to_dict() for u in self.units],
        }
