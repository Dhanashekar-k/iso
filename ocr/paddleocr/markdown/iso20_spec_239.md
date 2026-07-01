by releasing the hand brake. In that way the ACDP_SystemStatus will provide concrete information about the root cause of a normal shut down process.

[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 92 — ACDP exception handling example on EVCC error
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_80_248_1059_939.jpg
Diagram type: sequence_diagram
Normative status: normative

Short summary:
Sequence diagram illustrating ACDP exception handling during an EVCC error, showing message exchanges between EVCC and SECC.

Detailed description:
This sequence diagram details the ACDP exception handling process triggered by an EVCC error, specifically focusing on the interaction between the EVCC and SECC. It begins with the Charging loop phase where DC_ChargeLoopReq and DC_ChargeLoopRes messages are exchanged. Upon detecting an EV Error, the system initiates the Current ramp down phase, followed by a normal power shutdown procedure. This involves sending PowerDeliveryReq with ChargeProgress=Stop, receiving PowerDeliveryRes with ResponseCode=Ok, then proceeding with ACDP_DisconnectReq and Res, and finally SessionStopReq and Res. On the right side, SystemStatus Payloadtype Messages are shown, indicating various states of EV_Status_ReadyToCharge and corresponding ResponseCodes, culminating in the End of SystemStatus.

Entities:
- EVCC
- SECC

Relations:
- EVCC sends DC_ChargeLoopReq to SECC
- SECC responds with DC_ChargeLoopRes to EVCC
- EVCC sends PowerDeliveryReq to SECC
- SECC responds with PowerDeliveryRes to EVCC
- EVCC sends ACDP_DisconnectReq to SECC
- SECC responds with ACDP_DisconnectRes to EVCC
- EVCC sends SessionStopReq to SECC
- SECC responds with SessionStopRes to EVCC
- EVCC sends SystemStatusReq to SECC
- SECC responds with SystemStatusRes to EVCC

Protocol elements:
- V2G Payloadtype Messages
- DC_ChargeLoopReq
- DC_ChargeLoopRes
- PowerDeliveryReq
- PowerDeliveryRes
- ACDP_DisconnectReq
- ACDP_DisconnectRes
- SessionStopReq
- SessionStopRes
- SystemStatusReq
- SystemStatusRes
- EV_Status_ReadyToCharge
- ResponseCode

Security observations:
- Message exchanges are part of a secure session established via TLS, ensuring confidentiality and integrity.
- The sequence ensures proper state transitions and error handling, reducing the risk of unexpected behavior.

Attack surface hints:
- Potential interception or manipulation of V2G Payloadtype Messages could disrupt the charging process.
- Improper handling of EV Errors might lead to vulnerabilities if not securely managed.

Protocol relevance:
- This diagram is crucial for understanding how the EVCC and SECC handle exceptions during the charging process according to ISO 15118-20.
- It highlights the importance of proper error handling and state management in maintaining a secure and reliable EV charging session.

Visible text:
- EVCC
- SECC
- Charging loop
- EV Error
- Start exception handling with normal power shutdown
- Current ramp down phase
- DC_ChargeLoopReq
- DC_ChargeLoopRes
- PowerDeliveryReq(ChargeProgress=Stop)
- PowerDeliveryRes(ResponseCode=Ok)
- ACDP_DisconnectReq()
- ACDP_DisconnectRes()
- SessionStopReq()
- SessionStopRes()
- SystemStatus Payloadtype Messages
- SystemStatusReq
- EV_Status_ReadyToCharge= True
- SystemStatusRes
- ResponseCode= OK
- EV_Status_ReadyToCharge= FALSE
- End of SystemStatus
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 92 — ACDP exception handling example on EVCC error</div>


In this sample EV initiated error case is due to RESS overtemperature therefore the

EVTechnicalStatus of the ACDP\_SystemStatusReq will show the following contents:

EVTechnicalStatus of the ACDP\_SystemStatusReq will show the following co.

- EVReadyToCharge
  = False;
  - EVImmobilizationRequest
  = True;
  - EVWLANStrength
  = -66 dBm;
  - EVCPStatus
  = C;
  - EVSOC
  = 74 %;
  - EVErrorCode
  = 4 (RESS overtemperature);
  - EVTimeout
  = False.

- ResponseCode = OK;
- EVSEMechanicalChargingDeviceStatus = EndPosition;
- EVSEReadyToCharge = True;
- EVSEIsolationStatus = Valid;
- EVSEDisabled = False;
- EVSEUtilityInterruptEvent = False;

Copied with the permission of ANSI on behalf of ISO in connection with USDOT National Electric Vehicle Infrastructure (NEVI) Formula Program. Copying not permitted. ©ISO. All rights reserved.