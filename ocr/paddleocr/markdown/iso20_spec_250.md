
<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ServiceID</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:unsignedShort</td><td style='text-align: center; word-wrap: break-word;'>Unique identifier of the service</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>FreeService</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:boolean</td><td style='text-align: center; word-wrap: break-word;'>This element is used by the SECC to indicate if a service can be used by the EVCC free of charge or not. If FreeService is equal to true, the EV can use the offered service without an additional cost. If FreeService is equal to false, the service, if used by the EV, will be billed using the method negotiated during the authorization phase.</td></tr></table>

###### 8.3.5.3.2 ServiceListType

[V2G20-1309] The SECC and the EVCC shall implement this type as defined in Table 96 and Figure 99.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.2 ServiceListType
Caption: Figure 99 — Schema diagram - ServiceListType | Table 96 — Semantics and type definition for ServiceListType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_450_651_804_716.jpg
Diagram type: generic_technical_figure
Normative status: illustrative

Short summary:
Illustration of ServiceListType structure showing its relationship with individual Service elements.

Detailed description:
The figure visually represents the ServiceListType as a container that includes multiple Service elements, indicated by the notation '1..8'. This suggests that a ServiceListType can hold between one and eight Service instances. It is part of the ISO 15118-20 specification, specifically related to defining the structure of service lists within EV charging communications.

Entities:
- ServiceListType
- Service

Relations:
- ServiceListType contains 1 to 8 Service elements

Protocol elements:
- ServiceListType
- Service
- 1..8 notation

Security observations:
- No direct security elements are depicted, but the structure implies controlled enumeration of services which could impact security configurations.

Attack surface hints:
- Potential for manipulation of the number of Service elements, impacting protocol integrity and resource allocation.

Protocol relevance:
- This figure is crucial for understanding how services are organized and enumerated within the ISO 15118-20 protocol, affecting both EVCC and SECC implementations.

Visible text:
- ServiceListType
- Service
- 1..8
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 99 — Schema diagram - ServiceListType</div>


The elements of this message are used according to Table 96.

<div style="text-align: center;">Table 96 — Semantics and type definition for ServiceListType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td rowspan="3">Service</td><td style='text-align: center; word-wrap: break-word;'>complexType:</td><td rowspan="3">Contains all information for identifying a service. The ServiceList includes at least one service and may include up to 8 services.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>serviceType</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>refer to 8.3.5.3.1</td></tr></table>

###### 8.3.5.3.3 CertificateChainType

This data type stores the leaf certificate, and all certificates in the chain up to the root. The root certificate is not included in this data type. In the special (but unlikely) case, that a leaf certificate is directly signed by the root, the "SubCertificates" field is empty. In all other cases, this field contains an ordered list of sub-CA certificates to follow the trust-path from the leaf certificate up to the root.

[V2G20-1312] The SECC and the EVCC shall implement this type as defined in Table 97 and Figure 100.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.3 CertificateChainType
Caption: Figure 100 — Schema diagram - CertificateChainType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_389_1299_867_1394.jpg
Diagram type: certificate_structure
Normative status: normative

Short summary:
A schema diagram illustrating the CertificateChainType structure in ISO 15118-20, showing its relationship with Certificate and SubCertificates.

Detailed description:
This diagram represents the CertificateChainType data structure within the ISO 15118-20 standard. It shows that CertificateChainType contains a 'Certificate' element representing the leaf certificate and a 'SubCertificates' array containing an ordered list of intermediate CA certificates. This structure supports building a trust path from the leaf certificate towards the root certificate, though the root itself is excluded. The diagram visually clarifies how the CertificateChainType encapsulates the necessary certificates for establishing trust in EV charging communications between the EVCC and SECC.

Entities:
- CertificateChainType
- Certificate
- SubCertificates

Relations:
- CertificateChainType contains a single Certificate
- CertificateChainType contains an array of SubCertificates

Protocol elements:
- CertificateChainType
- Certificate
- SubCertificates
- trust path
- leaf certificate
- intermediate CA certificates

Security observations:
- The exclusion of the root certificate in CertificateChainType ensures that the trust path is explicitly built using intermediate CAs.
- The ordered list of SubCertificates is crucial for verifying the authenticity of the leaf certificate.

Attack surface hints:
- Potential tampering with the order or contents of SubCertificates could disrupt the trust path verification.
- Injection of invalid certificates into the SubCertificates array could lead to trust path failures.

Protocol relevance:
- Understanding the CertificateChainType structure is essential for implementing secure certificate validation in EV charging sessions.
- The diagram aids in correctly interpreting the CertificateChainType as per Table 97 in ISO 15118-20.

Visible text:
- CertificateChainType
- Certificate
- SubCertificates
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 100 — Schema diagram - CertificateChainType</div>


The elements of this message are used according to Table 97.