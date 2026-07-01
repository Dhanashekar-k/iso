will be satisfied while at the same time ensuring that the energy will effectively be available and fall within the capacity of power supply grid at the local level (private network) and at the regional level (public network). This required negotiation will become more and more necessary as the number of EVs increase, as well as an increase in volatility of local renewable energy production.

When using the dynamic control mode, the energy transfer parameters can be changed dynamically while in the charging loop, depending on the need of the EV supply equipment.

####### 8.3.4.5.2.2 DC_ChargeParameterDiscoveryReq

By sending the DC_ChargeParameterDiscoveryReq message the EVCC provides its energy transfer parameters to the SECC. This message provides status information about the EV, i.e. the capabilities of the EV charging system.

[V2G20-1268] The EVCC and the SECC shall implement the message elements as defined in Table 58 and Figure 62.

[IMAGE_DESCRIPTION]
Clause context: 8.3.4.5.2.2 DC_ChargeParameterDiscoveryReq
Caption: Figure 62 — Schema diagram - DC_ChargeParameterDiscoveryReq | Table 58 — Semantics and type definition for DC_ChargeParameterDiscoveryReq
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_143_598_926_811.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of the DC_ChargeParameterDiscoveryReq message structure in ISO 15118-20.

Detailed description:
This schema diagram illustrates the structure of the DC_ChargeParameterDiscoveryReq message, which is sent by the EVCC to the SECC to provide energy transfer parameters and EV status information. It shows the hierarchical relationship between the main message element and its sub-elements, including the header and specific energy transfer mode parameters. The diagram highlights the extension 'v2gci_ct:ChargeParameterDiscoveryReqType' and its components, emphasizing the structured format required for interoperability in EV charging communications.

Entities:
- DC_ChargeParameterDiscoveryReq
- Header
- DC_CPDReqEnergyTransferMode
- BPT_DC_CPDReqEnergyTransfer

Relations:
- DC_ChargeParameterDiscoveryReq contains Header
- DC_ChargeParameterDiscoveryReq contains DC_CPDReqEnergyTransferMode
- DC_CPDReqEnergyTransferMode relates to BPT_DC_CPDReqEnergyTransfer

Protocol elements:
- DC_ChargeParameterDiscoveryReq
- v2gci_ct:ChargeParameterDiscoveryReqType
- Header
- DC_CPDReqEnergyTransferMode
- BPT_DC_CPDReqEnergyTransfer
- message structure
- extension

Security observations:
- The structured format ensures consistent data exchange, reducing ambiguity and potential security risks from malformed messages.
- The use of extensions allows for future-proofing while maintaining backward compatibility, but care must be taken to validate extensions securely.

Attack surface hints:
- Potential vulnerabilities if the message structure is not strictly validated, allowing for injection attacks.
- Trust boundary between EVCC and SECC where message integrity and authenticity must be ensured.

Protocol relevance:
- This figure is crucial for understanding how the EVCC communicates its charging capabilities to the SECC in a standardized format.
- It defines the necessary elements for the SECC to configure the charging session based on the EV's requirements.

Visible text:
- DC_ChargeParameterDiscoveryReq
- v2gci_ct:ChargeParameterDiscoveryReqType (extension)
- Header
- DC_CPDReqEnergyTransferMode
- BPT_DC_CPDReqEnergyTransfer
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 62 — Schema diagram - DC_ChargeParameterDiscoveryReq</div>


The elements of this message are used according to Table 58.

<div style="text-align: center;">Table 58 — Semantics and type definition for DC_ChargeParameterDiscoveryReq</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTyperefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>DC_CPDReqEnergyTransferMode</td><td style='text-align: center; word-wrap: break-word;'>complexType:DC_CPDReqEnergyTransferModeTyperefer to 8.3.5.5.1</td><td style='text-align: center; word-wrap: break-word;'>This element is used by the EVCC for initiating the target setting process for DC charging.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>BPT_DC_CPDReqEnergyTransferMode</td><td style='text-align: center; word-wrap: break-word;'>complexType:BPT_DC_CPDReqEnergyTransferModeTyperefer to 8.3.5.5.7.1</td><td style='text-align: center; word-wrap: break-word;'>This element is used by the EVCC for initiating the target setting process for DC bidirectional charging.</td></tr></table>

NOTE The parameters related to current, power and voltage provided in DC_ChargeParameterDiscovery message pair can be considered as physical limitations, meaning that they are related to the physical abilities of the system under rated operating conditions. Later during the charging process, depending on the external and environmental conditions (SOC, temperatures, etc.), the values of these limitations can change into more conservative values.

####### 8.3.4.5.2.3 DC_ChargeParameterDiscoveryRes

Copied with the permission of ANSI on behalf of ISO in connection with USDOT National Electric Vehicle Infrastructure (NEVI) Formula Program. Copying not permitted. ©ISO. All rights reserved.