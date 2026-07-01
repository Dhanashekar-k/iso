Messages defined as WPT-Messages belong to the WPT message set(s).

###### 8.3.4.6.2 WPT_FinePositioningSetupReq/Res

WPT_FinePositioningSetupReq/Res are used to exchange system setup data between the EVCC and SECC describing the individual positioning system characteristics at the EV device and at the supply device. Additionally, possibilities for the pairing and alignment check methods are exchanged and determined.

####### 8.3.4.6.2.1 WPT_FinePositioningSetupReq/Res handling

After SessionSetup has been done the EVCC sends a WPT_FinePositioningSetupReq in order to determine the possible options of the SECC for fine positioning, pairing and alignment check support. With the WPT_FinePositioningReq the EVCC will inform the SECC about its possible options.

The SECC responds to the request with a WPT_FinePositioningSetupRes containing information about available options with respect to fine positioning, pairing, and alignment check.

After analyzing the available options, the EVCC sends a WPT_FinePositioningSetupReq containing information about the choice for fine position, pairing and alignment check made by the EV.

The SECC responds with a confirmation of the EV's choice in the WPT_FinePositioningSetupRes.

####### 8.3.4.6.2.2 WPT_FinePositioningSetupReq

By sending the WPT_FinePositioningSetupReq message the EVCC provides its WPT_Fine positioning setup parameters to the SECC.

[V2G20-5009]

The EVCC and the SECC shall implement the message elements as defined in Figure 72 and Table 68.



[IMAGE_DESCRIPTION]
Clause context: 8.3.4.6.2.2 WPT_FinePositioningSetupReq
Caption: Figure 72 — Schema diagram - WPT_FinePositioningSetupReq
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_149_917_950_1401.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of the WPT_FinePositioningSetupReq message structure in ISO 15118-20.

Detailed description:
This schema diagram illustrates the structure of the WPT_FinePositioningSetupReq message, which is sent by the EVCC to the SECC during wireless power transfer (WPT) setup. It shows the hierarchical composition of the message including the header, processing information, device-specific methods, alignment checks, offsets, vendor-specific data, and system setup data. This structure ensures that all necessary fine positioning parameters are communicated securely and comprehensively between the EVCC and SECC.

Entities:
- EVCC
- SECC
- WPT_FinePositioningSetupReq
- Header
- EVProcessing
- EVDeviceFinePositioningMethodList
- EVDevicePairingMethodList
- EVDeviceAlignmentCheckMethodList
- NaturalOffset
- VendorSpecificDataContainer
- LF_SystemSetupData

Relations:
- WPT_FinePositioningSetupReq extends v2gci_ct:V2GRequestType
- Header is part of WPT_FinePositioningSetupReq
- EVProcessing and other lists/elements are children under WPT_FinePositioningSetupReq

Protocol elements:
- WPT_FinePositioningSetupReq
- V2GRequestType
- Header
- EVProcessing
- EVDeviceFinePositioningMethodList
- EVDevicePairingMethodList
- EVDeviceAlignmentCheckMethodList
- NaturalOffset
- VendorSpecificDataContainer
- LF_SystemSetupData

Security observations:
- The schema ensures that all critical positioning parameters are encapsulated within a secure message structure.
- Vendor-specific data may introduce additional security considerations depending on implementation.

Attack surface hints:
- Potential tampering with fine positioning parameters could disrupt charging efficiency or safety.
- Vendor-specific data containers might expose proprietary information if not properly secured.

Protocol relevance:
- This figure is crucial for understanding how the EVCC communicates its fine positioning setup to the SECC in a WPT scenario.
- Implementers must adhere to this schema to ensure interoperability and security in WPT setups.

Visible text:
- WPT_FinePositioningSetupReqTy...
- v2gci_ct:V2GRequestType (extension)
- Header
- EVProcessing
- EVDeviceFinePositioningMethod...
- EVDevicePairingMethodList
- EVDeviceAlignmentCheckMetho...
- NaturalOffset
- VendorSpecificDataContainer
- LF_SystemSetupData
- 0..16
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 72 — Schema diagram - WPT_FinePositioningSetupReq</div>


The elements of this message are used according to Table 68.

Copied with the permission of ANSI on behalf of ISO in connection with USDOT National Electric Vehicle Infrastructure (NEVI) Formula Program. Copying not permitted. ©ISO. All rights reserved.