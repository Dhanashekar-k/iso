[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 59 — Schema diagram - AC_ChargeParameterDiscoveryRes | Table 55 — Semantics and type definition for AC_ChargeParameterDiscoveryRes
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_146_172_923_434.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of AC_ChargeParameterDiscoveryRes message structure in ISO 15118-20.

Detailed description:
This schema diagram illustrates the hierarchical structure of the AC_ChargeParameterDiscoveryRes message within the ISO 15118-20 protocol. It shows the top-level element 'AC_ChargeParameterDiscoveryRes' which extends 'v2gci_ct:ChargeParameterDiscoveryResType'. The message contains a Header, ResponseCode, and nested elements related to energy transfer modes, specifically AC_CPDResEnergyTransferMode and BPT_AC_CPDResEnergyTransferMode. This structure is crucial for defining how charge parameters are communicated between the EVCC and SECC during the discovery phase of AC charging sessions.

Entities:
- AC_ChargeParameterDiscoveryRes
- v2gci_ct:ChargeParameterDiscoveryResType
- Header
- ResponseCode
- AC_CPDResEnergyTransferMode
- BPT_AC_CPDResEnergyTransferMode

Relations:
- AC_ChargeParameterDiscoveryRes extends v2gci_ct:ChargeParameterDiscoveryResType
- AC_ChargeParameterDiscoveryRes contains Header
- AC_ChargeParameterDiscoveryRes contains ResponseCode
- AC_ChargeParameterDiscoveryRes contains AC_CPDResEnergyTransferMode
- AC_CPDResEnergyTransferMode contains BPT_AC_CPDResEnergyTransferMode

Protocol elements:
- AC_ChargeParameterDiscoveryRes
- v2gci_ct:ChargeParameterDiscoveryResType
- Header
- ResponseCode
- AC_CPDResEnergyTransferMode
- BPT_AC_CPDResEnergyTransferMode

Security observations:
- The schema does not directly indicate security mechanisms but implies the need for secure data exchange as part of the ISO 15118-20 protocol.
- The structure suggests that critical charge parameter information is communicated securely, likely involving encryption and integrity checks.

Attack surface hints:
- Potential tampering with charge parameter values could disrupt charging operations.
- Injection attacks targeting the message structure could lead to protocol misuse.

Protocol relevance:
- Understanding this message structure is essential for implementing the AC charge parameter discovery process correctly.
- The schema ensures consistent data representation across different EVCC and SECC implementations.

Visible text:
- AC_ChargeParameterDiscoveryRes
- v2gci_ct:ChargeParameterDiscoveryResType
- Header
- ResponseCode
- AC_CPDResEnergyTransferMode
- BPT_AC_CPDResEnergyTransferMode
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 59 — Schema diagram - AC_ChargeParameterDiscoveryRes</div>


The elements of this message are used according to Table 55.

<div style="text-align: center;">Table 55 — Semantics and type definition for AC_ChargeParameterDiscoveryRes</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTyperefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ResponseCode</td><td style='text-align: center; word-wrap: break-word;'>simpleType:responseCodeTypeenumerationrefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>ResponseCode indicating the acknowledgment status of any of the V2G messages received by the SECC.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>AC_CPDResEnergyTransferMode</td><td style='text-align: center; word-wrap: break-word;'>complexType:AC_CPDResEnergyTransferModerefer to 8.3.5.4.2</td><td style='text-align: center; word-wrap: break-word;'>This element is used by the SECC for initiating the target setting process for AC energy transfer.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>BPT_AC_CPDResEnergyTransferMode</td><td style='text-align: center; word-wrap: break-word;'>complexType:BPT_AC_CPDResEnergyTransferModerefer to 8.3.5.4.7.2</td><td style='text-align: center; word-wrap: break-word;'>This element is used by the SECC for initiating the target setting process for AC bidirectional energy transfer.</td></tr></table>

###### 8.3.4.4.3 AC_ChargeLoopReq/Res

####### 8.3.4.4.3.1 AC_ChargeLoopReq/Res handling

The AC_ChargeLoop message pair provides continuous data exchange between SECC and EVCC. Additionally, it allows sanity checks on the meter readings provided by the SECC.

####### 8.3.4.4.3.2 AC_ChargeLoopReq

[V2G20-1277] The EVCC and the SECC shall implement the message elements as defined in Table 56 and Figure 60.