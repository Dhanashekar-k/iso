"""Package E — evidence zones, whole-section prose packets, packet identity.

The two properties this file exists to hold:

1. **The model-visible packet and the grounding validator agree on admissible evidence**
   (§5.2). They agree because they call the same function, and a test that only checked
   the outcome would not notice if a second, private copy of the rule reappeared.
2. **A structural marker is a POSITION, not evidence** (§5.3). A marker names a record
   that is enriched elsewhere; quoting one must not ground anything.
"""
from __future__ import annotations

import pytest

from phase2 import schemas as EZ
from phase2 import prompts as R
from phase2.schemas import (PACKET_SECTIONS, SECTION_LINKED,
                                         SECTION_PRIMARY)
from phase2.prompts import EvidenceItem, EvidencePacket, apply_policy
from phase2.prompts import REGISTRY
from tests.phase2.conftest import corpus


# ---------------------------------------------------------------------------
# §5.2 the three zones
# ---------------------------------------------------------------------------

def test_the_zone_map_is_total_and_disjoint():
    """A packet section with no zone would be invisible to the grounding rule."""
    assert set(EZ.SECTION_ZONE) == set(PACKET_SECTIONS)
    assert set(EZ.SECTION_ZONE.values()) <= set(EZ.ZONES)


def test_primary_is_the_only_zone_that_grounds_a_claim_about_the_unit():
    fam = REGISTRY["requirement_semantics"]
    pkt = EvidencePacket(
        unit_id="requirement:V2G20-1", unit_type="requirement",
        family="requirement_semantics",
        primary=[EvidenceItem("requirement:V2G20-1", "The SECC shall send the response.")],
        neighbours=[EvidenceItem("su:ordinary_prose:aaa", "A neighbouring paragraph.",
                                 label="previous_same_section",
                                 extra={"same_section": True})],
        linked=[EvidenceItem("requirement:V2G20-2", "A referenced requirement body.",
                             label="referenced_requirement")])
    ev = EZ.admissible_evidence(pkt, fam)
    assert ev.primary_ids == ["requirement:V2G20-1"]
    assert "su:ordinary_prose:aaa" in ev.context_ids
    assert R.verify_quote("The SECC shall send", ev.groundable_text)
    assert not R.verify_quote("A neighbouring paragraph", ev.groundable_text)


def test_a_family_that_does_not_declare_linked_groundable_still_shows_it():
    """Not admissible for grounding is not the same as not shown — the item stays in the
    packet as linked context, and the reason it cannot ground is recorded."""
    fam = REGISTRY["requirement_semantics"]
    assert SECTION_LINKED not in fam.grounding.groundable_sections
    pkt = EvidencePacket(
        unit_id="requirement:V2G20-1", unit_type="requirement",
        family="requirement_semantics",
        primary=[EvidenceItem("requirement:V2G20-1", "body")],
        linked=[EvidenceItem("requirement:V2G20-2", "linked body",
                             label="referenced_requirement")])
    ev = EZ.admissible_evidence(pkt, fam)
    assert ev.linked_ids == []
    assert "requirement:V2G20-2" in ev.context_ids
    assert ev.linked_excluded and "does not declare" in ev.linked_excluded[0]["reason"]


def test_an_item_that_declares_it_cannot_ground_is_excluded_with_a_reason():
    fam = REGISTRY["field_semantics"]
    assert SECTION_LINKED in fam.grounding.groundable_sections
    pkt = EvidencePacket(
        unit_id="field:x", unit_type="field", family="field_semantics",
        primary=[EvidenceItem("field:x", "the target row")],
        linked=[EvidenceItem("table:1", "the owning table caption",
                             extra={EZ.CAN_GROUND_FLAG: False}),
                EvidenceItem("field:x#type", "the row's own Type cell")])
    ev = EZ.admissible_evidence(pkt, fam)
    assert ev.linked_ids == ["field:x#type"]
    assert ev.linked_excluded[0]["id"] == "table:1"


