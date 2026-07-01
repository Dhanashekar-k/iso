[IMAGE_DESCRIPTION]
Clause context:
Caption:
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_147_164_1108_725.jpg
Diagram type: certificate_structure
Normative status: illustrative

Short summary:
Illustration of the contract certificate data packet structure and its encryption process within the ISO 15118-20 framework.

Detailed description:
This diagram illustrates the structure of a contract certificate data packet used in ISO 15118-20 for secure EV charging communications. It shows how the contract private key is encrypted using parameters provided by the OEM provisioning certificate and public key. The encrypted key is then packaged along with ephemeral DH public key into a contract certificate data packet. This packet is signed by the Certificate Provisioning Service (CPS) and verified by the EVCC. The eMSP Root CA certificate and Sub-CA certificates form part of the trust chain for the contract certificate.

Entities:
- eMSP Root CA certificate
- OEM prov. certificate
- OEM prov. public key
- contract certificate
- contract private key
- contract public key
- ephemeral DH public key
- SECC
- EVCC
- SA/eMSP

Relations:
- Encryption of contract private key by SA/eMSP
- Parameter exchange between OEM prov. certificate and contract certificate data packet
- Signature verification of CPS by EVCC
- Trust chain involving eMSP Root CA certificate and Sub-CA certificates

Protocol elements:
- contract certificate data packet
- encryption
- signature
- public key
- private key
- ephemeral DH public key
- B2B communication
- trust chain
- root certificate
- sub-CA certificates

Security observations:
- The contract private key is securely encrypted using parameters from the OEM provisioning certificate.
- The contract certificate data packet includes a signature verifiable by the EVCC for authenticity.
- The trust chain ensures the integrity and trustworthiness of the certificates involved.

Attack surface hints:
- Potential interception during B2B communication if not properly secured.
- Risk of unauthorized access to the contract private key if encryption is compromised.
- Vulnerability in the trust chain if any of the certificates are compromised.

Protocol relevance:
- This figure is crucial for understanding the secure handling of contract certificates in ISO 15118-20.
- It highlights the importance of proper encryption and signature verification in maintaining the security of EV charging communications.
- The trust chain depicted is essential for establishing a secure connection between the EVCC and SECC.

Visible text:
- eMSP Root CA certificate
- OEM prov. certificate
- OEM prov. public key
- contract certificate
- contract private key
- contract public key
- ephemeral DH public key
- encrypted by SA/eMSP
- contract certificate data packet
- signature of CPS that EVCC can verify
- SECC
- EVCC
- SA
- eMobility service provider (eMSP)
- B2B communication (not defined in this document)
- certificate provisioning service (CPS)
[/IMAGE_DESCRIPTION]


Key

This is the root certificate which the eMSP uses to derive the contract certificate. This root does not need to be present in the EVCC but the CPS needs to handle it according to well established guidelines.

b The signature of the CPS ensures that the data are authentic.

Encrypted with AES in CFB mode based on ECDH shared secret with input from the TPM 2.0 TPM storage key (public key) coming from the OEM provisioning certificate and is additionally protected with an HMAC which binds the encrypted contract private key to the corresponding contract public key.

Figure 26 — Contract key encryption for direct import into EVCC's TPM 2.0 (for (elliptic curve) EC P-521/secp521r1)

NOTE 5 Key encryption process and structures illustrated in Figure 26 are valid for both currently specified (elliptic curve) ECs. In case of the Ed448 curve, the length of the contract private key, encrypted TPM 2.0 contract private key and HMAC should be adjusted.

NOTE 6 The SA can either send secp521 (see [V2G20-2674]) or Curve448 (see [V2G20-2319]) based encrypted contract private key using the TPM_EncryptedPrivateKey parameter.

[V2G20-2522]

Once the sender sends the data to the certificate provisioning service (CPS) for verification and signature generation, the sender shall irretrievably erase/delete/destroy the contract certificate private keys (both the encrypted and unencrypted format), ECDHE private key and the session key as generated in 7.9.2.5.3.



NOTE 7 This ensures that the contract certificate private key cannot be compromised through a compromised SA. It also ensures that the ECDHE private key or session key are not reused. It further ensures that the same ciphertext is not sent out again to the receiver.

NOTE 8 This requirement is simply alluding to unencrypted contract certificate private keys, ciphertext, session keys, etc. It does not refer to the SignedInstallationData that the eMSP gets back from the CPS which includes the CPS certificates and the CPS signature on the entire data. It also does not refer to the ECDH public key that the eMSP sends to the EVCC in DHPublicKey parameter.

######## 7.9.2.5.3.4 Direct import of contract certificate private key into EVCC with TPM 2.0