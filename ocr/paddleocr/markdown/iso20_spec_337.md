
<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEMaximumVoltage</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Maximum voltage the EVSE can deliver.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEMinimumVoltage</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Minimum voltage the EVSE can deliver with the expected accuracy.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEPowerRampLimitation</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Limitation of the power variation in %/min.</td></tr></table>

<div style="text-align: center;">8.3.5.5.3 Dynamic_DC_CLReqControlModeType</div>


This type contains all elements of the DC_ChargeLoopReq message that are only required in case the control mode Dynamic is chosen.

[V2G20-1762]

The SECC and the EVCC shall implement this type as defined in Figure 182 and Table 173.



[IMAGE_DESCRIPTION]
Clause context:
Caption: 8.3.5.5.3 Dynamic_DC_CLReqControlModeType | Figure 182 — Schema diagram - Dynamic_DC_CLReqControlModeType | Table 173 — Semantics and type definition for Dynamic_DC_CLReqControlModeType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_147_728_921_1227.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of Dynamic_DC_CLReqControlModeType used in ISO 15118-20 for dynamic control mode in DC charge loop requests.

Detailed description:
This schema diagram details the composition of the Dynamic_DC_CLReqControlModeType, which extends v2gci_ct:Dynamic_CLReqControlModeType. It includes elements like DepartureTime, energy requests (EVTargetEnergyRequest, EVMaximumEnergyRequest, EVMinimumEnergyRequest), and power/voltage/current limits (EVMaximumChargePower, EVMinimumChargePower, EVMaximumChargeCurrent, EVMaximumVoltage, EVMinimumVoltage). These elements define the parameters necessary for dynamic control mode during DC charging sessions between the EVCC and SECC.

Entities:
- Dynamic_DC_CLReqControlModeType
- v2gci_ct:Dynamic_CLReqControlModeType
- DepartureTime
- EVTargetEnergyRequest
- EVMaximumEnergyRequest
- EVMinimumEnergyRequest
- EVMaximumChargePower
- EVMinimumChargePower
- EVMaximumChargeCurrent
- EVMaximumVoltage
- EVMinimumVoltage

Relations:
- Dynamic_DC_CLReqControlModeType extends v2gci_ct:Dynamic_CLReqControlModeType
- DepartureTime, energy requests, and power/voltage/current limits are child elements of Dynamic_DC_CLReqControlModeType

Protocol elements:
- Dynamic_DC_CLReqControlModeType
- DC_ChargeLoopReq message
- control mode Dynamic
- EVCC
- SECC
- V2GTP

Security observations:
- The schema defines critical parameters for dynamic control mode, ensuring precise communication between EVCC and SECC.
- Proper implementation of these parameters is essential for maintaining secure and efficient charging sessions.

Attack surface hints:
- Potential tampering with energy requests or power limits could lead to unsafe charging conditions.
- Manipulation of DepartureTime might affect scheduling and grid management.

Protocol relevance:
- This figure is crucial for understanding how dynamic control mode parameters are structured in DC charging requests.
- It provides insight into the data elements that must be implemented by both EVCC and SECC for compliant ISO 15118-20 communication.

Visible text:
- Dynamic_DC_CLReqControlModeType
- v2gci_ct:Dynamic_CLReqControlModeType (extension)
- DepartureTime
- EVTargetEnergyRequest
- EVMaximumEnergyRequest
- EVMinimumEnergyRequest
- EVMaximumChargePower
- EVMinimumChargePower
- EVMaximumChargeCurrent
- EVMaximumVoltage
- EVMinimumVoltage
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 182 — Schema diagram - Dynamic_DC_CLReqControlModeType</div>


The elements of this message are used according to Table 173.

<div style="text-align: center;">Table 173 — Semantics and type definition for Dynamic_DC_CLReqControlModeType</div>
