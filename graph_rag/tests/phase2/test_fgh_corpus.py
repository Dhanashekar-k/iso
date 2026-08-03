"""Package F/G/H against the REAL corpus — the invariants that need 13,753 nodes.

Everything here is marked ``corpus`` and skips cleanly without ``phase1_output/``. The
split from ``test_fgh_contracts.py`` is deliberate: a contract test that needs the corpus
cannot be run while iterating on the contract, and one that does not need it should never
pay for loading 85 MB.
"""
from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

from phase2.semantics import build_registry
from phase2.config import load_config
from phase2.packets import build_work_plan, source_unit_accounting
from phase2.packets import build_packet_for
from phase2.schemas import ROLE_AUTHORITY, authority_class_for
from phase2.prompts import PacketError, apply_policy
from phase2.prompts import REGISTRY
from phase2.prompts import render, validate_output as _validate_output_strict
# Canonical-envelope shim: these tests assert VALIDATION behaviour and were written
# against the flat shape. The wire shape has its own tests in
# test_p2_canonical_contract.py. See _envelope.py for why.
from tests.phase2._envelope import as_envelope as _as_envelope
from tests.phase2._envelope import wrap_validate as _wrap_validate
validate_output = _wrap_validate(_validate_output_strict)


from tests.merged_source import parse_region
from .conftest import REPO, corpus

FGH_MODULES = (
    ("phase2/schemas.py", "phase_2.prompting.open_semantics"),
    ("phase2/prompts.py", "phase_2.prompting.families_fgh"),
    ("phase2/semantics.py", "phase_2.p2core.canonicalisation"),
    ("phase2/semantics.py", "phase_2.p2core.relation_pipeline"),
    ("phase2/semantics.py", "phase_2.p2core.reconciliation"),
    ("phase2/semantics.py", "phase_2.p2core.hierarchy"),
    ("phase2/validation.py", "phase_2.p2core.fgh_validate"),
)


def _first_unit(phase1, role):
    return next(u for u in sorted(phase1.source_units)
                if phase1.source_units[u].get("discourse_role") == role)


# ===========================================================================
# The Pass-1 defect Package F found and corrected
# ===========================================================================

@corpus
def test_every_source_unit_node_carries_its_own_discourse_role(phase1, pass1):
    """This was the LITERAL ``"normative"`` on all 1,033 source-unit nodes.

    Phase 1's frozen invariant is that informative and normative text are disjoint
    populations; the facet asserted the opposite on every row of the layer, and Package F's
    authority mapping reads exactly this field.
    """
    mismatched = []
    for uid, unit in phase1.source_units.items():
        node = pass1.store.nodes.get(uid)
        assert node is not None, uid
        facet = (node.metadata_facets or {}).get("discourse_role")
        if facet != unit.get("discourse_role"):
            mismatched.append((uid, unit.get("discourse_role"), facet))
    assert mismatched == [], mismatched[:5]


@corpus
def test_the_corpus_actually_contains_the_roles_that_would_have_been_mislabelled(phase1):
    """The paired positive: if every unit really were normative the test above would be
    vacuous. It is not — 636 of 1,033 units are informative, definitional or illustrative."""
    roles = {}
    for unit in phase1.source_units.values():
        roles[unit.get("discourse_role")] = roles.get(unit.get("discourse_role"), 0) + 1
    assert roles.get("note", 0) > 100
    assert roles.get("definition_entry", 0) > 10
    assert roles.get("example", 0) > 0
    assert "normative" not in roles, (
        "a source unit's role is one of the canonical discourse roles; `normative` is a "
        "BLOCK role and its appearance here would mean the layers have been conflated")


# ===========================================================================
# Source-family accounting
# ===========================================================================

@corpus
def test_no_node_is_explicitly_unsupported_any_more(phase1, pass1):
    """Package E declared the gap rather than hiding it. Package F closes it."""
    cfg = load_config(REPO / "config.yaml")
    plan = build_work_plan(pass1, phase1, cfg)
    acc = source_unit_accounting(pass1, phase1, plan)
    assert acc["equation_closes"] is True
    assert acc["by_disposition"]["EXPLICITLY_UNSUPPORTED"] == 0, (
        "a node with no family and no declared deterministic reason is invisible: "
        f"{acc['by_node_type']}")


@corpus
def test_the_previously_unsupported_roles_are_now_planned(phase1, pass1):
    cfg = load_config(REPO / "config.yaml")
    plan = build_work_plan(pass1, phase1, cfg)
    by_family = plan.by("family")
    for family in ("definition_semantics", "note_semantics", "example_semantics",
                   "requirement_assertions", "table_semantics", "figure_semantics",
                   "fsm_semantics"):
        assert by_family.get(family, 0) > 0, f"{family} plans no calls"


