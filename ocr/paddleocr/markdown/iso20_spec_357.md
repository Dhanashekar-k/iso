[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 196 — Schema diagram - WPT_LF_SystemSetupDataType | Table 187 — Semantics and type definition for WPT_LF_SystemSetupDataType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_203_166_919_260.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of WPT_LF_SystemSetupDataType showing its composition including LF_TransmitterSetupData and LF_ReceiverSetupData.

Detailed description:
The diagram illustrates the schema structure of WPT_LF_SystemSetupDataType within the context of ISO 15118-20. It shows that WPT_LF_SystemSetupDataType is composed of two main data types: LF_TransmitterSetupData and LF_ReceiverSetupData. This composition is depicted through a containment relationship, indicating that these data types are integral parts of the system setup for wireless power transfer at low frequency. The diagram serves as a visual reference for understanding how these data types interrelate within the larger protocol framework.

Entities:
- WPT_LF_SystemSetupDataType
- LF_TransmitterSetupData
- LF_ReceiverSetupData

Relations:
- WPT_LF_SystemSetupDataType contains LF_TransmitterSetupData
- WPT_LF_SystemSetupDataType contains LF_ReceiverSetupData

Protocol elements:
- WPT_LF_SystemSetupDataType
- LF_TransmitterSetupData
- LF_ReceiverSetupData

Security observations:
- No explicit security mechanisms are depicted in this schema diagram.
- The integrity and confidentiality of WPT_LF_SystemSetupDataType depend on the secure handling of its constituent data types.

Attack surface hints:
- Potential vulnerabilities could arise if the integrity of LF_TransmitterSetupData or LF_ReceiverSetupData is compromised.
- External interfaces interacting with these data types should be carefully secured.

Protocol relevance:
- Understanding the composition of WPT_LF_SystemSetupDataType is crucial for implementing correct wireless power transfer configurations.
- This schema helps ensure that all necessary setup parameters are included and properly structured for interoperability.

Visible text:
- WPT_LF_SystemSetupDataType
- LF_TransmitterSetupData
- LF_ReceiverSetupData
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 196 — Schema diagram - WPT_LF_SystemSetupDataType</div>


The elements of this message are used according to Table 187.

<div style="text-align: center;">Table 187 — Semantics and type definition for WPT_LF_SystemSetupDataType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>LF_TransmitterSetupData</td><td style='text-align: center; word-wrap: break-word;'>complexType:WPT_LF_TransmitterDataTyperefer to 8.3.5.6.4.2</td><td style='text-align: center; word-wrap: break-word;'>Setup data for the set of LF transmitters installed</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>LF_ReceiverSetupData</td><td style='text-align: center; word-wrap: break-word;'>complexType:WPT_LF_ReceiverDataTyperefer to 8.3.5.6.4.3</td><td style='text-align: center; word-wrap: break-word;'>Setup data for the set of receivers installed</td></tr></table>

[V2G20-5107] Either TransmitterSetupData or ReceiverSetupData can be given. See 8.3.5.6.4.2 and 8.3.5.6.4.3 for more information.

8.3.5.6.4.2 WPT\_LF\_TransmitterDataType

[V2G20-5108] The EVCC and the SECC shall implement this type as defined in Figure 197 and Table 188.

[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 197 — Schema diagram - WPT_LF_TransmitterDataType | Table 188 — Semantics and type definition for WPT_LF_TransmitterDataType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_262_901_855_1116.jpg
Diagram type: data_structure
Normative status: normative

Short summary:
Schema diagram illustrating the structure of WPT_LF_TransmitterDataType used in ISO 15118-20 for wireless power transfer low-frequency transmitter data.

Detailed description:
The schema diagram depicts the hierarchical structure of the WPT_LF_TransmitterDataType, which is essential for defining the data exchanged between the EVCC and SECC during wireless power transfer operations. It shows NumberOfTransmitters as a top-level element, followed by SignalFrequency and TxSpecData. TxSpecData contains up to 2..255 instances of TxPackageSpecData, indicating a flexible array for specifying transmission packages.

Entities:
- WPT_LF_TransmitterDataType
- NumberOfTransmitters
- SignalFrequency
- TxSpecData
- TxPackageSpecData

Relations:
- WPT_LF_TransmitterDataType contains NumberOfTransmitters
- WPT_LF_TransmitterDataType contains SignalFrequency
- WPT_LF_TransmitterDataType contains TxSpecData
- TxSpecData contains multiple instances of TxPackageSpecData

Protocol elements:
- WPT_LF_TransmitterDataType
- TxSpecData
- TxPackageSpecData
- SignalFrequency
- NumberOfTransmitters

Security observations:
- The data structure does not inherently imply any direct security mechanisms but serves as a foundation for secure data exchange if properly implemented within a secure protocol context.

Attack surface hints:
- Potential vulnerabilities could arise if the data types are not properly validated, leading to issues like buffer overflows or malformed data attacks.

Protocol relevance:
- Understanding the WPT_LF_TransmitterDataType is crucial for implementing correct data exchange formats in wireless power transfer scenarios.
- The structure ensures that both EVCC and SECC can accurately interpret and process low-frequency transmitter data.

Visible text:
- WPT_LF_TransmitterDataType
- NumberOfTransmitters
- SignalFrequency
- TxSpecData
- 2..255
- TxPackageSpecData
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 197 — Schema diagram - WPT_LF_TransmitterDataType</div>


The elements of this message are used according to Table 188.

<div style="text-align: center;">Table 188 — Semantics and type definition for WPT_LF_TransmitterDataType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>NumberOfTransmitters</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:unsignedByte</td><td style='text-align: center; word-wrap: break-word;'>Number of transmitters of the auxiliary antenna system installed</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>SignalFrequency</td><td style='text-align: center; word-wrap: break-word;'>complexTypeRationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Frequency in Hz of the signal to be used</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>TxSpecData</td><td style='text-align: center; word-wrap: break-word;'>complexType:WPT_TxRxSpecDataTyperefer to 8.3.5.6.4.4</td><td style='text-align: center; word-wrap: break-word;'>For each transmitter this element is given with information about position and orientation of the transmitter.</td></tr></table>

Copied with the permission of ANSI on behalf of ISO in connection with USDOT National Electric Vehicle Infrastructure (NEVI) Formula Program. Copying not permitted. ©ISO. All rights reserved.