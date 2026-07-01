[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 126 — Schema diagram - ServiceIDListType | Table 123 — Semantics and type definition for ServiceIDListType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_370_166_747_234.jpg
Diagram type: data_structure
Normative status: normative

Short summary:
Illustration of the ServiceIDListType data structure in ISO 15118-20, showing its relationship with multiple ServiceID elements.

Detailed description:
The diagram depicts the ServiceIDListType data structure, which contains a list of up to 16 ServiceID elements. This structure is part of the ISO 15118-20 standard and is used to define a collection of service identifiers within messages exchanged between the EVCC and SECC during EV charging sessions. Each ServiceID represents a unique identifier for a particular service offered or requested in the charging process.

Entities:
- ServiceIDListType
- ServiceID

Relations:
- ServiceIDListType contains 1..16 ServiceID elements

Protocol elements:
- ServiceIDListType
- ServiceID
- message elements

Security observations:
- The structure does not directly imply any security mechanisms but is part of the data integrity required for secure message exchanges.

Attack surface hints:
- Potential tampering with the ServiceID elements could disrupt service identification, though this is mitigated by higher-level security protocols in ISO 15118-20.

Protocol relevance:
- Understanding the ServiceIDListType is crucial for interpreting messages related to service offerings and requests in ISO 15118-20.
- The structure supports the flexibility of defining multiple services within a single message, enhancing the protocol's adaptability.

Visible text:
- ServiceIDListType
- ServiceID
- 1..16
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 126 — Schema diagram - ServiceIDListType</div>


The elements of this message are used according to Table 123.

<div style="text-align: center;">Table 123 — Semantics and type definition for ServiceIDListType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ServiceID</td><td style='text-align: center; word-wrap: break-word;'>simpleType:serviceIDTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>This element identifies a service which has been offered by the SECC in the ServiceDiscoveryRes message.</td></tr></table>

###### 8.3.5.3.30 EMAIDListType

[V2G20-1588] The SECC and the EVCC shall implement this type as defined in Figure 127 and Table 124.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.30 EMAIDListType
Caption: Table 123 — Semantics and type definition for ServiceIDListType | Figure 127 — Schema diagram - EMAIDListType | Table 124 — Semantics and type definition for EMAIDListType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_388_758_730_825.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of EMAIDListType showing its relationship with multiple EMAID elements.

Detailed description:
The diagram illustrates the schema structure of EMAIDListType, which is a container for up to eight EMAID elements. This structure is crucial for defining how multiple EMAIDs can be grouped together within the ISO 15118-20 protocol, particularly for authorization and identification purposes during EV charging sessions. The relationship between EMAIDListType and EMAID is depicted through a multiplicity notation indicating that each EMAIDListType can contain between one and eight EMAID instances.

Entities:
- EMAIDListType
- EMAID

Relations:
- EMAIDListType contains 1..8 EMAID elements

Protocol elements:
- EMAIDListType
- EMAID
- multiplicity notation (1..8)

Security observations:
- The grouping of multiple EMAIDs under EMAIDListType may enhance flexibility in managing different authorization credentials but also increases complexity in validating each EMAID securely.

Attack surface hints:
- Potential risk if an attacker can manipulate the number or content of EMAIDs within EMAIDListType, leading to unauthorized access.

Protocol relevance:
- Understanding the EMAIDListType structure is essential for implementing correct authorization mechanisms in EV charging systems.
- The ability to handle multiple EMAIDs within a single list supports more complex use cases in EVSE-EVCC interactions.

Visible text:
- EMAIDListType
- EMAID
- 1..8
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 127 — Schema diagram - EMAIDListType</div>


The elements of this message are used according to Table 124.

<div style="text-align: center;">Table 124 — Semantics and type definition for EMAIDListType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EMAID</td><td style='text-align: center; word-wrap: break-word;'>simpleType identifierType refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Contains the EMAID as defined in C.1.</td></tr></table>

###### 8.3.5.3.31 EIM_AReqAuthorizationModeType

This type contains all elements of the AuthorizationReq message that are only required in case the authorization mode EIM is chosen.

[V2G20-1875]

The SECC and the EVCC shall implement this type as defined in Table 125 and Figure 128.



EIM\_AReqAuthorizationModeType

<div style="text-align: center;">Figure 128 — Schema diagram - EIM_AReqAuthorizationModeType</div>


<div style="text-align: center;">Table 125 — Semantics and type definition for EIM_AReqAuthorizationModeType</div>
