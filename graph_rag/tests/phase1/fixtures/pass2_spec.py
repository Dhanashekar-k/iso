"""Synthetic mini-specs for the Phase 1 **Pass 2** semantic-correctness defects.

Each builder isolates ONE boundary decision so a failure names the rule that broke,
not "the parser changed". Kept separate from ``mini_spec.py`` (Pass 1 / table shapes)
so the two passes' fixtures cannot drift into each other.
"""
from __future__ import annotations

from .mini_spec import spec, clause, caption, table_html, HEADER3, rows3

# The ISO page furniture the OCR left inline, verbatim in shape (not wording) as it
# appears in `iso_summaries.md`.
COPYRIGHT_PERMISSION = (
    "Copied with the permission of ANSI on behalf of ISO in connection with USDOT "
    "National Electric Vehicle Infrastructure (NEVI) Formula Program."
)
COPYRIGHT_NOT_PERMITTED = "Copying not permitted. ©ISO. All rights reserved."
COPYRIGHT_FOOTER = "44 © ISO 2022 - All rights reserved"
RUNNING_HEADER = "ISO 15118-20:2022(E)"
PAGE_NUMBER = "184"


# ---------------------------------------------------------------------------
# A. NOTE boundaries
# ---------------------------------------------------------------------------

def note_single_paragraph() -> str:
    """One requirement, one self-contained NOTE, then a new requirement.
    The NOTE must not enter the first requirement's normative text and must not
    absorb the second requirement."""
    return spec(
        clause("8.6.3.1", "Common requirements"),
        "[V2G20-1001] The SECC shall send the ResponseCode OK.",
        "NOTE 1 This response code is informative only.",
        "[V2G20-1002] The EVCC shall accept the ResponseCode OK.",
    )


def note_multi_paragraph_mid_sentence() -> str:
    """The audited V2G20-462 shape: a NOTE truncated mid-phrase whose second block
    starts lowercase. The second block belongs to the NOTE, never to the requirement."""
    return spec(
        clause("8.6.3.1", "Common requirements"),
        "[V2G20-462] The message \"SessionSetupRes\" shall contain the specific "
        "ResponseCode \"OK_NewSessionEstablished\".",
        "NOTE 3 ResponseCode \"WARNING_CertificateValidationError\" is a catch-all "
        "response code. This includes cases where validation fails due to the OEM provisioning",
        "certificate because the SECC/SA cannot process the curves in the OEM provisioning "
        "certificate, the SECC will send the ResponseCode \"WARNING_CertificateValidationError\".",
        "[V2G20-2206] The message \"CertificateInstallationRes\" shall contain the "
        "ResponseCode \"WARNING_NoContractMatchingPCIDFound\".",
    )


def note_marker_only_body_follows() -> str:
    """A NOTE whose marker is alone on its line; the body is the next block. The body
    is NOTE text (strongest possible boundary evidence: the marker has no body)."""
    return spec(
        clause("7.7.1.2", "TCP"),
        "[V2G20-1010] The EVCC shall open a TCP connection.",
        "NOTE",
        "IETF RFC 793 has been updated by IETF RFC 1122 and IETF RFC 3168.",
        "[V2G20-1011] The SECC shall listen on the configured port.",
    )


def note_numbered_then_next_requirement() -> str:
    """A numbered NOTE immediately followed by the next requirement definition:
    the requirement marker is a hard boundary, whatever the punctuation."""
    return spec(
        clause("8.6.3.1", "Common requirements"),
        "[V2G20-1020] The SECC shall terminate the session",
        "NOTE 7 This applies to every transfer mode",
        "[V2G20-1021] The EVCC shall close the TCP connection.",
    )


def note_followed_by_normal_prose() -> str:
    """A NOTE that ends in a full stop followed by a new sentence. The prose is NOT
    NOTE text; ownership of the prose is Pass-1 behaviour and must not change."""
    return spec(
        clause("7.3.3", "Certificates"),
        "[V2G20-1030] The SECC shall store two V2G root CA certificates.",
        "NOTE 2 This requirement does not apply to a private SECC.",
        "There can be multiple V2G root CAs in a given market.",
    )


