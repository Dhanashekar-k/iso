This type represents the tax rule to be applied to a charging session.

[V2G20-1898]

The SECC and the EVCC shall implement this type as defined in Figure 154 and Table 145.



[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 154 — Schema diagram - TaxRuleType | Table 145 — Semantics and type definition for TaxRuleType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_293_298_823_679.jpg
Diagram type: certificate_structure
Normative status: normative

Short summary:
Schema diagram illustrating the structure of the TaxRuleType used in ISO 15118-20 for defining tax rules applicable to EV charging sessions.

Detailed description:
The diagram depicts the hierarchical structure of the TaxRuleType, which is essential for defining tax rules within EV charging sessions. It shows the main entity 'TaxRuleType' with its attributes including TaxRuleID, TaxRuleName, TaxRate, TaxIncludedInPrice, AppliesToEnergyFee, AppliesToParkingFee, AppliesToOverstayFee, and AppliesMinimumMaximumCost. This structure is crucial for both the SECC and EVCC to implement as per ISO 15118-20 specifications.

Entities:
- TaxRuleType
- TaxRuleID
- TaxRuleName
- TaxRate
- TaxIncludedInPrice
- AppliesToEnergyFee
- AppliesToParkingFee
- AppliesToOverstayFee
- AppliesMinimumMaximumCost

Relations:
- TaxRuleType contains multiple instances of its attributes

Protocol elements:
- TaxRuleType
- attributes of TaxRuleType

Security observations:
- The structure ensures clear definition of tax rules, reducing ambiguity and potential for misinterpretation in billing processes.

Attack surface hints:
- No direct attack surface is implied by this schema diagram, but incorrect implementation could lead to billing discrepancies.

Protocol relevance:
- This figure is critical for understanding how tax rules are structured and applied in EV charging sessions as per ISO 15118-20.
- Proper implementation of TaxRuleType ensures accurate cost calculations and compliance with regulatory requirements.

Visible text:
- TaxRuleType
- TaxRuleID
- TaxRuleName
- TaxRate
- TaxIncludedInPrice
- AppliesToEnergyFee
- AppliesToParkingFee
- AppliesToOverstayFee
- AppliesMinimumMaximumCost
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 154 — Schema diagram - TaxRuleType</div>


The elements of this message are used according to Table 145.

<div style="text-align: center;">Table 145 — Semantics and type definition for TaxRuleType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>TaxRuleID</td><td style='text-align: center; word-wrap: break-word;'>simpleType:numericIDTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Identifier for the tax rule.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>TaxRuleName</td><td style='text-align: center; word-wrap: break-word;'>simpleType:nameTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional:Human readable string to identify the tax rule.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>TaxRate</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTypeRefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Percentage of the total amount of applying fee (energy, parking, overstay, MinimumCost and/or MaximumCost)</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>TaxIncludedInPrice</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:boolean</td><td style='text-align: center; word-wrap: break-word;'>Optional:Indicates whether the tax is included in any price or not.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>AppliesToEnergyFee</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:boolean</td><td style='text-align: center; word-wrap: break-word;'>Indicates whether this tax applies to Energy Fees.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>AppliesToParkingFee</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:boolean</td><td style='text-align: center; word-wrap: break-word;'>Indicates whether this tax applies to Parking Fees.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>AppliesToOverstayFee</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:boolean</td><td style='text-align: center; word-wrap: break-word;'>Indicates whether this tax applies to Overstay Fees.</td></tr></table>