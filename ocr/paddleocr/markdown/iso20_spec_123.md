[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 29 — Multiple SECC communication architecture | Table 20 — Supported UDP ports for SDP
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_107_163_896_769.jpg
Diagram type: architecture_diagram
Normative status: illustrative

Short summary:
Illustrates a multi-SECC architecture for EV charging stations, showing multiple SECCs connected to an Access Point (AP) and interacting with various EVs and their EVCCs.

Detailed description:
The diagram depicts a multi-SECC architecture within the context of ISO 15118-20, where several SECCs (Smart Energy Communication Controllers) are connected to an Access Point (AP). Each SECC is paired with an EVSE (Electric Vehicle Supply Equipment), which in turn connects to an EV and its corresponding EVCC (EV Communication Controller). The architecture supports multiple charging stations, each with its own PPD (Physical Power Delivery) unit, facilitating simultaneous communication and power delivery to different EVs. The AP acts as a central hub, coordinating communications between the SECCs and potentially external networks or management systems.

Entities:
- SECC_1
- SECC_2
- SECC_3
- SECC_n
- EVSE_1
- EVSE_2
- EVSE_3
- EVSE_n
- PPD_1
- PPD_2
- PPD_3
- PPD_n
- EV_x
- EV_y
- EV_z
- EVCC_x
- EVCC_y
- EVCC_z
- AP

Relations:
- SECC_i connects to EVSE_i
- EVSE_i connects to EV_i and EVCC_i
- SECCs connect to AP
- AP connects to external network via antennas

Protocol elements:
- SECC
- EVSE
- EVCC
- PPD
- AP
- antennas
- communication links

Security observations:
- The AP may serve as a central point for security monitoring and control.
- Each SECC-EVSE pair could have its own security context, including authentication and encryption mechanisms.

Attack surface hints:
- Potential vulnerabilities at the AP as a central communication hub.
- Individual SECC-EVSE pairs may be targeted separately.
- External network connections via antennas introduce additional risk vectors.

Protocol relevance:
- This architecture is crucial for understanding how multiple charging stations operate under ISO 15118-20.
- It highlights the role of the AP in managing and coordinating communications across SECCs.
- The diagram underscores the need for robust security measures at both individual station levels and the central AP.

Visible text:
- Multi SECC architecture
- SECC_1
- SECC_2
- SECC_3
- SECC_n
- EVSE_1
- EVSE_2
- EVSE_3
- EVSE_n
- PPD_1
- PPD_2
- PPD_3
- PPD_n
- EV_x
- EV_y
- EV_z
- EVCC_x
- EVCC_y
- EVCC_z
- AP
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 29 — Multiple SECC communication architecture</div>


##### 7.10.1.3 Supported ports

SDP is a UDP based protocol. The ports listed in Table 20 are used by SDP.

<div style="text-align: center;">Table 20 — Supported UDP ports for SDP</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Name</td><td style='text-align: center; word-wrap: break-word;'>Protocol</td><td style='text-align: center; word-wrap: break-word;'>Port number</td><td style='text-align: center; word-wrap: break-word;'>Description</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>V2G_UDP_SDP_CLIENT</td><td style='text-align: center; word-wrap: break-word;'>UDP (unicast)</td><td style='text-align: center; word-wrap: break-word;'>Port number in the range of Dynamic Ports (49152-65535) as defined in IETF RFC 6335.</td><td style='text-align: center; word-wrap: break-word;'>SDP client source port at the EVCC</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>V2G_UDP_SDP_SERVER</td><td style='text-align: center; word-wrap: break-word;'>UDP (multicast)</td><td style='text-align: center; word-wrap: break-word;'>15118</td><td style='text-align: center; word-wrap: break-word;'>SDP server port which accepts UDP packets with a local-link IP multicast destination address.</td></tr></table>

[V2G20-123] An SDP server shall be accessible in the local link network.

NOTE 1 As common for internet technologies, SDP server can be implemented on the same physical device as the SECC and can also interface to the same IP address. If this is not the case, optimistic DAD as specified in IETF RFC 4429 will not lead to a benefit.

NOTE 2 IETF RFC 4429 has been updated IETF RFC 7527. These updates are considered to be included in this document.

An SDP client shall support the port V2G\_UDP\_SDP\_CLIENT as defined in Table 20 for sending and receiving SDP messages.

Copied with the permission of ANSI on behalf of ISO in connection with USDOT National Electric Vehicle Infrastructure (NEVI) Formula Program. Copying not permitted. ©ISO. All rights reserved.