def note_interrupted_by_table_mid_sentence() -> str:
    """A NOTE truncated mid-phrase with a table between it and its continuation.
    The continuation evidence still holds; the evidence must say so."""
    return spec(
        clause("8.3.5.3.40", "Interrupted"),
        "[V2G20-1040] The SECC shall use the elements of Table 240.",
        "NOTE 4 The element is optional and is only present when the EVCC signalled",
        caption(240, "Semantics and type definition for Interrupted"),
        table_html([HEADER3, *rows3("Int")]),
        "support for it in the preceding ScheduleExchangeReq message.",
        "[V2G20-1041] The EVCC shall ignore unknown elements.",
    )


def note_interrupted_by_table_new_sentence() -> str:
    """A complete NOTE, a table, then a new sentence. The NOTE closes at the table
    boundary; the new sentence is not NOTE text."""
    return spec(
        clause("8.3.5.3.41", "Interrupted2"),
        "[V2G20-1050] The SECC shall use the elements of Table 241.",
        "NOTE 5 The element is optional.",
        caption(241, "Semantics and type definition for Interrupted2"),
        table_html([HEADER3, *rows3("Nxt")]),
        "The EVCC shall treat a missing element as unsupported.",
    )


def note_enumeration_continuation_is_ambiguous() -> str:
    """A NOTE ending in a full stop followed by an enumeration item. Undecidable:
    the item may continue the NOTE or an enumeration opened before it. Must be kept
    separate with an UNRESOLVED association, never merged into normative text."""
    return spec(
        clause("7.3.2", "Certificates"),
        "[V2G20-1060] The SECC shall validate the certificate chain.",
        "NOTE 20 The certificate validation includes checking the following.",
        "a) The content of a leaf certificate has not been altered after issue.",
    )


def example_multi_paragraph_mid_sentence() -> str:
    """EXAMPLE behaves exactly like NOTE."""
    return spec(
        clause("5.2", "Requirement structure"),
        "[V2G20-1070] Requirements shall use the documented format.",
        "EXAMPLE The format below is applied to the requirements handed over from "
        "ISO 15118-2 without any",
        "change in meaning to the requirement text.",
        "[V2G20-1071] Updated requirements shall be marked.",
    )


# ---------------------------------------------------------------------------
# B. Boilerplate
# ---------------------------------------------------------------------------

def boilerplate_between_requirement_segments() -> str:
    """The audited V2G20-726 shape: a page break drops a footer, a permission notice
    and a copyright line between a requirement and its continuation."""
    return spec(
        clause("7.4", "Data link"),
        "[V2G20-726] Whenever the SECC receives the indication for a missing Data-Link, "
        "the SECC shall continue with [V2G20-721].",
        COPYRIGHT_FOOTER,
        COPYRIGHT_PERMISSION,
        COPYRIGHT_NOT_PERMITTED,
        "If the SECC identifies any error it shall indicate a data link error.",
        "[V2G20-727] The EVCC shall retry once.",
    )


def repeated_boilerplate() -> str:
    """The same notices at several page breaks: every occurrence must be classified,
    not just the first."""
    return spec(
        clause("8.1", "First"),
        "[V2G20-800] The SECC shall do the first thing.",
        PAGE_NUMBER,
        COPYRIGHT_PERMISSION,
        COPYRIGHT_NOT_PERMITTED,
        "[V2G20-801] The SECC shall do the second thing.",
        "298",
        COPYRIGHT_PERMISSION,
        COPYRIGHT_NOT_PERMITTED,
        "[V2G20-802] The SECC shall do the third thing.",
        RUNNING_HEADER,
    )


def boilerplate_adjacent_to_table() -> str:
    """Boilerplate between a caption and its table, and again straight after the
    table. Neither may become table semantic content."""
    return spec(
        clause("8.3.5.3.38", "Scheduled_SMDTControlMode"),
        caption(132, "Semantics and type definition for Scheduled_SMDTControlMode"),
        COPYRIGHT_PERMISSION,
        COPYRIGHT_NOT_PERMITTED,
        table_html([HEADER3, *rows3("Sched")]),
        PAGE_NUMBER,
        COPYRIGHT_PERMISSION,
        caption(133, "Semantics and type definition for Another"),
        table_html([HEADER3, *rows3("Other")]),
    )


