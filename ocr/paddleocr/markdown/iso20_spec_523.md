Figure H.2 provides an example of how to simply cross certify a few of the sub-CAs. This can allow those who want the benefit of cross-certification to take advantage of cross-certification while allowing those who do not wish to take on the additional risks associated with the cross-certification to continue without those risks.

##### H.1.5.2 Unilateral cross certification

The same example and argument provided at the beginning of H.1.5 can be flipped and applied to SECC as well. For a V2G session to be established, the SECC should be able to validate the EV's vehicle certificate, which is issued under a particular OEM root CA. If the SECC does not hold the corresponding OEM root CA certificate, a secure channel cannot be established between the SECC and the EVCC. However, the SECC manufacturer/operator cannot anticipate all the EVs that might visit the EVSE, and even so, an SECC may not be able to store all the necessary OEM root CA certificates. In this context, the cross certification of OEM root CA by the V2G root CA can ease the management of trust anchor. For example, if an OEM root CA is cross signed by the German V2G root CA, an SECC that does not have the OEM root CA certificate but does have German V2G root CA certificate, can validate the EV's vehicle certificate chain issued under the OEM root CA and charge the EV.

In this example, although German V2G root CA cross-certifies the OEM root CA, the OEM root CA does not cross-certify the German V2G root CA. Since the trust relationship is only extended in one direction, this is an example of unilateral cross-certification.

Examples of unilateral cross certification can be seen in Figure H.3 and Figure H.4.

[IMAGE_DESCRIPTION]
Clause context: H.1.5.2 Unilateral cross certification
Caption: Figure H.3 — Example of unilateral cross certification at root CA level
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_216_775_905_1274.jpg
Diagram type: certificate_structure
Normative status: illustrative

Short summary:
Illustration of unilateral cross-certification between two V2G root CAs (V2G1 and V2G2) showing trust extension in one direction.

Detailed description:
The diagram depicts an example of unilateral cross-certification within the ISO 15118-20 framework, specifically focusing on the interaction between two root Certificate Authorities (CAs): V2G1 Root CA and V2G2 Root CA. V2G1 Root CA unilaterally cross-certifies V2G2 Root CA, extending its trust relationship only in one direction. This is demonstrated through the issuance of certificates from V2G2 SubCA2 and V2G2 SubCA2' to SECC leaf certificates, which are trusted by V2G1 Root CA but not vice versa. The trust relationship is visually represented by arrows indicating the flow of certification and trust.

Entities:
- V2G1 Root CA
- V2G2 Root CA
- V2G1 SubCA2
- V2G1 SubCA2'
- V2G2 SubCA2
- V2G2 SubCA2'
- SECC leaf cert

Relations:
- V2G1 Root CA cross-certifies V2G2 Root CA
- V2G2 Root CA issues certificates to V2G2 SubCA2 and V2G2 SubCA2'
- V2G2 SubCA2 and V2G2 SubCA2' issue SECC leaf certificates
- Trust relationship extends from V2G1 Root CA to V2G2 Root CA but not the reverse

Protocol elements:
- Root CA
- SubCA
- SECC leaf cert
- cross-certification
- unilateral trust relationship

Security observations:
- Unilateral cross-certification limits the scope of trust, potentially impacting interoperability.
- SECC leaf certificates issued under V2G2 SubCA2 and V2G2 SubCA2' are trusted by V2G1 Root CA, enhancing security within this trust boundary.

Attack surface hints:
- Potential for trust exploitation if V2G2 Root CA is compromised, affecting V2G1 Root CA's trust domain.
- SECC leaf certificates may become vulnerable if the unilateral trust relationship is not properly managed.

Protocol relevance:
- This figure is crucial for understanding how trust relationships are established and managed in ISO 15118-20, particularly in scenarios involving multiple CAs.
- It highlights the importance of unilateral cross-certification in maintaining secure and controlled trust boundaries within EV charging systems.

Visible text:
- V2G1 Root CA
- V2G2 Root CA
- V2G1 SubCA2
- V2G1 SubCA2'
- V2G2 SubCA2
- V2G2 SubCA2'
- SECC leaf cert
[/IMAGE_DESCRIPTION]


3 cross certification

<div style="text-align: center;">Figure H.3 — Example of unilateral cross certification at root CA level</div>