def test_the_renderer_and_the_validator_read_the_same_admissible_set():
    """The §5.2 requirement, asserted structurally rather than by outcome.

    `validate_output` grounds against `admissible_evidence(...).groundable_text` and the
    snapshot header publishes `admissible_evidence(...)`'s zones. If someone reintroduces
    a private copy of the rule in either place, the two stop agreeing and this fails.
    """
    fam = REGISTRY["requirement_semantics"]
    pkt = apply_policy(EvidencePacket(
        unit_id="requirement:V2G20-1", unit_type="requirement",
        family="requirement_semantics",
        metadata={"unit_id": "requirement:V2G20-1", "requirement_id": "V2G20-1",
                  "section_id": "section:8", "section_title": "T", "clause_path": "8",
                  "discourse_role": "normative", "ownership_status": "owned",
                  "applicability_cues": {}},
        primary=[EvidenceItem("requirement:V2G20-1",
                              "The SECC shall send SessionSetupRes.")],
        neighbours=[EvidenceItem("su:ordinary_prose:aaa", "PowerDeliveryReq is elsewhere.",
                                 label="previous_same_section",
                                 extra={"same_section": True})]), fam)
    rp = R.render(fam, pkt)
    zones = rp.evidence_zones["zones"]
    assert zones[EZ.ZONE_PRIMARY] == ["requirement:V2G20-1"]
    assert "su:ordinary_prose:aaa" in zones[EZ.ZONE_CONTEXT]

    # The structural claim: the snapshot header's zones ARE the function's zones, and
    # the validator grounds against that same function's `groundable_text`. Asserting the
    # end-to-end outcome instead would pass just as well against two private copies of
    # the rule that happened to agree on this input.
    ev = EZ.admissible_evidence(pkt, fam)
    assert zones == ev.to_dict()["zones"]
    assert R.verify_token("SessionSetupRes", ev.groundable_text)
    assert not R.verify_token("PowerDeliveryReq", ev.groundable_text)
    assert R.verify_token("PowerDeliveryReq", ev.context_text)
    # and the source line the validator uses is that exact string
    import inspect
    src = inspect.getsource(R.validate_output)
    assert "admissible_evidence(packet, family)" in src
    assert "zones.groundable_text" in src


# ---------------------------------------------------------------------------
# §5.10 packet identity
# ---------------------------------------------------------------------------

def test_the_packet_identity_record_carries_every_required_field():
    fam = REGISTRY["requirement_semantics"]
    pkt = apply_policy(EvidencePacket(
        unit_id="requirement:V2G20-1", unit_type="requirement",
        family="requirement_semantics",
        metadata={"unit_id": "requirement:V2G20-1", "requirement_id": "V2G20-1",
                  "section_id": "section:8", "section_title": "T", "clause_path": "8",
                  "discourse_role": "normative", "ownership_status": "owned",
                  "applicability_cues": {}},
        primary=[EvidenceItem("requirement:V2G20-1", "body")]), fam)
    ident = R.render(fam, pkt).packet_identity
    for key in ("source_entity_id", "section_id", "packet_id", "part_index",
                "part_count", "prompt_contract_version", "family_version",
                "response_schema_id", "token_count", "structural_markers",
                "packet_digest"):
        assert key in ident, key
    assert ident["source_entity_id"] == "requirement:V2G20-1"
    assert ident["section_id"] == "section:8"


def test_repeated_packet_generation_is_deterministic():
    fam = REGISTRY["requirement_semantics"]

    def build():
        return R.render(fam, apply_policy(EvidencePacket(
            unit_id="requirement:V2G20-1", unit_type="requirement",
            family="requirement_semantics",
            metadata={"unit_id": "requirement:V2G20-1", "requirement_id": "V2G20-1",
                  "section_id": "section:8", "section_title": "T", "clause_path": "8",
                  "discourse_role": "normative", "ownership_status": "owned",
                  "applicability_cues": {}},
            primary=[EvidenceItem("requirement:V2G20-1", "body")]), fam))
    a, b = build(), build()
    assert a.request_digest == b.request_digest
    assert a.packet_identity == b.packet_identity
    assert a.snapshot() == b.snapshot()


