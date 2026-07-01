####### 8.3.4.8.1.2 VehicleCheckOutReq/Res

######## 8.3.4.8.1.2.1 VehicleCheckOutReq/Res handling

This message is used by the EVCC to inform the SECC about the departure of the EV. The definition of a charging session includes EV departure, so it is necessary for the SECC to know it. This message is applied to parking status services.

NOTE These messages are part of the parking status service.

######## 8.3.4.8.1.2.2 VehicleCheckOutReq

[V2G20-1300] The EVCC and the SECC shall implement the message elements as defined in Table 92 and Figure 96.

[IMAGE_DESCRIPTION]
Clause context: 8.3.4.8.1.2.2 VehicleCheckOutReq
Caption: Figure 96 — Schema diagram - VehicleCheckOutReq | Table 92 — Semantics and type definition for VehicleCheckOutReq
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_326_535_893_744.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of the VehicleCheckOutReq message structure in ISO 15118-20.

Detailed description:
This schema diagram illustrates the structure of the VehicleCheckOutReq message within the ISO 15118-20 standard. It shows how the VehicleCheckOutReqType extends the v2gci_ct:V2GRequestType through an extension mechanism. The diagram includes a Header element and two specific elements: EVCheckOutStatus and CheckOutTime, which are part of the extended request type. This visualization helps in understanding the composition and inheritance of the message elements as per the standard's definitions.

Entities:
- VehicleCheckOutReqType
- v2gci_ct:V2GRequestType
- Header
- EVCheckOutStatus
- CheckOutTime

Relations:
- VehicleCheckOutReqType extends v2gci_ct:V2GRequestType
- Header is a component of VehicleCheckOutReqType
- EVCheckOutStatus is a component of VehicleCheckOutReqType
- CheckOutTime is a component of VehicleCheckOutReqType

Protocol elements:
- VehicleCheckOutReqType
- v2gci_ct:V2GRequestType
- Header
- EVCheckOutStatus
- CheckOutTime
- extension

Security observations:
- The diagram does not directly address security features but implies that the structure of messages is critical for maintaining integrity and preventing tampering during EV charging communications.

Attack surface hints:
- Potential vulnerabilities could arise if the structure of VehicleCheckOutReq is not properly validated, allowing for malformed requests that could disrupt the charging process.

Protocol relevance:
- Understanding the structure of VehicleCheckOutReq is crucial for implementing correct message handling between the EVCC and SECC.
- The extension mechanism shown is fundamental for adding specific functionalities while maintaining compatibility with the base V2GRequestType.

Visible text:
- VehicleCheckOutReqType
- v2gci_ct:V2GRequestType (extension)
- Header
- EVCheckOutStatus
- CheckOutTime
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 96 — Schema diagram - VehicleCheckOutReq</div>


The elements of this message are used according to Table 92.

<div style="text-align: center;">Table 92 — Semantics and type definition for VehicleCheckOutReq</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTyperefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVCheckOutStatus</td><td style='text-align: center; word-wrap: break-word;'>simpleType:EVCheckOutStatusTypeenumerationrefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Set &quot;check out&quot;, &quot;processing&quot; or &quot;completed&quot;This element is used to inform to the SECC the CheckOut status.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>CheckOutTime</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:unsignedLong</td><td style='text-align: center; word-wrap: break-word;'>This element is used to inform to the SECC about the planned/estimated/expected departure time of the EV expressed as an absolute time stamp in SECC Time [in seconds].</td></tr></table>

######## 8.3.4.8.1.2.3 VehicleCheckOutRes

[V2G20-1301] The EVCC and the SECC shall implement the message elements as defined in Table 93 and Figure 97.