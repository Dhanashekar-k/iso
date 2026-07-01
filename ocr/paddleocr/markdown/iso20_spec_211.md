The application of pairing for WPT and the sequence of parameter exchange is described in IEC 61980-2. It describes the exchange of parameters between EVCC and SECC for the different possible methods, which are considered in combination with WPT.

After the SDP process, SessionSetup and vehicle positioning have been finished the pairing shall be applied in order to identify the EVSE and the primary device, over which the EV has been positioned.

NOTE The identifier of the EV and the EVSE which are typically determined during pairing might already be exchanged during the SDP process. This, however, does not replace the exchange of the pairing messages together with the pairing process as described in IEC 61980-2.

####### 8.3.4.6.4.1 WPT_PairingReq/Res handling

The EV will start the pairing process by applying the WPT_PairingReq (see 8.3.4.6.4.2). The SECC answers with the WPT_PairingRes (see 8.3.4.6.4.3). The parameters of the messages and their values are used according to the selected pairing method. The selection of the pairing method takes place during WPT_FinePositioningSetup. Refer to IEC 61980-2 for the sequence and application of parameter exchange.

####### 8.3.4.6.4.2 WPT_PairingReq

[V2G20-5100] The EVCC and the SECC shall implement the message elements as defined in Figure 76 and Table 72.

[IMAGE_DESCRIPTION]
Clause context: 8.3.4.6.4.2 WPT_PairingReq
Caption: Figure 76 — Schema diagram - WPT_PairingReq | Table 72 — Semantics and type definition for WPT_PairingReq
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_207_765_836_1096.jpg
Diagram type: message_flow
Normative status: normative

Short summary:
Schema diagram illustrating the structure of the WPT_PairingReq message within the ISO 15118-20 protocol.

Detailed description:
This schema diagram details the composition of the WPT_PairingReq message, which extends the v2gci_ct:V2GRequestType. It includes a Header component and several nested elements such as EVProcessing, ObservedIDCode, EVResultCode, and VendorSpecificDataContainer. The VendorSpecificDataContainer has a cardinality of 0..16, indicating it may appear up to 16 times. This structure is crucial for defining how the EVCC and SECC interact during wireless power transfer pairing requests.

Entities:
- WPT_PairingReqType
- v2gci_ct:V2GRequestType
- Header
- EVProcessing
- ObservedIDCode
- EVResultCode
- VendorSpecificDataContainer

Relations:
- WPT_PairingReqType extends v2gci_ct:V2GRequestType
- Header is a component of WPT_PairingReqType
- EVProcessing, ObservedIDCode, EVResultCode, and VendorSpecificDataContainer are nested under WPT_PairingReqType

Protocol elements:
- WPT_PairingReq
- V2GRequestType
- Header
- EVProcessing
- ObservedIDCode
- EVResultCode
- VendorSpecificDataContainer
- cardinality 0..16

Security observations:
- The structure ensures that critical pairing information is encapsulated securely within the WPT_PairingReq message.
- VendorSpecificDataContainer allows for flexible extension but requires careful validation to prevent injection attacks.

Attack surface hints:
- Potential vulnerabilities in parsing the VendorSpecificDataContainer due to its variable cardinality.
- Trust boundary between the EVCC and SECC where the WPT_PairingReq message is exchanged.

Protocol relevance:
- This figure is essential for understanding the message structure required for wireless power transfer pairing requests in ISO 15118-20.
- It defines the necessary elements for interoperability between EVCC and SECC during the pairing process.

Visible text:
- WPT_PairingReqType
- v2gci_ct:V2GRequestType (extension)
- Header
- EVProcessing
- ObservedIDCode
- EVResultCode
- VendorSpecificDataContainer
- 0..16
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 76 — Schema diagram - WPT_PairingReq</div>


The message elements of this message are used as defined in Table 72.

<div style="text-align: center;">Table 72 — Semantics and type definition for WPT_PairingReq</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTyperefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVProcessing</td><td style='text-align: center; word-wrap: break-word;'>simpleType:processingTypeenumerationrefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Parameter that indicates the stop of the Pairing process by the EV. When the EV stops the pairing process, the EVProcessing is set to &quot;Finished&quot;, while still running it is set to &quot;Ongoing&quot;.</td></tr></table>