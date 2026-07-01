[V2G20-5001] As long as EVProcessing is set to "Ongoing" the lists "EVDeviceFinePositioningMethodList", "EVDevicePairingMethodList", "EVDeviceAlignmentCheckMethodList" shall contain more than one element.

[V2G20-5002] If the lists "EVDeviceFinePositioningMethodList", "EVDevicePairingMethodList", "EVDeviceAlignmentCheckMethodList" contain more than one element, the default values shall be part of the list, if the device is a compatibility class A device (see IEC 61980-2 and IEC 61980-3).

[V2G20-5003] If the EVProcessing is set to "Finished", the lists shall contain only one element which represents the EV's choice.

NOTE 1 The value of this element does not need to be the default value.

####### 8.3.4.6.2.3 WPT_FinePositioningSetupRes

With the WPT_FinePositioningSetupRes message the SECC provides information about possible methods for fine positioning, pairing and alignment check together with setup parameters, accordingly.

[V2622] defined in

[IMAGE_DESCRIPTION]
Clause context: 8.3.4.6.2.3 WPT_FinePositioningSetupRes
Caption: Figure 73 — Schema diagram - WPT_FinePositioningSetupRes | Table 69 — Semantics and type definition for WPT_FinePositioningSetupRes
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_217_720_1016_1203.jpg
Diagram type: message_flow
Normative status: normative

Short summary:
Schema diagram illustrating the structure of the WPT_FinePositioningSetupRes message within the ISO 15118-20 protocol.

Detailed description:
This schema diagram details the composition of the WPT_FinePositioningSetupRes message, which is part of the ISO 15118-20 standard for wireless power transfer (WPT) in EV charging. It shows how the message extends the v2gci_ct:V2GResponseType with additional fields for fine positioning, pairing, and alignment checks. The message includes a header, response code, and various lists and containers for specifying methods and parameters related to device positioning and alignment.

Entities:
- WPT_FinePositioningSetupResType
- v2gci_ct:V2GResponseType
- Header
- ResponseCode
- PrimaryDeviceFinePositioningMethodList
- PrimaryDevicePairingMethodList
- PrimaryDeviceAlignmentCheckMethodList
- NaturalOffset
- VendorSpecificDataContainer
- LF_SystemSetupData

Relations:
- WPT_FinePositioningSetupResType extends v2gci_ct:V2GResponseType
- v2gci_ct:V2GResponseType contains Header and ResponseCode
- WPT_FinePositioningSetupResType includes multiple lists and containers for positioning, pairing, and alignment methods

Protocol elements:
- WPT_FinePositioningSetupRes
- V2GResponseType
- Header
- ResponseCode
- PrimaryDeviceFinePositioningMethodList
- PrimaryDevicePairingMethodList
- PrimaryDeviceAlignmentCheckMethodList
- NaturalOffset
- VendorSpecificDataContainer
- LF_SystemSetupData

Security observations:
- The inclusion of VendorSpecificDataContainer may introduce variability in implementation and potential security risks if not properly standardized.
- The use of lists and containers suggests a need for careful validation of input data to prevent injection attacks.

Attack surface hints:
- Potential vulnerabilities in parsing and validating the lists and containers within the message.
- External dependencies introduced by VendorSpecificDataContainer could expand the attack surface.

Protocol relevance:
- This figure is crucial for understanding the structure and content of the WPT_FinePositioningSetupRes message, which is essential for fine positioning in WPT scenarios.
- It highlights the extension mechanism used in ISO 15118-20 to build upon base message types.

Visible text:
- WPT_FinePositioningSetupResType
- v2gci_ct:V2GResponseType
- Header
- ResponseCode
- PrimaryDeviceFinePositioningMethodList
- PrimaryDevicePairingMethodList
- PrimaryDeviceAlignmentCheckMethodList
- NaturalOffset
- VendorSpecificDataContainer
- LF_SystemSetupData
- 0..16
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 73 — Schema diagram - WPT_FinePositioningSetupRes</div>


The elements of this message are used according to Table 69.

<div style="text-align: center;">Table 69 — Semantics and type definition for WPT_FinePositioningSetupRes</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTyperefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr></table>