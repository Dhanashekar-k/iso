## Figure 84— Schema diagram ACDP_VehiclePositioningReq

The elements of this message are used according to Table 81.

<div style="text-align: center;">Table 81 — Semantics and type definition for ACDP_VehiclePositioningReq</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTypeRefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMobilityStatus</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:boolean</td><td style='text-align: center; word-wrap: break-word;'>— EV is mobilized = 0— EV is immobilized = 1</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVPositioningSupport</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:boolean</td><td style='text-align: center; word-wrap: break-word;'>Indicates whether positioning is supported by the EV.— No EV Position Support = 0— EV Position Support = 1</td></tr></table>

####### 8.3.4.7.5.3 ACDP_VehiclePositioningRes

[V2G20-4005] The EVCC and the SECC shall implement the message elements as defined in Figure 85 and Table 82.

[IMAGE_DESCRIPTION]
Clause context: 8.3.4.7.5.3 ACDP_VehiclePositioningRes
Caption: Table 81 — Semantics and type definition for ACDP_VehiclePositioningReq | Figure 85—Schema diagram ACDP_VehiclePositioningRes
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_207_843_892_1342.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of ACDP_VehiclePositioningResType within the ISO 15118-20 protocol.

Detailed description:
This schema diagram details the composition of the ACDP_VehiclePositioningResType message, which is an extension of v2gci_ct:V2GResponseType. It includes a Header and ResponseCode at the top level, followed by several nested elements related to EV positioning and processing status. This structure is crucial for defining how the SECC communicates the results of vehicle positioning requests back to the EVCC during the charging session setup phase.

Entities:
- ACDP_VehiclePositioningResType
- v2gci_ct:V2GResponseType
- Header
- ResponseCode
- EVSEProcessing
- EVSEPositioningSupport
- EVRelativeXDeviation
- EVRelativeYDeviation
- ContactWindowXc
- ContactWindowYc
- EVInChargePosition

Relations:
- ACDP_VehiclePositioningResType extends v2gci_ct:V2GResponseType
- Header and ResponseCode are direct children of v2gci_ct:V2GResponseType
- EVSEProcessing, EVSEPositioningSupport, and other positioning-related elements are nested under ACDP_VehiclePositioningResType

Protocol elements:
- ACDP_VehiclePositioningResType
- v2gci_ct:V2GResponseType
- Header
- ResponseCode
- EVSEProcessing
- EVSEPositioningSupport
- EVRelativeXDeviation
- EVRelativeYDeviation
- ContactWindowXc
- ContactWindowYc
- EVInChargePosition

Security observations:
- The schema does not directly indicate security mechanisms but implies the need for secure transmission of positioning data between EVCC and SECC.

Attack surface hints:
- Potential tampering with positioning data could disrupt charging operations.
- Injection attacks targeting the message structure could lead to incorrect processing.

Protocol relevance:
- This figure is essential for understanding the data structure of the ACDP_VehiclePositioningRes message, which is critical for aligning the EV's position with the charging infrastructure.
- It provides insight into the information exchanged between the EVCC and SECC regarding the EV's positioning relative to the charging point.

Visible text:
- ACDP_VehiclePositioningResType
- v2gci_ct:V2GResponseType (extension)
- Header
- ResponseCode
- EVSEProcessing
- EVSEPositioningSupport
- EVRelativeXDeviation
- EVRelativeYDeviation
- ContactWindowXc
- ContactWindowYc
- EVInChargePosition
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 85—Schema diagram ACDP_VehiclePositioningRes</div>


The elements of this message are used according to Table 82.