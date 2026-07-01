[V2G20-1246] The EVCC and the SECC shall implement the message elements as defined in Table 32 and Figure 36.

[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 36 — Schema diagram - SessionSetupReq | Table 32 — Semantics and type definition for SessionSetupReq
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_268_244_800_407.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of the SessionSetupReqType message structure in ISO 15118-20.

Detailed description:
This schema diagram illustrates the composition of the SessionSetupReqType message within the ISO 15118-20 protocol. It shows the relationship between SessionSetupReqType and its components, including Header and EVCCID. The diagram highlights that SessionSetupReqType extends v2gci_ct:V2GRequestType, indicating it inherits properties from the base request type. The Header and EVCCID are depicted as mandatory components of the SessionSetupReqType message.

Entities:
- SessionSetupReqType
- v2gci_ct:V2GRequestType
- Header
- EVCCID

Relations:
- SessionSetupReqType extends v2gci_ct:V2GRequestType
- SessionSetupReqType contains Header
- SessionSetupReqType contains EVCCID

Protocol elements:
- SessionSetupReqType
- v2gci_ct:V2GRequestType
- Header
- EVCCID
- message structure
- extension

Security observations:
- The inclusion of EVCCID suggests identity verification is part of the session setup process.
- The extension of V2GRequestType implies adherence to a standardized request format, enhancing interoperability and security.

Attack surface hints:
- Potential tampering with EVCCID could lead to identity spoofing.
- Manipulation of the Header could disrupt message integrity.

Protocol relevance:
- This figure is crucial for understanding the structure of the SessionSetupReq message, which initiates a charging session.
- It clarifies how the SessionSetupReqType fits into the broader V2GRequestType hierarchy, ensuring consistent message formatting across different requests.

Visible text:
- SessionSetupReqType
- v2gci_ct:V2GRequestType (extension)
- Header
- EVCCID
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 36 — Schema diagram - SessionSetupReq</div>


The element of this message is used according to Table 32.

<div style="text-align: center;">Table 32 — Semantics and type definition for SessionSetupReq</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTypeRefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVCCID</td><td style='text-align: center; word-wrap: break-word;'>simpleType:identifierTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Specifies the EVCC&#x27;s unique identifier.</td></tr></table>

[V2G20-1062] The EVCC shall transmit an EVCCID with the first 3 bytes containing the WMI as defined in ISO 3780:2009.

####### 8.3.4.3.1.2 SessionSetupRes

By using the SessionSetupRes the SECC responds to a SessionSetupReq. With the SessionSetupRes the SECC notifies the EVCC with an enclosed ResponseCode, whether establishing a new session or joining a previous communication session was successful or not.

7] The EVCC and the SECC shall implement the message elements as defined in Table 33 and Figure 37.

[IMAGE_DESCRIPTION]
Clause context: 8.3.4.3.1.2 SessionSetupRes
Caption: Figure 37 — Schema diagram - SessionSetupRes | Table 33 — Semantics and type definition for SessionSetupRes
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_267_1118_807_1328.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of SessionSetupResType within the ISO 15118-20 protocol, detailing its structure as an extension of V2GResponseType.

Detailed description:
The diagram illustrates the schema structure of SessionSetupResType, which is an extension of v2gci_ct:V2GResponseType. It shows the composition of SessionSetupResType including Header, ResponseCode, and EVSEID elements. This schema is crucial for defining how the SECC responds to a SessionSetupReq from the EVCC, indicating session establishment success or failure.

Entities:
- SessionSetupResType
- v2gci_ct:V2GResponseType
- Header
- ResponseCode
- EVSEID

Relations:
- SessionSetupResType extends v2gci_ct:V2GResponseType
- SessionSetupResType includes Header, ResponseCode, and EVSEID

Protocol elements:
- SessionSetupResType
- V2GResponseType
- Header
- ResponseCode
- EVSEID
- message elements

Security observations:
- The inclusion of EVSEID ensures identification of the specific EVSE involved in the session setup process.

Attack surface hints:
- Potential tampering with ResponseCode could mislead the EVCC about session status.
- Manipulation of EVSEID might lead to impersonation attacks.

Protocol relevance:
- This schema is essential for the correct implementation of the SessionSetupRes message in ISO 15118-20.
- Understanding this structure aids in parsing and validating responses during session setup.

Visible text:
- SessionSetupResType
- v2gci_ct:V2GResponseType (extension)
- Header
- ResponseCode
- EVSEID
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 37 — Schema diagram - SessionSetupRes</div>


The elements of this message are used according to Table 33.

<div style="text-align: center;">Table 33 — Semantics and type definition for SessionSetupRes</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr></table>

Copied with the permission of ANSI on behalf of ISO in connection with USDOT National Electric Vehicle Infrastructure (NEVI) Formula Program. Copying not permitted. ©ISO. All rights reserved.