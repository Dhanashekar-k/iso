[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 90 — Schema diagram - ACDP_SystemStatusReq | Table 87 — Semantics and type definition for ACDP_SystemStatusReq
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_345_173_909_323.jpg
Diagram type: message_flow
Normative status: illustrative

Short summary:
Illustration of the ACDP_SystemStatusReq message structure within ISO 15118-20, showing its composition and relationship to the ACDP_SystemStatusReqType.

Detailed description:
This diagram illustrates the structure of the ACDP_SystemStatusReq message in the context of ISO 15118-20. It shows that ACDP_SystemStatusReq is composed of two main parts: Header and EVTechnicalStatus, both encapsulated under the ACDP_SystemStatusReqType schema. This representation highlights how the message is organized for communication between EVCC and SECC during system status exchanges, emphasizing the importance of the header information and technical status details of the electric vehicle.

Entities:
- ACDP_SystemStatusReq
- Header
- EVTechnicalStatus
- ACDP_SystemStatusReqType

Relations:
- ACDP_SystemStatusReq contains Header and EVTechnicalStatus
- Header and EVTechnicalStatus are components of ACDP_SystemStatusReqType

Protocol elements:
- ACDP_SystemStatusReq
- ACDP_SystemStatusReqType
- Header
- EVTechnicalStatus
- message structure

Security observations:
- The diagram does not explicitly show security mechanisms but implies that the Header may contain security-related fields necessary for message integrity and authentication.

Attack surface hints:
- Potential vulnerabilities could arise if the Header or EVTechnicalStatus fields are not properly validated, leading to risks such as data tampering or unauthorized access.

Protocol relevance:
- This figure is crucial for understanding the composition of the ACDP_SystemStatusReq message, which plays a key role in exchanging system status information between EVCC and SECC.
- It helps in defining the message format required for interoperability and secure communication in EV charging scenarios.

Visible text:
- ACDP_SystemStatusReq
- ACDP_SystemStatusReqType
- Header
- EVTechnicalStatus
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 90 — Schema diagram - ACDP_SystemStatusReq</div>


The elements of this message are used according to Table 87.

<div style="text-align: center;">Table 87 — Semantics and type definition for ACDP_SystemStatusReq</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTyperefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVTechnicalStatus</td><td style='text-align: center; word-wrap: break-word;'>complexType:EVTechnicalStatusTyperefer to 8.3.5.7.1</td><td style='text-align: center; word-wrap: break-word;'>This element provides detailed EV technical status</td></tr></table>

####### 8.3.4.7.8.3 ACDP\_SystemStatusRes

[V2G20-4012] The EVCC and the SECC shall implement the message elements as defined in Figure 91 and Table 88.

For ACDP charging method the EV positions itself correctly relative to the position of the ACDP. Before the ACDP can be activated the EV becomes immobilized. At the end of the charging process the EV is kept immobilized as long as the ACDP is not at its home position. The driver can control the immobilization request by the EV hand brake or any other technical means. On the other hand, the driver can end the charging process at any time by releasing the hand brake. In this case the mobilization of the EV waits until the ACDP is in home position.