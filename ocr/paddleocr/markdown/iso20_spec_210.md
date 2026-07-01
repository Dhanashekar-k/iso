[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 75 — Schema diagram - WPT_FinePositioningRes | Table 71 — Semantics and type definition for WPT_FinePositioningRes
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_271_166_963_505.jpg
Diagram type: message_flow
Normative status: normative

Short summary:
Schema diagram illustrating the structure of WPT_FinePositioningResType within the ISO 15118-20 protocol.

Detailed description:
This schema diagram details the composition of the WPT_FinePositioningResType message, which extends v2gci_ct:V2GResponseType. It includes a Header and ResponseCode as part of its base structure. Additionally, it contains EVSEProcessing information, potentially including VendorSpecificDataContainer elements, and up to 16 instances of WPT_LF_DataPackageList. This structure is crucial for defining how fine positioning responses are formatted and processed between EVCC and SECC during wireless power transfer operations.

Entities:
- WPT_FinePositioningResType
- v2gci_ct:V2GResponseType
- Header
- ResponseCode
- EVSEProcessing
- VendorSpecificDataContainer
- WPT_LF_DataPackageList

Relations:
- WPT_FinePositioningResType extends v2gci_ct:V2GResponseType
- WPT_FinePositioningResType includes Header and ResponseCode
- WPT_FinePositioningResType contains EVSEProcessing
- EVSEProcessing may include VendorSpecificDataContainer
- WPT_FinePositioningResType can have up to 16 WPT_LF_DataPackageList instances

Protocol elements:
- WPT_FinePositioningResType
- V2GResponseType
- Header
- ResponseCode
- EVSEProcessing
- VendorSpecificDataContainer
- WPT_LF_DataPackageList
- message extension
- data package list

Security observations:
- The inclusion of VendorSpecificDataContainer allows for proprietary data exchange, which should be carefully managed to avoid security vulnerabilities.
- The structure ensures that critical elements like Header and ResponseCode are always present, maintaining message integrity.

Attack surface hints:
- Potential manipulation of VendorSpecificDataContainer could lead to unexpected behavior if not properly validated.
- Interception or alteration of WPT_LF_DataPackageList instances could disrupt fine positioning processes.

Protocol relevance:
- Understanding this message structure is essential for implementing correct fine positioning response handling in EVSEs.
- The diagram clarifies how WPT_FinePositioningResType integrates with broader V2GResponseType definitions, ensuring compatibility and standardization.

Visible text:
- WPT_FinePositioningResType
- v2gci_ct:V2GResponseType (extension)
- Header
- ResponseCode
- EVSEProcessing
- VendorSpecificDataContainer
- WPT_LF_DataPackageList
- 0..16
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 75 — Schema diagram - WPT_FinePositioningRes</div>


The elements of this message are used according to Table 71.

<div style="text-align: center;">Table 71 — Semantics and type definition for WPT_FinePositioningRes</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType: MessageHeaderType refer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ResponseCode</td><td style='text-align: center; word-wrap: break-word;'>simpleType: responseCodeType enumeration refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>ResponseCode indicating the acknowledgment status of any of the V2G messages received by the SECC.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEProcessing</td><td style='text-align: center; word-wrap: break-word;'>simpleType: processingType enumeration refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Parameter that indicates the stop of the Fine positioning process by the EV. When the EVSE stops the fine positioning process, the EVSEProcessing is set to &quot;Finished&quot;, while still running it is set to &quot;Ongoing&quot;.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>VendorSpecificDataContainer</td><td style='text-align: center; word-wrap: break-word;'>simpleType: WPT_DataContainerType, refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional: Data container for additional vendor specific information.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>WPT_LF_DataPackageList</td><td style='text-align: center; word-wrap: break-word;'>simpleType: WPT_LF_DataPackageListType refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional: Used when LF_TxPrimaryDevice of LF_TxEV is chosen as FinePositioning method. The element includes information about received or transmitted LF signal data.</td></tr></table>

###### 8.3.4.6.4 WPT Pairing