<div style="text-align: center;">Figure 132 — Schema diagram - SupportedProvidersListType</div>


The elements of this message are used according to Table 129.

<div style="text-align: center;">Table 129 — Semantics and type definition for SupportedProvidersListType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ProviderID</td><td style='text-align: center; word-wrap: break-word;'>simpleType:nameTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Alphanumeric characters referring to the eMSP. These are nominally the country code and the provider ID similar to those included in the EMAID. Refer to C.1 for more details of EMAID. The list shall be in ascending order with 0-9 followed by A-Z. All characters shall be in uppercase only.The SupportedProviders includes at least 1 Provider and may include up to 128 providers.</td></tr></table>

###### 8.3.5.3.36 SignedMeteringDataType

[V2G20-2647]

The SECC and the EVCC shall implement this type as defined in Figure 133 and Table 130.



[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.36 SignedMeteringDataType
Caption: Figure 133 — Schema diagram - SignedMeteringDataType | Table 130 — Semantics and type definition for SignedMeteringDataType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_248_812_1010_1156.jpg
Diagram type: architecture_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of SignedMeteringDataType used in ISO 15118-20 for secure metering data exchange between EVCC and SECC.

Detailed description:
This schema diagram represents the hierarchical structure of the SignedMeteringDataType, which is crucial for secure metering data exchange in ISO 15118-20. It shows the top-level element 'SignedMeteringDataType' with its attributes and child elements. The 'attributes' section includes an 'Id'. The main content is divided into 'SessionID', 'MeterInfo', and two control modes: 'Dynamic_SMDTControlMode' and 'Scheduled_SMDTControlMode'. A 'Receipt' element is also present, likely indicating confirmation or validation of the metering data. This structure ensures integrity and traceability of metering data during EV charging sessions.

Entities:
- SignedMeteringDataType
- attributes
- Id
- SessionID
- MeterInfo
- Receipt
- Dynamic_SMDTControlMode
- Scheduled_SMDTControlMode

Relations:
- SignedMeteringDataType contains attributes and multiple child elements
- attributes include Id
- SignedMeteringDataType has SessionID, MeterInfo, Receipt, Dynamic_SMDTControlMode, and Scheduled_SMDTControlMode as children

Protocol elements:
- SignedMeteringDataType
- SessionID
- MeterInfo
- Receipt
- Dynamic_SMDTControlMode
- Scheduled_SMDTControlMode
- attributes
- Id

Security observations:
- The presence of 'Receipt' suggests a mechanism for confirming or validating metering data, enhancing security.
- The structure supports integrity and traceability of metering data, critical for secure EV charging operations.

Attack surface hints:
- Potential tampering with 'MeterInfo' could affect billing accuracy.
- Manipulation of 'SessionID' might lead to session hijacking or confusion.

Protocol relevance:
- This figure is essential for understanding how metering data is securely structured and exchanged in ISO 15118-20.
- It provides insight into the data elements necessary for maintaining accurate and secure charging records.

Visible text:
- attributes
- Id
- SignedMeteringDataType
- SessionID
- MeterInfo
- Receipt
- Dynamic_SMDTControlMode
- Scheduled_SMDTControlMode
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 133 — Schema diagram - SignedMeteringDataType</div>


The elements of this message are used according to Table 130.

<div style="text-align: center;">Table 130 — Semantics and type definition for SignedMeteringDataType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>SessionID</td><td style='text-align: center; word-wrap: break-word;'>simpleType: sessionIDType refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>This message element is used by EVCC and SECC for uniquely identifying a V2G communication session. This element is identical with the one included in the message header. It is placed in the body in addition to be able to apply a signature to it (complete body is signed).</td></tr></table>