# ---------------------------------------------------------------------------
# §5.6 the requirement marker
# ---------------------------------------------------------------------------

@corpus
def test_the_leading_requirement_marker_leaves_the_model_facing_body_only(phase1):
    body = phase1.requirement_body("V2G20-726")
    stripped, marker = phase1.requirement_body_for_prompt("V2G20-726")
    assert body.startswith("[V2G20-726]"), "the canonical record keeps the marker"
    assert marker == "[V2G20-726] "
    assert not stripped.startswith("[")
    assert body.endswith(stripped) and body == marker + stripped, (
        "everything after the marker is byte-identical")


@corpus
def test_a_bare_requirement_id_cannot_satisfy_quote_grounding(builder):
    """§5.6's actual point. With the marker in the evidence, `"[V2G20-726]"` was a
    verbatim substring of the body, so a quote-grounded field could be satisfied by
    quoting the unit's own identifier — a claim grounded in nothing."""
    pkt = builder.requirement_semantics("V2G20-726")
    primary = pkt.primary_text()
    assert not R.verify_quote("[V2G20-726]", primary)
    assert not R.verify_quote("V2G20-726", primary)
    # and the id is still available to the model, as metadata, where nothing grounds
    assert pkt.metadata["requirement_id"] == "V2G20-726"


@corpus
def test_a_mid_body_requirement_citation_is_not_stripped(phase1):
    """Only the LEADING marker goes. An id cited inside the body is a citation."""
    stripped, _ = phase1.requirement_body_for_prompt("V2G20-726")
    assert "V2G20-721" in stripped


# ---------------------------------------------------------------------------
# §5.3 whole-section prose packets
# ---------------------------------------------------------------------------

@corpus
def test_every_section_with_prose_gets_exactly_one_packet(builder):
    sections = sorted(builder.prose_units_by_section)
    assert len(sections) == 338
    seen = set()
    for sid in sections:
        pkt = builder.section_prose(sid)
        assert pkt.unit_id == sid
        assert pkt.metadata["source_unit_ids"], sid
        seen.add(sid)
    assert seen == set(sections)


@corpus
def test_a_section_packet_contains_every_prose_unit_of_its_section_in_order(builder):
    sid = max(builder.prose_units_by_section,
              key=lambda s: len(builder.prose_units_by_section[s]))
    pkt = builder.section_prose(sid)
    ids = pkt.metadata["source_unit_ids"]
    body = pkt.primary_text()
    assert len(ids) > 1
    positions = [body.index(f"[{i}]") for i in ids]
    assert positions == sorted(positions), "units appear in source order"
    for uid in ids:
        unit = builder.p1.source_units[uid]
        assert unit["text"][:60] in body


@corpus
def test_no_independently_enriched_record_body_is_duplicated_into_the_prose(builder):
    """§5.3: a requirement/table/figure is enriched against its OWN complete record.

    Reproducing its body inside the prose packet would send the same source text twice
    and let two calls make contradictory claims about one record.
    """
    nus = builder.p1.normative_units
    for sid in sorted(builder.prose_units_by_section)[:80]:
        pkt = builder.section_prose(sid)
        body = pkt.primary_text()
        for marker in pkt.metadata["structural_markers"]:
            if not marker["marker"].startswith("<<requirement V2G20-"):
                continue
            rid = marker["marker"].removeprefix("<<requirement ").removesuffix(">>")
            nu_body = str((nus.get(rid) or {}).get("normative_text") or "")
            if len(nu_body) > 80:
                assert nu_body[20:80] not in body, (sid, rid)


