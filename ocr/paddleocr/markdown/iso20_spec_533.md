The vehicle certificate as shown above in Figure H.5, Figure H.6, Figure H.7, Figure H.8 and Figure H.9, could be derived or generated from the same sub-CAs used to derive or generate OEM provisioning certificate. It is left up to the discretion of the OEM (EV manufacturer) whether to use separate sub-CAs for vehicle certificate and OEM provisioning certificate or not.

All OCSP signer certificates can be directly signed by the root certificate. This means that a single OCSP certificate signed by the V2G root CA certificate can be used to sign OCSP responses for CSO sub-CA1 certificate, CSO sub-CA2 certificate and SECC certificate. This also means that, regardless of the Figure H.5 depicting the need for separate OCSP certificates and servers, a single OCSP server can provide OCSP responses for CSO sub-CA1 certificate, CSO sub-CA2 certificate and SECC certificate.

The same methodology also applies to the certificates maintained by the OEM (EV manufacturer). A single OCSP certificate signed by the OEM root CA certificate (and cross-signed by the V2G root CA certificate) can be used to sign OCSP responses for OEM sub-CA1 certificate, vehicle sub-CA1 certificate, OEM sub-CA2 certificate, vehicle sub-CA2 certificate, OEM provisioning certificate and vehicle certificate. This also means that, regardless of the Figure H.5 depicting the need for separate OCSP certificates and servers, a single OCSP server can provide OCSP responses for OEM sub-CA1 certificate, vehicle sub-CA1 certificate, OEM sub-CA2 certificate, vehicle sub-CA2 certificate, OEM provisioning certificate and vehicle certificate.

Additionally sub-CA1 for all certificate chains could be bypassed. Similarly, sub-CA2 for private environments is optional.

Figure H.10 below depicts an alternative (simplified) certificate structure resulting from the comments above.

[IMAGE_DESCRIPTION]
Clause context:
Caption:
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_76_791_1047_1304.jpg
Diagram type: certificate_structure
Normative status: illustrative

Short summary:
Alternative simplified certificate hierarchy for ISO 15118-20, showing root CAs, sub-CAs, and leaf certificates for various entities.

Detailed description:
This diagram illustrates an alternative simplified certificate structure within the ISO 15118-20 framework. It shows three main root CAs: V2G Root CA, eMSP Root CA, and OEM Root CA. Each root CA issues certificates to sub-CAs which further issue leaf certificates to entities like SECC, CPS, EVCC, and others. The diagram highlights the signing relationships and OCSP responses between different levels of the certificate chain. It also indicates the roles of charge station operators, eMSPs, OE/vehicle manufacturers, and private environments in the certificate issuance process.

Entities:
- V2G Root CA
- eMSP Root CA
- OEM Root CA
- CPO Sub CA2
- Prov Sub CA2
- eMSP Sub CA2
- OCSP signer cert
- SECC certificate
- CPS leaf certificate
- contract certificate
- vehicle certificate
- OEM prov. certificate
- PE certificate
- SalesTariff

Relations:
- V2G Root CA signs CPO Sub CA2 and Prov Sub CA2
- eMSP Root CA signs eMSP Sub CA2
- OEM Root CA signs vehicle Sub CA2 and OEM Sub CA2
- Sub-CAs sign respective leaf certificates
- OCSP signer cert signs OCSP responses for leaf certificates

Protocol elements:
- V2G RCA
- eMSP RCA
- OEM RCA
- OCSP
- leaf certificates
- sub-CAs
- root CAs
- signing relationships
- certificate chains

Security observations:
- Root CAs act as trust anchors for the certificate hierarchy
- Sub-CAs provide flexibility in issuing certificates for specific roles
- OCSP ensures revocation status checking for certificates
- Private environment has its own certificate structure

Attack surface hints:
- Potential compromise of root CAs could affect entire certificate chain
- Sub-CAs introduce additional points of failure if not properly secured
- OCSP infrastructure must be protected against attacks affecting revocation checks

Protocol relevance:
- This certificate structure is crucial for establishing trust in the ISO 15118-20 protocol
- It enables secure communication between EVCC and SECC through verified identities
- Understanding the certificate hierarchy helps in implementing proper cybersecurity measures

Visible text:
- V2G Root CA
- eMSP Root CA
- OEM Root CA
- CPO Sub CA2
- Prov Sub CA2
- eMSP Sub CA2
- OCSP signer cert
- SECC certificate
- CPS leaf certificate
- contract certificate
- vehicle certificate
- OEM prov. certificate
- PE certificate
- SalesTariff
- charge station/point operator
- eMSP
- OE/vehicle manufacturer
- private environment
[/IMAGE_DESCRIPTION]
