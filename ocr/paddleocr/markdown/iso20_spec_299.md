The elements of this message are used according to Table 151.

<div style="text-align: center;">Table 151 — Semantics and type definition for AdditionalServiceListType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>AdditionalSelectedServices</td><td style='text-align: center; word-wrap: break-word;'>complexType:AdditionalServicesTypeRefer to 8.3.5.3.58</td><td style='text-align: center; word-wrap: break-word;'>A set of price rules for optional services (e.g. valet, carwash)</td></tr></table>

###### 8.3.5.3.58 Additional Service Type

This type represents rules used to describe any additional services that have already been selected, such as valet or carwash.

[V2G20-1925]

The SECC and the EVCC shall implement this type as defined in Figure 161 and Table 152.



[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.58 Additional Service Type
Caption: Figure 161 — Schema diagram - Additional Service Type | Table 152 — Semantics and type definition for AdditionalServiceType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_327_615_789_706.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of AdditionalServiceType showing its relationship with ServiceName and ServiceFee.

Detailed description:
The diagram illustrates the schema structure of AdditionalServiceType within the ISO 15118-20 framework. It shows that AdditionalServiceType has a direct relationship with ServiceName and ServiceFee, indicating that these elements are part of the data structure used to define additional services during EV charging sessions. This schema is crucial for defining how additional services, such as valet or carwash, are communicated between the EVCC and SECC.

Entities:
- AdditionalServiceType
- ServiceName
- ServiceFee

Relations:
- AdditionalServiceType contains ServiceName
- AdditionalServiceType contains ServiceFee

Protocol elements:
- AdditionalServiceType
- ServiceName
- ServiceFee

Security observations:
- The schema does not directly indicate security mechanisms but implies that data integrity and confidentiality should be maintained for AdditionalServiceType and its components.

Attack surface hints:
- Potential tampering with ServiceName or ServiceFee could lead to unauthorized service requests or fee manipulations.

Protocol relevance:
- Understanding this schema is essential for implementing the correct data structures for additional services in EV charging protocols.
- It ensures interoperability between EVCC and SECC when handling additional services.

Visible text:
- AdditionalServiceType
- ServiceName
- ServiceFee
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 161 — Schema diagram - Additional Service Type</div>


The elements of this message are used according to Table 152.

<div style="text-align: center;">Table 152 — Semantics and type definition for AdditionalServiceType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ServiceName</td><td style='text-align: center; word-wrap: break-word;'>simpleType:nameTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Human readable string to identify the service</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ServiceFee</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTypeRefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Cost of the service</td></tr></table>

[V2G20-1916] Each ServiceName shall be unique.

###### 8.3.5.3.59 ReceiptType

This type details a transaction in the session, providing a time anchor, and information on energy costs, occupancy costs, overstay costs, taxes, and any additional services.

[V2G20-1917]

The SECC and the EVCC shall implement this type as defined in Figure 162 and Table 153.

