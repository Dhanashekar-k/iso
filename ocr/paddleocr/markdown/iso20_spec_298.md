If OverstayPowerThreshold is set, and the power level has risen above the value, then the overstay will trigger if the power drops below this threshold.

NOTE 2 This is to prevent the overstay being triggered prior to actual power transfer.

###### 8.3.5.3.56 Overstay Rule Type

This type represents individual rules that add up to an overall overstay charge. Each of these OverstayRule elements apply relative to when the parent OverstayRules was triggered.

[V2G20-1914]

The SECC and the EVCC shall implement this type as defined in Figure 159 and Table 150.



[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.56 Overstay Rule Type
Caption: Figure 159 — Schema diagram - OverstayRuleType | Table 150 — Semantics and type definition for OverstayRuleType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_369_490_887_680.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of OverstayRuleType showing its relationship with OverstayRuleDescription and its child elements.

Detailed description:
The diagram illustrates the schema structure of OverstayRuleType within the ISO 15118-20 standard. It shows that OverstayRuleType contains multiple instances of OverstayRuleDescription. Each OverstayRuleDescription includes StartTime, OverstayFee, and OverstayFeePeriod elements. This structure defines how overstay charges are calculated based on predefined rules.

Entities:
- OverstayRuleType
- OverstayRuleDescription
- StartTime
- OverstayFee
- OverstayFeePeriod

Relations:
- OverstayRuleType contains multiple OverstayRuleDescriptions
- OverstayRuleDescription includes StartTime, OverstayFee, and OverstayFeePeriod

Protocol elements:
- OverstayRuleType
- OverstayRuleDescription
- StartTime
- OverstayFee
- OverstayFeePeriod

Security observations:
- No direct security elements are depicted, but the integrity of OverstayRuleType data is crucial for accurate billing and should be protected against tampering.

Attack surface hints:
- Potential manipulation of OverstayRuleDescription could lead to incorrect billing. Ensuring secure transmission and storage of these rules is important.

Protocol relevance:
- Understanding OverstayRuleType is essential for implementing correct overstay fee calculations in EV charging sessions.
- The schema ensures consistent interpretation of overstay rules between EVCC and SECC.

Visible text:
- OverstayRuleType
- OverstayRuleDescription
- StartTime
- OverstayFee
- OverstayFeePeriod
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 159 — Schema diagram - OverstayRuleType</div>


The elements of this message are used according to Table 150.

<div style="text-align: center;">Table 150 — Semantics and type definition for OverstayRuleType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>OverstayRuleDescription</td><td style='text-align: center; word-wrap: break-word;'>simpleType:descriptionTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional:Human readable string to identify the overstay rule.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>StartTime</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:unsignedInt</td><td style='text-align: center; word-wrap: break-word;'>Time in seconds after trigger of the parent OverstayRules for this particular fee to apply</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>OverstayFee</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTypeRefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Fee that applies with this overstay</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>OverstayFeePeriod</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:unsignedInt</td><td style='text-align: center; word-wrap: break-word;'>Time till overstay will be reapplied</td></tr></table>

[V2G20-2161] Each OverstayID shall be unique.

###### 8.3.5.3.57 AdditionalServiceListType

This type represents the list of additional services.

[V2G20-1915]

The SECC and the EVCC shall implement this type as defined in Figure 160 and Table 151.



[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.57 AdditionalServiceListType
Caption: Figure 160 — Schema diagram - AdditionalServiceListType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_369_1454_886_1522.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of AdditionalServiceListType showing its relationship with AdditionalService.

Detailed description:
The schema diagram illustrates the structure of AdditionalServiceListType, which contains a list of AdditionalService elements. The notation '1..5' indicates that there can be between one and five AdditionalService instances within the AdditionalServiceListType. This is relevant for defining how additional services are represented and communicated between the EVCC and SECC in ISO 15118-20.

Entities:
- AdditionalServiceListType
- AdditionalService

Relations:
- AdditionalServiceListType contains 1 to 5 instances of AdditionalService

Protocol elements:
- AdditionalServiceListType
- AdditionalService
- list cardinality (1..5)

Security observations:
- No direct security elements are depicted, but the integrity of AdditionalServiceListType is crucial for accurate service representation in EV charging communications.

Attack surface hints:
- Potential tampering with the number or content of AdditionalService instances could misrepresent available services, affecting charging session negotiation.

Protocol relevance:
- This figure is essential for understanding how additional services are structured and communicated in ISO 15118-20, impacting the interoperability and functionality of EV charging sessions.

Visible text:
- AdditionalServiceListType
- AdditionalService
- 1..5
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 160 — Schema diagram - AdditionalServiceListType</div>
