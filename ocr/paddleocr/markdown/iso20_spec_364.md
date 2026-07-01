<div style="text-align: center;">Table 200 — Semantics and type definition for WPT_LF_DataPackageListType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>NumPackages</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:unsignedByte</td><td style='text-align: center; word-wrap: break-word;'>Number of data packages</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>WPT_LF_DataPackage</td><td style='text-align: center; word-wrap: break-word;'>complexType:WPT_LF_DataPackageTypeRefer to 8.3.5.6.4.15</td><td style='text-align: center; word-wrap: break-word;'>Data packages</td></tr></table>

<div style="text-align: center;">8.3.5.6.4.15 WPT_LF_DataPackageType</div>


[V2G20-5120] The EVCC and the SECC shall implement this type as defined in Figure 210 and Table 201.

[IMAGE_DESCRIPTION]
Clause context:
Caption: Table 200 — Semantics and type definition for WPT_LF_DataPackageListType | 8.3.5.6.4.15 WPT_LF_DataPackageType | Figure 210 — Schema diagram - WPT_LF_DataPackageType | Table 201 — Semantics and type definition for WPT_LF_DataPackageType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_334_582_924_725.jpg
Diagram type: architecture_diagram
Normative status: normative

Short summary:
Schema representation of WPT_LF_DataPackageType showing its composition and relationship with LF_TxData and LF_RxData.

Detailed description:
The diagram illustrates the structure of the WPT_LF_DataPackageType as defined within the ISO 15118-20 standard. It shows that WPT_LF_DataPackageType contains a PackageIndex and is associated with LF_TxData and LF_RxData. This schema is crucial for defining the data package format used in wireless power transfer (WPT) low-frequency (LF) communications between the EVCC and SECC.

Entities:
- WPT_LF_DataPackageType
- PackageIndex
- LF_TxData
- LF_RxData

Relations:
- WPT_LF_DataPackageType contains PackageIndex
- WPT_LF_DataPackageType is associated with LF_TxData
- WPT_LF_DataPackageType is associated with LF_RxData

Protocol elements:
- WPT_LF_DataPackageType
- PackageIndex
- LF_TxData
- LF_RxData

Security observations:
- The diagram does not explicitly show security mechanisms but implies that secure data packaging is necessary for LF communications in WPT scenarios.

Attack surface hints:
- Potential vulnerabilities could arise if the integrity and confidentiality of WPT_LF_DataPackageType, LF_TxData, and LF_RxData are not properly protected.

Protocol relevance:
- Understanding the structure of WPT_LF_DataPackageType is essential for implementing correct data exchange formats in WPT applications.
- This schema ensures interoperability between EVCC and SECC in WPT low-frequency communication protocols.

Visible text:
- WPT_LF_DataPackageType
- PackageIndex
- LF_TxData
- LF_RxData
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 210 — Schema diagram - WPT_LF_DataPackageType</div>


The elements of this message are used according to Table 201.

<div style="text-align: center;">Table 201 — Semantics and type definition for WPT_LF_DataPackageType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>PackageIndex</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:unsignedByte</td><td style='text-align: center; word-wrap: break-word;'>Index number of the signal package (consecutive numbered for each positioning process)</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>LF_TxData</td><td style='text-align: center; word-wrap: break-word;'>complexType:WPT_LF_TxDataListTypeSee 8.3.5.6.4.8</td><td style='text-align: center; word-wrap: break-word;'>Data package(s) containing information of transmitted data</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>LF_RxData</td><td style='text-align: center; word-wrap: break-word;'>complexType:WPT_LF_RxDataListTypeSee 8.3.5.6.4.10</td><td style='text-align: center; word-wrap: break-word;'>Data package(s) containing information of received data</td></tr></table>

<div style="text-align: center;">8.3.5.7 ACDP</div>


###### 8.3.5.7.1 EVTechnicalStatusType

[V2G20-4011] The EVCC and the SECC shall implement the message elements as defined in Figure 211 and Table 202.