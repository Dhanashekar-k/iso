[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure H.4 — Example of unilateral cross certification at sub CA level
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_286_168_973_668.jpg
Diagram type: certificate_structure
Normative status: illustrative

Short summary:
Illustration of unilateral cross-certification between two root CAs at the sub-CA level within the ISO 15118-20 framework.

Detailed description:
The diagram depicts a unilateral cross-certification scenario where V2G1 Root CA issues a certificate to V2G2 SubCA2'. This enables SECCs under V2G2's hierarchy to validate certificates issued by V2G1's SubCA2' without needing direct trust in V2G1 Root CA. The structure shows how cross-certification reduces the number of trust anchors required for certificate validation among different entities in the EV charging ecosystem.

Entities:
- V2G1 Root CA
- V2G2 Root CA
- V2G1 SubCA2
- V2G1 SubCA2'
- V2G2 SubCA2
- V2G2 SubCA2'
- SECC leaf cert

Relations:
- V2G1 Root CA issues certificate to V2G1 SubCA2
- V2G1 Root CA issues certificate to V2G1 SubCA2'
- V2G2 Root CA issues certificate to V2G2 SubCA2
- V2G2 Root CA issues certificate to V2G2 SubCA2'
- V2G1 Root CA unilaterally cross-certifies V2G2 SubCA2'
- V2G1 SubCA2 issues SECC leaf cert
- V2G1 SubCA2' issues SECC leaf cert
- V2G2 SubCA2 issues SECC leaf cert
- V2G2 SubCA2' issues SECC leaf cert

Protocol elements:
- Root CA
- Sub CA
- SECC leaf cert
- cross-certification
- certificate chain
- trust anchor

Security observations:
- Cross-certification reduces the number of trust anchors needed for certificate validation.
- Unilateral cross-certification implies a directed trust relationship from V2G1 Root CA to V2G2 SubCA2'.

Attack surface hints:
- Potential for misissuance if V2G1 Root CA improperly cross-certifies V2G2 SubCA2'.
- Trust boundary between V2G1 and V2G2 hierarchies may introduce vulnerabilities if not properly managed.

Protocol relevance:
- This figure is crucial for understanding how cross-certification simplifies certificate validation processes in ISO 15118-20.
- It highlights the importance of trust anchor management in secure EV charging communications.

Visible text:
- V2G1 Root CA
- V2G2 Root CA
- V2G1 SubCA2
- V2G1 SubCA2'
- V2G2 SubCA2
- V2G2 SubCA2'
- SECC leaf cert
- 1
- 2
- 3
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure H.4 — Example of unilateral cross certification at sub CA level</div>


##### H.1.5.3 Advantages of cross certification

The advantage of cross-certification is that it allows reduction of trust anchors needed in the entities that need to validate the certificate chains of other entities. For example:

– an EV holding only one V2G root CA certificate could essentially charge at any EVSE regardless of the V2G root CA used for the generation of SECC's leaf if the V2G root CA (or any SubCA) of the SECC certificate is cross-signed by the V2G root CA certificate held by the EVCC;

– an EVSE holding only V2G root CA certificates could accept any EVs regardless of the OEM root CA certificates used for the generation of the EV's vehicle certificate if the EV's vehicle certificate is cross-signed by a V2G root CA whose V2G root CA certificate is held by the SECC.

##### H.1.5.4 Disadvantages of cross certification

While cross certification helps for flexible management of trust relationships, organizations need to be aware of the following issues regarding cross certificates.

If organization A cross certifies organization B's certificate(s), the security level of B's PKI will be affected by A as PKI-B should fulfill the required security levels of PKI-A because the validator that trusts A will go through the certificates of PKI-B having an illusion that these certificates are issued by PKI-A. If the certificate chain of PKI-B is compromised, and hence should not be trusted, the validator (e.g. EV) that trusts PKI-A can falsely trust the chain because the chain is apparently signed by the PKI-A. Therefore, before cross-certification, A makes sure B's PKI policy is compatible with A's PKI. This requirement may complicate the policy management of the PKIs involving cross-certification.