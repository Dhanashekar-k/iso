[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 201 — Schema diagram - WPT_TxRxPackageSpecDataType | The elements of this message are used according to Table 192. | Table 192 — Semantics and type definition for WPT_TxRxPackageSpecDataType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_313_167_938_386.jpg
Diagram type: data_structure
Normative status: normative

Short summary:
Schema diagram illustrating the structure of WPT_TxRxPackageSpecDataType with its components and their cardinality.

Detailed description:
The diagram depicts the data structure of WPT_TxRxPackageSpecDataType, which is a key component in defining wireless power transfer (WPT) package specifications within the ISO 15118-20 protocol. It shows a relationship where WPT_TxRxPackageSpecDataType contains multiple instances of PulseSequenceOrder, each with associated parameters like PulseSeparationTime, PulseDuration, and PackageSeparationTime. The cardinality indicates that there can be between 2 and 255 PulseSequenceOrder instances.

Entities:
- WPT_TxRxPackageSpecDataType
- PulseSequenceOrder

Relations:
- WPT_TxRxPackageSpecDataType contains multiple PulseSequenceOrder instances with a cardinality of 2..255.

Protocol elements:
- WPT_TxRxPackageSpecDataType
- PulseSequenceOrder
- PulseSeparationTime
- PulseDuration
- PackageSeparationTime

Security observations:
- The structure does not directly indicate any security mechanisms but defines data integrity through strict typing and cardinality constraints.

Attack surface hints:
- Potential vulnerabilities could arise if the PulseSequenceOrder count exceeds expected limits, leading to buffer overflow or denial-of-service attacks.

Protocol relevance:
- Understanding this data structure is crucial for implementing correct WPT package specifications in EV charging systems.
- It ensures interoperability between EVCC and SECC by standardizing the format of WPT-related data exchanges.

Visible text:
- WPT_TxRxPackageSpecDataType
- PulseSequenceOrder
- PulseSeparationTime
- PulseDuration
- PackageSeparationTime
- 2..255
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 201 — Schema diagram - WPT_TxRxPackageSpecDataType</div>


<div style="text-align: center;">The elements of this message are used according to Table 192.</div>


<div style="text-align: center;">Table 192 — Semantics and type definition for WPT_TxRxPackageSpecDataType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>PulseSequenceOrder</td><td style='text-align: center; word-wrap: break-word;'>complexType:WPT_TxRxPulseOrderTypeSee 8.3.5.6.4.7</td><td style='text-align: center; word-wrap: break-word;'>Ordered list of the antenna identifiers, which describes the order with which the transmitters send out a signal as one pulse package.The list defines a pulse package, which contains the ordered collection of pulses from each EV transmitter.For each transmitter this element shall be given once.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>PulseSeparationTime</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:unsignedShort</td><td style='text-align: center; word-wrap: break-word;'>Time in ms between the individual pulses within the pulse package</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>PulseDuration</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:unsignedShort</td><td style='text-align: center; word-wrap: break-word;'>Time duration in ms of each individual pulse within the pulse package</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>PackageSeparationTime</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:unsignedShort</td><td style='text-align: center; word-wrap: break-word;'>Time in ms between two subsequent pulse packages</td></tr></table>

<div style="text-align: center;">8.3.5.6.4.7 WPT_TxRxPulseOrderType</div>


[V2G20-5113] The EVCC and the SECC shall implement this type as defined in Figure 202 and Table 193.

[IMAGE_DESCRIPTION]
Clause context:
Caption: Table 192 — Semantics and type definition for WPT_TxRxPackageSpecDataType | 8.3.5.6.4.7 WPT_TxRxPulseOrderType | Figure 202 — Schema diagram - WPT_TxRxPulseOrderType | Table 193 — Semantics and type definition for WPT_TxRxPulseOrderType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_379_1147_876_1237.jpg
Diagram type: data_structure
Normative status: normative

Short summary:
Schema diagram illustrating the structure of WPT_TxRxPulseOrderType, including its components IndexNumber and TxBxIdentifier.

Detailed description:
The diagram represents the data structure of WPT_TxRxPulseOrderType as specified in ISO 15118-20. It shows that WPT_TxRxPulseOrderType contains two main components: IndexNumber and TxBxIdentifier. This structure is crucial for defining the order of transmission and reception pulses in wireless power transfer (WPT) communications between the EVCC and SECC. The diagram visually links these components to clarify their relationship within the type definition.

Entities:
- WPT_TxRxPulseOrderType
- IndexNumber
- TxBxIdentifier

Relations:
- WPT_TxRxPulseOrderType includes IndexNumber
- WPT_TxRxPulseOrderType includes TxBxIdentifier

Protocol elements:
- WPT_TxRxPulseOrderType
- IndexNumber
- TxBxIdentifier

Security observations:
- The structure does not directly imply any security mechanisms but is part of a larger protocol where secure data exchange is essential.

Attack surface hints:
- No direct attack surface is indicated, but the integrity of WPT_TxRxPulseOrderType is critical for maintaining correct pulse order in WPT communications.

Protocol relevance:
- Understanding the structure of WPT_TxRxPulseOrderType is necessary for implementing the correct pulse order in WPT communications as per ISO 15118-20.
- This data structure ensures that both EVCC and SECC can accurately interpret pulse sequences during wireless charging sessions.

Visible text:
- WPT_TxRxPulseOrderType
- IndexNumber
- TxBxIdentifier
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 202 — Schema diagram - WPT_TxRxPulseOrderType</div>


The elements of this message are used according to Table 193.

<div style="text-align: center;">Table 193 — Semantics and type definition for WPT_TxRxPulseOrderType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>IndexNumber</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:unsignedShort</td><td style='text-align: center; word-wrap: break-word;'>Position in the ordered list</td></tr></table>