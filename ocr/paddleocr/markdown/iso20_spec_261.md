[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 112 — Schema diagram - Dynamic_SEResControlModeType | Table 109 — Semantics and type definition for Dynamic_SEResControlModeType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_191_165_933_406.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of Dynamic_SEResControlModeType showing its relationship with parameters like DepartureTime, MinimumSOC, TargetSOC, AbsolutePriceSchedule, and PriceLevelSchedule.

Detailed description:
The schema diagram illustrates the structure of Dynamic_SEResControlModeType, which is a key component in ISO 15118-20 for defining dynamic scheduling and control modes between the EVCC and SECC. It shows that Dynamic_SEResControlModeType contains multiple instances of parameters including DepartureTime, MinimumSOC, and TargetSOC. Additionally, it includes two types of price schedules: AbsolutePriceSchedule and PriceLevelSchedule. This structure supports flexible energy management and pricing strategies during EV charging sessions.

Entities:
- Dynamic_SEResControlModeType
- DepartureTime
- MinimumSOC
- TargetSOC
- AbsolutePriceSchedule
- PriceLevelSchedule

Relations:
- Dynamic_SEResControlModeType contains multiple instances of DepartureTime, MinimumSOC, and TargetSOC.
- Dynamic_SEResControlModeType includes both AbsolutePriceSchedule and PriceLevelSchedule.

Protocol elements:
- Dynamic_SEResControlModeType
- DepartureTime
- MinimumSOC
- TargetSOC
- AbsolutePriceSchedule
- PriceLevelSchedule

Security observations:
- The schema does not directly indicate any security mechanisms but implies that secure transmission of these parameters is crucial to prevent tampering with charging schedules and prices.

Attack surface hints:
- Potential vulnerabilities could arise if the parameters within Dynamic_SEResControlModeType are not properly authenticated and encrypted, allowing for manipulation of charging times and costs.

Protocol relevance:
- Understanding the structure of Dynamic_SEResControlModeType is essential for implementing dynamic energy management features in EV charging protocols.
- The inclusion of various price schedules enables more sophisticated billing and incentive models in vehicle-to-grid interactions.

Visible text:
- Dynamic_SEResControlModeType
- DepartureTime
- MinimumSOC
- TargetSOC
- AbsolutePriceSchedule
- PriceLevelSchedule
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 112 — Schema diagram - Dynamic_SEResControlModeType</div>


The elements of this message are used according to Table 109.

<div style="text-align: center;">Table 109 — Semantics and type definition for Dynamic_SEResControlModeType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>DepartureTime</td><td style='text-align: center; word-wrap: break-word;'>simpleType: xs:unsignedInt</td><td style='text-align: center; word-wrap: break-word;'>Optional: This element is used to indicate when the EV intends to finish the charging process Only used when service parameter MobilityNeedsMode was set to 2. The value is encoded in seconds since the TimeStamp of the message header (see [V2G20-2104]).</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>TargetSOC</td><td style='text-align: center; word-wrap: break-word;'>simpleType: percentValueType refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional: New TargetSOC value updated by the user from EVSE&#x27;s side Only used when service parameter MobilityNeedsMode was set to 2.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>MinimumSOC</td><td style='text-align: center; word-wrap: break-word;'>simpleType: percentValueType refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional: New MinimumSOC value updated by the user from EVSE&#x27;s side Only used when service parameter MobilityNeedsMode was set to 2.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>AbsolutePriceSchedule</td><td style='text-align: center; word-wrap: break-word;'>complexType: AbsolutePriceScheduleType refer to 8.3.5.3.49</td><td style='text-align: center; word-wrap: break-word;'>Optional: Absolute price schedule for this session.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>PriceLevelSchedule</td><td style='text-align: center; word-wrap: break-word;'>complexType: PriceLevelScheduleType refer to 8.3.5.3.62</td><td style='text-align: center; word-wrap: break-word;'>Optional: PriceLevel schedule for this session.</td></tr></table>

[V2G20-1640] The SECC shall only send MinimumSOC that is less than or equal to TargetSOC.

[V2G20-2660] If the EVCC selected the service parameter "MobilityNeedsMode" set to 2 and the SECC received new values for departure time, target SOC or minimum SOC from a secondary actor, the SECC shall include those updated values in DepartureTime, TargetSOC or MinimumSOC, respectively.

[V2G20-1648] If the EVCC selected the service parameter MobilityNeedsMode set to 2 and the EVCC receives a ScheduleExchangeRes with DepartureTime, TargetSOC or MinimumSOC in Dynamic_SEResControlMode, and if the EVCC accepts this DepartureTime,