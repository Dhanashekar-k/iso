[V2G20-1348] The EVCC and the SECC shall implement this type as defined in Table 171 and Figure 180.

[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 180 — Schema diagram - DC_CPDReqEnergyTransferModeType | The elements of this message are used according to Table 171. | Table 171 — Semantics and type definition for DC_CPDReqEnergyTransferModeType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_215_244_908_584.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of the DC_CPDReqEnergyTransferModeType message structure in ISO 15118-20.

Detailed description:
This schema diagram illustrates the structure of the DC_CPDReqEnergyTransferModeType message, which is part of the ISO 15118-20 protocol. It shows the relationship between the main message type and its constituent elements, including power, current, voltage limits, and target SOC. The diagram highlights how these parameters are organized within the message, providing a clear view of the data model used during DC charging sessions between the EVCC and SECC.

Entities:
- DC_CPDReqEnergyTransferModeType
- EVMaximumChargePower
- EVMinimumChargePower
- EVMaximumChargeCurrent
- EVMinimumChargeCurrent
- EVMaximumVoltage
- EVMinimumVoltage
- TargetSOC

Relations:
- DC_CPDReqEnergyTransferModeType contains multiple instances of power, current, and voltage limits, along with TargetSOC.
- The elements are related through containment within the main message type.

Protocol elements:
- DC_CPDReqEnergyTransferModeType
- EVCC
- SECC
- V2GTP
- message structure
- data model

Security observations:
- The structure ensures that critical charging parameters are communicated securely and consistently between the EVCC and SECC.
- The inclusion of maximum and minimum values provides a range check mechanism, enhancing safety and preventing out-of-bound conditions.

Attack surface hints:
- Potential tampering with the message contents could lead to unsafe charging conditions.
- The trust boundary exists between the EVCC and SECC, where the integrity of the message must be maintained.

Protocol relevance:
- This figure is crucial for understanding the data model used in DC charging requests within ISO 15118-20.
- It helps in defining the expected format and content of messages exchanged between the EVCC and SECC during charging sessions.

Visible text:
- DC_CPDReqEnergyTransferModeType
- EVMaximumChargePower
- EVMinimumChargePower
- EVMaximumChargeCurrent
- EVMinimumChargeCurrent
- EVMaximumVoltage
- EVMinimumVoltage
- TargetSOC
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 180 — Schema diagram - DC_CPDReqEnergyTransferModeType</div>


<div style="text-align: center;">The elements of this message are used according to Table 171.</div>


<div style="text-align: center;">Table 171 — Semantics and type definition for DC_CPDReqEnergyTransferModeType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMaximumChargePower</td><td style='text-align: center; word-wrap: break-word;'>complexType: RationalNumberType refer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Maximum charge power supported by the EV.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMinimumChargePower</td><td style='text-align: center; word-wrap: break-word;'>complexType: RationalNumberType refer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Any target power between this level and zero may, for technical reasons, result in a drop of the actual power to zero watts.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMaximumChargeCurrent</td><td style='text-align: center; word-wrap: break-word;'>complexType: RationalNumberType refer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Maximum charge current supported by the EV.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMinimumChargeCurrent</td><td style='text-align: center; word-wrap: break-word;'>complexType: RationalNumberType refer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Any target current between this level and zero may, for technical reasons, result in a drop of the actual current to zero ampere.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMaximumVoltage</td><td style='text-align: center; word-wrap: break-word;'>complexType: RationalNumberType refer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Maximum voltage allowed by the EV.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMinimumVoltage</td><td style='text-align: center; word-wrap: break-word;'>complexType: RationalNumberType refer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Minimum voltage allowed by the EV.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>TargetSOC</td><td style='text-align: center; word-wrap: break-word;'>simpleType: percentValueType refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional: SOC at which the EV considers the battery to be fully charged.</td></tr></table>