[IMAGE_DESCRIPTION]
Clause context:
Caption: Key | Figure H.1 — Example of mutual cross certification at root level
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_284_168_974_668.jpg
Diagram type: certificate_structure
Normative status: illustrative

Short summary:
Illustrates mutual cross-certification between V2G1 and V2G2 root CAs and their respective sub-CAs and SECC leaf certificates.

Detailed description:
The diagram depicts a certificate hierarchy showing mutual cross-certification at the root level between two different V2G Root Certification Authorities (V2G1 Root CA and V2G2 Root CA). Each root CA issues certificates to its own sub-CAs (V2G1 SubCA2, V2G1 SubCA2', V2G2 SubCA2, V2G2 SubCA2'), which in turn issue SECC leaf certificates. Arrows indicate the direction of certification issuance and cross-certification between the root CAs.

Entities:
- V2G1 Root CA
- V2G2 Root CA
- V2G1 SubCA2
- V2G1 SubCA2'
- V2G2 SubCA2
- V2G2 SubCA2'
- SECC leaf cert

Relations:
- V2G1 Root CA issues certificates to V2G1 SubCA2 and V2G1 SubCA2'
- V2G2 Root CA issues certificates to V2G2 SubCA2 and V2G2 SubCA2'
- V2G1 Root CA and V2G2 Root CA mutually cross-certify each other
- SubCAs issue SECC leaf certificates

Protocol elements:
- Root CA
- SubCA
- SECC leaf cert
- cross-certification
- certification issuance

Security observations:
- Mutual cross-certification establishes trust between different V2G root CAs
- SECC leaf certificates derive their trust from the hierarchical certification path

Attack surface hints:
- Potential for attacks on the root CAs could compromise the entire certification chain
- Cross-certification introduces additional trust dependencies

Protocol relevance:
- This figure is crucial for understanding how different V2G root CAs establish trust through cross-certification
- It highlights the importance of a secure and trusted certificate hierarchy in ISO 15118-20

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


<div style="text-align: center;">Key</div>


y

1 certificate

2 direct certification

3 cross certification

<div style="text-align: center;">Figure H.1 — Example of mutual cross certification at root level</div>


[IMAGE_DESCRIPTION]
Clause context:
Caption: Key | Figure H.1 — Example of mutual cross certification at root level | Key
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_288_892_972_1394.jpg
Diagram type: certificate_structure
Normative status: illustrative

Short summary:
Illustrates mutual cross-certification between two root CAs (V2G1 Root CA and V2G2 Root CA) and their respective SubCAs and SECC leaf certificates.

Detailed description:
The diagram depicts a certificate hierarchy showing mutual cross-certification at the root level between two distinct Certificate Authorities (CAs): V2G1 Root CA and V2G2 Root CA. Each root CA issues certificates to its own SubCAs (V2G1 SubCA2 and V2G2 SubCA2), which in turn issue SECC leaf certificates. Additionally, there are cross-certifications between the root CAs and each other's SubCAs, as indicated by the numbered arrows. This structure supports interoperability and trust establishment within the ISO 15118-20 framework for EV charging systems.

Entities:
- V2G1 Root CA
- V2G2 Root CA
- V2G1 SubCA2
- V2G1 SubCA2'
- V2G2 SubCA2
- V2G2 SubCA2'
- SECC leaf cert

Relations:
- V2G1 Root CA issues certificates to V2G1 SubCA2 and V2G1 SubCA2'
- V2G2 Root CA issues certificates to V2G2 SubCA2 and V2G2 SubCA2'
- V2G1 SubCA2 and V2G1 SubCA2' issue SECC leaf certificates
- V2G2 SubCA2 and V2G2 SubCA2' issue SECC leaf certificates
- Cross-certification between V2G1 Root CA and V2G2 SubCA2/SubCA2'
- Cross-certification between V2G2 Root CA and V2G1 SubCA2/SubCA2'

Protocol elements:
- Root CA
- SubCA
- SECC leaf cert
- cross-certification
- certificate hierarchy

Security observations:
- Mutual cross-certification enhances trust between different CA hierarchies
- SECC leaf certificates are issued by SubCAs, ensuring a layered security approach
- The structure supports secure and interoperable communication in EV charging systems

Attack surface hints:
- Potential for attacks on the root CAs could compromise the entire certificate hierarchy
- Interception or tampering with cross-certification processes could lead to trust issues
- SECC leaf certificates are critical points for securing individual charging sessions

Protocol relevance:
- This figure is crucial for understanding how trust is established across different CA domains in ISO 15118-20
- It highlights the importance of a robust certificate infrastructure for secure EV charging communications
- The cross-certification process ensures interoperability between different charging networks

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


<div style="text-align: center;">Key</div>


1 certificate

2 direct certification

3 cross certification

<div style="text-align: center;">Figure H.2 — Example of mutual cross certification at sub CA level</div>


Copied with the permission of ANSI on behalf of ISO in connection with USDOT National Electric Vehicle Infrastructure (NEVI) Formula Program. Copying not permitted. ©ISO. All rights reserved.