<div style="text-align: center;">Table 97 — Semantics and type definition for CertificateChainType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Certificate</td><td style='text-align: center; word-wrap: break-word;'>simpleType:certificateTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>A x.509v3 leaf certificate (the &quot;client&quot; certificate). The certificate is DER encoded.Refer to ITU-T X.690 for details of DER encoding.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>SubCertificates</td><td style='text-align: center; word-wrap: break-word;'>complexType:SubCertificatesTyperefer to 8.3.5.3.6</td><td style='text-align: center; word-wrap: break-word;'>Optional:The certificate chain containing all sub-certificates leading up to the CA certificate, but not including the root CA certificate</td></tr></table>

[V2G20-2683] If the certificate provided in element "Certificate" included in the parameter of "CertificateChainType" is not directly signed by a root CA certificate, element "SubCertificates" shall be included in the parameter of "CertificateChainType".

NOTE If the certificate included in element "Certificate" is directly signed by a root CA certificate, element "SubCertificates" is not included in the parameter of "CertificateChainType".

###### 8.3.5.3.4 SignedCertificateChainType

This data type stores the leaf certificate, and all certificates in the chain up to the root. The root certificate is not included in this data type. In the special (but unlikely) case, that a leaf certificate is directly signed by the root, the "SubCertificates" field is empty. In all other cases, this field contains an ordered list of sub-CA-certificates to follow the trust-path from the leaf certificate up to the root. In addition to 8.3.5.3.3, this element may be signed, since an Id attribute is included.

[V2G20-1312] The SECC and the EVCC shall implement this type as defined in Table 98 and Figure 101.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.4 SignedCertificateChainType
Caption: Figure 101 — Schema diagram - SignedCertificateChainType | Table 98 — Semantics and type definition for SignedCertificateChainType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_287_931_835_1126.jpg
Diagram type: certificate_structure
Normative status: normative

Short summary:
Schema diagram illustrating the structure of SignedCertificateChainType in ISO 15118-20.

Detailed description:
This schema diagram represents the structure of SignedCertificateChainType, which is crucial for storing a certificate chain in EV charging communications. It includes an 'Id' attribute and two main components: 'Certificate' representing the leaf certificate, and 'SubCertificates', an ordered list of intermediate CA certificates leading up to but excluding the root certificate. This structure supports secure certificate validation in EVCC-SECC interactions.

Entities:
- SignedCertificateChainType
- Certificate
- SubCertificates
- attributes

Relations:
- SignedCertificateChainType contains Certificate and SubCertificates
- attributes include Id

Protocol elements:
- Certificate
- SubCertificates
- Id attribute
- trust path
- leaf certificate
- intermediate CA certificates

Security observations:
- The structure ensures a clear trust path from leaf to root certificate
- Exclusion of the root certificate prevents unnecessary transmission of trusted roots

Attack surface hints:
- Potential tampering with the order of SubCertificates could disrupt trust path validation
- Manipulation of the Id attribute might affect certificate identification

Protocol relevance:
- This figure is essential for understanding how certificate chains are represented in ISO 15118-20
- It clarifies the role of each component in establishing secure EV charging sessions

Visible text:
- SignedCertificateChainType
- attributes
- Id
- Certificate
- SubCertificates
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 101 — Schema diagram - SignedCertificateChainType</div>


The elements of this message are used according to Table 98.

<div style="text-align: center;">Table 98 — Semantics and type definition for SignedCertificateChainType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Id</td><td style='text-align: center; word-wrap: break-word;'>Attribute</td><td style='text-align: center; word-wrap: break-word;'>Allows inclusion of this element into a signature.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Certificate</td><td style='text-align: center; word-wrap: break-word;'>simpleType: certificateType refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>A x.509v3 leaf certificate (the &quot;client&quot; certificate). The certificate is DER encoded. Refer to ITU-T X690 for details of DER encoding.</td></tr></table>