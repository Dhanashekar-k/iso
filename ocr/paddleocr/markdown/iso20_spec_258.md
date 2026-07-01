###### 8.3.5.3.13 Dynamic_SEReqControlModeType

This type contains all elements of the ScheduleExchangeReq message that are only required in case the control mode "Dynamic" is chosen.

[V2G20-1755]

The SECC and the EVCC shall implement this type as defined in Table 107 and Figure 110.



[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.13 Dynamic_SEReqControlModeType
Caption: Figure 110 — Schema diagram - Dynamic_SEReqControlModeType | Table 107 — Semantics and type definition for Dynamic_SEReqControlModeType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_274_369_986_754.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of Dynamic_SEReqControlModeType for ISO 15118-20, detailing its elements and their relationships.

Detailed description:
This schema diagram illustrates the structure of Dynamic_SEReqControlModeType, a specialized data type within the ScheduleExchangeReq message for dynamic control mode in ISO 15118-20. It shows the hierarchical relationship between the main type and its constituent elements, including DepartureTime, MinimumSOC, TargetSOC, EVTargetEnergyRequest, EVMaximumEnergyRequest, EVMinimumEnergyRequest, EVMaximumV2XEnergyRequest, and EVMinimumV2XEnergyRequest. Each element represents specific parameters necessary for negotiating energy transfer under dynamic conditions between the EVCC and SECC.

Entities:
- Dynamic_SEReqControlModeType
- DepartureTime
- MinimumSOC
- TargetSOC
- EVTargetEnergyRequest
- EVMaximumEnergyRequest
- EVMinimumEnergyRequest
- EVMaximumV2XEnergyRequest
- EVMinimumV2XEnergyRequest

Relations:
- Dynamic_SEReqControlModeType contains DepartureTime, MinimumSOC, TargetSOC, EVTargetEnergyRequest, EVMaximumEnergyRequest, EVMinimumEnergyRequest, EVMaximumV2XEnergyRequest, and EVMinimumV2XEnergyRequest.

Protocol elements:
- Dynamic_SEReqControlModeType
- ScheduleExchangeReq
- EVCC
- SECC
- control_mode
- energy_request

Security observations:
- The schema does not directly indicate security mechanisms but implies the need for secure parameter exchange during dynamic control mode negotiations.

Attack surface hints:
- Potential tampering with energy request parameters could disrupt charging sessions.
- Manipulation of SOC values might lead to incorrect charging behavior.

Protocol relevance:
- This figure is crucial for understanding how dynamic control mode parameters are structured and exchanged between EVCC and SECC in ISO 15118-20.
- It provides insight into the negotiation process for energy requests under dynamic conditions.

Visible text:
- Dynamic_SEReqControlModeType
- DepartureTime
- MinimumSOC
- TargetSOC
- EVTargetEnergyRequest
- EVMaximumEnergyRequest
- EVMinimumEnergyRequest
- EVMaximumV2XEnergyRequest
- EVMinimumV2XEnergyRequest
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 110 — Schema diagram - Dynamic_SEReqControlModeType</div>


The elements of this message are used according to Table 107.

<div style="text-align: center;">Table 107 — Semantics and type definition for Dynamic_SEReqControlModeType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>DepartureTime</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:unsignedInt</td><td style='text-align: center; word-wrap: break-word;'>This element is used to indicate when the EV intends to finish the energy transfer process.The value is encoded in seconds since the TimeStamp of the message header (see [V2G20-2104]).</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>MinimumSOC</td><td style='text-align: center; word-wrap: break-word;'>simpleType:percentValueTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional:Minimum State of Charge EV needs to keep throughout the charging session.Mandatory when service parameter MobilityNeedsMode was set to 2.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>TargetSOC</td><td style='text-align: center; word-wrap: break-word;'>simpleType:percentValueTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional:Target State of Charge of the EV Battery EV needs after charging.Mandatory when service parameter MobilityNeedsMode was set to 2.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVTargetEnergyRequest</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>The energy request of the EV it needs to fulfil the target SOC as specified by the owner.</td></tr></table>