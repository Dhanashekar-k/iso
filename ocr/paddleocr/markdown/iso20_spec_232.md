[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 87 — Schema diagram - ACDP_ConnectRes | Table 84 — Semantics and type definition for ACDP_ConnectRes
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_289_173_965_468.jpg
Diagram type: message_flow
Normative status: normative

Short summary:
Schema diagram illustrating the structure of the ACDP_ConnectRes message in ISO 15118-20.

Detailed description:
This schema diagram details the composition of the ACDP_ConnectRes message within the ISO 15118-20 protocol. It shows the hierarchical relationship between the main message element ACDP_ConnectRes and its sub-elements including Header, ResponseCode, EVSEProcessing, EVSEElectricalChargingDeviceStatus, and EVSEMechanicalChargingDeviceStatus. Each sub-element represents a specific piece of information exchanged during the connection response phase between the EVCC and SECC.

Entities:
- ACDP_ConnectRes
- Header
- ResponseCode
- EVSEProcessing
- EVSEElectricalChargingDeviceStatus
- EVSEMechanicalChargingDeviceStatus

Relations:
- ACDP_ConnectRes contains Header
- ACDP_ConnectRes contains ResponseCode
- ACDP_ConnectRes contains EVSEProcessing
- ACDP_ConnectRes contains EVSEElectricalChargingDeviceStatus
- ACDP_ConnectRes contains EVSEMechanicalChargingDeviceStatus

Protocol elements:
- ACDP_ConnectResType
- V2GTP
- EVCC
- SECC
- SA
- message flow
- sub-elements

Security observations:
- The inclusion of ResponseCode suggests error handling and status reporting which is crucial for secure communication.
- EVSEProcessing indicates the SECC's readiness and processing state, impacting the trust boundary between EVCC and SECC.

Attack surface hints:
- Potential interception or manipulation of the ResponseCode could lead to misinterpretation of the connection status.
- Tampering with EVSEProcessing data could disrupt the charging process.

Protocol relevance:
- Understanding the structure of ACDP_ConnectRes is essential for implementing correct message parsing and generation in EV charging systems.
- The diagram clarifies how different aspects of the SECC's state are communicated to the EVCC, aiding in protocol compliance.

Visible text:
- ACDP_ConnectRes
- ACDP_ConnectResType
- Header
- ResponseCode
- EVSEProcessing
- EVSEElectricalChargingDeviceStatus
- EVSEMechanicalChargingDeviceSt...
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 87 — Schema diagram - ACDP_ConnectRes</div>


The elements of this message are used according to Table 84.

<div style="text-align: center;">Table 84 — Semantics and type definition for ACDP_ConnectRes</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTyperefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ResponseCode</td><td style='text-align: center; word-wrap: break-word;'>simpleType:responseCodeTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>ResponseCodeindicating the acknowledgment status of any of the V2G messages received by the SECC.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEProcessing</td><td style='text-align: center; word-wrap: break-word;'>simpleType:processingTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Parameterindicating that the EVSE has finished the processing that was initiated after the ACDP_ConnectReq or if the EVSE is still processing at the time, the response message was sent.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEElectricalChargingDeviceStatus</td><td style='text-align: center; word-wrap: break-word;'>simpleType:electricalChargingDeviceStatusTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>This element provides the information if the conductive connection between the EV and EVSE is in state &quot;connected&quot; (CP State = B, C or D) or &quot;disconnected&quot; (CP State = A).</td></tr></table>