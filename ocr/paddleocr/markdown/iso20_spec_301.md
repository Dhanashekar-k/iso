[V2G20-1920] The SECC and the EVCC shall implement this type as defined in Figure 163 and Table 154.

[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 163 — Schema diagram — Detailed TaxType | Table 154 — Semantics and type definition for Detailed TaxType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_362_244_756_334.jpg
Diagram type: architecture_diagram
Normative status: normative

Short summary:
Illustration of the DetailedTaxType schema structure relevant to ISO 15118-20 cost and tax information exchange.

Detailed description:
The image depicts the schema structure of DetailedTaxType, which is part of the cost and tax information exchange within ISO 15118-20. It shows that DetailedTaxType contains multiple instances of a composite element, each consisting of TaxRuleID and Amount. This structure is essential for defining how tax rules and associated amounts are communicated between the EVCC and SECC during charging sessions.

Entities:
- DetailedTaxType
- TaxRuleID
- Amount

Relations:
- DetailedTaxType contains multiple instances of a composite element comprising TaxRuleID and Amount.

Protocol elements:
- DetailedTaxType
- TaxRuleID
- Amount
- composite element

Security observations:
- No direct security elements are depicted, but the integrity and authenticity of DetailedTaxType data should be ensured through higher-level protocol mechanisms like TLS and digital signatures.

Attack surface hints:
- Potential tampering with tax rule IDs or amounts could lead to incorrect billing. Ensuring secure transmission and validation of these values is critical.

Protocol relevance:
- Understanding the DetailedTaxType structure is crucial for implementing accurate cost calculations and tax reporting in EV charging sessions.
- This schema ensures consistent representation of tax-related data across different EV charging systems.

Visible text:
- DetailedTaxType
- TaxRuleID
- Amount
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 163 — Schema diagram — Detailed TaxType</div>


The elements of this message are used according to Table 154.

<div style="text-align: center;">Table 154 — Semantics and type definition for Detailed TaxType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>TaxRuleID</td><td style='text-align: center; word-wrap: break-word;'>simpleType:numericIDTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>ID of the tax rule</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Amount</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTypeRefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Amount of the tax cost</td></tr></table>

###### 8.3.5.3.61 Detailed Cost Type

This type is used to indicate how much a transaction cost.

The SECC and the EVCC shall implement this type as defined in Table 155 and Figure 164.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.61 Detailed Cost Type
Caption: Figure 164 — Schema diagram — Detailed Cost Type | Table 155 — Semantics and type definition for Detailed Cost Type
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_345_949_777_1041.jpg
Diagram type: generic_technical_figure
Normative status: illustrative

Short summary:
Illustration of the DetailedCostType schema showing its composition in ISO 15118-20.

Detailed description:
The figure represents the schema structure of the DetailedCostType, which is utilized within ISO 15118-20 to define transaction costs. It shows that DetailedCostType contains multiple instances (indicated by the asterisks) of a composite element, which further includes two attributes: Amount and CostPerUnit. This schema is essential for defining the cost details communicated between the EVCC and SECC during charging sessions.

Entities:
- DetailedCostType
- Amount
- CostPerUnit

Relations:
- DetailedCostType contains multiple instances of a composite element that includes Amount and CostPerUnit.

Protocol elements:
- DetailedCostType
- Amount
- CostPerUnit

Security observations:
- No direct security elements are depicted, but the integrity of the DetailedCostType data is crucial for accurate billing and financial transactions in EV charging protocols.

Attack surface hints:
- Potential tampering with the DetailedCostType values could lead to incorrect billing, indicating a need for secure data transmission and validation mechanisms.

Protocol relevance:
- Understanding the DetailedCostType schema is critical for implementing correct cost calculations in EV charging sessions as per ISO 15118-20.
- The figure supports the implementation guidelines for both SECC and EVCC regarding cost-related message structures.

Visible text:
- DetailedCostType
- Amount
- CostPerUnit
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 164 — Schema diagram — Detailed Cost Type</div>


The elements of this message are used according to Table 155.

<div style="text-align: center;">Table 155 — Semantics and type definition for Detailed Cost Type</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Amount</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTypeRefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>How much the single transaction costs.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>CostPerUnit</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTypeRefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>What the cost was on a per-unit basis.</td></tr></table>

###### 8.3.5.3.62 PriceLevelScheduleType

[V2G20-1922]

The SECC and the EVCC shall implement this type as defined in Figure 165 and Table 156.

