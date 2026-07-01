[V2G20-1313]

The SECC and the EVCC shall implement this type as defined in Table 101 and Figure 104.



[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 104 — Schema diagram - MeterInfoType | Table 101 — Semantics and type definition for MeterInfoType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_275_245_849_633.jpg
Diagram type: certificate_structure
Normative status: normative

Short summary:
Schema diagram illustrating the structure of MeterInfoType used in ISO 15118-20 for EV charging sessions.

Detailed description:
This schema diagram details the composition of MeterInfoType, a critical data structure in ISO 15118-20 for exchanging metering information between the EVCC and SECC. It shows MeterInfoType as a container with multiple attributes including MeterID, ChargedEnergyReadingWh, BPT_DischargedEnergyReadingWh, CapacitiveEnergyReadingVARh, BPT_InductiveEnergyReadingVARh, MeterSignature, MeterStatus, and MeterTimestamp. Each attribute represents specific metering data necessary for accurate energy accounting and secure communication during charging sessions.

Entities:
- MeterInfoType
- MeterID
- ChargedEnergyReadingWh
- BPT_DischargedEnergyReadingWh
- CapacitiveEnergyReadingVARh
- BPT_InductiveEnergyReadingVARh
- MeterSignature
- MeterStatus
- MeterTimestamp

Relations:
- MeterInfoType contains MeterID
- MeterInfoType contains ChargedEnergyReadingWh
- MeterInfoType contains BPT_DischargedEnergyReadingWh
- MeterInfoType contains CapacitiveEnergyReadingVARh
- MeterInfoType contains BPT_InductiveEnergyReadingVARh
- MeterInfoType contains MeterSignature
- MeterInfoType contains MeterStatus
- MeterInfoType contains MeterTimestamp

Protocol elements:
- MeterInfoType
- MeterSignature
- MeterTimestamp

Security observations:
- MeterSignature indicates the use of digital signatures for integrity and non-repudiation of metering data.
- MeterTimestamp suggests time-stamping for temporal validation of meter readings.

Attack surface hints:
- Potential tampering with meter readings if MeterSignature is compromised.
- Timestamp manipulation could lead to invalidation of session records.

Protocol relevance:
- Understanding MeterInfoType is crucial for implementing correct energy measurement and reporting in EV charging protocols.
- The structure ensures all necessary metering parameters are securely communicated between EVCC and SECC.

Visible text:
- MeterInfoType
- MeterID
- ChargedEnergyReadingWh
- BPT_DischargedEnergyReadingWh
- CapacitiveEnergyReadingVARh
- BPT_InductiveEnergyReadingVARh
- MeterSignature
- MeterStatus
- MeterTimestamp
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 104 — Schema diagram - MeterInfoType</div>


The elements of this message are used according to Table 101.

<div style="text-align: center;">Table 101 — Semantics and type definition for MeterInfoType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>MeterID</td><td style='text-align: center; word-wrap: break-word;'>simpleType: meterIDType refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Unique identifier of the EVSE meter.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ChargedEnergyReadingWh</td><td style='text-align: center; word-wrap: break-word;'>simpleType: xs:unsignedLong</td><td style='text-align: center; word-wrap: break-word;'>The meter reading in Watthours that counts the energy flow from the EVSE to the EV, which is related to the normal charging process. The value is not guaranteed to start at zero during every energy transfer session.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>BPT_DischargedEnergyReadingWh</td><td style='text-align: center; word-wrap: break-word;'>simpleType: xs:unsignedLong</td><td style='text-align: center; word-wrap: break-word;'>Optional for BPT, not applicable for other energy transfer services: The meter reading in Watthours that counts the energy flow from the EV to the EVSE, which is related to the discharging process. The value is not guaranteed to start at zero during every energy transfer session.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>CapacitiveEnergyReadingVARh</td><td style='text-align: center; word-wrap: break-word;'>simpleType: xs:unsignedLong</td><td style='text-align: center; word-wrap: break-word;'>Optional: The meter reading in volt-ampere-reactive-hour (varh) which reflects the amount of capacitive reactive energy exchanged with the grid. The value is not guaranteed to start at zero during every energy transfer session.</td></tr></table>