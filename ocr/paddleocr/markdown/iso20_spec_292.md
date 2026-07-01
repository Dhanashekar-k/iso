[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 152 — Applying the PriceAlgorithm for 3-StackedEnergy | [V2G20-1896] | The PriceAlgorithm identifier "urn:iso:std:iso:15118:-20:PriceAlgorithm:3StackedEnergy" shall identify an algorithm that follows the principles illustrated in Figure 152. Energy shall be priced based on the EnergyFee defined in the PriceRules to the individual power bands and the amount of energy that was transferred within each corresponding power band.
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_374_162_882_546.jpg
Diagram type: generic_technical_figure
Normative status: illustrative

Short summary:
Illustration of the 3-StackedEnergy PriceAlgorithm application for pricing energy based on power bands over time.

Detailed description:
The figure demonstrates the application of the 3-StackedEnergy PriceAlgorithm as specified in ISO 15118-20. It shows how energy is priced based on the EnergyFee defined in PriceRules, applied to individual power bands and the amount of energy transferred within each band. The graph plots Power (in kW) against time, illustrating an EVPowerProfile that transitions through various power levels. Different segments (#1 to #10) represent distinct power bands where energy fees are calculated differently. The shaded areas indicate the power consumption profile over time, with varying rates applied as power levels change.

Entities:
- EVPowerProfile
- PriceAlgorithm
- PriceRules
- EnergyFee
- power bands

Relations:
- EVPowerProfile evolves over time
- PriceAlgorithm applies to power bands
- PriceRules define EnergyFee for each band

Protocol elements:
- PriceAlgorithm
- PriceRules
- EnergyFee
- power bands
- time intervals

Security observations:
- No direct security elements are depicted, but accurate implementation of PriceAlgorithm is crucial for billing integrity.

Attack surface hints:
- Potential manipulation of EVPowerProfile or PriceRules could lead to incorrect billing.
- Trust boundary between EVCC and SECC regarding power level reporting.

Protocol relevance:
- This figure is essential for understanding how the 3-StackedEnergy PriceAlgorithm works within ISO 15118-20 for accurate energy pricing.
- It clarifies the relationship between power bands, time, and pricing rules, which is critical for interoperability and compliance.

Visible text:
- Power
- 30 kW
- 20 kW
- 10 kW
- EVPowerProfile
- #1
- #2
- #3
- #4
- #5
- #6
- #7
- #8
- #9
- #10
- 00:00
- 01:00
- 02:00
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 152 — Applying the PriceAlgorithm for 3-StackedEnergy</div>


<div style="text-align: center;">[V2G20-1896]</div>


<div style="text-align: center;">The PriceAlgorithm identifier "urn:iso:std:iso:15118:-20:PriceAlgorithm:3StackedEnergy" shall identify an algorithm that follows the principles illustrated in Figure 152. Energy shall be priced based on the EnergyFee defined in the PriceRules to the individual power bands and the amount of energy that was transferred within each corresponding power band.</div>


NOTE 1 During the actual charging loop the present power level which is relevant for the PriceAlgorithm can be observed by the EVCC in different ways. For AC charging it is provided by the SECC via the EVSEPresentActivePower element. For DC charging it needs be computed based on the EVSEPresentVoltage and EVSEPresentCurrent elements.

NOTE 2 The use of unique URN based identifiers for the PriceAlgorithm allows an interoperable and well defined support of future proprietary use cases like fleet applications or special algorithms which can possibly be mandated by individual national regulation.

###### 8.3.5.3.50 TaxRuleListType

This type represents the list of tax rules to be applied to a charging session.

[V2G20-1894] The SECC and the EVCC shall implement this type as defined in Figure 153 and Table 144.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.50 TaxRuleListType
Caption: Figure 153 — Schema diagram - TaxRuleListType | Table 144 — Semantics and type definition for TaxRuleListType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_445_1140_811_1208.jpg
Diagram type: generic_technical_figure
Normative status: illustrative

Short summary:
Illustration of the relationship between TaxRuleListType and multiple TaxRule instances in ISO 15118-20.

Detailed description:
The figure depicts the structure of the TaxRuleListType, which contains a collection of up to ten TaxRule instances. This relationship is crucial for defining how tax rules are organized and applied within a charging session's context. The diagram visually represents the multiplicity constraint (1..10) indicating that a TaxRuleListType can contain between one and ten TaxRule elements.

Entities:
- TaxRuleListType
- TaxRule

Relations:
- TaxRuleListType contains 1 to 10 TaxRule instances

Protocol elements:
- TaxRuleListType
- TaxRule
- Multiplicity constraint (1..10)

Security observations:
- No direct security elements are depicted, but the integrity of the TaxRuleListType structure is essential for accurate billing and compliance.

Attack surface hints:
- Potential tampering with the number or content of TaxRule instances could lead to incorrect billing.

Protocol relevance:
- Understanding the TaxRuleListType structure is vital for implementing correct tax rule application during charging sessions.
- The figure supports the implementation requirements specified in ISO 15118-20 for both SECC and EVCC.

Visible text:
- TaxRuleListType
- TaxRule
- 1..10
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 153 — Schema diagram - TaxRuleListType</div>


The elements of this message are used according to Table 144.

<div style="text-align: center;">Table 144 — Semantics and type definition for TaxRuleListType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>TaxRule</td><td style='text-align: center; word-wrap: break-word;'>complexType:TaxRuleTyperefer to 8.3.5.3.51</td><td style='text-align: center; word-wrap: break-word;'>Individual entry of a list of tax rules</td></tr></table>

###### 8.3.5.3.51 TaxRuleType