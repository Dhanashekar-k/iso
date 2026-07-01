[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 190 — Schema diagram - BPT_Dynamic_DC_CLKControlModeType
The elements of this message are used according to Table 181. | Table 181 — Semantics and type definition for BPT_Dynamic_DC_CLResControlModeType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_168_175_933_823.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of BPT_Dynamic_DC_CLResControlModeType, detailing its extension Dynamic_DC_CLResControlModeType with various parameters for EVSE charge/discharge limits.

Detailed description:
This schema diagram represents the structure of BPT_Dynamic_DC_CLResControlModeType, which extends Dynamic_DC_CLResControlModeType. It includes parameters related to departure time, minimum and target SOC, acknowledgment maximum delay, and various EVSE charge and discharge power/current/voltage limits. This structure is crucial for defining control modes in dynamic DC charging sessions within the ISO 15118-20 protocol.

Entities:
- BPT_Dynamic_DC_CLResControlIM
- Dynamic_DC_CLResControlModeType

Relations:
- BPT_Dynamic_DC_CLResControlIM extends Dynamic_DC_CLResControlModeType
- Dynamic_DC_CLResControlModeType contains parameters for charge/discharge control

Protocol elements:
- DepartureTime
- MinimumSOC
- TargetSOC
- AckMaxDelay
- EVSEMaximumChargePower
- EVSEMinimumChargePower
- EVSEMaximumChargeCurrent
- EVSEMaximumVoltage
- EVSEMaximumDischargePower
- EVSEMinimumDischargePower
- EVSEMaximumDischargeCurrent
- EVSEMinimumVoltage

Security observations:
- The schema does not directly indicate security mechanisms but defines parameters that could influence secure charging session configurations.

Attack surface hints:
- Potential manipulation of charge/discharge parameters could impact session safety and efficiency.
- External interfaces for setting these parameters may introduce vulnerabilities if not properly secured.

Protocol relevance:
- This figure is essential for understanding how dynamic DC charging control modes are structured in ISO 15118-20.
- It provides insight into the parameters that define EVSE capabilities during a charging session.

Visible text:
- Dynamic_DC_CLResControlModeType (extension)
- DepartureTime
- MinimumSOC
- TargetSOC
- AckMaxDelay
- EVSEMaximumChargePower
- EVSEMinimumChargePower
- EVSEMaximumChargeCurrent
- EVSEMaximumVoltage
- EVSEMaximumDischargePower
- EVSEMinimumDischargePower
- EVSEMaximumDischargeCurrent
- EVSEMinimumVoltage
- BPT_Dynamic_DC_CLResControlIM
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 190 — Schema diagram - BPT_Dynamic_DC_CLKControlModeType The elements of this message are used according to Table 181.</div>


<div style="text-align: center;">Table 181 — Semantics and type definition for BPT_Dynamic_DC_CLResControlModeType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>DepartureTime</td><td style='text-align: center; word-wrap: break-word;'>simpleType: xs:unsignedInt</td><td style='text-align: center; word-wrap: break-word;'>Optional: This element is used to indicate when the user intends to finish the charging process. Only used when service parameter MobilityNeedsMode was set to 2 The value is encoded in seconds since the TimeStamp of the message header (see [V2G20-2104]).</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>MinimumSOC</td><td style='text-align: center; word-wrap: break-word;'>simpleType: percentValueType refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional: New MinimumSOC value updated by the user from EVSE&#x27;s side Only used when service parameter MobilityNeedsMode was set to 2.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>TargetSOC</td><td style='text-align: center; word-wrap: break-word;'>simpleType: percentValueType refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional: New TargetSOC value updated by the user from EVSE&#x27;s side Only used when service parameter MobilityNeedsMode was set to 2.</td></tr></table>