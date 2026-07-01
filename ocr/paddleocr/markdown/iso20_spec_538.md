For challenge 2, PE EVSE manufacturers and OEMs do not install the trust anchors for the leaf certificates that their devices/EVs are allowed to work with. The user performs some explicit actions on both the PE EVSE and the vehicle to install the necessary trust anchors. This will be a one-time action if the same PE EVSE and the same vehicle are used. It may be performed again if the EV visits different PE EVSEs (see Figure H.11 for details of this process).

[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure H.11 — Installation of PE certificate chain for challenge 1 and 2
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_193_318_1058_858.jpg
Diagram type: sequence_diagram
Normative status: illustrative

Short summary:
Sequence diagram illustrating the installation of PE certificate chains for challenge 1 and 2 in EVCC and Private SECC within the ISO 15118-20 framework.

Detailed description:
This sequence diagram details the process of installing PE certificate chains for challenge 1 and 2 in the EVCC and Private SECC. It outlines the initialization of trust anchors by EVCC and Private SECC, the acquisition of devices by vehicle and home owners, and the subsequent certificate signing requests and responses involving OEM CA, VehicleOwner, PrivateSECC Manufacturer, and PrivateEVSE Manufacturer. The diagram emphasizes the secure environment required for installing trust anchors and the validation steps taken by various entities.

Entities:
- HomeOwner
- VehicleOwner
- OemCa
- EVCC
- PrivateSECC
- PrivateEVSE-Manufacturer
- OEM Sub CA
- Private SECC Manufacturer's CA

Relations:
- HomeOwner acquires a PrivateSECC
- VehicleOwner acquires an EVCC
- EVCC and PrivateSECC initialize their own trust anchors
- OEM Sub CA installs OEM's trust anchor in a secure environment
- OEM's CA issues Vehicle Certificate and initializes trust store
- Private SECC Manufacturer's CA installs PE trust anchor in a secure environment
- Private SECC Manufacturer's CA issues PE Certificate and initializes trust store

Protocol elements:
- TLS
- certSigningReq
- certSigningRes
- install(OEM Root CA certificate)
- install(PE Root CA Certificate)
- validate
- acquire
- trust anchors
- certificate chains
- OEM root CA certificate
- Vehicle Certificate
- PE Certificate
- PE Sub-CA and PE Leaf Certificate

Security observations:
- Trust anchors must be installed in a secure environment to prevent tampering.
- Validation of certificates against trust anchors ensures authenticity and integrity.
- Secure certificate issuance and storage processes are critical for maintaining trust.

Attack surface hints:
- Potential vulnerabilities in the certificate issuance and validation processes.
- Risk of unauthorized access during the installation of trust anchors.
- Exposed trust boundaries between different manufacturers and owners.

Protocol relevance:
- This figure is crucial for understanding how trust is established between EVCC and SECC in ISO 15118-20.
- It highlights the importance of secure certificate management in EV charging systems.
- The process described is essential for enabling secure vehicle-to-grid communications.

Visible text:
- Precondition: No TrustAnchors are installed in the EVCC and Private SECC.
- seq EVCC and Private SECC initialize their own trust anchors.
- seq Initialization - CAs shall initialize their own trust anchors in their own devices.
- install(OEM Root CA certificate)
- certSigningReq
- certSigningRes(Vehicle Sub CA certificates, Vehicle Certificate)
- validate
- install(PE Root CA Certificate)
- certSigningRes(PE Sub-CA- and PE Leaf Certificate)
- seq acquire a device
- acquire
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure H.11 — Installation of PE certificate chain for challenge 1 and 2</div>


##### H.2.2.2 Installation of a PE certificate into an EVSE

Typically some certificate for the private SECC is included on delivery and gets preinstalled by the manufacturer for convenience reasons.

For security reasons the certificates in private SECC should be upgradeable and replaceable by the CSO.

The manufacturers of EVSEs which are targeted at the use in private environments should provide the CSO with documentation and the necessary tools to enable the replacement of outdated or potentially compromised certificates.

Certificate installation could be done by using any secure communication channel offered for this purpose. This may include a local network interface, an USB interface or similar technologies. It is highly recommended that for security reasons an activation of this upgrade mode or a confirmation of this step is physically performed on the PE EVSE (e.g. by entering a PIN, etc.). This ensures that only authorized personnel are allowed to modify the core security configurations of the private SECC.

##### H.2.2.3 Installation of root CA certificates in the private SECC/EVCC

For challenge 2, after the manufacturer has installed their root CA certificate chain in the device/EV, the root CA certificates of other manufacturers to enable mutual authentication are still missing.

The user may need to put both the private SECC and the EVCC in a certificate provisioning mode for private environment (CPM4PE) to install the trust anchors necessary to establish TLS session for V2G communications.