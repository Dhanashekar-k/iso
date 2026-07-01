[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 215 — AC message sequence diagram
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_114_149_1013_1427.jpg
Diagram type: sequence_diagram
Normative status: normative

Short summary:
AC message sequence diagram illustrating the ISO 15118-20 protocol flow between EVCC and SECC during an AC charging session.

Detailed description:
This sequence diagram details the AC charging process under ISO 15118-20, starting with the SupportedAppProtocol exchange followed by SessionSetup. It then proceeds through AuthorizationSetup, CertificateInstallation, ServiceDiscovery, ServiceDetail, ServiceSelection, AC_ChargeParameterDiscovery, ScheduleExchange, PowerDelivery, AC_ChargeLoop, and concludes with SessionStop. Each step includes specific message exchanges and references to relevant clauses in the standard, highlighting the structured flow of messages and state transitions required for secure and compliant AC charging sessions.

Entities:
- EVCC
- SECC
- SupportedAppProtocol
- SessionSetup
- Authorization
- AuthorizationSetup
- CertificateInstallation
- ServiceDiscovery
- ServiceDetail
- ServiceSelection
- AC_ChargeParameterDiscovery
- ScheduleExchange
- PowerDelivery
- AC_ChargeLoop
- SessionStop

Relations:
- SupportedAppProtocol → SessionSetup
- SessionSetup → AuthorizationSetup
- AuthorizationSetup → CertificateInstallation
- CertificateInstallation → ServiceDiscovery
- ServiceDiscovery → ServiceDetail
- ServiceDetail → ServiceSelection
- ServiceSelection → AC_ChargeParameterDiscovery
- AC_ChargeParameterDiscovery → ScheduleExchange
- ScheduleExchange → PowerDelivery
- PowerDelivery → AC_ChargeLoop
- AC_ChargeLoop → SessionStop

Protocol elements:
- V2GTP
- TLS
- Certificates
- Message Flow
- State Transitions
- Multiplexed Communication
- VAS
- Internet
- SystemStatus
- ParkingStatus
- Requirements

Security observations:
- CertificateInstallation ensures secure key exchange.
- Authorization and AuthorizationSetup steps verify identities and permissions.
- TLS is likely used for securing communications between EVCC and SECC.

Attack surface hints:
- Potential interception points at each message exchange.
- CertificateInstallation could be targeted for man-in-the-middle attacks.
- Authorization checks may be bypassed if not properly implemented.

Protocol relevance:
- This diagram is crucial for understanding the AC charging session's initialization and termination phases.
- It highlights the importance of secure certificate installation and authorization processes.
- The sequence ensures compliance with ISO 15118-20 for interoperable and secure AC charging.

Visible text:
- Figure 215 — AC message sequence diagram
- SupportedAppProtocol
- SessionSetup
- AuthorizationSetup
- CertificateInstallation
- ServiceDiscovery
- ServiceDetail
- ServiceSelection
- AC_ChargeParameterDiscovery
- ScheduleExchange
- PowerDelivery
- AC_ChargeLoop
- SessionStop
- Multiplexed Communication may be started for: - VAS - Internet - SystemStatus - ParkingStatus Requirements:
[/IMAGE_DESCRIPTION]


key

Text EVCC

Text SECC

<div style="text-align: center;">Figure 215 — AC message sequence diagram</div>


438

Copied with the permission of ANSI on behalf of ISO in connection with USDOT National Electric Vehicle Infrastructure (NEVI) Formula Program. Copying not permitted. ©ISO. All rights reserved.