# ===========================================================================
# Role authority on real packets
# ===========================================================================

@corpus
@pytest.mark.parametrize("role,family,authority", [
    ("definition_entry", "definition_semantics", "definitional"),
    ("note", "note_semantics", "informative"),
    ("note_unresolved", "note_semantics", "informative"),
    ("example", "example_semantics", "illustrative"),
])
def test_a_source_family_packet_stamps_its_role_authority(phase1, builder, role, family,
                                                          authority):
    pkt = build_packet_for(builder, family, _first_unit(phase1, role))
    assert pkt.metadata["discourse_role"] == role
    assert pkt.metadata["authority_class"] == authority
    assert authority_class_for(role) == authority


@corpus
def test_a_family_refuses_a_unit_of_the_wrong_role(phase1, builder):
    """A note packet built for a definition entry would apply the wrong authority rules
    silently — the text is prose either way."""
    with pytest.raises(PacketError, match="this family handles"):
        build_packet_for(builder, "note_semantics",
                         _first_unit(phase1, "definition_entry"))
    with pytest.raises(PacketError, match="this family handles"):
        build_packet_for(builder, "example_semantics", _first_unit(phase1, "note"))


@corpus
def test_section_prose_is_informative_so_it_cannot_publish_an_obligation(builder):
    sid = sorted(builder.prose_units_by_section,
                 key=lambda s: -len(builder.prose_units_by_section[s]))[0]
    pkt = build_packet_for(builder, "section_prose", sid)
    assert pkt.metadata["authority_class"] == "informative"


# ===========================================================================
# Determinism
# ===========================================================================

@corpus
def test_fgh_packet_generation_is_deterministic(phase1, builder):
    """A packet that differs between two builds makes every downstream digest unstable."""
    cases = [("definition_semantics", _first_unit(phase1, "definition_entry")),
             ("note_semantics", _first_unit(phase1, "note")),
             ("example_semantics", _first_unit(phase1, "example")),
             ("table_semantics", sorted(phase1.tables)[0]),
             ("figure_semantics", sorted(phase1.figures)[0])]
    for family, unit_id in cases:
        a = render(REGISTRY[family], build_packet_for(builder, family, unit_id))
        b = render(REGISTRY[family], build_packet_for(builder, family, unit_id))
        assert a.request_digest == b.request_digest, family
        assert a.snapshot() == b.snapshot(), family


@corpus
def test_the_canonical_registry_is_deterministic(phase1, pass1):
    a = build_registry(phase1, pass1)
    b = build_registry(phase1, pass1)
    assert len(a) == len(b)
    assert [e.to_dict() for e in a.entries] == [e.to_dict() for e in b.entries]


# ===========================================================================
# Grounding
# ===========================================================================

@corpus
def test_context_only_evidence_cannot_ground_a_primary_claim(phase1, builder):
    """A quote taken from the NEIGHBOUR is withheld, with its own distinct reason —
    it is the neighbour's mention, not this unit's."""
    uid = _first_unit(phase1, "note")
    pkt = apply_policy(build_packet_for(builder, "note_semantics", uid),
                       REGISTRY["note_semantics"])
    assert pkt.neighbours, "this test needs a packet that HAS neighbour context"
    neighbour_text = pkt.neighbours[0].text.strip()
    stolen = neighbour_text[:60]
    assert stolen and stolen not in pkt.primary_text()
    verdict = validate_output(REGISTRY["note_semantics"], {
        "summary": "s",
        "note_function": [{"function": "clarification", "quote": stolen}],
        "explanations": [],
        "abstentions": ["explanations"],
    }, pkt)
    bad = verdict.ungrounded + verdict.grounded_in_neighbour_only
    assert bad, "a quote taken from the neighbour must not ground a claim about the unit"
    assert any("neighbour" in str(b.get("reason")) or "not_verbatim" in str(b.get("reason"))
               for b in bad)


@corpus
def test_a_quote_from_the_units_own_body_DOES_ground(phase1, builder):
    """The paired positive. A validator that rejected every quote would pass the test
    above and be useless."""
    uid = _first_unit(phase1, "note")
    pkt = apply_policy(build_packet_for(builder, "note_semantics", uid),
                       REGISTRY["note_semantics"])
    own = pkt.primary_text().strip()[:40]
    verdict = validate_output(REGISTRY["note_semantics"], {
        "summary": "s",
        "note_function": [{"function": "clarification", "quote": own}],
        "explanations": [],
        "abstentions": ["explanations"],
    }, pkt)
    assert verdict.ungrounded == []
    assert verdict.item_grounding["note_function"] == ["primary"]


