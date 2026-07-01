
<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>n/a</td><td style='text-align: center; word-wrap: break-word;'>n/a</td><td style='text-align: center; word-wrap: break-word;'>n/a</td></tr></table>

NOTE This parameter does not contain any elements.

###### 8.3.5.3.32 PnC_AReqAuthorizationModeType

This type contains all elements of the AuthorizationReq message that are only required in case the authorization mode PnC is chosen.

G20-1782] The SECC and the EVCC shall implement this type as defined in Table 126 and Figure 129.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.32 PnC_AReqAuthorizationModeType
Caption: Figure 129 — Schema diagram - PnC_AReqAuthorizationModeType | Table 126 — Semantics and type definition for PnC_AReqAuthorizationModeType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_288_499_971_699.jpg
Diagram type: certificate_structure
Normative status: normative

Short summary:
Schema diagram illustrating the structure of PnC_AReqAuthorizationModeType, including attributes and nested elements relevant to EV charging authorization.

Detailed description:
The diagram depicts the schema structure of PnC_AReqAuthorizationModeType, which is part of the AuthorizationReq message under the Plug-and-Charge (PnC) authorization mode. It shows the 'Id' attribute and two nested elements: 'GenChallenge' and 'ContractCertificateChain'. This structure is crucial for defining how the EVCC communicates its authorization details to the SECC during the ISO 15118-20 protocol flow.

Entities:
- PnC_AReqAuthorizationModeType
- attributes
- Id
- GenChallenge
- ContractCertificateChain

Relations:
- PnC_AReqAuthorizationModeType contains Id attribute
- PnC_AReqAuthorizationModeType includes GenChallenge element
- PnC_AReqAuthorizationModeType includes ContractCertificateChain element

Protocol elements:
- PnC_AReqAuthorizationModeType
- AuthorizationReq message
- EVCC
- SECC
- Plug-and-Charge (PnC) authorization mode
- ContractCertificateChain

Security observations:
- The inclusion of ContractCertificateChain suggests the use of digital certificates for secure authentication.
- The presence of GenChallenge indicates a challenge-response mechanism for enhanced security.

Attack surface hints:
- Potential tampering with the ContractCertificateChain could compromise authentication.
- Interception or manipulation of the GenChallenge could lead to unauthorized access.

Protocol relevance:
- This figure is essential for understanding the data structure required for PnC authorization in ISO 15118-20.
- It clarifies the necessary elements for the EVCC to communicate its authorization status securely to the SECC.

Visible text:
- PnC_AReqAuthorizationModeType
- attributes
- Id
- GenChallenge
- ContractCertificateChain
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 129 — Schema diagram - PnC_AReqAuthorizationModeType</div>


The elements of this message are used according to Table 126.

<div style="text-align: center;">Table 126 — Semantics and type definition for PnC_AReqAuthorizationModeType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Id</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:ID</td><td style='text-align: center; word-wrap: break-word;'>This attribute is used for referencing the GenChallenge element in the signature header.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>GenChallenge</td><td style='text-align: center; word-wrap: break-word;'>simpleType:genChallengeType</td><td style='text-align: center; word-wrap: break-word;'>The challenge sent by the SECC in AuthorizationSetupRes message. This element contains the generated random number.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ContractCertificateChain</td><td style='text-align: center; word-wrap: break-word;'>complexType:ContractCertificateChainType refer 8.3.5.3.5</td><td style='text-align: center; word-wrap: break-word;'>The certificate chain to be used for authorization of the service(s) being utilized at the EVSE.</td></tr></table>

[V2G20-2110] The GenChallenge field shall be exactly 128 bits long, as stated in [V2G20-697].

[V2G20-2107] The EVCC shall send one (1) contract certificate chain in the element ContractCertificateChain.

NOTE 1 In case EVCC contains more than one (1) contract certificate chains, it is up to the EVCC how to determine the contract certificate chain to be provided.

NOTE 2 One methodology to determine the ontract certificate chain to be provided is the use of the SupportedProviders list. Refer to 8.3.5.3.35 for more details.

###### 8.3.5.3.33 EIM_ASResAuthorizationModeType

[V2G20-1876] The SECC and the EVCC shall implement this type as defined in Figure 130 and Table 127.