@corpus
def test_a_structural_marker_is_a_position_and_cannot_ground_a_claim(builder):
    fam = REGISTRY["section_prose"]
    marked = next(sid for sid in sorted(builder.prose_units_by_section)
                  if builder.section_prose(sid).metadata["structural_markers"])
    pkt = apply_policy(builder.section_prose(marked), fam)
    ev = EZ.admissible_evidence(pkt, fam)
    marker = pkt.metadata["structural_markers"][0]["marker"]
    # the marker IS in the body — it has to be, it marks a position in the prose —
    # but the record it names is not, so nothing about that record can be grounded here
    assert marker in ev.groundable_text
    rid = marker.removeprefix("<<requirement ").removesuffix(">>")
    if rid.startswith("V2G20-"):
        nu = builder.p1.normative_units.get(rid) or {}
        body = str(nu.get("normative_text") or "")
        if len(body) > 120:
            assert not R.verify_quote(body[30:120], ev.groundable_text)


@corpus
def test_every_section_packet_fits_the_configured_ceiling(builder):
    """The §5.4 measurement, on the COMPLETE rendered request with the real tokenizer."""
    from phase2.packets import build_token_counter
    from phase2.config import load_config
    fam = REGISTRY["section_prose"]
    counter = build_token_counter(allow_estimate=False)
    ceiling = load_config().llm.effective_input_ceiling
    worst = 0
    for sid in sorted(builder.prose_units_by_section):
        pkt = apply_policy(builder.section_prose(sid), fam)
        rp = R.render(fam, pkt, token_counter=counter, token_ceiling=ceiling)
        worst = max(worst, rp.measurements["tokenizer_input_tokens"])
        assert rp.packet_status == "ok", sid
    # NOT A PINNED LITERAL. It was `assert worst == 7113`, and Package F's
    # `section_prose/2` moved it to 8,967 — not because the corpus changed but because the
    # CONTRACT did: version 2 added five shared item shapes to the response schema and the
    # instruction that explains them, which is roughly 1,850 tokens of fixed overhead on
    # every section packet. A pin that moves whenever a contract legitimately changes has
    # only "fail" or "retype the number" as responses, which is the defect class this
    # repository has now hit three times.
    #
    # The PROPERTY is what matters and it is asserted: every section packet fits, with the
    # measured headroom reported. The headroom is small — Package E had 2,103 tokens of it
    # and Package F has ~250 — and that is a real finding for the full run rather than
    # something to encode as a new literal.
    assert worst < ceiling, f"largest section packet is {worst} of {ceiling}"
    print(f"largest section_prose packet: {worst} tokens, "
          f"{ceiling - worst} of headroom against {ceiling}")


