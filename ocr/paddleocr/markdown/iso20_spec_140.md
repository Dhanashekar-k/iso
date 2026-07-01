During conductive charging applying communication via PLC, the conductive connection, e.g. of the charging cable, needs be maintained throughout a service session, including both pause and standby periods.

The example in Figure 34 shows two V2G communication sessions separated by a pause period and a standby period during the latter V2G communication session, illustrating their relation over time to the TCP/TLS connections, the data link establishment, the service session, and the power transfer between EV and EVSE.

For safety reasons to enter a standby period in DC or WPT, an EV will gradually decrease the current to 0A before sending a PowerDeliveryReq message with ChargeProgress set to "Standby".

An EV or EVSE may want to change the charging service or the prior agreed charging schedule in the same communication session, therefore the "renegotiation" concept is introduced. Two types of renegotiation are set. The first one is the "ServiceRenegotiation" as a means to change the charging service. The second one is the "ScheduleRenegotiation" as an option to change the prior agreed schedules. For further information see Annex F.

[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 34 — Example of V2G communication session handling
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_136_623_1099_1055.jpg
Diagram type: sequence_diagram
Normative status: illustrative

Short summary:
Illustrates a V2G communication session handling example showing session setup, power transfer, pause, standby, and termination phases.

Detailed description:
This sequence diagram exemplifies the lifecycle of a V2G communication session under ISO 15118-20, detailing the interaction between the EVCC and SECC through various phases including setup, power transfer, pause, standby, and termination. It highlights the use of SessionSetupReq, PowerDeliveryReq, and SessionStopReq messages with specific ChargeProgress and ChargingSession parameters. The diagram also shows the establishment and closure of TLS connections during different phases of the session.

Entities:
- EVCC
- SECC
- V2G communication session
- TLS connection
- data link
- service session

Relations:
- EVCC sends SessionSetupReq to SECC
- SECC responds with SessionSetupRes
- EVCC sends PowerDeliveryReq to start, stop, pause, or set standby
- SECC responds with PowerDeliveryRes
- EVCC sends SessionStopReq to terminate the session
- TLS connection is established and closed during session phases

Protocol elements:
- SessionSetupReq
- PowerDeliveryReq
- SessionStopReq
- ChargeProgress=start|stop|standby
- ChargingSession=pause|terminate
- SessionID=0|23
- V2G communication session
- TLS connection
- data link
- service session

Security observations:
- TLS connection is used for secure communication between EVCC and SECC
- SessionID is used to uniquely identify each communication session
- ChargeProgress and ChargingSession parameters control the state of the charging process securely

Attack surface hints:
- Potential interception or tampering of TLS connections
- Possible manipulation of SessionID for session hijacking
- Risk of unauthorized changes to ChargeProgress and ChargingSession parameters

Protocol relevance:
- This figure is crucial for understanding the sequence of messages and states in a V2G communication session.
- It demonstrates how the EVCC and SECC manage power delivery and session states securely.
- The example helps in comprehending the renegotiation concepts for changing services or schedules within the same session.

Visible text:
- SessionSetupReq (SessionID=0)
- PowerDeliveryReq (ChargeProgress=start)
- SessionStopReq (ChargingSession=pause)
- PowerDeliveryReq (ChargeProgress=stop)
- SessionSetupReq (SessionID=23)
- PowerDeliveryReq (ChargeProgress=standby)
- SessionStopReq (ChargingSession=terminate)
- V2G communication session (SessionID = 23)
- TLS session closed
- new TLS session initiated
- plug in
- plug out
- time
- setup
- power transfer
- pause
- standby
- data link
- service session
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 34 — Example of V2G communication session handling</div>


#### 8.3.2 General

This subclause and the subclauses within describe the messages of the V2G messages and their contents.

[V2G20-2314] Whenever a requirement only refers to ChargeParameterDiscoveryReq/Res, this requirement applies to all energy transfer mode specific extensions, e.g. DC_ChargeParameterDiscoveryReq/Res.

[V2G20-2315] Whenever a requirement only refers to ChargeLoopReq/Res, this requirement applies to all energy transfer mode specific extensions, e.g. DC_ChargeLoopReq/Res.

The application layer message set defined in this document is signalized by the XML schema namespace "urn:iso:std:iso:15118:-20". Refer to the XML schema definition in Annex A for details relative to sub-namespace definitions used for the message definition and for the XML schema code.

#### 8.3.3 Header definition

##### 8.3.3.1 General