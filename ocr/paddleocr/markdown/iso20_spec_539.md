[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure H.12 — A detailed example of installing trust anchors for mutual authentication in CPM4PE
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_173_162_951_1462.jpg
Diagram type: sequence_diagram
Normative status: illustrative

Short summary:
A sequence diagram illustrating the installation of missing trust anchors for mutual authentication in CPM4PE within ISO 15118-20, focusing on user interaction and certificate validation.

Detailed description:
This sequence diagram details the process of installing missing trust anchors for mutual authentication in CPM4PE mode under Challenge 2. It outlines the steps involving user interaction with both the EVCC and Private SECC, setting provisioning modes, establishing connections, validating certificates, and handling successful or failed outcomes. The diagram emphasizes the user's responsibility for ensuring valid certificates are installed before initiating the handshake, contrasting it with Challenge 1 where the manufacturer ensures certificate validity.

Entities:
- User
- EVCC
- Private SECC
- CPM4PE

Relations:
- User interacts with EVCC and Private SECC
- EVCC and Private SECC exchange messages
- Certificate validation between EVCC and Private SECC

Protocol elements:
- setProvisioningMode
- setPairingCountdownInSeconds
- establishIpv6BasedConnection
- clientHello
- serverHello
- validate
- certificate
- tcp(RST)
- supportedAppProtocol
- PairingMode

Security observations:
- Mutual authentication requires valid trust anchors
- Certificates are validated against installed root CA certificates
- Secure storage of validated certificates to prevent manipulation

Attack surface hints:
- Potential for invalid certificates if not properly installed by the user
- Risk of manipulation if certificates are not securely stored
- Communication termination points if errors occur during the process

Protocol relevance:
- This figure is crucial for understanding how users ensure proper certificate installation for mutual authentication in CPM4PE
- It highlights the differences between Challenge 1 and Challenge 2 in terms of certificate management responsibilities
- The sequence demonstrates the importance of secure certificate validation and storage in maintaining the integrity of the communication

Visible text:
- Pre-Conditions for provisioning mode CPM4PE or Challenge 2:
- The idea is that the user should have previously loaded either side before charging starts within CountdownSeconds.
- seq Pre-Conditions
- seq Switch mode CPM4PE on
- seq build a connection
- alt PairingMode (on both sides)
- alt PairingTimelnSeconds (on both sides)
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure H.12 — A detailed example of installing trust anchors for mutual authentication in CPM4PE</div>
