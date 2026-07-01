
<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>PriceLevelSchedule</td><td style='text-align: center; word-wrap: break-word;'>complexType:PriceLevelScheduleTypePriceScheduleTyperefer to 8.3.5.3.62</td><td style='text-align: center; word-wrap: break-word;'>Optional:PriceLevel schedule for this session</td></tr></table>

<div style="text-align: center;">[V2G20-2176] The SECC shall either provide an AbsolutePriceSchedule or a PriceLevelSchedule as part of the ChargingScheduleType.</div>


###### 8.3.5.3.41 EVEnergyOfferType

The EVEnergyOffer extends the scheduled control mode by adding the possibility for EVCCs to offer energy (discharging capabilities) for a certain price per kWh to the infrastructure. This offer can be included by the SECC into the DischargingSchedule and be offered back to the EVCC again. The EVPowerSchedule describes the maximum flexibility to feedback energy regarding time and power, the energy amount is limited and defined by the absolute value of EVTargetEnergyRequest. A negative value indicates the willingness to discharge under specific conditions, a positive value indicates that the EV currently is not able to offer energy to discharge.

[V2G20-1881]

The SECC and the EVCC shall implement this type as defined in Figure 138 and Table 135.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.41 EVEnergyOfferType
Caption: Figure 138 — Schema diagram - EVEnergyOfferType | Table 135 — Semantics and type definition for EVEnergyOfferType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_357_733_902_823.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of EVEnergyOfferType showing its relationship with EVPowerSchedule and EVAbsolutePriceSchedule.

Detailed description:
The diagram illustrates the schema structure of EVEnergyOfferType within the ISO 15118-20 standard. It shows that EVEnergyOfferType contains two main components: EVPowerSchedule and EVAbsolutePriceSchedule. This structure defines how energy offers are communicated between the EVCC (Electric Vehicle Communication Controller) and the SECC (Station Communication Controller). The diagram emphasizes the composition of EVEnergyOfferType, which is crucial for defining energy schedules and pricing information during the charging process.

Entities:
- EVEnergyOfferType
- EVPowerSchedule
- EVAbsolutePriceSchedule

Relations:
- EVEnergyOfferType contains EVPowerSchedule
- EVEnergyOfferType contains EVAbsolutePriceSchedule

Protocol elements:
- EVEnergyOfferType
- EVPowerSchedule
- EVAbsolutePriceSchedule

Security observations:
- The schema does not directly indicate any security mechanisms but implies the importance of secure data exchange for energy offers.

Attack surface hints:
- Potential tampering with energy offer details could impact billing and charging efficiency.

Protocol relevance:
- Understanding the structure of EVEnergyOfferType is essential for implementing correct energy scheduling and pricing logic in EV charging communications.
- This schema ensures consistency in how energy offers are represented and processed by both EVCC and SECC.

Visible text:
- EVEnergyOfferType
- EVPowerSchedule
- EVAbsolutePriceSchedule
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 138 — Schema diagram - EVEnergyOfferType</div>


The elements of this message are used according to Table 135.

<div style="text-align: center;">Table 135 — Semantics and type definition for EVEnergyOfferType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVPowerSchedule</td><td style='text-align: center; word-wrap: break-word;'>complexType:EVPowerScheduleTyperefer to 8.3.5.3.42</td><td style='text-align: center; word-wrap: break-word;'>Encapsulating element describing all relevant details for one EVPowerSchedule as defined by the EVCC. It is used to communicate the hard limit of discharging power.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVAbsolutePriceSchedule</td><td style='text-align: center; word-wrap: break-word;'>complexType:EVAbsolutePriceScheduleTyperefer to 8.3.5.3.45</td><td style='text-align: center; word-wrap: break-word;'>Optional:EVAbsolutePriceSchedule for this session. It is used to communicate the Price for which the EV offers to discharge its stored energy.</td></tr></table>

###### 8.3.5.3.42 EVPowerScheduleType

[V2G20-1882]

The SECC and the EVCC shall implement this type as defined in Figure 139 and Table 136.



[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.42 EVPowerScheduleType
Caption:
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_345_1436_914_1525.jpg
Diagram type: data_structure
Normative status: normative

Short summary:
Illustration of the EVPowerScheduleType data structure used in ISO 15118-20 for power scheduling between EVCC and SECC.

Detailed description:
The image depicts the composition of the EVPowerScheduleType data structure, which is crucial for defining power schedules in the ISO 15118-20 protocol. It shows that EVPowerScheduleType includes a TimeAnchor and a collection of EVPowerScheduleEntries. This structure enables the SECC and EVCC to exchange detailed power schedule information, ensuring coordinated charging operations.

Entities:
- EVPowerScheduleType
- TimeAnchor
- EVPowerScheduleEntries

Relations:
- EVPowerScheduleType contains TimeAnchor
- EVPowerScheduleType contains multiple EVPowerScheduleEntries

Protocol elements:
- EVPowerScheduleType
- TimeAnchor
- EVPowerScheduleEntries

Security observations:
- The structure does not directly indicate any security mechanisms but is part of a larger protocol where security (e.g., TLS, certificates) would apply to protect the integrity and confidentiality of exchanged power schedules.

Attack surface hints:
- Potential tampering with power schedule entries could disrupt charging operations, though this risk is mitigated by overall protocol security measures.

Protocol relevance:
- Understanding EVPowerScheduleType is essential for implementing correct power scheduling logic in both SECC and EVCC.
- This data structure supports the dynamic adjustment of power based on grid conditions and user preferences.

Visible text:
- EVPowerScheduleType
- TimeAnchor
- EVPowerScheduleEntries
[/IMAGE_DESCRIPTION]
