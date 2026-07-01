[V2G20-2181] During charging the SECC shall always respect the limits defined by EVMaximumChargePower, EVMaximumChargeCurrent, EVMaximumVoltage and EVMaximumVoltage.

NOTE 1 All limits are communicated in ChargeParameterDiscoveryReq initially and additionally can be updated in case of need in DC_ChargeLoopReq during the charging loop.

[V2G20-2182] During discharging the SECC shall always respect the limits defined by EVMaximumDischargePower, EVMaximumDischargeCurrent, EVMaximumVoltage and EVMaximumVoltage.

NOTE 2 All limits are communicated in ChargeParameterDiscoveryReq initially and additionally can be updated in case of need in DC_ChargeLoopReq during the charging loop.

###### 8.3.5.5.2 DC_CPDResEnergyTransferModeType

[V2G20-1349] The EVCC and the SECC shall implement this type as defined in Table 172 and Figure 181.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.5.2 DC_CPDResEnergyTransferModeType
Caption: Figure 181 — Schema diagram - DC_CPDResEnergyTransferModeType | Table 172 — Semantics and type definition for DC_CPDResEnergyTransferModeType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_274_637_984_972.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of DC_CPDResEnergyTransferModeType showing its relationship with various EVSE parameters.

Detailed description:
The schema diagram illustrates the structure of the DC_CPDResEnergyTransferModeType, which is a critical component in defining the energy transfer mode during DC charging sessions between the EVCC and SECC. It shows a one-to-many relationship where DC_CPDResEnergyTransferModeType contains multiple instances of parameters such as EVSEMaximumChargePower, EVSEMinimumChargePower, EVSEMaximumChargeCurrent, EVSEMinimumChargeCurrent, EVSEMaximumVoltage, EVSEMinimumVoltage, and EVSEPowerRampLimitation. This structure ensures that all necessary limits and capabilities of the EVSE are communicated effectively to the EVCC for safe and efficient charging.

Entities:
- DC_CPDResEnergyTransferModeType
- EVSEMaximumChargePower
- EVSEMinimumChargePower
- EVSEMaximumChargeCurrent
- EVSEMinimumChargeCurrent
- EVSEMaximumVoltage
- EVSEMinimumVoltage
- EVSEPowerRampLimitation

Relations:
- DC_CPDResEnergyTransferModeType contains multiple instances of EVSE parameters
- One-to-many relationship between DC_CPDResEnergyTransferModeType and its contained parameters

Protocol elements:
- DC_CPDResEnergyTransferModeType
- EVSE parameters
- message structure
- type definition

Security observations:
- The schema ensures that all necessary EVSE parameters are included, reducing the risk of miscommunication about charging capabilities.
- Proper implementation of this type helps prevent overcharging or undercharging scenarios that could compromise safety.

Attack surface hints:
- Potential tampering with the values of EVSE parameters could lead to unsafe charging conditions.
- External manipulation of the DC_CPDResEnergyTransferModeType structure could disrupt charging protocols.

Protocol relevance:
- Understanding this schema is crucial for implementing correct message structures in ISO 15118-20.
- It ensures interoperability between different EVSEs and EVCCs by standardizing the communication of charging parameters.

Visible text:
- DC_CPDResEnergyTransferModeType
- EVSEMaximumChargePower
- EVSEMinimumChargePower
- EVSEMaximumChargeCurrent
- EVSEMinimumChargeCurrent
- EVSEMaximumVoltage
- EVSEMinimumVoltage
- EVSEPowerRampLimitation
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 181 — Schema diagram - DC_CPDResEnergyTransferModeType</div>


The elements of this message are used according to Table 172.

<div style="text-align: center;">Table 172 — Semantics and type definition for DC_CPDResEnergyTransferModeType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEMaximumChargePower</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Maximum power the EVSE can deliver.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEMinimumChargePower</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Any target power between this level and zero may, for technical reasons, result in a drop of the actual power to zero watts.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEMaximumChargeCurrent</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Maximum current the EVSE can deliver.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEMinimumChargeCurrent</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Minimum current the EVSE can deliver with the expected accuracy.</td></tr></table>