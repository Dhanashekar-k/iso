<div style="text-align: center;">Table 147 — Semantics and type definition for PriceRuleStackType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Duration</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:unsignedInt</td><td style='text-align: center; word-wrap: break-word;'>Duration of the stack of price rulesThe amount of seconds that define the duration of the given PriceRule(s).Note that this allows for roughly 17,8 h per PriceRuleStack.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>PriceRule</td><td style='text-align: center; word-wrap: break-word;'>complexType:PriceRuleTypeRefer to 8.3.5.3.54</td><td style='text-align: center; word-wrap: break-word;'>Contains the PriceRule(s).</td></tr></table>

[V2G20-1901] All PriceRule elements in PriceRuleStackType shall all start at the same time.

NOTE 1 PriceRuleStack allows for PriceRule elements with different PowerRangeStart values.

[V2G20-1902] A PriceRuleStack shall become active when the previous PriceRuleStack has expired, or when it is the first PriceRuleStack in the AbsolutePriceSchedule.

[V2G20-1903] A PriceRuleStack expires when the current time is greater than the starting time of the PriceRuleStack plus the Duration.

[V2G20-1904] The first PriceRuleStack shall start at the same time as the parent AbsolutePriceScheduleType's TimeAnchor.

NOTE 2 There can be more than one PriceRule in a PriceRuleStack, in which case those PriceRule elements are stacked.

NOTE 3 If the PriceRuleStack is not intended to be stacked, then there will only be one PriceRule in that PriceRuleStack.

###### 8.3.5.3.54 PriceRuleType

[V2G20-1764] The SECC and the EVCC shall implement this type as defined in Figure 157 and Table 148.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.54 PriceRuleType
Caption: Figure 157 — Schema diagram - PriceRuleType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_281_1077_839_1364.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of the PriceRuleType in ISO 15118-20, detailing its relationship with various fee types and environmental factors.

Detailed description:
The schema diagram represents the hierarchical structure of the PriceRuleType, which is a critical component in defining pricing rules within the ISO 15118-20 standard. It shows that PriceRuleType contains multiple elements including EnergyFee, ParkingFee, ParkingFeePeriod, CarbonDioxideEmission, RenewableGenerationPercentage, and PowerRangeStart. These elements collectively define the cost structure and environmental impact considerations for EV charging sessions. The diagram uses UML-style notation to depict the composition and cardinality of these elements.

Entities:
- PriceRuleType
- EnergyFee
- ParkingFee
- ParkingFeePeriod
- CarbonDioxideEmission
- RenewableGenerationPercentage
- PowerRangeStart

Relations:
- PriceRuleType contains EnergyFee
- PriceRuleType contains ParkingFee
- PriceRuleType contains ParkingFeePeriod
- PriceRuleType contains CarbonDioxideEmission
- PriceRuleType contains RenewableGenerationPercentage
- PriceRuleType contains PowerRangeStart

Protocol elements:
- PriceRuleType
- EnergyFee
- ParkingFee
- ParkingFeePeriod
- CarbonDioxideEmission
- RenewableGenerationPercentage
- PowerRangeStart

Security observations:
- The schema does not directly indicate any security mechanisms but implies the need for secure data transmission of pricing and environmental information between EVCC and SECC.

Attack surface hints:
- Potential tampering with price-related data could lead to financial discrepancies.
- Manipulation of environmental factor data might mislead about the carbon footprint of charging sessions.

Protocol relevance:
- Understanding the PriceRuleType structure is essential for implementing accurate billing and environmental reporting in EV charging systems.
- This schema ensures consistency in how pricing and environmental data are communicated between the EVCC and SECC.

Visible text:
- PriceRuleType
- EnergyFee
- ParkingFee
- ParkingFeePeriod
- CarbonDioxideEmission
- RenewableGenerationPercentage
- PowerRangeStart
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 157 — Schema diagram - PriceRuleType</div>


The elements of this message are used according to Table 148.