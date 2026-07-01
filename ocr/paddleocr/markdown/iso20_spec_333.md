[V2G20-2661] The SECC shall only send MinimumSOC that is less than or equal to TargetSOC.

[V2G20-2667] If the EVCC selected the service parameter "MobilityNeedsMode" set to 2 and the SECC received new values for departure time, target SOC or minimum SOC from a secondary actor, the SECC shall include those updated values in DepartureTime, TargetSOC or MinimumSOC, respectively. If TargetSOC or MinimumSOC are included, then the SECC shall also include AckMaxDelay.

[V2G20-2668] If the EVCC selected the service parameter MobilityNeedsMode set to 2 and receives a AC_ChargeLoopRes message with DepartureTime, TargetSOC or MinimumSOC, and if the EVCC accepts this DepartureTime, TargetSOC or MinimumSOC, then the EVCC shall send updated values in a AC_ChargeLoopReq within the number of seconds stated in AckMaxDelay of AC_ChargeLoopRes.

[V2G20-2669] If the EVCC selected the service parameter MobilityNeedsMode set to 2 and EVCC receives a AC_ChargeLoopRes message with DepartureTime, TargetSOC or MinimumSOC, and if the EVCC cannot accept this DepartureTime, TargetSOC or MinimumSOC, e.g. for internal reasons, then the EVCC shall send different values in a AC_ChargeLoopReq than the values in AC_ChargeLoopRes within the number of seconds stated in AckMaxDelay of AC_ChargeLoopRes.

####### 8.3.5.4.7.6 BPT_Scheduled_AC_CLResControlModeType

This type contains all elements of the ACBidirectionalControlRes message that are only required in case the control mode Scheduled is chosen.

[V2G20-1767] The SECC and the EVCC shall implement this type as defined in Figure 179 and Table 170.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.4.7.6 BPT_Scheduled_AC_CLResControlModeType
Caption: Figure 179 — Schema diagram - BPT_Scheduled_AC_CLResControlModeType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_177_906_923_1406.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of BPT_Scheduled_AC_CLResControlModeType, detailing power-related parameters for scheduled control mode in AC bidirectional charging.

Detailed description:
The schema diagram represents the data structure of BPT_Scheduled_AC_CLResControlModeType, which extends Scheduled_AC_CLResControlModeType. It includes various power parameters such as target active/reactive power for different phases (L1, L2, L3) and present active power values. This structure is crucial for defining the scheduled control mode within the ACBidirectionalControlRes message, ensuring proper communication between the EVCC and SECC during bidirectional charging sessions.

Entities:
- BPT_Scheduled_AC_CLResControlModeType
- Scheduled_AC_CLResControlModeType
- EVSETargetActivePower
- EVSETargetReactivePower
- EVSEPresentActivePower

Relations:
- BPT_Scheduled_AC_CLResControlModeType extends Scheduled_AC_CLResControlModeType
- Scheduled_AC_CLResControlModeType includes multiple power parameters

Protocol elements:
- ACBidirectionalControlRes message
- Scheduled control mode
- EVCC
- SECC
- target active power
- target reactive power
- present active power
- phases L1, L2, L3

Security observations:
- The schema ensures consistent data representation for secure power parameter exchange.
- Proper implementation of the schema helps prevent data misinterpretation attacks.

Attack surface hints:
- Potential vulnerabilities if power parameters are tampered with during transmission.
- Trust boundary between EVCC and SECC where accurate power data is critical.

Protocol relevance:
- This figure is essential for understanding the data structure used in scheduled control mode for AC bidirectional charging.
- It provides clarity on how power parameters are organized and communicated between the EVCC and SECC.

Visible text:
- Scheduled_AC_CLResControlModeType (extension)
- BPT_Scheduled_AC_CLResControlModeType
- EVSETargetActivePower
- EVSETargetActivePower_L2
- EVSETargetActivePower_L3
- EVSETargetReactivePower
- EVSETargetReactivePower_L2
- EVSETargetReactivePower_L3
- EVSEPresentActivePower
- EVSEPresentActivePower_L2
- EVSEPresentActivePower_L3
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 179 — Schema diagram - BPT_Scheduled_AC_CLResControlModeType</div>
