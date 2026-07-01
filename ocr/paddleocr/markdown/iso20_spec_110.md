507] Upon receipt of a contract certificate, the EVCC shall verify that the 521 bit private key received with the certificate is a valid 521 bit private key for that certificate:

– its value shall be strictly smaller than the order of the base point for secp521r1 curve;

– multiplication of the base point with this value shall generate a key matching the 521 bit public key of the contract certificate.

######### 7.9.2.5.2.3.3 Decryption of 448-bit contract certificate private key for EVCC without TPM 2.0

[V2G20-2508] Upon reception of X448_EncryptedPrivateKey, the receiver (EVCC) shall decrypt the contract certificate private key using the same session key used to decrypt the 521-bit private key in [V2G20-2505] and applying the algorithm AES-GCM-256 according to NIST Special Publication 800-38D. The IV shall be read from the 12 most significant bytes of the X448_EncryptedPrivateKey field. The ciphertext (encrypted private key) shall be read from the 56 bytes after the IV in the X448_EncryptedPrivateKey field. The AAD for this decryption shall be calculated before decryption following [V2G20-2492]. The authentication tag shall be read from the 16 least significant bytes of the X448_EncryptedPrivateKey field.

NOTE 1 See Figure 23 for a pictorial reference of the decryption.

NOTE 2 Refer to Figure 20 for further details of the X448\_EncryptedPrivateKey structure.

NOTE 3 Refer to 7.9.2.5.2.3.2 for further details of 521 bit contract certificate private key decryption.

[IMAGE_DESCRIPTION]
Clause context: 7.9.2.5.2.3.3 Decryption of 448-bit contract certificate private key for EVCC without TPM 2.0
Caption: Figure 23 — 448 bit contract certificate private key decryption overview
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_148_819_1105_1449.jpg
Diagram type: cryptographic_data_structure
Normative status: normative

Short summary:
Overview of decrypting a 448-bit contract certificate private key using AES-GCM-256 for EVCC without TPM 2.0.

Detailed description:
This diagram illustrates the process of decrypting a 448-bit contract certificate private key within the context of ISO 15118-20, specifically for an EVCC (Electric Vehicle Communication Controller) lacking TPM 2.0 support. It shows the encrypted private key's structure, including IV, ciphertext, and associated metadata like PCID and SKI. These components are decrypted using AES-GCM-256 along with an AAD calculated by the EVCC, resulting in the original contract certificate private key.

Entities:
- EVCC
- Contract certificate private key
- AES-GCM-256 decryption

Relations:
- IV, ciphertext, PCID, SKI, and Tag feed into AES-GCM-256 decryption
- EVCC-calculated AAD is used alongside other inputs for decryption

Protocol elements:
- encrypted448bitPrivateKeyType
- IV
- Ciphertext
- PCID
- SKI
- Tag
- AES-GCM-256
- Contract certificate private key
- AAD

Security observations:
- The use of AES-GCM-256 ensures confidentiality and integrity during decryption
- The IV and AAD play critical roles in the decryption process, impacting security

Attack surface hints:
- Potential vulnerabilities if the IV or AAD are compromised
- External dependencies on the EVCC for correct AAD calculation

Protocol relevance:
- This decryption process is crucial for secure handling of contract certificate private keys in EVCCs
- Understanding this flow is essential for implementing ISO 15118-20 compliant EV charging systems without TPM 2.0.

Visible text:
- encrypted448bitPrivateKeyType
- IV
- Ciphertext (encrypted private key)
- PCID
- SKI
- Tag
- 96 bits (12B)
- 448 bits (56B)
- 272 bits (34B)
- 128 bits (16B)
- AES-GCM-256 decryption
- Contract certificate private key
- 448 bits
- EVCC calculated AAD
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 23 — 448 bit contract certificate private key decryption overview</div>
