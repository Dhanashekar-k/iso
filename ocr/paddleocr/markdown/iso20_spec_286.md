[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 144 — Schema diagram - EVPriceRuleStackType | Table 141 — Semantics and type definition for EVPriceRuleStackType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_396_168_858_283.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of EVPriceRuleStackType showing its relationship with Duration and EVPriceRule.

Detailed description:
The schema diagram illustrates the structure of EVPriceRuleStackType within the ISO 15118-20 standard. It shows that EVPriceRuleStackType contains a Duration element and up to eight instances of EVPriceRule. This structure is crucial for defining pricing rules applicable during a charging session, impacting how energy costs are communicated between the EVCC and SECC.

Entities:
- EVPriceRuleStackType
- Duration
- EVPriceRule

Relations:
- EVPriceRuleStackType contains Duration
- EVPriceRuleStackType contains 1..8 instances of EVPriceRule

Protocol elements:
- EVPriceRuleStackType
- EVPriceRule
- Duration

Security observations:
- No direct security elements are depicted, but the integrity of EVPriceRuleStackType is critical for accurate billing and could be a target for tampering.

Attack surface hints:
- Potential manipulation of Duration or EVPriceRule values could lead to incorrect billing.
- External validation mechanisms may be necessary to ensure the authenticity of pricing rules.

Protocol relevance:
- Understanding EVPriceRuleStackType is essential for implementing correct pricing logic in EV charging sessions.
- The relationship between EVPriceRuleStackType and its components affects the overall cost calculation process.

Visible text:
- EVPriceRuleStackType
- Duration
- EVPriceRule
- 1..8
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 144 — Schema diagram - EVPriceRuleStackType</div>


The elements of this message are used according to Table 141.

<div style="text-align: center;">Table 141 — Semantics and type definition for EVPriceRuleStackType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Duration</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:unsignedInt</td><td style='text-align: center; word-wrap: break-word;'>Duration of the stack of price rules. The amount of seconds that define the duration of the given EVPriceRuleStack.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVPriceRule</td><td style='text-align: center; word-wrap: break-word;'>complexType:EVPriceRuleTyperefer to 8.3.5.3.48</td><td style='text-align: center; word-wrap: break-word;'>A set of pricing rules for energy costs.</td></tr></table>

[V2G20-2148] Overlapping (stacked) EVPriceRules shall all start at the same time.

NOTE EVPriceRulesStack allows for EVPriceRules with different PowerRangeStart values.

###### 8.3.5.3.48 EVPriceRuleType

[V2G20-2149] The SECC and the EVCC shall implement this type as defined in Figure 145 and Table 142.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.48 EVPriceRuleType
Caption: Figure 145 — Schema diagram - EVPriceRuleType | Table 142 — Semantics and type definition for EVPriceRuleType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_397_878_861_971.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of EVPriceRuleType showing its relationship with EnergyFee and PowerRangeStart.

Detailed description:
The diagram illustrates the schema structure of EVPriceRuleType within the ISO 15118-20 standard. It shows that EVPriceRuleType contains two key components: EnergyFee and PowerRangeStart. This structure is crucial for defining pricing rules in EV charging sessions, where EnergyFee likely represents the cost per unit of energy, and PowerRangeStart indicates the starting point of a power range for which the price rule applies.

Entities:
- EVPriceRuleType
- EnergyFee
- PowerRangeStart

Relations:
- EVPriceRuleType contains EnergyFee
- EVPriceRuleType contains PowerRangeStart

Protocol elements:
- EVPriceRuleType
- EnergyFee
- PowerRangeStart

Security observations:
- No direct security elements are depicted, but the integrity of EVPriceRuleType is critical for accurate billing and cybersecurity in EV charging sessions.

Attack surface hints:
- Potential tampering with EVPriceRuleType could lead to incorrect billing or manipulation of charging costs.

Protocol relevance:
- Understanding the structure of EVPriceRuleType is essential for implementing correct pricing logic in EV charging protocols.
- The relationship between EVPriceRuleType and its components ensures proper activation of pricing rules based on power levels.

Visible text:
- EVPriceRuleType
- EnergyFee
- PowerRangeStart
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 145 — Schema diagram - EVPriceRuleType</div>


The elements of this message are used according to Table 142.

<div style="text-align: center;">Table 142 — Semantics and type definition for EVPriceRuleType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td rowspan="3">EnergyFee</td><td style='text-align: center; word-wrap: break-word;'>complexType:</td><td style='text-align: center; word-wrap: break-word;'>Cost per kWh</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>RationalNumberType</td><td rowspan="2">NOTE If the energy is free, then this value is zero.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>refer to 8.3.5.3.8</td></tr><tr><td rowspan="2">PowerRangeStart</td><td style='text-align: center; word-wrap: break-word;'>complexType:</td><td rowspan="2">The EnergyFee applies between this value and the value of the PowerRangeStart of the subsequent EVPriceRule. If the power is below this value, the EnergyFee of the previous EVPriceRule applies.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>RationalNumberType refer to 8.3.5.3.8</td></tr></table>

[V2G20-2150] An EVPriceRule shall become active when the current power is at or below the PowerRangeStart value.

[V2G20-2152] At least one active EVPriceRule shall have a PowerRangeStart with a value of zero.

[V2G20-2153] PowerRangeStart shall be less than or equal to zero.