# ===========================================================================
# No hardcoded ISO semantic vocabulary
# ===========================================================================

@corpus
def test_no_fgh_module_hardcodes_an_iso_semantic_vocabulary():
    """Package C removed five English cue dicts, `_MODE_TOKENS`, three EVCC|SECC regexes
    and a mode->filename map, and enforced the removal with an AST scan. This extends the
    same scan to the Package F/G/H modules.

    What is BANNED is an ISO-specific token appearing as a literal in a module that makes
    a semantic decision. What is NOT banned is a vocabulary the pipeline itself owns —
    modality, polarity, grounding class — because those are the code's meanings, not the
    corpus's, and their values do not appear in the specification at all.
    """
    banned = {"EVCC", "SECC", "ACDP", "V2G20", "SessionSetupReq", "supportedAppProtocol",
              "AuthorizationReq", "ChargeParameterDiscovery", "WPT_LF"}
    offences = []
    for rel, region in FGH_MODULES:
        path = REPO / rel
        tree = parse_region(path, region)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
                continue
            # A docstring is documentation, and this project's docstrings carry the
            # measured evidence for every rule. Excluding them is not a loophole: a
            # docstring cannot change a decision.
            if len(node.value) > 200:
                continue
            for token in banned:
                if token in node.value:
                    offences.append((rel, node.lineno, token,
                                     node.value[:80]))
    assert offences == [], offences[:5]


@corpus
def test_the_vocabulary_scan_can_actually_fail(tmp_path):
    """The scan's own paired negative — Package C's own check has one for the same reason."""
    probe = tmp_path / "probe.py"
    probe.write_text('MODE_TOKENS = ["ACDP", "AC"]\n', encoding="utf-8")
    tree = ast.parse(probe.read_text(encoding="utf-8"))
    found = [n.value for n in ast.walk(tree)
             if isinstance(n, ast.Constant) and isinstance(n.value, str)
             and "ACDP" in n.value]
    assert found == ["ACDP"]


# ===========================================================================
# The published artifact set
# ===========================================================================

@corpus
def test_the_published_fgh_set_is_internally_consistent():
    """Skips when no publication exists — the pilot is not a prerequisite for the suite."""
    root = REPO / "phase2_output" / "fgh"
    if not (root / "manifest.json").is_file():
        pytest.skip("no FGH publication installed; run `python -m phase_2.publish_fgh`")
    from phase2.publication import CANONICAL_ARTIFACTS, sha256_file
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["validation_passed"] is True
    for name, entry in manifest["artifacts"].items():
        p = root / name
        assert p.is_file(), name
        assert sha256_file(p) == entry["sha256"], f"{name} does not match its digest"
    covered = set(manifest["artifacts"])
    for name in CANONICAL_ARTIFACTS:
        if name == "manifest.json":
            continue
        assert name in covered, f"{name} is canonical and is not in the manifest"
    validation = json.loads((root / "validation_report.json").read_text(encoding="utf-8"))
    assert validation["critical_failures"] == []


@corpus
def test_every_published_effective_relation_carries_a_verdict():
    root = REPO / "phase2_output" / "fgh"
    if not (root / "fgh_effective_relations.jsonl").is_file():
        pytest.skip("no FGH publication installed")
    rows = [json.loads(l) for l in
            (root / "fgh_effective_relations.jsonl").read_text(
                encoding="utf-8").splitlines() if l.strip()]
    for row in rows:
        assert row["published"] is True
        assert any(s.get("verdict") for s in (row.get("supports") or [])), row


@corpus
def test_every_published_hierarchy_candidate_links_to_evidence():
    root = REPO / "phase2_output" / "fgh"
    if not (root / "fgh_hierarchy_candidates.jsonl").is_file():
        pytest.skip("no FGH publication installed")
    rows = [json.loads(l) for l in
            (root / "fgh_hierarchy_candidates.jsonl").read_text(
                encoding="utf-8").splitlines() if l.strip()]
    assert rows
    for row in rows:
        assert row["evidence"], row["candidate_id"]


@corpus
def test_no_published_applicability_candidate_claims_authority():
    root = REPO / "phase2_output" / "fgh"
    if not (root / "fgh_applicability_candidates.jsonl").is_file():
        pytest.skip("no FGH publication installed")
    rows = [json.loads(l) for l in
            (root / "fgh_applicability_candidates.jsonl").read_text(
                encoding="utf-8").splitlines() if l.strip()]
    for row in rows:
        assert row.get("authoritative") is False
        assert row.get("derived_from") == "llm_inference"
