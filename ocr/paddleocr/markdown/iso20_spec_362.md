[V2G20-5117] The EVCC and the SECC shall implement this type as defined in Figure 205 and Table 196.

[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 205 — Schema diagram - WPT_LF_RxDataType | Table 196 — Semantics and type definition for WPT_LF_RxDataListType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_373_245_890_284.jpg
Diagram type: data_structure
Normative status: normative

Short summary:
Illustration of the WPT_LF_RxDataListType data structure in ISO 15118-20, showing its relationship with WPT_LF_RxDataList.

Detailed description:
This diagram represents the WPT_LF_RxDataListType data structure within the ISO 15118-20 standard. It shows how WPT_LF_RxDataListType contains or references a list of WPT_LF_RxDataList elements. This structure is crucial for defining the format and organization of received data lists in wireless power transfer (WPT) low-frequency (LF) communications between the EVCC and SECC. The diagram visually emphasizes the containment relationship, which is essential for implementing the correct data handling logic in EV charging systems.

Entities:
- WPT_LF_RxDataListType
- WPT_LF_RxDataList

Relations:
- WPT_LF_RxDataListType contains or references multiple instances of WPT_LF_RxDataList

Protocol elements:
- WPT_LF_RxDataListType
- WPT_LF_RxDataList
- data structure containment

Security observations:
- The data structure's integrity is critical for ensuring accurate data transmission and processing in EV charging communications.

Attack surface hints:
- Potential risks include data corruption or manipulation if the structure's integrity is compromised during transmission.

Protocol relevance:
- Understanding this data structure is vital for correctly implementing the WPT LF Rx data handling in EVCC and SECC.
- It ensures proper parsing and interpretation of received data lists in wireless charging scenarios.

Visible text:
- WPT_LF_RxDataListType
- WPT_LF_RxDataList
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 205 — Schema diagram - WPT_LF_RxDataType</div>


The elements of this message are used according to Table 196.

<div style="text-align: center;">Table 196 — Semantics and type definition for WPT_LF_RxDataListType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>WPT_LF_RxDataList</td><td style='text-align: center; word-wrap: break-word;'>complexType:WPT_LF_RxDataTypeSee 8.3.5.6.4.11</td><td style='text-align: center; word-wrap: break-word;'>Element which contains the information about the received LF signals for a set of receivers.</td></tr></table>

####### 8.3.5.6.4.11 WPT_LF_RxDataType

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.6.4.11 WPT_LF_RxDataType
Caption: Table 196 — Semantics and type definition for WPT_LF_RxDataListType | Figure 206 — Schema diagram - WPT_LF_RxDataType | Table 197 — Semantics and type definition for WPT_LF_RxDataType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_406_717_847_806.jpg
Diagram type: data_structure
Normative status: normative

Short summary:
Schema diagram illustrating the composition of WPT_LF_RxDataType including RxIdentifier and RSSIData.

Detailed description:
This schema diagram represents the data structure of WPT_LF_RxDataType as defined within the ISO 15118-20 standard. It shows that WPT_LF_RxDataType contains two main components: RxIdentifier and RSSIData. This structure is crucial for defining the format of received data in wireless power transfer (WPT) low-frequency (LF) communication between the EVCC and SECC.

Entities:
- WPT_LF_RxDataType
- RxIdentifier
- RSSIData

Relations:
- WPT_LF_RxDataType includes RxIdentifier
- WPT_LF_RxDataType includes RSSIData

Protocol elements:
- WPT_LF_RxDataType
- RxIdentifier
- RSSIData

Security observations:
- The data structure does not inherently provide security features but serves as a foundation for secure data exchange if implemented correctly within a secure communication framework.

Attack surface hints:
- Potential vulnerabilities could arise if the integrity and confidentiality of RxIdentifier and RSSIData are not protected during transmission.

Protocol relevance:
- Understanding this data structure is essential for implementing correct message parsing and handling in WPT LF communication.
- It ensures interoperability between EVCC and SECC by standardizing the format of received data.

Visible text:
- WPT_LF_RxDataType
- RxIdentifier
- RSSIData
[/IMAGE_DESCRIPTION]


[V2G20-5116] The EVCC and the SECC shall implement this type as defined in Figure 206 and Table 197.

<div style="text-align: center;">Figure 206 — Schema diagram - WPT_LF_RxDataType</div>


The elements of this message are used according to Table 197.

<div style="text-align: center;">Table 197 — Semantics and type definition for WPT_LF_RxDataType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>RxIdentifier</td><td style='text-align: center; word-wrap: break-word;'>simpleType:numericIDTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Identifier of the receiver</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>RSSIData</td><td style='text-align: center; word-wrap: break-word;'>complexType:WPT_LF_RxRSSIListTyperefer to 8.3.5.6.4.12</td><td style='text-align: center; word-wrap: break-word;'>List which contains the RSSI values for the individual signals (pulses) received from the different transmitters</td></tr></table>

####### 8.3.5.6.4.12 WPT\_LF\_RxRSSIListType

[V2G20-5119] The EVCC and the SECC shall implement this type as defined in Figure 207 and Table 198.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.6.4.12 WPT\_LF\_RxRSSIListType
Caption: Table 197 — Semantics and type definition for WPT_LF_RxDataType | Figure 207 — Schema diagram - WPT_LF_RxRSSIListType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_399_1422_859_1462.jpg
Diagram type: generic_technical_figure
Normative status: illustrative

Short summary:
Illustration of the WPT_LF_RxRSSIListType data structure showing its relationship with RSSIDataList.

Detailed description:
The figure represents the WPT_LF_RxRSSIListType data structure as part of the ISO 15118-20 specification. It visually indicates that WPT_LF_RxRSSIListType contains or references an RSSIDataList. This structure is likely used within the EVCC and SECC communications for wireless power transfer (WPT) low-frequency (LF) received signal strength indication (RSSI) data handling. The figure serves as a visual aid to complement the formal definitions provided in Table 197 and Table 198.

Entities:
- WPT_LF_RxRSSIListType
- RSSIDataList

Relations:
- WPT_LF_RxRSSIListType contains or references RSSIDataList

Protocol elements:
- WPT_LF_RxRSSIListType
- RSSIDataList
- data structure

Security observations:
-

Attack surface hints:
-

Protocol relevance:
- This figure helps in understanding how RSSI data is organized and referenced within the WPT_LF_RxRSSIListType, which is crucial for proper implementation of LF RSSI handling in EV charging systems.

Visible text:
- WPT_LF_RxRSSIListType
- RSSIDataList
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 207 — Schema diagram - WPT_LF_RxRSSIListType</div>


The elements of this message are used according to Table 198.