[IMAGE_DESCRIPTION]
Clause context:
Caption:
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_83_159_1037_726.jpg
Diagram type: certificate_structure
Normative status: illustrative

Short summary:
Illustrates a complex certificate hierarchy within the ISO 15118-20 framework, showing various CAs, their roles, and the signing relationships between them.

Detailed description:
This diagram depicts a detailed certificate structure example relevant to ISO 15118-20, illustrating the hierarchical relationships among different Certificate Authorities (CAs) and their roles in issuing and signing certificates for various entities involved in EV charging communications. It shows the V2G Root CA, eMSP Root CA, OEM Root CA, and PE private Root CA at the top level, each branching out to subordinate CAs and further down to leaf certificates issued to entities like charge stations, vehicles, provisioning services, and wallboxes. The diagram highlights the OCSP signer certificates responsible for signing OCSP responses, ensuring the validity of other certificates. Arrows indicate the direction of signing authority and trust relationships, while dashed lines suggest trust boundaries or external connections.

Entities:
- V2G RCA w/ EVCC pvt key
- eMSP RCA w/ pvt key
- OEM RCA w/ pvt key
- PE private Root
- V2G Root CA
- eMSP Root CA
- OEM Root CA
- PE Sub CA1
- PE Sub CA2
- OCSP signer cert
- Provisioning service
- EVCC
- SECC
- charge station/point operator
- vehicle
- wallbox
- SalesTariff

Relations:
- V2G Root CA signs certificates for Prov Sub CA1 and vehicle Sub CA1
- eMSP Root CA signs certificates for eMSP Sub CA1 and OEM Sub CA1
- OEM Root CA signs certificates for OEM Sub CA2 and PE Sub CA1
- OCSP signer certs sign OCSP responses for various subordinate CAs and leaf certificates
- Trust boundaries exist between different CA hierarchies and external entities

Protocol elements:
- Certificate Authorities (CAs)
- Private keys associated with CAs
- OCSP signer certificates
- Leaf certificates for SECC, EVCC, provisioning services, vehicles, and wallboxes
- Trust relationships indicated by arrows
- Trust boundaries suggested by dashed lines

Security observations:
- The diagram emphasizes the importance of a well-defined certificate hierarchy for secure EV charging communications
- OCSP signer certificates play a crucial role in validating the status of other certificates
- Separate CA hierarchies for different stakeholders (V2G, eMSP, OEM, PE) ensure compartmentalized trust and security

Attack surface hints:
- Potential vulnerabilities if any CA's private key is compromised
- Risk of man-in-the-middle attacks if OCSP responses are intercepted or tampered with
- External connections (dashed lines) may introduce additional attack vectors

Protocol relevance:
- Understanding this certificate structure is essential for implementing secure authentication and authorization mechanisms in ISO 15118-20
- The diagram helps in designing robust PKI infrastructures for EV charging systems
- It clarifies the roles and responsibilities of different CAs and entities in maintaining the integrity and trustworthiness of the communication protocol

Visible text:
- V2G RCA w/ EVCC pvt key
- eMSP RCA w/ pvt key
- OEM RCA w/ pvt key
- PE private Root
- V2G Root CA
- eMSP Root CA
- OEM Root CA
- PE Sub CA1
- PE Sub CA2
- OCSP signer cert
- signs OCSP response for
- Provisioning service
- EVCC
- SECC
- charge station/point operator
- vehicle
- wallbox
- SalesTariff
[/IMAGE_DESCRIPTION]


## key

SalesTariff is not a certificate. The black arrow does not depict a certificate signing or certificate derivation/origination. SalesTariff is data that is signed by the eMSP using the private key of the eMSP sub-CA2. This is unusual. Mostly data is signed using keys from a leaf certificate, not a CA certificate. To reduced the need for another leaf certificate in the vehicle, SalesTariff is signed by the eMSP using the private key of the eMSP sub-CA2 certificate. Since, in a PnC use case, the EVCC always contains the eMSP sub-CA2 as part of its contract certificate chain, the EVCC always has the associated public key for eMSP sub-CA2 that it can use to verify the signatures on SalesTariff that were applied by the said eMSP. SalesTariff is not signed in EIM.

### Figure H.7 — Example 3 of a certificate structure (no cross signing)

Example 4 as shown in Figure H.8 shows Example 3 certificate structure but with the vehicle certificate chain cross signed by the OEM root CA certificate chain. This allows the SECC to validate the vehicle certificate using the OEM root CA certificate during TLS session setup. The SECC does not need V2G root CA certificate to validate the vehicle certificate.

In this example of cross signing (example 4 as shown in Figure H.8), there are 2 separate vehicle sub-CA2 certificates:

- one that is signed by the OEM root CA certificate chain;

- another that is signed by the V2G root CA certificate chain.

Both of the vehicle sub-CA2 certificates have the same exact public/private key pair.

When an SECC requests the EVCC to send its vehicle certificate for TLS session setup, the SECC provides the list of root CA certificates that it supports. The EVCC provides the appropriate vehicle certificate chain that the SECC can validate using the root CA certificates available to it.