@corpus
def test_the_split_path_is_exercised_even_though_this_corpus_never_needs_it(builder):
    """§5.5: implement and TEST the split, and log that it does not fire here."""
    from phase2.packets import build_token_counter
    from phase2 import packets as CH
    from phase2.packets import structure_for
    fam = REGISTRY["section_prose"]
    counter = build_token_counter(allow_estimate=False)
    sid = max(builder.prose_units_by_section,
              key=lambda s: len(builder.section_prose(s).primary_text()))
    pkt = apply_policy(builder.section_prose(sid), fam)
    # DERIVE the lowered ceiling from the family's MEASURED fixed overhead rather than
    # pinning it. It was `lowered = 4096`, with the comment "above the family's fixed
    # overhead, below the body" — a premise that stopped being true when `section_prose/2`
    # added the shared Package F item shapes to the response schema. The splitter then
    # correctly REFUSED (the overhead alone exceeded the ceiling), and the test failed for
    # the right reason with the wrong number.
    #
    # Overhead is measured by rendering the packet and subtracting the evidence, so this
    # test asks the same question after any contract change: with room for the overhead
    # plus a little body, does the splitter split on Phase 1's own seams?
    full = R.render(fam, pkt, token_counter=counter, token_ceiling=10 ** 6)
    body_tokens = counter.count(pkt.primary_text())
    overhead = full.measurements["tokenizer_input_tokens"] - body_tokens
    lowered = overhead + max(256, body_tokens // 4)
    assert lowered < full.measurements["tokenizer_input_tokens"], (
        "the lowered ceiling must be below the whole packet or nothing would split")
    sr = CH.split_packet(fam, pkt,
                         measure=CH.default_measure(fam, token_counter=counter,
                                                    token_ceiling=lowered),
                         source_type="section",
                         structure=structure_for(builder, "section_prose", sid, "section"))
    assert len(sr.parts) > 1
    assert all(p.size_tokens <= lowered for p in sr.parts)
    assert {p.section_id for p in sr.parts} == {sid}
    assert all(p.chunking_reason for p in sr.parts)


@corpus
def test_section_prose_replaces_per_unit_prose_calls_in_the_plan(pass1, phase1):
    from phase2.config import load_config
    from phase2.packets import build_work_plan
    plan = build_work_plan(pass1, phase1, load_config())
    by_family: dict[str, int] = {}
    for u in plan.units:
        by_family[u.family] = by_family.get(u.family, 0) + 1
    assert by_family["section_prose"] == 338
    # `passage_enrichment` keeps tables and figures, and plans no prose unit
    assert by_family["passage_enrichment"] == 502
    # Package F added `table_semantics` and `figure_semantics`, which read the SAME
    # records for a different task. That is not duplication: `passage_enrichment` produces
    # routing metadata and the F families produce per-row / per-part semantics, and the
    # two populations must match exactly or one of them is missing records.
    assert by_family["table_semantics"] + by_family["figure_semantics"] == \
        by_family["passage_enrichment"]
    assert not [u for u in plan.units
                if u.family == "passage_enrichment" and u.source_type not in
                ("table", "figure")]
    # No family ENRICHES a prose unit one at a time any more. `applicability_cue` still
    # targets individual source units, and that is right: applicability is a per-record
    # property, and a section-level cue could not say which unit it applied to.
    # Package F: the note / definition-entry / example source units DO get a per-unit
    # family now — that is the whole point of closing EXPLICITLY_UNSUPPORTED. What must
    # still hold is that no ORDINARY-PROSE unit is enriched one at a time, because that is
    # the call pattern `section_prose` replaced.
    per_unit_families = ("applicability_cue", "definition_semantics", "note_semantics",
                         "example_semantics")
    assert not [u for u in plan.units
                if u.unit_id.startswith("su:ordinary_prose:")
                and u.family not in ("applicability_cue",)]
    assert not [u for u in plan.units
                if u.unit_id.startswith("su:")
                and u.family not in per_unit_families]


@corpus
def test_no_source_unit_is_left_without_a_disposition(pass1, phase1):
    from phase2.config import load_config
    from phase2.packets import build_work_plan, source_unit_accounting
    cfg = load_config()
    plan = build_work_plan(pass1, phase1, cfg)
    acc = source_unit_accounting(pass1, phase1, plan)
    assert sum(acc["by_disposition"].values()) == acc["eligible_source_units"]
    su = acc["by_node_type"].get("source_unit", {})
    assert sum(su.values()) == len(phase1.source_units)
    assert set(su) <= {"DUPLICATE_SUPPRESSED", "EXPLICITLY_UNSUPPORTED",
                       "PLANNED_LLM_CALL"}
    # every ordinary-prose unit is either planned for an applicability cue or suppressed
    # as duplicate content of its section packet — never simply absent
    assert su.get("DUPLICATE_SUPPRESSED", 0) + su.get("PLANNED_LLM_CALL", 0) \
        + su.get("EXPLICITLY_UNSUPPORTED", 0) == len(phase1.source_units)
