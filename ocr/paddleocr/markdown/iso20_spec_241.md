Figure 93 depicts an example EVSE error case during the processing of the DC_ChargeLoop message pair. The SECC will respond with DC_ChargeLoopRes with ResponseCode = FAILED to initiate the EV exception handling by sending a ACDP_DisconnectReq. In parallel the EV will send ACDP_SystemStatusReq in order to receive diagnostic information of the EVSE error cause.

[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 93 — ACDP Error handling on EVSE error
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_79_299_1057_778.jpg
Diagram type: sequence_diagram
Normative status: normative

Short summary:
Sequence diagram illustrating ACDP error handling on EVSE error during DC_ChargeLoop message exchange between EVCC and SECC.

Detailed description:
The diagram shows two sequences involving EVCC and SECC interactions. On the left, it depicts the handling of an EVSE error during the DC_ChargeLoop message pair. When an error occurs, the SECC responds with DC_ChargeLoopRes containing ResponseCode=FAILED. This triggers the EVCC to initiate exception handling by sending ACDP_DisconnectReq, followed by normal power shutdown through SessionStopReq. On the right, it shows SystemStatus Payloadtype Messages where the EVCC sends multiple SystemStatusReq messages to the SECC, each indicating EV_Status_ReadyToCharge=True but receiving SystemStatusRes with EVSEReadyToCharge=False, suggesting ongoing EVSE issues.

Entities:
- EVCC
- SECC

Relations:
- DC_ChargeLoopReq/Res
- ACDP_DisconnectReq/Res
- SessionStopReq/Res
- SystemStatusReq/Res

Protocol elements:
- V2G Payloadtype Messages
- SystemStatus Payloadtype Messages
- DC_ChargeLoop
- ACDP_Disconnect
- SessionStop
- ResponseCode
- EV_Status_ReadyToCharge
- EVSEReadyToCharge

Security observations:
- The diagram implies secure message exchanges using V2G Payloadtype and SystemStatus Payloadtype, ensuring integrity and confidentiality. However, the repeated failure responses could indicate a potential security issue or misconfiguration at the SECC side.

Attack surface hints:
- Potential interception or manipulation of DC_ChargeLoopRes with ResponseCode=FAILED could lead to unauthorized session termination. Repeated SystemStatusRes failures might expose vulnerabilities in the EVSE status reporting mechanism.

Protocol relevance:
- This figure is crucial for understanding how EVSE errors are handled during the charging loop, ensuring proper exception handling and session management. It also highlights the importance of continuous system status monitoring for diagnosing EVSE issues.

Visible text:
- EVCC
- SECC
- Charging loop
- Start exception handling with normal power shutdown
- V2G Payloadtype Messages
- DC_ChargeLoopReq
- DC_ChargeLoopRes
- ResponseCode=FAILED
- ACDP_DisconnectReq()
- ACDP_DisconnectRes()
- SessionStopReq()
- SessionStopRes()
- EVSE Error
- SystemStatus Payloadtype Messages
- SystemStatusReq
- EV_Status_ReadyToCharge=True
- SystemStatusRes
- ResponseCode=OK
- EVSEReadyToCharge=False
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 93 — ACDP Error handling on EVSE error</div>


##### 8.3.4.8 VAS messages

###### 8.3.4.8.1 Parking Status service

####### 8.3.4.8.1.1 VehicleCheckInReq/Res

######## 8.3.4.8.1.1.1 VehicleCheckInReq/Res handling

This message is used by a parking status service for approaching EV to get information about an EVSE. A particular application of this service is an automated valid parking system (AVPS). The main purpose of EV check in message is that EV gets information of the EV target position for optical auto parking. The reference point marked by parking guideline is recognized by optical sensor. Target offset, 3 dimensional distances between pad target point and reference point is provided by this message response. The EV will be able to know the target position by adding the target offset to the reference point. When EVs complete parking to the target space, the EVCC informs the SECC and will exit parking status.

NOTE These messages are part of the parking status service.

Further description about parking status service is provided in 8.4.3.2.7.

######## 8.3.4.8.1.1.2 VehicleCheckInReq

[V2G20-1298] The EVCC and the SECC shall implement the message elements as defined in Table 90 and Figure 94.