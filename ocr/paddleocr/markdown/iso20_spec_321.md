[V2G20-1457]

The EVCC and the SECC shall implement this type as defined in Figure 175 and Table 166.



[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 175 — Schema diagram - BPT_AC_CPDResEnergyTransferModeType
The elements of this message are used according to Table 166. | Table 166 — Semantics and type definition for BPT_AC_CPDResEnergyTransferModeType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_157_248_947_1196.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of BPT_AC_CPDResEnergyTransferModeType, detailing its relationship with AC_CPDResEnergyTransferModeType and specifying various power parameters.

Detailed description:
This schema diagram represents the structure of BPT_AC_CPDResEnergyTransferModeType, which extends AC_CPDResEnergyTransferModeType. It includes detailed parameters related to charge and discharge power capabilities of the EVSE. The diagram shows a hierarchical relationship where BPT_AC_CPDResEnergyTransferModeType inherits properties from AC_CPDResEnergyTransferModeType and adds specific attributes for maximum and minimum charge/discharge powers across different phases (L2, L3). This structure is crucial for defining the energy transfer modes in ISO 15118-20, particularly for bidirectional power transfer (BPT) scenarios.

Entities:
- BPT_AC_CPDResEnergyTransferModeType
- AC_CPDResEnergyTransferModeType
- EVSEMaximumChargePower
- EVSEMinimumChargePower
- EVSEMaximumDischargePower
- EVSEMinimumDischargePower

Relations:
- BPT_AC_CPDResEnergyTransferModeType extends AC_CPDResEnergyTransferModeType
- AC_CPDResEnergyTransferModeType contains multiple power-related attributes

Protocol elements:
- BPT_AC_CPDResEnergyTransferModeType
- AC_CPDResEnergyTransferModeType
- EVSEMaximumChargePower_L2
- EVSEMinimumChargePower_L3
- EVSEPresentActivePower
- EVSEMaximumDischargePower_L2
- EVSEMinimumDischargePower_L3

Security observations:
- The schema does not directly address security but defines data structures that could impact secure data exchange between EVCC and SECC.

Attack surface hints:
- Potential vulnerabilities may arise if the defined power parameters are manipulated during message exchanges between EVCC and SECC.

Protocol relevance:
- This figure is essential for understanding how BPT AC CPD response messages are structured in ISO 15118-20.
- It provides a clear view of the power parameters that need to be negotiated and agreed upon between EVCC and SECC for successful energy transfer.

Visible text:
- BPT_AC_CPDResEnergyTransferM...
- AC_CPDResEnergyTransferModeType (extension)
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
- EVSEMaximumDischargePower
- EVSEMaximumDischargePower_L2
- EVSEMaximumDischargePower_L3
- EVSEMinimumDischargePower
- EVSEMinimumDischargePower_L2
- EVSEMinimumDischargePower_L3
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 175 — Schema diagram - BPT_AC_CPDResEnergyTransferModeType The elements of this message are used according to Table 166.</div>


<div style="text-align: center;">Table 166 — Semantics and type definition for BPT_AC_CPDResEnergyTransferModeType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEMaximumChargePower</td><td style='text-align: center; word-wrap: break-word;'>complexTypeRationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Maximum power allowed by the EVSE</td></tr></table>