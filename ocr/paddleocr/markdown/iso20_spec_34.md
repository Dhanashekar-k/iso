[IMAGE_DESCRIPTION]
Clause context:
Caption:
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_195_170_1038_1415.jpg
Diagram type: certificate_structure
Normative status: illustrative

Short summary:
Illustration of the certificate chain and OCSP signing process within the ISO 15118-20 framework involving V2G root CA, eMSP RCA, and various sub-CAs.

Detailed description:
This diagram illustrates the hierarchical structure of certificates and the Online Certificate Status Protocol (OCSP) signing process within the ISO 15118-20 standard. It shows the relationship between the V2G root CA, eMSP RCA, and their respective sub-CAs. The V2G root CA issues certificates to the eMSP RCA, which further issues certificates to sub-CAs. These sub-CAs then issue contract certificates to the EVCC. The diagram also highlights how OCSP signer certificates sign responses for each level of the certificate chain, ensuring the validity and status of certificates used in EV charging sessions.

Entities:
- V2G root CA
- eMSP RCA
- eMSP sub CA1
- eMSP sub CA2
- EVCC
- OCSP signer certificate
- Contract certificate
- SalesTariff

Relations:
- V2G root CA issues certificates to eMSP RCA
- eMSP RCA issues certificates to eMSP sub CA1 and eMSP sub CA2
- eMSP sub CA2 issues contract certificates to EVCC
- OCSP signer certificates sign OCSP responses for each level of the certificate chain

Protocol elements:
- V2G root CA
- eMSP RCA
- sub CAs
- OCSP signer certificate
- contract certificate
- certificate issuance
- OCSP response signing

Security observations:
- The diagram emphasizes the importance of a trusted certificate hierarchy for secure EV charging communications.
- OCSP signing ensures real-time validation of certificate status, enhancing security against revoked or compromised certificates.

Attack surface hints:
- Potential interception or tampering of OCSP responses could lead to invalid certificate status information.
- Compromise of any CA's private key could lead to unauthorized certificate issuance.

Protocol relevance:
- Understanding the certificate chain is crucial for establishing trust in EV charging sessions as per ISO 15118-20.
- The OCSP signing process depicted is essential for maintaining up-to-date certificate revocation status, which is vital for secure communication.

Visible text:
- V2G RCA w/ EVCC pvt. key
- V2G root CA
- eMSP RCA w/ pvt. key
- eMSP root CA
- eMSP sub CA1
- eMSP sub CA2
- Contract certificate
- EVCC
- OCSP signer certificate
- signs OCSP response for
- SalesTariff
[/IMAGE_DESCRIPTION]


Key

1 certificate

a Optional certificate — If the sub-CA1 is not present, the sub-CA2 is signed by the V2G root CA.