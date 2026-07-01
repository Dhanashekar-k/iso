[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 174 — Schema diagram - BPT_AC_CPDReqEnergyTransferModeType | The elements of this message are used according to Table 165. | Table 165 — Semantics and type definition for BPT_AC_CPDReqEnergyTransferModeType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_165_171_935_822.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of BPT_AC_CPDReqEnergyTransferModeType, detailing its relationship with AC_CPDReqEnergyTransferModeType and specifying charge/discharge power limits.

Detailed description:
This schema diagram represents the hierarchical structure of the BPT_AC_CPDReqEnergyTransferModeType, which extends AC_CPDReqEnergyTransferModeType. It specifies various power parameters including maximum and minimum charge and discharge powers for different phases (L2, L3). This structure is crucial for defining the capabilities of an EV during bidirectional charging sessions, ensuring compatibility between the EVCC and SECC.

Entities:
- BPT_AC_CPDReqEnergyTransferModeType
- AC_CPDReqEnergyTransferModeType
- EVMaximumChargePower
- EVMaximumChargePower_L2
- EVMaximumChargePower_L3
- EVMinimumChargePower
- EVMinimumChargePower_L2
- EVMinimumChargePower_L3
- EVMaximumDischargePower
- EVMaximumDischargePower_L2
- EVMaximumDischargePower_L3
- EVMinimumDischargePower
- EVMinimumDischargePower_L2
- EVMinimumDischargePower_L3

Relations:
- BPT_AC_CPDReqEnergyTransferModeType extends AC_CPDReqEnergyTransferModeType
- AC_CPDReqEnergyTransferModeType includes charge power parameters
- AC_CPDReqEnergyTransferModeType includes discharge power parameters

Protocol elements:
- BPT_AC_CPDReqEnergyTransferModeType
- AC_CPDReqEnergyTransferModeType
- EVMaximumChargePower
- EVMaximumChargePower_L2
- EVMaximumChargePower_L3
- EVMinimumChargePower
- EVMinimumChargePower_L2
- EVMinimumChargePower_L3
- EVMaximumDischargePower
- EVMaximumDischargePower_L2
- EVMaximumDischargePower_L3
- EVMinimumDischargePower
- EVMinimumDischargePower_L2
- EVMinimumDischargePower_L3

Security observations:
- The specified power limits ensure that the EV operates within safe and agreed-upon parameters, reducing the risk of overcharging or undercharging.
- The extension mechanism allows for future-proofing the protocol by adding new parameters while maintaining backward compatibility.

Attack surface hints:
- Potential manipulation of power parameters could lead to unsafe charging conditions.
- External entities interacting with the EVCC or SECC should validate these parameters against expected ranges.

Protocol relevance:
- This figure is essential for understanding how an EV communicates its power capabilities during a bidirectional charging session.
- It provides a clear structure for the data elements that must be included in the CPDReq message for AC charging.
- Understanding these parameters is critical for the interoperability and safety of EV charging systems.

Visible text:
- BPT_AC_CPDReqEnergyTransferModeType
- AC_CPDReqEnergyTransferModeType (extension)
- EVMaximumChargePower
- EVMaximumChargePower_L2
- EVMaximumChargePower_L3
- EVMinimumChargePower
- EVMinimumChargePower_L2
- EVMinimumChargePower_L3
- EVMaximumDischargePower
- EVMaximumDischargePower_L2
- EVMaximumDischargePower_L3
- EVMinimumDischargePower
- EVMinimumDischargePower_L2
- EVMinimumDischargePower_L3
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 174 — Schema diagram - BPT_AC_CPDReqEnergyTransferModeType</div>


<div style="text-align: center;">The elements of this message are used according to Table 165.</div>


<div style="text-align: center;">Table 165 — Semantics and type definition for BPT_AC_CPDReqEnergyTransferModeType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMaximumChargePower</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Maximum charge power supported by the EV</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMaximumChargePower_L2</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Maximum power supported by the EV on phase L2 (as defined in 8.3.5.2.2)</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMaximumChargePower_L3</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Maximum power supported by the EV on phase L3 (as defined in 8.3.5.2.2)</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMinimumChargePower</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Any target power between this level and zero may, for technical reasons, result in a drop of the actual power to zero watts.</td></tr></table>