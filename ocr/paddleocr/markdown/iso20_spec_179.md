[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 54 — Schema diagram - SessionStopReq | Table 50 — Semantics and type definition for SessionStopReq
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_250_169_847_430.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of the SessionStopReqType message in ISO 15118-20, showing its structure and relationship with other elements.

Detailed description:
This schema diagram illustrates the composition of the SessionStopReqType message within the ISO 15118-20 standard. It shows that SessionStopReqType extends v2gci_ct:V2GRequestType and includes a Header element. Additionally, it contains a ChargingSession element which further includes EVTerminationCode and EVTerminationExplanation. This structure is crucial for defining how an EVCC sends a request to stop a charging session to the SECC.

Entities:
- SessionStopReqType
- v2gci_ct:V2GRequestType
- Header
- ChargingSession
- EVTerminationCode
- EVTerminationExplanation

Relations:
- SessionStopReqType extends v2gci_ct:V2GRequestType
- SessionStopReqType includes Header
- SessionStopReqType includes ChargingSession
- ChargingSession includes EVTerminationCode
- ChargingSession includes EVTerminationExplanation

Protocol elements:
- SessionStopReqType
- v2gci_ct:V2GRequestType
- Header
- ChargingSession
- EVTerminationCode
- EVTerminationExplanation

Security observations:
- The structure ensures that critical information about session termination is encapsulated securely within the message.
- The extension mechanism allows for future-proofing and additional security features.

Attack surface hints:
- Potential tampering with the EVTerminationCode could lead to incorrect session termination actions.
- Manipulation of the Header could disrupt message integrity and authentication.

Protocol relevance:
- This diagram is essential for understanding the structure of the SessionStopReq message, which is fundamental for session management in ISO 15118-20.
- It clarifies the relationship between different elements of the message, aiding in correct implementation and interoperability.

Visible text:
- SessionStopReqType
- v2gci_ct:V2GRequestType (extension)
- Header
- ChargingSession
- EVTerminationCode
- EVTerminationExplanation
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 54 — Schema diagram - SessionStopReq</div>


The elements of this message are used according to Table 50.

<div style="text-align: center;">Table 50 — Semantics and type definition for SessionStopReq</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTypeRefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ChargingSession</td><td style='text-align: center; word-wrap: break-word;'>simpleType:ChargingSessionTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>ChargingSession indicates the intention of the EVCC to either carry out a ServiceRenegotiation(&quot;ServiceRenegotiation&quot;), or to pause (&quot;Pause&quot;) or terminate(&quot;Terminate&quot;) a V2G communication session.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVTerminationCode</td><td style='text-align: center; word-wrap: break-word;'>simpleType:nameTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional:A string in URN notation which shall uniquely identify the reason for termination.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVTerminationExplanation</td><td style='text-align: center; word-wrap: break-word;'>simpleType:descriptionTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional:Indicates the reason for EV termination.</td></tr></table>

NOTE Future revisions of this document will introduce concrete EVTerminationCode values (e.g. urn:iso:std:iso:15118:-20:EVTerminationCode:ChargerConnectorLockFault). However other documents (e.g. IEC 61851-23) might also define similar codes which also can be expressed as URN values for the EVTerminationCode. The URN namespaces will prevent conflicts in the assigned values.

####### 8.3.4.3.10.3 SessionStopRes

After receiving the SessionStopReq of the EVCC the SECC sends the SessionStopRes informing the EVCC if terminating the energy transfer process was successful.

The EVCC and the SECC shall implement the message elements as defined in Table 51 and Figure 55.