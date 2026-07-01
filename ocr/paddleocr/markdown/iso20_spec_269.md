###### 8.3.5.3.21 ServiceParameterListType

[V2G20-1331] The EVCC and the SECC shall implement this type as defined in Table 115 and Figure 118.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.21 ServiceParameterListType
Caption: Figure 118 — Schema diagram - ServiceParameterListType | Table 115 — Semantics and type definition for ServiceParameterListType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_317_290_800_357.jpg
Diagram type: generic_technical_figure
Normative status: illustrative

Short summary:
Illustration of the relationship between ServiceParameterListType and ParameterSetType in ISO 15118-20.

Detailed description:
The figure visually represents the composition of ServiceParameterListType, which contains multiple instances of ParameterSetType. It indicates that a ServiceParameterListType can hold up to 32 ParameterSetType elements, suggesting a structured way to define service parameters within the EV charging communication protocol. This relationship is crucial for defining the parameters exchanged between EVCC and SECC during service discovery and configuration phases.

Entities:
- ServiceParameterListType
- ParameterSetType

Relations:
- ServiceParameterListType contains 1..32 instances of ParameterSetType

Protocol elements:
- ServiceParameterListType
- ParameterSetType
- composition relationship

Security observations:
- The structure implies that service parameters are well-defined and bounded, which can help in validating incoming data and mitigating injection attacks.

Attack surface hints:
- Potential risk if the number of ParameterSetType exceeds the defined limit, leading to buffer overflow vulnerabilities.

Protocol relevance:
- This figure is essential for understanding how service parameters are organized and transmitted in ISO 15118-20, impacting the interoperability and security of EV charging communications.

Visible text:
- ServiceParameterListType
- ParameterSet
- 1..32
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 118 — Schema diagram - ServiceParameterListType</div>


The elements of this message are used according to Table 115.

<div style="text-align: center;">Table 115 — Semantics and type definition for ServiceParameterListType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td rowspan="2">ParameterSet</td><td style='text-align: center; word-wrap: break-word;'>complexType:</td><td rowspan="2">Defines parameters for a specific serviceID received from the SECC in the ServiceDiscoveryRes message.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ParameterSetType refer to 8.3.5.3.22</td></tr></table>

###### 8.3.5.3.22 ParameterSetType

[V2G20-1332] The EVCC and the SECC shall implement this type as defined in Table 116 and Figure 119.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.22 ParameterSetType
Caption: Table 115 — Semantics and type definition for ServiceParameterListType | Figure 119 — Schema diagram - ParameterSetType | Table 116 — Semantics and type definition for ParameterSetType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_333_802_784_918.jpg
Diagram type: architecture_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of ParameterSetType in ISO 15118-20, showing its relationship with ParameterSetID and Parameter.

Detailed description:
This schema diagram represents the structure of ParameterSetType within the ISO 15118-20 standard. It shows that ParameterSetType contains a ParameterSetID and up to 32 Parameters. This structure is crucial for defining service parameters exchanged between the EVCC and SECC during charging sessions. The diagram visually clarifies the composition and cardinality constraints of ParameterSetType, aiding in the implementation and validation of parameter sets in EV charging communications.

Entities:
- ParameterSetType
- ParameterSetID
- Parameter

Relations:
- ParameterSetType contains ParameterSetID
- ParameterSetType contains 1..32 Parameters

Protocol elements:
- ParameterSetType
- ParameterSetID
- Parameter
- cardinality constraints

Security observations:
- The structure ensures controlled data exchange, limiting the number of parameters to prevent potential data overload or misuse.
- Proper implementation of ParameterSetType is essential for maintaining integrity and consistency in EV charging parameter exchanges.

Attack surface hints:
- Potential risks if the number of Parameters exceeds the defined limit, leading to buffer overflow or denial-of-service attacks.
- Trust boundary exists between the EVCC and SECC regarding the accurate interpretation and validation of ParameterSetType contents.

Protocol relevance:
- Understanding ParameterSetType is vital for implementing correct service parameter handling in EV charging protocols.
- The diagram aids in ensuring compliance with ISO 15118-20 specifications for ParameterSetType usage.

Visible text:
- ParameterSetType
- ParameterSetID
- Parameter
- 1..32
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 119 — Schema diagram - ParameterSetType</div>


The elements of this message are used according to Table 116.

<div style="text-align: center;">Table 116 — Semantics and type definition for ParameterSetType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ParameterSetID</td><td style='text-align: center; word-wrap: break-word;'>simpleType:serviceIDTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>This element is used to select a specific parameter set for a specific ServiceID when selecting a service using the ServiceSelectionReq message.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Parameter</td><td style='text-align: center; word-wrap: break-word;'>complexType:ParameterTyperefer to 8.3.5.3.23</td><td style='text-align: center; word-wrap: break-word;'>This element is used by the SECC to indicate which service specific parameters can be selected for a certain service using the ParameterSetID.The number of Parameter elements is limited to 32.</td></tr></table>

###### 8.3.5.3.23 ParameterType

[V2G20-1333] The EVCC and the SECC shall implement this type as defined in Table 117 and Figure 120.