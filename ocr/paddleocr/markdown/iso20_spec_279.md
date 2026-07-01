
<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>MeterInfo</td><td style='text-align: center; word-wrap: break-word;'>complexType:MeterInfoTyperefer to 8.3.5.3.6 for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Includes the energy charged during this service session and other meter relevant data.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Receipt</td><td style='text-align: center; word-wrap: break-word;'>complexType:ReceiptTyperefer to 8.3.5.3.59 for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional:Includes the receipt as provided by the SECC.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Dynamic_SMDTControlMode</td><td style='text-align: center; word-wrap: break-word;'>complexType:Dynamic_SMDTControlModeTyperefer to 8.3.5.3.37 for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Contains all elements that are only required in case the dynamic control mode was chosen.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Scheduled_SMDTControlMode</td><td style='text-align: center; word-wrap: break-word;'>complexType:Scheduled_SMDTControlModeTyperefer to 8.3.5.3.38 for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Contains all elements that are only required in case the scheduled control mode was chosen.</td></tr></table>

###### 8.3.5.3.37 Dynamic_SMDTControlMode

This type contains all elements of the SignedMeteringDataType that are only required in case the dynamic control mode is chosen.

[V2G20-1875] The SECC and the EVCC shall implement this type as defined in Figure 134 and Table 131.

Dynamic_SMDTControlModeType

<div style="text-align: center;">Figure 134 — Schema diagram - Dynamic_SMDTControlMode</div>


<div style="text-align: center;">Table 131 — Semantics and type definition for Dynamic_SMDTControlMode</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>n/a</td><td style='text-align: center; word-wrap: break-word;'>n/a</td><td style='text-align: center; word-wrap: break-word;'>n/a</td></tr></table>

NOTE This parameter does not contain any elements.

###### 8.3.5.3.38 Scheduled_SMDTControlMode

This type contains all elements of the SignedMeteringDataType that are only required in case the scheduled control mode is chosen.

[V2G20-1875]

The SECC and the EVCC shall implement this type as defined in Figure 135 and Table 132.



Scheduled_SMDTControlModeType

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.38 Scheduled_SMDTControlMode
Caption:
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_536_1402_646_1443.jpg
Diagram type: generic_technical_figure
Normative status: illustrative

Short summary:
A simplified representation of a connection between two entities, likely illustrating a basic interaction or data flow within the ISO 15118-20 protocol.

Detailed description:
The image depicts a basic connection between two entities using a solid line and a dotted line. This likely represents a conceptual or abstract relationship within the ISO 15118-20 protocol, possibly indicating a primary connection (solid line) and a secondary or optional connection (dotted line). Given the context of Scheduled_SMDTControlMode, it may symbolize a primary control mode and an alternative or supplementary mode. The figure is illustrative and supports the textual description of the Scheduled_SMDTControlModeType implementation.

Entities:
- Entity 1 (likely SECC)
- Entity 2 (likely EVCC)

Relations:
- Primary connection (solid line) between Entity 1 and Entity 2
- Secondary or optional connection (dotted line) between Entity 1 and Entity 2

Protocol elements:
- Connection types (solid and dotted lines)
- Abstract representation of control modes

Security observations:
- No explicit security elements are depicted, but the connections imply potential trust boundaries between the entities.

Attack surface hints:
- The connections suggest possible points where an attacker could interfere with the control modes between the entities.

Protocol relevance:
- This figure helps visualize the relationship between different control modes in the Scheduled_SMDTControlModeType.
- Understanding the primary and secondary connections aids in implementing the correct control mode logic in the SECC and EVCC.

Visible text:
-
[/IMAGE_DESCRIPTION]


SelectedScheduleTupleID

## Figure 135 — Schema diagram - Scheduled_SMDTControlMode

The elements of this message are used according to Table 132.

## Table 132 — Semantics and type definition for Scheduled_SMDTControlMode

© ISO 2022 – All rights reserved

Copied with the permission of ANSI on behalf of ISO in connection with USDOT National Electric Vehicle Infrastructure (NEVI) Formula Program. Copying not permitted. ©ISO. All rights reserved.