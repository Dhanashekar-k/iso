
<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td rowspan="2">SelectedService</td><td style='text-align: center; word-wrap: break-word;'>complexType:</td><td rowspan="2">This element is used to indicate the selected ServiceID and the associated parameterSet.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>SelectedServiceType refer to 8.3.5.3.25</td></tr></table>

<div style="text-align: center;">8.3.5.3.25 SelectedServiceType</div>


[V2G20-1335] The EVCC and the SECC shall implement this type as defined in Table 119 and Figure 122.

[IMAGE_DESCRIPTION]
Clause context:
Caption: 8.3.5.3.25 SelectedServiceType | Figure 122 — Schema diagram - SelectedServiceType | Table 119 — Semantics and type definition for SelectedServiceType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_327_448_790_539.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of the SelectedServiceType data structure in ISO 15118-20.

Detailed description:
This schema diagram illustrates the structure of the SelectedServiceType, which is a critical component in defining selected services during EV charging sessions. It shows that SelectedServiceType contains two main elements: ServiceID and ParameterSetID. This structure is essential for the EVCC and SECC to communicate about the chosen service parameters within the ISO 15118-20 protocol.

Entities:
- SelectedServiceType
- ServiceID
- ParameterSetID

Relations:
- SelectedServiceType includes ServiceID
- SelectedServiceType includes ParameterSetID

Protocol elements:
- SelectedServiceType
- ServiceID
- ParameterSetID

Security observations:
- The structure ensures clear identification of services and parameters, reducing ambiguity in service selection.
- Proper implementation of this schema is crucial for maintaining integrity in service negotiation.

Attack surface hints:
- Potential tampering with ServiceID or ParameterSetID could lead to unauthorized service usage.
- External validation mechanisms should ensure the integrity of these fields.

Protocol relevance:
- Understanding this schema is vital for implementing correct service selection logic in EVCC and SECC.
- It forms the basis for interpreting service-related messages in ISO 15118-20.

Visible text:
- SelectedServiceType
- ServiceID
- ParameterSetID
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 122 — Schema diagram - SelectedServiceType</div>


The elements of this message are used according to Table 119.

<div style="text-align: center;">Table 119 — Semantics and type definition for SelectedServiceType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ServiceID</td><td style='text-align: center; word-wrap: break-word;'>simpleType: serviceIDType refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Unique identifier of the service</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ParameterSetID</td><td style='text-align: center; word-wrap: break-word;'>simpleType: serviceIDType refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>This element is used to select a specific parameter set for a specific ServiceID when selecting a service using the ServiceSelectionReq message.</td></tr></table>

###### 8.3.5.3.26 EVSEStatusType

[V2G20-1338]

The EVCC and the SECC shall implement this type as defined in Table 120 and Figure 123.



[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.26 EVSEStatusType
Caption: Figure 123 — Schema diagram - EVSEStatusType | Table 120 — Semantics and type definition for EVSEStatusType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_317_1132_800_1223.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of EVSEStatusType showing its components NotificationMaxDelay and EVSENotification.

Detailed description:
The schema diagram illustrates the structure of the EVSEStatusType as defined within the ISO 15118-20 standard. It shows that EVSEStatusType contains two main elements: NotificationMaxDelay and EVSENotification. This visualization supports the implementation details for both EVCC and SECC as per the standard's requirements.

Entities:
- EVSEStatusType
- NotificationMaxDelay
- EVSENotification

Relations:
- EVSEStatusType includes NotificationMaxDelay
- EVSEStatusType includes EVSENotification

Protocol elements:
- EVSEStatusType
- NotificationMaxDelay
- EVSENotification

Security observations:
- No explicit security mechanisms are depicted in this schema diagram.
- The components of EVSEStatusType may carry sensitive information requiring secure transmission.

Attack surface hints:
- Potential tampering with NotificationMaxDelay could affect timing-related aspects of EVSE operations.
- Manipulation of EVSENotification might impact status updates between EVCC and SECC.

Protocol relevance:
- Understanding the composition of EVSEStatusType is crucial for correct implementation of status reporting in EV charging sessions.
- The diagram clarifies how EVSEStatusType should be structured, aiding interoperability between EVCC and SECC.

Visible text:
- EVSEStatusType
- NotificationMaxDelay
- EVSENotification
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 123 — Schema diagram - EVSEStatusType</div>


The elements of this message are used according to Table 120.

<div style="text-align: center;">Table 120 — Semantics and type definition for EVSEStatusType</div>
