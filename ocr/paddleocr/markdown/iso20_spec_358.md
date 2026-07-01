
<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>TxPackageSpecData</td><td style='text-align: center; word-wrap: break-word;'>complexType:WPT_TxRxPackageSpecDataTyperefer to 8.3.5.6.4.6</td><td style='text-align: center; word-wrap: break-word;'>Optional:Information about the order how signals are emitted from the individual transmitters</td></tr></table>

####### 8.3.5.6.4.3 WPT\_LF\_ReceiverDataType

[V2G20-5109] The EVCC and the SECC shall implement this type as defined in Figure 198 and Table 189.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.6.4.3 WPT\_LF\_ReceiverDataType
Caption: Figure 198 — Schema diagram - WPT_LF_ReceiverDataType | Table 189 — Semantics and type definition for WPT_LF_ReceiverDataType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_352_504_901_617.jpg
Diagram type: data_structure
Normative status: normative

Short summary:
Schema diagram illustrating the composition of WPT_LF_ReceiverDataType in ISO 15118-20.

Detailed description:
This schema diagram represents the data structure of WPT_LF_ReceiverDataType, which is part of the ISO 15118-20 standard for wireless power transfer (WPT) in EV charging. It shows that WPT_LF_ReceiverDataType contains NumberOfReceivers and RxSpecData. RxSpecData is an array with a cardinality of 2..255, indicating it can hold between 2 and 255 instances of receiver specifications. This structure is crucial for defining how receivers are described within the WPT protocol.

Entities:
- WPT_LF_ReceiverDataType
- NumberOfReceivers
- RxSpecData

Relations:
- WPT_LF_ReceiverDataType contains NumberOfReceivers and RxSpecData.
- RxSpecData is an array with a cardinality of 2..255.

Protocol elements:
- WPT_LF_ReceiverDataType
- RxSpecData
- cardinality constraints

Security observations:
- The structure does not directly imply any security mechanisms but is foundational for ensuring correct data representation in secure communications.

Attack surface hints:
- Potential misrepresentation of receiver data could lead to protocol errors if not validated properly.

Protocol relevance:
- Understanding WPT_LF_ReceiverDataType is essential for implementing the correct data exchange format in WPT scenarios.
- The cardinality constraint ensures that the system can handle multiple receivers efficiently.

Visible text:
- WPT_LF_ReceiverDataType
- NumberOfReceivers
- RxSpecData
- 2..255
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 198 — Schema diagram - WPT_LF_ReceiverDataType</div>


The elements of this message are used according to Table 189.

<div style="text-align: center;">Table 189 — Semantics and type definition for WPT_LF_ReceiverDataType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>NumberOfReceivers</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:unsignedByte</td><td style='text-align: center; word-wrap: break-word;'>Number of receivers of the auxiliary antenna system installed</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>RxSpecData</td><td style='text-align: center; word-wrap: break-word;'>complexType:WPT_TxRxSpecDataTyperefer to 8.3.5.6.4.4</td><td style='text-align: center; word-wrap: break-word;'>For each receiver this element is given with information about position and orientation of the receiver.</td></tr></table>

8.3.5.6.4.4 WPT_TxRxSpecDataType

[V2G20-5110] The EVCC and the SECC shall implement this type as defined in Figure 199 and Table 190.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.6.4.3 WPT\_LF\_ReceiverDataType
Caption: Table 189 — Semantics and type definition for WPT_LF_ReceiverDataType | Figure 199 — Schema diagram - WPT_TxRxSpecDataType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_372_1128_886_1267.jpg
Diagram type: data_structure
Normative status: normative

Short summary:
Schema diagram illustrating the composition of WPT_TxRxSpecDataType including TxRxIdentifier, TxRxPosition, and TxRxOrientation.

Detailed description:
This schema diagram represents the data structure of WPT_TxRxSpecDataType as specified in ISO 15118-20. It shows that WPT_TxRxSpecDataType contains three main components: TxRxIdentifier, TxRxPosition, and TxRxOrientation. These elements define the specifications for transmission and reception in wireless power transfer (WPT) scenarios between the EVCC and SECC. The diagram visually emphasizes the hierarchical relationship where WPT_TxRxSpecDataType encapsulates the other three types.

Entities:
- WPT_TxRxSpecDataType
- TxRxIdentifier
- TxRxPosition
- TxRxOrientation

Relations:
- WPT_TxRxSpecDataType contains TxRxIdentifier
- WPT_TxRxSpecDataType contains TxRxPosition
- WPT_TxRxSpecDataType contains TxRxOrientation

Protocol elements:
- WPT_TxRxSpecDataType
- TxRxIdentifier
- TxRxPosition
- TxRxOrientation

Security observations:
- No direct security elements are depicted in this data structure diagram.
- The integrity and confidentiality of WPT_TxRxSpecDataType depend on the overall ISO 15118-20 security framework.

Attack surface hints:
- Potential tampering with TxRxIdentifier, TxRxPosition, or TxRxOrientation could disrupt WPT operations.
- External validation mechanisms should ensure the correctness of these parameters.

Protocol relevance:
- Understanding WPT_TxRxSpecDataType is crucial for implementing correct wireless power transfer specifications in EV charging systems.
- This data structure supports interoperability between EVCC and SECC in WPT scenarios.

Visible text:
- WPT_TxRxSpecDataType
- TxRxIdentifier
- TxRxPosition
- TxRxOrientation
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 199 — Schema diagram - WPT_TxRxSpecDataType</div>


The elements of this message are used according to Table 190.