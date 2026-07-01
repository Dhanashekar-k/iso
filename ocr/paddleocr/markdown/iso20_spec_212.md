
<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>ObservedIDCode</td><td style='text-align: center; word-wrap: break-word;'>simpleType:numericIDTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional:The identifier observed by the EV through P2PSignaling according to the pairing method applied.(omitted if not required for the pairing method).</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVResultCode</td><td style='text-align: center; word-wrap: break-word;'>simpleType:WPT_EVResultTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Parameter with which the EV can inform the SECC about the result of the pairing process:— EVResultUnknown,— EVResultSuccess,— EVResultFailed.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>VendorSpecificDataContainer</td><td style='text-align: center; word-wrap: break-word;'>simpleType:WPT_DataContainerTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional:Data container for additional vendor specific information.</td></tr></table>

####### 8.3.4.6.4.3 WPT_PairingRes

[V2G20-5101] The EVCC and the SECC shall implement the message elements as defined in Figure 77 and Table 73.

[IMAGE_DESCRIPTION]
Clause context: 8.3.4.6.4.3 WPT_PairingRes
Caption: Figure 77 — Schema diagram - WPT_PairingRes | Table 73 — Semantics and type definition for WPT_PairingRes
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_306_820_930_1198.jpg
Diagram type: message_flow
Normative status: normative

Short summary:
Schema diagram illustrating the structure of the WPT_PairingRes message within the ISO 15118-20 protocol.

Detailed description:
This schema diagram details the composition of the WPT_PairingRes message, which is part of the ISO 15118-20 standard for EV charging communications. It shows how the WPT_PairingResType extends the v2gci_ct:V2GResponseType, including mandatory elements like Header and ResponseCode. Additional optional elements such as EVSEProcessing, ObservedIDCode, AlternativeSECCList, and VendorSpecificDataContainer are also depicted, highlighting their roles in the message structure.

Entities:
- WPT_PairingResType
- v2gci_ct:V2GResponseType
- Header
- ResponseCode
- EVSEProcessing
- ObservedIDCode
- AlternativeSECCList
- VendorSpecificDataContainer

Relations:
- WPT_PairingResType extends v2gci_ct:V2GResponseType
- Header and ResponseCode are mandatory components
- EVSEProcessing, ObservedIDCode, AlternativeSECCList, and VendorSpecificDataContainer are optional components

Protocol elements:
- WPT_PairingRes
- V2GResponseType
- Header
- ResponseCode
- EVSEProcessing
- ObservedIDCode
- AlternativeSECCList
- VendorSpecificDataContainer

Security observations:
- The inclusion of ObservedIDCode may provide additional security by verifying identities during pairing.
- VendorSpecificDataContainer could introduce variability in implementation, requiring careful validation to maintain security.

Attack surface hints:
- Potential vulnerabilities in the ObservedIDCode verification process.
- Custom implementations using VendorSpecificDataContainer might expose new attack vectors if not properly secured.

Protocol relevance:
- Understanding the WPT_PairingRes message structure is crucial for implementing secure EV charging communications.
- The diagram clarifies the relationship between WPT_PairingRes and other message types, aiding in protocol compliance.

Visible text:
- WPT_PairingResType
- v2gci_ct:V2GResponseType (extension)
- Header
- ResponseCode
- EVSEProcessing
- ObservedIDCode
- AlternativeSECCList
- VendorSpecificDataContainer
- 0..16
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 77 — Schema diagram - WPT_PairingRes</div>


The message elements of this message are used as defined in Table 73.

<div style="text-align: center;">Table 73 — Semantics and type definition for WPT_PairingRes</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTypeRefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr></table>