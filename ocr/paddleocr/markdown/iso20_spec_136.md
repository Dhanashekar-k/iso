[V2G20-2133] The namespaces "urn:iso:std:iso:15118:-20:CommonMessages" and "urn:iso:std:iso:15118:-20:CommonTypes" shall never be used in the context of the supportedAppProtocolReq.

[V2G20-171] All additional data elements defined by the respective minor version shall be encoded as schema deviated case by the EXI coder (see also EXI option settings in 7.9.1.3).

[V2G20-172] Usually it is expected that the SECC is able to support the relevant application layer protocols indicated by the EVCC. However when none of the application layer protocols included in the list received from the EVCC is supported by the SECC, the ResponseCode in the response message shall be equal to Failed_NoNegotiation indicating that the protocol negotiation was not successful. In this error scenario the response message shall not include a SchemaID.

[V2G20-173] If no successful protocol negotiation can be achieved the EVCC shall not initialize a communication session.

[V2G20-1837] EVSE that supports basic charging as defined in IEC61851-1 shall revert to basic charging after sending a ResponseCode equal to "Failed_NoNegotiation" in the supportedAppProtocolRes message.

NOTE 2 In the "Failed_NoNegotiation" error case, the V2G session is terminated. It is the responsibility of the EVSE to ensure a clean transition to basic charging. In case the authorization was successfully completed before protocol negotiation was performed (e.g. using EIM), it is up to the EVSE to ensure that transition to basic charging does not require a repeated authorization procedure.

#### 8.2.2 Message definition supportedAppProtocolReq and supportedAppProtocolRes

[V2G20-175] The SECC and EVCC shall implement the message elements as defined in Figure 32.

[IMAGE_DESCRIPTION]
Clause context: 8.2.2 Message definition supportedAppProtocolReq and supportedAppProtocolRes
Caption: Figure 32 — Schema diagram - supportedAppProtocolReq | Figure 33 — Schema diagram - supportedAppProtocolRes
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_170_948_1080_1262.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of supportedAppProtocolReq message in ISO 15118-20.

Detailed description:
This schema diagram details the structure of the supportedAppProtocolReq message used in ISO 15118-20 for EV charging communications. It shows the hierarchical relationship between the supportedAppProtocolReq element, its child AppProtocol element (with cardinality 1..20), and the further breakdown into AppProtocolType attributes including ProtocolNamespace, VersionNumberMajor, VersionNumberMinor, SchemaID, and Priority. This structure defines how application protocols are communicated between the EVCC and SECC during the setup phase.

Entities:
- supportedAppProtocolReq
- AppProtocol
- AppProtocolType

Relations:
- supportedAppProtocolReq contains multiple AppProtocol instances
- AppProtocol has attributes defined under AppProtocolType

Protocol elements:
- supportedAppProtocolReq
- AppProtocol
- ProtocolNamespace
- VersionNumberMajor
- VersionNumberMinor
- SchemaID
- Priority

Security observations:
- The structure ensures clear identification of supported protocols and versions, which is crucial for secure negotiation.
- SchemaID and Priority help in validating and prioritizing protocol compatibility securely.

Attack surface hints:
- Potential tampering with ProtocolNamespace or version numbers could lead to protocol incompatibility issues.
- Manipulation of SchemaID or Priority values might affect the intended protocol selection process.

Protocol relevance:
- This figure is essential for understanding how application protocols are negotiated in ISO 15118-20.
- It provides insight into the message structure required for interoperability between EVCC and SECC.

Visible text:
- supportedAppProtocolReq
- AppProtocol
- AppProtocolType
- ProtocolNamespace
- VersionNumberMajor
- VersionNumberMinor
- SchemaID
- Priority
- 1..20
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 32 — Schema diagram - supportedAppProtocolReq</div>


[V2G20-176] The SECC and EVCC shall implement the message elements as defined in Figure 33.

[IMAGE_DESCRIPTION]
Clause context: 8.2.2 Message definition supportedAppProtocolReq and supportedAppProtocolRes
Caption: Figure 32 — Schema diagram - supportedAppProtocolReq | Figure 33 — Schema diagram - supportedAppProtocolRes
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_352_1401_894_1491.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of the supportedAppProtocolRes message in ISO 15118-20.

Detailed description:
This schema diagram represents the structure of the supportedAppProtocolRes message used in the ISO 15118-20 protocol. It shows the relationship between the supportedAppProtocolRes element and its child elements ResponseCode and SchemalD. This diagram is crucial for understanding how the SECC (Smart Energy Charging Controller) and EVCC (Electric Vehicle Communication Controller) should format their responses during the application protocol negotiation phase.

Entities:
- supportedAppProtocolRes
- ResponseCode
- SchemalD

Relations:
- supportedAppProtocolRes contains ResponseCode
- supportedAppProtocolRes contains SchemalD

Protocol elements:
- supportedAppProtocolRes
- ResponseCode
- SchemalD

Security observations:
- The structure ensures that critical information like the response code and schema ID are properly encapsulated within the message, which is essential for secure communication between the EVCC and SECC.

Attack surface hints:
- Potential tampering with the ResponseCode or SchemalD could disrupt the application protocol negotiation process.

Protocol relevance:
- This figure is essential for developers implementing the ISO 15118-20 standard as it defines the required structure of the supportedAppProtocolRes message.
- Understanding this schema helps ensure correct message formatting, which is vital for successful EV charging session establishment.

Visible text:
- supportedAppProtocolRes
- ResponseCode
- SchemalD
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 33 — Schema diagram - supportedAppProtocolRes</div>
