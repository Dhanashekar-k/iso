contain more than one element, the default values shall be part of the list, if the device is a compatibility class A device (See IEC 61980-2 and IEC 61980-3).

## [V2G20-5006]

When the SECC has received a FinePositioningSetupReq with the EVProcessing set to "Finished", the lists "PrimaryDeviceFinePositioningMethodList", "PrimaryDevicePairingMethodList", "PrimaryDeviceAlignmentCheckMethodList" shall contain only one element which confirm the EV's choice.

NOTE The value of this element does not need to be the default value.

###### 8.3.4.6.3 WPT Fine Positioning

####### 8.3.4.6.3.1 WPT_FinePositioningReq/Res handling

The fine positioning process is started by the EVCC by sending the WPT_FinePositioningSetupReq message. The SECC responds by sending the WPT_FinePositioningSetupRes message.

After this initialization the positioning procedure is continued by looping the WPT_FinePositioningReq/Res message. As long as the vehicle positioning process is not finished the SECC sets the parameter "EVSEProcessing" in the WPT_FinePositioningRes message to "Processing" and the EVCC repeatedly sends the WPT_FinePositioningReq message. The EVCC stops sending WPT_FinePositioningReq when the parameter "EVSEProcessing" in the WPT_FinePositioningRes message is set to "Finished".

####### 8.3.4.6.3.2 WPT_FinePositioningReq

[V2G20-5011] The EVCC and the SECC shall implement the message elements as defined in Figure 74 and Table 70.

[IMAGE_DESCRIPTION]
Clause context: 8.3.4.6.3.2 WPT_FinePositioningReq
Caption: Figure 74 — Schema diagram - WPT_FinePositioningReq | Table 70 — Semantics and type definition for WPT_FinePositioningReq
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_270_889_966_1226.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of WPT_FinePositioningReqType within the ISO 15118-20 protocol.

Detailed description:
This schema diagram details the composition of the WPT_FinePositioningReqType message, which extends v2gci_ct:V2GRequestType. It includes a Header element and a body containing EVProcessing and EVResultCode elements. Additionally, it supports optional VendorSpecificDataContainer elements, each potentially containing up to 16 WPT_LF_DataPackageList entries. This structure is crucial for defining how EVCC and SECC interact during wireless power transfer fine positioning requests.

Entities:
- WPT_FinePositioningReqType
- v2gci_ct:V2GRequestType
- Header
- EVProcessing
- EVResultCode
- VendorSpecificDataContainer
- WPT_LF_DataPackageList

Relations:
- WPT_FinePositioningReqType extends v2gci_ct:V2GRequestType
- WPT_FinePositioningReqType contains Header
- WPT_FinePositioningReqType contains EVProcessing and EVResultCode
- WPT_FinePositioningReqType optionally contains multiple VendorSpecificDataContainer
- Each VendorSpecificDataContainer may contain up to 16 WPT_LF_DataPackageList

Protocol elements:
- WPT_FinePositioningReqType
- V2GRequestType
- Header
- EVProcessing
- EVResultCode
- VendorSpecificDataContainer
- WPT_LF_DataPackageList
- message extension
- optional elements
- element cardinality

Security observations:
- The inclusion of VendorSpecificDataContainer allows for vendor-specific extensions but requires careful validation to prevent injection attacks.
- The structure ensures that critical elements like EVProcessing and EVResultCode are always present, maintaining protocol integrity.

Attack surface hints:
- Potential vulnerabilities in handling VendorSpecificDataContainer due to its optional nature and variable content.
- Trust boundary between EVCC and SECC where WPT_FinePositioningReq is exchanged.

Protocol relevance:
- This figure is essential for understanding the message structure required for wireless power transfer fine positioning requests in ISO 15118-20.
- It defines the mandatory and optional elements that ensure interoperability between EVCC and SECC during WPT operations.

Visible text:
- WPT_FinePositioningReqType
- v2gci_ct:V2GRequestType (extension)
- Header
- EVProcessing
- EVResultCode
- VendorSpecificDataContainer
- WPT_LF_DataPackageList
- 0..16
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 74 — Schema diagram - WPT_FinePositioningReq</div>


The elements of this message are used according to Table 70.

<div style="text-align: center;">Table 70 — Semantics and type definition for WPT_FinePositioningReq</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTypeRefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr></table>