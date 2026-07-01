[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 94 — Schema diagram - VehicleCheckInReq | Table 90 — Semantics and type definition for VehicleCheckInReq
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_333_170_873_526.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of the VehicleCheckInReqType message structure within ISO 15118-20.

Detailed description:
This schema diagram illustrates the structure of the VehicleCheckInReqType message, which extends the v2gci_ct:V2GRequestType. It includes a Header component and several nested elements such as EVCheckInStatus, ParkingMethod, VehicleFrame, DeviceOffset, and VehicleTravel. This structure is crucial for defining how an EVCC communicates its check-in status and related parameters to the SECC during the initial stages of a charging session.

Entities:
- VehicleCheckInReqType
- v2gci_ct:V2GRequestType
- Header
- EVCheckInStatus
- ParkingMethod
- VehicleFrame
- DeviceOffset
- VehicleTravel

Relations:
- VehicleCheckInReqType extends v2gci_ct:V2GRequestType
- VehicleCheckInReqType contains Header
- VehicleCheckInReqType contains nested elements including EVCheckInStatus, ParkingMethod, VehicleFrame, DeviceOffset, and VehicleTravel

Protocol elements:
- VehicleCheckInReqType
- v2gci_ct:V2GRequestType
- Header
- EVCheckInStatus
- ParkingMethod
- VehicleFrame
- DeviceOffset
- VehicleTravel

Security observations:
- The structure ensures that critical information about the EV's check-in status and physical attributes is communicated securely as part of the V2GRequestType framework.
- The use of a defined schema helps prevent data tampering and ensures integrity during transmission.

Attack surface hints:
- Potential vulnerabilities could arise if the message structure is not validated properly, allowing for malformed messages that could disrupt the charging process.
- External components interacting with the message structure should be carefully authenticated to maintain trust boundaries.

Protocol relevance:
- Understanding this message structure is essential for implementing correct EVCC-to-SECC communication during the check-in phase.
- The schema ensures consistency and interoperability between different EV charging systems adhering to ISO 15118-20.

Visible text:
- VehicleCheckInReqType
- v2gci_ct:V2GRequestType (extension)
- Header
- EVCheckInStatus
- ParkingMethod
- VehicleFrame
- DeviceOffset
- VehicleTravel
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 94 — Schema diagram - VehicleCheckInReq</div>


The elements of this message are used according to Table 90.

<div style="text-align: center;">Table 90 — Semantics and type definition for VehicleCheckInReq</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType: MessageHeaderType refer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVCheckInStatus</td><td style='text-align: center; word-wrap: break-word;'>simpleType: EVCheckInStatusType enumeration refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Set &quot;check in&quot;, &quot;processing&quot; or &quot;completed&quot; This element is used to inform to the SECC the check in status.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ParkingMethod</td><td style='text-align: center; word-wrap: break-word;'>simpleType: parkingMethodType enumeration refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Set &quot;auto parking&quot; or &quot;manual&quot; This element is used to inform to the SECC the parking method.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>VehicleFrame</td><td style='text-align: center; word-wrap: break-word;'>simpleType: xs:short</td><td style='text-align: center; word-wrap: break-word;'>Optional: This element provides the information about 2 dimensional EV enveloping square, given by (VehicleWidth, VehicleLength).</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>DeviceOffset</td><td style='text-align: center; word-wrap: break-word;'>simpleType: xs:short</td><td style='text-align: center; word-wrap: break-word;'>Optional: This element provides information of EV WPT device offset from EV frame, given by (OffsetWidth, OffsetLength).</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>VehicleTravel</td><td style='text-align: center; word-wrap: break-word;'>simpleType: xs:short</td><td style='text-align: center; word-wrap: break-word;'>Optional: This element provides the distance information between WPT parking device and EV device measured by EV, given by (TravelX, TravelY).</td></tr></table>

Actually, positioning control in parking only requires information about device locations, such as "DeviceOffset" and "DeviceLocation" (see 8.3.4.8.1.1.3). The information about parking lot and EV outline,