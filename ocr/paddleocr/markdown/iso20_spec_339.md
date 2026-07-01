[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 183 — Schema diagram - Scheduled_DC_CLReqControlModeType | The elements of this message are used according to Table 174. | Table 174 — Semantics and type definition for Scheduled_DC_CLReqControlModeType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_142_172_927_724.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of Scheduled_DC_CLReqControlModeType, detailing its extension properties related to energy requests and charging parameters.

Detailed description:
This schema diagram represents the Scheduled_DC_CLReqControlModeType within the ISO 15118-20 framework, focusing on its extension properties. It shows the hierarchical relationship between the base type and its extended attributes, which include various energy request parameters (EVTargetEnergyRequest, EVMaximumEnergyRequest, EVMinimumEnergyRequest) and charging parameters (EVTargetCurrent, EVTargetVoltage, EVMaximumChargePower, EVMinimumChargePower, EVMaximumChargeCurrent, EVMaximumVoltage, EVMinimumVoltage). These elements define the control mode's capabilities and constraints during DC charging sessions.

Entities:
- Scheduled_DC_CLReqControlModeType
- v2gci_ct:Scheduled_CLReqControlModeType

Relations:
- Scheduled_DC_CLReqControlModeType extends v2gci_ct:Scheduled_CLReqControlModeType
- Extension includes energy request and charging parameter attributes

Protocol elements:
- Scheduled_DC_CLReqControlModeType
- v2gci_ct:Scheduled_CLReqControlModeType
- EVTargetEnergyRequest
- EVMaximumEnergyRequest
- EVMinimumEnergyRequest
- EVTargetCurrent
- EVTargetVoltage
- EVMaximumChargePower
- EVMinimumChargePower
- EVMaximumChargeCurrent
- EVMaximumVoltage
- EVMinimumVoltage

Security observations:
- No direct security elements are depicted, but the integrity of these parameters is crucial for secure charging operations.

Attack surface hints:
- Potential tampering with energy request and charging parameters could lead to unsafe charging conditions.

Protocol relevance:
- This diagram is essential for understanding the data structure of control mode requests in DC charging, ensuring interoperability between EVCC and SECC.
- It provides clarity on the required and optional parameters for scheduling charging processes.

Visible text:
- Scheduled_DC_CLReqControlMod...
- v2gci_ct:Scheduled_CLReqControlModeType (extension)
- EVTargetEnergyRequest
- EVMaximumEnergyRequest
- EVMinimumEnergyRequest
- EVTargetCurrent
- EVTargetVoltage
- EVMaximumChargePower
- EVMinimumChargePower
- EVMaximumChargeCurrent
- EVMaximumVoltage
- EVMinimumVoltage
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 183 — Schema diagram - Scheduled_DC_CLReqControlModeType</div>


<div style="text-align: center;">The elements of this message are used according to Table 174.</div>


<div style="text-align: center;">Table 174 — Semantics and type definition for Scheduled_DC_CLReqControlModeType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVTargetEnergyRequest</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:The energy request of the EV it needs to fulfil the target SOC as specified by the owner.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMaximumEnergyRequest</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Maximum acceptable energy level of the EV.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMinimumEnergyRequest</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:The energy request of the EV it needs to fulfil the minimum SOC as specified by the owner.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVTargetCurrent</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Target current requested by the EV</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVTargetVoltage</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Target voltage requested by the EV.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMaximumChargePower</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Maximum charge power allowed by the EV.</td></tr></table>