[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 89 — Schema diagram - ACDP_DisconnectRes | Table 86 — Semantics and type definition for ACDP_DisconnectRes
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_277_174_976_467.jpg
Diagram type: message_flow
Normative status: normative

Short summary:
Schema diagram illustrating the structure of ACDP_DisconnectRes message within ISO 15118-20, detailing its relationship with ACDP_ConnectResType.

Detailed description:
This schema diagram represents the structure of the ACDP_DisconnectRes message, which is part of the ISO 15118-20 protocol. It shows how ACDP_DisconnectRes is composed of several elements including Header, ResponseCode, EVSEProcessing, EVSEElectricalChargingDeviceStatus, and EVSEMechanicalChargingDeviceStatus. These elements are derived from ACDP_ConnectResType, indicating their shared structure and purpose in managing the state and processing status of the EVSE during a disconnect operation. This diagram is crucial for understanding the message composition and its role in the communication between EVCC and SECC.

Entities:
- ACDP_DisconnectRes
- ACDP_ConnectResType
- Header
- ResponseCode
- EVSEProcessing
- EVSEElectricalChargingDeviceStatus
- EVSEMechanicalChargingDeviceStatus

Relations:
- ACDP_DisconnectRes inherits structure from ACDP_ConnectResType
- Header, ResponseCode, EVSEProcessing, EVSEElectricalChargingDeviceStatus, and EVSEMechanicalChargingDeviceStatus are components of ACDP_DisconnectRes

Protocol elements:
- ACDP_DisconnectRes
- ACDP_ConnectResType
- Header
- ResponseCode
- EVSEProcessing
- EVSEElectricalChargingDeviceStatus
- EVSEMechanicalChargingDeviceStatus

Security observations:
- The inclusion of ResponseCode suggests error handling and status reporting, which is critical for secure and reliable communication.
- EVSEProcessing indicates ongoing operations at the EVSE, which could be a point of interest for monitoring and security checks.

Attack surface hints:
- Potential vulnerabilities may exist in the processing status reported by EVSEProcessing, as it could be manipulated to affect the charging session.
- The ResponseCode could be targeted to inject false statuses, impacting the decision-making process of the EVCC.

Protocol relevance:
- Understanding the structure of ACDP_DisconnectRes is essential for implementing correct message parsing and generation in EVCC and SECC.
- The diagram helps in identifying the necessary data points for monitoring the EVSE's electrical and mechanical states during a disconnect operation.

Visible text:
- ACDP_DisconnectRes
- ACDP_ConnectResType
- Header
- ResponseCode
- EVSEProcessing
- EVSEElectricalChargingDeviceStatus
- EVSEMechanicalChargingDeviceSt...
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 89 — Schema diagram - ACDP_DisconnectRes</div>


The elements of this message are used according to Table 86.

<div style="text-align: center;">Table 86 — Semantics and type definition for ACDP_DisconnectRes</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTyperefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ResponseCode</td><td style='text-align: center; word-wrap: break-word;'>simpleType:responseCodeTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>ResponseCode indicating the acknowledgment status of any of the V2G Messages received by the SECC.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEProcessing</td><td style='text-align: center; word-wrap: break-word;'>simpleType:processingTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Parameter indicating that the EVSE has finished the processing that was initiated after the ACDP_ConnectReq or if the EVSE is still processing at the time, the response message was sent.</td></tr></table>