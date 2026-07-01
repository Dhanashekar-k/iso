Special Publication 800-38D for this encryption. Per NIST Special Publication 800-38D, the private key shall be extended to 528 bits by padding 7 leading zero bits so that AES-GCM-256 can be applied. The Initialization Vector (IV) for this encryption shall be randomly generated before encryption and shall have a length of 96 bits with minimum entropy as defined by the implementer(s). The AAD for this encryption shall be calculated according to [V2G20-2492]. The encryption shall produce the 528-bit long ciphertext (encrypted private key) and 128 bit long authentication tag ("tag" for short).

NOTE 1 See Figure 17 for a pictorial reference.

NOTE 2 Explicit padding is required by [V2G20-2497] since the 521-bit private key is not byte aligned.

<div style="text-align: center;">NOTE 3 Refer to 7.3.7 for further details on random number generation.</div>


[IMAGE_DESCRIPTION]
Clause context:
Caption: NOTE 3 Refer to 7.3.7 for further details on random number generation. | Figure 17 — 521 bit contract certificate private key encryption
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_154_533_1105_602.jpg
Diagram type: cryptographic_data_structure
Normative status: illustrative

Short summary:
Illustration of AES-GCM-256 encryption applied to a 521-bit contract certificate private key.

Detailed description:
The diagram depicts the structure of a ciphertext generated through AES-GCM-256 encryption. It shows how a 521-bit contract certificate private key is encrypted along with additional authenticated data (AAD). The resulting ciphertext includes an initialization vector (IV), a leading zero, the encrypted private key, and an authentication tag. This structure is crucial for secure transmission of private keys within the ISO 15118-20 protocol, ensuring confidentiality and integrity.

Entities:
- Ciphertext
- Authentication Tag
- Contract Certificate Private Key
- Additional Authenticated Data (AAD)
- Initialization Vector (IV)

Relations:
- AES-GCM-256 encryption process linking IV, Leading 0, Contract certificate private key, and AAD to produce Ciphertext and Authentication Tag

Protocol elements:
- AES-GCM-256ENC
- IV
- Leading 0
- Contract certificate private key
- AAD
- Ciphertext
- Authentication Tag

Security observations:
- Use of AES-GCM-256 ensures strong encryption and integrity protection.
- The inclusion of an authentication tag provides assurance against tampering.

Attack surface hints:
- Potential vulnerabilities if IV is reused or predictable.
- Risk of exposure if the private key is not properly padded or handled.

Protocol relevance:
- This figure is essential for understanding how private keys are securely transmitted in ISO 15118-20.
- It highlights the importance of proper encryption mechanisms in maintaining the security of sensitive information during EV charging communications.

Visible text:
- Ciphertext, authentication tag ← AES-GCM-256ENC
- IV
- Leading 0
- Contract certificate private key
- AAD
- 96b
- 7b
- 521b
- 272b
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 17 — 521 bit contract certificate private key encryption</div>


## [V2G20-2498]

The byte order of all input data elements for AES-GCM-256 encryption, as specified by [V2G20-2497], shall be big-endian. This includes leading zeros needed in any data element to reach the length as prescribed by [V2G20-2497] or NIST Special Publication 800-38D.

NOTE 4 Padding of the plain text (private key) is not required when its length is a multiple of the block size of the encryption algorithm used.

The output of AES-GCM-256 encryption will be the ciphertext and the authentication tag. The 528 bit ciphertext contains the encrypted 521-bit contract certificate private key.

[V2G20-2499]

The IV (as defined by [V2G20-2497]) shall be transmitted in the 12 most significant bytes of the SECP521_EncryptedPrivateKey field. The ciphertext (encrypted private key) of 66 bytes shall be written after the IV in the SECP521_EncryptedPrivateKey field. The tag (as defined by [V2G20-2494]) shall make up the 16 least significant bytes of the SECP521_EncryptedPrivateKey field.



<div style="text-align: center;">Figure 18 provides this structure in pictorial format.</div>
