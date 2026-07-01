When using the dynamic control mode, the energy transfer parameters can be changed dynamically while in the Charging Loop, depending on the need of the EVSE.

####### 8.3.4.6.5.2 WPT_ChargeParameterDiscoveryReq

By sending the WPT_ChargeParameterDiscoveryReq message the EVCC provides its energy transfer parameters to the SECC. This message provides status information about the EV, i.e. the capabilities of the EV charging system.

[V2G20-5019] The EVCC shall send the WPT_ChargeParameterDiscoveryReq message with the elements of the message set according to the technical characteristics of the EV device.

[V2G20-5128] The EVCC and the SECC shall implement the message elements as defined in Figure 78 and Table 74.

[IMAGE_DESCRIPTION]
Clause context: 8.3.4.6.5.2 WPT_ChargeParameterDiscoveryReq
Caption: Figure 78 — Schema diagram - WPT_ChargeParameterDiscoveryReq | Table 74 — Semantics and type definition for WPT_ChargeParameterDiscoveryReq
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_141_573_925_1001.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of the WPT_ChargeParameterDiscoveryReq message structure in ISO 15118-20.

Detailed description:
This schema diagram illustrates the structure of the WPT_ChargeParameterDiscoveryReq message, which is part of the ISO 15118-20 standard for wireless power transfer (WPT) charging parameter discovery. It shows the hierarchical relationship between the message and its constituent elements, including header information and specific parameters related to EV charging capabilities. The diagram highlights the extension 'v2gci_ct:ChargeParameterDiscoveryReqType' and details various attributes such as EVPCMaxReceivablePower, SDMaxGroundClearance, SDMinGroundClearance, EVPCNaturalFrequency, EVPCDeviceLocalControl, and VendorSpecificDataContainer.

Entities:
- WPT_ChargeParameterDiscoveryReq
- Header
- EVPCMaxReceivablePower
- SDMaxGroundClearance
- SDMinGroundClearance
- EVPCNaturalFrequency
- EVPCDeviceLocalControl
- VendorSpecificDataContainer

Relations:
- WPT_ChargeParameterDiscoveryReq contains Header and ChargeParameterDiscoveryReqType extension
- ChargeParameterDiscoveryReqType includes multiple parameters like EVPCMaxReceivablePower and SDMaxGroundClearance

Protocol elements:
- WPT_ChargeParameterDiscoveryReq
- v2gci_ct:ChargeParameterDiscoveryReqType
- Header
- EVPCMaxReceivablePower
- SDMaxGroundClearance
- SDMinGroundClearance
- EVPCNaturalFrequency
- EVPCDeviceLocalControl
- VendorSpecificDataContainer

Security observations:
- The schema does not directly indicate security mechanisms but implies the need for secure transmission of charging parameters.
- VendorSpecificDataContainer may introduce additional security considerations depending on its implementation.

Attack surface hints:
- Potential tampering with charging parameters could affect safe operation.
- Vendor-specific data might expose unique vulnerabilities if not properly secured.

Protocol relevance:
- This figure is crucial for understanding how EVs communicate their charging capabilities during the WPT charging process.
- It provides a clear structure for implementing the WPT_ChargeParameterDiscoveryReq message as required by the standard.

Visible text:
- WPT_ChargeParameterDiscoveryReq
- v2gci_ct:ChargeParameterDiscoveryReqType (extension)
- Header
- EVPCMaxReceivablePower
- SDMaxGroundClearance
- SDMinGroundClearance
- EVPCNaturalFrequency
- EVPCDeviceLocalControl
- VendorSpecificDataContainer
- 0..16
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 78 — Schema diagram - WPT_ChargeParameterDiscoveryReq</div>


The elements of this message are used according to Table 74.

<div style="text-align: center;">Table 74 — Semantics and type definition for WPT_ChargeParameterDiscoveryReq</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTyperefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVPCMaxReceivablePower</td><td style='text-align: center; word-wrap: break-word;'>complexTypeRationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Maximum power in watts which EVPC can receive</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>SDMaxGroundClearence</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:unsignedShort</td><td style='text-align: center; word-wrap: break-word;'>Maximum value of secondary device ground clearance in mm</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>SDMinGroundClearence</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:unsignedShort</td><td style='text-align: center; word-wrap: break-word;'>Minimum value of secondary device ground clearance in mm</td></tr></table>