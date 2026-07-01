
<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>SECP521_EncryptedPrivate Key</td><td style='text-align: center; word-wrap: break-word;'>simpleType: secp521_EncryptedPrivateKeyType refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>The 521-bit private key that belongs to the new contract certificate encrypted for EVCCs without the TPM. This is secret data and therefore shall be encrypted. Refer to 7.9.2.5.2 and its subclauses for details.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>X448_EncryptedPrivateKey</td><td style='text-align: center; word-wrap: break-word;'>simpleType: x448_EncryptedPrivateKeyType refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>The 448-bit private key that belongs to the new contract certificate encrypted for EVCCs without the TPM. This is secret data and therefore shall be encrypted. Refer to 7.9.2.5 and its subclauses for details.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>TPM_EncryptedPrivateKey</td><td style='text-align: center; word-wrap: break-word;'>simpleType: tpm_EncryptedPrivateKeyType refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>The private key that belongs to the new contract certificate encrypted for EVCCs with the TPM. This is secret data and therefore shall be encrypted. Refer to 7.9.2.5.3 and its subclauses for details.</td></tr></table>

NOTE Details of various elements in SignedInstallationDataType can be found in 7.9.2.5 and 8.3.4.3.9 and their subclauses.

###### 8.3.5.3.40 Charging Schedule Type

[V2G20-1879]

The SECC and the EVCC shall implement this type as defined in Figure 137 and Table 134.



[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.40 Charging Schedule Type
Caption: Figure 137 — Schema diagram - ChargingScheduleType | Table 134 — Semantics and type definition for ChargingScheduleType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_231_875_892_1017.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of ChargingScheduleType showing its relationship with PowerSchedule, AbsolutePriceSchedule, and PriceLevelSchedule.

Detailed description:
The schema diagram illustrates the ChargingScheduleType entity and its composition. It shows that ChargingScheduleType contains multiple instances of PowerSchedule, which further branches into AbsolutePriceSchedule and PriceLevelSchedule. This structure defines how charging schedules are organized within the ISO 15118-20 protocol, emphasizing the hierarchical relationship between different schedule types.

Entities:
- ChargingScheduleType
- PowerSchedule
- AbsolutePriceSchedule
- PriceLevelSchedule

Relations:
- ChargingScheduleType contains multiple PowerSchedules
- PowerSchedule can be either AbsolutePriceSchedule or PriceLevelSchedule

Protocol elements:
- ChargingScheduleType
- PowerSchedule
- AbsolutePriceSchedule
- PriceLevelSchedule

Security observations:
- The schema does not directly indicate security mechanisms but implies that secure data structures are necessary for defining charging schedules.

Attack surface hints:
- Potential vulnerabilities could arise if the structure of ChargingScheduleType is not properly validated, leading to malformed messages or unauthorized access to scheduling information.

Protocol relevance:
- Understanding this schema is crucial for implementing correct charging schedule management in both SECC and EVCC.
- It ensures interoperability by defining a standardized way to represent charging schedules.

Visible text:
- ChargingScheduleType
- PowerSchedule
- AbsolutePriceSchedule
- PriceLevelSchedule
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 137 — Schema diagram - ChargingScheduleType</div>


The elements of this message are used according to Table 134.

<div style="text-align: center;">Table 134 — Semantics and type definition for ChargingScheduleType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>PowerSchedule</td><td style='text-align: center; word-wrap: break-word;'>complexType:PowerScheduleTyperefer to 8.3.5.3.18</td><td style='text-align: center; word-wrap: break-word;'>Encapsulating element describing all relevant details for one PowerSchedule as defined by the secondary actor or the SECC. It is used to communicate the hard limit of charging power</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>AbsolutePriceSchedule</td><td style='text-align: center; word-wrap: break-word;'>complexType:AbsolutePriceScheduleTypePriceScheduleTyperefer to 8.3.5.3.49</td><td style='text-align: center; word-wrap: break-word;'>Optional:Absolute Price schedule for this session</td></tr></table>