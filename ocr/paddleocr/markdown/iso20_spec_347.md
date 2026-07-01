[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 188 — Schema diagram - BPT_Dynamic_DC_CLReqControlModeType
The elements of this message are used according to Table 179. | Table 179 — Semantics and type definition for BPT_Dynamic_DC_CLReqControlModeType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_167_174_930_921.jpg
Diagram type: certificate_structure
Normative status: normative

Short summary:
Schema diagram illustrating the structure of BPT_Dynamic_DC_CLReqControlModeType, detailing its elements for EV charging control mode requests.

Detailed description:
This schema diagram represents the hierarchical structure of the BPT_Dynamic_DC_CLReqControlModeType message, which is crucial for defining control mode requests in dynamic DC charging scenarios under ISO 15118-20. It shows various parameters such as energy requests, charge/discharge power limits, current and voltage constraints, and V2X energy requests. These elements are organized within the message structure to facilitate precise communication between the EVCC and SECC during charging sessions.

Entities:
- BPT_Dynamic_DC_CLReqControlModeType
- Dynamic_DC_CLReqControlModeType
- DepartureTime
- EVTargetEnergyRequest
- EVMaximumEnergyRequest
- EVMinimumEnergyRequest
- EVMaximumChargePower
- EVMinimumChargePower
- EVMaximumChargeCurrent
- EVMaximumVoltage
- EVMinimumVoltage
- EVMaximumDischargePower
- EVMinimumDischargePower
- EVMaximumDischargeCurrent
- EVMaximumV2XEnergyRequest
- EVMinimumV2XEnergyRequest

Relations:
- BPT_Dynamic_DC_CLReqControlModeType extends Dynamic_DC_CLReqControlModeType
- Dynamic_DC_CLReqControlModeType contains multiple child elements specifying energy, power, current, and voltage parameters

Protocol elements:
- BPT_Dynamic_DC_CLReqControlModeType
- Dynamic_DC_CLReqControlModeType
- message structure
- control mode request
- energy request
- power limits
- current limits
- voltage limits
- V2X energy request

Security observations:
- The detailed structure ensures precise parameter exchange, reducing ambiguity and potential misinterpretation in secure charging communications.
- Well-defined limits and requests help prevent overcharging or unsafe conditions.

Attack surface hints:
- Potential manipulation of energy/power/current/voltage limits could lead to unsafe charging conditions.
- Tampering with V2X energy requests might disrupt grid stability.

Protocol relevance:
- This figure is essential for understanding how control mode requests are structured in dynamic DC charging, ensuring compatibility and safety.
- It provides clarity on the parameters that must be communicated between the EVCC and SECC for effective session management.

Visible text:
- BPT_Dynamic_DC_CLReqControlModeType
- Dynamic_DC_CLReqControlModeType (extension)
- DepartureTime
- EVTargetEnergyRequest
- EVMaximumEnergyRequest
- EVMinimumEnergyRequest
- EVMaximumChargePower
- EVMinimumChargePower
- EVMaximumChargeCurrent
- EVMaximumVoltage
- EVMinimumVoltage
- EVMaximumDischargePower
- EVMinimumDischargePower
- EVMaximumDischargeCurrent
- EVMaximumV2XEnergyRequest
- EVMinimumV2XEnergyRequest
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 188 — Schema diagram - BPT_Dynamic_DC_CLReqControlModeType The elements of this message are used according to Table 179.</div>


<div style="text-align: center;">Table 179 — Semantics and type definition for BPT_Dynamic_DC_CLReqControlModeType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>DepartureTime</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:unsignedInt</td><td style='text-align: center; word-wrap: break-word;'>Optional:This element is used to indicate when the EV intends to finish the charging process.The value is encoded in seconds since the TimeStamp of the message header (see [V2G20-2104]).</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVTargetEnergyRequest</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>The energy request of the EV it needs to fulfil the target SOC as specified by the owner.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMaximumEnergyRequest</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Maximum acceptable energy level of the EV.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMinimumEnergyRequest</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>The energy request of the EV it needs to fulfil the minimum SOC as specified by the owner.</td></tr></table>