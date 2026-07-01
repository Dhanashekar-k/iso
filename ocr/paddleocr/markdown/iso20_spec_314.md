
<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVPresentReactivePower</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Present reactive power achieved by the EV</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVPresentReactivePower_L2</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Present reactive power achieved by the EV on phase L2 (as defined in 8.3.5.2.2)</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVPresentReactivePower_L3</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Present reactive power achieved by the EV on phase L3 (as defined in 8.3.5.2.2)</td></tr></table>

###### 8.3.5.4.5 Dynamic AC CLRes Control Mode Type

This type contains all elements of the AC_ChargeLoopRes message that are only required in case the control mode Dynamic is chosen.

[V2G20-1759]

The SECC and the EVCC shall implement this type as defined in Figure 172 and Table 163.



[IMAGE_DESCRIPTION]
Clause context: 8.3.5.4.5 Dynamic AC CLRes Control Mode Type
Caption: Figure 172 — Schema diagram - Dynamic AC CLRes Control Mode Type
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_206_717_985_1417.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of the Dynamic_AC_CLResControlModeType used in the AC_ChargeLoopRes message for dynamic control mode in ISO 15118-20.

Detailed description:
This schema diagram details the composition of the Dynamic_AC_CLResControlModeType, which extends v2gci_ct:Dynamic_CLResControlModeType. It includes elements like DepartureTime, MinimumSOC, TargetSOC, AckMaxDelay, and various power-related parameters such as EVSETargetActivePower, EVSETargetReactivePower, and their phase-specific counterparts (L2, L3). This structure is crucial for defining the dynamic control mode's requirements within the AC_ChargeLoopRes message, facilitating precise power management between the EVCC and SECC during charging sessions.

Entities:
- Dynamic_AC_CLResControlModeType
- v2gci_ct:Dynamic_CLResControlModeType
- DepartureTime
- MinimumSOC
- TargetSOC
- AckMaxDelay
- EVSETargetActivePower
- EVSETargetActivePower_L2
- EVSETargetActivePower_L3
- EVSETargetReactivePower
- EVSETargetReactivePower_L2
- EVSETargetReactivePower_L3
- EVSEPresentActivePower
- EVSEPresentActivePower_L2
- EVSEPresentActivePower_L3

Relations:
- Dynamic_AC_CLResControlModeType extends v2gci_ct:Dynamic_CLResControlModeType
- DepartureTime, MinimumSOC, TargetSOC, and AckMaxDelay are direct children of v2gci_ct:Dynamic_CLResControlModeType
- EVSETargetActivePower, EVSETargetReactivePower, and their phase-specific variants are nested under a common parent node within Dynamic_AC_CLResControlModeType

Protocol elements:
- AC_ChargeLoopRes message
- Dynamic control mode
- SECC
- EVCC
- power parameters
- phase-specific power values

Security observations:
- The schema does not directly indicate security mechanisms but implies the need for secure data exchange of power parameters between EVCC and SECC.
- Sensitive information like power targets could be subject to manipulation if not properly secured.

Attack surface hints:
- Potential tampering with power parameters could disrupt charging sessions.
- External interfaces handling these parameters may introduce vulnerabilities.

Protocol relevance:
- This figure is essential for understanding how the dynamic control mode's specific requirements are structured within the AC_ChargeLoopRes message.
- Implementers of SECC and EVCC must adhere to this schema to ensure interoperability and correct power management in dynamic charging scenarios.

Visible text:
- Dynamic_AC_CLResControlModeType
- v2gci_ct:Dynamic_CLResControlModeType
- DepartureTime
- MinimumSOC
- TargetSOC
- AckMaxDelay
- EVSETargetActivePower
- EVSETargetActivePower_L2
- EVSETargetActivePower_L3
- EVSETargetReactivePower
- EVSETargetReactivePower_L2
- EVSETargetReactivePower_L3
- EVSEPresentActivePower
- EVSEPresentActivePower_L2
- EVSEPresentActivePower_L3
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 172 — Schema diagram - Dynamic AC CLRes Control Mode Type</div>


The elements of this message are used according to Table 163.