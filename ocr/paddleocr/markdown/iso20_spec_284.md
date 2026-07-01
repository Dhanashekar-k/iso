
<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td rowspan="2">Duration</td><td style='text-align: center; word-wrap: break-word;'>simpleType:</td><td rowspan="2">Duration of the EVPowerScheduleEntries. The amount of seconds that define the duration of the given EVPowerScheduleEntries.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>xs:unsignedInt</td></tr><tr><td rowspan="3">Power</td><td style='text-align: center; word-wrap: break-word;'>complexType:</td><td rowspan="3">Defines maximum amount of power for the duration of this EVPowerScheduleEntry to be discharged from the EV battery through EVSE power outlet. Negative values are used for discharging.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>RationalNumberType</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>refer to 8.3.5.3.8</td></tr></table>

NOTE The precise physical meaning of Power is related to the chosen charging technology. Refer to 8.3.5.3.8.

[V2G20-2139] The duration element shall define the active period of time (s) for the respective parent element of EVPowerScheduleEntryType.

[V2G20-2140] If AC was selected as energy transfer mode, the Power element shall define the maximum amount of apparent power to be drawn from the EV when the element of type EVPowerScheduleEntryType is active. The power can freely be drawn from any phase, but the real AC polyphase discharging behavior should always respect the maximum allowed asymmetry at the grid connection point as defined by the local grid code.

[V2G20-2141] The power elements in the EVPowerScheduleType shall always be smaller or equal to zero as they communicate the discharging capabilities of the EV.

###### 8.3.5.3.45 EVAbsolutePriceScheduleType

[V2G20-1885] The SECC and the EVCC shall implement this type as defined in Figure 142 and Table 139.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.45 EVAbsolutePriceScheduleType
Caption: Figure 142 — Schema diagram - EVAbsolutePriceScheduleType | Table 139 — Semantics and type definition for EVAbsolutePriceScheduleType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_342_865_915_1054.jpg
Diagram type: architecture_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of EVAbsolutePriceScheduleType in ISO 15118-20.

Detailed description:
This schema diagram represents the hierarchical structure of the EVAbsolutePriceScheduleType data type within the ISO 15118-20 standard. It shows EVAbsolutePriceScheduleType as the root entity, which contains multiple instances of a composite structure. This composite structure includes four main elements: TimeAnchor, Currency, PriceAlgorithm, and EVPPriceRuleStacks. The diagram visually emphasizes the relationship between EVAbsolutePriceScheduleType and its constituent parts, highlighting how these elements collectively define pricing schedules for EV charging sessions.

Entities:
- EVAbsolutePriceScheduleType
- TimeAnchor
- Currency
- PriceAlgorithm
- EVPriceRuleStacks

Relations:
- EVAbsolutePriceScheduleType contains multiple instances of a composite structure.
- The composite structure includes TimeAnchor, Currency, PriceAlgorithm, and EVPriceRuleStacks.

Protocol elements:
- EVAbsolutePriceScheduleType
- composite structure
- TimeAnchor
- Currency
- PriceAlgorithm
- EVPriceRuleStacks

Security observations:
- No direct security elements are depicted, but the integrity of EVAbsolutePriceScheduleType is crucial for accurate price scheduling in EV charging protocols.

Attack surface hints:
- Potential tampering with EVAbsolutePriceScheduleType could affect pricing accuracy, impacting both EVCC and SECC operations.

Protocol relevance:
- Understanding the structure of EVAbsolutePriceScheduleType is essential for implementing correct pricing mechanisms in EV charging sessions as per ISO 15118-20.
- This diagram aids in ensuring consistent interpretation of pricing schedules between EVCC and SECC.

Visible text:
- EVAbsolutePriceScheduleType
- TimeAnchor
- Currency
- PriceAlgorithm
- EVPriceRuleStacks
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 142 — Schema diagram - EVAbsolutePriceScheduleType</div>


The elements of this message are used according to Table 139.

<div style="text-align: center;">Table 139 — Semantics and type definition for EVAbsolutePriceScheduleType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>TimeAnchor</td><td style='text-align: center; word-wrap: break-word;'>complexType:xs:unsignedLong</td><td style='text-align: center; word-wrap: break-word;'>The time that defines the starting point for the EVEnergyOffer.The value is encoded at microseconds resolution in SECC time, a concept that is defined in 8.3.3.3</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Currency</td><td style='text-align: center; word-wrap: break-word;'>complexType:currencyTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Currency for the pricing according to ISO 4217</td></tr></table>