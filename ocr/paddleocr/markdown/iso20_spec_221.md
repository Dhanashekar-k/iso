For WPT periodic exchange of process control data is requested from EV side, see IEC 61980-2.

####### 8.3.4.6.7.1 WPT_ChargeLoopReq/Res handling

The WPT_ChargeLoopReq/Res messages are used for the periodic exchange of process control data. The messages are derived from the ChargeLoopReq/Res messages defined in the common module (see ChargeLoopReqType) and extended by the parameters necessary for the handling of wireless power transfer according to IEC 61980-2.

####### 8.3.4.6.7.2 WPT_ChargeLoopReq

By sending the WPT_ChargeLoopReq the EV requests a certain power from the EVSE.

[V2G20-1296]

The EVCC and the SECC shall implement the message elements as defined in Table 78 and Figure 82.



[IMAGE_DESCRIPTION]
Clause context: 8.3.4.6.7.2 WPT_ChargeLoopReq
Caption: Figure 82 — Schema diagram - WPT_ChargeLoopReq | Table 78 — Semantics and type definition for WPT_ChargeLoopReq
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_186_572_909_1095.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of WPT_ChargeLoopReqType showing its structure and extension elements relevant to EV charging loop request.

Detailed description:
The schema diagram illustrates the structure of WPT_ChargeLoopReqType, which extends v2gci_ct:ChargeLoopReqType. It includes a Header, DisplayParameters, MeterInfoRequested, and several EVPC-specific parameters like PowerRequest, PowerOutput, ChargeDiagnostics, OperatingFrequency, PowerControlParameter, and ManufacturerSpecificDataContainer. This schema defines how an EVCC constructs a charge loop request message to communicate power needs and diagnostics to the SECC during wireless power transfer (WPT) charging sessions.

Entities:
- WPT_ChargeLoopReqType
- v2gci_ct:ChargeLoopReqType
- Header
- DisplayParameters
- MeterInfoRequested
- EVPCPowerRequest
- EVPCPowerOutput
- EVPCChargeDiagnostics
- EVPCOperatingFrequency
- EVPCPowerControlParameter
- ManufacturerSpecificDataContainer

Relations:
- WPT_ChargeLoopReqType extends v2gci_ct:ChargeLoopReqType
- Header, DisplayParameters, and MeterInfoRequested are part of the extended structure
- EVPC-specific parameters are nested under WPT_ChargeLoopReqType

Protocol elements:
- WPT_ChargeLoopReq
- EVCC
- SECC
- V2GTP
- message elements
- extension
- EVPC parameters

Security observations:
- The schema does not directly indicate security mechanisms but implies the need for secure transmission of EVPC parameters and diagnostics between EVCC and SECC.

Attack surface hints:
- Potential interception or tampering of EVPC-specific parameters could affect charging efficiency and diagnostics.
- Trust boundary exists between EVCC and SECC where WPT_ChargeLoopReq is exchanged.

Protocol relevance:
- This figure is crucial for understanding how an EVCC constructs a charge loop request in WPT scenarios.
- It clarifies the relationship between base ChargeLoopReqType and WPT-specific extensions.
- Knowledge of this schema is essential for implementing correct message formatting in EV charging systems.

Visible text:
- WPT_ChargeLoopReqType
- v2gci_ct:ChargeLoopReqType (extension)
- Header
- DisplayParameters
- MeterInfoRequested
- EVPCPowerRequest
- EVPCPowerOutput
- EVPCChargeDiagnostics
- EVPCOperatingFrequency
- EVPCPowerControlParameter
- ManufacturerSpecificDataContainer
- 0..16
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 82 — Schema diagram - WPT_ChargeLoopReq</div>


The elements of this message are used according to Table 78.

<div style="text-align: center;">Table 78 — Semantics and type definition for WPT_ChargeLoopReq</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTyperefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVPCPowerRequest</td><td style='text-align: center; word-wrap: break-word;'>complexTypeRationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Power the EVPC would like to have as output in Watt. Note that setting this value to zero is valid.</td></tr></table>