
<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>PriceAlgorithm</td><td style='text-align: center; word-wrap: break-word;'>simpleType:identifierTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>A string in URN notation which shall uniquely identify an algorithm that defines how to compute an energy fee sum for a specific power profile based on the EnergyFee information from the EVPriceRule elements</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVPriceRuleStacks</td><td style='text-align: center; word-wrap: break-word;'>complexType:EVPriceRuleStackListTypeRefer to 8.3.5.3.46</td><td style='text-align: center; word-wrap: break-word;'>A set of pricing rules for energy costs</td></tr></table>

[V2G20-2142] Only one currency shall be used for all EVAbsolutePriceSchedules.

NOTE 1 It is possible that the currency in EVAbsolutePriceSchedules can be different from the currency in AbsolutePriceSchedule.

NOTE 2 It is up to the SECC to decide on how to react to currencies that are unexpected.

[V2G20-2143] The number of EVPriceRules shall not exceed value of MaximumSupportingPoints.

NOTE 3 For requirements and informative text regarding PriceAlgorithm, please refer to 8.3.5.3.49.1 PriceAlgorithm identifiers.

###### 8.3.5.3.46 EVPriceRuleStackListType

[V2G20-1886] The SECC and the EVCC shall implement this type as defined in Figure 143 and Table 140.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.46 EVPriceRuleStackListType
Caption: Figure 143 — Schema diagram - EVPriceRuleStackListType | Table 140 — Semantics and type definition for EVPriceRuleStackListType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_305_865_815_934.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of EVPriceRuleStackListType showing its relationship with EVPriceRuleStack.

Detailed description:
The diagram illustrates the schema structure of EVPriceRuleStackListType within the ISO 15118-20 standard. It shows that EVPriceRuleStackListType contains multiple instances of EVPriceRuleStack, with a cardinality of 1 to 1024. This relationship is crucial for defining price rules in charging sessions, ensuring that the EVCC and SECC can manage dynamic pricing schedules effectively.

Entities:
- EVPriceRuleStackListType
- EVPriceRuleStack

Relations:
- EVPriceRuleStackListType contains 1..1024 instances of EVPriceRuleStack

Protocol elements:
- EVPriceRuleStackListType
- EVPriceRuleStack
- cardinality

Security observations:
- The fixed cardinality limits the number of price rule stacks, potentially reducing complexity and attack vectors related to data overflow.

Attack surface hints:
- Potential risks if the number of EVPriceRuleStacks exceeds the defined limit, leading to protocol violations or buffer overflow attacks.

Protocol relevance:
- This schema is essential for understanding how price rules are structured and managed during EV charging sessions.
- It ensures that both EVCC and SECC can correctly interpret and apply dynamic pricing schedules.

Visible text:
- EVPriceRuleStackListType
- EVPriceRuleStack
- 1..1024
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 143 — Schema diagram - EVPriceRuleStackListType</div>


The elements of this message are used according to Table 140.

<div style="text-align: center;">Table 140 — Semantics and type definition for EVPriceRuleStackListType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVPriceRuleStack</td><td style='text-align: center; word-wrap: break-word;'>complexType:EVPriceRuleStackTyperefer to 8.3.5.3.47</td><td style='text-align: center; word-wrap: break-word;'>Contains the EVPriceRules.</td></tr></table>

[V2G20-2144] An EVPriceRuleStack shall become active when the previous EVPriceRuleStack has expired, or when it is the first EVPriceRuleStack in the EVAbsolutePriceSchedule.

[V2G20-2145] An EVPriceRuleStack expires when the current time is greater than the starting time of the EVPriceRuleStack plus the Duration.

[V2G20-2146] The first EVPriceRule in the EVPriceRuleStack shall start at the same time as the parent EVAbsolutePriceScheduleType's TimeAnchor.

###### 8.3.5.3.47 EVPriceRuleStackType

[V2G20-2147] The SECC and the EVCC shall implement this type as defined in Figure 144 and Table 141.

Copied with the permission of ANSI on behalf of ISO in connection with USDOT National Electric Vehicle Infrastructure (NEVI) Formula Program. Copying not permitted. ©ISO. All rights reserved.