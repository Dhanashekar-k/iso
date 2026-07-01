####### 8.3.5.5.7.4 BPT_Scheduled_DC_CLReqControlModeType

[V2G20-1770] The SECC and the EVCC shall implement this type as defined in Table 180 and Figure 189.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.5.7.4 BPT_Scheduled_DC_CLReqControlModeType
Caption: Figure 189 — Schema diagram - BPT_Scheduled_DC_CLReqControlModeType
The elements of this message are used according to Table 180. | Table 180 — Semantics and type definition for BPT_Scheduled_DC_CLReqControlModeType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_160_300_916_995.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of BPT_Scheduled_DC_CLReqControlModeType, detailing its relationship with Scheduled_DC_CLReqControlModeType and its various energy, power, current, and voltage parameters.

Detailed description:
The schema diagram represents the BPT_Scheduled_DC_CLReqControlModeType, which extends Scheduled_DC_CLReqControlModeType. It includes parameters for energy requests (EVTargetEnergyRequest, EVMaximumEnergyRequest, EVMinimumEnergyRequest), current and voltage targets (EVTargetCurrent, EVTargetVoltage), charge power limits (EVMaximumChargePower, EVMinimumChargePower), charge current and voltage limits (EVMaximumChargeCurrent, EVMaximumVoltage, EVMinimumVoltage), and discharge power and current limits (EVMaximumDischargePower, EVMinimumDischargePower, EVMaximumDischargeCurrent). This structure is crucial for defining control modes in DC charging sessions under ISO 15118-20.

Entities:
- BPT_Scheduled_DC_CLReqControlModeType
- Scheduled_DC_CLReqControlModeType

Relations:
- BPT_Scheduled_DC_CLReqControlModeType extends Scheduled_DC_CLReqControlModeType
- Parameters are grouped under energy requests, current/voltage targets, charge power/current/voltage limits, and discharge power/current limits

Protocol elements:
- BPT_Scheduled_DC_CLReqControlModeType
- Scheduled_DC_CLReqControlModeType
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
- EVMaximumDischargePower
- EVMinimumDischargePower
- EVMaximumDischargeCurrent

Security observations:
- The schema defines critical parameters for secure and controlled DC charging sessions, ensuring that both EVCC and SECC adhere to agreed-upon limits.

Attack surface hints:
- Potential manipulation of energy, power, current, or voltage parameters could lead to unsafe charging conditions or unauthorized energy transfer.

Protocol relevance:
- This figure is essential for understanding how BPT_Scheduled_DC_CLReqControlModeType structures data for DC charging control modes.
- It clarifies the parameters that must be implemented by both SECC and EVCC as per ISO 15118-20 requirements.

Visible text:
- BPT_Scheduled_DC_CLReqControlModeType
- Scheduled_DC_CLReqControlModeType (extension)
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
- EVMaximumDischargePower
- EVMinimumDischargePower
- EVMaximumDischargeCurrent
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 189 — Schema diagram - BPT_Scheduled_DC_CLReqControlModeType The elements of this message are used according to Table 180.</div>


<div style="text-align: center;">Table 180 — Semantics and type definition for BPT_Scheduled_DC_CLReqControlModeType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVTargetEnergyRequest</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:The energy request of the EV it needs to fulfil the target SOC as specified by the owner.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMaximumEnergyRequest</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Maximum acceptable energy level of the EV.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMinimumEnergyRequest</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:The energy request of the EV it needs to fulfil the minimum SOC as specified by the owner.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVTargetCurrent</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Target current requested by the EV</td></tr></table>

## 344 

Copied with the permission of ANSI on behalf of ISO in connection with USDOT National Electric Vehicle Infrastructure (NEVI) Formula Program. Copying not permitted. ©ISO. All rights reserved.