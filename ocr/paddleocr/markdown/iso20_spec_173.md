Unless specified otherwise, the OEM provisioning certificate and the respective key pair is used for this purpose.

NOTE 1 The EVCC provides the OEM provisioning certificate to the SECC, which then sends it to the SA. The SA uses this certificate to authenticate the EV, find contract certificates associated to this EV and encrypt these contract certificates with a key derived using the OEM provisioning certificate. Details of these steps can be found in the following clauses and in 7.9.2.5.

G20-1265] The EVCC and the SECC shall implement the message elements as defined in Table 48 and Figure 52.

[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 52 — Schema diagram - CertificateInstallationReq | Table 48 — Semantics and type definition for CertificateInstallationReq
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_179_439_916_747.jpg
Diagram type: certificate_structure
Normative status: normative

Short summary:
Schema diagram illustrating the structure of CertificateInstallationReqType within ISO 15118-20, showing its relationship with V2GRequestType and its components.

Detailed description:
This schema diagram details the CertificateInstallationReqType, an extension of v2gci_ct:V2GRequestType, used in the ISO 15118-20 protocol for EV charging. It includes a Header component and several nested elements: OEMProvisioningCertificateChain, ListOfRootCertificateIDs, MaximumContractCertificateChains, and PrioritizedEMAIDs. This structure facilitates the exchange of certificates between the EVCC and SECC during the certificate installation process, ensuring secure authentication and encryption of contract certificates.

Entities:
- CertificateInstallationReqType
- v2gci_ct:V2GRequestType
- Header
- OEMProvisioningCertificateChain
- ListOfRootCertificateIDs
- MaximumContractCertificateChains
- PrioritizedEMAIDs

Relations:
- CertificateInstallationReqType extends v2gci_ct:V2GRequestType
- CertificateInstallationReqType contains Header
- CertificateInstallationReqType contains OEMProvisioningCertificateChain
- CertificateInstallationReqType contains ListOfRootCertificateIDs
- CertificateInstallationReqType contains MaximumContractCertificateChains
- CertificateInstallationReqType contains PrioritizedEMAIDs

Protocol elements:
- CertificateInstallationReqType
- V2GRequestType
- OEMProvisioningCertificateChain
- ListOfRootCertificateIDs
- MaximumContractCertificateChains
- PrioritizedEMAIDs
- Header

Security observations:
- The OEMProvisioningCertificateChain is crucial for authenticating the EV and deriving keys for encrypting contract certificates.
- The ListOfRootCertificateIDs likely defines trusted root certificates, impacting the trust boundary.
- PrioritizedEMAIDs may influence the selection of contract certificates, affecting security policies.

Attack surface hints:
- Potential tampering with OEMProvisioningCertificateChain could compromise EV authentication.
- Manipulation of ListOfRootCertificateIDs might lead to trust issues in the certificate chain.
- Interception or alteration of PrioritizedEMAIDs could affect the prioritization of EMA IDs, impacting security protocols.

Protocol relevance:
- Understanding this structure is essential for implementing secure certificate installation processes in EV charging systems.
- The diagram clarifies how different certificate-related elements interact within the ISO 15118-20 protocol.
- It highlights the importance of each component in maintaining the integrity and security of EV-to-grid communications.

Visible text:
- CertificateInstallationReqType
- v2gci_ct:V2GRequestType
- Header
- OEMProvisioningCertificateChain
- ListOfRootCertificateIDs
- MaximumContractCertificateChains
- PrioritizedEMAIDs
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 52 — Schema diagram - CertificateInstallationReq</div>


The elements of this message are used according to Table 48.

<div style="text-align: center;">Table 48 — Semantics and type definition for CertificateInstallationReq</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTypeRefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>OEMProvisioningCertChain</td><td style='text-align: center; word-wrap: break-word;'>complexType:SignedCertificateChainTyperefer to 8.3.5.3.4</td><td style='text-align: center; word-wrap: break-word;'>An EV specific certificate chain, consisting of the OEM provisioning certificate and the OEM sub-CA certificates, that was earlier installed in the EVCC typically by an OEM. The ID of the OEM provisioning certificate (PCID), together with the information stored at the SA (contract partner), is used to identify the currently valid contracts of the EV.The certificates shall be DER encoded. Refer to ITU-T X 690 for details of DER encoding.NOTE 1 The OEM provisioning certificate itself (i.e. its public key) is used to encrypt the private key associated with the contract certificate in the CertificateInstallationRes later on.NOTE 2 The PCID can be given to the SA by the customer using a different communication channel. Please refer to H.1 and H.4 for further details.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ListOfRootCertificateIDs</td><td style='text-align: center; word-wrap: break-word;'>complexType:</td><td style='text-align: center; word-wrap: break-word;'>This list contains the certificate IDs of all V2G root CA certificates currently installed in the</td></tr></table>