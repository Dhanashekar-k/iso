[IMAGE_DESCRIPTION]
Clause context:
Caption:
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_142_167_1108_736.jpg
Diagram type: certificate_structure
Normative status: illustrative

Short summary:
Illustration of the contract certificate data packet structure and its encryption process within the ISO 15118-20 framework.

Detailed description:
This diagram illustrates the structure and encryption mechanism of the contract certificate data packet used in ISO 15118-20. It shows how the contract private key is encrypted using parameters provided by the SA/eMSP and included alongside other elements like ephemeral DH public key within the packet. The packet is signed by the CPS and verified by the EVCC. The eMSP Root CA certificate and related sub-CA certificates form part of the trust chain leading to the contract certificate.

Entities:
- eMSP Root CA certificate
- eMSP Sub-CA 1 certificate
- eMSP Sub-CA 2 certificate
- contract certificate
- contract private key
- contract public key
- OEM provisioning certificate
- OEM provisioning public key
- contract certificate data packet
- ephemeral DH public key
- signature of CPS
- SECC
- EVCC
- SA
- eMSP
- CPS

Relations:
- The contract private key is encrypted by SA/eMSP.
- The contract certificate data packet includes the encrypted contract private key and ephemeral DH public key.
- The contract certificate data packet is signed by the CPS and verified by the EVCC.
- The eMSP Root CA certificate and sub-CA certificates establish a trust chain leading to the contract certificate.

Protocol elements:
- contract certificate data packet
- encryption parameter
- ephemeral DH public key
- signature verification
- B2B communication
- trust chain
- root certificate
- sub-CA certificates
- contract certificate
- private key
- public key

Security observations:
- The contract private key is securely encrypted before being included in the data packet.
- The data packet is signed by the CPS to ensure integrity and authenticity.
- A trust chain is established through the eMSP Root CA and sub-CA certificates.

Attack surface hints:
- Potential vulnerabilities in the B2B communication channel between SA and CPS.
- Risk of compromise if the encryption parameter or ephemeral DH public key is exposed.
- Trust boundary between the eMSP and CPS where the root certificate and sub-CA certificates are managed.

Protocol relevance:
- This figure is crucial for understanding the secure exchange of contract certificates between the eMSP and EVCC.
- It highlights the importance of proper encryption and signing mechanisms in maintaining the security of private keys.
- The trust chain depicted is fundamental to establishing a secure connection in ISO 15118-20 communications.

Visible text:
- eMSP Root CA certificate
- eMSP Sub-CA 1 certificate
- eMSP Sub-CA 2 certificate
- contract certificate
- contract public key
- OEM prov. certificate
- OEM prov. public key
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

This is the root certificate which the eMSP uses to derive the contract certificate. The root does not need to be present in the EVCC but the CPS needs to handle it according to well established guidelines.

b The signature of the CPS ensures that the data are authentic.

Encrypted with AES in GCM mode (with authentication tag) based on ECDH shared secret with input coming from the public key of OEM provisioning certificate.

## Figure 15 — Process for CertificateInstallationRes

Private keys belonging to contract certificates need to be protected (i.e. encrypted) when distributed from the SA (eMSP) to the EVCC. This subclause (and the subclauses within) describes how the contract certificate private key is encrypted and decrypted for installation in an EVCC that does not contain TPM 2.0.

If the EVCC contains a TPM 2.0, 7.9.2.5.3 (and its subclauses) applies instead.

7.9.2.5.2.1 Common requirements for contract certificate private key encryption/decryption mechanism for EVCC without TPM 2.0

[V2G20-2491] Each V2G entity shall have mechanisms to process ECDHE Key exchange. Public parameters are derived from the public ECDSA or EdDSA parameters.

[V2G20-2492] Additional authenticated data (AAD) shall be calculated by concatenating the PCID received/used in the CertificateInstallationReq message with capital letters and digits without separators (18 bytes), followed by the SKI value of the contract certificate included in the CertificateInstallationRes encoded as a hexa-decimal string with capital letters and digits according to IETF RFC 5234 (16 bytes).

NOTE 1 Refer to C.2 for further details of PCID.

NOTE 2 Refer to Table B.9 and Table B.10 further details of SKI value of the contract certificate.