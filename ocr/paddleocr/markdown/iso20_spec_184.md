[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 58 — Schema diagram - AC_ChargeParameterDiscoveryReq | The elements of this message are used according to Table 54. | Table 54 — Semantics and type definition for AC_ChargeParameterDiscoveryReq
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_213_170_993_384.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of AC_ChargeParameterDiscoveryReq message structure in ISO 15118-20.

Detailed description:
This schema diagram illustrates the structure of the AC_ChargeParameterDiscoveryReq message within the ISO 15118-20 standard. It shows the hierarchical composition of the message, including its header and nested elements like AC_CPDReqEnergyTransferMode and BPT_AC_CPDReqEnergyTransferMode. This visualization aids in understanding how different parameters and modes are organized and extended within the message for AC charging parameter discovery requests.

Entities:
- AC_ChargeParameterDiscoveryReq
- v2gci_ct:ChargeParameterDiscoveryReqType
- Header
- AC_CPDReqEnergyTransferMode
- BPT_AC_CPDReqEnergyTransferMode

Relations:
- AC_ChargeParameterDiscoveryReq contains v2gci_ct:ChargeParameterDiscoveryReqType
- v2gci_ct:ChargeParameterDiscoveryReqType includes Header and AC_CPDReqEnergyTransferMode
- AC_CPDReqEnergyTransferMode extends to BPT_AC_CPDReqEnergyTransferMode

Protocol elements:
- AC_ChargeParameterDiscoveryReq
- v2gci_ct:ChargeParameterDiscoveryReqType
- Header
- AC_CPDReqEnergyTransferMode
- BPT_AC_CPDReqEnergyTransferMode
- extension

Security observations:
- The schema does not directly indicate security mechanisms but implies the need for secure data structuring in messages.
- Nested elements may require integrity checks to ensure correct parameter transmission.

Attack surface hints:
- Potential tampering with nested energy transfer mode parameters could affect charging safety and efficiency.
- External manipulation of the message structure could lead to protocol misuse.

Protocol relevance:
- This figure is crucial for developers implementing the AC charge parameter discovery request in EVCCs and SECCs.
- Understanding the message structure helps in correctly parsing and validating incoming requests in the charging process.

Visible text:
- AC_ChargeParameterDiscoveryReq
- v2gci_ct:ChargeParameterDiscoveryReqType (extension)
- Header
- AC_CPDReqEnergyTransferMode
- BPT_AC_CPDReqEnergyTransferMode
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 58 — Schema diagram - AC_ChargeParameterDiscoveryReq</div>


<div style="text-align: center;">The elements of this message are used according to Table 54.</div>


<div style="text-align: center;">Table 54 — Semantics and type definition for AC_ChargeParameterDiscoveryReq</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTypeRefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>AC_CPDReqEnergyTransferMode</td><td style='text-align: center; word-wrap: break-word;'>complexType:AC_CPDReqEnergyTransferModeTyperefer to 8.3.5.4.1</td><td style='text-align: center; word-wrap: break-word;'>This element is used by the EVCC for initiating the target setting process for AC energy transfer.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>BPT_AC_CPDReqEnergyTransferMode</td><td style='text-align: center; word-wrap: break-word;'>complexType:BPT_AC_CPDReqEnergyTransferModeTyperefer to 8.3.5.4.7.1</td><td style='text-align: center; word-wrap: break-word;'>This element is used by the EVCC for initiating the target setting process for AC bidirectional energy transfer.</td></tr></table>

NOTE The parameters related to current, power and voltage provided in AC_ChargeParameterDiscovery message pair can be considered as physical limitations, meaning that they are related to the physical abilities of the system under rated operating conditions. Later during the charging process, depending on the external and environmental conditions (SOC, temperatures, etc.), the values of these limitations can change into more conservative values.

####### 8.3.4.4.2.3 AC_ChargeParameterDiscoveryRes

With the AC_ChargeParameterDiscoveryRes message the SECC provides applicable charge parameters from the grid's perspective.

G20-1206] The EVCC and the SECC shall implement the message elements as defined in Table 55 and Figure 59.