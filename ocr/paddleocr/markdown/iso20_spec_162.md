
<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTypeRefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ServiceID</td><td style='text-align: center; word-wrap: break-word;'>simpleType:serviceIDTypexs:unsignedShort</td><td style='text-align: center; word-wrap: break-word;'>This element identifies a service which has been offered by the SECC in the ServiceDiscoveryRes message for which additional information are needed.</td></tr></table>

####### 8.3.4.3.5.2 ServiceDetailRes

After receiving the ServiceDetailReq message of an EVCC the SECC sends the ServiceDetailRes message and provides details about services.

[V2G20-1251] The EVCC and the SECC shall implement the message elements as defined in Table 41 and Figure 45.

[IMAGE_DESCRIPTION]
Clause context: 8.3.4.3.5.2 ServiceDetailRes
Caption: Figure 45 — Schema diagram - ServiceDetailRes | Table 41 — Semantics and type definition for ServiceDetailRes
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_334_645_900_900.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of ServiceDetailResType extending V2GResponseType, showing its structure and components relevant to ISO 15118-20.

Detailed description:
This schema diagram illustrates the structure of ServiceDetailResType, which extends v2gci_ct:V2GResponseType. It includes a Header and ResponseCode inherited from V2GResponseType, along with additional elements ServiceID and ServiceParameterList specific to ServiceDetailResType. This visualization supports the understanding of how the ServiceDetailRes message is constructed and transmitted between EVCC and SECC during service detail negotiation.

Entities:
- ServiceDetailResType
- v2gci_ct:V2GResponseType
- Header
- ResponseCode
- ServiceID
- ServiceParameterList

Relations:
- ServiceDetailResType extends v2gci_ct:V2GResponseType
- Header and ResponseCode are part of V2GResponseType
- ServiceID and ServiceParameterList are specific to ServiceDetailResType

Protocol elements:
- ServiceDetailResType
- V2GResponseType
- Header
- ResponseCode
- ServiceID
- ServiceParameterList
- message extension

Security observations:
- The diagram does not explicitly show security mechanisms but implies that ServiceDetailRes should be protected as part of the broader V2G message flow, potentially involving TLS encryption.

Attack surface hints:
- Potential vulnerabilities could arise if ServiceID or ServiceParameterList are not properly validated, leading to injection attacks or service misuse.

Protocol relevance:
- This figure is crucial for understanding the composition of the ServiceDetailRes message, which is essential for service negotiation between EVCC and SECC.
- It clarifies the inheritance relationship within the ISO 15118-20 message types, aiding in correct implementation.

Visible text:
- ServiceDetailResType
- v2gci_ct:V2GResponseType (extension)
- Header
- ResponseCode
- ServiceID
- ServiceParameterList
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 45 — Schema diagram - ServiceDetailRes</div>


The elements of this message are used according to Table 41.

<div style="text-align: center;">Table 41 — Semantics and type definition for ServiceDetailRes</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTypeRefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ResponseCode</td><td style='text-align: center; word-wrap: break-word;'>simpleType:responseCodeTypeenumerationrefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>ResponseCode indicating the acknowledgment status of any of the V2G messages received by the SECC in the ServiceDiscoveryRes message and for which additional information has been requested by the EVCC.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ServiceID</td><td style='text-align: center; word-wrap: break-word;'>simpleType:serviceIDTypeunsignedShortrefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>This element identifies a service which has been offered by the SECC in the ServiceDiscoveryRes message.</td></tr></table>