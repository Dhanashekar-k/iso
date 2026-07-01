NOTE The communication between SECC and SA in Figure 4 is shown for informational purpose only and not intended to specify a particular message sequence.

[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 4 — Example for call flows
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_258_238_869_1324.jpg
Diagram type: sequence_diagram
Normative status: illustrative

Short summary:
Sequence diagram illustrating online call flows for EV charging process setup, authentication, authorization, and metering confirmation between EVCC, SECC, and SA.

Detailed description:
This sequence diagram details the online call flows for establishing a secure charging session between the Electric Vehicle Communication Controller (EVCC), Supply Equipment Communication Controller (SECC), and Service Authorization (SA) entity. It outlines the steps from starting the charging process through communication setup, TLS session establishment, application protocol negotiation, identification/authentication/authorization, target setting and charge scheduling, sharing control and rescheduling, to the end of the charging process. Pre-conditions for each entity regarding certificate chains and keys are specified, emphasizing the importance of certificate validation and private key usage for secure operations.

Entities:
- EVCC
- SECC
- SA

Relations:
- EVCC initiates charging process with SECC
- SECC communicates with SA for authorization
- TLS session establishment between EVCC and SECC
- Application protocol negotiation
- Authorization and revocation checks involving SA
- Charge parameter discovery and schedule exchange
- Metering confirmation and session stop requests

Protocol elements:
- seq start of charging process
- seq communication setup
- seq establish IPv6 based connections
- seq establish TLS 1.3 session
- seq supportedAppProtocol
- seq identification, authentication, and authorization
- seq target setting and charge scheduling
- seq sharing control and Re-scheduling
- seq end of charging process
- ClientHello
- ServerHello
- AuthorizationSetupReq
- AuthorizationReq
- ChargeParameterDiscoveryReq
- ScheduleExchangeReq
- ChargeLoopReq
- SessionStopReq

Security observations:
- Pre-conditions emphasize the necessity of valid certificate chains and private keys for secure operations
- TLS 1.3 session establishment ensures encrypted communication
- Authorization and revocation checks add an additional layer of security
- Contract certificates are crucial for signing metering information

Attack surface hints:
- Potential vulnerabilities in certificate chain validation could lead to unauthorized access
- Compromise of private keys could result in forged messages
- Interception during TLS session establishment could expose sensitive data
- Weaknesses in authorization and revocation checks could allow unauthorized charging sessions

Protocol relevance:
- This figure is essential for understanding the secure handshake and session establishment procedures in ISO 15118-20
- It highlights the critical role of certificates and keys in maintaining the integrity and confidentiality of EV charging communications
- The sequence of events provides insight into the complex interactions required for a successful and secure charging session

Visible text:
- Acc. to 7.5 IEEE802.1X should be used if integrity protection and confidentiality protection on wireless data link and SDP layer is needed.
- Pre-condition at EVCC side: 1. At least one V2G root CA certificate is needed to verify SECC cert. chain. 2. The vehicle certificate with its private key and the sub CA certificate chain is needed.
- Pre-condition at EVCC side: 1. One or more contract certificates with private keys and sub CA chains are needed for PnC authorization.
- Pre-condition at EVCC side: contract certificate's private key is needed to sign metering info.
- A valid contract certificate is needed to validate the signature of metering info.
- Pre-condition at SECC side: 1. The OEM root CA certificate is needed to validate the vehicle certificate chain. 2. The SECC certificate with its private key and the sub CA certificate chain is needed.
- Pre-condition at SECC side: 1. EMSP root CA certificate is needed to validate the contract certificate chain.
- Pre-condition at SA side (optional): EMSP sub CA2 private key may be needed to sign the tariff.
- Online exchange of signed meter info for PnC profile (out of scope).
- Request and response for individual pricing tables for EMAID is out of scope.
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 4 — Example for call flows</div>


There are further use cases where security mechanisms are needed on application layer. These are the initial enrollment/installation of contract certificates and keys as well as the update of the contract certificates and keys. In this case vehicle specific OEM keys are used. Those mechanisms are described in 7.9.2.5. An overview on all needed certificates can be found in Annex B.