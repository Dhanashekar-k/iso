If the EVCC identifies any error it shall indicate a Data-Link error (D-LINK_ERROR.request()) and continue with [V2G20-014].

[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 8 — Overview V2G communication states EVCC
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_263_246_999_1420.jpg
Diagram type: state_machine
Normative status: normative

Short summary:
State machine overview of V2G communication states from the EVCC perspective in ISO 15118-20.

Detailed description:
This state machine diagram illustrates the sequential progression of V2G communication states from the EVCC's viewpoint within the ISO 15118-20 framework. It begins with IP address assignment, followed by SECC discovery, TCP/TLS connection establishment, and then enters the EVCC V2G communication session. The process concludes with TCP/TLS connection termination. The diagram also includes references to specific clauses and error handling mechanisms, emphasizing the structured flow and error resilience required for secure and reliable EV charging communications.

Entities:
- EVCC
- SECC
- TCP/TLS

Relations:
- IP address assignment leads to SECC discovery
- SECC discovery precedes TCP/TLS connection establishment
- TCP/TLS connection establishment enables EVCC V2G communication session
- EVCC V2G communication session ends with TCP/TLS connection termination

Protocol elements:
- IP address assignment
- SECC discovery
- TCP/TLS connection establishment
- EVCC V2G communication session
- TCP/TLS connection termination
- Data-Link error handling

Security observations:
- TLS is used for securing the communication channel between EVCC and SECC
- Error handling mechanisms are in place to manage data-link errors
- State transitions are clearly defined to ensure robustness against disruptions

Attack surface hints:
- Potential vulnerabilities during IP address assignment
- SECC discovery phase may expose the system to spoofing attacks
- TCP/TLS connection establishment is critical for preventing man-in-the-middle attacks

Protocol relevance:
- This figure is crucial for understanding the state transitions in V2G communication from the EVCC side
- It highlights the importance of secure connection establishment using TLS
- The diagram aids in identifying points where error handling and robustness checks are necessary

Visible text:
- Start
- [V2G20-014]
- IP address assignment [V2G20-016]
- [V2G20-018]
- SECC discovery [V2G20-019]
- [V2G20-1804]
- TCP/TLS connection establishment
- [V2G20-024]
- EVCC V2G communication session
- Stop
- [V2G20-025]
- TCP/TLS connection termination
- [V2G20-717], [V2G20-718], [V2G20-720]
- [V2G20-720]
- [V2G20-719]
- no communication
- no link
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 8 — Overview V2G communication states EVCC</div>


Figure 9 depicts the general communication states of the V2G communication from an SECC perspective. The following applies for the SECC: