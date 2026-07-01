[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 28 — Single SECC communication architecture
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_175_183_1059_771.jpg
Diagram type: architecture_diagram
Normative status: illustrative

Short summary:
Illustrates a single SECC communication architecture where multiple EVSEs connect through a shared SECC and Access Point.

Detailed description:
The diagram depicts a single SECC communication architecture within an EV charging system. It shows multiple EVSEs (EVSE_1, EVSE_2, EVSE_3,..., EVSE_n) each connected to their respective EVs (EV_x, EV_y, EV_z) and EVCCs (EVCC_x, EVCC_y, EVCC_z). All EVSEs are linked to a central SECC, which in turn connects to a shared Access Point (AP). This setup facilitates communication between the EVs/EVCCs and the SECC via the AP, enabling coordinated charging operations under the ISO 15118-20 framework.

Entities:
- EVSE_1
- EVSE_2
- EVSE_3
- EVSE_n
- EV_x
- EV_y
- EV_z
- EVCC_x
- EVCC_y
- EVCC_z
- SECC
- AP

Relations:
- EVSEs connect to their respective EVs and EVCCs
- All EVSEs are connected to a central SECC
- SECC is connected to a shared Access Point
- Communication paths exist between EVSEs, EVCCs, SECC, and AP

Protocol elements:
- EVSE
- EVCC
- SECC
- Access Point (AP)
- Communication links
- Shared SECC architecture

Security observations:
- Centralized SECC may become a single point of failure or attack
- Shared AP could introduce vulnerabilities if not properly secured
- Communication channels between EVSEs, EVCCs, and SECC need to be protected against eavesdropping and tampering

Attack surface hints:
- Potential attacks on the central SECC affecting all connected EVSEs
- Risks associated with the shared AP impacting overall system security
- Interception or manipulation of data between EVSEs, EVCCs, and SECC

Protocol relevance:
- This architecture is crucial for understanding how multiple EVSEs can operate under a unified SECC control in ISO 15118-20
- It highlights the importance of secure communication pathways in maintaining the integrity of EV charging operations
- The design impacts the scalability and reliability of EV charging networks adhering to the standard

Visible text:
- Figure 28 — Single SECC communication architecture
- EVSE_1
- EVSE_2
- EVSE_3
- EVSE_n
- EV_x
- EV_y
- EV_z
- EVCC_x
- EVCC_y
- EVCC_z
- SECC
- AP
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 28 — Single SECC communication architecture</div>


###### 7.10.1.2.2 Multiple SECC communication architecture

Within a multiple SECC communication architecture, every EVSE has its own SECC. All the SECCs share a common WLAN AP with an individual SSID. See Figure 29.