def boilerplate_inside_definition_clause() -> str:
    """The audited 3.56 shape: a permission notice inside a clause-3 definition must
    not become part of the definiens."""
    return spec(
        clause("3", "Terms and definitions"),
        clause("3.56", ""),
        "smart meter",
        "device that is able to measure and monitor the energy used or generated",
        COPYRIGHT_PERMISSION,
        COPYRIGHT_NOT_PERMITTED,
        clause("3.57", ""),
        "supply equipment",
        "equipment used to supply energy",
    )


# ---------------------------------------------------------------------------
# C. Clause references
# ---------------------------------------------------------------------------

def clause_reference_recall() -> str:
    """One block per cue form actually used by ISO 15118-20."""
    return spec(
        clause("8", "Message definition"),
        clause("8.3", "Common messages"),
        clause("8.3.5", "Data types"),
        clause("8.3.5.2", "Simple types"),
        clause("8.3.5.2.2", "rationalNumberType"),
        clause("8.3.5.3", "Complex types"),
        clause("8.3.5.3.8", "messageHeaderType"),
        clause("8.6", "Sequencing"),
        clause("8.6.6", "Timeouts"),
        clause("7", "General"),
        clause("7.7", "Transport"),
        clause("7.7.3", "TLS"),
        clause("7.7.3.10", "Session resumption"),
        clause("3", "Terms and definitions"),
        clause("3.21", ""),
        "electric vehicle communication controller",
        "controller in the EV that communicates with the SECC",
        clause("8.3.5.3.99", "Body"),
        "[V2G20-2000] The element shall be encoded as defined in 8.3.5.2.2.",
        "[V2G20-2001] The header shall be as specified in 8.3.5.3.8.",
        "[V2G20-2002] The timer shall be handled refer to 8.6.6.",
        "[V2G20-2003] The session shall be resumed according to 7.7.3.10.",
        "[V2G20-2004] The behaviour is described in 7.7.3, see 8.6 for sequencing.",
        "[V2G20-2005] Refer to 8.3.5.3.8, 8.3.5.2.2 and 8.6.6 for the encoding.",
        "[V2G20-2006] The EVCC (3.21) shall start the timer as defined in Clause 8.6.",
        "[V2G20-2007] The element shall be present in accordance with subclause 8.3.5.",
    )


def clause_reference_precision() -> str:
    """Numeric shapes that must NEVER become clause references."""
    return spec(
        clause("7", "General"),
        clause("7.7", "Transport"),
        clause("8", "Message definition"),
        clause("8.3", "Common"),
        "[V2G20-2100] The EVCC shall perform a TLS 1.3 handshake as defined in IETF RFC 8446.",
        "[V2G20-2101] The certificate policy OID shall be 1.3.6.1.4.1.311.21.8 for this profile.",
        "[V2G20-2102] The maximum power shall not exceed 3.7 kW during the pause.",
        "[V2G20-2103] The scheme shall follow NIST SP 800-56Ar3, Clause 6.2.2.2.",
        "[V2G20-2104] Refer to 5.2.1.2 of NIST Special Publication 800-38D for further details.",
        "[V2G20-2105] The value shall be as given in ISO/IEC 11889-1:2015, Clause 16.",
        "[V2G20-2106] The timeout shall be 1.5 s and the tolerance 0.5 s.",
        "[V2G20-2107] The document version 2.1 applies.",
        table_html([["Parameter", "Value"], ["V2G_SECC_SequenceTimeout", "60.0"],
                    ["V2G_EVCC_Ongoing", "1.5"]],
                   caption_attr="Table 300 — Timer values"),
    )


def clause_reference_absent_target() -> str:
    """A cued reference to a clause this document does not contain."""
    return spec(
        clause("8", "Message definition"),
        clause("8.6", "Sequencing"),
        "[V2G20-2200] The session shall be terminated (see 8.8.2 on general FAILED behavior).",
    )


def clause_reference_malformed() -> str:
    """OCR-damaged reference shapes."""
    return spec(
        clause("8", "Message definition"),
        clause("8.6", "Sequencing"),
        clause("8.6.6", "Timeouts"),
        "[V2G20-2300] The timer shall be handled as defined in 8.6.6.",
        "[V2G20-2301] The element shall be encoded as defined in 8..6.6 of this document.",
        "[V2G20-2302] The element shall be encoded as defined in 8.6.6.7.9.11.13.15 of this document.",
    )


