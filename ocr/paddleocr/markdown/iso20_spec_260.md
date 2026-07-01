[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 111 — Schema diagram - Scheduled_SEReqControlModeType | Table 108 — Semantics and type definition for scheduled_SEReqControlModeType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_283_165_976_409.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of Scheduled_SEReqControlModeType showing its relationship with various energy request parameters.

Detailed description:
The diagram illustrates the schema structure of Scheduled_SEReqControlModeType, which is a component of the ISO 15118-20 protocol used in EV charging communications. It shows a composite relationship where Scheduled_SEReqControlModeType contains multiple attributes related to energy requests, including DepartureTime, EVTargetEnergyRequest, EVMaximumEnergyRequest, EVMinimumEnergyRequest, and EVEnergyOffer. This structure is crucial for defining the control mode during scheduled charging sessions between the EVCC and SECC.

Entities:
- Scheduled_SEReqControlModeType
- DepartureTime
- EVTargetEnergyRequest
- EVMaximumEnergyRequest
- EVMinimumEnergyRequest
- EVEnergyOffer

Relations:
- Scheduled_SEReqControlModeType contains DepartureTime
- Scheduled_SEReqControlModeType contains EVTargetEnergyRequest
- Scheduled_SEReqControlModeType contains EVMaximumEnergyRequest
- Scheduled_SEReqControlModeType contains EVMinimumEnergyRequest
- Scheduled_SEReqControlModeType contains EVEnergyOffer

Protocol elements:
- Scheduled_SEReqControlModeType
- V2GTP
- EVCC
- SECC
- energy request parameters

Security observations:
- The schema ensures that all necessary energy request parameters are included in a structured format, reducing ambiguity and potential misinterpretation during data exchange.
- Proper validation of these parameters is essential to prevent injection attacks or unauthorized modifications.

Attack surface hints:
- Potential vulnerabilities could arise if the integrity of the energy request parameters is compromised, affecting the charging schedule and energy allocation.

Protocol relevance:
- This schema is fundamental for understanding how scheduled charging requests are structured and communicated within the ISO 15118-20 protocol.
- It provides a clear definition of the data elements required for the EVCC to specify its energy needs to the SECC in a scheduled control mode.

Visible text:
- Scheduled_SEReqControlModeType
- DepartureTime
- EVTargetEnergyRequest
- EVMaximumEnergyRequest
- EVMinimumEnergyRequest
- EVEnergyOffer
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 111 — Schema diagram - Scheduled_SEReqControlModeType</div>


The elements of this message are used according to Table 108.

<div style="text-align: center;">Table 108 — Semantics and type definition for scheduled_SEReqControlModeType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>DepartureTime</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:unsignedInt</td><td style='text-align: center; word-wrap: break-word;'>Optional:This element is used to indicate when the EV intends to finish the energy transfer process.The value is encoded in seconds since the TimeStamp of the message header (see [V2G20-2104]).</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVTargetEnergyRequest</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:The energy request of the EV it needs to fulfil the target SOC as specified by the owner.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMaximumEnergyRequest</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Maximum acceptable energy level of the EV.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMinimumEnergyRequest</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:The energy request of the EV it needs to fulfil the minimum SOC as specified by the owner.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVEnergyOffer</td><td style='text-align: center; word-wrap: break-word;'>complexType:EVEnergyOfferTyperefer to 8.3.5.3.41</td><td style='text-align: center; word-wrap: break-word;'>Optional:Includes several tuples of schedules from the EV.</td></tr></table>

NOTE If the EVTargetEnergyRequest has a negative value and the EVCC communicates an EVEnergyOffer, it is to be set as the amount of Energy the EV offers in the EVEnergyOffer at a certain price per kWh at a certain power-over-time.

###### 8.3.5.3.15 Dynamic_SEResControlModeType

This type contains all elements of the ScheduleExchangeRes message that are only required in case the control mode "Dynamic" is chosen.

[V2G20-1868]

The SECC and the EVCC shall implement this type as defined in Table 109 and Figure 112.

