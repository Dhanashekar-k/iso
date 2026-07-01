[V2G20-2505]

Upon reception of SECP521_EncryptedPrivateKey, the receiver (EVCC) shall decrypt the contract certificate private key using the session key derived in the ECDHE protocol (see 7.9.2.5.4) and applying the algorithm AES-GCM-256 according to NIST Special Publication 800-38D. The IV shall be read from the 12 most significant bytes of the SECP521_EncryptedPrivateKey field. The ciphertext (encrypted private key) shall be read from the 66 bytes after the IV in the SECP521_EncryptedPrivateKey field. The AAD for this decryption shall be calculated before decryption following [V2G20-2492] and [V2G20-2494]. The authentication tag shall be read from the 16 least significant bytes of the SECP521_EncryptedPrivateKey field.



<div style="text-align: center;">NOTE 1 See Figure 21 for a pictorial reference of the decryption.</div>


<div style="text-align: center;">NOTE 2 Refer to Figure 18 further details of the SECP521\_EncryptedPrivateKey structure.</div>


[IMAGE_DESCRIPTION]
Clause context:
Caption: NOTE 1 See Figure 21 for a pictorial reference of the decryption. | NOTE 2 Refer to Figure 18 further details of the SECP521\_EncryptedPrivateKey structure. | Figure 21 — 521 bit contract certificate private key decryption overview | Figure 22 — 521 bit contract certificate private key decryption
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_74_523_1044_1156.jpg
Diagram type: cryptographic_data_structure
Normative status: illustrative

Short summary:
Illustration of the 521-bit contract certificate private key decryption process using AES-GCM-256 within the ISO 15118-20 protocol.

Detailed description:
This diagram provides a detailed overview of the decryption process for a 521-bit contract certificate private key within the ISO 15118-20 standard. It shows how the encrypted private key, represented as 'encrypted521bitPrivateKeyType', is decrypted using AES-GCM-256. The decryption process involves several components: the Initialization Vector (IV), Ciphertext (the encrypted private key), Additional Authenticated Data (AAD) calculated by the EVCC, and the Tag. These elements are combined and processed through the AES-GCM-256 decryption algorithm to yield the original contract certificate private key. The diagram also highlights the specific byte sizes and positions of each component within the encrypted data structure.

Entities:
- EVCC
- AES-GCM-256 decryption
- Contract certificate private key
- IV
- Ciphertext
- Tag
- AAD

Relations:
- IV feeds into AES-GCM-256 decryption
- Ciphertext feeds into AES-GCM-256 decryption
- EVCC-calculated AAD feeds into AES-GCM-256 decryption
- Tag is used for authentication in AES-GCM-256 decryption
- AES-GCM-256 decryption outputs the Contract certificate private key

Protocol elements:
- AES-GCM-256
- SECP521_EncryptedPrivateKey
- IV
- Ciphertext
- AAD
- Tag
- PCID
- SKI
- Contract certificate private key
- ECDHE protocol

Security observations:
- The use of AES-GCM-256 ensures both confidentiality and integrity of the private key during transmission.
- The IV, AAD, and Tag play critical roles in the secure decryption process.
- The decryption relies on a session key derived from the ECDHE protocol.

Attack surface hints:
- Potential vulnerabilities if the IV, AAD, or Tag are compromised.
- Risk if the session key derived from ECDHE is intercepted or guessed.

Protocol relevance:
- This figure is crucial for understanding the secure handling of private keys in ISO 15118-20 communications.
- It demonstrates the importance of proper decryption procedures for maintaining the security of contract certificates.
- Understanding this decryption process is essential for implementing secure EV charging sessions.

Visible text:
- encrypted521bitPrivateKeyType
- IV
- Ciphertext (encrypted private key)
- PCID
- SKI
- Tag
- 96 bits (12B)
- 528 bits (66B)
- 272 bits (34B)
- 128 bits (16B)
- AES-GCM-256 decryption
- Contract certificate private key
- 7 bits
- 521bits
- EVCC calculated AAD
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 21 — 521 bit contract certificate private key decryption overview</div>


When decrypting the data using AES-GCM-256, the order of data is important. The receiver should ensure that the input data to AES-GCM-256 decryption function/API follows NIST Special Publication 800-38D. Refer to Figure 22 for further details.

[IMAGE_DESCRIPTION]
Clause context:
Caption: NOTE 2 Refer to Figure 18 further details of the SECP521\_EncryptedPrivateKey structure. | Figure 21 — 521 bit contract certificate private key decryption overview | Figure 22 — 521 bit contract certificate private key decryption
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_84_1308_1041_1375.jpg
Diagram type: cryptographic_data_structure
Normative status: illustrative

Short summary:
Illustration of the 521-bit contract certificate private key decryption process using AES-GCM-256.

Detailed description:
This diagram illustrates the structure of the SECP521_EncryptedPrivateKey used in the decryption of a contract certificate private key within the ISO 15118-20 protocol. It shows the layout of the encrypted data, including the Initialization Vector (IV), Ciphertext, Additional Authenticated Data (AAD), and Authentication Tag. The decryption process uses AES-GCM-256, with specific byte lengths allocated for each component: 96 bits for the IV, 528 bits for the Ciphertext, 272 bits for the AAD, and 128 bits for the Tag. This structure ensures secure transmission and decryption of the private key necessary for EVCC operations.

Entities:
- Contract certificate private key
- AES-GCM-256
- SECP521_EncryptedPrivateKey

Relations:
- Decryption of SECP521_EncryptedPrivateKey using AES-GCM-256
- IV precedes Ciphertext in the encrypted data structure
- AAD and Tag follow the Ciphertext

Protocol elements:
- AES-GCM-256
- SECP521_EncryptedPrivateKey
- IV
- Ciphertext
- AAD
- Tag
- Decryption process

Security observations:
- The use of AES-GCM-256 ensures confidentiality and integrity of the private key during transmission.
- The IV, AAD, and Tag are critical for the decryption process and must be handled securely.

Attack surface hints:
- Potential vulnerabilities in the handling of IV, AAD, and Tag could lead to decryption failures or security breaches.
- External systems involved in the key exchange and decryption processes may introduce additional risks.

Protocol relevance:
- Understanding this decryption process is crucial for implementing secure EVCC operations in ISO 15118-20.
- The structure of SECP521_EncryptedPrivateKey is essential for ensuring the integrity and confidentiality of contract certificate private keys.

Visible text:
- Contract certificate private key ← AES-GCM-256DEC
- 96b
- 528b
- 272b
- 128b
- IV
- Ciphertext
- AAD
- Tag
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 22 — 521 bit contract certificate private key decryption</div>


## [V2G20-2678]

The EVCC shall consider the Certificate InstallationRes as invalid if the decrypted data does not contain 7 zeros in the most significant 7 bits.

[V2G20-2506] The EVCC shall use the 521 least significant bits of the decrypted data as the 521 bit contract certificate private key.

Copied with the permission of ANSI on behalf of ISO in connection with USDOT National Electric Vehicle Infrastructure (NEVI) Formula Program. Copying not permitted. ©ISO. All rights reserved.