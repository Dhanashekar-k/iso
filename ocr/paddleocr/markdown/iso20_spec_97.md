[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 13 — Schema diagram - XML signature | Figure 14 — Schema diagram - element Reference included in element SignedInfo
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_116_172_1001_716.jpg
Diagram type: cryptographic_data_structure
Normative status: normative

Short summary:
Schema diagram illustrating the structure of an XML signature used in ISO 15118-20 for secure EV charging communications.

Detailed description:
This diagram details the hierarchical structure of an XML signature as defined within the ISO 15118-20 standard. It shows how the 'Signature' element encapsulates various child elements including 'ds:SignedInfo', 'ds:SignatureValue', 'ds:KeyInfo', and 'ds:Object'. The 'ds:SignedInfo' further contains 'ds:CanonicalizationMethod', 'ds:SignatureMethod', and multiple 'ds:Reference' elements. This structure is crucial for ensuring the integrity and authenticity of messages exchanged between EVCC and SECC during charging sessions.

Entities:
- Signature
- ds:SignedInfo
- ds:SignatureValue
- ds:KeyInfo
- ds:Object
- ds:CanonicalizationMethod
- ds:SignatureMethod
- ds:Reference

Relations:
- Signature contains ds:SignedInfo, ds:SignatureValue, ds:KeyInfo, and ds:Object
- ds:SignedInfo includes ds:CanonicalizationMethod, ds:SignatureMethod, and multiple ds:Reference elements

Protocol elements:
- XML signature
- ds:SignedInfo
- ds:SignatureValue
- ds:KeyInfo
- ds:Object
- ds:CanonicalizationMethod
- ds:SignatureMethod
- ds:Reference

Security observations:
- The XML signature structure ensures data integrity and non-repudiation through cryptographic means.
- The inclusion of ds:CanonicalizationMethod and ds:SignatureMethod specifies the algorithms used for signing, enhancing security.

Attack surface hints:
- Potential tampering with the ds:Reference elements could lead to integrity issues.
- Weaknesses in the chosen canonicalization or signature methods may expose vulnerabilities.

Protocol relevance:
- Understanding this XML signature structure is essential for implementing secure message exchanges in ISO 15118-20.
- The requirement for detached XML signatures supports flexible and secure communication between EVCC and SECC.

Visible text:
- ds:SignatureType
- attributes
- ds:SignedInfoType
- ds:CanonicalizationMethod
- ds:SignatureMethod
- ds:Reference
- 1..
- ds:SignatureValue
- ds:KeyInfo
- ds:Object
- 0..
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 13 — Schema diagram - XML signature</div>


Figure 14 shows the schema diagram of the element Reference included in the element SignedInfo which is part of the XML Signature depicted in Figure 13.

[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 13 — Schema diagram - XML signature | Figure 14 — Schema diagram - element Reference included in element SignedInfo
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_317_885_799_1139.jpg
Diagram type: cryptographic_data_structure
Normative status: illustrative

Short summary:
Schema diagram illustrating the structure of the ds:ReferenceType element within an XML signature used in ISO 15118-20.

Detailed description:
This diagram depicts the structure of the ds:ReferenceType element, which is a component of the XML signature mechanism utilized in ISO 15118-20 for secure communication between EVCC and SECC. It includes attributes, optional transforms, a digest method, and a digest value. This structure is crucial for ensuring the integrity and authenticity of messages exchanged during EV charging sessions.

Entities:
- ds:ReferenceType
- attributes
- ds:Transforms
- ds:DigestMethod
- ds:DigestValue

Relations:
- ds:ReferenceType contains attributes
- ds:ReferenceType optionally includes ds:Transforms
- ds:ReferenceType includes ds:DigestMethod
- ds:ReferenceType includes ds:DigestValue

Protocol elements:
- XML signature
- EXI representation
- digest method
- digest value
- transforms

Security observations:
- The ds:ReferenceType ensures data integrity through the use of a digest method and value.
- Optional transforms allow for flexibility in how the referenced data is processed before signing.

Attack surface hints:
- Potential tampering with the reference's digest value could compromise message integrity.
- Improper implementation of transforms may introduce vulnerabilities.

Protocol relevance:
- Understanding the ds:ReferenceType is essential for implementing secure XML signatures in ISO 15118-20.
- The structure supports detached XML signatures required by each V2G entity.

Visible text:
- ds:ReferenceType
- attributes
- ds:Transforms
- ds:DigestMethod
- ds:DigestValue
- Reference
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 14 — Schema diagram - element Reference included in element SignedInfo</div>


[V2G20-117] Each V2G entity shall support detached XML signatures.

[V2G20-119] For XML signature operations, the data which gets signed, shall be the EXI representation of this data.

[V2G20-764] As canonicalization method EXI with schema-informed fragment grammar shall be used.

[V2G20-765] Each message that needs the XML signature framework shall use the value "http://www.w3.org/TR/canonical-exi/" as algorithm attribute within the canonicalization method element.