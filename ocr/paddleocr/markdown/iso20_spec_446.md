[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 218 — ACDP message sequence diagram
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_223_161_1033_1354.jpg
Diagram type: sequence_diagram
Normative status: normative

Short summary:
A sequence diagram illustrating the ACDP message flow between EVCC and SECC during an ISO 15118-20 charging session.

Detailed description:
This sequence diagram details the ACDP (Automated Charging Data Protocol) message exchange between the EVCC (Electric Vehicle Communication Controller) and SECC (Station Equipment Communication Controller) within the ISO 15118-20 framework. It begins with the SupportedAppProtocol message, followed by SessionSetup, ACDP_VehiclePositioning, AuthorizationSetup, CertificateInstallation, ServiceDiscovery, ServiceDetail, ServiceSelection, ScheduleExchange, and concludes with various DC charging phases including DC_CableCheck, DC_PreCharge, PowerDelivery, and ends with SessionStop. Each step includes specific message IDs indicating the protocol's detailed flow and state transitions.

Entities:
- EVCC
- SECC
- ACDP
- SupportedAppProtocol
- SessionSetup
- AuthorizationSetup
- CertificateInstallation
- ServiceDiscovery
- ServiceDetail
- ServiceSelection
- ScheduleExchange
- DC_CableCheck
- DC_PreCharge
- PowerDelivery
- SessionStop

Relations:
- Message flow from EVCC to SECC
- State transitions during charging session
- Certificate installation process
- Service discovery and selection
- DC charging phases

Protocol elements:
- V2G20 message IDs
- TLS
- ACDP messages
- Session management
- Authorization
- Certificate handling
- Service negotiation
- Charging parameter discovery
- Power delivery control

Security observations:
- Certificate installation ensures secure communication
- Authorization setup enforces access control
- TLS likely used for encrypted message exchanges
- Message IDs provide traceability and integrity checks

Attack surface hints:
- Potential interception points during message exchanges
- Certificate installation as a critical security step
- Authorization setup as a potential target for bypass attempts
- Service discovery and selection may expose service details

Protocol relevance:
- This diagram is crucial for understanding the ACDP message sequence in ISO 15118-20
- It highlights the importance of certificate installation and authorization in secure charging sessions
- The sequence provides insight into the state transitions required for successful power delivery
- Understanding this flow is essential for implementing compliant EV charging systems

Visible text:
- Figure 218 — ACDP message sequence diagram
- SupportedAppProtocol
- SessionSetup
- ACDP_VehiclePositioning
- AuthorizationSetup
- CertificateInstallation
- ServiceDiscovery
- ServiceDetail
- ServiceSelection
- ScheduleExchange
- DC_CableCheck
- DC_PreCharge
- PowerDelivery
- SessionStop
- ACDP_Connect
- ACDP_Disconnect
- DC_ChargeParameterDiscovery
- DC_ChargeLoop
[/IMAGE_DESCRIPTION]


Key

Text EVCC

Text SECC

<div style="text-align: center;">Figure 218 — ACDP message sequence diagram</div>


© ISO 2022 – All rights reserved.

Copied with the permission of ANSI on behalf of ISO in connection with USDOT National Electric Vehicle Infrastructure (NEVI) Formula Program.

Copying not permitted. ©ISO. All rights reserved.