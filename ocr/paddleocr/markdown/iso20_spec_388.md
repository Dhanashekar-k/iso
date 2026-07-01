[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 213 — CommunicationSetup timing
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_144_174_1134_1295.jpg
Diagram type: sequence_diagram
Normative status: normative

Short summary:
Sequence diagram illustrating the timing and message flow during the communication session setup between EVCC and SECC Application Layers.

Detailed description:
This sequence diagram details the communication session setup process within the ISO 15118-20 framework, focusing on the interaction between the EVCC Application Layer and the SECC Application Layer. It shows the progression from link establishment to TCP/TLS connection setup, followed by the exchange of SessionSetup messages. Timers and timeouts are depicted to ensure proper synchronization and error handling during the session setup phase.

Entities:
- EVCC Application Layer
- SECC Application Layer

Relations:
- LINK_READY indication between EVCC and SECC
- TCP/TLS connection establishment
- SessionSetupReq and SessionSetupRes message exchange

Protocol elements:
- TCP/TLS connection
- SessionSetupReq
- SessionSetupRes
- V2G_EVCC_CommunicationSetup_Timer
- V2G_SECC_CommunicationSetup_Timer
- A-Data.confirmation
- DLINKSTATUS=Linkeestablished

Security observations:
- TLS is used for secure communication
- Timers are implemented to manage session setup timeouts, enhancing security against potential delays or attacks

Attack surface hints:
- Potential interception points at the TCP/TLS connection stage
- Possible manipulation of SessionSetup messages if timers are not properly managed

Protocol relevance:
- This diagram is crucial for understanding the timing constraints and message flow during the initial communication session setup.
- It highlights the importance of timers in managing session setup processes and ensuring protocol compliance.

Visible text:
- EVCC Application Layer
- SECC Application Layer
- LINK_READY indication (DLINKSTATUS=Linkeestablished)
- TCP/TLS connection established
- A-Data.confirmation (SessionSetupReq)
- A-Data.confirmation (SessionSetupRes)
- time
- V2G_EVCC_CommunicationSetup_Timer
- V2G_SECC_CommunicationSetup_Timer
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 213 — CommunicationSetup timing</div>


###### 8.5.5.1.1 EVCC Timing for communication session setup

[V2G20-2295] If the EVCC receives an SDP response message with parameter DiagStatus equal to "Ongoing" for the first time it shall start the timer V2G_EVCC_Ongoing_Timer and wait