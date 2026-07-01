With the DC_ChargeParameterDiscoveryRes message the SECC provides applicable charge parameters from the grid's perspective.

[V2G20-1207] The EVCC and the SECC shall implement the message elements as defined in Table 59 and Figure 63.

[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 63 — Schema diagram - DC_ChargeParameterDiscoveryRes | Table 59 — Semantics and type definition for DC_ChargeParameterDiscoveryRes
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_213_322_993_586.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of the DC_ChargeParameterDiscoveryRes message in ISO 15118-20, detailing its structure and components.

Detailed description:
This schema diagram illustrates the structure of the DC_ChargeParameterDiscoveryRes message within the ISO 15118-20 standard. It shows the hierarchical composition of the message, including the Header, ResponseCode, and nested elements like DC_CPDResEnergyTransferMode and BPT_DC_CPDResEnergyTransferMode. This message is crucial for the SECC to provide charge parameters from the grid's perspective during the DC charging parameter discovery process.

Entities:
- DC_ChargeParameterDiscoveryRes
- Header
- ResponseCode
- DC_CPDResEnergyTransferMode
- BPT_DC_CPDResEnergyTransferMode

Relations:
- DC_ChargeParameterDiscoveryRes contains Header
- DC_ChargeParameterDiscoveryRes contains ResponseCode
- DC_ChargeParameterDiscoveryRes contains DC_CPDResEnergyTransferMode
- DC_CPDResEnergyTransferMode contains BPT_DC_CPDResEnergyTransferMode

Protocol elements:
- v2gci_ct:ChargeParameterDiscoveryResType
- extension
- message elements
- DC charging parameters
- SECC
- EVCC

Security observations:
- The schema does not explicitly show security mechanisms but implies the need for secure transmission of charge parameters between SECC and EVCC.

Attack surface hints:
- Potential tampering with charge parameters could affect grid stability and charging safety.
- External interfaces for message exchange may introduce vulnerabilities if not properly secured.

Protocol relevance:
- This figure is essential for understanding how the SECC communicates applicable charge parameters to the EVCC during DC charging.
- It clarifies the message structure required for interoperability between different EV charging systems.

Visible text:
- DC_ChargeParameterDiscoveryRes
- v2gci_ct:ChargeParameterDiscoveryResType (extension)
- Header
- ResponseCode
- DC_CPDResEnergyTransferMode
- BPT_DC_CPDResEnergyTransferMode
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 63 — Schema diagram - DC_ChargeParameterDiscoveryRes</div>


The elements of this message are used according to Table 59.

<div style="text-align: center;">Table 59 — Semantics and type definition for DC_ChargeParameterDiscoveryRes</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTyperefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ResponseCode</td><td style='text-align: center; word-wrap: break-word;'>simpleType:responseCodeTypeenumerationrefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>ResponseCode indicating the acknowledgment status of any of the V2G messages received by the SECC.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>DC_CPDResEnergyTransferMode</td><td style='text-align: center; word-wrap: break-word;'>complexType:DC_CPDResEnergyTransferModeTyperefer to 8.3.5.5.2</td><td style='text-align: center; word-wrap: break-word;'>This element is used by the SECC for initiating the target setting process for DC charging.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>BPT_DC_CPDResEnergyTransferMode</td><td style='text-align: center; word-wrap: break-word;'>complexType:BPT_DC_CPDResEnergyTransferModeTyperefer to 8.3.5.5.7.2</td><td style='text-align: center; word-wrap: break-word;'>This element is used by the SECC for initiating the target setting process for DC bidirectional charging.</td></tr></table>

###### 8.3.4.5.3 DC CableCheckReq/Res

####### 8.3.4.5.3.1 DC_CableCheckReq/Res handling

[V2G20-1557] To ensure safety in DC energy transfer, a cable check shall be performed.

####### 8.3.4.5.3.2 DC CableCheckReq

The DC_CableCheckReq asks for the cable check status of the EVSE and, for example, tells the EVSE if the connector is locked on EV side and if the EV is ready to transfer energy.