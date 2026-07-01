<div style="text-align: center;">Figure 217 shows the WPT message sequence diagram.</div>


[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 217 shows the WPT message sequence diagram. | Figure 217 — WPT message sequence diagram
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_140_210_977_1389.jpg
Diagram type: sequence_diagram
Normative status: normative

Short summary:
A sequence diagram illustrating the Wireless Power Transfer (WPT) message flow between EVCC and SECC according to ISO 15118-20.

Detailed description:
This sequence diagram details the WPT message exchange process within ISO 15118-20, starting from SupportedAppProtocol negotiation through SessionSetup, WPT_Pairing, fine positioning setup, authorization, certificate installation, service discovery and selection, schedule exchange, alignment check, power delivery, and finally session stop. Each step includes specific message IDs indicating the protocol's detailed flow and state transitions. The diagram highlights the interaction between EVCC and SECC during wireless charging sessions, emphasizing the procedural steps required for secure and efficient WPT.

Entities:
- EVCC
- SECC
- SupportedAppProtocol
- SessionSetup
- WPT_Pairing
- WPT_FinePositioning
- Authorization
- CertificateInstallation
- ServiceDiscovery
- ServiceDetail
- ServiceSelection
- ScheduleExchange
- WPT_AlignmentCheck
- PowerDelivery
- SessionStop

Relations:
- SupportedAppProtocol leads to SessionSetup
- SessionSetup initiates WPT_Pairing and WPT_FinePositioning
- WPT_FinePositioning leads to Authorization
- Authorization involves CertificateInstallation
- CertificateInstallation precedes ServiceDiscovery
- ServiceDiscovery leads to ServiceDetail then ServiceSelection
- ServiceSelection triggers ScheduleExchange
- ScheduleExchange includes WPT_ChargeParameterDiscovery and WPT_AlignmentCheck
- WPT_AlignmentCheck precedes PowerDelivery
- PowerDelivery leads to WPT_ChargeLoop
- SessionStop concludes the process

Protocol elements:
- V2GTP
- TLS
- Message IDs (e.g., V2G20-5030, V2G20-5031)
- State Transitions
- Certificates
- Keys
- Ports
- AAD
- SKI
- PCID
- WPT-specific messages

Security observations:
- CertificateInstallation ensures secure communication via mutual authentication
- Authorization step verifies identities and permissions
- TLS is likely used for encrypted communication throughout the process
- Message IDs indicate strict adherence to protocol specifications for security and interoperability

Attack surface hints:
- Potential interception points at message exchanges
- CertificateInstallation as a critical point for man-in-the-middle attacks
- WPT_FinePositioning and WPT_AlignmentCheck may be vulnerable to physical interference
- PowerDelivery phase could be targeted for unauthorized access or disruption

Protocol relevance:
- This diagram is crucial for understanding the sequential flow of WPT in ISO 15118-20
- It provides insight into the necessary steps for establishing a secure wireless charging session
- The detailed message IDs help in precise implementation and debugging of the protocol
- Understanding this sequence is essential for developers and security analysts working with WPT in EV charging systems

Visible text:
- SupportedAppProtocol
- SessionSetup
- WPT_Pairing
- WPT_FinePositioning
- Authorization
- CertificateInstallation
- ServiceDiscovery
- ServiceDetail
- ServiceSelection
- ScheduleExchange
- WPT_AlignmentCheck
- PowerDelivery
- SessionStop
- After pausing...
- Figure 217 — WPT message sequence diagram
[/IMAGE_DESCRIPTION]


Key

Text EVCC

Text SECC

<div style="text-align: center;">Figure 217 — WPT message sequence diagram</div>


Figure 218 shows the ACDP message sequence diagram.

## 440 

Copied with the permission of ANSI on behalf of ISO in connection with USDOT National Electric Vehicle Infrastructure (NEVI) Formula Program. Copying not permitted. ©ISO. All rights reserved.