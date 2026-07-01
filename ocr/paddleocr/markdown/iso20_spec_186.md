[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 60 — Schema diagram - AC_ChargeLoopReq | Table 56 — Semantics and type definition for AC_ChargeLoopReq
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_266_169_970_643.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of AC_ChargeLoopReqType showing its structure and extensions relevant to ISO 15118-20.

Detailed description:
This schema diagram illustrates the structure of the AC_ChargeLoopReqType message within the ISO 15118-20 standard. It shows the main components including Header, DisplayParameters, MeterInfoRequested, and various control modes like Dynamic_AC_CLReqControlMode, BPT_Dynamic_AC_CLReqControlMode, Scheduled_AC_CLReqControlMode, and BPT_Scheduled_AC_CLReqControlMode. The diagram highlights how these elements extend v2gci_ct:ChargeLoopReqType, providing a clear view of the message's hierarchical composition and its role in EV charging communication protocols.

Entities:
- AC_ChargeLoopReqType
- v2gci_ct:ChargeLoopReqType
- Header
- DisplayParameters
- MeterInfoRequested
- CLReqControlMode
- Dynamic_AC_CLReqControlMode
- BPT_Dynamic_AC_CLReqControlMode
- Scheduled_AC_CLReqControlMode
- BPT_Scheduled_AC_CLReqControlMode

Relations:
- AC_ChargeLoopReqType extends v2gci_ct:ChargeLoopReqType
- v2gci_ct:ChargeLoopReqType contains Header, DisplayParameters, MeterInfoRequested
- v2gci_ct:ChargeLoopReqType includes CLReqControlMode which further branches into different control modes

Protocol elements:
- AC_ChargeLoopReqType
- v2gci_ct:ChargeLoopReqType
- Header
- DisplayParameters
- MeterInfoRequested
- CLReqControlMode
- Dynamic_AC_CLReqControlMode
- BPT_Dynamic_AC_CLReqControlMode
- Scheduled_AC_CLReqControlMode
- BPT_Scheduled_AC_CLReqControlMode

Security observations:
- The schema does not directly indicate security mechanisms but implies the need for secure transmission of control parameters and meter information.
- The inclusion of MeterInfoRequested suggests potential data integrity and confidentiality requirements.

Attack surface hints:
- Potential vulnerabilities in the control modes if not properly authenticated and encrypted.
- External interfaces for Header and DisplayParameters may introduce risks if not secured.

Protocol relevance:
- This figure is crucial for understanding the structure of AC_ChargeLoopReqType messages in ISO 15118-20.
- It provides insight into the hierarchical relationship between different control modes and their role in EV charging sessions.

Visible text:
- AC_ChargeLoopReqType
- v2gci_ct:ChargeLoopReqType (extension)
- Header
- DisplayParameters
- MeterInfoRequested
- v2gci_ct:CLReqControlMode
- Dynamic_AC_CLReqControlMode
- BPT_Dynamic_AC_CLReqControl...
- Scheduled_AC_CLReqControlMo...
- BPT_Scheduled_AC_CLReqContr...
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 60 — Schema diagram - AC_ChargeLoopReq</div>


The elements of this message are used according to Table 56.

<div style="text-align: center;">Table 56 — Semantics and type definition for AC_ChargeLoopReq</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTyperefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>DisplayParameters</td><td style='text-align: center; word-wrap: break-word;'>complexType:DisplayParametersTyperefer to 8.3.5.3.28</td><td style='text-align: center; word-wrap: break-word;'>Optional:Parameters that may be displayed on the EVSE or any other user interface which is connected directly or indirectly to the EVSE. They shall under no circumstances influence the V2G communication session.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>MeterInfoRequested</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:boolean</td><td style='text-align: center; word-wrap: break-word;'>When this parameter is set to true, the next AC_ChargeLoopRes shall include the MeterInfo.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Dynamic_AC_CLReqControlMode</td><td style='text-align: center; word-wrap: break-word;'>complexType:Dynamic_AC_CLReqControlModeTyperefer to 8.3.5.4.3</td><td style='text-align: center; word-wrap: break-word;'>This element is used by the EVCC for offering and setting parameters for dynamic control mode energy transfer.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>BPT_Dynamic_AC_CLReqControlMode</td><td style='text-align: center; word-wrap: break-word;'>complexType:BPT_Dynamic_AC_CLReqControlModeTyperefer to 8.3.5.4.7.3</td><td style='text-align: center; word-wrap: break-word;'>This element is used by the EVCC for offering and setting parameters for dynamic control mode BPT.</td></tr></table>