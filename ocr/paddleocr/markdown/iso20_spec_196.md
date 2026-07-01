
<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>ResponseCode</td><td style='text-align: center; word-wrap: break-word;'>simpleType: responseCodeType enumeration refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>ResponseCode indicating the acknowledgment status of any of the V2G messages received by the SECC.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEPresentVoltage</td><td style='text-align: center; word-wrap: break-word;'>complexType RationalNumberType refer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Present voltage as measured by the EVSE</td></tr></table>

###### 8.3.4.5.5 DC_ChargeLoopReq/Res

####### 8.3.4.5.5.1 DC_ChargeLoopReq/Res handling

For DC charging control cyclic exchange of the requested current from EV side is necessary. Also, the target voltage and the difference in current and voltages is transferred.

####### 8.3.4.5.5.2 DC_ChargeLoopReq

By sending the DC_ChargeLoopReq the EV requests a certain current from the EVSE. Also, the target voltage, current and voltage difference are transferred.

[V2G20-1283]

The EVCC and the SECC shall implement the message elements as defined in Table 64 and Figure 68.



[IMAGE_DESCRIPTION]
Clause context: 8.3.4.5.5.2 DC_ChargeLoopReq
Caption: Figure 68 — Schema diagram - DC_ChargeLoopReq | Table 64 — Semantics and type definition for DC_ChargeLoopReq
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_258_839_980_1359.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of the DC_ChargeLoopReqType message in ISO 15118-20, detailing its components and extensions.

Detailed description:
This schema diagram represents the structure of the DC_ChargeLoopReqType message within the ISO 15118-20 standard. It shows the hierarchical composition of the message including a header, display parameters, meter info request, and various control modes. The message is extended from v2gci_ct:ChargeLoopReqType and includes elements like EVPresentVoltage and different CLReqControlModes (Dynamic, BPT_Dynamic, Scheduled, BPT_Scheduled). This structure facilitates the EVCC's request for specific charging parameters to the SECC during a DC charging session.

Entities:
- DC_ChargeLoopReqType
- v2gci_ct:ChargeLoopReqType
- Header
- DisplayParameters
- MeterInfoRequested
- EVPresentVoltage
- CLReqControlMode
- Dynamic_DC_CLReqControlMode
- BPT_Dynamic_DC_CLReqControlMode
- Scheduled_DC_CLReqControlMode
- BPT_Scheduled_DC_CLReqControlMode

Relations:
- DC_ChargeLoopReqType extends v2gci_ct:ChargeLoopReqType
- Header, DisplayParameters, MeterInfoRequested are components of DC_ChargeLoopReqType
- EVPresentVoltage is a child element under DC_ChargeLoopReqType
- CLReqControlMode has multiple types including Dynamic, BPT_Dynamic, Scheduled, and BPT_Scheduled

Protocol elements:
- DC_ChargeLoopReqType
- v2gci_ct:ChargeLoopReqType
- Header
- DisplayParameters
- MeterInfoRequested
- EVPresentVoltage
- CLReqControlMode
- Message structure
- Extension inheritance

Security observations:
- The schema does not directly indicate security mechanisms but implies the need for secure transmission of charging parameters between EVCC and SECC.
- The integrity and confidentiality of the message elements should be ensured through higher-level protocol security measures like TLS.

Attack surface hints:
- Potential tampering with message elements could lead to incorrect charging parameters being set.
- Injection attacks targeting the control modes could disrupt the charging process.

Protocol relevance:
- This figure is crucial for understanding how the EVCC specifies its charging requirements to the SECC in a DC charging session.
- It provides insight into the message structure necessary for implementing the DC_ChargeLoopReq functionality as per ISO 15118-20.

Visible text:
- DC_ChargeLoopReqType
- v2gci_ct:ChargeLoopReqType (extension)
- Header
- DisplayParameters
- MeterInfoRequested
- EVPresentVoltage
- v2gci_ct:CLReqControlMode
- Dynamic_DC_CLReqControlMode
- BPT_Dynamic_DC_CLReqControlMode
- Scheduled_DC_CLReqControlMode
- BPT_Scheduled_DC_CLReqControlMode
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 68 — Schema diagram - DC_ChargeLoopReq</div>


The elements of this message are used according to Table 64.

<div style="text-align: center;">Table 64 — Semantics and type definition for DC_ChargeLoopReq</div>
