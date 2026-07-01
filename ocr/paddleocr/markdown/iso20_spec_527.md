### Figure H.5 — Example 1 of the certificate structure (no cross signing)

Example 2 as shown in Figure H.6 shows example 1 of the certificate structure but with the vehicle certificate chain cross signed by the V2G root CA certificate. This allows the SECC to validate the vehicle certificate using the V2G root CA certificate during TLS session setup. The SECC does not need OEM root CA certificate to validate the vehicle certificate.

In this example of cross signing (example 2 as shown in Figure H.6, there are 2 separate vehicle sub-CA1 certificates:

— one that is signed by the OEM root CA certificate;

- another that is signed by the V2G root CA certificate.

Both of the vehicle sub-CA1 certificates have the same exact public/private key pair.

When an SECC requests the EVCC to send its vehicle certificate for TLS session setup, the SECC provides the list of root CA certificates that it supports. The EVCC provides the appropriate vehicle certificate chain that the SECC can validate using the root CA certificates available to it.

In some cases that would mean EVCC providing the vehicle sub-CA1 certificate signed by OEM root CA certificate while in others it would provide the vehicle sub-CA1 certificate signed by V2G root CA certificate.

Similarly, each of those vehicle sub-CA1 certificates may refer to the same exact OCSP server though the OCSP server certificate used in each case will be signed by the appropriate root CA certificate.

It should be noted that there are other examples and methodologies for cross signing. Refer to H.1.5 and its subclauses for further details and examples of cross signing.

[IMAGE_DESCRIPTION]
Clause context: Figure H.5 — Example 1 of the certificate structure (no cross signing)
Caption:
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_80_883_1038_1439.jpg
Diagram type: certificate_structure
Normative status: illustrative

Short summary:
Illustrates the certificate hierarchy and trust relationships within the ISO 15118-20 framework, showing how various entities obtain their certificates and sign OCSP responses.

Detailed description:
This diagram depicts the certificate structure in ISO 15118-20, focusing on the issuance and trust chain of certificates for different entities involved in EV charging. It shows the root CAs (V2G Root CA, eMSP Root CA, OEM Root CA) issuing certificates to subordinate CAs, which then issue certificates to leaf entities like SECCs, EVCCs, provisioning services, and private environments. Each entity's certificate is linked to an OCSP signer certificate responsible for signing OCSP responses. The trust boundaries and roles of each entity in the certificate hierarchy are clearly defined, emphasizing the importance of proper certificate management and OCSP validation in secure EV charging communications.

Entities:
- V2G Root CA
- eMSP Root CA
- OEM Root CA
- CPO Sub CA1
- Prov Sub CA1
- eMSP Sub CA1
- vehicle Sub CA1
- OEM Sub CA1
- PE private Root
- SECC
- EVCC
- Provisioning Service
- charge station/point operator
- eMSP
- OE/vehicle manufacturer
- private environment

Relations:
- V2G Root CA issues certificates to CPO Sub CA1 and Prov Sub CA1
- eMSP Root CA issues certificates to eMSP Sub CA1 and eMSP Sub CA2
- OEM Root CA issues certificates to vehicle Sub CA1 and vehicle Sub CA2
- Subordinate CAs issue certificates to leaf entities like SECC, EVCC, Provisioning Service, and private environment
- Each leaf entity has an associated OCSP signer certificate that signs OCSP responses for its respective certificate

Protocol elements:
- V2G Root CA
- eMSP Root CA
- OEM Root CA
- OCSP signer cert
- OCSP response
- SECC certificate
- Provisioning Service certificate
- EVCC certificate
- contract certificate
- SalesTariff

Security observations:
- The diagram highlights the importance of a well-defined certificate hierarchy for maintaining trust in EV charging communications
- OCSP signer certificates play a crucial role in validating the status of issued certificates through OCSP responses
- Trust boundaries are established between different root CAs and their subordinate CAs, ensuring separation of responsibilities

Attack surface hints:
- Potential attacks could target the OCSP signer certificates to manipulate OCSP responses and compromise certificate validation
- Compromise of any root CA or subordinate CA could lead to unauthorized issuance of certificates, impacting the entire trust chain
- Leaf entities like SECCs and EVCCs could be targeted if their certificates are not properly managed or validated

Protocol relevance:
- Understanding the certificate structure is essential for implementing secure EV charging sessions according to ISO 15118-20
- The trust relationships depicted help ensure the integrity and authenticity of messages exchanged between EVCC and SECC
- Proper management of OCSP signer certificates and responses is critical for real-time certificate status validation during charging sessions

Visible text:
- V2G RCA w/ SECC EVCC pvt key
- eMSP RCA w/ pvt key
- OEM RCA CPSw pvt key
- V2G Root CA
- eMSP Root CA
- OEM Root CA
- CPO Sub CA1
- Prov Sub CA1
- eMSP Sub CA1
- vehicle Sub CA1
- OEM Sub CA1
- PE private Root
- PESub CA1
- PESub CA2
- OCSP signer cert
- signs OCSP response for
- SECC certificate
- Provisioning Service
- charge station/point operator
- eMSP
- OE/vehicle manufacturer
- private environment
- SalesTariff
[/IMAGE_DESCRIPTION]


## Key

1 direct certification

2 cross certification

3 optional direct certification

## 522 

Copied with the permission of ANSI on behalf of ISO in connection with USDOT National Electric Vehicle Infrastructure (NEVI) Formula Program. Copying not permitted. ©ISO. All rights reserved.