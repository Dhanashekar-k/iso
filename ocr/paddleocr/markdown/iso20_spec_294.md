
<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>AppliesToMinimumMaximumCost</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:boolean</td><td style='text-align: center; word-wrap: break-word;'>Indicates whether this tax applies to MinimumCost and/or MaximumCost.</td></tr></table>

[V2G20-1899] Each TaxRuleID shall be unique in AbsolutePrice.

###### 8.3.5.3.52 PriceRuleStackListType

This type contains all of the pricing rules that will apply to a charging session.

[V2G20-2155] The SECC and the EVCC shall implement this type as defined in Figure 155 and Table 146.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.52 PriceRuleStackListType
Caption: Figure 155 — Schema diagram - PriceRuleStackListType | Table 146 — Semantics and type definition for PriceRuleStackListType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_391_497_863_567.jpg
Diagram type: generic_technical_figure
Normative status: illustrative

Short summary:
Illustration of the relationship between PriceRuleStackListType and PriceRuleStack in ISO 15118-20.

Detailed description:
This figure visually represents the structure of the PriceRuleStackListType, which is a container for multiple instances of PriceRuleStack. It shows that a single PriceRuleStackListType can hold up to 1024 PriceRuleStacks, indicating how pricing rules are organized within a charging session's context. This is crucial for defining the pricing logic that both the SECC and EVCC must support as per ISO 15118-20 specifications.

Entities:
- PriceRuleStackListType
- PriceRuleStack

Relations:
- PriceRuleStackListType contains 1..1024 PriceRuleStacks

Protocol elements:
- PriceRuleStackListType
- PriceRuleStack
- multiplicity (1..1024)

Security observations:
- No direct security elements are depicted, but the integrity of PriceRuleStacks is critical for accurate billing and could be a target for tampering.

Attack surface hints:
- Potential manipulation of PriceRuleStacks could lead to incorrect billing, impacting the financial trust model between EV and charging infrastructure.

Protocol relevance:
- This figure is essential for understanding how pricing rules are structured and managed during a charging session, ensuring both SECC and EVCC can correctly interpret and apply them.

Visible text:
- PriceRuleStackListType
- PriceRuleStack
- 1..1024
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 155 — Schema diagram - PriceRuleStackListType</div>


The elements of this message are used according to Table 146.

<div style="text-align: center;">Table 146 — Semantics and type definition for PriceRuleStackListType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>PriceRuleStack</td><td style='text-align: center; word-wrap: break-word;'>complexType:PriceRuleStackTypeRefer to 8.3.5.3.53</td><td style='text-align: center; word-wrap: break-word;'>Contains the PriceRules.The number of PriceRuleStack elements is limited by the parameterMaximumSupportingPoints (according to [V2G20-1056]).</td></tr></table>

###### 8.3.5.3.53 PriceRuleStackType

This type represents the collection of pricing rules that will apply to a charging session. This element defines how long the various price rules will be active.

[V2G20-1900]

The SECC and the EVCC shall implement this type as defined in Figure 156 and Table 147.



[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.53 PriceRuleStackType
Caption: Figure 156 — Schema diagram - PriceRuleStackType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_415_1123_839_1240.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of PriceRuleStackType showing its relationship with Duration and PriceRule elements.

Detailed description:
The schema diagram illustrates the structure of PriceRuleStackType, which is crucial for defining pricing rules applicable during a charging session. It shows a composition relationship where PriceRuleStackType contains multiple instances (up to 8) of PriceRule, each associated with a Duration. This structure enables the definition of time-based pricing rules for EV charging sessions, ensuring flexibility in rate application over different periods.

Entities:
- PriceRuleStackType
- Duration
- PriceRule

Relations:
- PriceRuleStackType contains up to 8 instances of PriceRule
- Each PriceRule is associated with a Duration

Protocol elements:
- PriceRuleStackType
- PriceRule
- Duration
- composition relationship

Security observations:
- No direct security elements are depicted, but the integrity of PriceRuleStackType is critical for accurate billing and may require protection against tampering.

Attack surface hints:
- Potential manipulation of PriceRule or Duration values could lead to incorrect billing, indicating a need for secure data handling and validation mechanisms.

Protocol relevance:
- Understanding PriceRuleStackType is essential for implementing correct pricing logic in EV charging sessions as per ISO 15118-20.
- The relationship between PriceRule and Duration ensures that charging costs are accurately calculated based on time intervals.

Visible text:
- PriceRuleStackType
- Duration
- PriceRule
- 1..8
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 156 — Schema diagram - PriceRuleStackType</div>


The elements of this message are used according to Table 147.