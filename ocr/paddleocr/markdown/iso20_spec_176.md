[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 53 — Schema diagram - CertificateInstallationRes | Table 49 — Semantics and type definition for CertificateInstallationRes
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_247_168_983_527.jpg
Diagram type: certificate_structure
Normative status: normative

Short summary:
Schema diagram illustrating the structure of CertificateInstallationResType within the ISO 15118-20 protocol.

Detailed description:
This schema diagram details the composition of the CertificateInstallationResType message, which is an extension of v2gci_ct:V2GResponseType. It includes a Header and ResponseCode inherited from V2GResponseType. Additionally, it contains specific elements relevant to certificate installation responses: EVSEProcessing, CPSCertificateChain, SignedInstallationData, and RemainingContractCertificateChain. This structure is crucial for defining how certificate installation responses are formatted and processed between the EVCC and SECC.

Entities:
- CertificateInstallationResType
- v2gci_ct:V2GResponseType
- Header
- ResponseCode
- EVSEProcessing
- CPSCertificateChain
- SignedInstallationData
- RemainingContractCertificateChain

Relations:
- CertificateInstallationResType extends v2gci_ct:V2GResponseType
- CertificateInstallationResType includes Header and ResponseCode
- CertificateInstallationResType contains EVSEProcessing, CPSCertificateChain, SignedInstallationData, and RemainingContractCertificateChain

Protocol elements:
- CertificateInstallationResType
- v2gci_ct:V2GResponseType
- Header
- ResponseCode
- EVSEProcessing
- CPSCertificateChain
- SignedInstallationData
- RemainingContractCertificateChain

Security observations:
- The inclusion of CPSCertificateChain suggests the importance of certificate chains in establishing trust.
- SignedInstallationData implies the use of digital signatures for integrity and non-repudiation.

Attack surface hints:
- Potential tampering with CPSCertificateChain could disrupt trust establishment.
- Forgery of SignedInstallationData could lead to unauthorized installations.

Protocol relevance:
- Understanding this structure is essential for implementing correct certificate installation responses in ISO 15118-20.
- It defines the data elements necessary for secure and compliant certificate management between EVCC and SECC.

Visible text:
- CertificateInstallationResType
- v2gci_ct:V2GResponseType (extension)
- Header
- ResponseCode
- EVSEProcessing
- CPSCertificateChain
- SignedInstallationData
- RemainingContractCertificateChain
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 53 — Schema diagram - CertificateInstallationRes</div>


The elements of this message are used according to Table 49.

<div style="text-align: center;">Table 49 — Semantics and type definition for CertificateInstallationRes</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType: MessageHeaderType Refer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ResponseCode</td><td style='text-align: center; word-wrap: break-word;'>simpleType: responseCodeType enumeration refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>ResponseCode indicating the acknowledgment status of any of the V2G messages received by the SECC.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEProcessing</td><td style='text-align: center; word-wrap: break-word;'>simpleType: processingType enumeration refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Parameter value &quot;Finished&quot; indicates that the EVSE has finished the processing that was initiated after CertificateInstallationReq. Parameter value &quot;Ongoing&quot; indicates that the EVSE is still processing at the time when the response message was sent.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>CPSCertificateChain</td><td style='text-align: center; word-wrap: break-word;'>complexType: CertificateChainType refer to 8.3.5.3.3</td><td style='text-align: center; word-wrap: break-word;'>The transmitted certificate chain is used by the EVCC to verify the signature in the message header.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>SignedInstallationData</td><td style='text-align: center; word-wrap: break-word;'>complexType: SignedInstallationDataType refer to 8.3.5.3.39</td><td style='text-align: center; word-wrap: break-word;'>Includes all data to extract contract certificate and private key of contract certificate</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>RemainingContractCertificateChains</td><td style='text-align: center; word-wrap: break-word;'>simpleType: xs:unsignedByte</td><td style='text-align: center; word-wrap: break-word;'>When larger than 0, additional contract certificate chains will be installed.</td></tr></table>

[V2G20-1552]

Upon receiving the first CertificateInstallationReq within a V2G communication session, the SECC shall set the value for the parameter