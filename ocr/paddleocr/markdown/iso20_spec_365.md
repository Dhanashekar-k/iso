[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 211 – Schema diagram – EVTechnicalStatusType | Table 202 — Semantics and type definition for EVTechnicalStatusType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_279_170_842_560.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of EVTechnicalStatusType in ISO 15118-20, detailing its relationship with various status indicators.

Detailed description:
This schema diagram represents the composition of the EVTechnicalStatusType data structure within the ISO 15118-20 standard. It shows that EVTechnicalStatusType contains multiple child elements including EVReadyToCharge, EVImmobilizationRequest, EVImmobilized, EVWLANStrength, EVCPStatus, EVSOC, EVErrorCode, and EVTimeout. Each element likely represents a specific status or condition of the EV during charging sessions, contributing to the overall technical status reported by the EVCC to the SECC.

Entities:
- EVTechnicalStatusType
- EVReadyToCharge
- EVImmobilizationRequest
- EVImmobilized
- EVWLANStrength
- EVCPStatus
- EVSOC
- EVErrorCode
- EVTimeout

Relations:
- EVTechnicalStatusType contains EVReadyToCharge
- EVTechnicalStatusType contains EVImmobilizationRequest
- EVTechnicalStatusType contains EVImmobilized
- EVTechnicalStatusType contains EVWLANStrength
- EVTechnicalStatusType contains EVCPStatus
- EVTechnicalStatusType contains EVSOC
- EVTechnicalStatusType contains EVErrorCode
- EVTechnicalStatusType contains EVTimeout

Protocol elements:
- EVTechnicalStatusType
- EVCC
- SECC
- status indicators
- data structure

Security observations:
- The inclusion of EVImmobilizationRequest and EVImmobilized suggests mechanisms for securing the EV against unauthorized use during charging.
- EVWLANStrength may indicate the strength of the wireless connection, which is relevant for maintaining secure communications between EVCC and SECC.

Attack surface hints:
- Potential vulnerabilities could arise if the status indicators are tampered with, leading to incorrect charging behavior or security bypasses.
- Weaknesses in the wireless connection indicated by EVWLANStrength could expose the system to eavesdropping or injection attacks.

Protocol relevance:
- Understanding the structure of EVTechnicalStatusType is crucial for implementing correct status reporting in EVCCs.
- The diagram helps in defining the semantics and type definitions necessary for interoperability between EVs and charging stations as per ISO 15118-20.

Visible text:
- EVTechnicalStatusType
- EVReadyToCharge
- EVImmobilizationRequest
- EVImmobilized
- EVWLANStrength
- EVCPStatus
- EVSOC
- EVErrorCode
- EVTimeout
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 211 – Schema diagram – EVTechnicalStatusType</div>


The elements of this message are used according to Table 202.

<div style="text-align: center;">Table 202 — Semantics and type definition for EVTechnicalStatusType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVReadyToCharge</td><td style='text-align: center; word-wrap: break-word;'>simpleType: xs:boolean</td><td style='text-align: center; word-wrap: break-word;'>Element signalizes if the EV is READY or NOT READY to charge. This status shall consider all sub-systems and conditions in the EV that are relevant for the charging process. Possible states are: True, False</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVImmobilizationRequest</td><td style='text-align: center; word-wrap: break-word;'>simpleType: xs:boolean</td><td style='text-align: center; word-wrap: break-word;'>Represents the request of immobilization of the EV. This may be related to the hand brake status. Possible states are: True, False</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVImmobilized</td><td style='text-align: center; word-wrap: break-word;'>simpleType: xs:boolean</td><td style='text-align: center; word-wrap: break-word;'>Optional: The immobilization of the EV is a mandatory precondition to activate the pantograph. Possible states are: True, False</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVWLANStrength</td><td style='text-align: center; word-wrap: break-word;'>complexType: RationalNumberType refer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional: Element signalizes EV WiFi reception signal strength (-dBm)</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVCPStatus</td><td style='text-align: center; word-wrap: break-word;'>simpleType: cpStatusType refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional: Element is used to indicate the CP status as recognized by the EVCC (A, B, C, D, E). This may differ in error cases from the CP state recognition of the SECC. Refer to IEC 61851-23-1.</td></tr></table>