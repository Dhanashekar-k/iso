<div style="text-align: center;">Table 62 — Semantics and type definition for DC_PreChargeReq</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTyperefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVProcessing</td><td style='text-align: center; word-wrap: break-word;'>simpleType:processingTypeenumerationrefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Parameter that indicates the stop of the DC_PreCharge process by the EV. When the EV wants to continue in the Sequence, the EVProcessing is set to &quot;Finished&quot;, while still running it is set to &quot;Ongoing&quot;.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVPresentVoltage</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Present voltage of the EV</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVTargetVoltage</td><td style='text-align: center; word-wrap: break-word;'>complexTypeRationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Target voltage of the EV (see 8.3.4.5.5.2 for more background)</td></tr></table>

The SECC shall adjust the voltage on the EVSE side, which is reported in the EVSEPresentVoltage element within the DC_PreChargeRes, to match the EVTargetVoltage as closely as necessary (for details see IEC 61851-23) in order to allow the contactors to close and to exit the PreCharge phase.

####### 8.3.4.5.4.3 DC_PreChargeRes

After receiving the DC_PreChargeReq from the EVCC the SECC sends the DC_PreChargeRes informing the EV about the EVSE status and the present EVSE output voltage.

[V2G20-1282] The EVCC and the SECC shall implement the message elements as defined in Table 63 and Figure 67.

[IMAGE_DESCRIPTION]
Clause context: 8.3.4.5.4.3 DC_PreChargeRes
Caption: Figure 67 — Schema diagram - DC_PreChargeRes | Table 63 — Semantics and type definition for DC_PreChargeRes
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_263_986_809_1191.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of the DC_PreChargeRes message within the ISO 15118-20 protocol.

Detailed description:
This schema diagram details the composition of the DC_PreChargeRes message sent from the SECC to the EVCC during the DC pre-charging phase. It shows the hierarchical relationship between the DC_PreChargeResType and its components, including Header, ResponseCode, and EVSEPresentVoltage, all encapsulated under the v2gci_ct:V2GResponseType extension. This structure is crucial for defining how the EVSE communicates its current status and output voltage to the EV during the pre-charging process.

Entities:
- DC_PreChargeResType
- v2gci_ct:V2GResponseType
- Header
- ResponseCode
- EVSEPresentVoltage

Relations:
- DC_PreChargeResType extends v2gci_ct:V2GResponseType
- DC_PreChargeResType contains Header, ResponseCode, and EVSEPresentVoltage

Protocol elements:
- DC_PreChargeRes
- SECC
- EVCC
- V2GResponseType
- Header
- ResponseCode
- EVSEPresentVoltage

Security observations:
- The inclusion of ResponseCode suggests error handling and status reporting, which is essential for secure communication.
- EVSEPresentVoltage provides critical operational data, requiring integrity and authenticity in transmission.

Attack surface hints:
- Potential tampering with ResponseCode could mislead the EVCC about the SECC's status.
- Manipulation of EVSEPresentVoltage values could lead to unsafe charging conditions.

Protocol relevance:
- This figure is vital for understanding the message structure of DC_PreChargeRes, ensuring correct implementation by both EVCC and SECC.
- It clarifies the necessary components for the EVSE to inform the EV about its status and output voltage during pre-charging.

Visible text:
- DC_PreChargeResType
- v2gci_ct:V2GResponseType (extension)
- Header
- ResponseCode
- EVSEPresentVoltage
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 67 — Schema diagram - DC_PreChargeRes</div>


The elements of this message are used according to Table 63.

<div style="text-align: center;">Table 63 — Semantics and type definition for DC_PreChargeRes</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTyperefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr></table>