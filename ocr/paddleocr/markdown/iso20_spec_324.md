[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 176 — Schema diagram - BPT_Dynamic_AC_CLReqControlModeType
The elements of this message are used according to Table 167.
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_222_162_1005_1400.jpg
Diagram type: message_flow
Normative status: normative

Short summary:
Schema diagram illustrating the structure of BPT_Dynamic_AC_CLReqControlModeType, detailing various power request parameters for dynamic AC charging control mode.

Detailed description:
This schema diagram represents the hierarchical structure of the BPT_Dynamic_AC_CLReqControlModeType message within the ISO 15118-20 standard. It outlines the various parameters related to energy requests, charge power limits, present active/reactive power, and discharge power capabilities. These elements are crucial for defining the control mode during dynamic AC charging sessions between the EVCC and SECC. The diagram shows how each parameter is organized under broader categories like energy requests, charge power, and discharge power, with specific phase-level details for L2 and L3.

Entities:
- BPT_Dynamic_AC_CLReqControlModeType
- Dynamic_AC_CLReqControlModeType
- DepartureTime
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
- EVMaximumV2XEnergyRequest
- EVMinimumV2XEnergyRequest

Relations:
- DepartureTime is a top-level element
- Energy requests (target, maximum, minimum) are grouped together
- Charge power parameters (maximum, minimum) are organized with phase-specific details (L2, L3)
- Present active/reactive power parameters are similarly structured with phase-specific details
- Discharge power parameters follow the same organizational pattern as charge power

Protocol elements:
- BPT_Dynamic_AC_CLReqControlModeType
- Dynamic_AC_CLReqControlModeType
- energy request parameters
- charge power limits
- discharge power capabilities
- phase-specific power parameters (L2, L3)

Security observations:
- The diagram does not explicitly address security mechanisms but implies the importance of secure transmission of power parameters to prevent tampering with charging/discharging processes.

Attack surface hints:
- Potential vulnerabilities could arise from unauthorized modification of power parameters, affecting the safety and efficiency of the charging session.
- Trust boundaries exist between the EVCC and SECC where these parameters are exchanged and validated.

Protocol relevance:
- Understanding this message structure is essential for implementing dynamic AC charging control modes correctly.
- It ensures interoperability between different EVs and charging stations by standardizing the format of power-related parameters.

Visible text:
- BPT_Dynamic_AC_CLReqControlModeType
- Dynamic_AC_CLReqControlModeType (extension)
- DepartureTime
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
- EVMaximumV2XEnergyRequest
- EVMinimumV2XEnergyRequest
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 176 — Schema diagram - BPT_Dynamic_AC_CLReqControlModeType The elements of this message are used according to Table 167.</div>
