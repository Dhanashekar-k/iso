[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 186 — Schema diagram - BPT_DC_CPDReqEnergyTransferModeType
The elements of this message are used according to Table 177. | Table 177 — Semantics and type definition for BPT_DC_CPDReqEnergyTransferModeType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_238_170_991_772.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of BPT_DC_CPDReqEnergyTransferModeType, detailing its extension properties related to charge and discharge parameters.

Detailed description:
This schema diagram represents the BPT_DC_CPDReqEnergyTransferModeType, which extends DC_CPDReqEnergyTransferModeType. It specifies various parameters for both charging and discharging modes. For charging, it includes maximum and minimum charge power, current, and voltage, along with target SOC. For discharging, it defines maximum and minimum discharge power and current. This structure is crucial for defining the capabilities and requirements of an EV during bidirectional charging sessions.

Entities:
- BPT_DC_CPDReqEnergyTransferModeType
- DC_CPDReqEnergyTransferModeType

Relations:
- BPT_DC_CPDReqEnergyTransferModeType extends DC_CPDReqEnergyTransferModeType
- Charge parameters relate to EVMaximumChargePower, EVMinimumChargePower, EVMaximumChargeCurrent, EVMinimumChargeCurrent, EVMaximumVoltage, EVMinimumVoltage, TargetSOC
- Discharge parameters relate to EVMaximumDischargePower, EVMinimumDischargePower, EVMaximumDischargeCurrent, EVMinimumDischargeCurrent

Protocol elements:
- BPT_DC_CPDReqEnergyTransferModeType
- DC_CPDReqEnergyTransferModeType
- EVMaximumChargePower
- EVMinimumChargePower
- EVMaximumChargeCurrent
- EVMinimumChargeCurrent
- EVMaximumVoltage
- EVMinimumVoltage
- TargetSOC
- EVMaximumDischargePower
- EVMinimumDischargePower
- EVMaximumDischargeCurrent
- EVMinimumDischargeCurrent

Security observations:
- The schema does not directly indicate security mechanisms but implies the importance of accurate parameter exchange for secure charging operations.

Attack surface hints:
- Potential misconfiguration of charge/discharge parameters could lead to unsafe operating conditions.
- External manipulation of TargetSOC might impact battery health and safety.

Protocol relevance:
- This figure is essential for understanding how an EV communicates its charging and discharging capabilities within the ISO 15118-20 framework.
- It provides a clear structure for the data elements required for bidirectional charging protocols.

Visible text:
- BPT_DC_CPDReqEnergyTransferM...
- DC_CPDReqEnergyTransferModeType (extension)
- EVMaximumChargePower
- EVMinimumChargePower
- EVMaximumChargeCurrent
- EVMinimumChargeCurrent
- EVMaximumVoltage
- EVMinimumVoltage
- TargetSOC
- EVMaximumDischargePower
- EVMinimumDischargePower
- EVMaximumDischargeCurrent
- EVMinimumDischargeCurrent
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 186 — Schema diagram - BPT_DC_CPDReqEnergyTransferModeType The elements of this message are used according to Table 177.</div>


<div style="text-align: center;">Table 177 — Semantics and type definition for BPT_DC_CPDReqEnergyTransferModeType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMaximumChargePower</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Maximum charge power supported by the EV.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMinimumChargePower</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Any target power between this level and zero may, for technical reasons, result in a drop of the actual power to zero watts.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMaximumChargeCurrent</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Maximum charge current supported by the EV.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMinimumChargeCurrent</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Any target current between this level and zero may, for technical reasons, result in a drop of the actual current to zero ampere.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMaximumVoltage</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Maximum voltage supported by the EV.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMinimumVoltage</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Minimum voltage supported by the EV.</td></tr></table>