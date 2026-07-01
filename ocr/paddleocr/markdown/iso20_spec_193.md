[V2G20-1279] The EVCC and the SECC shall implement the message elements as defined in Table 60 and Figure 64.

[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 64 — Schema diagram - DC_CableCheckReq | Table 60 — Semantics and type definition for DC_CableCheckReq
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_276_242_823_349.jpg
Diagram type: message_flow
Normative status: normative

Short summary:
Illustration of the DC_CableCheckReq message structure within the ISO 15118-20 protocol, showing its relationship to the V2GRequestType extension.

Detailed description:
This diagram illustrates the structure of the DC_CableCheckReq message type as part of the ISO 15118-20 protocol. It shows that DC_CableCheckReqType extends the v2gci_ct:V2GRequestType, indicating that it inherits properties and possibly additional fields from the base V2GRequestType. The Header component is highlighted as a key part of this inheritance, suggesting that all messages extending V2GRequestType will include a standardized header. This structure ensures consistency in message formatting and processing between the EVCC and SECC during the cable check process.

Entities:
- DC_CableCheckReqType
- v2gci_ct:V2GRequestType
- Header

Relations:
- DC_CableCheckReqType extends v2gci_ct:V2GRequestType
- Header is a component of v2gci_ct:V2GRequestType

Protocol elements:
- DC_CableCheckReqType
- V2GRequestType
- Header
- extension

Security observations:
- The use of a standardized header in inherited message types ensures consistent security features across different message types.
- Extending V2GRequestType allows for uniform handling of security-related fields such as session IDs, timestamps, and potentially digital signatures.

Attack surface hints:
- Potential vulnerabilities may arise if the header's integrity is compromised, affecting all message types that extend V2GRequestType.
- Improper implementation of the extension mechanism could lead to unexpected behavior or security flaws.

Protocol relevance:
- This figure is crucial for understanding how specific message types like DC_CableCheckReq are structured within the broader ISO 15118-20 framework.
- It highlights the importance of inheritance in maintaining consistency and reducing redundancy in message definitions.

Visible text:
- DC_CableCheckReqType
- v2gci_ct:V2GRequestType (extension)
- Header
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 64 — Schema diagram - DC_CableCheckReq</div>


The element of this message is used according to Table 60.

<div style="text-align: center;">Table 60 — Semantics and type definition for DC_CableCheckReq</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTyperefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr></table>

NOTE DC_CableCheckReq contains no elements

####### 8.3.4.5.3.3 DC CableCheckRes

After receiving the DC_CableCheckReq from the EVCC the SECC sends the DC_CableCheckRes informing the EVCC about the result of the cable check and EVSE status.

[V2G20-1280]

The EVCC and the SECC shall implement the message elements as defined in Table 61 and Figure 65.



[IMAGE_DESCRIPTION]
Clause context: 8.3.4.5.3.3 DC CableCheckRes
Caption: Figure 65 — Schema diagram - DC_CableCheckRes | Table 61 — Semantics and type definition for DC_CableCheckRes
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_258_908_813_1115.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of the DC_CableCheckRes message in ISO 15118-20.

Detailed description:
This schema diagram details the composition of the DC_CableCheckRes message within the ISO 15118-20 standard. It shows how the DC_CableCheckResType extends the v2gci_ct:V2GResponseType, incorporating elements like Header, ResponseCode, and EVSEProcessing. This structure is crucial for defining the message format exchanged between the EVCC and SECC during the cable check process.

Entities:
- DC_CableCheckResType
- v2gci_ct:V2GResponseType
- Header
- ResponseCode
- EVSEProcessing

Relations:
- DC_CableCheckResType extends v2gci_ct:V2GResponseType
- v2gci_ct:V2GResponseType includes Header, ResponseCode, and EVSEProcessing

Protocol elements:
- DC_CableCheckRes
- V2GResponseType
- Header
- ResponseCode
- EVSEProcessing
- message extension

Security observations:
- The inclusion of ResponseCode suggests error handling and status reporting, which is essential for secure communication.
- EVSEProcessing indicates the SECC's processing status, which could be relevant for monitoring and security auditing.

Attack surface hints:
- Potential tampering with ResponseCode could mislead the EVCC about the cable check result.
- Manipulation of EVSEProcessing data might affect the SECC's operational state visibility.

Protocol relevance:
- This figure is critical for understanding the message structure of DC_CableCheckRes, ensuring interoperability between EVCC and SECC.
- It provides insight into the message extension mechanism in ISO 15118-20, highlighting the importance of standardized message formats.

Visible text:
- DC_CableCheckResType
- v2gci_ct:V2GResponseType (extension)
- Header
- ResponseCode
- EVSEProcessing
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 65 — Schema diagram - DC_CableCheckRes</div>


The elements of this message are used according to Table 61.

<div style="text-align: center;">Table 61 — Semantics and type definition for DC_CableCheckRes</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTyperefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ResponseCode</td><td style='text-align: center; word-wrap: break-word;'>simpleType:responseCodeTypeenumerationrefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>ResponseCode indicating the acknowledgment status of any of the V2G messages received by the SECC.</td></tr></table>