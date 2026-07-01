<div style="text-align: center;">Figure 139 — Schema diagram - EVPowerScheduleType</div>


The elements of this message are used according to Table 136.

<div style="text-align: center;">Table 136 — Semantics and type definition for EVPowerScheduleType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>TimeAnchor</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:unsignedLong</td><td style='text-align: center; word-wrap: break-word;'>The time that defines the starting point for the EVEnergyOffer.The value is encoded at microseconds resolution in SECC time, a concept that is defined in 8.3.3.3.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVPowerScheduleEntries</td><td style='text-align: center; word-wrap: break-word;'>complexType:EVPowerScheduleEntryListTyperefer to 8.3.5.3.43</td><td style='text-align: center; word-wrap: break-word;'>List of EVPowerScheduleEntry elements.The number of EVPowerScheduleEntry elements is limited by the parameter MaximumSupportingPoints (according to [V2G20-1056]).</td></tr></table>

[V2G20-2138] The TimeAnchor of an EVPowerScheduleType element shall define the point in time when the first EVPowerScheduleEntry element starts to be active.

###### 8.3.5.3.43 EVPowerScheduleEntryListType

[V2G20-1883] The SECC and the EVCC shall implement this type as defined in Figure 140 and Table 137.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.43 EVPowerScheduleEntryListType
Caption: Figure 140 — Schema diagram - EVPowerScheduleEntryListType | Table 137 — Semantics and type definition for EVPowerScheduleEntryListType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_257_796_861_865.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of EVPowerScheduleEntryListType and its relationship with EVPowerScheduleEntry.

Detailed description:
This schema diagram illustrates the structure of the EVPowerScheduleEntryListType, which contains a collection of EVPowerScheduleEntry instances. The relationship indicates that an EVPowerScheduleEntryListType can contain between 1 and 1024 instances of EVPowerScheduleEntry. This is relevant for defining power schedules in the context of ISO 15118-20 communication between the EVCC and SECC.

Entities:
- EVPowerScheduleEntryListType
- EVPowerScheduleEntry

Relations:
- EVPowerScheduleEntryListType contains 1..1024 instances of EVPowerScheduleEntry

Protocol elements:
- EVPowerScheduleEntryListType
- EVPowerScheduleEntry
- multiplicity (1..1024)

Security observations:
- No direct security elements are depicted, but the integrity and authenticity of the power schedule entries are critical for secure charging operations.

Attack surface hints:
- Potential tampering with the number or content of EVPowerScheduleEntries could impact charging behavior.

Protocol relevance:
- This figure is essential for understanding how power schedules are structured and communicated within ISO 15118-20.
- It defines the upper limit of power schedule entries, impacting system design and implementation.

Visible text:
- EVPowerScheduleEntryListType
- EVPowerScheduleEntry
- 1..1024
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 140 — Schema diagram - EVPowerScheduleEntryListType</div>


The elements of this message are used according to Table 137.

<div style="text-align: center;">Table 137 — Semantics and type definition for EVPowerScheduleEntryListType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVPowerScheduleEntry</td><td style='text-align: center; word-wrap: break-word;'>complexType:EVPowerScheduleEntryTyperefer to 8.3.5.3.44</td><td style='text-align: center; word-wrap: break-word;'>List of EVPowerScheduleEntry elements.The number of EVPowerScheduleEntry elements is limited by the parameterMaximumSupportingPoints (according to [V2G20-1056]).</td></tr></table>

###### 8.3.5.3.44 EVPowerScheduleEntryType

[V2G20-1884] The SECC and the EVCC shall implement this type as defined in Figure 141 and Table 138.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.44 EVPowerScheduleEntryType
Caption: Table 137 — Semantics and type definition for EVPowerScheduleEntryListType | Figure 141 — Schema diagram - EVPowerScheduleEntryType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_328_1336_802_1425.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of EVPowerScheduleEntryType showing its composition in ISO 15118-20.

Detailed description:
The schema diagram illustrates the structure of the EVPowerScheduleEntryType, which is a critical component in defining power schedules between the EVCC and SECC. It shows that EVPowerScheduleEntryType contains two main elements: Duration and Power. This structure is essential for specifying the power delivery parameters during charging sessions, ensuring both the EV and charging station agree on the schedule.

Entities:
- EVPowerScheduleEntryType
- Duration
- Power

Relations:
- EVPowerScheduleEntryType contains Duration
- EVPowerScheduleEntryType contains Power

Protocol elements:
- EVPowerScheduleEntryType
- Duration
- Power

Security observations:
- The schema does not directly indicate security mechanisms but implies the importance of secure data exchange for power scheduling parameters.

Attack surface hints:
- Potential tampering with Duration or Power values could disrupt charging schedules, indicating the need for integrity protection.

Protocol relevance:
- Understanding EVPowerScheduleEntryType is crucial for implementing correct power scheduling logic in EV charging protocols.
- This schema ensures interoperability between different EVCC and SECC implementations by standardizing power schedule entries.

Visible text:
- EVPowerScheduleEntryType
- Duration
- Power
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 141 — Schema diagram - EVPowerScheduleEntryType</div>


The elements of this message are used according to Table 138.

## Table 138 — Semantics and type definition for EVPowerScheduleEntryType

Copied with the permission of ANSI on behalf of ISO in connection with USDOT National Electric Vehicle Infrastructure (NEVI) Formula Program. Copying not permitted. ©ISO. All rights reserved.