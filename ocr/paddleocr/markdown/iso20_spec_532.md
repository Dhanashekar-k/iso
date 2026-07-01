[IMAGE_DESCRIPTION]
Clause context:
Caption: SalesTariff is not a certificate. The black arrow does not depict a certificate signing or certificate derivation/origination. SalesTariff is data that is signed by the eMSP using the private key of the eMSP sub-CA2. This is unusual. Mostly data is signed using keys from a leaf certificate, not a CA certificate. To reduced the need for another leaf certificate in the vehicle, SalesTariff is signed by the eMSP using the private key of the eMSP sub-CA2 certificate. Since, in a PnC use case, the EVCC always contains the eMSP sub-CA2 as part of its contract certificate chain, the EVCC always has the associated public key for eMSP sub-CA2 that it can use to verify the signatures on SalesTariff that were applied by the said eMSP. SalesTariff is not signed in EIM.
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_153_161_1106_717.jpg
Diagram type: certificate_structure
Normative status: illustrative

Short summary:
Illustration of the certificate hierarchy and signing relationships within the ISO 15118-20 framework, including various CAs, leaf certificates, and the unique signing of SalesTariff.

Detailed description:
This diagram illustrates the complex certificate infrastructure supporting ISO 15118-20 communications, showing how different Root CAs issue certificates to Sub CAs, which in turn issue leaf certificates to entities like the SECC, EVCC, and provisioning services. It highlights the signing relationships between CAs and their respective certificates, including the unusual case where SalesTariff is signed by the eMSP using the private key of the eMSP sub-CA2, rather than a leaf certificate. The diagram also shows the roles of OCSP signer certificates in providing revocation information.

Entities:
- V2G RCA
- eMSP RCA
- OEM RCA
- PE private Root
- V2G Root CA
- eMSP Root CA
- OEM Root CA
- CPO Sub CA1
- Prov Sub CA1
- vehicle Sub CA1
- OCSP signer cert
- CPO Sub CA2
- Prov Sub CA2
- vehicle Sub CA2
- SECC
- provisioning service
- EVCC
- OE/vehicle manufacturer
- SalesTariff

Relations:
- V2G RCA issues certificates to V2G Root CA
- eMSP RCA issues certificates to eMSP Root CA
- OEM RCA issues certificates to OEM Root CA
- PE private Root issues certificates to PE Sub CA1 and PE Sub CA2
- Various Sub CAs issue leaf certificates to SECC, provisioning service, and EVCC
- OCSP signer certs sign OCSP responses for various certificates
- SalesTariff is signed by eMSP using eMSP sub-CA2's private key

Protocol elements:
- TLS
- V2GTP
- EVCC
- SECC
- SA
- certificates
- private keys
- OCSP responses
- sub-CAs
- leaf certificates
- SalesTariff
- eMSP sub-CA2

Security observations:
- The use of eMSP sub-CA2's private key to sign SalesTariff reduces the need for additional leaf certificates but requires careful management of the sub-CA2's private key.
- OCSP signer certificates play a critical role in providing real-time revocation status of other certificates.

Attack surface hints:
- Potential compromise of any CA's private key could lead to widespread forgery of certificates.
- The unique signing of SalesTariff by eMSP sub-CA2 introduces a specific attack vector related to the management and protection of the sub-CA2's private key.

Protocol relevance:
- Understanding the certificate hierarchy is crucial for establishing trust in the ISO 15118-20 protocol.
- The signing of SalesTariff by eMSP sub-CA2 demonstrates a practical approach to reducing certificate complexity while maintaining security.
- Proper management of OCSP signer certificates ensures the integrity and revocation status of all issued certificates.

Visible text:
- V2G RCA w/ EVCC pvt. key
- eMSP RCA w/ pvt. key
- OEM RCA CPSw pvt. key
- PEprivate Root
- V2G Root CA
- eMSP Root CA
- OEM Root CA
- CPO Sub CA1
- Prov Sub CA1
- vehicle Sub CA1
- OCSP signer cert
- CPO Sub CA2
- Prov Sub CA2
- vehicle Sub CA2
- SECC
- provisioning service
- EVCC
- OE/vehicle manufacturer
- SalesTariff
- PE Sub CA1
- PE Sub CA2
- PE certificate
- wallbox
- private environment
- charge station/point operator
- signs OCSP response for
- signs
- contract certificate
- OEM prov. certificate
- vehicle
[/IMAGE_DESCRIPTION]


## Key

1 direct certification

2 cross certification

3 optional direct certification

4 OCSP response

5 certificate

6 optional certificate

<div style="text-align: center;">SalesTariff is not a certificate. The black arrow does not depict a certificate signing or certificate derivation/origination. SalesTariff is data that is signed by the eMSP using the private key of the eMSP sub-CA2. This is unusual. Mostly data is signed using keys from a leaf certificate, not a CA certificate. To reduced the need for another leaf certificate in the vehicle, SalesTariff is signed by the eMSP using the private key of the eMSP sub-CA2 certificate. Since, in a PnC use case, the EVCC always contains the eMSP sub-CA2 as part of its contract certificate chain, the EVCC always has the associated public key for eMSP sub-CA2 that it can use to verify the signatures on SalesTariff that were applied by the said eMSP. SalesTariff is not signed in EIM.</div>


### Figure H.9 — Example 5 of a certificate structure with cross signing

Example 5 in Figure H.9 shows two separate vehicle sub-CA2 certificates; one is signed by the OEM root CA certificate while the other is signed by the V2G root CA certificate chain. Both of them have the same exact public/private key pair.

When a SECC requests the EVCC to send its vehicle certificate for TLS session setup, the SECC provides the lists of root CA certificate that it supports. The EVCC provides the appropriate vehicle certificate chain that the SECC can validate using the root CA certificates available to it.

In some cases that would mean EVCC providing the vehicle sub-CA2 certificate signed by OEM root CA certificate while in others it would provide the vehicle sub-CA2 certificate signed by V2G root CA certificate.

Any sub-CA used to derive/generate vehicle certificate should be signed/cross-signed by a V2G root CA certificate. This ensures that the SECC will be able to verify the vehicle certificate even if it does not have the OEM root CA certificate.