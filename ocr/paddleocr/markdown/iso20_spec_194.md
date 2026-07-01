
<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td rowspan="2">EVSEProcessing</td><td style='text-align: center; word-wrap: break-word;'>simpleType: processingType</td><td rowspan="2">Parameter indicating that the EVSE has finished the processing that was initiated after the DC_CableCheckReq or if the EVSE is still processing at the time, the response message was sent.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>enumeration refer to Annex A for the type definition</td></tr></table>

NOTE By using the EVSEProcessing parameter, the EVSE can indicate to the EVCC that the processing is not finished but a response message is sent to fulfil the timeout and performance requirements defined in 8.5.4. This allows continuing the communication session while fulfilling the performance and timeout requirements.

###### 8.3.4.5.4 DC_PreChargeReq/Res

####### 8.3.4.5.4.1 DC_PreChargeReq/Res handling

PreCharge is used for adjusting the EVSE output voltage to the EV battery voltage.

####### 8.3.4.5.4.2 DC_PreChargeReq

The DC_PreChargeReq is used to start the Pre Charge process from EV side.

[V2G20-1281] The EVCC and the SECC shall implement the message elements as defined in Table 62 and Figure 66.

[IMAGE_DESCRIPTION]
Clause context: 8.3.4.5.4.2 DC_PreChargeReq
Caption: Figure 66 — Schema diagram - DC_PreChargeReq
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_334_734_890_993.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of the DC_PreChargeReqType message structure within the ISO 15118-20 protocol.

Detailed description:
This schema diagram illustrates the structure of the DC_PreChargeReqType message, which is an extension of v2gci_ct:V2GRequestType. It includes a Header component and three main data elements: EVProcessing, EVPresentVoltage, and EVTargetVoltage. This message is crucial for initiating the Pre-Charge process from the EV side during DC charging sessions, ensuring proper voltage alignment between the EV and the charging station.

Entities:
- DC_PreChargeReqType
- v2gci_ct:V2GRequestType
- Header
- EVProcessing
- EVPresentVoltage
- EVTargetVoltage

Relations:
- DC_PreChargeReqType extends v2gci_ct:V2GRequestType
- Header is a component of DC_PreChargeReqType
- EVProcessing, EVPresentVoltage, and EVTargetVoltage are child elements under DC_PreChargeReqType

Protocol elements:
- DC_PreChargeReqType
- v2gci_ct:V2GRequestType
- Header
- EVProcessing
- EVPresentVoltage
- EVTargetVoltage

Security observations:
- The schema does not directly indicate security mechanisms but implies the need for secure transmission of voltage-related parameters to prevent tampering.
- The use of a structured message format supports integrity checks and validation at the receiver side.

Attack surface hints:
- Potential manipulation of voltage parameters could lead to safety issues or damage to the charging infrastructure.
- External interfaces where this message is transmitted may require additional security measures like encryption and authentication.

Protocol relevance:
- This figure is essential for understanding the message structure required for the Pre-Charge process in DC charging.
- It provides clarity on how the EVCC and SECC should implement the message elements as per ISO 15118-20 specifications.

Visible text:
- DC_PreChargeReqType
- v2gci_ct:V2GRequestType (extension)
- Header
- EVProcessing
- EVPresentVoltage
- EVTargetVoltage
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 66 — Schema diagram - DC_PreChargeReq</div>


The elements of this message are used according to Table 62.