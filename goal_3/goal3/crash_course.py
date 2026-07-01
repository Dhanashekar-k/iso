"""Comprehensive ISO 15118-20 crash course for the Planner (orientation only).

This is a ONE-HOUR-LEVEL architectural orientation, not a clause-by-clause rewrite
of the standard and NOT a one-line summary. Its job is to let the Planner choose
GOOD retrieval directions before any evidence is fetched.

HARD FRAMING (do not weaken):
  * Everything here is ORIENTATION, not verified spec fact.
  * Do NOT treat any statement here as ground truth.
  * Do NOT invent requirement IDs (e.g. "V2G20-1234"), exact message/field/timer
    names, numeric values, or response codes as if confirmed. You MAY name
    concepts and likely message names as SEARCH TARGETS, clearly framed as things
    to retrieve and verify — never as established facts.
  * All facts used in a candidate must come from the Graph RAG retriever.
"""

CRASH_COURSE = """\
================================================================================
ISO 15118-20 — ARCHITECTURAL CRASH COURSE (orientation only; verify by retrieval)
================================================================================

1. WHAT ISO 15118-20 IS
-------------------------------------------------------------------------------
ISO 15118-20 is the second-generation "Road vehicles — Vehicle-to-Grid (V2G)
Communication Interface" application-layer standard. It specifies the DIGITAL
COMMUNICATION between an electric vehicle and a charging station so they can set
up a session, authenticate/authorize, agree on a service, and run a charging (or
discharging) loop. It is a successor to ISO 15118-2 and is broader: it adds
bidirectional power transfer (V2G/V2X), wireless and automatic-connection
charging, a richer service/pricing model, and an updated TLS/PKI security model.

It is an APPLICATION-LAYER protocol. It sits on top of an IP stack and (for the
high-level protocol) on top of TLS. The lower layers (SLAC/PLC association on the
control pilot, IPv6/SDP discovery, the V2GTP transport header, and EXI encoding
of XML messages) matter for context but the security-relevant logic this project
cares about is the request/response message exchange between the two controllers.

2. THE TWO CONTROLLERS AND THEIR ROLES
-------------------------------------------------------------------------------
  * EVCC (EV Communication Controller): the vehicle-side endpoint. It initiates
    the high-level communication, requests services, presents identity/contract
    credentials, and drives charge-parameter exchange. It is the TLS CLIENT.
  * SECC (Supply Equipment Communication Controller): the charging-station-side
    endpoint (the EVSE/charger). It answers the EVCC's requests, applies policy,
    and is the TLS SERVER. In Plug-and-Charge it validates the vehicle's contract
    credential and authorizes (or refuses) the session.

The interaction is strictly request/response: the EVCC sends a "...Req" message,
the SECC answers with the matching "...Res" message that carries a response code.

3. PUBLIC vs PRIVATE SECC (important for this project's actor model)
-------------------------------------------------------------------------------
The project's formal abstraction distinguishes a PUBLIC SECC from a PRIVATE SECC.
This is a deployment/trust distinction, not necessarily a separate ISO message
set:
  * A PUBLIC SECC is an openly accessible charger (public charging network);
    trust in the EV is established through credentials and PKI, not location.
  * A PRIVATE SECC is a home/fleet/depot charger where additional out-of-band
    trust (ownership, a known network) may exist.
Security-relevant questions to investigate (do NOT assume answers): does the
protocol let an EVCC tell the two apart? Is anything (a certificate, an
authorization mode, a service) bound to "this is a private/home charger"? Could an
EVCC or an attacker confuse a session intended for one with the other? Whether
ISO 15118-20 actually encodes this distinction is itself a retrieval question.

4. SESSIONS: COMMUNICATION SESSION vs SERVICE SESSION
-------------------------------------------------------------------------------
  * A COMMUNICATION SESSION is the end-to-end logical session between one EVCC and
    one SECC, identified by a session identifier that messages are expected to
    carry and that ties the message exchange together (search the exact field name
    and the rules about when it is assigned, echoed, and checked).
  * A SERVICE SESSION refers to the actual energy service being delivered (e.g. a
    charging service) under the communication session.
Key investigation targets: how the session identifier is established and bound,
whether it is bound to the TLS channel, what happens on resumption/pause/resume,
and whether two concurrent EVCCs could be confused (session-confusion class).

5. HIGH-LEVEL CONNECTION SETUP (the ordered phases)
-------------------------------------------------------------------------------
A typical session, at the application layer, proceeds through these phases. Exact
message names, ordering rules, and the requirements that guard each transition
must be RETRIEVED — treat the names below as search targets:

  (a) SECC DISCOVERY: the EVCC finds the SECC's IP endpoint (SDP — SECC Discovery
      Protocol — over UDP/IPv6). Produces an address + a hint about whether TLS is
      required.
  (b) TRANSPORT SECURITY: a TLS session is established. ISO 15118-20 tightens TLS
      relative to -2 (e.g. TLS version and cipher expectations). The SECC presents
      a server certificate; for some flows the EVCC presents a client certificate.
  (c) SUPPORTED APP PROTOCOL NEGOTIATION (supportedAppProtocol / SAP): the two
      sides agree which application protocol and version (e.g. which ISO 15118
      generation/namespace) to speak. This is a classic place to investigate
      DOWNGRADE.
  (d) SESSION SETUP: a communication session is created; the session identifier is
      assigned/echoed. (SessionSetupReq/Res.)
  (e) AUTHORIZATION SETUP + AUTHORIZATION: the SECC tells the EVCC which
      authorization options it offers (e.g. EIM and/or PnC); the EVCC then runs the
      chosen one. (AuthorizationSetupReq/Res, AuthorizationReq/Res.)
  (f) SERVICE DISCOVERY + SERVICE DETAIL + SERVICE SELECTION: the EVCC discovers
      offered services and their parameter sets, gets details, and selects one
      (this is where the CHARGING MODE is effectively chosen).
  (g) MODE-SPECIFIC PARAMETER DISCOVERY + CHARGING LOOP: charge/discharge
      parameters are exchanged and the per-mode loop runs.
  (h) SESSION STOP: an orderly teardown (SessionStopReq/Res). Note: the spec also
      defines the ability to stop/terminate from many states (error or normal).

6. TLS AND CERTIFICATE / PKI ASSUMPTIONS
-------------------------------------------------------------------------------
ISO 15118-20 relies on TLS for confidentiality/integrity of the channel and on an
X.509 PKI for identity:
  * Server side: SECC server certificate, validated by the EVCC.
  * Plug-and-Charge: a CONTRACT CERTIFICATE chain identifies the e-mobility
    contract (EMAID); the EVCC proves possession of the contract private key via a
    digital signature on selected data. There are also provisioning/OEM and
    sub-CA certificates and a V2G root of trust.
  * Certificate INSTALLATION/UPDATE flows let the vehicle obtain or renew contract
    certificates.
Investigation targets: which messages/fields are signed; what exactly the
signature covers (and therefore what it does NOT cover); chain validation rules;
revocation/validity handling; whether the TLS channel identity is bound to the
application-layer session and to the authorization. "What is NOT signed/bound" is
often where candidate weaknesses live — but must be grounded in retrieved text.

7. AUTHORIZATION BEHAVIOR
-------------------------------------------------------------------------------
Two broad authorization families to investigate:
  * EIM (External Identification Means): identification happens outside the V2G
    message set (RFID, app, autocharge-like), and the protocol records the result.
  * PnC (Plug and Charge): certificate-based, in-band, using the contract
    certificate + signature.
The SECC advertises which options it supports (authorization setup) and the EVCC
picks one. Investigation targets: is the SELECTED authorization mode bound to the
rest of the session? Is fallback/downgrade between modes possible? What response
code/behavior occurs for an unsupported or failed authorization? Can an attacker
influence which mode is used (authentication-downgrade class)?

8. SERVICE DISCOVERY AND SERVICE SELECTION
-------------------------------------------------------------------------------
The EVCC discovers the services the SECC offers (energy transfer services plus
value-added services), retrieves parameter sets / details, and selects a service
with a chosen parameter set. The selected service determines the charging mode and
its parameters. Investigation targets: integrity of the offered list, whether
selection is bound/authenticated, whether parameters can be manipulated, and
whether pricing/tariff data is trustworthy.

9. THE FOUR CHARGING MODES (KEEP STRICTLY ISOLATED)
-------------------------------------------------------------------------------
Each mode has its OWN messages, parameter types, sequences, and requirements,
PLUS a shared COMMON part. Evidence and reasoning for one mode MUST NOT be applied
to another unless the concept is genuinely COMMON to all modes.

  * AC  — AC conductive charging, including AC bidirectional power transfer (BPT).
          AC-specific charge-parameter discovery and an AC charging loop. Control
          signalling interacts with the SAE/IEC control-pilot world.
  * DC  — DC conductive charging, including DC-BPT. Adds safety-critical steps:
          cable check and pre-charge before energy flow, then a DC charging loop
          with target voltage/current and limits, and welding detection at the end.
  * WPT — Wireless Power Transfer (inductive). Adds device pairing, fine
          positioning/alignment, and wireless-specific control around the energy
          transfer. (This is where added discovery/pairing messages live.)
  * ACDP— Automatic Connection Device / Pantograph (e.g. overhead pantograph for
          buses/commercial). Adds automatic physical connection/positioning,
          connect, and disconnect steps.

10. COMMON STATES vs MODE-SPECIFIC STATES
-------------------------------------------------------------------------------
COMMON (shared) handling typically covers: discovery, TLS, SAP negotiation,
session setup, authorization setup/authorization, service discovery/detail/
selection, generic power-delivery control, metering, and session stop — plus
the ability to stop/terminate from many states. MODE-SPECIFIC handling covers the
per-mode charge-parameter discovery and the per-mode charging/energy loop and
safety steps. When planning, decide explicitly whether the mechanism you target
is COMMON (applies across modes) or MODE-SPECIFIC (must be scoped to one mode).

11. REQUEST/RESPONSE MESSAGE SEQUENCING
-------------------------------------------------------------------------------
The protocol is a state machine of Req/Res pairs with REQUIRED ORDERING. Many
weaknesses are about message ordering: can a message be accepted out of order, can
a phase be skipped, can a state be re-entered, can an old message be replayed into
a new state. The authoritative ordering for each mode is captured in the project's
per-mode sequence diagrams (AC/DC/WPT/ACDP). Investigation targets: which
transitions are guarded by which requirement; which messages are mandatory vs
optional; what a receiver must do with an unexpected message.

12. ERROR HANDLING AND RESPONSE CODES
-------------------------------------------------------------------------------
Each "...Res" carries a response code signalling OK / WARNING / FAILED outcomes,
and failures drive error handling (often session termination). Investigation
targets: what response code is returned for malformed/unexpected/unauthorized
messages, whether a FAILED response leaks information, whether error paths can be
abused to force a downgrade or a denial of service, and whether the spec mandates
termination vs allows continuation.

13. TIMING AND TIMEOUTS
-------------------------------------------------------------------------------
The spec defines SEQUENCE timeouts (max time to receive the next expected message)
and PERFORMANCE timeouts (max time to process), plus ongoing timing for the
charging loop. Investigation targets: timeout-driven state changes, whether an
attacker who delays/blocks messages can force a timeout into an exploitable state,
and whether timing assumptions are security-relevant (e.g. a window for replay).

14. SECURITY-RELEVANT ASSUMPTIONS (things to confirm, not assume)
-------------------------------------------------------------------------------
  * TLS protects the channel — but is the application session BOUND to that TLS
    channel, and to the authenticated identity?
  * Certificates establish identity — but what exactly does each signature cover,
    and what is left unauthenticated?
  * The session identifier ties messages together — but is it unpredictable, and
    checked on every message?
  * Ordering is enforced — but by what, and what happens on violation?
  * The two EVCCs / the public vs private SECC are distinguishable — IS THIS TRUE?
Each of these is a HYPOTHESIS to ground via retrieval, never a settled fact.

15. WHAT KINDS OF CLAIMS REQUIRE RETRIEVED EVIDENCE BEFORE BEING MADE
-------------------------------------------------------------------------------
Require spec evidence (a retrieved clause/requirement/table/figure) before
asserting ANY of: a message exists or its name; a field exists, its type, or its
domain; an ordering/legality rule; that a value is signed or bound; that a guard
or precondition holds; that a response code or timeout behaves a certain way; that
a mechanism is COMMON vs mode-specific. Cross-protocol intuition (including from a
CVE) may motivate a search, but NEVER substitutes for ISO 15118-20 evidence.

16. CANDIDATE ATTACK CLASSES WORTH INVESTIGATING (as search seeds, not findings)
-------------------------------------------------------------------------------
  * Downgrade during SAP negotiation or authorization-mode selection.
  * Replay of authorization/signature data across sessions or states.
  * Session confusion between two concurrent EVCCs, or public/private SECC
    confusion.
  * Message-ordering bypass / phase-skipping / state re-entry.
  * Certificate-validation or chain-handling weaknesses; signature-scope gaps
    (data that is acted on but not covered by a signature).
  * Unauthenticated/forgeable service or parameter data influencing the charge.
  * Error/timeout abuse to force an exploitable state or denial of service.
Each is a DIRECTION to investigate per mode — not a claim that ISO 15118-20 is
vulnerable.
"""
