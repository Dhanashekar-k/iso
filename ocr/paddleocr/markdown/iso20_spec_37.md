[IMAGE_DESCRIPTION]
Clause context:
Caption:
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_130_153_987_1384.jpg
Diagram type: certificate_structure
Normative status: illustrative

Short summary:
Illustration of the certificate hierarchy and OCSP signing process within the ISO 15118-20 framework.

Detailed description:
This diagram depicts the certificate infrastructure for EV charging communications under ISO 15118-20, showing the hierarchical relationship between various Certificate Authorities (CAs) and their roles in issuing and signing Online Certificate Status Protocol (OCSP) responses. It illustrates the trust chain starting from the V2G root CA down to the Vehicle Sub CAs and OEM Sub CAs, which ultimately issue certificates to the EVCC and SECC. The OCSP signer certificates play a crucial role in validating the status of issued certificates.

Entities:
- V2G root CA
- OEM root CA
- Vehicle Sub CA1
- Vehicle Sub CA2
- OEM sub CA1
- OEM sub CA2
- EVCC
- SECC
- OCSP signer certificate
- Vehicle certificate
- OEM prov. certificate

Relations:
- V2G root CA issues certificates to Vehicle Sub CA1 and Vehicle Sub CA2
- OEM root CA issues certificates to OEM sub CA1 and OEM sub CA2
- Vehicle Sub CA1 and Vehicle Sub CA2 issue certificates to EVCC
- OEM sub CA1 and OEM sub CA2 issue certificates to SECC
- OCSP signer certificates sign OCSP responses for respective subordinate CAs and end-entity certificates

Protocol elements:
- V2G root CA
- OEM root CA
- Vehicle Sub CA
- OEM sub CA
- EVCC
- SECC
- OCSP signer certificate
- Certificate issuance
- OCSP response signing

Security observations:
- The V2G root CA acts as the top-level trust anchor for all certificates in the EV charging ecosystem
- OCSP signer certificates provide a mechanism for real-time certificate revocation checking
- The hierarchical structure ensures a clear chain of trust from the root CA to end-entity certificates

Attack surface hints:
- Potential compromise of any CA could lead to unauthorized certificate issuance
- Interception or tampering of OCSP responses could result in invalid certificate validation
- Trust boundaries exist between different levels of CAs and between CAs and end entities

Protocol relevance:
- Understanding the certificate hierarchy is essential for implementing secure EV charging communications
- The OCSP signing process ensures up-to-date certificate status information during sessions
- The trust relationships depicted are fundamental to establishing secure connections between EVs and charging stations

Visible text:
- V2G RCA w/ pvt. key
- V2G root CA
- OEM RCA w/ pvt. key
- OEM root CA
- Vehicle Sub CA1
- signs OCSP response for
- OCSP signer certificate
- Vehicle sub CA2
- Vehicle certificate
- EVCC
- OEM sub CA1
- OEM sub CA2
- OEM prov. certificate
- vehicle manufacturer
- SECC
- CPS
[/IMAGE_DESCRIPTION]


## Key

1 certificate

a Optional certificate — If the sub-CA1 is not present, the sub-CA2 is signed by the V2G root CA.

b Direct certification — The use of sub-CA1 is optional.

Optional direct certification — If the sub-CA1 is present, it signs the sub-CA2 certificates.

## 32 

Copied with the permission of ANSI on behalf of ISO in connection with USDOT National Electric Vehicle Infrastructure (NEVI) Formula Program. Copying not permitted. ©ISO. All rights reserved.