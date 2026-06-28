#!/usr/bin/env python3
"""Build a grounded Phase-3 retrieval gold set for ISO 15118-20.

We curate hard, attack-relevant questions. For each we KNOW the target message
families (verified against the corpus message nodes). Requirement IDs are NOT
invented: we pull candidate governing requirements straight from
retrieval_units.jsonl by mode-filtered keyword match, so every ID is real.

Output:
  goldset_iso15118_phase3.json   - machine-readable gold set for the harness
Candidate requirements are marked "auto" so a human can confirm/trim them.
"""
import json, re
from pathlib import Path
from collections import defaultdict

CORPUS = Path("phase3_corpus/retrieval_units.jsonl")

# ---- curated questions -------------------------------------------------------
# msgs: message families that MUST plausibly be retrieved (verified real nodes)
# kw  : keywords used to mine candidate requirement IDs from the corpus
# Each question is "good": multi-hop / attack-surface / cross-cutting.
Q = [
 # ---------------- COMMON: session + auth + security spine ----------------
 ("Q01","COMMON","authorization",
  "If an attacker manipulates AuthorizationSetupRes to advertise that no authorization "
  "is required, can the EVCC be tricked into skipping authorization before charging?",
  ["AuthorizationSetupReq","AuthorizationSetupRes","AuthorizationReq","AuthorizationRes"],
  ["authorization","authorizationsetup","eim","pnc","authorizationmode","selectedauthorization"]),
 ("Q02","COMMON","certificate",
  "What enforces that contract certificate installation can only occur after a successful "
  "AuthorizationSetup, and could message reordering bypass that ordering?",
  ["CertificateInstallationReq","CertificateInstallationRes","AuthorizationSetupRes"],
  ["certificate installation","contract certificate","certificateinstallation","oem provisioning"]),
 ("Q03","COMMON","certificate",
  "How is a contract certificate updated, and what prevents an attacker from forcing "
  "installation of an attacker-controlled certificate chain?",
  ["CertificateInstallationReq","CertificateInstallationRes"],
  ["certificate update","contract certificate","sub-ca","root certificate","certificate chain","leaf certificate"]),
 ("Q04","COMMON","setup",
  "If a SessionSetupRes carries a spoofed EVSEID, what in the protocol lets the EVCC "
  "detect the substitution, and what state is bound to that EVSEID?",
  ["SessionSetupReq","SessionSetupRes"],
  ["sessionsetup","evseid","session id","sessionid","new session"]),
 ("Q05","COMMON","service_selection",
  "Can an attacker downgrade the offered services by tampering with ServiceDiscoveryRes, "
  "and what does the EVCC commit to in ServiceSelectionReq?",
  ["ServiceDiscoveryReq","ServiceDiscoveryRes","ServiceDetailReq","ServiceDetailRes",
   "ServiceSelectionReq","ServiceSelectionRes"],
  ["service discovery","offered service","service selection","selected service","service detail","serviceid"]),
 ("Q06","COMMON","setup",
  "During SupportedAppProtocol negotiation, can a man-in-the-middle force a protocol "
  "version or schema downgrade, and what response code signals failure?",
  ["SupportedAppProtocolReq","SupportedAppProtocolRes"],
  ["supportedappprotocol","protocol namespace","schema id","app protocol","priority","version"]),
 ("Q07","COMMON","schedule_exchange",
  "How does ScheduleExchange bind the charging schedule, and could a forged ScheduleExchangeRes "
  "inject a malicious tariff or price schedule the EVCC would honor?",
  ["ScheduleExchangeReq","ScheduleExchangeRes"],
  ["schedule exchange","scheduleexchange","dynamic mode","scheduled mode","price schedule","tariff","absolute price"]),
 ("Q08","COMMON","timing",
  "Which timers bound how long the SECC waits for the next EVCC message, and could a slow "
  "client stall the sequence to keep a session resources allocated?",
  ["SessionStopReq","SessionStopRes"],
  ["sequence timeout","message timeout","ongoing timer","v2g_secc","performance time","timeout"]),
 ("Q09","COMMON","timing",
  "What is the communication setup timer, and what must happen before it expires or the "
  "session is terminated?",
  ["SessionSetupReq","SessionSetupRes"],
  ["communication setup timer","setup timer","communicationsetup","tcp","tls","first message"]),
 ("Q10","COMMON","error_handling",
  "When the SECC returns a FAILED response code mid-sequence, what is the EVCC required to do, "
  "and can an attacker abuse responseCode handling to keep a session alive?",
  ["SessionStopReq","SessionStopRes"],
  ["responsecode","failed","negative response","terminate","stop","sequence error"]),
 ("Q11","COMMON","session_stop",
  "What distinguishes a pause from a terminate in SessionStop, and could an attacker force a "
  "pause to later resume a session with stale authorization?",
  ["SessionStopReq","SessionStopRes"],
  ["sessionstop","pause","terminate","resume","charging session","session id"]),
 ("Q12","COMMON","certificate",
  "What TLS requirements protect the V2G communication session, and where could an attacker "
  "exploit a weak cipher or missing mutual authentication?",
  ["SupportedAppProtocolReq","SessionSetupReq"],
  ["tls","cipher","mutual authentication","handshake","v2gtp","transport layer","session key"]),
 ("Q13","COMMON","authorization",
  "In PnC (Plug and Charge) versus EIM, how does the authorization decision differ, and which "
  "path has a larger attack surface for identity spoofing?",
  ["AuthorizationSetupReq","AuthorizationSetupRes","AuthorizationReq","AuthorizationRes"],
  ["plug and charge","pnc","eim","external identification","emaid","contract certificate","identity"]),
 # ---------------- AC ----------------
 ("Q14","AC","power_transfer",
  "In AC_ChargeParameterDiscovery, what parameters does the EVCC commit to, and could a forged "
  "AC_ChargeParameterDiscoveryRes coerce unsafe charging limits?",
  ["AC_ChargeParameterDiscoveryReq","AC_ChargeParameterDiscoveryRes"],
  ["ac_chargeparameter","charge parameter","evse nominal","maximum current","ac charging","rms"]),
 ("Q15","AC","charge_loop",
  "During the AC charge loop, which values are refreshed each iteration, and can a manipulated "
  "AC_ChargeLoopRes drive the EV to draw current beyond a safe envelope?",
  ["AC_ChargeLoopReq","AC_ChargeLoopRes"],
  ["ac_chargeloop","charge loop","present active power","target","setpoint","evse status"]),
 ("Q16","AC","charge_loop",
  "How does dynamic control mode differ from scheduled mode in the AC charge loop, and does "
  "dynamic mode let the SECC push setpoints that an attacker could spoof?",
  ["AC_ChargeLoopReq","AC_ChargeLoopRes","PowerDeliveryReq","PowerDeliveryRes"],
  ["dynamic control","dynamic mode","scheduled mode","setpoint","control mode","power delivery"]),
 # ---------------- DC ----------------
 ("Q17","DC","power_transfer",
  "Before DC energy transfer, what does CableCheck verify, and could skipping or spoofing "
  "DC_CableCheckRes allow energizing an unsafe cable?",
  ["DC_CableCheckReq","DC_CableCheckRes"],
  ["cablecheck","cable check","isolation","insulation resistance","dc charging"]),
 ("Q18","DC","power_transfer",
  "What does the PreCharge phase guarantee about voltage matching before contactors close, and "
  "what is the attack risk if PreCharge values are manipulated?",
  ["DC_PreChargeReq","DC_PreChargeRes"],
  ["precharge","pre-charge","present voltage","target voltage","contactor","voltage difference"]),
 ("Q19","DC","charge_loop",
  "In the DC charge loop, how are present voltage/current and limits exchanged, and could a "
  "tampered DC_ChargeLoopRes cause an overvoltage condition?",
  ["DC_ChargeLoopReq","DC_ChargeLoopRes"],
  ["dc_chargeloop","charge loop","present voltage","present current","evse maximum","current demand"]),
 ("Q20","DC","power_transfer",
  "What is WeldingDetection for, and could suppressing DC_WeldingDetectionRes hide a welded "
  "contactor and leave the cable live?",
  ["DC_WeldingDetectionReq","DC_WeldingDetectionRes"],
  ["welding detection","weldingdetection","welded contactor","present voltage","de-energize"]),
 ("Q21","DC","power_transfer",
  "What does DC_ChargeParameterDiscovery establish about EVSE current/voltage capability, and "
  "how could a forged response misrepresent limits?",
  ["DC_ChargeParameterDiscoveryReq","DC_ChargeParameterDiscoveryRes"],
  ["dc_chargeparameter","charge parameter","maximum voltage","maximum current","maximum power","evse"]),
 # ---------------- WPT ----------------
 ("Q22","WPT","setup",
  "How does WPT Pairing associate the vehicle with the correct ground assembly, and could an "
  "attacker pair a victim EV to a rogue primary device?",
  ["WPT_PairingReq","WPT_PairingRes"],
  ["wpt_pairing","pairing","ground assembly","primary device","vehicle assembly","localization"]),
 ("Q23","WPT","setup",
  "What do FinePositioning and AlignmentCheck verify before wireless power transfer, and what is "
  "the safety risk if alignment data is spoofed?",
  ["WPT_FinePositioningReq","WPT_FinePositioningRes","WPT_AlignmentCheckReq","WPT_AlignmentCheckRes"],
  ["fine positioning","finepositioning","alignment","alignmentcheck","positioning","magnetic"]),
 ("Q24","WPT","charge_loop",
  "During the WPT charge loop, what is exchanged to regulate wireless power, and could a "
  "manipulated WPT_ChargeLoopRes push unsafe power levels?",
  ["WPT_ChargeLoopReq","WPT_ChargeLoopRes","WPT_ChargeParameterDiscoveryReq"],
  ["wpt_chargeloop","wireless power","charge loop","power demand","frequency","output power"]),
 # ---------------- ACDP ----------------
 ("Q25","ACDP","setup",
  "How does ACDP VehiclePositioning and Connect establish the automated connection device, and "
  "what could an attacker do by spoofing positioning or connect responses?",
  ["ACDP_VehiclePositioningReq","ACDP_VehiclePositioningRes","ACDP_ConnectReq","ACDP_ConnectRes"],
  ["vehicle positioning","vehiclepositioning","acdp","connect","pantograph","automated connection"]),
 ("Q26","ACDP","timing",
  "What does ACDP SystemStatus monitor during charging, and could suppressing status updates "
  "delay detection of an unsafe condition?",
  ["ACDP_SystemStatusReq"],
  ["system status","systemstatus","acdp","monitoring","status timer","emergency"]),
]

