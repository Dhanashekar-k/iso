[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 91 — Schema diagram - ACDP_SystemStatusRes | Table 88 — Semantics and type definition for ACDP_SystemStatusRes
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_201_172_918_767.jpg
Diagram type: message_flow
Normative status: normative

Short summary:
Schema diagram illustrating the structure of ACDP_SystemStatusRes message in ISO 15118-20, detailing its components and their relationships.

Detailed description:
This schema diagram represents the ACDP_SystemStatusRes message structure within the ISO 15118-20 standard. It shows the hierarchical composition of the message, starting with the ACDP_SystemStatusResType which includes a Header and ResponseCode. Further details encompass various status indicators related to the EVSE and EV, such as mechanical charging device status, readiness to charge, isolation status, utility interrupt events, emergency shutdowns, malfunctions, charge position, and association status. This structure is crucial for understanding the system's operational state during EV charging sessions.

Entities:
- ACDP_SystemStatusRes
- ACDP_SystemStatusResType
- Header
- ResponseCode
- EVSEMechanicalChargingDeviceStatus
- EVSEReadyToCharge
- EVSEIsolationStatus
- EVSEDisabled
- EVSEUtilityInterruptEvent
- EVSEEmergencyShutdown
- EVSEMalfunction
- EVInChargePosition
- EVAAssociationStatus

Relations:
- ACDP_SystemStatusRes contains ACDP_SystemStatusResType
- ACDP_SystemStatusResType includes Header and ResponseCode
- ACDP_SystemStatusResType branches into multiple EVSE and EV status indicators

Protocol elements:
- ACDP_SystemStatusRes
- ACDP_SystemStatusResType
- Header
- ResponseCode
- EVSE-related statuses
- EV-related statuses

Security observations:
- The inclusion of various status indicators provides comprehensive monitoring capabilities, enhancing security through real-time system health checks.
- The presence of emergency shutdown and malfunction reporting supports rapid response to security incidents.

Attack surface hints:
- Potential vulnerabilities could arise if status reporting mechanisms are compromised, leading to false system states.
- External connections for status updates may introduce additional attack vectors.

Protocol relevance:
- Understanding the ACDP_SystemStatusRes message structure is essential for implementing secure and reliable EV charging systems.
- The detailed status reporting facilitates effective management of EVSE and EV interactions within the ISO 15118-20 framework.

Visible text:
- ACDP_SystemStatusRes
- ACDP_SystemStatusResType
- Header
- ResponseCode
- EVSEMechanicalChargingDeviceSt...
- EVSEReadyToCharge
- EVSEIsolationStatus
- EVSEDisabled
- EVSEUtilityInterruptEvent
- EVSEEmergencyShutdown
- EVSEMalfunction
- EVInChargePosition
- EVAAssociationStatus
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 91 — Schema diagram - ACDP_SystemStatusRes</div>


The elements of this message are used according to Table 88.

<div style="text-align: center;">Table 88 — Semantics and type definition for ACDP_SystemStatusRes</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTyperefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ResponseCode</td><td style='text-align: center; word-wrap: break-word;'>simpleType:responseCodeTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>ResponseCode indicating the acknowledgment status of any of the V2G messages received by the SECC.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEMechanicalChargingDeviceStatus</td><td style='text-align: center; word-wrap: break-word;'>simpleType:mechanicalChargingDeviceStatusTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>This element provides the information if the ACDP status of the EVSE is in home, or end position or if it is in a moving state.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEReadyToCharge</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:boolean</td><td style='text-align: center; word-wrap: break-word;'>Element signalizes when the EVSE is READY or NOT READY to charge. This comprises all required EVSE sub-systems.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEIsolationStatus</td><td style='text-align: center; word-wrap: break-word;'>simpleType:isolationStatusTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>This element provides the information about the isolation status of the EVSE. Possible states are: invalid, safe, warning, fault.</td></tr></table>