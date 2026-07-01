available energy may change once the energy transfer has started due to sudden lack of power source, or increase in demand of other consumptions (e.g. other EV arrival). A schedule renegotiation shall be allowed to cope with difficulties encountered, locally or regionally.

Such a schedule renegotiation is included within the communication protocol between EVSE and EV during the energy transfer period. Upper level systems, to be designed in the future, using this protocol, will manage to combine these functions in order to reach the optimum between satisfaction of user needs and other constraints.

####### 8.3.4.3.7.2 ScheduleExchangeReq

By sending the ScheduleExchangeReq message the EVCC provides its energy transfer parameters to the SECC. This message provides status information about the EV and additional energy transfer parameters, like estimated energy amounts for recharging the EV and the point in time the user intends to leave the EVSE.

[V2G20-1267] The EVCC and the SECC shall implement the message elements as defined in Table 44 and Figure 48.

[V2G20-2642] In case scheduled control mode was selected, if there is no DepartureTime information available, the EVCC shall not include this message element in the ScheduleExchangeReq message.

[IMAGE_DESCRIPTION]
Clause context: 8.3.4.3.7.2 ScheduleExchangeReq
Caption: Figure 48 — Schema diagram - ScheduleExchangeReq | Table 44 — Semantics and type definition for ScheduleExchangeReq
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_150_749_948_1005.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of ScheduleExchangeReqType showing its structure and relationship with other message types in ISO 15118-20.

Detailed description:
The diagram illustrates the schema structure of ScheduleExchangeReqType, which extends v2gci_ct:V2GRequestType. It includes a Header component and specifies MaximumSupportingPoints. The diagram further details two control modes: Dynamic_SEReqControlMode and Scheduled_SEReqControlMode, indicating their role within the ScheduleExchangeReq message. This schema is crucial for defining the message format used during schedule exchange between EVCC and SECC.

Entities:
- ScheduleExchangeReqType
- v2gci_ct:V2GRequestType
- Header
- MaximumSupportingPoints
- Dynamic_SEReqControlMode
- Scheduled_SEReqControlMode

Relations:
- ScheduleExchangeReqType extends v2gci_ct:V2GRequestType
- Header is a component of ScheduleExchangeReqType
- MaximumSupportingPoints is specified under ScheduleExchangeReqType
- Dynamic_SEReqControlMode and Scheduled_SEReqControlMode are sub-elements under ScheduleExchangeReqType

Protocol elements:
- ScheduleExchangeReqType
- V2GRequestType
- Header
- MaximumSupportingPoints
- Dynamic_SEReqControlMode
- Scheduled_SEReqControlMode

Security observations:
- The schema does not directly indicate security mechanisms but defines the structure of messages that could be secured using TLS or other cryptographic methods as per ISO 15118-20.

Attack surface hints:
- Potential vulnerabilities may arise from improper implementation of the message structure, leading to parsing errors or injection attacks.
- External trust boundaries exist where the message is transmitted between EVCC and SECC.

Protocol relevance:
- This schema is essential for understanding how the ScheduleExchangeReq message is constructed and exchanged between EVCC and SECC in ISO 15118-20.
- It provides clarity on the required message elements, aiding in the correct implementation of the protocol.

Visible text:
- ScheduleExchangeReqType
- v2gci_ct:V2GRequestType (extension)
- Header
- MaximumSupportingPoints
- Dynamic_SEReqControlMode
- Scheduled_SEReqControlMode
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 48 — Schema diagram - ScheduleExchangeReq</div>


The elements of this message are used according to Table 44.

<div style="text-align: center;">Table 44 — Semantics and type definition for ScheduleExchangeReq</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTypeRefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>MaximumSupportingPoints</td><td style='text-align: center; word-wrap: break-word;'>simpleType:maxSupportingPointsScheduleTupleTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Indicates the maximal number of entries in the sub-elements of a ScheduleTuple, where it applies to all elements of PowerScheduleType and PriceRuleType.The SECC can transmit up to the maximum number of entries defined in this parameter.</td></tr></table>