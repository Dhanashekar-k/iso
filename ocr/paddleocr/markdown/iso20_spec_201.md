[V2G20-1275] In case EVCC selects the dynamic control mode with the service parameter MobilityNeedsMode set to "2", the SECC shall send a departure time in DC_ChargeLoopRes if it intends to update the DepartureTime sent in the latest ScheduleExchangeRes message.

[V2G20-2654] The absolute value of the following elements, if provided within any DC energy transfer control loop message, shall be less than or equal to the absolute value of the same element provided earlier in the DC_ChargeParameterDiscovery message pair:

– EVSEMaximumChargeCurrent

– EVSEMaximumDischargeCurrent

– EVSEMaximumVoltage

– EVSEMaximumChargePower

– EVSEMaximumDischargePower

## [V2G20-2655]

The absolute value of the following elements, if provided within any DC energy transfer control loop message, shall be higher than or equal to the absolute value of the same element provided earlier in the DC_ChargeParameterDiscovery message pair:

– EVSEMinimumChargeCurrent

– EVSEMinimumDischargeCurrent

– EVSEMinimumVoltage

– EVSEMinimumChargePower

– EVSEMinimumDischargePower

###### 8.3.4.5.6 DC_WeldingDetectionReq/Res

####### 8.3.4.5.6.1 DC_WeldingDetectionReq/Res handling

The Welding Detection messages described in this subclause allow to implement the Welding Detection mechanism according to IEC 61851-23.

####### 8.3.4.5.6.2 DC_WeldingDetectionReq

By sending the DC_WeldingDetectionReq the EV requests welding detection on EVSE side.

[V2G20-1285] The EVCC and the SECC shall implement the message elements as defined in Table 66 and Figure 70.

[IMAGE_DESCRIPTION]
Clause context: 8.3.4.5.6.2 DC_WeldingDetectionReq
Caption: Figure 70 — Schema diagram - DC_WeldingDetectionReq
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_238_1184_834_1347.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of DC_WeldingDetectionReqType within the ISO 15118-20 protocol.

Detailed description:
This schema diagram illustrates the structure of the DC_WeldingDetectionReqType message, which is an extension of v2gci_ct:V2GRequestType. It shows the relationship between the DC_WeldingDetectionReqType and its components, including Header and EVProcessing. This message is sent by the EVCC to request welding detection on the EVSE side, as part of the ISO 15118-20 protocol's message flow.

Entities:
- DC_WeldingDetectionReqType
- v2gci_ct:V2GRequestType
- Header
- EVProcessing

Relations:
- DC_WeldingDetectionReqType extends v2gci_ct:V2GRequestType
- DC_WeldingDetectionReqType contains Header
- DC_WeldingDetectionReqType contains EVProcessing

Protocol elements:
- DC_WeldingDetectionReqType
- v2gci_ct:V2GRequestType
- Header
- EVProcessing
- message elements

Security observations:
- The schema does not directly indicate security mechanisms but implies the need for secure transmission of message elements as per ISO 15118-20 requirements.

Attack surface hints:
- Potential vulnerabilities could arise if the message structure is not properly validated, leading to injection attacks or malformed messages.

Protocol relevance:
- This figure is crucial for understanding the composition of the DC_WeldingDetectionReq message, which is essential for the EVSE to perform welding detection.
- It provides insight into how the message fits into the broader V2GRequestType hierarchy, ensuring compatibility and proper implementation.

Visible text:
- DC_WeldingDetectionReqType
- v2gci_ct:V2GRequestType (extension)
- Header
- EVProcessing
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 70 — Schema diagram - DC_WeldingDetectionReq</div>


The elements of this message are used according to Table 66.