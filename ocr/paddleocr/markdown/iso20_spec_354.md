
<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEMaximumDischargePower</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Maximum discharge power the EVSE can deliver.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEMinimumDischargePower</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Any target power between this level and zero may, for technical reasons, result in a drop of the actual power to zero watts.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEMaximumDischargeCurrent</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Maximum discharge current the EVSE can deliver.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEMinimumVoltage</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Minimum voltage the EVSE can deliver.</td></tr></table>

##### 8.3.5.6 WPT

###### 8.3.5.6.1 AlternativeSECCListType

[V2G20-5102] The EVCC and the SECC shall implement this type as defined in Figure 192 and Table 183.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.6.1 AlternativeSECCListType
Caption: Figure 192 — Schema diagram - AlternativeSECCListType | Table 183 — Semantics and type definition for AlternativeSECListType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_353_828_845_895.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of AlternativeSECCListType showing its relationship with AlternativeSECC.

Detailed description:
The diagram illustrates the schema structure of AlternativeSECCListType, which contains a list of AlternativeSECC elements. The AlternativeSECCListType is depicted as a container that can hold up to eight instances of AlternativeSECC, indicating a maximum cardinality constraint. This schema is crucial for defining how multiple alternative configurations of the SECC (Smart Energy Communication Controller) can be represented within the ISO 15118-20 protocol.

Entities:
- AlternativeSECCListType
- AlternativeSECC

Relations:
- AlternativeSECCListType contains 1..8 instances of AlternativeSECC

Protocol elements:
- AlternativeSECCListType
- AlternativeSECC
- cardinality constraints

Security observations:
- The fixed cardinality of AlternativeSECC instances may limit flexibility but ensures predictable data handling and validation within secure communications.

Attack surface hints:
- Potential risks if the number of AlternativeSECC instances exceeds the defined limit, leading to buffer overflow or denial-of-service attacks.

Protocol relevance:
- This schema is essential for understanding how different SECC configurations are managed and communicated between the EVCC and SECC in ISO 15118-20.
- It provides a structured format for specifying alternative SECC settings, which is critical for interoperability and dynamic configuration during charging sessions.

Visible text:
- AlternativeSECCListType
- AlternativeSECC
- 1..8
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 192 — Schema diagram - AlternativeSECCListType</div>


The elements of this message are used according to Table 183.

<div style="text-align: center;">Table 183 — Semantics and type definition for AlternativeSECListType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>AlternativeSECC</td><td style='text-align: center; word-wrap: break-word;'>complexType:AlternativeSECCTyperefer to 8.3.5.6.2</td><td style='text-align: center; word-wrap: break-word;'>Contains a list of SECC connection information.AlternativeSECCList includes at least oneAlternativeSECC and may include up to 8AlternativeSECCs.</td></tr></table>

###### 8.3.5.6.2 Alternative SECCType

[V2G20-5103] The EVCC and the SECC shall implement this type as defined in Figure 193 and Table 184.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.6.2 Alternative SECCType
Caption: Table 183 — Semantics and type definition for AlternativeSECListType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_413_1349_843_1544.jpg
Diagram type: data_structure
Normative status: normative

Short summary:
Illustration of the AlternativeSECCType data structure used in ISO 15118-20 for defining alternative SECC configurations.

Detailed description:
The image depicts the AlternativeSECCType data structure which is part of the ISO 15118-20 specification. This structure contains fields for SSID, BSSID, IPAddress, and Port, indicating the parameters necessary for configuring alternative SECC (Smart Energy Communication Controller) types. It is used by both the EVCC (Electric Vehicle Communication Controller) and SECC to define alternative connection options for communication during the EV charging process.

Entities:
- AlternativeSECCType
- SSID
- BSSID
- IPAddress
- Port

Relations:
- AlternativeSECCType contains SSID, BSSID, IPAddress, and Port fields

Protocol elements:
- AlternativeSECCType
- SSID
- BSSID
- IPAddress
- Port

Security observations:
- The inclusion of SSID, BSSID, IPAddress, and Port suggests the need for secure configuration management to prevent unauthorized access or misconfiguration.

Attack surface hints:
- Potential vulnerabilities could arise from improper configuration of SSID, BSSID, IPAddress, and Port, leading to unauthorized access or network spoofing.

Protocol relevance:
- Understanding the AlternativeSECCType is crucial for implementing flexible and secure communication between EVCC and SECC in various charging scenarios.
- The structure supports the definition of alternative SECC configurations, enhancing interoperability and adaptability in EV charging networks.

Visible text:
- AlternativeSECCType
- SSID
- BSSID
- IPAddress
- Port
[/IMAGE_DESCRIPTION]
