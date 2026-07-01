<div style="text-align: center;">Table 157 — Semantics and type definition for PriceLevelScheduleEntryListType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>PriceLevelScheduleEntry</td><td style='text-align: center; word-wrap: break-word;'>complexType:PriceLevelScheduleEntryTyperefer to 8.3.5.3.64</td><td style='text-align: center; word-wrap: break-word;'>Encapsulating element describing all relevant details for one price level entry.The number of PowerScheduleEntry elements is limited by the parameter MaximumSupportingPoints (according to [V2G20-1056]).</td></tr></table>

[V2G20-2169] The valid range for the value of the PriceLevelScheduleEntry element shall be defined as being between zero and the value of NumberOfPriceLevels element, including the boundary values.

###### 8.3.5.3.64 PriceLevelScheduleEntryType

[V2G20-1924] The SECC and the EVCC shall implement this type as defined in Figure 167 and Table 158.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.64 PriceLevelScheduleEntryType
Caption: Figure 167 — Schema diagram — PriceLevelScheduleEntryType | Table 158 — Semantics and type definition for PriceLevelScheduleEntryType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_381_634_873_724.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of the PriceLevelScheduleEntryType showing its composition in ISO 15118-20.

Detailed description:
The schema diagram illustrates the structure of the PriceLevelScheduleEntryType, a data type used within ISO 15118-20 for defining entries in a price level schedule. It shows that each instance of PriceLevelScheduleEntryType contains two mandatory elements: Duration and PriceLevel. This structure enables the EVCC to understand pricing information over time intervals, facilitating the calculation of cost-optimized charging profiles.

Entities:
- PriceLevelScheduleEntryType
- Duration
- PriceLevel

Relations:
- PriceLevelScheduleEntryType contains Duration
- PriceLevelScheduleEntryType contains PriceLevel

Protocol elements:
- PriceLevelScheduleEntryType
- Duration
- PriceLevel

Security observations:
- No direct security elements are depicted in this schema diagram.
- The integrity and confidentiality of PriceLevelScheduleEntryType should be ensured through higher-level protocol mechanisms such as TLS.

Attack surface hints:
- Potential tampering with PriceLevel or Duration values could impact cost calculations, but this risk is mitigated by the overall ISO 15118-20 security framework.

Protocol relevance:
- Understanding the PriceLevelScheduleEntryType is crucial for implementing dynamic pricing features in EV charging sessions.
- The PriceLevel element allows the EVCC to optimize charging based on cost, enhancing user experience and grid efficiency.

Visible text:
- PriceLevelScheduleEntryType
- Duration
- PriceLevel
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 167 — Schema diagram — PriceLevelScheduleEntryType</div>


The elements of this message are used according to Table 158.

<div style="text-align: center;">Table 158 — Semantics and type definition for PriceLevelScheduleEntryType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Duration</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:unsignedInt</td><td style='text-align: center; word-wrap: break-word;'>The amount of seconds that define the duration of the given PriceLevelScheduleEntry.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>PriceLevel</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:unsignedByte</td><td style='text-align: center; word-wrap: break-word;'>Defines the price level of this PriceLevelScheduleEntry (referring to NumberOfPriceLevels). Small values for the PriceLevel represent a cheaper PriceLevelScheduleEntry. Large values for the PriceLevel represent a more expensive PriceLevelScheduleEntry.</td></tr></table>

<div style="text-align: center;">[V2G20-2170] The value of PriceLevel element shall indicate which price level is used for the duration of this PriceLevelScheduleEntry.</div>


NOTE 1 The PriceLevel element is provided to enable the EVCC to calculate a price optimized charging profile in addition to the power limits.

NOTE 2 During the actual charging loop the present power level which is relevant for the PriceLevel can be observed by the EVCC in different ways. For AC charging it is provided by the SECC via the element EVSEPresentActivePower. For DC charging it is computed based on the EVSEPresentVoltage and EVSEPresentCurrent elements.

G20-2171] The PriceLevel shall adhere to the following rule: The smaller the value for PriceLevel the cheaper is the actual energy price level for the respective duration. The higher the value for PriceLevel, the more expensive is the actual energy price level for the respective duration.