
<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td rowspan="2">SubCertificates</td><td style='text-align: center; word-wrap: break-word;'>complexType:</td><td style='text-align: center; word-wrap: break-word;'>Optional:</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>SubCertificatesType refer to 8.3.5.3.6</td><td style='text-align: center; word-wrap: break-word;'>The chain with all subcertificates to the root certificate (not including root certificate).</td></tr></table>

###### 8.3.5.3.5 ContractCertificateChainType

[V2G20-1859] The SECC and the EVCC shall implement this type as defined in Figure 102 and Table 99.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.5 ContractCertificateChainType
Caption: Figure 102 — Schema diagram - ContractCertificateChainType | Table 99 — Semantics and type definition for ContractCertificateChainType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_361_432_898_527.jpg
Diagram type: certificate_structure
Normative status: normative

Short summary:
Illustration of the ContractCertificateChainType structure showing its relationship with Certificate and SubCertificates.

Detailed description:
The diagram depicts the structure of the ContractCertificateChainType, which is a critical component in the ISO 15118-20 protocol for managing certificates in EV charging communications. It shows that the ContractCertificateChainType contains a Certificate element and a SubCertificates element, indicating a hierarchical relationship where the main certificate may reference additional sub-certificates. This structure is essential for establishing trust and verifying identities between the EVCC and SECC during secure communication sessions.

Entities:
- ContractCertificateChainType
- Certificate
- SubCertificates

Relations:
- ContractCertificateChainType contains Certificate
- ContractCertificateChainType contains SubCertificates

Protocol elements:
- ContractCertificateChainType
- Certificate
- SubCertificates

Security observations:
- The structure supports a chain of trust through the inclusion of sub-certificates.
- The main certificate and sub-certificates together form a complete trust path.

Attack surface hints:
- Potential tampering with the certificate chain could disrupt trust establishment.
- Validation mechanisms for the certificate chain are crucial to prevent unauthorized access.

Protocol relevance:
- Understanding the ContractCertificateChainType is vital for implementing secure EV charging sessions.
- The certificate structure ensures that both EVCC and SECC can authenticate each other reliably.

Visible text:
- ContractCertificateChainType
- Certificate
- SubCertificates
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 102 — Schema diagram - ContractCertificateChainType</div>


The elements of this message are used according to Table 99.

<div style="text-align: center;">Table 99 — Semantics and type definition for ContractCertificateChainType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Certificate</td><td style='text-align: center; word-wrap: break-word;'>simpleType:certificateTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>An x.509v3 certificate (the &quot;client&quot; certificate). The certificate is DER encoded.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>SubCertificates</td><td style='text-align: center; word-wrap: break-word;'>complexType:SubCertificatesTyperefer to 8.3.5.3.6</td><td style='text-align: center; word-wrap: break-word;'>The chain with all subcertificates to the root-certificate (not including root certificate).</td></tr></table>

###### 8.3.5.3.6 SubCertificatesType

[V2G20-1336] The SECC and the EVCC shall implement this type as defined in Table 100 and Figure 103.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.6 SubCertificatesType
Caption: Table 99 — Semantics and type definition for ContractCertificateChainType | Figure 103 — Schema diagram - SubCertificatesType | Table 100 — Semantics and type definition for SubCertificatesType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_425_1091_827_1157.jpg
Diagram type: certificate_structure
Normative status: normative

Short summary:
Illustration of the SubCertificatesType structure showing its relationship with Certificate elements.

Detailed description:
This diagram illustrates the SubCertificatesType structure within the ISO 15118-20 standard, specifically focusing on its composition involving Certificate elements. It shows that SubCertificatesType contains one to three Certificate instances, indicating a hierarchical relationship where multiple certificates can be part of a single SubCertificatesType instance. This structure is crucial for defining the contract certificate chain in EV charging communications.

Entities:
- SubCertificatesType
- Certificate

Relations:
- SubCertificatesType contains 1..3 Certificate elements

Protocol elements:
- SubCertificatesType
- Certificate
- ContractCertificateChainType

Security observations:
- The inclusion of multiple certificates within SubCertificatesType supports a flexible and secure certificate chain management.
- The structure allows for a layered approach to certificate validation and trust establishment.

Attack surface hints:
- Potential vulnerabilities may arise if the certificate chain is not properly validated.
- External connections related to certificate issuance and revocation could be points of attack.

Protocol relevance:
- Understanding the SubCertificatesType structure is essential for implementing secure EV charging sessions as per ISO 15118-20.
- The diagram clarifies how certificate chains are represented, which is critical for authentication processes between EVCC and SECC.

Visible text:
- SubCertificatesType
- Certificate
- 1..3
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 103 — Schema diagram - SubCertificatesType</div>


The elements of this message are used according to Table 100.

<div style="text-align: center;">Table 100 — Semantics and type definition for SubCertificatesType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Certificate</td><td style='text-align: center; word-wrap: break-word;'>simpleType: certificateType refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>An x.509v3 certificate. The certificate is DER encoded. Number of occurrences is limited to three.</td></tr></table>

###### 8.3.5.3.7 MeterInfoType