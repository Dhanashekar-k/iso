<div style="text-align: center;">Figure 216 shows the DC message sequence diagram.</div>


[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 216 shows the DC message sequence diagram. | Figure 216 — DC message sequence diagram
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_196_214_1059_1431.jpg
Diagram type: sequence_diagram
Normative status: normative

Short summary:
A sequence diagram illustrating the DC charging message flow between EVCC and SECC according to ISO 15118-20.

Detailed description:
This sequence diagram details the step-by-step interaction between the Electric Vehicle Communication Controller (EVCC) and the Supply Equipment Communication Controller (SECC) during a Direct Current (DC) charging session under the ISO 15118-20 standard. It begins with the exchange of supported application protocols and proceeds through session setup, authorization, service discovery and selection, parameter discovery, schedule exchange, cable check, pre-charge, power delivery, charge loop, welding detection, and finally session stop. Each step includes specific message IDs and references to relevant clauses in the standard, highlighting the structured and secure nature of the protocol.

Entities:
- EVCC
- SECC
- SupportedAppProtocol
- SessionSetup
- AuthorizationSetup
- CertificateInstallation
- Authorization
- ServiceDiscovery
- ServiceDetail
- ServiceSelection
- DC_ChargeParameterDiscovery
- ScheduleExchange
- DC_CableCheck
- DC_PreCharge
- PowerDelivery
- DC_ChargeLoop
- DC_WeldingDetection
- SessionStop

Relations:
- EVCC initiates SupportedAppProtocol exchange with SECC
- SessionSetup follows SupportedAppProtocol
- AuthorizationSetup and CertificateInstallation occur before Authorization
- ServiceDiscovery leads to ServiceDetail then ServiceSelection
- DC_ChargeParameterDiscovery precedes ScheduleExchange
- DC_CableCheck and DC_PreCharge prepare for PowerDelivery
- DC_ChargeLoop occurs during PowerDelivery
- DC_WeldingDetection follows PowerDelivery
- SessionStop concludes the session

Protocol elements:
- V2GTP
- TLS
- Message IDs (e.g., V2G20-1486, V2G20-1748)
- Multiplexed Communication
- Multiplexed Communication Requirements
- Session Management
- Authorization
- Service Discovery
- Charge Parameter Discovery
- Cable Check
- Pre-Charge
- Power Delivery
- Welding Detection

Security observations:
- Secure communication is established via TLS
- CertificateInstallation ensures mutual authentication
- Authorization phase confirms user identity and access rights
- Multiplexed Communication may introduce additional security considerations depending on the services used

Attack surface hints:
- Potential interception points at each message exchange
- CertificateInstallation as a critical point for man-in-the-middle attacks
- Authorization phase as a target for unauthorized access attempts
- Multiplexed Communication channels could expose data if not properly secured

Protocol relevance:
- This diagram is crucial for understanding the sequential flow of messages in a DC charging session
- It highlights the importance of secure communication and authentication in ISO 15118-20
- The detailed steps ensure interoperability and standardization across different EV and charging station manufacturers
- Understanding this sequence is essential for implementing compliant EVCC and SECC software

Visible text:
- Figure 216 — DC message sequence diagram
- SupportedAppProtocol
- SessionSetup
- AuthorizationSetup
- CertificateInstallation
- Authorization
- ServiceDiscovery
- ServiceDetail
- ServiceSelection
- DC_ChargeParameterDiscovery
- ScheduleExchange
- DC_CableCheck
- DC_PreCharge
- PowerDelivery
- DC_ChargeLoop
- DC_WeldingDetection
- SessionStop
- Multiplexed Communication may be started for: -VAS -Internet -SystemStatus -ParkingStatus Requirements:
[/IMAGE_DESCRIPTION]


Key

Text EVCC

Text SECC

<div style="text-align: center;">Figure 216 — DC message sequence diagram</div>


Copied with the permission of ANSI on behalf of ISO in connection with USDOT National Electric Vehicle Infrastructure (NEVI) Formula Program. Copying not permitted. ©ISO. All rights reserved.