def load():
    reqs=[]
    with CORPUS.open() as f:
        for line in f:
            u=json.loads(line)
            if u["node_type"]=="requirement":
                reqs.append(u)
    return reqs

def mine(reqs, mode, kws, k=6):
    """Return up to k real requirement IDs in this mode whose text best matches kws."""
    scored=[]
    for u in reqs:
        if mode not in (u.get("modes") or []):  # mode-filtered (COMMON queries still match COMMON reqs)
            continue
        t=(u.get("text") or "").lower()
        score=sum(t.count(kw) for kw in kws)
        if score>0:
            scored.append((score, u["node_id"]))
    scored.sort(reverse=True)
    return [nid for _,nid in scored[:k]]

def main():
    reqs=load()
    gold=[]
    for qid,mode,region,question,msgs,kws in Q:
        cand=mine(reqs, mode, kws)
        gold.append({
            "id": qid, "mode": mode, "protocol_region": region,
            "question": question,
            "must_include_messages": [f"message:{m}" for m in msgs],
            "candidate_requirements_auto": cand,   # real IDs, mined; human should confirm
            "expected_node_types": ["requirement","message"],
            "expect_context_chunk": True,
        })
    out={"spec":"ISO 15118-20","n":len(gold),
         "note":"message families verified against corpus message nodes; "
                "candidate_requirements_auto are real IDs mined by mode+keyword and "
                "should be human-confirmed before use as strict labels.",
         "questions":gold}
    Path("goldset_iso15118_phase3.json").write_text(json.dumps(out,indent=2,ensure_ascii=False))
    # console preview
    for g in gold:
        print(f"{g['id']} [{g['mode']:6}/{g['protocol_region']:16}] "
              f"msgs={len(g['must_include_messages'])} reqs={g['candidate_requirements_auto']}")
    print(f"\nWROTE goldset_iso15118_phase3.json  ({len(gold)} questions)")

if __name__=="__main__":
    main()