# ---------------------------------------------------------------------------
# D. Definitions and abbreviations
# ---------------------------------------------------------------------------

def definitions_and_abbreviations() -> str:
    """Clause 3 term entries plus a clause-4 abbreviation list in both of the source's
    shapes (plain lines AND a lookup table), including every audited edge case."""
    return spec(
        clause("3", "Terms and definitions"),
        clause("3.3", ""),
        "automatic connection device pantograph",
        "ACDP",
        "components supporting the automatic connection and disconnection process",
        clause("3.21", ""),
        "electric vehicle communication controller",
        "EVCC",
        "controller in the EV that communicates with the SECC",
        clause("3.33", ""),
        "meter",
        clause("3.34", ""),
        "analogic device able to measure the amount of energy used and to monitor it",
        "multiplexed communication",
        "MC",
        "exchange of multiple messages with different payload types over the V2GTP",
        clause("3.47", ""),
        "supply equipment communication controller",
        "SECC",
        "controller in the EVSE that communicates with the EVCC",
        clause("3.50", ""),
        "service session",
        "period during which a service is provided",
        clause("4", "Abbreviated terms"),
        "The abbreviations given in ISO 15118-1 and the following apply.",
        "ACDP automatic connection device pantograph",
        "EVCC electric vehicle communication controller",
        "AP ___ access point",
        "BPT bidirectional power transfer",
        table_html([["SECC", "supply equipment communication controller"],
                    ["V2G", "vehicle to grid"],
                    ["NOTE", "V2G as is used in this document only means the "
                             "communication between EVCC and SECC."]]),
    )


def duplicate_scoped_terms() -> str:
    """The same canonical term defined by two clause-3 entries, with the abbreviation
    declared ONLY in clause 4. Its expansion therefore matches two definitions and
    the link must be refused, not guessed. (Modelled on the corpus case ``EVSE`` ->
    3.24 / 3.25. Note the contrast with an alias declared INSIDE a clause-3 entry:
    that is unambiguous by construction, because the entry itself owns it.)"""
    return spec(
        clause("3", "Terms and definitions"),
        clause("3.10", ""),
        "control mode",
        "mode governing how the schedule is negotiated",
        clause("3.11", ""),
        "control mode",
        "manner in which control is exercised",
        clause("4", "Abbreviated terms"),
        "CM control mode",
    )


# ---------------------------------------------------------------------------
# E. Requirement definition / reference roles
# ---------------------------------------------------------------------------

def reference_before_definition() -> str:
    """A requirement cited before it is defined."""
    return spec(
        clause("8.1", "First"),
        "[V2G20-900] The SECC shall continue with [V2G20-901].",
        clause("8.2", "Second"),
        "[V2G20-901] The EVCC shall close the connection.",
    )


def many_references_one_definition() -> str:
    return spec(
        clause("8.1", "First"),
        "[V2G20-910] The SECC shall apply [V2G20-911].",
        "[V2G20-912] The EVCC shall apply [V2G20-911] as well.",
        clause("8.2", "Second"),
        "[V2G20-911] The parties shall use TLS 1.3.",
        "The behaviour of [V2G20-911] is unchanged from ISO 15118-2.",
    )


def table_row_definition_with_reference() -> str:
    """A requirement DEFINED in a table row that also cites another requirement."""
    return spec(
        clause("8.6.3.1", "Common requirements"),
        caption(400, "ResponseCode rules"),
        table_html([["Requirement", "Rule"],
                    ["[V2G20-920]", "The SECC shall send FAILED, see [V2G20-921]."],
                    ["[V2G20-921]", "The EVCC shall abort."]]),
    )


def conflicting_duplicate_definitions() -> str:
    """Two materially different bodies for one id: no silent authoritative body."""
    return spec(
        clause("8.1", "First"),
        "[V2G20-930] The SECC shall send the ResponseCode OK.",
        clause("8.2", "Second"),
        "[V2G20-930] The EVCC shall reject the request with FAILED.",
    )


def reference_only_requirement() -> str:
    return spec(
        clause("8.1", "First"),
        "[V2G20-940] The SECC shall continue with [V2G20-9999].",
    )
