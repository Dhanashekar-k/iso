The SECC and the EVCC shall implement this type as defined in Table 175 and Figure 184.

[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 184 — Schema diagram - Dynamic_DC_CLResControlModeType | The elements of this message are used according to Table 175. | Table 175 — Semantics and type definition for Dynamic_DC_CLResControlModeType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_150_248_919_700.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of Dynamic_DC_CLResControlModeType used in ISO 15118-20 for EV charging control modes.

Detailed description:
This schema diagram details the composition of the Dynamic_DC_CLResControlModeType, which is an extension of v2gci_ct:Dynamic_CLResControlModeType. It includes elements like DepartureTime, MinimumSOC, TargetSOC, AckMaxDelay, EVSEMaximumChargePower, EVSEMinimumChargePower, EVSEMaximumChargeCurrent, and EVSEMaximumVoltage. These elements define parameters for dynamic control mode responses in DC charging sessions between the EVCC and SECC.

Entities:
- Dynamic_DC_CLResControlModeType
- v2gci_ct:Dynamic_CLResControlModeType

Relations:
- Dynamic_DC_CLResControlModeType extends v2gci_ct:Dynamic_CLResControlModeType
- Elements are nested under Dynamic_DC_CLResControlModeType

Protocol elements:
- DepartureTime
- MinimumSOC
- TargetSOC
- AckMaxDelay
- EVSEMaximumChargePower
- EVSEMinimumChargePower
- EVSEMaximumChargeCurrent
- EVSEMaximumVoltage

Security observations:
- No direct security mechanisms are depicted, but the integrity of these parameters is crucial for secure charging operations.

Attack surface hints:
- Potential tampering with charge power/current/voltage limits could lead to safety issues.
- Manipulation of SOC-related parameters might affect charging efficiency.

Protocol relevance:
- This figure is essential for understanding how dynamic control modes are structured in ISO 15118-20.
- It clarifies the data elements exchanged between EVCC and SECC during DC charging sessions.

Visible text:
- Dynamic_DC_CLResControlModeType
- v2gci_ct:Dynamic_CLResControlModeType
- DepartureTime
- MinimumSOC
- TargetSOC
- AckMaxDelay
- EVSEMaximumChargePower
- EVSEMinimumChargePower
- EVSEMaximumChargeCurrent
- EVSEMaximumVoltage
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 184 — Schema diagram - Dynamic_DC_CLResControlModeType</div>


<div style="text-align: center;">The elements of this message are used according to Table 175.</div>


<div style="text-align: center;">Table 175 — Semantics and type definition for Dynamic_DC_CLResControlModeType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>DepartureTime</td><td style='text-align: center; word-wrap: break-word;'>simpleType: xs:unsignedInt</td><td style='text-align: center; word-wrap: break-word;'>Optional: This element is used to indicate when the user intends to finish the charging process. Only used when service parameter MobilityNeedsMode was set to 2 The value is encoded in seconds since the TimeStamp of the message header (see [V2G20-2104]).</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>MinimumSOC</td><td style='text-align: center; word-wrap: break-word;'>simpleType: percentValueType refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional: New MinimumSOC value updated by the user from EVSE&#x27;s side Only used when service parameter MobilityNeedsMode was set to 2.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>TargetSOC</td><td style='text-align: center; word-wrap: break-word;'>simpleType: percentValueType refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional: New TargetSOC value updated by the user from EVSE&#x27;s side Only used when service parameter MobilityNeedsMode was set to 2.</td></tr></table>