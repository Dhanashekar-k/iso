The certificate chain of an SECC is transmitted to the EVCC and the certificate chain of the EVCC is transmitted to the SECC to enable an authenticity check of the SECC and EVCC before a TLS connection is established (see above: in order to avoid man-in-the-middle attacks).

The certificate chain of a contract certificate is transmitted into the EVCC without a root CA certificate. This limits the transmission to 3 certificates (4 if a cross-certificate is included), but this also means, that the EV cannot verify its own contract certificate.

It should be noted that these examples show certificates not servers. It is possible to run multiple CAs on the same server. It is left to the implementers and the PKI governing policies to decide how best to implement the CAs.

Example 1 as shown in Figure H.5 shows an example certificate structure. In this example, the SECC certificate originates from the V2G root CA certificate chain. All other main actors like the eMSP and the OEM utilize their own root certificates for the leaf certificates like the contract certificate, vehicle certificate, etc. In this example, none of the certificates are cross signed. This means that the SECC needs the OEM root CA certificate to validate the vehicle certificate during TLS session setup.

[IMAGE_DESCRIPTION]
Clause context:
Caption:
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_150_621_1106_1165.jpg
Diagram type: certificate_structure
Normative status: illustrative

Short summary:
Certificate hierarchy illustrating the issuance and validation paths for various entities within the ISO 15118-20 ecosystem.

Detailed description:
The diagram depicts a certificate structure where different Certificate Authorities (CAs) issue certificates for various entities involved in EV charging communications. The V2G Root CA issues certificates for charge stations and provisioning services, while the eMSP Root CA and OEM Root CA issue certificates for contracts, vehicles, and related services. Each CA has its own sub-CAs which further issue leaf certificates. The SECC certificate originates from the V2G root CA, whereas the vehicle certificate comes from the OEM root CA. The diagram also highlights the OCSP signer certificates used for online certificate status checking. This structure ensures secure TLS session setups between the EVCC and SECC.

Entities:
- V2G Root CA
- eMSP Root CA
- OEM Root CA
- PE private Root
- SECC
- EVCC
- charge station/point operator
- provisioning service
- eMSP
- OEM/vehicle manufacturer
- private environment

Relations:
- V2G Root CA issues certificates to charge stations and provisioning services
- eMSP Root CA issues certificates for contracts and EVCC
- OEM Root CA issues certificates for vehicles and EVCC
- OCSP signer certificates sign responses for respective sub-CAs and leaf certificates

Protocol elements:
- certificates
- CAs
- sub-CAs
- leaf certificates
- OCSP signer cert
- TLS session setup
- V2G root CA
- eMSP root CA
- OEM root CA
- SECC certificate
- vehicle certificate
- contract certificate
- provisioning service certificate

Security observations:
- Separate root CAs for different entities enhance security by isolating trust domains
- OCSP signer certificates provide real-time certificate revocation checks
- Cross-signing is not present, requiring each entity to trust the appropriate root CA

Attack surface hints:
- Potential interception points at OCSP responses
- Trust boundary between different root CAs
- Possible compromise of sub-CAs affecting leaf certificates

Protocol relevance:
- Understanding the certificate structure is crucial for implementing secure TLS connections in ISO 15118-20
- The diagram clarifies the roles of different CAs in issuing and validating certificates for various entities
- Knowledge of the certificate hierarchy aids in designing robust PKI policies for EV charging systems

Visible text:
- V2G RCA w/ EVCC pvt_key
- eMSP RCA w/ pvt_key
- SECC RCAw pvt_key
- PE private Root
- V2G Root CA
- eMSP Root CA
- OEM Root CA
- OCSP signer cert
- SECC certificate
- vehicle certificate
- contract certificate
- provisioning service
- SalesTariff
- charge station/point operator
- eMSP
- OEM/vehicle manufacturer
- private environment
- wallbox
[/IMAGE_DESCRIPTION]


## key

1 direct certification

2 optional direct certification

3 OCSP response

4 certificate

5 optional certificate

<div style="text-align: center;">The SalesTariff is not a certificate. The black arrow does not depict a certificate signing or certificate derivation/origination. SalesTariff is data that is signed by the eMSP using the private key of the eMSP sub-CA2. This is unusual. Mostly data is signed using keys from a leaf certificate, not a CA certificate. To reduce the need for another leaf certificate in the vehicle, SalesTariff is signed by the eMSP using the private key of the eMSP sub-CA2 certificate. Since, in a PnC use case, the EVCC always contains the eMSP sub-CA2 as part of its contract certificate chain, the EVCC always has the associated public key for eMSP sub-CA2 that it can use to verify the signatures on salestariff that were applied by the said eMSP. The SalesTariff is not signed in EIM.</div>
