[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 169 — Schema diagram - AC_CPDResEnergyTransferModeType | The elements of this message are used according to Table 160. | Table 160 — Semantics and type definition for AC_CPDResEnergyTransferModeType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_82_168_806_746.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of AC_CPDResEnergyTransferModeType, detailing its relationship with various power parameters in ISO 15118-20.

Detailed description:
This schema diagram represents the AC_CPDResEnergyTransferModeType structure within the ISO 15118-20 standard. It shows a hierarchical relationship where AC_CPDResEnergyTransferModeType contains multiple attributes related to charge power limits and operational parameters. These include maximum and minimum charge powers for different phases (L1, L2, L3), nominal frequency, power asymmetry, ramp limitations, and present active power values. This structure is crucial for defining the capabilities and constraints of the EVSE during AC charging sessions.

Entities:
- AC_CPDResEnergyTransferModeType
- EVSEMaximumChargePower
- EVSEMinimumChargePower
- EVSENominalFrequency
- MaximumPowerAsymmetry
- EVSEPowerRampLimitation
- EVSEPresentActivePower

Relations:
- AC_CPDResEnergyTransferModeType contains multiple instances of EVSEMaximumChargePower, EVSEMinimumChargePower, and EVSEPresentActivePower for different phases.
- AC_CPDResEnergyTransferModeType includes single instances of EVSENominalFrequency, MaximumPowerAsymmetry, and EVSEPowerRampLimitation.

Protocol elements:
- AC_CPDResEnergyTransferModeType
- EVSEMaximumChargePower_L2
- EVSEMinimumChargePower_L3
- EVSENominalFrequency
- MaximumPowerAsymmetry
- EVSEPowerRampLimitation
- EVSEPresentActivePower_L2

Security observations:
- The schema does not directly indicate security mechanisms but defines data structures that could be part of secure message exchanges between EVCC and SECC.

Attack surface hints:
- Potential vulnerabilities may arise if the defined power parameters are manipulated, affecting the safe operation of the charging session.

Protocol relevance:
- This figure is essential for understanding how the EVSE communicates its charging capabilities and limitations to the EVCC during the AC charging process.
- It provides a clear structure for the AC_CPDResEnergyTransferModeType which is referenced in other parts of the ISO 15118-20 standard.

Visible text:
- AC_CPDResEnergyTransferModeType
- EVSEMaximumChargePower
- EVSEMaximumChargePower_L2
- EVSEMaximumChargePower_L3
- EVSEMinimumChargePower
- EVSEMinimumChargePower_L2
- EVSEMinimumChargePower_L3
- EVSENominalFrequency
- MaximumPowerAsymmetry
- EVSEPowerRampLimitation
- EVSEPresentActivePower
- EVSEPresentActivePower_L2
- EVSEPresentActivePower_L3
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 169 — Schema diagram - AC_CPDResEnergyTransferModeType</div>


<div style="text-align: center;">The elements of this message are used according to Table 160.</div>


<div style="text-align: center;">Table 160 — Semantics and type definition for AC_CPDResEnergyTransferModeType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEMaximumChargePower</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Maximum power allowed by the EVSE</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEMaximumChargePower_L2</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Maximum power allowed by the EVSE on phase L2 (as defined in 8.3.5.2.2)</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEMaximumChargePower_L3</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Maximum power allowed by the EVSE on phase L3 (as defined in 8.3.5.2.2)</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEMinimumChargePower</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Any target power between this level and zero may, for technical reasons, result in a drop of the actual power to zero watts</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEMinimumChargePower_L2</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Any target power on phase L2 between this level and zero may, for technical reasons, result in a drop of the actual power to zero watts.</td></tr></table>