[V2G20-1219] If in message AuthorizationSetupRes, the SECC offers the service "PnC" in the parameter AuthorizationServices, the SECC shall use the element PnC_ASResAuthorizationMode.

[V2G20-1220] If in message AuthorizationSetupRes, the SECC does not offer the service "PnC" in the parameter AuthorizationServices, the SECC shall use the element EIM_ASResAuthorizationMode.

[V2G20-2096] In case authorization has already been completed by the time AuthorizationSetupReq is received by the SECC or authorization is not necessary, the SECC shall only offer EIM in AuthorizationSetupRes.

[V2G20-2566] The SECC shall indicate via AuthorizationServices parameter, in AuthorizationSetupRes message, the authorization service(s) offered by the SECC. The SECC could offer EIM or PnC or both as the authorization service(s).

[V2G20-2567] If the SECC offers only EIM as an authorization service, it shall include parameter EIM_ASResAuthorizationMode in AuthorizationSetupRes message.

[V2G20-2568] If the SECC offers PnC as an authorization service, it shall include parameter PnC_ASResAuthorizationMode in AuthorizationSetupRes message.

[V2G20-2570] A private SECC that did not offer OCSP responses for its PE certificate chain shall not provide PnC as an authorization service. Such a private SECC shall not indicate PnC as a supported service in AuthorizationServices parameter in AuthorizationSetupRes message. Consequently, this private SECC shall not include PnC_ASResAuthorizationMode in AuthorizationSetupRes message.

###### 8.3.4.3.3 AuthorizationReq/Res

This subclause, and all subclauses within it, will provide specific and separate requirements for the private SECC and the SECC. Thus, unless otherwise specified for this subclause or any subclause within it, private SECC and SECC are not considered interchangeable.

####### 8.3.4.3.3.1 AuthorizationReq

[V2G20-1256] The EVCC and the SECC shall implement the message elements as defined in Table 36 and Figure 40.

[IMAGE_DESCRIPTION]
Clause context: 8.3.4.3.3.1 AuthorizationReq
Caption: Figure 40 — Schema diagram - AuthorizationReq
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_240_1149_995_1407.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of the AuthorizationReq message in ISO 15118-20.

Detailed description:
This schema diagram details the structure of the AuthorizationReq message within the ISO 15118-20 standard. It shows how the AuthorizationReqType extends v2gci_ct:V2GRequestType through an extension mechanism. The Header element is part of the base V2GRequestType. The SelectedAuthorizationService element is included under AuthorizationReqType, which further branches into EIM_AReqAuthorizationMode and PnC_AReqAuthorizationMode, indicating different authorization modes supported by the message.

Entities:
- AuthorizationReqType
- v2gci_ct:V2GRequestType
- Header
- SelectedAuthorizationService
- EIM_AReqAuthorizationMode
- PnC_AReqAuthorizationMode

Relations:
- AuthorizationReqType extends v2gci_ct:V2GRequestType
- SelectedAuthorizationService is a child of AuthorizationReqType
- EIM_AReqAuthorizationMode and PnC_AReqAuthorizationMode are children of SelectedAuthorizationService

Protocol elements:
- AuthorizationReq
- V2GRequestType
- Header
- SelectedAuthorizationService
- EIM_AReqAuthorizationMode
- PnC_AReqAuthorizationMode

Security observations:
- The diagram implies a structured approach to defining authorization modes, which is crucial for secure EV charging sessions.
- The use of extensions suggests flexibility in adding future authorization mechanisms while maintaining backward compatibility.

Attack surface hints:
- Potential vulnerabilities could arise if the authorization modes (EIM_AReqAuthorizationMode, PnC_AReqAuthorizationMode) are not properly validated.
- Improper implementation of the extension mechanism could lead to security weaknesses.

Protocol relevance:
- Understanding the structure of AuthorizationReq is essential for implementing secure authorization processes between EVCC and SECC.
- The diagram helps in comprehending how different authorization modes are integrated into the message, ensuring compliance with ISO 15118-20.

Visible text:
- AuthorizationReqType
- v2gci_ct:V2GRequestType (extension)
- Header
- SelectedAuthorizationService
- EIM_AReqAuthorizationMode
- PnC_AReqAuthorizationMode
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 40 — Schema diagram - AuthorizationReq</div>


The elements of this message are used according to Table 36.