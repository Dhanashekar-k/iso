
<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEMechanicalChargingDeviceStatus</td><td style='text-align: center; word-wrap: break-word;'>simpleType: mechanicalChargingDeviceStatusType refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>This element provides the information if the ACDP status of the EVSE is in home, or end position or if it is in a moving state.</td></tr></table>

###### 8.3.4.7.7 ACDP_DisconnectReq/Res

####### 8.3.4.7.7.1 ACDP_DisconnectReq

[V2G20-4008] The EVCC and the SECC shall implement the message elements as defined in Figure 88 and

Table 85.

[IMAGE_DESCRIPTION]
Clause context: 8.3.4.7.7.1 ACDP_DisconnectReq
Caption: Figure 88 — Schema diagram - ACDP_DisconnectReq | Table 85 — Semantics and type definition for ACDP_DisconnectReq
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_228_637_889_787.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of ACDP_DisconnectReq message structure within ISO 15118-20, showing its relationship to ACDP_ConnectReqType.

Detailed description:
The diagram illustrates the schema structure of the ACDP_DisconnectReq message, which is part of the ISO 15118-20 protocol. It shows that ACDP_DisconnectReq inherits from ACDP_ConnectReqType, indicating shared message elements. The ACDP_ConnectReqType includes a Header and EVElectricalChargingDeviceStatus components, suggesting these are also relevant for ACDP_DisconnectReq. This schema helps define the message format required for EVCC and SECC implementations during the disconnect request process.

Entities:
- ACDP_DisconnectReq
- ACDP_ConnectReqType
- Header
- EVElectricalChargingDeviceStatus

Relations:
- ACDP_DisconnectReq inherits from ACDP_ConnectReqType
- ACDP_ConnectReqType contains Header and EVElectricalChargingDeviceStatus

Protocol elements:
- ACDP_DisconnectReq
- ACDP_ConnectReqType
- Header
- EVElectricalChargingDeviceStatus
- message inheritance

Security observations:
- The inheritance from ACDP_ConnectReqType implies shared security properties, such as header integrity checks.
- EVElectricalChargingDeviceStatus may contain sensitive operational data requiring protection.

Attack surface hints:
- Potential vulnerabilities in the Header component could affect both connect and disconnect requests.
- Improper handling of EVElectricalChargingDeviceStatus might expose device status to unauthorized access.

Protocol relevance:
- This schema is crucial for defining the correct message format for ACDP_DisconnectReq, ensuring interoperability between EVCC and SECC.
- Understanding the inheritance from ACDP_ConnectReqType aids in implementing consistent message structures across related requests.

Visible text:
- ACDP_DisconnectReq
- ACDP_ConnectReqType
- Header
- EVElectricalChargingDeviceStatus
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 88 — Schema diagram - ACDP_DisconnectReq</div>


The elements of this message are used according to Table 85.

<div style="text-align: center;">Table 85 — Semantics and type definition for ACDP_DisconnectReq</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTyperefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVElectricalChargingDeviceStatus</td><td style='text-align: center; word-wrap: break-word;'>simpleType:electricalChargingDeviceStatusTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>This element provides the information if the conductive connection between the EV and EVSE is in state &quot;connected&quot; (CP State = B, C or D) or &quot;disconnected&quot; (CP State = A).</td></tr></table>

####### 8.3.4.7.7.2 ACDP_DisconnectRes

The EVCC and the SECC shall implement the message elements as defined in Figure 89 and Table 86.