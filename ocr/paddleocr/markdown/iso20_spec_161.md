
<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType: MessageHeaderType Refer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ResponseCode</td><td style='text-align: center; word-wrap: break-word;'>simpleType: responseCodeType enumeration refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>ResponseCode indicating the acknowledgment status of any of the V2G messages received by the SECC.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ServiceRenegotiationSupported</td><td style='text-align: center; word-wrap: break-word;'>simpleType: xs:boolean</td><td style='text-align: center; word-wrap: break-word;'>If set to &quot;True&quot; the SECC is capable of ServiceRenegotiation as specified in this document. If set to &quot;FALSE&quot; the SECC is not capable of ServiceRenegotiation. The value of this parameter is valid throughout the service session.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EnergyTransferServiceList</td><td style='text-align: center; word-wrap: break-word;'>complexType: ServiceListType refer to 8.3.5.3.2</td><td style='text-align: center; word-wrap: break-word;'>Available energy transfer and BPT services supported by the EVSE.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>VASList</td><td style='text-align: center; word-wrap: break-word;'>complexType: ServiceListType refer to 8.3.5.3.2</td><td style='text-align: center; word-wrap: break-word;'>Optional: A list containing information on all other services than energy transfer services offered by the EVSE. The returned service list is a filtered list based on the SupportedServiceIDs indicated in the ServiceDiscoveryReq message. The number of service elements is limited to eight.</td></tr></table>

###### 8.3.4.3.5 ServiceDetailReq/Res

####### 8.3.4.3.5.1 ServiceDetailReq

By sending the ServiceDetailReq message the EVCC requests the SECC to send specific additional information about services offered by the EVSE.

V2G20-1250] The EVCC and the SECC shall implement the message elements as defined in Table 40 and Figure 44.

[IMAGE_DESCRIPTION]
Clause context: 8.3.4.3.5.1 ServiceDetailReq
Caption: Figure 44 — Schema diagram - ServiceDetailReq
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_270_1250_799_1411.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of the ServiceDetailReqType message in ISO 15118-20, showing its relationship with V2GRequestType and its components.

Detailed description:
The diagram illustrates the schema structure of the ServiceDetailReqType message within the ISO 15118-20 standard. It shows that ServiceDetailReqType extends v2gci_ct:V2GRequestType, indicating it inherits properties from the base request type. The ServiceDetailReqType includes a Header component and a ServiceID component, which are essential for specifying the service details requested by the EVCC from the SECC during the EV charging process. This schema helps define the message format required for requesting specific service information from the EVSE.

Entities:
- ServiceDetailReqType
- v2gci_ct:V2GRequestType
- Header
- ServiceID

Relations:
- ServiceDetailReqType extends v2gci_ct:V2GRequestType
- ServiceDetailReqType contains Header
- ServiceDetailReqType contains ServiceID

Protocol elements:
- ServiceDetailReqType
- V2GRequestType
- Header
- ServiceID
- message inheritance
- message components

Security observations:
- The extension of V2GRequestType ensures consistent message formatting and security practices across different request types.
- The inclusion of a Header component likely supports necessary metadata for secure message exchange.

Attack surface hints:
- Potential vulnerabilities may arise if the ServiceID is not properly validated, allowing for unauthorized service requests.
- Inheritance from V2GRequestType implies reliance on its security mechanisms, which should be scrutinized.

Protocol relevance:
- This schema is crucial for defining the correct format of the ServiceDetailReq message, ensuring interoperability between EVCC and SECC.
- Understanding this structure aids in implementing the message correctly as per ISO 15118-20 requirements.

Visible text:
- ServiceDetailReqType
- v2gci_ct:V2GRequestType (extension)
- Header
- ServiceID
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 44 — Schema diagram - ServiceDetailReq</div>


The element of this message is used according to Table 40.

## Table 40 — Semantics and type definition for ServiceDetailReq

Copied with the permission of ANSI on behalf of ISO in connection with USDOT National Electric Vehicle Infrastructure (NEVI) Formula Program. Copying not permitted. ©ISO. All rights reserved.