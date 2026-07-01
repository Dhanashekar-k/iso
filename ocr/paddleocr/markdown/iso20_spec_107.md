[IMAGE_DESCRIPTION]
Clause context:
Caption: encrypted521bitPrivateKeyType | Figure 18 — encrypted521bitPrivateKeyType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_85_172_1036_695.jpg
Diagram type: cryptographic_data_structure
Normative status: illustrative

Short summary:
Illustration of the AES-GCM-256 encryption process for a 521-bit contract certificate private key in ISO 15118-20.

Detailed description:
This diagram illustrates the AES-GCM-256 encryption process applied to a 521-bit contract certificate private key within the ISO 15118-20 framework. It shows how the plain text (521-bit private key), combined with additional data, is encrypted using a 96-bit Initialization Vector (IV) and a session key. The result is a 528-bit ciphertext along with a 128-bit authentication tag, ensuring secure transmission of the private key between the SA (eMSP) and the EVCC without TPM 2.0.

Entities:
- Contract certificate private key
- AES-GCM-256 encryption
- Initialization Vector (IV)
- Ciphertext (encrypted private key)
- Tag

Relations:
- The IV and plain text are inputs to the AES-GCM-256 encryption process.
- The encryption outputs the ciphertext and tag.

Protocol elements:
- AES-GCM-256
- IV
- 521-bit private key
- 528-bit Plain Text
- 528-bit Ciphertext
- 128-bit Tag
- PCID
- SKI

Security observations:
- The use of AES-GCM-256 ensures confidentiality and integrity of the private key during transmission.
- A 96-bit IV with sufficient entropy enhances security against replay attacks.

Attack surface hints:
- Potential vulnerabilities if the IV lacks sufficient randomness.
- Risk of exposure if the session key is compromised.

Protocol relevance:
- This figure is crucial for understanding the encryption mechanism for private keys in ISO 15118-20, ensuring secure communication between the SA and EVCC.
- It highlights the importance of proper IV generation and usage in maintaining the security of cryptographic operations.

Visible text:
- IV
- 0
- Contract certificate private key
- PCID
- SKI
- 96bits
- 7 bits
- 521bits
- 272bits
- 528 bit Plain Text - This is the data that is encrypted
- AES-GCM-256 encryption
- Ciphertext (encrypted private key)
- Tag
- 96 bits (12B)
- 528 bits (66B)
- 128 bits (16B)
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">encrypted521bitPrivateKeyType</div>


<div style="text-align: center;">Figure 18 — encrypted521bitPrivateKeyType</div>


######### 7.9.2.5.2.2.3 Encryption of 448 bit contract certificate private key for EVCC without TPM 2.0

The 448 bit private key corresponding to the contract certificate shall be encrypted by the sender (the SA (eMSP)) using the same session key used to encrypt the 521 bit private key in [V2G20-2497]. The sender shall apply the algorithm AES-GCM-256 according to NIST Special Publication 800-38D for this encryption. The initialization vector (IV) for this encryption shall be randomly generated before encryption and shall have a length of 96 bits with minimum entropy as defined by the implementer(s). The AAD for this encryption shall be calculated according to [V2G20-2492]. The encryption shall produce the 448 bit long ciphertext (encrypted private key) and 128 bit long authentication tag ("tag" for short).

NOTE 1 See Figure 19 for a pictorial reference.

NOTE 2 No explicit padding is required here since the 448-bit private key is byte aligned.

NOTE 3 Refer to 7.3.7 for further details on random number generation. Refer to 7.9.2.5.2.2 for further details of 521 bit contract certificate private key encryption.

[IMAGE_DESCRIPTION]
Clause context: 7.9.2.5.2.2.3 Encryption of 448 bit contract certificate private key for EVCC without TPM 2.0
Caption: Figure 19 — 448 bit contract certificate private key encryption
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_100_1257_1042_1328.jpg
Diagram type: cryptographic_data_structure
Normative status: illustrative

Short summary:
Illustration of the AES-GCM-256 encryption process for a 448-bit contract certificate private key in the context of ISO 15118-20.

Detailed description:
The diagram illustrates the AES-GCM-256 encryption process applied to a 448-bit contract certificate private key for an EVCC without TPM 2.0. It shows the structure of the encrypted output, which consists of a 96-bit initialization vector (IV), a 448-bit ciphertext of the contract certificate private key, and a 272-bit additional authenticated data (AAD). The encryption process ensures confidentiality and integrity of the private key during transmission.

Entities:
- Contract certificate private key
- Initialization Vector (IV)
- Additional Authenticated Data (AAD)
- Ciphertext
- Authentication Tag

Relations:
- AES-GCM-256 encryption links the IV, contract certificate private key, and AAD to produce the ciphertext and authentication tag.

Protocol elements:
- AES-GCM-256
- IV
- Contract certificate private key
- AAD
- Ciphertext
- Authentication tag

Security observations:
- The use of AES-GCM-256 provides both confidentiality and integrity protection for the contract certificate private key.
- The IV is crucial for ensuring the uniqueness of the encryption operation.
- The AAD allows for the inclusion of additional data that needs to be authenticated but not encrypted.

Attack surface hints:
- Potential vulnerabilities may arise if the IV is reused or predictable.
- The security of the private key depends on the strength of the AES-GCM-256 implementation and the randomness of the IV and AAD.

Protocol relevance:
- This figure is essential for understanding how contract certificate private keys are securely transmitted in ISO 15118-20.
- It highlights the importance of proper encryption mechanisms in maintaining the security of sensitive information in EV charging communications.

Visible text:
- Ciphertext, authentication tag
- AES-GCM-256
- IV
- Contract certificate private key
- AAD
- 96b
- 448b
- 272b
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 19 — 448 bit contract certificate private key encryption</div>


## [V2G20-2501]

The byte order of all input data elements for AES-GCM-256 encryption, as specified by [V2G20-2500], shall be big-endian. This includes leading zeros needed in any data element to reach the length as prescribed by [V2G20-2500] or NIST Special Publication 800-38D.

NOTE 4 Padding of the plain text (private key) is not required when its length is a multiple of the block size of the encryption algorithm used.

Copied with the permission of ANSI on behalf of ISO in connection with USDOT National Electric Vehicle Infrastructure (NEVI) Formula Program. Copying not permitted. ©ISO. All rights reserved.