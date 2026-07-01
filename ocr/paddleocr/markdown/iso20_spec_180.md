[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 55 — Schema diagram - SessionStopRes | Table 51 — Semantics and type definition for SessionStopRes
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_338_173_868_323.jpg
Diagram type: message_flow
Normative status: normative

Short summary:
Schema diagram illustrating the structure of SessionStopResType within the ISO 15118-20 protocol.

Detailed description:
This schema diagram details the composition of the SessionStopResType message, which is part of the ISO 15118-20 protocol's message exchange between the EVCC and SECC during session termination. It shows SessionStopResType extending v2gci_ct:V2GResponseType, including Header and ResponseCode elements. This structure is crucial for defining how session stop responses are formatted and transmitted securely.

Entities:
- SessionStopResType
- v2gci_ct:V2GResponseType
- Header
- ResponseCode

Relations:
- SessionStopResType extends v2gci_ct:V2GResponseType
- SessionStopResType includes Header and ResponseCode

Protocol elements:
- SessionStopResType
- v2gci_ct:V2GResponseType
- Header
- ResponseCode
- message extension

Security observations:
- The inclusion of Header suggests potential for secure message framing, possibly involving authentication and integrity checks.
- ResponseCode indicates status reporting, which is essential for error handling and protocol compliance.

Attack surface hints:
- Potential tampering with ResponseCode could mislead session termination status.
- Header may contain metadata vulnerable to interception or alteration.

Protocol relevance:
- Understanding SessionStopResType is vital for implementing correct session termination logic in EV charging systems.
- The diagram clarifies the message structure necessary for interoperability between EVCC and SECC.

Visible text:
- SessionStopResType
- v2gci_ct:V2GResponseType (extension)
- Header
- ResponseCode
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 55 — Schema diagram - SessionStopRes</div>


The elements of this message are used according to Table 51.

<div style="text-align: center;">Table 51 — Semantics and type definition for SessionStopRes</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTypeRefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ResponseCode</td><td style='text-align: center; word-wrap: break-word;'>simpleType:responseCodeTypeenumerationrefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>ResponseCode indicating the acknowledgment status of any of the V2G messages received by the SECC.</td></tr></table>

[V2G20-1080] After confirming a SessionStopReq with ChargingSession set to "Terminate", by a SessionStopRes with ResponseCode set to "OK", the SECC shall discard all session related information such as session ID, selected charge service or authorization details.

NOTE If a session is terminated it cannot be resumed even if the physical connection has not been disconnected. Any following session can be considered as a new session, requiring a new session ID.

###### 8.3.4.3.11 MeteringConfirmationReq/Res

####### 8.3.4.3.11.1 MeteringConfirmationReq/Res handling

When sending a MeteringConfirmationReq message the EVCC acknowledges that the data elements SessionID, MeterInfo, receipt and the ScheduleTupleID included in the charge loop message prior to this request have been received from the SECC.

Since the EVCC needs to sign the data using the contract certificate's private key, also used for authorization of the services in the currently active V2G communication/service session, the EVCC can only provide this acknowledgement in case PnC is used as the authorization mode. The EVCC cannot provide this acknowledgement when EIM is used as the authorization service.

[V2G20-2704] MeteringConfirmation shall only be used when PnC was selected as the authorization mode during AuthorizationReq.

[V2G20-902] The element MeterInfo sent by the SECC in the message ChargeLoopRes shall be the amount of energy charged during the current service session.

NOTE 1 This would allow the EVCC in general to analyze the meter reading, if it wishes to do so.

[V2G20-1833] If the EVSE is equipped with metering technology and the capability to provide MeterInfo data is supported, then the SECC shall provide initial MeterInfo in the very