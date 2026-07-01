# Road vehicles — Vehicle to grid communication interface — Part 20: Network and application protocol requirements

## 1 Scope

This document specifies the communication between the electric vehicle (EV), including battery electric vehicle (BEV) and plug-in hybrid electric vehicle (PHEV), and the electric vehicle supply equipment (EVSE). The application layer messages defined in this document are designed to support the electricity power transfer between an EV and an EVSE.

This document defines the communication messages and sequence requirements for bidirectional power transfer.

This document furthermore defines requirements of wireless communication for both conductive charging and wireless charging as well as communication requirements for automatic connection device and information services about charging and control status.

The purpose of this document is to detail the communication between an electric vehicle communication controller (EVCC) and a supply equipment communication controller (SECC). Aspects are specified to detect a vehicle in a communication network and enable an Internet Protocol (IP) based communication between the EVCC and the SECC (see Figure 1).

[IMAGE_DESCRIPTION]
Clause context: 1 Scope
Caption: 2 message definition considers use cases defined for communication between SECC to SA | Figure 1 — Communication relationship among the EVCC, SECC and SA
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_140_937_1111_1083.jpg
Diagram type: architecture_diagram
Normative status: illustrative

Short summary:
Illustrates the communication relationship among EVCC, SECC, and SA in the ISO 15118-20 framework.

Detailed description:
The diagram depicts the architectural relationship within the ISO 15118-20 standard, focusing on the communication pathways between the Electric Vehicle Communication Controller (EVCC), the Supply Equipment Communication Controller (SECC), and the Secondary Actor (SA). It shows a direct communication link between the EVCC and SECC, indicating their primary interaction for establishing and managing charging sessions. Additionally, it highlights a secondary, potentially indirect or less frequent, communication path between the SECC and the SA, suggesting the involvement of external entities in the charging process. This setup underpins the secure and efficient exchange of data necessary for EV charging operations.

Entities:
- Electric vehicle communication controller (EVCC)
- Supply equipment communication controller (SECC)
- Secondary actor (SA)

Relations:
- Direct communication link between EVCC and SECC
- Indirect or secondary communication path between SECC and SA

Protocol elements:
- Communication links
- EVCC
- SECC
- SA
- ISO 15118-20 communication framework

Security observations:
- The direct link between EVCC and SECC implies a need for strong mutual authentication and encryption mechanisms.
- The secondary path involving SA suggests additional trust boundaries and potential points for secure data exchange protocols.

Attack surface hints:
- Potential vulnerabilities at the EVCC-SECC interface if not properly secured.
- Possible attack vectors through the SA-SECC interaction due to its secondary nature.

Protocol relevance:
- This figure is crucial for understanding the foundational communication architecture in ISO 15118-20.
- It clarifies the roles and interactions of key entities involved in EV charging communications.

Visible text:
- Electric vehicle communication controller (EVCC)
- Supply equipment communication controller (SECC)
- Secondary actor (SA)
- Key
- 1
- 2
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">2 message definition considers use cases defined for communication between SECC to SA</div>


<div style="text-align: center;">Figure 1 — Communication relationship among the EVCC, SECC and SA</div>


This document defines messages, data model, XML/EXI-based data representation format, usage of V2GTP, TLS, TCP and IPv6. These requirements belong to the 3 $ ^{rd} $ until the 7 $ ^{th} $ OSI layer model. In addition, the document describes main service sequences of conductive charging, wireless power transfer and bidirectional power transfer, and how data link layer services can be accessed from an OSI layer 3 perspective.

## 2 Normative references

The following documents are referred to in the text in such a way that some or all of their content constitutes requirements of this document. For dated references, only the edition cited applies. For undated references, the latest edition of the referenced document (including any amendments) applies.

ISO 3780, Road vehicles – World Manufacturer Identifier (WMI) code

ISO 4217, Codes for the representation of currencies