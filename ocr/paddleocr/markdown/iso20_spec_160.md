[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 42 — Schema diagram - ServiceDiscoveryReq | Table 38 — Semantics and type definition for ServiceDiscoveryReq
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_325_171_903_333.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of ServiceDiscoveryReqType showing its relationship with V2GRequestType and its components.

Detailed description:
This schema diagram illustrates the structure of the ServiceDiscoveryReqType within the ISO 15118-20 protocol. It shows that ServiceDiscoveryReqType extends v2gci_ct:V2GRequestType, indicating inheritance of common request attributes. The diagram highlights two main components: Header and SupportedServiceIDs, which are integral parts of the ServiceDiscoveryReq message. This visualization aids in understanding how the ServiceDiscoveryReqType is composed and how it fits into the broader V2GRequestType hierarchy.

Entities:
- ServiceDiscoveryReqType
- v2gci_ct:V2GRequestType
- Header
- SupportedServiceIDs

Relations:
- ServiceDiscoveryReqType extends v2gci_ct:V2GRequestType
- ServiceDiscoveryReqType contains Header
- ServiceDiscoveryReqType contains SupportedServiceIDs

Protocol elements:
- ServiceDiscoveryReqType
- V2GRequestType
- Header
- SupportedServiceIDs
- extension

Security observations:
- The extension of V2GRequestType suggests adherence to a standardized request format, potentially enhancing interoperability and security through consistent message structuring.

Attack surface hints:
- Potential vulnerabilities may arise if the SupportedServiceIDs are not properly validated, allowing for service discovery manipulation.

Protocol relevance:
- Understanding the composition of ServiceDiscoveryReqType is crucial for implementing correct service discovery mechanisms in EV charging communications.
- The extension from V2GRequestType ensures that ServiceDiscoveryReq adheres to the overarching request structure defined in ISO 15118-20.

Visible text:
- ServiceDiscoveryReqType
- v2gci_ct:V2GRequestType (extension)
- Header
- SupportedServiceIDs
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 42 — Schema diagram - ServiceDiscoveryReq</div>


The elements of this message are used according to Table 38.

<div style="text-align: center;">Table 38 — Semantics and type definition for ServiceDiscoveryReq</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTypeRefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>SupportedServiceIDs</td><td style='text-align: center; word-wrap: break-word;'>complexType:ServiceIDListTyperefer to 8.3.5.3.29</td><td style='text-align: center; word-wrap: break-word;'>Optional:A list that contains all ServiceIDs that the EV supports.This list can be used to filter the services that the EVSE will offer in the ServiceDiscoveryRes.When omitted, the EVCC intends to receive all provided services by SECC in ServiceDiscoveryRes message</td></tr></table>

####### 8.3.4.3.4.3 ServiceDiscoveryRes

After receiving the ServiceDiscoveryReq message of the EVCC the SECC sends the ServiceDiscoveryRes message. It includes a list of all services available at the SECC.

[V2G20-1249]

The EVCC and the SECC shall implement the message elements as defined in Table 39 and Figure 43.



[IMAGE_DESCRIPTION]
Clause context: 8.3.4.3.4.3 ServiceDiscoveryRes
Caption: Figure 43 — Schema diagram - ServiceDiscoveryRes | Table 39 — Semantics and type definition for ServiceDiscoveryRes
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_282_1039_953_1344.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of the ServiceDiscoveryRes message in ISO 15118-20.

Detailed description:
This schema diagram details the composition of the ServiceDiscoveryRes message sent from the SECC to the EVCC. It shows the hierarchical structure starting with ServiceDiscoveryResType, which extends v2gci_ct:V2GResponseType. Key elements include Header, ResponseCode, ServiceRenegotiationSupported, EnergyTransferServiceList, and VASList. This diagram visually represents how these elements are organized within the message, crucial for implementing the message as per ISO 15118-20 specifications.

Entities:
- ServiceDiscoveryResType
- v2gci_ct:V2GResponseType
- Header
- ResponseCode
- ServiceRenegotiationSupported
- EnergyTransferServiceList
- VASList

Relations:
- ServiceDiscoveryResType extends v2gci_ct:V2GResponseType
- Header and ResponseCode are part of v2gci_ct:V2GResponseType
- ServiceRenegotiationSupported, EnergyTransferServiceList, and VASList are children of ServiceDiscoveryResType

Protocol elements:
- ServiceDiscoveryRes
- EVCC
- SECC
- Message structure
- Message extension
- Service list
- VAS (Value Added Services) list

Security observations:
- The diagram does not explicitly show security mechanisms but implies the need for secure transmission of service discovery information.
- Elements like ServiceRenegotiationSupported may have security implications for dynamic service changes.

Attack surface hints:
- Potential interception or tampering of ServiceDiscoveryRes message could lead to service misrepresentation.
- VASList could be a target for attacks if not properly secured.

Protocol relevance:
- Understanding this diagram is essential for correctly implementing the ServiceDiscoveryRes message in EV charging systems.
- It clarifies the relationship between different message components required for successful service discovery in ISO 15118-20.

Visible text:
- ServiceDiscoveryResType
- v2gci_ct:V2GResponseType
- Header
- ResponseCode
- ServiceRenegotiationSupported
- EnergyTransferServiceList
- VASList
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 43 — Schema diagram - ServiceDiscoveryRes</div>


The elements of this message are used according to Table 39.

<div style="text-align: center;">Table 39 — Semantics and type definition for ServiceDiscoveryRes</div>
