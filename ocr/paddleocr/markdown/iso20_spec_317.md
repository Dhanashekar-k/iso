NOTE 2 Due to the uncertainties of measurement, see Annex O, and voltage drops on the cables, the EVCC can only understand how its charging behavior will impact the final bill of the customer, if the SECC provides the EVSEPresentActivePower, which is a key parameter for selecting the applied pricing rules.

###### 8.3.5.4.6 Scheduled AC CLRes ControlModeType

[V2G20-1756]

The SECC and the EVCC shall implement this type as defined in Table 164 and Figure 173.



[IMAGE_DESCRIPTION]
Clause context: 8.3.5.4.6 Scheduled AC CLRes ControlModeType
Caption: Figure 173 — Schema diagram - Scheduled_AC_CLResControlModeType | Table 164 — Semantics and type definition for Scheduled_AC_CLResControlModeType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_209_389_915_819.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of Scheduled_AC_CLResControlModeType showing its relationship with power-related parameters in ISO 15118-20.

Detailed description:
The schema diagram illustrates the structure of Scheduled_AC_CLResControlModeType, which is a critical component in the ISO 15118-20 protocol for defining scheduled AC charging control modes. It shows a one-to-many relationship between Scheduled_AC_CLResControlModeType and various power parameters including EVSETargetActivePower, EVSETargetReactivePower, and EVSEPresentActivePower across different phases (L1, L2, L3). This structure supports the exchange of power scheduling information between the EVCC and SECC during the charging process.

Entities:
- Scheduled_AC_CLResControlModeType
- EVSETargetActivePower
- EVSETargetReactivePower
- EVSEPresentActivePower

Relations:
- Scheduled_AC_CLResControlModeType contains multiple instances of EVSETargetActivePower, EVSETargetReactivePower, and EVSEPresentActivePower for each phase.

Protocol elements:
- Scheduled_AC_CLResControlModeType
- EVSETargetActivePower_L1
- EVSETargetActivePower_L2
- EVSETargetActivePower_L3
- EVSETargetReactivePower_L1
- EVSETargetReactivePower_L2
- EVSETargetReactivePower_L3
- EVSEPresentActivePower_L1
- EVSEPresentActivePower_L2
- EVSEPresentActivePower_L3

Security observations:
- The schema does not directly indicate security mechanisms but implies the importance of secure data transmission for power parameters to prevent tampering with charging schedules.

Attack surface hints:
- Potential vulnerabilities could arise if the power parameters are not properly authenticated and encrypted, allowing for manipulation of charging schedules.

Protocol relevance:
- Understanding this schema is crucial for implementing correct power scheduling logic in both EVCC and SECC.
- It ensures interoperability and accurate power management in AC charging sessions as per ISO 15118-20.

Visible text:
- Scheduled_AC_CLResControlModeType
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


<div style="text-align: center;">Figure 173 — Schema diagram - Scheduled_AC_CLResControlModeType</div>


The elements of this message are used according to Table 164.

<div style="text-align: center;">Table 164 — Semantics and type definition for Scheduled_AC_CLResControlModeType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSETargetActivePower</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Target active power requested by the EVSE</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSETargetActivePower_L2</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Target active power requested by the EVSE on phase L2 (as defined in 8.3.5.2.2)</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSETargetActivePower_L3</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Target active power requested by the EVSE on phase L3 (as defined in 8.3.5.2.2)</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSETargetReactivePower</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Target reactive power requested by the EVSE</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSETargetReactivePower_L2</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Target reactive power requested by the EVSE on phase L2 (as defined in 8.3.5.2.2)</td></tr></table>