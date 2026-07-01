
<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>TargetSOC</td><td style='text-align: center; word-wrap: break-word;'>simpleType:percentValueTyperefer to Annex A forthe type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional:SOC at which the EV considers the battery tobe fully charged.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMaximumDischargePower</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Maximum discharge power supported by theEV.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMinimumDischargePower</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Any target power between this level andzero may, for technical reasons, result in adrop of the actual power to zero watts.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMaximumDischargeCurrent</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Maximum discharge current supported bythe EV.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMinimumDischargeCurrent</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Any target current between this level andzero may, for technical reasons, result in adrop of the actual current to zero ampere.</td></tr></table>

<div style="text-align: center;">8.3.5.5.7.2 BPT_DC_CPDResEnergyTransferModeType</div>


[V2G20-1459] The EVCC and the SECC shall implement this type as defined in Figure 187 and Table 178.

[IMAGE_DESCRIPTION]
Clause context:
Caption: 8.3.5.5.7.2 BPT_DC_CPDResEnergyTransferModeType | Figure 187 — Schema diagram - BPT_DC_CPDResEnergyTransferModeType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_166_864_937_1464.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of BPT_DC_CPDResEnergyTransferModeType, detailing charge and discharge parameters for DC charging.

Detailed description:
The schema diagram represents the data structure of BPT_DC_CPDResEnergyTransferModeType, which extends DC_CPDResEnergyTransferModeType. It specifies various parameters related to charging and discharging capabilities of the EVSE. The diagram shows two main branches: one for charge-related parameters including maximum and minimum charge power, current, voltage, and power ramp limitation; and another for discharge-related parameters including maximum and minimum discharge power and current. This structure is crucial for defining the operational limits during bidirectional DC charging sessions.

Entities:
- BPT_DC_CPDResEnergyTransferModeType
- DC_CPDResEnergyTransferModeType
- EVSEMaximumChargePower
- EVSEMinimumChargePower
- EVSEMaximumChargeCurrent
- EVSEMinimumChargeCurrent
- EVSEMaximumVoltage
- EVSEMinimumVoltage
- EVSEPowerRampLimitation
- EVSEMaximumDischargePower
- EVSEMinimumDischargePower
- EVSEMaximumDischargeCurrent
- EVSEMinimumDischargeCurrent

Relations:
- BPT_DC_CPDResEnergyTransferModeType extends DC_CPDResEnergyTransferModeType
- Charge parameters are grouped under one branch
- Discharge parameters are grouped under another branch

Protocol elements:
- BPT_DC_CPDResEnergyTransferModeType
- DC_CPDResEnergyTransferModeType
- EVSE parameters
- Data structure extension

Security observations:
- The specified parameters define clear operational limits, reducing the risk of unsafe charging conditions.
- Proper implementation ensures that both EVCC and SECC adhere to agreed-upon power levels, enhancing system reliability.

Attack surface hints:
- Potential manipulation of charge/discharge parameters could lead to unsafe operating conditions.
- External interfaces where these parameters are exchanged should be secured against tampering.

Protocol relevance:
- This figure is essential for understanding how EVSE capabilities are communicated within the ISO 15118-20 protocol.
- It provides a standardized way for EVCC and SECC to negotiate and agree upon bidirectional DC charging parameters.

Visible text:
- BPT_DC_CPDResEnergyTransferM...
- DC_CPDResEnergyTransferModeType (extension)
- EVSEMaximumChargePower
- EVSEMinimumChargePower
- EVSEMaximumChargeCurrent
- EVSEMinimumChargeCurrent
- EVSEMaximumVoltage
- EVSEMinimumVoltage
- EVSEPowerRampLimitation
- EVSEMaximumDischargePower
- EVSEMinimumDischargePower
- EVSEMaximumDischargeCurrent
- EVSEMinimumDischargeCurrent
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 187 — Schema diagram - BPT_DC_CPDResEnergyTransferModeType</div>


The elements of this message are used according to Table 178.

Copied with the permission of ANSI on behalf of ISO in connection with USDOT National Electric Vehicle Infrastructure (NEVI) Formula Program. Copying not permitted. ©ISO. All rights reserved.