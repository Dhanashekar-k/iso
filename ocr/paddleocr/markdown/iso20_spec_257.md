This type contains all elements of the EVPowerProfile that are only required in case the control mode "Dynamic" is chosen.

[V2G20-1875]

The SECC and the EVCC shall implement this type as defined in Table 105 and Figure 108.



Dynamic EVPPT Control Mode Type

<div style="text-align: center;">Figure 108 — Schema diagram - Dynamic EVPPT Control Mode Type</div>


<div style="text-align: center;">Table 105 — Semantics and type definition for Dynamic_EVPPTControlModeType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>n/a</td><td style='text-align: center; word-wrap: break-word;'>n/a</td><td style='text-align: center; word-wrap: break-word;'>n/a</td></tr></table>

NOTE This parameter does not contain any elements.

###### 8.3.5.3.12 Scheduled EVPPT Control Mode Type

This type contains all elements of the EVPowerProfile that are only required in case the control mode "Scheduled" is chosen.

[V2G20-1782]

The SECC and the EVCC shall implement this type as defined in Table 106 and Figure 109.



[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.12 Scheduled EVPPT Control Mode Type
Caption: Figure 109 — Schema diagram - Scheduled_EVPPTControlModeType | Table 106 — Semantics and type definition for Scheduled_EVPPTControlModeType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_221_777_897_871.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of Scheduled_EVPPTControlModeType showing its composition in ISO 15118-20.

Detailed description:
The diagram illustrates the schema structure of Scheduled_EVPPTControlModeType, which is a component of the EVPowerProfile used specifically in the 'Scheduled' control mode. It shows that Scheduled_EVPPTControlModeType includes elements like SelectedScheduleTupleID and PowerToleranceAcceptance. This schema is crucial for defining how the SECC and EVCC exchange power profile information under scheduled control mode conditions.

Entities:
- Scheduled_EVPPTControlModeType
- SelectedScheduleTupleID
- PowerToleranceAcceptance

Relations:
- Scheduled_EVPPTControlModeType contains SelectedScheduleTupleID
- Scheduled_EVPPTControlModeType contains PowerToleranceAcceptance

Protocol elements:
- EVPowerProfile
- Scheduled control mode
- SECC
- EVCC
- SelectedScheduleTupleID
- PowerToleranceAcceptance

Security observations:
- The schema does not directly indicate security mechanisms but implies the need for secure data exchange between SECC and EVCC regarding power profiles.

Attack surface hints:
- Potential tampering with SelectedScheduleTupleID or PowerToleranceAcceptance values could disrupt charging schedules.
- External interfaces where this data is exchanged may require additional validation and encryption.

Protocol relevance:
- This schema is essential for understanding how power profiles are structured and communicated in the Scheduled control mode.
- Implementations of SECC and EVCC must adhere to this schema to ensure interoperability and correct operation in scheduled charging scenarios.

Visible text:
- Scheduled_EVPPTControlModeTy...
- SelectedScheduleTupleID
- PowerToleranceAcceptance
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 109 — Schema diagram - Scheduled_EVPPTControlModeType</div>


The elements of this message are used according to Table 106.

<div style="text-align: center;">Table 106 — Semantics and type definition for Scheduled_EVPPTControlModeType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>SelectedScheduleTupleID</td><td style='text-align: center; word-wrap: break-word;'>simpleType:numericIDTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Unique identifier of the selectedScheduleTuple</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>PowerToleranceAcceptance</td><td style='text-align: center; word-wrap: break-word;'>simpleType:powerToleranceAcceptanceTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional:This value is used to indicate if the EVCC acknowledges the PowerTolerance(s) sent by the SECC in ScheduleExchangeRes that was selected by the EVCC with the SelectedScheduleTupleID.This value can be set to &quot;PowerToleranceConfirmed&quot; for a positive reply or set to &quot;PowerToleranceNotConfirmed&quot; for a negative reply. This Element shall always be sent if a PowerTolerance has been provided by the SECC in the latest ScheduleExchangeRes.</td></tr></table>