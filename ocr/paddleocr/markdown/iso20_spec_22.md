[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 2 — Vehicle to grid communication document overview
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_144_166_1114_1201.jpg
Diagram type: protocol_stack
Normative status: normative

Short summary:
A layered protocol stack illustrating the ISO 15118-20 V2G communication architecture, showing how different layers interact within the OSI model.

Detailed description:
This diagram represents the layered architecture of the ISO 15118-20 V2G communication protocol, mapping it onto the OSI model. It shows the relationship between ISO 15118-20 and other ISO 15118 parts, detailing the application layer messages, EXI encoding, V2GTP transport protocol, and underlying TCP/UDP and IP networking layers. The V2G standardized service primitive interface acts as a boundary between ISO 15118-20 and lower-level protocols defined in ISO 15118-3 and -8.

Entities:
- ISO 15118-1
- ISO 15118-20
- ISO 15118-3
- ISO 15118-8
- V2G standardized service primitive interface

Relations:
- ISO 15118-20 interacts with OSI layers 3-7
- ISO 15118-3 and -8 handle OSI layers 1-2
- V2GTP uses TLS for secure transport
- TCP and UDP provide transport services for V2GTP

Protocol elements:
- OSI layer 7 application
- OSI layer 6 presentation
- OSI layer 5 session
- OSI layer 4 transport
- OSI layer 3 network
- OSI layer 2 data link
- OSI layer 1 physical
- application layer messages
- SDP
- EXI
- V2GTP
- TLS
- TCP
- UDP
- IP
- ICMP
- SLAAC

Security observations:
- TLS at OSI layer 4 ensures secure transport for V2GTP
- EXI encoding at OSI layer 6 may impact data integrity and confidentiality

Attack surface hints:
- Potential vulnerabilities in TCP/UDP could affect V2GTP
- EXI encoding and SDP at higher layers may introduce parsing attacks

Protocol relevance:
- This figure is crucial for understanding the layered approach of ISO 15118-20 in V2G communications.
- It clarifies the role of each protocol element in ensuring secure and efficient EV charging communication.

Visible text:
- ISO 15118-1
- application layer messages (8)
- SDP (7.10.1)
- EXI (7.9.1)
- V2GTP (7.8)
- TLS (7.7.3)
- TCP (7.7.1)
- UDP (7.7.2)
- IP, ICMP, SLAAC (7.6)
- V2G standardized service primitive interface
- ISO 1518-3
- ISO 15118-8
- OSI layer 7 application
- OSI layer 6 presentation
- OSI layer 5 session
- OSI layer 4 transport
- OSI layer 3 network
- OSI layer 2 data link
- OSI layer 1 physical
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 2 — Vehicle to grid communication document overview</div>


## 7 Basic requirements for V2G communication

### 7.1 General information

This document describes the realization of the V2G use case elements defined in ISO 15118-1.