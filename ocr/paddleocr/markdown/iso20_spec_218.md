
<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>SDMaxGroundClearanceSupport</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:unsignedShort</td><td style='text-align: center; word-wrap: break-word;'>Maximum value of supported secondary device ground clearance in mm</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>SDMinGroundClearanceSupport</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:unsignedShort</td><td style='text-align: center; word-wrap: break-word;'>Minimum value of the secondary device ground clearance in mm</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>PDMinCoilCurrent</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Minimum current through the primary coil, which can be controlled by the primary device</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>PDMaxCoilCurrent</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Maximum current through the primary coil, which can be controlled by the primary device</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>SDManufacturerSpecificDataContainer</td><td style='text-align: center; word-wrap: break-word;'>simpleType:WPT_DataContainerTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional:Manufacturer specific data container, containing, e.g. manufacturer ID and Model ID</td></tr></table>

###### 8.3.4.6.6 WPT\_AlignmentCheckReq/Res

The WPT\_AlignmentCheckReq/Res messages are used to exchange information needed to perform the alignment check, with which the proper position of the EV device with the primary device is checked and confirmed (See IEC 61980-2).

8.3.4.6.6.1 WPT\_AlignmentCheckReq/Res handling

8.3.4.6.6.2 WPT\_AlignmentCheckReq

[V2G20-5015] The EVCC and the SECC shall implement the message elements as defined in Figure 80 and Table 76.

[IMAGE_DESCRIPTION]
Clause context: 8.3.4.6.6 WPT\_AlignmentCheckReq/Res
Caption: Figure 80 — Schema diagram - WPT\_AlignmentCheckReq
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_265_1015_968_1341.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of the WPT_AlignmentCheckReqType message within the ISO 15118-20 protocol.

Detailed description:
This schema diagram details the composition of the WPT_AlignmentCheckReqType message, which extends v2gci_ct:V2GRequestType. It includes a Header component and specifies nested elements such as EVProcessing, TargetCoilCurrent, EVResultCode, and VendorSpecificDataContainer. This structure is crucial for defining how the EVCC communicates alignment check requests to the SECC during wireless power transfer (WPT) operations.

Entities:
- WPT_AlignmentCheckReqType
- v2gci_ct:V2GRequestType
- Header
- EVProcessing
- TargetCoilCurrent
- EVResultCode
- VendorSpecificDataContainer

Relations:
- WPT_AlignmentCheckReqType extends v2gci_ct:V2GRequestType
- Header is a component of WPT_AlignmentCheckReqType
- EVProcessing, TargetCoilCurrent, and EVResultCode are nested under WPT_AlignmentCheckReqType
- VendorSpecificDataContainer is optionally included in WPT_AlignmentCheckReqType

Protocol elements:
- WPT_AlignmentCheckReqType
- v2gci_ct:V2GRequestType
- Header
- EVProcessing
- TargetCoilCurrent
- EVResultCode
- VendorSpecificDataContainer

Security observations:
- The inclusion of VendorSpecificDataContainer may introduce variability in message content, requiring careful validation to prevent injection attacks.
- The structure ensures that critical parameters like TargetCoilCurrent are explicitly defined, reducing ambiguity in communication.

Attack surface hints:
- Potential manipulation of TargetCoilCurrent values could impact charging safety.
- Vendor-specific data may introduce additional trust boundaries if not properly secured.

Protocol relevance:
- This figure is essential for understanding the message format required for alignment checks in WPT scenarios.
- It clarifies the relationship between the WPT_AlignmentCheckReqType and its parent type, ensuring interoperability between EVCC and SECC.

Visible text:
- WPT_AlignmentCheckReqType
- v2gci_ct:V2GRequestType (extension)
- Header
- EVProcessing
- TargetCoilCurrent
- EVResultCode
- VendorSpecificDataContainer
- 0..16
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 80 — Schema diagram - WPT\_AlignmentCheckReq</div>


The elements of this message are used according to Table 76.