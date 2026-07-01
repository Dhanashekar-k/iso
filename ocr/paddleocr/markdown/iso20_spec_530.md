In some cases that would mean EVCC providing the vehicle sub-CA2 certificate signed by OEM root CA certificate chain while in others it would provide the vehicle sub-CA2 certificate signed by V2G root CA certificate chain.

Similarly, each of those vehicle sub-CA2 certificate may refer to the same exact OCSP server though the OCSP server certificate used in each case will be signed by the appropriate root CA certificate.

It should be noted that there are other examples and methodologies for cross signing. Refer to H.1.5 and its subclauses for further details and examples of cross signing.

[IMAGE_DESCRIPTION]
Clause context:
Caption: SalesTariff is not a certificate. The black arrow does not depict a certificate signing or certificate derivation/origination. SalesTariff is data that is signed by the eMSP using the private key of the eMSP sub-CA2. This is unusual. Mostly data is signed using keys from a leaf certificate, not a CA certificate. To reduced the need for another leaf certificate in the vehicle, SalesTariff is signed by the eMSP using the private key of the eMSP sub-CA2 certificate. Since, in a PnC use case, the EVCC always contains the eMSP sub-CA2 as part of its contract certificate chain, the EVCC always has the associated public key for eMSP sub-CA2 that it can use to verify the signatures on SalesTariff that were applied by the said eMSP. SalesTariff is not signed in EIM. | Figure H.8 — Example 4 of a certificate structure with cross signing
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_150_418_1107_968.jpg
Diagram type: certificate_structure
Normative status: illustrative

Short summary:
Illustration of a complex certificate structure involving multiple CAs and cross-signing in the context of ISO 15118-20, highlighting the unique signing of SalesTariff by the eMSP sub-CA2.

Detailed description:
The diagram depicts a detailed certificate structure within the ISO 15118-20 framework, showing various Certificate Authorities (CAs) and their roles in issuing and cross-signing certificates. It illustrates the relationship between different entities such as the V2G Root CA, eMSP Root CA, OEM Root CA, and PE Root CA, along with their respective sub-CAs. The diagram emphasizes the unique scenario where SalesTariff is signed by the eMSP sub-CA2, which is unusual as it typically involves a leaf certificate. The structure also highlights the OCSP signer certificates and their roles in signing OCSP responses for various certificates. The cross-signing example demonstrates how vehicle sub-CA2 certificates can be signed by both the OEM root CA and V2G root CA chains, sharing the same public/private key pair.

Entities:
- V2G Root CA
- eMSP Root CA
- OEM Root CA
- PE Root CA
- OCSP signer cert
- Prov Sub CA1
- Prov Sub CA2
- vehicle Sub CA1
- vehicle Sub CA2
- eMSP Sub CA1
- eMSP Sub CA2
- OEM Sub CA1
- OEM Sub CA2
- PE Sub CA1
- PE Sub CA2
- SECC certificate
- CPS certificate
- vehicle certificate
- contract certificate
- OEM prov. certificate
- PE certificate
- SalesTariff

Relations:
- V2G Root CA signs Prov Sub CA1 and vehicle Sub CA1
- eMSP Root CA signs eMSP Sub CA1 and eMSP Sub CA2
- OEM Root CA signs OEM Sub CA1 and OEM Sub CA2
- PE Root CA signs PE Sub CA1 and PE Sub CA2
- Cross-signing between vehicle Sub CA2 and eMSP Sub CA2
- SalesTariff is signed by eMSP sub-CA2

Protocol elements:
- V2G Root CA
- eMSP Root CA
- OEM Root CA
- PE Root CA
- OCSP
- sub-CA
- leaf certificate
- SalesTariff
- private key
- public key
- certificate chain
- cross-signing

Security observations:
- SalesTariff is signed by the eMSP sub-CA2, which is atypical and requires the EVCC to have the eMSP sub-CA2's public key for verification
- Cross-signing allows for flexibility in certificate validation paths but increases complexity
- OCSP signer certificates play a crucial role in providing real-time certificate status information

Attack surface hints:
- Potential vulnerabilities in the OCSP infrastructure could impact certificate revocation checks
- The unique signing of SalesTariff by eMSP sub-CA2 introduces a specific trust boundary that needs careful management
- Cross-signed certificates may present additional attack vectors if not properly managed

Protocol relevance:
- Understanding the certificate structure is essential for secure EV charging communications as per ISO 15118-20
- The unique signing of SalesTariff by eMSP sub-CA2 is critical for PnC use cases and impacts the certificate validation process
- Cross-signing examples provide insights into flexible certificate management strategies within the EV ecosystem

Visible text:
- V2G RCA w/ EVCC pvt_key
- eMSP RCA w/ pvt_key
- SECC CPS W pvt_key
- OEM RCA w/ pvt_key
- PE private Root
- SalesTariff
- signs OCSP response for
- OCSP signer cert
- vehicle certificate
- provisioning service
- EVCC
- charge station/point operator
- OE/vehicle manufacturer
- eMSP
- private environment
- wallbox
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">SalesTariff is not a certificate. The black arrow does not depict a certificate signing or certificate derivation/origination. SalesTariff is data that is signed by the eMSP using the private key of the eMSP sub-CA2. This is unusual. Mostly data is signed using keys from a leaf certificate, not a CA certificate. To reduced the need for another leaf certificate in the vehicle, SalesTariff is signed by the eMSP using the private key of the eMSP sub-CA2 certificate. Since, in a PnC use case, the EVCC always contains the eMSP sub-CA2 as part of its contract certificate chain, the EVCC always has the associated public key for eMSP sub-CA2 that it can use to verify the signatures on SalesTariff that were applied by the said eMSP. SalesTariff is not signed in EIM.</div>


<div style="text-align: center;">Figure H.8 — Example 4 of a certificate structure with cross signing</div>


Example 4 in Figure H.8 shows two separate vehicle sub-CA2 certificates; one is signed by the OEM root CA certificate chain while the other is signed by the V2G root CA certificate chain. Both of them have the same exact public/private key pair.