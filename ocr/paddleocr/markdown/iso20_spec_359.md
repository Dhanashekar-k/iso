<div style="text-align: center;">Table 190 — Semantics and type definition for WPT_TxRxSpecDataType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>TxRxIdentifier</td><td style='text-align: center; word-wrap: break-word;'>simpleType:numericIDTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Identifier of the transmitter/receiver</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>TxRxPosition</td><td style='text-align: center; word-wrap: break-word;'>complexType:WPT_CoordinateXYZTyperefer to 8.3.5.6.4.5</td><td style='text-align: center; word-wrap: break-word;'>x,y,z coordinates of the transmitter/receiver given in EV coordinates relative to the center of the secondary device or rather the primary device given in mm</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>TxRxOrientation</td><td style='text-align: center; word-wrap: break-word;'>complexType:WPT_CoordinateXYZTyperefer to 8.3.5.6.4.5</td><td style='text-align: center; word-wrap: break-word;'>x,y,z,unit vector given the direction of measurement. If no direction is applicable, all three values are set to zero.</td></tr></table>

8.3.5.6.4.5 WPT_CoordinateXYZType

[V2G20-5111] The EVCC and the SECC shall implement this type as defined in Figure 200 and Table 191.

[IMAGE_DESCRIPTION]
Clause context:
Caption: Table 190 — Semantics and type definition for WPT_TxRxSpecDataType | Figure 200 — Schema diagram - WPT_CoordinateXYZType | Table 191 — Semantics and type definition for WPT_CoordinateXYZType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_333_756_787_892.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of WPT_CoordinateXYZType showing its relationship with Coord_X, Coord_Y, and Coord_Z.

Detailed description:
The diagram illustrates the schema structure of WPT_CoordinateXYZType, which is composed of three coordinate components: Coord_X, Coord_Y, and Coord_Z. This type is essential for defining spatial coordinates within the ISO 15118-20 standard, particularly in wireless power transfer (WPT) contexts. The relationship between WPT_CoordinateXYZType and its constituent coordinates is depicted through a composition link, indicating that each instance of WPT_CoordinateXYZType contains instances of Coord_X, Coord_Y, and Coord_Z.

Entities:
- WPT_CoordinateXYZType
- Coord_X
- Coord_Y
- Coord_Z

Relations:
- WPT_CoordinateXYZType contains Coord_X
- WPT_CoordinateXYZType contains Coord_Y
- WPT_CoordinateXYZType contains Coord_Z

Protocol elements:
- WPT_CoordinateXYZType
- Coord_X
- Coord_Y
- Coord_Z

Security observations:
- No direct security elements are depicted, but the integrity of WPT_CoordinateXYZType is crucial for accurate spatial data transmission in EV charging protocols.

Attack surface hints:
- Potential tampering with coordinate values could disrupt positioning accuracy in WPT scenarios.

Protocol relevance:
- This figure is critical for understanding how spatial coordinates are structured and transmitted in ISO 15118-20 WPT applications.
- Proper implementation of WPT_CoordinateXYZType ensures accurate alignment and operation of wireless charging systems.

Visible text:
- WPT_CoordinateXYZType
- Coord_X
- Coord_Y
- Coord_Z
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 200 — Schema diagram - WPT_CoordinateXYZType</div>


The elements of this message are used according to Table 191.

<div style="text-align: center;">Table 191 — Semantics and type definition for WPT_CoordinateXYZType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Coord_X</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:short</td><td style='text-align: center; word-wrap: break-word;'>X value in the related coordinate system</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Coord_Y</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:short</td><td style='text-align: center; word-wrap: break-word;'>Y value in the related coordinate system</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Coord_Z</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:short</td><td style='text-align: center; word-wrap: break-word;'>Z value in the related coordinate system</td></tr></table>

####### 8.3.5.6.4.6 WPT_TxRxPackageSpecDataType

[V2G20-5112] The EVCC and the SECC shall implement this type as defined in Figure 201 and Table 192.