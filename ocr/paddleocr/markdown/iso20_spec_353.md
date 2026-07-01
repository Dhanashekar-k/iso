[V2G20-2672] If the EVCC selected the service parameter MobilityNeedsMode set to 2 and EVCC receives a DC_ChargeLoopRes message with DepartureTime, TargetSOC or MinimumSOC, and if the EVCC cannot accept this DepartureTime, TargetSOC or MinimumSOC, e.g. for internal reasons, then the EVCC shall send different values in a DC_ChargeLoopReq than the values in DC_ChargeLoopRes within the number of seconds stated in AckMaxDelay of the DC_ChargeLoopRes.

####### 8.3.5.5.7.6 BPT_Scheduled_DC_CLResControlModeType

[V2G20-1771] The SECC and the EVCC shall implement this type as defined in Table 182 and Figure 191.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.5.7.6 BPT_Scheduled_DC_CLResControlModeType
Caption: Figure 191 — Schema diagram - BPT_Scheduled_DC_CLResControlModeType
The elements of this message are used according to Table 182. | Table 182 — Semantics and type definition for BPT_Scheduled_DC_CLResControlModeType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_160_480_932_927.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of BPT_Scheduled_DC_CLResControlModeType, detailing its extension properties related to charge and discharge limits.

Detailed description:
The schema diagram represents the BPT_Scheduled_DC_CLResControlModeType, which extends Scheduled_DC_CLResControlModeType. It specifies various parameters defining the maximum and minimum charge power, charge current, and voltage, as well as discharge power and current limits. These parameters are crucial for configuring the operational boundaries of DC charging and discharging processes within the ISO 15118-20 protocol.

Entities:
- BPT_Scheduled_DC_CLResControlModeType
- Scheduled_DC_CLResControlModeType
- EVSEMaximumChargePower
- EVSEMinimumChargePower
- EVSEMaximumChargeCurrent
- EVSEMaximumVoltage
- EVSEMaximumDischargePower
- EVSEMinimumDischargePower
- EVSEMaximumDischargeCurrent
- EVSEMinimumVoltage

Relations:
- BPT_Scheduled_DC_CLResControlModeType extends Scheduled_DC_CLResControlModeType
- Scheduled_DC_CLResControlModeType includes charge-related parameters
- Scheduled_DC_CLResControlModeType includes discharge-related parameters

Protocol elements:
- BPT_Scheduled_DC_CLResControlModeType
- Scheduled_DC_CLResControlModeType
- EVSE parameters
- extension relationship

Security observations:
- The specified parameters ensure that charging/discharging operations remain within secure and safe limits, reducing the risk of overloading or underperformance.

Attack surface hints:
- Potential vulnerabilities could arise if these parameters are tampered with, leading to unsafe charging conditions.

Protocol relevance:
- This figure is essential for understanding how the BPT_Scheduled_DC_CLResControlModeType defines operational constraints for DC charging and discharging.
- It provides insight into the data structure necessary for implementing the ISO 15118-20 protocol's control modes.

Visible text:
- Scheduled_DC_CLResControlModeType (extension)
- BPT_Scheduled_DC_CLResControl...
- EVSEMaximumChargePower
- EVSEMinimumChargePower
- EVSEMaximumChargeCurrent
- EVSEMaximumVoltage
- EVSEMaximumDischargePower
- EVSEMinimumDischargePower
- EVSEMaximumDischargeCurrent
- EVSEMinimumVoltage
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 191 — Schema diagram - BPT_Scheduled_DC_CLResControlModeType The elements of this message are used according to Table 182.</div>


<div style="text-align: center;">Table 182 — Semantics and type definition for BPT_Scheduled_DC_CLResControlModeType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEMaximumChargePower</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Maximum power the EVSE can deliver.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEMinimumChargePower</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Any target power between this level and zero may, for technical reasons, result in a drop of the actual power to zero watts.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEMaximumChargeCurrent</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Maximum current the EVSE can deliver.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEMaximumVoltage</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Maximum voltage the EVSE can deliver.</td></tr></table>