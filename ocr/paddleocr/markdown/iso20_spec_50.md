If the SECC identifies any error it shall indicate a data link error (D-LINK_ERROR.request()) and continue with [V2G20-721].

[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 9 — Overview V2G communication session states SECC
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_300_243_947_1481.jpg
Diagram type: state_machine
Normative status: normative

Short summary:
State machine illustrating the SECC's V2G communication session states during a charging session.

Detailed description:
This state machine diagram outlines the sequential states involved in establishing and managing a V2G communication session between the SECC and EVCC according to ISO 15118-20. It begins with IP address assignment, followed by SECC discovery, TLS connection establishment, and finally the active SECC V2G communication session. The diagram also includes error handling paths and concludes with TLS connection termination, leading to a 'no communication' state.

Entities:
- SECC
- EVCC
- TLS connection
- IP address assignment

Relations:
- IP address assignment leads to SECC discovery
- SECC discovery leads to TLS connection establishment
- TLS connection establishment leads to SECC V2G communication session
- SECC V2G communication session ends with TLS connection termination

Protocol elements:
- V2G20-721
- V2G20-026
- V2G20-027
- V2G20-030
- V2G20-031
- V2G20-033
- V2G20-034
- V2G20-723
- V2G20-032
- V2G20-724
- V2G20-725
- V2G20-726
- V2G20-727
- TLS
- IP address assignment
- SECC discovery
- SECC V2G communication session
- TLS connection termination

Security observations:
- TLS connection establishment ensures secure communication between SECC and EVCC
- Error handling paths ([V2G20-723], [V2G20-032]) provide mechanisms to manage failures securely
- The final state of 'no communication' implies a secure disconnection process

Attack surface hints:
- IP address assignment phase may be vulnerable to IP spoofing attacks
- SECC discovery could be targeted for man-in-the-middle attacks if not properly secured
- TLS connection establishment is critical; failure here could expose sensitive data

Protocol relevance:
- This diagram is crucial for understanding the state transitions required for a successful V2G communication session
- It highlights the importance of secure TLS connections in maintaining the integrity of the charging session
- Error handling paths ensure robustness against potential issues during the session

Visible text:
- Start
- [V2G20-721]
- IP address assignment [V2G20-026]
- [V2G20-027]
- SECC discovery
- [V2G20-030]
- TLS connection establishment [V2G20-031]
- [V2G20-033]
- SECC V2G communication session
- Stop
- [V2G20-034]
- TLS connection termination
- [V2G20-724]
- [V2G20-725]
- [V2G20-727]
- no communication
- [V2G20-726]
- [V2G20-029]
- [V2G20-723]
- [V2G20-032]
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 9 — Overview V2G communication session states SECC</div>
