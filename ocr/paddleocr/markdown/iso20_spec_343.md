[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 185 — Schema diagram - Scheduled_DC_CLResControlModeType | Table 176 — Semantics and type definition for Scheduled_DC_CLResControlModeType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_207_169_915_357.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of Scheduled_DC_CLResControlModeType showing its relationship with EVSE parameters.

Detailed description:
The diagram illustrates the schema structure of Scheduled_DC_CLResControlModeType, which includes multiple instances of EVSE parameters such as EVSEMaximumChargePower, EVSEMinimumChargePower, EVSEMaximumChargeCurrent, and EVSEMaximumVoltage. This schema defines how these parameters are organized within the control mode type, crucial for specifying charge limits in direct current (DC) charging sessions under ISO 15118-20.

Entities:
- Scheduled_DC_CLResControlModeType
- EVSEMaximumChargePower
- EVSEMinimumChargePower
- EVSEMaximumChargeCurrent
- EVSEMaximumVoltage

Relations:
- Scheduled_DC_CLResControlModeType contains multiple instances of EVSE parameters.

Protocol elements:
- Scheduled_DC_CLResControlModeType
- EVSE parameters
- schema structure

Security observations:
- The schema ensures that critical EVSE parameters are properly defined and contained within the control mode type, reducing ambiguity and potential misinterpretation during message exchanges.

Attack surface hints:
- Potential tampering with EVSE parameter values could lead to unsafe charging conditions if not properly authenticated and validated.

Protocol relevance:
- Understanding this schema is essential for implementing correct charge limit controls in DC charging sessions.
- It ensures interoperability between EVCC and SECC by defining a standardized format for charge control parameters.

Visible text:
- Scheduled_DC_CLResControlMod...
- EVSEMaximumChargePower
- EVSEMinimumChargePower
- EVSEMaximumChargeCurrent
- EVSEMaximumVoltage
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 185 — Schema diagram - Scheduled_DC_CLResControlModeType</div>


The elements of this message are used according to Table 176.

<div style="text-align: center;">Table 176 — Semantics and type definition for Scheduled_DC_CLResControlModeType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEMaximumChargePower</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Maximum power the EVSE can deliver.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEMinimumChargePower</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Minimum power the EVSE can deliver.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEMaximumChargeCurrent</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Maximum current the EVSE can deliver.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEMaximumVoltage</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Maximum voltage the EVSE can deliver.</td></tr></table>

###### 8.3.5.5.7 DC BPT

####### 8.3.5.5.7.1 BPT_DC_CPDReqEnergyTransferModeType

[V2G20-1458] The EVCC and the SECC shall implement this type as defined in Table 177 and Figure 186.