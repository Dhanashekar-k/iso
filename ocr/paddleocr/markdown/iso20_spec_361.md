
<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td rowspan="3">TxIdentifier</td><td style='text-align: center; word-wrap: break-word;'>simpleType:</td><td rowspan="3">Identifier of the transmitter at this position in the ordered list</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>numericIDType</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>refer to Annex A for the type definition</td></tr></table>

8.3.5.6.4.8 WPT_LF_TxDataListType

[V2G20-5115] The EVCC and the SECC shall implement this type as defined in Figure 203 and Table 194.

[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 203 — Schema diagram - WPT_LF_TxDataListType | Table 194 — Semantics and type definition for WPT_LF_TxDataListType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_306_479_818_517.jpg
Diagram type: generic_technical_figure
Normative status: illustrative

Short summary:
Illustration of the relationship between WPT_LF_TxDataListType and WPT_LF_TxDataList in the context of ISO 15118-20.

Detailed description:
The figure visually represents the structural relationship between WPT_LF_TxDataListType and WPT_LF_TxDataList. It indicates that WPT_LF_TxDataListType contains or references WPT_LF_TxDataList, which is likely a list or array of data elements related to wireless power transfer low-frequency transmission. This relationship is crucial for understanding how data is organized and transmitted within the ISO 15118-20 protocol, particularly in the context of wireless charging communications between the EVCC and SECC.

Entities:
- WPT_LF_TxDataListType
- WPT_LF_TxDataList

Relations:
- WPT_LF_TxDataListType contains or references WPT_LF_TxDataList

Protocol elements:
- WPT_LF_TxDataListType
- WPT_LF_TxDataList

Security observations:
-

Attack surface hints:
-

Protocol relevance:
- Understanding the structure of WPT_LF_TxDataListType and its relation to WPT_LF_TxDataList is essential for implementing correct data handling in wireless charging scenarios.
- This figure supports the implementation details required by both EVCC and SECC as per ISO 15118-20.

Visible text:
- WPT_LF_TxDataListType
- WPT_LF_TxDataList
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 203 — Schema diagram - WPT_LF_TxDataListType</div>


The elements of this message are used according to Table 194.

<div style="text-align: center;">Table 194 — Semantics and type definition for WPT_LF_TxDataListType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>WPT_LF_TxDataList</td><td style='text-align: center; word-wrap: break-word;'>complexType:WPT_LF_TxDataTyperefer to 8.3.5.6.4.9</td><td style='text-align: center; word-wrap: break-word;'>List of WPT_LF_TxData.This list is carrying the data for each transmitter of a set of transmitters installed</td></tr></table>

8.3.5.6.4.9 WPT\_LF\_TxDataType

[V2G20-5114] The EVCC and the SECC shall implement this type as defined in Figure 204 and Table 195.

[IMAGE_DESCRIPTION]
Clause context:
Caption: Table 194 — Semantics and type definition for WPT_LF_TxDataListType | Figure 204 — Schema diagram - WPT_LF_TxDataType | Table 195 — Semantics and type definition for WPT_LF_TxDataType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_342_981_775_1071.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of WPT_LF_TxDataType showing its composition including TxIdentifier and EIRP.

Detailed description:
The diagram illustrates the schema structure of WPT_LF_TxDataType as per ISO 15118-20. It shows that WPT_LF_TxDataType contains two main elements: TxIdentifier and EIRP. This schema is crucial for defining the data format exchanged between the EVCC and SECC during wireless power transfer low-frequency transmission processes.

Entities:
- WPT_LF_TxDataType
- TxIdentifier
- EIRP

Relations:
- WPT_LF_TxDataType includes TxIdentifier
- WPT_LF_TxDataType includes EIRP

Protocol elements:
- WPT_LF_TxDataType
- TxIdentifier
- EIRP

Security observations:
- The schema does not directly indicate any security mechanisms but defines the structure of data which could be subject to integrity checks.

Attack surface hints:
- Potential tampering with TxIdentifier or EIRP values if not properly authenticated and encrypted.

Protocol relevance:
- This figure is essential for understanding the data structure of WPT_LF_TxDataType, which is required for proper implementation of wireless power transfer protocols in ISO 15118-20.

Visible text:
- WPT_LF_TxDataType
- TxIdentifier
- EIRP
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 204 — Schema diagram - WPT_LF_TxDataType</div>


The elements of this message are used according to Table 195.

<div style="text-align: center;">Table 195 — Semantics and type definition for WPT_LF_TxDataType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>TxIdentifier</td><td style='text-align: center; word-wrap: break-word;'>simpleType:numericIDTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Identifier of transmitter</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EIRP</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>EIRP value (signal strength of the emitted signal); is used by the transmitting component</td></tr></table>

<div style="text-align: center;">8.3.5.6.4.10 WPT_LF_RxDataType</div>
