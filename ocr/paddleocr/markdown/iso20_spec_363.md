<div style="text-align: center;">Table 198 — Semantics and type definition for WPT_LF_RxRSSIListType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>RSSIDataList</td><td style='text-align: center; word-wrap: break-word;'>complexType:WPT_LF_RxRSSITypeSee 8.3.5.6.4.13</td><td style='text-align: center; word-wrap: break-word;'>List of received RSSI signalsThe order of the RSSI values listed here should correspond to the PulseOrder which was given during fine positioning setup</td></tr></table>

8.3.5.6.4.13 WPT\_LF\_RxRSSIType

[V2G20-5118] The EVCC and the SECC shall implement this type as defined in Figure 208 and Table 199.

[IMAGE_DESCRIPTION]
Clause context:
Caption: Table 198 — Semantics and type definition for WPT_LF_RxRSSIListType | Figure 208 — Schema diagram - WPT_LF_RxRSSIType | Table 199 — Semantics and type definition for WPT_LF_RxRSSIType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_342_537_776_626.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of the WPT_LF_RxRSSIType data structure in ISO 15118-20.

Detailed description:
The diagram illustrates the schema structure of the WPT_LF_RxRSSIType, which is a data type used within the ISO 15118-20 standard for wireless power transfer (WPT) communications between the EVCC and SECC. It shows the composition of the WPT_LF_RxRSSIType including its relationship with TxIdentifier and RSSI elements. This schema is crucial for defining how received signal strength information (RSSI) is encapsulated and transmitted during wireless charging sessions.

Entities:
- WPT_LF_RxRSSIType
- TxIdentifier
- RSSI

Relations:
- WPT_LF_RxRSSIType contains or references TxIdentifier
- WPT_LF_RxRSSIType contains or references RSSI

Protocol elements:
- WPT_LF_RxRSSIType
- TxIdentifier
- RSSI
- data structure

Security observations:
- The inclusion of RSSI values may provide insights into the physical layer's performance, potentially useful for diagnosing connectivity issues but also a vector for side-channel attacks if not properly secured.

Attack surface hints:
- Potential exposure of RSSI values could allow attackers to infer proximity or environmental conditions affecting the wireless charging session.

Protocol relevance:
- Understanding the WPT_LF_RxRSSIType is essential for implementing correct wireless charging signal strength reporting.
- The structure ensures interoperability between EVCC and SECC in WPT scenarios.

Visible text:
- WPT_LF_RxRSSIType
- TxIdentifier
- RSSI
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 208 — Schema diagram - WPT_LF_RxRSSIType</div>


The elements of this message are used according to Table 199.

<div style="text-align: center;">Table 199 — Semantics and type definition for WPT_LF_RxRSSIType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>TxIdentifier</td><td style='text-align: center; word-wrap: break-word;'>simpleType:numericIDTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Identifier of the transmitter which is assigned to the LF signal (pulse) received</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>RSSI</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>(Pre-processed) RSSI value of the received LF signal (pulse)</td></tr></table>

####### 8.3.5.6.4.14 WPT_LF_DataPackageListType

[V2G20-5121] The EVCC and the SECC shall implement this type as defined in Figure 209 and Table 200.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.6.4.14 WPT_LF_DataPackageListType
Caption: Table 199 — Semantics and type definition for WPT_LF_RxRSSIType | Figure 209 — Schema diagram - WPT_LF_DataPackageListType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_260_1187_862_1281.jpg
Diagram type: architecture_diagram
Normative status: normative

Short summary:
Schema representation of WPT_LF_DataPackageListType showing its composition in ISO 15118-20.

Detailed description:
The diagram illustrates the schema structure of WPT_LF_DataPackageListType, which is a data type used within the ISO 15118-20 standard for wireless power transfer (WPT) communications between EVCC and SECC. It shows that WPT_LF_DataPackageListType contains a variable number of WPT_LF_DataPackage instances, indicated by the multiplicity symbol (*). Additionally, it includes a field named 'NumPackages', likely representing the count of data packages contained within the list. This structure is essential for defining how data packages are organized and transmitted during WPT sessions.

Entities:
- WPT_LF_DataPackageListType
- WPT_LF_DataPackage
- NumPackages

Relations:
- WPT_LF_DataPackageListType contains multiple WPT_LF_DataPackage instances
- NumPackages indicates the number of WPT_LF_DataPackage instances

Protocol elements:
- WPT_LF_DataPackageListType
- WPT_LF_DataPackage
- NumPackages
- multiplicity symbol (*)

Security observations:
- The structure does not directly indicate any security mechanisms but implies the need for integrity checks on the NumPackages field to prevent discrepancies in expected vs. actual package counts.

Attack surface hints:
- Potential manipulation of the NumPackages field could lead to denial-of-service attacks if the receiver expects a different number of packages.
- External input validation is necessary to ensure the integrity of WPT_LF_DataPackage instances.

Protocol relevance:
- Understanding this data structure is crucial for implementing correct data handling in WPT sessions as per ISO 15118-20.
- It ensures proper organization and transmission of data packages between EVCC and SECC.

Visible text:
- WPT_LF_DataPackageListType
- NumPackages
- WPT_LF_DataPackage
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 209 — Schema diagram - WPT_LF_DataPackageListType</div>


The elements of this message are used according to Table 200.