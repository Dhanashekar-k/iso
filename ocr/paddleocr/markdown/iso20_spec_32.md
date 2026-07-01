[IMAGE_DESCRIPTION]
Clause context:
Caption:
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_278_158_976_1371.jpg
Diagram type: certificate_structure
Normative status: illustrative

Short summary:
Illustration of the V2G certificate hierarchy and OCSP signing process within ISO 15118-20.

Detailed description:
This diagram illustrates the hierarchical structure of V2G certificates and their issuance process under ISO 15118-20. It shows the V2G Root CA at the top, which issues certificates to various subordinate CAs (CSO sub CA1, CSO sub CA2, Prov sub CA1, Prov sub CA2). These subordinate CAs further issue leaf certificates to entities like the SECC and CPS. Additionally, it depicts the role of OCSP signer certificates in signing OCSP responses for certificate validation purposes. The trust boundaries and roles of different entities in the certificate chain are clearly defined.

Entities:
- V2G Root CA
- CSO sub CA1
- CSO sub CA2
- Prov sub CA1
- Prov sub CA2
- OCSP signer cert
- SECC certificate
- CPS leaf certificate
- SECC
- EVCC
- charging station operator

Relations:
- V2G Root CA issues certificates to CSO sub CA1, CSO sub CA2, Prov sub CA1, and Prov sub CA2
- CSO sub CA2 issues SECC certificate
- Prov sub CA2 issues CPS leaf certificate
- OCSP signer cert signs OCSP responses for CSO sub CA1, CSO sub CA2, and SECC certificate

Protocol elements:
- V2G Root CA
- subordinate CAs
- leaf certificates
- OCSP signer certificates
- OCSP responses
- SECC
- EVCC
- certificate issuance
- trust boundaries

Security observations:
- The V2G Root CA acts as the root of trust for all subordinate CAs and leaf certificates
- OCSP signer certificates play a critical role in validating the status of issued certificates
- Trust boundaries are established between the V2G Root CA, subordinate CAs, and end entities

Attack surface hints:
- Potential compromise of the V2G Root CA could affect the entire certificate hierarchy
- OCSP signer certificates are a point of interest for attackers aiming to manipulate certificate validation
- Subordinate CAs represent intermediate trust points that could be targeted

Protocol relevance:
- Understanding the certificate hierarchy is crucial for implementing secure EV charging communications as per ISO 15118-20
- The OCSP process ensures real-time certificate status checks, enhancing the security of EV charging sessions
- The roles of different CAs and entities in the certificate chain are essential for establishing trust in the V2G ecosystem

Visible text:
- SECC
- EVCC
- V2G RCA w/ pvt. key
- V2G root CA
- OCSP signer cert
- signs OCSP response for
- CSO sub CA1
- CSO sub CA2
- Prov sub CA1
- Prov sub CA2
- SECC certificate
- CPS leaf certificate
- provisioning service
- charging station operator
[/IMAGE_DESCRIPTION]


Key

a Optional certificate – If the sub-CA1 is not present, the sub-CA2 is signed by the V2G root CA.

b Direct certification – The use of sub-CA1 is optional.

Optional direct certification – If the sub-CA1 is present, it signs the sub-CA2 certificates.

<div style="text-align: center;">Figure 5 — Mandatory certificate structure originating from V2G root CA certificate</div>


© ISO 2022 – All rights reserved.

Copied with the permission of ANSI on behalf of ISO in connection with USDOT National Electric Vehicle Infrastructure (NEVI) Formula Program.

Copying not permitted. ©ISO. All rights reserved.