[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 81 — Schema diagram - WPT\_AlignmentCheckRes | Table 77 — Semantics and type definition for WPT\_AlignmentCheckRes
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_269_170_966_551.jpg
Diagram type: message_flow
Normative status: normative

Short summary:
Schema diagram illustrating the structure of WPT_AlignmentCheckResType within the ISO 15118-20 protocol.

Detailed description:
This schema diagram details the composition of the WPT_AlignmentCheckResType message, which is an extension of v2gci_ct:V2GResponseType. It includes a Header and ResponseCode at the top level. Below these, it contains EVSEProcessing data, which further includes PowerTransmitted, SupplyDeviceCurrent, and up to 16 VendorSpecificDataContainer instances. This structure is crucial for defining how alignment check responses are formatted between the EVCC and SECC during wireless power transfer (WPT) operations.

Entities:
- WPT_AlignmentCheckResType
- v2gci_ct:V2GResponseType
- Header
- ResponseCode
- EVSEProcessing
- PowerTransmitted
- SupplyDeviceCurrent
- VendorSpecificDataContainer

Relations:
- WPT_AlignmentCheckResType extends v2gci_ct:V2GResponseType
- Header and ResponseCode are direct children of v2gci_ct:V2GResponseType
- EVSEProcessing is a child of v2gci_ct:V2GResponseType
- PowerTransmitted and SupplyDeviceCurrent are children of EVSEProcessing
- VendorSpecificDataContainer is a repeated child of EVSEProcessing (up to 16 instances)

Protocol elements:
- WPT_AlignmentCheckResType
- v2gci_ct:V2GResponseType
- Header
- ResponseCode
- EVSEProcessing
- PowerTransmitted
- SupplyDeviceCurrent
- VendorSpecificDataContainer
- Message structure
- Extension inheritance

Security observations:
- The inclusion of VendorSpecificDataContainer allows for vendor-specific extensions but may introduce variability in implementation.
- The structure ensures that critical alignment check information is encapsulated securely within the V2GResponseType framework.

Attack surface hints:
- Potential for manipulation of PowerTransmitted and SupplyDeviceCurrent values if not properly authenticated and encrypted.
- VendorSpecificDataContainer could be a point of injection for malicious data if not validated.

Protocol relevance:
- This figure is essential for understanding the format of alignment check responses in WPT scenarios within ISO 15118-20.
- It clarifies the relationship between different data elements and their role in EVSE processing during WPT operations.

Visible text:
- WPT_AlignmentCheckResType
- v2gci_ct:V2GResponseType (extension)
- Header
- ResponseCode
- EVSEProcessing
- PowerTransmitted
- SupplyDeviceCurrent
- VendorSpecificDataContainer
- 0..16
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 81 — Schema diagram - WPT\_AlignmentCheckRes</div>


The elements of this message are used according to Table 77.

<div style="text-align: center;">Table 77 — Semantics and type definition for WPT\_AlignmentCheckRes</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTyperefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ResponseCode</td><td style='text-align: center; word-wrap: break-word;'>simpleType:responseCodeTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>ResponseCode indicating the acknowledgment status of any of the V2G messages received by the SECC.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEProcessing</td><td style='text-align: center; word-wrap: break-word;'>simpleType:processingTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Parameter indicating that the EVSE has finished the processing that was initiated after the WPT_AlignmentCheckReq or if the EVSE is still processing at the time, the response message was sent.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>PowerTransmitted</td><td style='text-align: center; word-wrap: break-word;'>complexTypeRationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:The amount of power in watts transmitted by the supply device</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>SupplyDeviceCurrent</td><td style='text-align: center; word-wrap: break-word;'>complexTypeRationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:The amount of current in amperes into the supply device coil</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>VendorSpecificDataContainer</td><td style='text-align: center; word-wrap: break-word;'>simpleType:WPT_DataContainerTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional:Data container for additional vendor specific information.This element is used primarily when a proprietary alignment check method was selected with the FinePositioningSetup</td></tr></table>

###### 8.3.4.6.7 WPT_ChargeLoopReq/Res