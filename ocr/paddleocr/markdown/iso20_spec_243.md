such as "VehicleFrame" and "ParkingSpace" will have a chance to be applied to the EV geometry and direction check within a parking lot in some cases.

######## 8.3.4.8.1.1.3 VehicleCheckInRes

[V2G20-1299] The EVCC and the SECC shall implement the message elements as defined in Table 91 and Figure 95.

[IMAGE_DESCRIPTION]
Clause context: 8.3.4.8.1.1.3 VehicleCheckInRes
Caption: Figure 95 — Schema diagram - VehicleCheckInRes | Table 91 — Semantics and type definition for VehicleCheckInRes
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_261_375_811_676.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of VehicleCheckInResType within the ISO 15118-20 protocol.

Detailed description:
This schema diagram details the composition of the VehicleCheckInResType message, which is part of the ISO 15118-20 standard. It shows how VehicleCheckInResType extends v2gci_ct:V2GResponseType, including mandatory elements like Header and ResponseCode. Additional optional elements such as ParkingSpace, DeviceLocation, and TargetDistance are also depicted, providing insight into the message's structure for EVCC and SECC implementations.

Entities:
- VehicleCheckInResType
- v2gci_ct:V2GResponseType
- Header
- ResponseCode
- ParkingSpace
- DeviceLocation
- TargetDistance

Relations:
- VehicleCheckInResType extends v2gci_ct:V2GResponseType
- Header and ResponseCode are mandatory components of VehicleCheckInResType
- ParkingSpace, DeviceLocation, and TargetDistance are optional components of VehicleCheckInResType

Protocol elements:
- VehicleCheckInResType
- v2gci_ct:V2GResponseType
- Header
- ResponseCode
- ParkingSpace
- DeviceLocation
- TargetDistance

Security observations:
- The inclusion of optional elements like ParkingSpace and DeviceLocation may introduce additional data exposure risks if not properly secured.
- The structure ensures that critical elements like Header and ResponseCode are always present, maintaining core protocol integrity.

Attack surface hints:
- Potential vulnerabilities could arise from improper validation of optional elements like ParkingSpace and DeviceLocation.
- External systems interacting with these elements should be considered as part of the trust boundary.

Protocol relevance:
- Understanding the structure of VehicleCheckInResType is crucial for correct implementation of message exchanges between EVCC and SECC.
- The diagram clarifies the mandatory and optional components, aiding in compliance with ISO 15118-20 requirements.

Visible text:
- VehicleCheckInResType
- v2gci_ct:V2GResponseType (extension)
- Header
- ResponseCode
- ParkingSpace
- DeviceLocation
- TargetDistance
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 95 — Schema diagram - VehicleCheckInRes</div>


The elements of this message are used according to Table 91.

<div style="text-align: center;">Table 91 — Semantics and type definition for VehicleCheckInRes</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType: MessageHeaderType refer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ResponseCode</td><td style='text-align: center; word-wrap: break-word;'>simpleType: responseCodeType enumeration refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>ResponseCode indicating the acknowledgment status of any of the V2G messages received by the SECC.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ParkingSpace</td><td style='text-align: center; word-wrap: break-word;'>simpleType: xs:short</td><td style='text-align: center; word-wrap: break-word;'>Optional: This element provides the information about 2 dimensional parking space, given by (ParkingWidth, ParkingLength).</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>DeviceLocation</td><td style='text-align: center; word-wrap: break-word;'>simpleType: xs:short</td><td style='text-align: center; word-wrap: break-word;'>Optional: This element provides information of parking WPT device location in parking space, given by (LocationWidth, LocationLength).</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>TargetDistance</td><td style='text-align: center; word-wrap: break-word;'>simpleType: xs:short</td><td style='text-align: center; word-wrap: break-word;'>Optional: This element provides the distance information between WPT parking device and EV device measured by EVSE, given by (DistanceX, DistanceY).</td></tr></table>