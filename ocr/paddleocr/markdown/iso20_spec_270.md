[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 120 — Schema diagram - ParameterType | Table 117 — Semantics and type definition for ParameterType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_400_169_860_565.jpg
Diagram type: generic_technical_figure
Normative status: normative

Short summary:
A schema diagram illustrating the structure of ParameterType used in ISO 15118-20 for EVCC and SECC implementations.

Detailed description:
This schema diagram represents the structure of ParameterType, which is a key component in defining parameters within the ISO 15118-20 protocol. It shows that ParameterType includes an attribute 'Name' and various value types such as boolValue, byteValue, shortValue, intValue, rationalNumber, and finiteString. This structure is crucial for the EVCC and SECC to correctly interpret and exchange parameter data during communication sessions.

Entities:
- ParameterType
- attributes
- Name
- boolValue
- byteValue
- shortValue
- intValue
- rationalNumber
- finiteString

Relations:
- ParameterType contains an attribute 'Name'
- ParameterType includes multiple value types

Protocol elements:
- ParameterType
- attributes
- value types

Security observations:
- The structure ensures clear definition of parameter types, reducing ambiguity and potential misinterpretation in secure communications.

Attack surface hints:
- No direct attack surface is implied by this schema alone, but incorrect implementation could lead to data interpretation vulnerabilities.

Protocol relevance:
- This figure is essential for understanding how parameters are structured and exchanged between EVCC and SECC.
- Correct implementation of ParameterType ensures interoperability and security in EV charging communications.

Visible text:
- ParameterType
- attributes
- Name
- boolValue
- byteValue
- shortValue
- intValue
- rationalNumber
- finiteString
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 120 — Schema diagram - ParameterType</div>


The elements of this message are used according to Table 117.

<div style="text-align: center;">Table 117 — Semantics and type definition for ParameterType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Name</td><td style='text-align: center; word-wrap: break-word;'>simpleType:nameTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>This element is used to indicate the name of the parameter.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>One of the elements: - boolValue - byteValue - shortValue - intValue - rationalNumber - finiteString</td><td style='text-align: center; word-wrap: break-word;'>xs:boolean (boolValue)xs:byte (byteValue)xs:short (shortValue)xs:int (intValue)nameType (finiteString)refer to Annex A for the type definitionRationalNumberType (rationalNumber)refer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>This element is used to indicate the value for the parameter indicated by the element Name.A choice of 6 different element types. Only one for each parameter can be selected.</td></tr></table>

<div style="text-align: center;">8.3.5.3.24 SelectedServiceListType</div>


The EVCC and the SECC shall implement this type as defined in Table 118 and Figure 121.

[IMAGE_DESCRIPTION]
Clause context:
Caption: Table 117 — Semantics and type definition for ParameterType | 8.3.5.3.24 SelectedServiceListType | Figure 121 — Schema diagram - SelectedServiceListType | Table 118 — Semantics and type definition for SelectedServiceListType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_386_1327_868_1394.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of SelectedServiceListType showing its relationship with SelectedService.

Detailed description:
This schema diagram illustrates the structure of SelectedServiceListType within the ISO 15118-20 protocol. It shows that SelectedServiceListType contains multiple instances of SelectedService, with a cardinality of 1 to 16. This relationship is crucial for defining the services selected during the EV charging session setup process between the EVCC and SECC.

Entities:
- SelectedServiceListType
- SelectedService

Relations:
- SelectedServiceListType contains 1 to 16 instances of SelectedService

Protocol elements:
- SelectedServiceListType
- SelectedService
- cardinality

Security observations:
- The structure ensures a defined limit on the number of services, which may help prevent certain types of data overflow attacks.

Attack surface hints:
- Potential risk if the cardinality constraints are not enforced, leading to possible injection of excessive service entries.

Protocol relevance:
- This figure is essential for understanding how services are selected and communicated between the EVCC and SECC.
- It provides insight into the data structure required for implementing the SelectedServiceListType as per ISO 15118-20.

Visible text:
- SelectedServiceListType
- SelectedService
- 1..16
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 121 — Schema diagram - SelectedServiceListType</div>


The elements of this message are used according to Table 118.

<div style="text-align: center;">Table 118 — Semantics and type definition for SelectedServiceListType</div>
