[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 12 — Basic concept of EXI applied to V2G communication
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_144_158_1114_857.jpg
Diagram type: architecture_diagram
Normative status: illustrative

Short summary:
Illustrates the shared knowledge and EXI grammar application between EVCC and SECC for efficient V2G communication.

Detailed description:
This diagram depicts the architecture for applying EXI (Efficient XML Interchange) to V2G communication within the ISO 15118 framework. It shows how shared knowledge, including the ISO 15118 XML schema, informs the creation of EXI grammars. These grammars enable efficient data encoding and decoding between the EVCC and SECC. The process involves structure coding and content coding, transforming XML documents into optimized EXI streams and vice versa, ensuring compact and efficient message exchange.

Entities:
- EVCC
- SECC
- ISO 15118 XML schema
- EXI grammars
- data structures
- XML document
- DOM

Relations:
- ISO 15118 XML schema informs EXI grammars
- EXI grammars facilitate structure and content coding
- Data structures and XML documents are encoded and decoded via EXI between EVCC and SECC

Protocol elements:
- EXI
- ISO 15118 XML schema
- V2G_Message
- Header
- Body
- structure coding
- content coding
- DOM

Security observations:
- Shared knowledge and EXI grammars imply a need for secure transmission and storage to prevent tampering.
- EXI encoding could introduce vulnerabilities if not properly implemented.

Attack surface hints:
- Potential interception points during EXI stream transmission between EVCC and SECC.
- Risk of unauthorized access to shared knowledge and EXI grammars.

Protocol relevance:
- This figure is crucial for understanding how EXI optimizes V2G communication efficiency in ISO 15118.
- It highlights the importance of shared knowledge and EXI grammars in maintaining interoperability between EVCC and SECC.

Visible text:
- Shared knowledge
- ISO 15118 XML schema
- schemainformed EXI grammars
- EXI grammars
- EXI
- structure coding
- content coding
- Structs V2G_Message { struct Header; struct Body; }
- data structures
- dData structures
- DOM
- XML document
- EVCC
- SECC
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 12 — Basic concept of EXI applied to V2G communication</div>


##### 7.9.1.3 EXI settings for application layer messages

The following EXI settings are used for the EXI-based V2G communication.

[V2G20-1020] The XML schema with the namespace "urn:iso:std:iso:15118:-20:CommonMessages" shall be used for encoding and decoding EXI streams sent or received with Part20MainstreamPayloadID and defined in 8.3.4.1. For the definition of the XML Schema, refer to Annex A.

[V2G20-2308] The XML schema with the namespace "urn:iso:std:iso:15118:-20:AC" shall be used for encoding and decoding EXI streams sent or received with Part20ACMainstreamPayloadID and defined in 8.3.4.4.

[V2G20-2309] The XML schema with the namespace "urn:iso:std:iso:15118:-20:DC" shall be used for encoding and decoding EXI streams sent or received with Part20DCMainstreamPayloadID and defined in 8.3.4.5.

[V2G20-4106] The XML schema with the namespace "urn:iso:std:iso:15118:-20:ACDP" shall be used for encoding and decoding EXI streams sent or received with Part20ACDPMainstreamPayloadID and defined in 8.3.4.7.

[V2G20-5125] The XML schema with the namespace "urn:iso:std:iso:15118:-20:WPT" shall be used for encoding and decoding EXI streams sent or received with Part20WPTMainstreamPayloadID and defined in 8.3.4.6.