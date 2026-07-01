[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 27 — Ephemeral-static Diffie-Hellman key agreement (informational depiction, do not use for implementation)
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_224_160_1033_1274.jpg
Diagram type: sequence_diagram
Normative status: illustrative

Short summary:
Illustrates the ephemeral-static Diffie-Hellman key agreement process between Party V (EV) and Party U (eMSP) using elliptic curve secp521r1.

Detailed description:
This sequence diagram details the 'one-pass Diffie-Hellman scheme' as per NIST.SP.800-56Ar3, specifically tailored for EV and eMSP interactions within ISO 15118-20. It outlines two main steps: providing static public keys and deriving a shared secret key. The diagram shows Party V (EV) generating a static key pair and obtaining an OEM provisioning certificate containing its public key. This certificate is then sent to Party U (eMSP). In the second step, both parties generate ephemeral key pairs and compute a shared secret value Z, which is used to derive secret keying material. The derived key encrypts contract certificate private keys at the eMSP side and decrypts them at the EV side, facilitating secure communication.

Entities:
- Party V (EV)
- Party U (eMSP)
- OEM provisioning certificate
- static key pair
- ephemeral key pair

Relations:
- EV sends OEM Provisioning Certificate with Qv to eMSP
- Both parties calculate the same shared secret value Z
- eMSP sends ephemeral public key Qe,U and Contract to EV

Protocol elements:
- Diffie-Hellman key agreement
- elliptic curve secp521r1
- base point G
- static public key
- ephemeral key pair
- shared secret key
- key derivation method
- contract certificate private keys
- OEM provisioning certificate

Security observations:
- The use of ephemeral-static Diffie-Hellman ensures forward secrecy.
- The OEM provisioning certificate binds the EV's public key to its identity, enhancing trust.
- Derived secret keying material is used to encrypt sensitive information, ensuring confidentiality.

Attack surface hints:
- Potential interception of the OEM provisioning certificate could compromise EV identity.
- Eavesdropping during the exchange of ephemeral public keys may allow an attacker to derive the shared secret if not properly secured.
- Improper key management could lead to unauthorized access to encrypted contract certificate private keys.

Protocol relevance:
- This figure is crucial for understanding how secure key establishment occurs between EV and eMSP in ISO 15118-20.
- It highlights the importance of certificate-based authentication in establishing trust between entities.
- The process depicted is foundational for subsequent secure communications and data exchanges in the EV charging protocol.

Visible text:
- This sequence describes the "one-pass Diffie-Hellman scheme" according to NIST.SP.800-56Ar3, Chapter 6.2.2.2 in connection with the use of EV and eMSP as the SA in this standard. Identifiers like Party U, V or d, Q, Z come from this NIST recommendation. Their meaning can be read there.
- Party V (EV)
- Party U (eMSP)
- elliptic curve secp521r1 using base point G
- First step: provide the static public key
- generate a static key pair (dv,Qv) Qv:= dv G
- A CA generates an "OEM provisioning certificate" for the EV in which Qv is the subject's public key.
- send (OEM Provisioning Certificate with Qv)
- Second step: derive shared secret key
- both parties calculate the same (shared) secret value Z:
- de,UQv= de,UdvG =dvd e,U G = dvQe,U
- generate an ephemeral key pair (de,U,Qe,U)) Qe,U:= de,U G
- compute Z = de,UQv and use the agreed-upon key-derivation method to derive secret keying material
- generates the contract keypair and uses the derived secret key to encrypt the contract certificate private keys
- send (Qe,U, Contract)
- Ephemeral public key Qe,U
- Compute Z = dvQe,U and use the agreed-upon key-derivation method to derive secret keying material
- the EV processes the contract and uses the derived secret key to decrypt the contract certificate private keys
- d = priv key
- Q = pub key
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 27 — Ephemeral-static Diffie-Hellman key agreement (informational depiction, do not use for implementation)</div>


### 7.10 Application layer

#### 7.10.1 SECC discovery protocol

##### 7.10.1.1 General information