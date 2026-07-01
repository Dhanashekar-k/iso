
<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>NotificationMaxDelay</td><td style='text-align: center; word-wrap: break-word;'>simpleType: xs:unsignedShort</td><td style='text-align: center; word-wrap: break-word;'>This value is the time in seconds from the point in time this message is sent (relative time) and expected to perform the action immediately. The SECC uses the NotificationMaxDelay element in the EVSEStatus to indicate the time until it expects the EVCC to react on the action request indicated in EVSENotification.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSENotification</td><td style='text-align: center; word-wrap: break-word;'>simpleType: EVSENotificationType Enumeration refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>This value is used by the SECC to influence the behavior of the EVCC. The EVSENotification contains an action that the SECC wants the EVCC to perform. The requested action is expected by the EVCC until the time provided in NotificationMaxDelay. If the target time is not in the future, the EVCC is expected to perform the action immediately. Requestable actions are: - ScheduleRenegotiation, - ServiceRenegotiation, - MeteringConfirmation, - Pause, - ExitStandby, - Terminate.</td></tr></table>

###### 8.3.5.3.27 ListOfRootCertificateIDsType

[V2G20-1339] The SECC and the EVCC shall implement this type as defined in Table 121 and Figure 124.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.27 ListOfRootCertificateIDsType
Caption: Figure 124 — Schema diagram - ListOfRootCertificateIDsType | Table 121 — Semantics and type definition for ListOfRootCertificateIDsType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_362_1044_895_1112.jpg
Diagram type: certificate_structure
Normative status: normative

Short summary:
Schema diagram illustrating the structure of ListOfRootCertificateIDsType in ISO 15118-20.

Detailed description:
The diagram depicts the schema structure of ListOfRootCertificateIDsType, which is a container for multiple RootCertificateID elements. Each RootCertificateID represents a unique identifier for a root certificate. The relationship indicates that there can be between 1 and 20 RootCertificateID elements within a single ListOfRootCertificateIDsType instance. This structure is crucial for managing trusted root certificates in EV charging communications.

Entities:
- ListOfRootCertificateIDsType
- RootCertificateID

Relations:
- ListOfRootCertificateIDsType contains 1..20 instances of RootCertificateID

Protocol elements:
- RootCertificateID
- certificate management
- trust establishment

Security observations:
- The structure supports managing multiple root certificates, enhancing flexibility in trust anchor configuration.
- The limitation to 20 RootCertificateIDs ensures bounded complexity in certificate validation processes.

Attack surface hints:
- Potential risk if an attacker can manipulate the number or content of RootCertificateIDs, leading to trust anchor compromise.

Protocol relevance:
- This figure is essential for understanding how root certificates are organized and referenced in ISO 15118-20, impacting secure communication setup between EVCC and SECC.

Visible text:
- ListOfRootCertificateIDsType
- RootCertificateID
- 1..20
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 124 — Schema diagram - ListOfRootCertificateIDsType</div>


The elements of this message are used according to Table 121.

<div style="text-align: center;">Table 121 — Semantics and type definition for ListOfRootCertificateIDsType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>RootCertificateID</td><td style='text-align: center; word-wrap: break-word;'>complexType: xmslg:X509IssuerSerialType</td><td style='text-align: center; word-wrap: break-word;'>This message element uniquely identifies a V2G root certificate installed in the EVCC.</td></tr></table>

###### 8.3.5.3.28 DisplayParametersType

## [V2G20-1343]

The SECC and the EVCC shall implement this type as defined in Table 122 and Figure 125.

NOTE 1 The DisplayParameters have no influence on the energy transfer and are optional for both sides.