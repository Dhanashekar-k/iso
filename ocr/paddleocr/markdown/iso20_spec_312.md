
<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td rowspan="3">EVPresentReactivePower_L3</td><td style='text-align: center; word-wrap: break-word;'>complexType:</td><td style='text-align: center; word-wrap: break-word;'>Optional:</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>RationalNumberType</td><td rowspan="2">Present reactive power achieved by the EV on phase L3 (as defined in 8.3.5.2.2)</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>refer to 8.3.5.3.8</td></tr></table>

###### 8.3.5.4.4 Scheduled_AC_CLReqControlModeType

This type contains all elements of the AC_ChargeLoopReq message that are only required in case the control mode Scheduled is chosen.

[V2G20-1757]

The SECC and the EVCC shall implement this type as defined in Table 162 and Figure 171.



[IMAGE_DESCRIPTION]
Clause context: 8.3.5.4.4 Scheduled_AC_CLReqControlModeType
Caption: Figure 171 — Schema diagram - Scheduled_AC_CLReqControlModeType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_172_528_993_1327.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of Scheduled_AC_CLReqControlModeType used in ISO 15118-20 for AC charge loop requests.

Detailed description:
This schema diagram details the Scheduled_AC_CLReqControlModeType, which is a specialized data structure within the AC_ChargeLoopReq message for the Scheduled control mode. It includes elements specifying energy requests (target, maximum, minimum) and power limits (maximum, minimum) across phases L1, L2, and L3. Additionally, it captures present active and reactive power values for each phase. This structure is crucial for defining the parameters the EVCC sends to the SECC during scheduled AC charging sessions.

Entities:
- Scheduled_AC_CLReqControlModeType
- EVTargetEnergyRequest
- EVMaximumEnergyRequest
- EVMinimumEnergyRequest
- EVMaximumChargePower
- EVMaximumChargePower_L2
- EVMaximumChargePower_L3
- EVMinimumChargePower
- EVMinimumChargePower_L2
- EVMinimumChargePower_L3
- EVPresentActivePower
- EVPresentActivePower_L2
- EVPresentActivePower_L3
- EVPresentReactivePower
- EVPresentReactivePower_L2
- EVPresentReactivePower_L3

Relations:
- Scheduled_AC_CLReqControlModeType contains EVTargetEnergyRequest, EVMaximumEnergyRequest, EVMinimumEnergyRequest
- Scheduled_AC_CLReqControlModeType contains multiple instances of EVMaximumChargePower per phase
- Scheduled_AC_CLReqControlModeType contains multiple instances of EVMinimumChargePower per phase
- Scheduled_AC_CLReqControlModeType contains multiple instances of EVPresentActivePower per phase
- Scheduled_AC_CLReqControlModeType contains multiple instances of EVPresentReactivePower per phase

Protocol elements:
- AC_ChargeLoopReq
- Scheduled control mode
- EVCC
- SECC
- energy request fields
- power limit fields
- phase-specific power fields

Security observations:
- No direct security elements are depicted, but the integrity and authenticity of these fields are critical for secure charging operations.
- The schema ensures that all necessary parameters are included, reducing the risk of missing or tampered data.

Attack surface hints:
- Potential manipulation of energy and power values could lead to incorrect charging behavior.
- External interfaces where these messages are exchanged may require additional validation and encryption.

Protocol relevance:
- This figure is essential for understanding how the Scheduled control mode's specific requirements are communicated between the EVCC and SECC.
- It provides a clear definition of the data structure expected in the AC_ChargeLoopReq message under the Scheduled control mode.

Visible text:
- Scheduled_AC_CLReqControlMod...
- v2gci_ct:Scheduled_CLReqControlModeType (extension)
- EVTargetEnergyRequest
- EVMaximumEnergyRequest
- EVMinimumEnergyRequest
- EVMaximumChargePower
- EVMaximumChargePower_L2
- EVMaximumChargePower_L3
- EVMinimumChargePower
- EVMinimumChargePower_L2
- EVMinimumChargePower_L3
- EVPresentActivePower
- EVPresentActivePower_L2
- EVPresentActivePower_L3
- EVPresentReactivePower
- EVPresentReactivePower_L2
- EVPresentReactivePower_L3
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 171 — Schema diagram - Scheduled_AC_CLReqControlModeType</div>


The elements of this message are used according to Table 162.