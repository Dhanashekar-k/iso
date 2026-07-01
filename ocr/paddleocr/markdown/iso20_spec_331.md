[V2G20-1769]

The SECC and the EVCC shall implement this type as defined in Figure 178 and Table 169.



[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 178 — Schema diagram - BPT_Dynamic_AC_CLResControlModeType
The elements of this message are used according to Table 169. | Table 169 — Semantics and type definition for BPT_Dynamic_AC_CLResControlModeType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_170_247_931_941.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of BPT_Dynamic_AC_CLResControlModeType, detailing its elements and extensions relevant to ISO 15118-20 AC charging control modes.

Detailed description:
This schema diagram represents the structure of the BPT_Dynamic_AC_CLResControlModeType, which is an extension type used in ISO 15118-20 for defining dynamic AC charging control modes between the EVCC and SECC. It includes base elements like DepartureTime, MinimumSOC, TargetSOC, and AckMaxDelay, along with extended elements specifying target and present active/reactive power levels across phases L1, L2, and L3. This structure is crucial for negotiating and controlling power delivery parameters during charging sessions.

Entities:
- BPT_Dynamic_AC_CLResControlModeType
- Dynamic_AC_CLResControlModeType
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
- BPT_Dynamic_AC_CLResControlModeType extends Dynamic_AC_CLResControlModeType
- Base elements relate to core charging parameters
- Extended elements specify phase-specific power levels

Protocol elements:
- BPT_Dynamic_AC_CLResControlModeType
- Dynamic_AC_CLResControlModeType
- AC charging control mode
- target power
- present power
- phase-specific power
- extension type

Security observations:
- No direct security elements are depicted, but the integrity of these parameters is critical for secure charging operations.
- Manipulation of power parameters could lead to safety or billing issues.

Attack surface hints:
- Potential tampering with power level specifications could affect charging efficiency and grid stability.
- Trust boundary exists between EVCC and SECC regarding accurate reporting of power parameters.

Protocol relevance:
- This figure is essential for understanding how dynamic AC charging parameters are structured and negotiated in ISO 15118-20.
- It provides insight into the detailed control mechanisms required for efficient and flexible AC charging sessions.

Visible text:
- BPT_Dynamic_AC_CLResControlIM...
- Dynamic_AC_CLResControlModeType (extension)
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


<div style="text-align: center;">Figure 178 — Schema diagram - BPT_Dynamic_AC_CLResControlModeType The elements of this message are used according to Table 169.</div>


<div style="text-align: center;">Table 169 — Semantics and type definition for BPT_Dynamic_AC_CLResControlModeType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>DepartureTime</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:unsignedInt</td><td style='text-align: center; word-wrap: break-word;'>Optional:This element is used to indicate when the EV intends to finish the charging process.Only used when service parameter MobilityNeedsMode was set to 2The value is encoded in seconds since the TimeStamp of the message header (see [V2G20-2104]).</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>MinimumSOC</td><td style='text-align: center; word-wrap: break-word;'>simpleType:percentValueTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional:New MinimumSOC value updated by the user from EVSE&#x27;s sideOnly used when service parameter MobilityNeedsMode was set to 2.</td></tr></table>