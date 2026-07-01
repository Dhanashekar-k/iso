NOTE 1 During TLS session setup, the EVCC can determine that the received certificate chain is linked to a PE private root CA certificate. In that case, the received certificate is a PE certificate and the EVCC is connected to a private SECC in a private environment.

NOTE 2 Similarly, the EVCC can determine if the OCSP responses were received for all the certificates in the PE certificate chain.

[V2G20-1063] In case of PnC, the EVCC shall sign the PnC_AReqAuthorizationMode element using the private key associated with the contract certificate.

####### 8.3.4.3.3.2 AuthorizationRes

Finally, in case of PnC, the SECC verifies the challenge signature (and the certificate with its chain if not done before) and sends the corresponding authorization response message.

In case of EIM, the authorization response message is sent based on external inputs and/or SECC setup/configuration.

[V2G20-1257] The EVCC and the SECC shall implement the message elements as defined in Table 37 and Figure 41.

[IMAGE_DESCRIPTION]
Clause context: 8.3.4.3.3.2 AuthorizationRes
Caption: Figure 41 — Schema diagram - AuthorizationRes | Table 37 — Semantics and type definition for AuthorizationRes
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_332_686_875_896.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of the AuthorizationResType message within the ISO 15118-20 protocol, showing its relationship to V2GResponseType and its constituent elements.

Detailed description:
The diagram illustrates the schema structure of the AuthorizationResType message, which is an extension of the v2gci_ct:V2GResponseType. It includes a Header, ResponseCode, and EVSEProcessing elements. This schema is crucial for defining the format and content of the authorization response message exchanged between the EVCC and SECC during the authorization process in ISO 15118-20.

Entities:
- AuthorizationResType
- v2gci_ct:V2GResponseType
- Header
- ResponseCode
- EVSEProcessing

Relations:
- AuthorizationResType extends v2gci_ct:V2GResponseType
- AuthorizationResType contains Header, ResponseCode, and EVSEProcessing

Protocol elements:
- AuthorizationResType
- V2GResponseType
- Header
- ResponseCode
- EVSEProcessing
- message elements

Security observations:
- The schema ensures consistent formatting of the authorization response, which is critical for secure message exchange.
- The inclusion of ResponseCode allows for clear indication of success or failure, aiding in error handling and security monitoring.

Attack surface hints:
- Potential tampering with the ResponseCode could mislead the EVCC about the authorization status.
- Manipulation of the EVSEProcessing element might affect the processing logic at the EVSE side.

Protocol relevance:
- This schema is essential for the correct implementation of the authorization response message as per ISO 15118-20.
- Understanding this structure helps in validating the integrity and correctness of the authorization process.

Visible text:
- AuthorizationResType
- v2gci_ct:V2GResponseType (extension)
- Header
- ResponseCode
- EVSEProcessing
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 41 — Schema diagram - AuthorizationRes</div>


The elements of this message are used according to Table 37.

<div style="text-align: center;">Table 37 — Semantics and type definition for AuthorizationRes</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTypeRefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ResponseCode</td><td style='text-align: center; word-wrap: break-word;'>simpleType:responseCodeTypeenumerationrefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>ResponseCode indicating the acknowledgment status of any of the V2G messages received by the SECC.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEProcessing</td><td style='text-align: center; word-wrap: break-word;'>simpleType:processingTypeenumerationrefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Parameter indicating that the EVSE has finished the processing that was initiated after the AuthorizationReq or if the EVSE is still processing at the time, the response message was sent.</td></tr></table>