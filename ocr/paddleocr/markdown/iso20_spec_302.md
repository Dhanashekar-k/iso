[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 165 — Schema diagram — PriceLevelScheduleType | The elements of this message are used according to Table 156. | Table 156 — Semantics and type definition for PriceLevelScheduleType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_307_172_937_585.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of PriceLevelScheduleType within the ISO 15118-20 standard.

Detailed description:
This schema diagram details the composition of the PriceLevelScheduleType, which extends PriceScheduleType. It includes attributes like Id and elements such as TimeAnchor, PriceScheduleID, PriceScheduleDescription, NumberOfPriceLevels, and PriceLevelScheduleEntries. This structure is crucial for defining price schedules in EV charging communications between EVCC and SECC.

Entities:
- PriceLevelScheduleType
- PriceScheduleType
- TimeAnchor
- PriceScheduleID
- PriceScheduleDescription
- NumberOfPriceLevels
- PriceLevelScheduleEntries

Relations:
- PriceLevelScheduleType extends PriceScheduleType
- PriceLevelScheduleType contains attributes and multiple elements

Protocol elements:
- PriceLevelScheduleType
- PriceScheduleType
- attributes
- elements
- extension

Security observations:
- No direct security elements are depicted, but the integrity of PriceLevelScheduleType is critical for secure charging transactions.

Attack surface hints:
- Potential tampering with PriceLevelScheduleType could affect charging costs, indicating a need for secure data transmission and validation mechanisms.

Protocol relevance:
- Understanding PriceLevelScheduleType is essential for implementing dynamic pricing in EV charging sessions.
- This schema ensures consistent representation of price schedules across different EV charging scenarios.

Visible text:
- PriceLevelScheduleType
- PriceScheduleType (extension)
- TimeAnchor
- PriceScheduleID
- PriceScheduleDescription
- attributes
- Id
- NumberOfPriceLevels
- PriceLevelScheduleEntries
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 165 — Schema diagram — PriceLevelScheduleType</div>


<div style="text-align: center;">The elements of this message are used according to Table 156.</div>


<div style="text-align: center;">Table 156 — Semantics and type definition for PriceLevelScheduleType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Id</td><td style='text-align: center; word-wrap: break-word;'>simpleType: xs:ID</td><td style='text-align: center; word-wrap: break-word;'>This element is used for referencing this type in the message header when a signature needs to be applied.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>TimeAnchor</td><td style='text-align: center; word-wrap: break-word;'>simpleType: xs:unsignedLong</td><td style='text-align: center; word-wrap: break-word;'>The time that defines the starting point for the PriceLevelSchedule. The value is encoded at microseconds resolution in SECC time, a concept that is defined in 8.3.3.3. In context of price level the TimeAnchor will define a time that either is the present or some point in the near past.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>PriceScheduleID</td><td style='text-align: center; word-wrap: break-word;'>simpleType: numericIDType refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Unique ID for the price schedule</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>PriceScheduleDescription</td><td style='text-align: center; word-wrap: break-word;'>simpleType: descriptionType refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional: Optional description of the PriceSchedule.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>NumberOfPriceLevels</td><td style='text-align: center; word-wrap: break-word;'>simpleType: xs:unsignedByte</td><td style='text-align: center; word-wrap: break-word;'>Defines the overall number of distinct PriceLevel elements used across all PriceLevelSchedules.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>PriceLevelScheduleEntries</td><td style='text-align: center; word-wrap: break-word;'>complexType: PriceLevelScheduleEntryListType Refer 8.3.5.3.63</td><td style='text-align: center; word-wrap: break-word;'>List of entries of the PriceLevelSchedule</td></tr></table>