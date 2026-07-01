[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 212 — Message sequence and session timing
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_74_159_1045_1311.jpg
Diagram type: sequence_diagram
Normative status: normative

Short summary:
Message timing and sequence flow between EVCC and SECC Application Layers in ISO 15118-20.

Detailed description:
This sequence diagram illustrates the timing and message flow between the EVCC Application Layer and the SECC Application Layer during request-response message pairs in ISO 15118-20. It shows the interaction involving timers, performance times, and transmission delays for both request and response messages. The diagram highlights the V2G_EVCC_Msg_Timer and V2G_SECC_Msg_Timer, which monitor timeouts, and the V2G_EVCC_Sequence_Performance_Time and V2G_SECC_Sequence_Performance_Time, which measure performance criteria. The A-Data.request, A-Data.indication, A-Data.response, and A-Data.confirmation messages are exchanged between the two layers, with delays and thresholds indicated for error and performance criteria.

Entities:
- EVCC Application Layer
- SECC Application Layer
- V2G_EVCC_Msg_Timer
- V2G_SECC_Msg_Timer
- V2G_EVCC_Sequence_Performance_Time
- V2G_SECC_Sequence_Performance_Time

Relations:
- A-Data.request from EVCC to SECC
- A-Data.indication from SECC to EVCC
- A-Data.response from SECC to EVCC
- A-Data.confirmation from EVCC to SECC
- V2G_EVCC_Msg_Timer and V2G_SECC_Msg_Timer monitoring timeouts
- V2G_EVCC_Sequence_Performance_Time and V2G_SECC_Sequence_Performance_Time measuring performance

Protocol elements:
- A-Data.request
- A-Data.indication
- A-Data.response
- A-Data.confirmation
- V2G_EVCC_Msg_Timer
- V2G_SECC_Msg_Timer
- V2G_EVCC_Sequence_Performance_Time
- V2G_SECC_Sequence_Performance_Time
- Request-Response Message Pair n-1, n, n+1
- Req-Message transmission delay
- Res-Message transmission delay

Security observations:
- Timers (V2G_EVCC_Msg_Timer, V2G_SECC_Msg_Timer) provide a mechanism to detect and handle timeouts, which could indicate potential network issues or malicious delays.
- Performance times (V2G_EVCC_Sequence_Performance_Time, V2G_SECC_Sequence_Performance_Time) help ensure timely message processing, which is crucial for maintaining secure and reliable communication.

Attack surface hints:
- Potential for denial-of-service attacks through deliberate message delays affecting the Req-Message and Res-Message transmission delays.
- External factors impacting the V2G_EVCC_Msg_Timer and V2G_SECC_Msg_Timer could lead to incorrect state transitions or protocol failures.

Protocol relevance:
- This diagram is essential for understanding the timing and sequence of message exchanges in ISO 15118-20, ensuring reliable and secure communication between EVCC and SECC.
- It provides insight into how timeouts and performance times are managed, which is critical for the robustness of the EV charging protocol.

Visible text:
- EVCC Application Layer
- SECC Application Layer
- A-Data.request
- A-Data.indication
- A-Data.response
- A-Data.confirmation
- V2G_EVCC_Msg_Timer
- V2G_SECC_Msg_Timer
- V2G_EVCC_Sequence_Performance_Time
- V2G_SECC_Sequence_Performance_Time
- Req-Message transmission delay
- Res-Message transmission delay
- Threshold: Timeout (Error Criteria)
- Threshold: Performance Time (Performance Criteria)
- Timer
- Request-Response Message Pair n-1
- Request-Response Message Pair n
- Request-Response Message Pair n+1
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 212 — Message sequence and session timing</div>


###### 8.5.4.1.1 EVCC timing for request-response message pairs

[V2G20-436]

The EVCC shall set the timeout V2G_EVCC_Msg_Timeout depending on the value MessageType as defined in Table 215, reset the V2G_EVCC_Msg_Timer and start monitoring the V2G_EVCC_Msg_Timer when it sends a request message.



NOTE 1 In this document sending a request message is described by A-Data.request.