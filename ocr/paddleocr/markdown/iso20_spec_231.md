
<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVInChargePosition</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:boolean</td><td style='text-align: center; word-wrap: break-word;'>Option in case of positioning supported:Indicates whether the EV is positioned within allowed tolerances to ACDP.States:• EVNotInChargePosition = 0• EVInChargePosition = 1</td></tr></table>

###### 8.3.4.7.6 ACDP_ConnectReq/Res

####### 8.3.4.7.6.1 ACDP_ConnectReq/Res handling

This message pattern is used to initiate the connecting process of the ACDP.

####### 8.3.4.7.6.2 ACDP_ConnectReq

[V2G20-4006]

The EVCC and the SECC shall implement the message elements as defined in Figure 86 and Table 83.



[IMAGE_DESCRIPTION]
Clause context: 8.3.4.7.6.2 ACDP_ConnectReq
Caption: Figure 86 — Schema diagram - ACDP_ConnectReq | Table 83 — Semantics and type definition for ACDP_ConnectReq
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_239_734_877_880.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of ACDP_ConnectReq message in ISO 15118-20.

Detailed description:
This schema diagram details the composition of the ACDP_ConnectReq message within the ISO 15118-20 protocol. It shows that ACDP_ConnectReq contains two main components: Header and EVElectricalChargingDeviceStatus. This structure is crucial for defining how the EVCC communicates its initial connection request to the SECC during the setup phase of a charging session.

Entities:
- ACDP_ConnectReq
- Header
- EVElectricalChargingDeviceStatus

Relations:
- ACDP_ConnectReq includes Header
- ACDP_ConnectReq includes EVElectricalChargingDeviceStatus

Protocol elements:
- ACDP_ConnectReqType
- V2GTP
- EVCC
- SECC
- message elements

Security observations:
- The Header likely contains critical metadata for authentication and integrity checks.
- EVElectricalChargingDeviceStatus may include sensitive information about the EV's charging status that needs protection.

Attack surface hints:
- Potential tampering with the Header could disrupt message integrity.
- Manipulation of EVElectricalChargingDeviceStatus might lead to incorrect charging behavior.

Protocol relevance:
- This figure is essential for understanding the initial handshake process in ISO 15118-20.
- It clarifies the required message elements for establishing a secure and reliable connection between EVCC and SECC.

Visible text:
- ACDP_ConnectReq
- ACDP_ConnectReqType
- Header
- EVElectricalChargingDeviceStatus
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 86 — Schema diagram - ACDP_ConnectReq</div>


The elements of this message are used according to Table 83.

<div style="text-align: center;">Table 83 — Semantics and type definition for ACDP_ConnectReq</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTyperefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVElectricalChargingDeviceStatus</td><td style='text-align: center; word-wrap: break-word;'>simpleType:electricalChargingDeviceStatusTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>This element provides the information if the conductive connection between the EV and EVSE is in state &quot;connected&quot; (CP State = B, C or D) or &quot;disconnected&quot; (CP State = A).</td></tr></table>

####### 8.3.4.7.6.3 ACDP_ConnectRes

## [V2G20-4007]

The EVCC and the SECC shall implement the message elements as defined in Figure 87 and Table 84.