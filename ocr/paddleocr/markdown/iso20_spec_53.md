If it is desired to use remote authentication dial-in user service (RADIUS) as the authentication, authorization, and accounting (AAA or Triple A) management solution, RFCs mentioned in this subclause shall be followed.

## [V2G20-2245]

Remote authentication dial in user service (RADIUS) as defined in IETF RFC 2865 shall be implemented.

NOTE 5 IETF RFC 2865 has been updated by IETF RFC 2868, IETF RFC 3575, IETF RFC 5080, IETF RFC 6929 and IETF RFC 8044. IETF RFC 2868 has been updated by IETF RFC 3575. IETF RFC 3575 has been updated by IETF RFC 6929. All these updates are considered to be included in this document.

[V2G20-2246] RADIUS accounting requirements specified in IETF RFC 2866 shall be implemented.

NOTE 6 IETF RFC 2866 has been updated by IETF RFC 2867, IETF RFC 5080 and IETF RFC 5997. All these updates are considered to be included in this document.

There are multiple other IETF RFCs that are necessary to implement RADIUS. This document does not list all of them. RFCs related to RADIUS and dated before the publication of this document should be considered for RADIUS implementation.

##### 7.5.1.2 Example of secure WLAN connection setup

This subclause uses RADIUS as a synonym for this type of security architecture.

Figure 10 shows an example of the steps (circled numbers) involved in establishing a connection for wireless power transfer (WPT) using RADIUS.

[IMAGE_DESCRIPTION]
Clause context: 7.5.1.2 Example of secure WLAN connection setup
Caption: © ISO 2022 – All rights reserved | Copied with the permission of ANSI on behalf of ISO in connection with USDOT National Electric Vehicle Infrastructure (NEVI) Formula Program. Copying not permitted. ©ISO. All rights reserved.
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_74_829_1043_1549.jpg
Diagram type: network_relationship
Normative status: illustrative

Short summary:
Illustration of a secure WLAN connection setup for EV charging using RADIUS, IEEE 802.1X, and EAP-TTLS.

Detailed description:
This diagram illustrates the network architecture and protocol flows for establishing a secure WLAN connection between EVs (EV1, EV2), EVSEs (EVSE1.1, EVSE1.2, EVSE2.1, EVSE2.2), and backend servers in the context of ISO 15118-20. It shows how IEEE 802.1X with EAP-TTLS is used for authentication, involving a standard WLAN access point, repeaters, a backend authentication server (AAA), a V2G app server (SECC), and a SE discovery server. The connections use various protocols including IP + UDP + SDP, IP + TLS + V2GP, and WPA2 Enterprise.

Entities:
- EV1
- EV2
- EVSE1.1
- EVSE1.2
- EVSE2.1
- EVSE2.2
- Standard WLAN access point
- repeater
- backend authentication server (AAA)
- V2G app server (SECC)
- SE discovery server
- EVCC

Relations:
- EVs connect to EVSEs via WPA2 Enterprise + EAP-TTLS (IEEE 802.1X).
- EVSEs communicate with the V2G app server (SECC) using IP + UDP + SDP or IP + TLS + V2GP.
- The V2G app server interacts with the backend authentication server for user authentication.
- The SE discovery server communicates with the V2G app server.

Protocol elements:
- IEEE 802.1X
- EAP-TTLS
- WPA2 Enterprise
- IP + UDP + SDP
- IP + TLS + V2GP
- Ethernet + EAP-TTLS
- Ethernet + IP + TLS + V2P
- Ethernet + IP + UDP + SDP
- SSID
- RADIUS
- backend authentication server (AAA)

Security observations:
- IEEE 802.1X with EAP-TTLS provides strong authentication for secure WLAN connections.
- The use of WPA2 Enterprise ensures robust encryption for wireless communications.
- Backend authentication through AAA server adds an additional layer of security.

Attack surface hints:
- Potential vulnerabilities in IEEE 802.1X and EAP-TTLS implementations.
- Risk of interception or tampering in IP + UDP + SDP or IP + TLS + V2GP communications.
- Possible attacks on the backend authentication server if not properly secured.

Protocol relevance:
- This figure is crucial for understanding the secure WLAN connection setup process in ISO 15118-20.
- It highlights the importance of IEEE 802.1X and EAP-TTLS for authentication in EV charging networks.
- The diagram clarifies the roles of various entities and their interactions in establishing a secure connection.

Visible text:
- repeater (IP address...)
- IEEE 802.1X (WPA2 Enterprise + EAP-TTLS)
- backend authentication server (AAA) (singleton) (standard OS)
- «EVSE» EVSE1.1
- «EVSE» EVSE1.2
- «EVSE» EVSE2.1
- «EVSE» EVSE2.2
- Standard WLAN access point (with IEEE 802.1X support)
- SE discovery server (singleton)
- Operates Wifi 1: SSID 123 and Wifi 2: SSID 456
- V2G app server (singleton) (SECC)
- WPA2 Enterprise + EAP-TTLS (IEEE 802.1X)
- IP + UDP + SDP or IP + TLS + V2GP
- Ethernet + EAP-TTLS
- Ethernet + IP + TLS + V2P
- Ethernet + IP + UDP + SDP
- «EVCC» EVID1
- «EVCC» EVID2
- EV1
- EV2
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">© ISO 2022 – All rights reserved</div>


<div style="text-align: center;">Copied with the permission of ANSI on behalf of ISO in connection with USDOT National Electric Vehicle Infrastructure (NEVI) Formula Program. Copying not permitted. ©ISO. All rights reserved.</div>
