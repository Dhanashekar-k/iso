The output of AES-GCM-256 encryption will be the ciphertext and the authentication tag. The 448 bit ciphertext is the encrypted contract certificate private key.

[V2G20-2502]

The IV (as defined by [V2G20-2497]) shall be transmitted in the 12 most significant bytes of the X448_EncryptedPrivateKey field. The ciphertext (encrypted private key) of 56 bytes shall be written after the IV in the X448_EncryptedPrivateKey field. The tag (as defined by [V2G20-2494]) shall make up the 16 least significant bytes of the X448_EncryptedPrivateKey field. Figure 20 provides this structure in pictorial format.



[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 20 — encrypted448bitPrivateKeyType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_150_418_1104_1012.jpg
Diagram type: cryptographic_data_structure
Normative status: normative

Short summary:
Illustration of the structure of an encrypted 448-bit contract certificate private key using AES-GCM-256 encryption.

Detailed description:
This diagram illustrates the structure of an encrypted 448-bit contract certificate private key as specified in ISO 15118-20. It shows how the original private key is divided into segments including the Initialization Vector (IV), the actual private key data, and additional authenticated data (AAD). These segments undergo AES-GCM-256 encryption to produce the final encrypted private key structure which includes the IV, ciphertext, and authentication tag. This process ensures secure transmission and storage of the private key necessary for EVCC operations without TPM 2.0 support.

Entities:
- Contract certificate private key
- AES-GCM-256 encryption
- Initialization Vector (IV)
- Ciphertext
- Tag
- Additional Authenticated Data (AAD)
- PCID
- SKI

Relations:
- The IV, private key, and AAD are inputs to the AES-GCM-256 encryption process.
- The output of the encryption process is the IV, ciphertext, and tag.
- The IV is placed at the beginning of the encrypted private key structure.
- The ciphertext follows the IV in the structure.
- The tag is appended at the end of the structure.

Protocol elements:
- AES-GCM-256
- X448_EncryptedPrivateKey field
- IV
- ciphertext
- tag
- AAD
- PCID
- SKI

Security observations:
- The use of AES-GCM-256 ensures both confidentiality and integrity of the private key.
- The IV is crucial for ensuring unique encryption for each instance.
- The tag verifies the authenticity and integrity of the encrypted data.

Attack surface hints:
- Potential tampering with the IV or tag could compromise the decryption process.
- Exposure of the encryption key used in AES-GCM-256 would allow unauthorized access to the private key.

Protocol relevance:
- This figure is essential for understanding how contract certificate private keys are securely encrypted and transmitted in ISO 15118-20.
- It highlights the importance of proper encryption mechanisms for maintaining the security of private keys in EV charging communications.

Visible text:
- IV
- Contract certificate private key
- PCID
- SKI
- AAD
- 96 bits
- 448 bits
- 272 bits
- AES-GCM-256 encryption
- Ciphertext (encrypted private key)
- Tag
- 96 bits (12B)
- 448 bits (56B)
- 128 bits (16B)
- encrypted448bitPrivateKeyType
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 20 — encrypted448bitPrivateKeyType</div>


7.9.2.5.2.3 Contract certificate private key decryption mechanism for EVCC without TPM 2.0

7.9.2.5.2.3.1 Common requirements for decryption of 521-bit and 448-bit contract certificate private keys for EVCC without TPM 2.0

[V2G20-2503] The receiver shall ensure that the authenticated decryption function used to decrypt data can take an authentication tag (also known as "tag" for short) of 128 bits as the second input. Refer to 5.2.2 of NIST Special Publication 800-38D for further details.

[V2G20-2504] If the decryption of either the 521-bit private key or 448-bit private key or both fails, the receiver shall reject the CertificateInstallationRes message as invalid.

NOTE NIST Special Publication 800-38D describes some of the decryption failures. The chosen AES-GCM-256 decryption implementation can describe further failure conditions and error codes.

7.9.2.5.2.3.2 Decryption of 521-bit contract certificate private key for EVCC without TPM 2.0