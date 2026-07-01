[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 79 — Schema diagram - WPT_ChargeParameterDiscoveryRes | Table 75 — Semantics and type definition for WPT_ChargeParameterDiscoveryRes
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_143_173_938_748.jpg
Diagram type: message_flow
Normative status: normative

Short summary:
Schema diagram illustrating the structure of WPT_ChargeParameterDiscoveryRes message in ISO 15118-20.

Detailed description:
This schema diagram details the composition of the WPT_ChargeParameterDiscoveryRes message within the ISO 15118-20 standard. It shows the hierarchical structure starting with the root element 'WPT_ChargeParameterDiscoveryRes' which extends 'v2gci_ct:ChargeParameterDiscoveryResType'. The message includes a Header and ResponseCode at the top level. Further down, it specifies parameters related to power class, minimum and maximum output powers, ground clearance support, coil current limits, and manufacturer-specific data containers. This structure is crucial for defining how wireless power transfer charge parameters are communicated between the EVCC and SECC during the discovery phase.

Entities:
- WPT_ChargeParameterDiscoveryRes
- v2gci_ct:ChargeParameterDiscoveryResType
- Header
- ResponseCode
- PDInputPowerClass
- SDMinOutputPower
- SDMaxOutputPower
- SDMaxGroundClearanceSupport
- SDMinGroundClearanceSupport
- PDMinCoilCurrent
- PDMaxCoilCurrent
- SDManufacturerSpecificDataContainer

Relations:
- WPT_ChargeParameterDiscoveryRes extends v2gci_ct:ChargeParameterDiscoveryResType
- Header and ResponseCode are direct children of WPT_ChargeParameterDiscoveryRes
- PDInputPowerClass, SDMinOutputPower, SDMaxOutputPower, SDMaxGroundClearanceSupport, SDMinGroundClearanceSupport, PDMinCoilCurrent, PDMaxCoilCurrent, and SDManufacturerSpecificDataContainer are nested under WPT_ChargeParameterDiscoveryRes

Protocol elements:
- WPT_ChargeParameterDiscoveryRes
- v2gci_ct:ChargeParameterDiscoveryResType
- Header
- ResponseCode
- PDInputPowerClass
- SDMinOutputPower
- SDMaxOutputPower
- SDMaxGroundClearanceSupport
- SDMinGroundClearanceSupport
- PDMinCoilCurrent
- PDMaxCoilCurrent
- SDManufacturerSpecificDataContainer

Security observations:
- The message structure does not directly indicate any security mechanisms but implies the need for secure transmission of charge parameters.
- Sensitive parameters like power limits and coil currents should be protected against tampering.

Attack surface hints:
- Potential interception or modification of charge parameter messages could lead to unsafe charging conditions.
- Trust boundary exists between the EVCC and SECC where this message is exchanged.

Protocol relevance:
- Understanding this message structure is essential for implementing the WPT charge parameter discovery process correctly.
- It ensures interoperability between different EVs and charging stations supporting wireless power transfer.

Visible text:
- WPT_ChargeParameterDiscoveryRes
- v2gci_ct:ChargeParameterDiscoveryResType
- Header
- ResponseCode
- PDInputPowerClass
- SDMinOutputPower
- SDMaxOutputPower
- SDMaxGroundClearanceSupport
- SDMinGroundClearanceSupport
- PDMinCoilCurrent
- PDMaxCoilCurrent
- SDManufacturerSpecificDataContainer
- 0..16
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 79 — Schema diagram - WPT_ChargeParameterDiscoveryRes</div>


The elements of this message are used according to Table 75.

<div style="text-align: center;">Table 75 — Semantics and type definition for WPT_ChargeParameterDiscoveryRes</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTyperefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ResponseCode</td><td style='text-align: center; word-wrap: break-word;'>simpleType:responseCodeTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>ResponseCode indicating the acknowledgment status of any of the V2G messages received by the SECC.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>PDInputPowerClass</td><td style='text-align: center; word-wrap: break-word;'>simpleType:WPT_PowerClassTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Power class supported by the primary device. Possible values for MF-WPT input power classes are:MF-WPT1,MF-WPT2,MF-WPT3 and MF-WPT4 according to IEC TS 61980-3</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>SDMinOutputPower</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Minimum power in watts drawn by the secondary device</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>SDMaxOutputPower</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Maximum power in watts drawn by the secondary device</td></tr></table>