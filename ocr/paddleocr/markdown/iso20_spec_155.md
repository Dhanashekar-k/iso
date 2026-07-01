[V2G20-1067]

The EVCC and the SECC shall implement the message elements as defined in Figure 39 and Table 35.



[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 39 — Schema diagram - AuthorizationSetupRes | Table 35 — Semantics and type definition for AuthorizationSetupRes
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_146_247_952_630.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of the AuthorizationSetupRes message structure in ISO 15118-20, detailing its composition and extension.

Detailed description:
The diagram illustrates the schema structure of the AuthorizationSetupRes message type within the ISO 15118-20 standard. It shows how AuthorizationSetupResType extends v2gci_ct:V2GResponseType, incorporating Header and ResponseCode elements. Additionally, it includes AuthorizationServices with options for CertificateInstallationService and two authorization modes: EIM_ASResAuthorizationMode and PnC_ASResAuthorizationMode. This schema defines the message's hierarchical organization and its role in EVCC-SECC communication during authorization setup.

Entities:
- AuthorizationSetupResType
- v2gci_ct:V2GResponseType
- Header
- ResponseCode
- AuthorizationServices
- CertificateInstallationService
- EIM_ASResAuthorizationMode
- PnC_ASResAuthorizationMode

Relations:
- AuthorizationSetupResType extends v2gci_ct:V2GResponseType
- AuthorizationServices contains CertificateInstallationService and authorization modes
- AuthorizationServices has 1..2 instances

Protocol elements:
- AuthorizationSetupRes
- V2GResponseType
- Header
- ResponseCode
- AuthorizationServices
- CertificateInstallationService
- EIM_ASResAuthorizationMode
- PnC_ASResAuthorizationMode

Security observations:
- The inclusion of CertificateInstallationService suggests a mechanism for secure certificate management.
- Authorization modes indicate different methods for verifying the EV's authorization status.

Attack surface hints:
- Potential vulnerabilities in certificate installation processes.
- Risks associated with unauthorized access through different authorization modes.

Protocol relevance:
- This schema is crucial for defining the structure of the AuthorizationSetupRes message, ensuring consistent implementation between EVCC and SECC.
- Understanding this schema helps in correctly interpreting and processing authorization responses in EV charging sessions.

Visible text:
- AuthorizationSetupResType
- v2gci_ct:V2GResponseType
- Header
- ResponseCode
- AuthorizationServices
- CertificateInstallationService
- EIM_ASResAuthorizationMode
- PnC_ASResAuthorizationMode
- 1..2
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 39 — Schema diagram - AuthorizationSetupRes</div>


The elements of this message are used according to Table 35.

<div style="text-align: center;">Table 35 — Semantics and type definition for AuthorizationSetupRes</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType: MessageHeaderType Refer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ResponseCode</td><td style='text-align: center; word-wrap: break-word;'>simpleType: responseCodeType enumeration refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>ResponseCode indicating the acknowledgment status of any of the V2G messages received by the SECC.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>AuthorizationServices</td><td style='text-align: center; word-wrap: break-word;'>simple Type: authorizationType enumeration refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>A parameter that indicates which Authorization Service the EVSE can provide.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>CertificateInstallationService</td><td style='text-align: center; word-wrap: break-word;'>simpleType: xs:boolean</td><td style='text-align: center; word-wrap: break-word;'>If set to true, the EVSE provides the CertificateInstallation service.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EIM_ASResAuthorizationMode</td><td style='text-align: center; word-wrap: break-word;'>complexType: EIM_ASResAuthorizationModeType refer to 8.3.5.3.33</td><td style='text-align: center; word-wrap: break-word;'>Element to be sent when EIM is chosen as authorization method.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>PnC_ASResAuthorizationMode</td><td style='text-align: center; word-wrap: break-word;'>complexType: PnC_ASResAuthorizationModeType refer to 8.3.5.3.34</td><td style='text-align: center; word-wrap: break-word;'>Includes the challenge by the SECC. This element contains the generated random number.</td></tr></table>