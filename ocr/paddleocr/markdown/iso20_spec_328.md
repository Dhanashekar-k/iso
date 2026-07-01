[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 177 — Schema diagram - BPT_Scheduled_AC_CLReqControlModeType
The elements of this message are used according to Table 168. | Table 168 — Semantics and type definition for BPT_Scheduled_AC_CLReqControlModeType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_209_163_1001_1266.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of BPT_Scheduled_AC_CLReqControlModeType, detailing its elements related to energy requests, charge power limits, present power states, and discharge power limits.

Detailed description:
This schema diagram represents the structure of the BPT_Scheduled_AC_CLReqControlModeType message within the ISO 15118-20 standard. It shows various elements extending from Scheduled_AC_CLReqControlModeType, including energy request parameters, maximum and minimum charge power specifications per phase, current active and reactive power states, and discharge power limits. Each element is organized hierarchically, indicating their relationship and relevance in defining control modes for scheduled AC charging requests.

Entities:
- BPT_Scheduled_AC_CLReqControlModeType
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
- EVMaximumDischargePower
- EVMaximumDischargePower_L2
- EVMaximumDischargePower_L3
- EVMinimumDischargePower
- EVMinimumDischargePower_L2
- EVMinimumDischargePower_L3

Relations:
- BPT_Scheduled_AC_CLReqControlModeType extends Scheduled_AC_CLReqControlModeType
- Scheduled_AC_CLReqControlModeType includes multiple elements for energy requests, charge power limits, present power states, and discharge power limits

Protocol elements:
- BPT_Scheduled_AC_CLReqControlModeType
- Scheduled_AC_CLReqControlModeType
- energy request parameters
- charge power limits
- present power states
- discharge power limits
- per-phase specifications

Security observations:
- The schema does not directly indicate security mechanisms but defines data elements that could be subject to integrity checks and encryption during transmission.

Attack surface hints:
- Potential tampering with energy request values or power limits could impact charging session safety and efficiency.
- Manipulation of present power states might mislead the charging system about the EV's actual power consumption.

Protocol relevance:
- Understanding this schema is crucial for implementing correct message structures in EVCC and SECC communications.
- It ensures proper negotiation of charging parameters between the EV and the charging station.
- The detailed breakdown aids in compliance with ISO 15118-20 for scheduled AC charging scenarios.

Visible text:
- Scheduled_AC_CLReqControlModeType (extension)
- BPT_Scheduled_AC_CLReqControlMode...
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
- EVMaximumDischargePower
- EVMaximumDischargePower_L2
- EVMaximumDischargePower_L3
- EVMinimumDischargePower
- EVMinimumDischargePower_L2
- EVMinimumDischargePower_L3
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 177 — Schema diagram - BPT_Scheduled_AC_CLReqControlModeType The elements of this message are used according to Table 168.</div>


<div style="text-align: center;">Table 168 — Semantics and type definition for BPT_Scheduled_AC_CLReqControlModeType</div>
