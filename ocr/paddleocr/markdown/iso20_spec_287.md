[V2G20-2154] PowerRangeStart values shall be unique within the same EVPriceRuleStack.

###### 8.3.5.3.49 AbsolutePriceScheduleType

This type represents the actual cost for a charging session. For examples showing the usage, please refer to Annex J.

NOTE IDs within AbsolutePrice are not used in this document, rather, they are provided for informational purposes (e.g. logging).

[V2G20-1887]

20-1887] The SECC and the EVCC shall implement this type as defined in Figure 146 and Table 143.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.49 AbsolutePriceScheduleType
Caption: Figure 146 — Schema diagram - AbsolutePriceScheduleType | Table 143 — Semantics and type definition for AbsolutePriceScheduleType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_211_492_884_1249.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of AbsolutePriceScheduleType within the ISO 15118-20 standard.

Detailed description:
This schema diagram details the composition of the AbsolutePriceScheduleType, which extends PriceScheduleType. It includes attributes like 'id' and various elements such as Currency, Language, PriceAlgorithm, MinimumCost, MaximumCost, TaxRules, PriceRuleStacks, OverstayRules, and AdditionalSelectedServices. The diagram visually represents how these components relate hierarchically under the AbsolutePriceScheduleType, providing a clear view of its data structure for use in EV charging communications between the SECC and EVCC.

Entities:
- AbsolutePriceScheduleType
- PriceScheduleType
- Currency
- Language
- PriceAlgorithm
- MinimumCost
- MaximumCost
- TaxRules
- PriceRuleStacks
- OverstayRules
- AdditionalSelectedServices

Relations:
- AbsolutePriceScheduleType extends PriceScheduleType
- AbsolutePriceScheduleType contains Currency, Language, PriceAlgorithm, MinimumCost, MaximumCost, TaxRules, PriceRuleStacks, OverstayRules, and AdditionalSelectedServices

Protocol elements:
- AbsolutePriceScheduleType
- PriceScheduleType
- attributes
- elements
- extension

Security observations:
- The schema does not directly indicate security mechanisms but defines data structures that could be part of secure message exchanges.
- Elements like Currency and PriceAlgorithm may require integrity protection during transmission.

Attack surface hints:
- Potential tampering with price-related fields like Currency, PriceAlgorithm, MinimumCost, and MaximumCost could impact billing accuracy.
- Manipulation of TaxRules or OverstayRules might exploit pricing policies.

Protocol relevance:
- Understanding the AbsolutePriceScheduleType is crucial for implementing accurate pricing models in EV charging sessions.
- The schema ensures consistent data representation for price schedules across different EV charging systems.

Visible text:
- AbsolutePriceScheduleType
- PriceScheduleType (extension)
- TimeAnchor
- PriceScheduleID
- PriceScheduleDescription
- attributes
- id
- Currency
- Language
- PriceAlgorithm
- MinimumCost
- MaximumCost
- TaxRules
- PriceRuleStacks
- OverstayRules
- AdditionalSelectedServices
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 146 — Schema diagram - AbsolutePriceScheduleType</div>


The elements of this message are used according to Table 143.

<div style="text-align: center;">Table 143 — Semantics and type definition for AbsolutePriceScheduleType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Id</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:ID</td><td style='text-align: center; word-wrap: break-word;'>This element is used for referencing the remaining elements of this table in the message header when a signature needs to be applied.</td></tr></table>