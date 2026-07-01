When decrypting the data using AES-GCM-256, the order of data is important. The receiver should ensure that the input data to AES-GCM-256 decryption function/API follows NIST Special Publication 800-38D. Refer to Figure 24 for further details.

[IMAGE_DESCRIPTION]
Clause context:
Caption:
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_115_268_1063_335.jpg
Diagram type: cryptographic_data_structure
Normative status: illustrative

Short summary:
Illustration of the structure of a 448-bit contract certificate private key after AES-GCM-256 decryption.

Detailed description:
This diagram illustrates the composition of a 448-bit contract certificate private key following its decryption using AES-GCM-256. It shows the arrangement of various data segments including the Initialization Vector (IV), Ciphertext, Additional Authenticated Data (AAD), and Authentication Tag. The decryption process ensures the integrity and confidentiality of the private key, which is crucial for secure EV charging communications between the EVCC and SECC.

Entities:
- Contract Certificate Private Key
- AES-GCM-256
- Initialization Vector (IV)
- Ciphertext
- Additional Authenticated Data (AAD)
- Authentication Tag

Relations:
- The IV precedes the Ciphertext in the decrypted data structure.
- The AAD and Tag follow the Ciphertext in the data stream.

Protocol elements:
- AES-GCM-256
- IV
- Ciphertext
- AAD
- Tag
- 448-bit contract certificate private key

Security observations:
- The use of AES-GCM-256 ensures both confidentiality and authenticity of the private key data.
- The presence of an Authentication Tag indicates the use of authenticated encryption, enhancing security against tampering.

Attack surface hints:
- Potential vulnerabilities may arise if the IV is predictable or reused.
- The integrity of the AAD must be maintained to prevent attacks on the encrypted data.

Protocol relevance:
- Understanding the decryption process is essential for implementing secure key management in ISO 15118-20.
- The correct ordering of data segments is critical for successful decryption and adherence to NIST SP 800-38D guidelines.

Visible text:
- Contract Certificate Private Key
- AES-GCM-256
- IV
- Ciphertext
- AAD
- Tag
- 96b
- 448b
- 272b
- 128b
[/IMAGE_DESCRIPTION]


## Figure 24 — 448 bit contract certificate private key decryption

[V2G20-2509] The EVCC shall use the 448 bit decrypted data as the 448 bit contract certificate private key.

[V2G20-2510] Upon receipt of a contract certificate, the EVCC shall verify that the 448 bit private key received with the certificate is a valid 448 bit private key for that certificate:

- its value shall be strictly smaller than the order of the base point for x448 curve;

AND

– multiplication of the base point with this value shall generate a key matching the 448-bit public key of the contract certificate.

<div style="text-align: center;">7.9.2.5.3 Contract certificate installation in EVCC with TPM 2.0</div>


[IMAGE_DESCRIPTION]
Clause context: Figure 24 — 448 bit contract certificate private key decryption
Caption: 7.9.2.5.3 Contract certificate installation in EVCC with TPM 2.0
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_87_740_1030_1286.jpg
Diagram type: certificate_structure
Normative status: illustrative

Short summary:
Illustration of the contract certificate private key decryption process within the EVCC using TPM 2.0, involving eMSP Root CA, Sub-CAs, and contract certificate data.

Detailed description:
This diagram illustrates the decryption process of a contract certificate's private key within the EVCC (Electric Vehicle Communication Controller) using TPM 2.0 technology. It shows the hierarchical structure starting from the eMSP Root CA certificate down to the contract certificate. The contract private key, encrypted by the SA/eMSP, is part of a contract certificate data packet that also includes an ephemeral DH public key. This packet is signed by the CPS (Certificate Provisioning Service), verifiable by the EVCC. The process involves B2B communication between the eMobility service provider (eMSP) and the CPS, though specifics of this communication are outside the scope of the document.

Entities:
- eMSP Root CA certificate
- eMSP Sub-CA 1 certificate
- eMSP Sub-CA 2 certificate
- contract certificate
- contract public key
- contract private key
- ephemeral DH public key
- EVCC
- SECC
- SA/eMSP
- CPS

Relations:
- eMSP Root CA certificate leads to eMSP Sub-CA certificates
- Sub-CA certificates lead to contract certificate
- Contract private key is encrypted by SA/eMSP
- Contract certificate data packet is signed by CPS and verified by EVCC
- B2B communication between eMSP and CPS

Protocol elements:
- contract certificate
- private key encryption
- ephemeral DH public key
- signature verification
- B2B communication
- TPM 2.0
- OEM provisioning certificate
- public key

Security observations:
- The contract private key is securely encrypted by SA/eMSP
- The contract certificate data packet is signed by CPS for integrity and authenticity
- The root certificate used by eMSP to derive the contract certificate is handled according to established guidelines

Attack surface hints:
- Potential interception during B2B communication between eMSP and CPS
- Possible tampering with the contract certificate data packet before reaching the EVCC
- Risk of unauthorized access to the encrypted contract private key

Protocol relevance:
- This figure is crucial for understanding how contract certificates are securely installed in the EVCC
- It highlights the importance of secure key management and encryption in EV charging communications
- The process ensures the integrity and authenticity of certificates used in EV charging sessions

Visible text:
- eMSP Root CA certificate
- eMSP Sub-CA 1 certificate
- eMSP Sub-CA 2 certificate
- contract certificate
- contract public key
- contract private key
- encrypted by SA/eMSP
- ephemeral DH public key
- contract certificate data packet
- signature of CPS that EVCC can verify
- SECC
- EVCC
- SA
- B2B communication (not defined in this document)
- certificate provisioning service (CPS)
- OEM prov. certificate
- OEM prov. public key
[/IMAGE_DESCRIPTION]


## Key

This is the root certificate which the eMSP uses to derive the contract certificate. This root does not need to be present in the EVCC but the CPS needs to handle it according to well established guidelines.

b The signature of the CPS ensures that the data are authentic.

Encrypted with AES in CFB mode based on ECDH shared secret with input from the TPM 2.0 TPM storage key (public key) coming from the OEM provisioning certificate and is additionally protected with an HMAC which binds the encrypted contract private key to the corresponding contract public key.

### Figure 25 — Process for CertificateInstallationRes for EVCC equipped with TPM 2.0

## 106 

Copied with the permission of ANSI on behalf of ISO in connection with USDOT National Electric Vehicle Infrastructure (NEVI) Formula Program. Copying not permitted. ©ISO. All rights reserved.