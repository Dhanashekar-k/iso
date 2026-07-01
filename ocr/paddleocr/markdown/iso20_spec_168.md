NOTE 3 V2G20-2123 implies that in case DC was selected as the energy transfer mode, the EVCC will skip DC_CableCheck and DC_PreCharge, similar to V2G20-2122.

###### 8.3.4.3.8 PowerDeliveryReq/Res

####### 8.3.4.3.8.1 PowerDeliveryReq/Res handling

The power delivery message exchange marks the point in time when the EVSE provides voltage to its output power outlet and the EV can start the power transfer.

[V2G20-1260] The value of the ScheduleTupleID element shall be equal to one of the values of the ScheduleTupleID elements (see 8.3.5.3.17) in the list of ScheduleTuple elements (see 8.3.5.3.15) provided in the ScheduleExchangeRes message (see 8.3.4.4.2.3).

[V2G20-1065] If the BPT service was selected in either AC or DC and the reverse power transfer system requires HLC-based control of switching electricity power channels, the parameter BPT_ChannelSelection of PowerDeliveryReq shall be applied.

8.3.4.3.8.2 PowerDeliveryReq

By sending the PowerDeliveryReq the EVCC requests the SECC to provide power. The EVCC also transmits the EVPowerProfile it will follow during the energy transfer process. Additionally, the EVCC can request the SECC to enter a standby or pause period.

NOTE 1 The point in time this message is sent does not necessarily correlate with the start of the energy transfer process. Based on the negotiated EVPowerProfile, the EV could request to start the power flow at a later point in time.

[V2G20-1068]

In scheduled control mode, any standby period initiated by the EVCC shall be indicated as zero power period in the currently applied EVPowerProfile, sent in the latest PowerDeliveryReq with ChargeProgress set to "Start", "Standby", "Stop" or "Pause".



A "zero power" period in an EVPowerProfile does not require a pause to be initiated. Only if a pause is requested by the EVCC shall the applied EVPowerProfile indicate this accordingly.

[V2G20-1261] The EVCC and the SECC shall implement the message elements as defined in Table 46 and Figure 50.

[IMAGE_DESCRIPTION]
Clause context: 8.3.4.3.8.1 PowerDeliveryReq/Res handling
Caption: Figure 50 — Schema diagram - PowerDeliveryReq
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_327_1129_908_1440.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of PowerDeliveryReqType within the ISO 15118-20 protocol, showing its relationship with V2GRequestType and its constituent elements.

Detailed description:
This schema diagram details the composition of the PowerDeliveryReqType message as part of the ISO 15118-20 standard. It extends v2gci_ct:V2GRequestType and includes a Header element. The diagram further decomposes PowerDeliveryReqType into EVProcessing, ChargeProgress, EVPowerProfile, and BPT_ChannelSelection elements, highlighting their hierarchical relationship and the optional nature of EVPowerProfile and BPT_ChannelSelection through dashed lines.

Entities:
- PowerDeliveryReqType
- v2gci_ct:V2GRequestType
- Header
- EVProcessing
- ChargeProgress
- EVPowerProfile
- BPT_ChannelSelection

Relations:
- PowerDeliveryReqType extends v2gci_ct:V2GRequestType
- PowerDeliveryReqType contains Header, EVProcessing, ChargeProgress, EVPowerProfile, and BPT_ChannelSelection
- EVPowerProfile and BPT_ChannelSelection are optional elements

Protocol elements:
- PowerDeliveryReqType
- V2GRequestType
- Header
- EVProcessing
- ChargeProgress
- EVPowerProfile
- BPT_ChannelSelection
- message extension
- optional elements

Security observations:
- The schema does not directly address security features but implies the need for secure transmission of PowerDeliveryReqType as part of the broader ISO 15118-20 protocol which includes TLS and other security mechanisms.

Attack surface hints:
- Potential vulnerabilities could arise from improper implementation of optional elements like EVPowerProfile and BPT_ChannelSelection, affecting the integrity of the power delivery request.

Protocol relevance:
- This figure is crucial for understanding how the PowerDeliveryReqType message is structured and extended within the ISO 15118-20 protocol.
- It clarifies the relationship between PowerDeliveryReqType and other message types, aiding in correct message construction and parsing.

Visible text:
- PowerDeliveryReqType
- v2gci_ct:V2GRequestType (extension)
- Header
- EVProcessing
- ChargeProgress
- EVPowerProfile
- BPT_ChannelSelection
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 50 — Schema diagram - PowerDeliveryReq</div>


The elements of this message are used according to Table 46.