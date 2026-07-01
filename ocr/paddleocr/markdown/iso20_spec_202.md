<div style="text-align: center;">Table 66 — Semantics and type definition for DC_WeldingDetectionReq</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTyperefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVProcessing</td><td style='text-align: center; word-wrap: break-word;'>simpleType:processingTypeenumerationrefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Parameter that indicates the stop of the DC_WeldingDetection process by the EV. When the EV wants to continue in the Sequence, the EVProcessing is set to &quot;Finished&quot;, while still running it is set to &quot;Ongoing&quot;.</td></tr></table>

####### 8.3.4.5.6.3 DC_WeldingDetectionRes

After receiving the DC_WeldingDetectionReq from the EVCC, the SECC sends the Welding Detection Response informing the EV about the EVSE status and the present EVSE output voltage.

[V2G20-1286] The EVCC and the SECC shall implement the message elements as defined in Table 67 and Figure 71.

[IMAGE_DESCRIPTION]
Clause context: 8.3.4.5.6.3 DC_WeldingDetectionRes
Caption: Figure 71 — Schema diagram - DC_WeldingDetectionRes | Table 67 — Semantics and type definition for DC_WeldingDetectionRes
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_301_722_908_935.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of DC_WeldingDetectionResType showing its relationship with V2GResponseType and included elements.

Detailed description:
The diagram illustrates the schema structure of DC_WeldingDetectionResType, which extends v2gci_ct:V2GResponseType. It includes a Header, ResponseCode, and EVSEPresentVoltage as part of the message structure. This schema defines how the SECC responds to the EVCC's DC_WeldingDetectionReq, providing information about the EVSE status and output voltage.

Entities:
- DC_WeldingDetectionResType
- v2gci_ct:V2GResponseType
- Header
- ResponseCode
- EVSEPresentVoltage

Relations:
- DC_WeldingDetectionResType extends v2gci_ct:V2GResponseType
- v2gci_ct:V2GResponseType contains Header, ResponseCode, and EVSEPresentVoltage

Protocol elements:
- DC_WeldingDetectionResType
- V2GResponseType
- Header
- ResponseCode
- EVSEPresentVoltage
- message extension

Security observations:
- The schema ensures consistent message structure for secure communication between EVCC and SECC.
- Extension of V2GResponseType allows for standardized message handling.

Attack surface hints:
- Potential tampering with EVSEPresentVoltage could mislead the EVCC about the EVSE status.
- Manipulation of ResponseCode might affect the EVCC's interpretation of the SECC's response.

Protocol relevance:
- This schema is crucial for defining the correct format of the DC_WeldingDetectionRes message in ISO 15118-20.
- Understanding this structure is essential for implementing compliant EVCC and SECC message exchanges.

Visible text:
- DC_WeldingDetectionResType
- v2gci_ct:V2GResponseType (extension)
- Header
- ResponseCode
- EVSEPresentVoltage
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 71 — Schema diagram - DC_WeldingDetectionRes</div>


The elements of this message are used according to Table 67.

<div style="text-align: center;">Table 67 — Semantics and type definition for DC_WeldingDetectionRes</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTypeRefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ResponseCode</td><td style='text-align: center; word-wrap: break-word;'>simpleType:responseCodeTypeenumerationrefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>ResponseCode indicating the acknowledgment status of any of the V2G messages received by the SECC.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSEPresentVoltage</td><td style='text-align: center; word-wrap: break-word;'>complexTypeRationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Present voltage as measured by the EVSE</td></tr></table>

##### 8.3.4.6 WPT messages

###### 8.3.4.6.1 Overview