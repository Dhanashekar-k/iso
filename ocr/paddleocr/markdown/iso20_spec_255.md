[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 105 — Schema diagram - RationalNumberType | Table 102 — Semantics and type definition for RationalNumberType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_344_170_773_260.jpg
Diagram type: generic_technical_figure
Normative status: illustrative

Short summary:
Illustration of the RationalNumberType schema structure relevant to ISO 15118-20 data types.

Detailed description:
The image depicts a schema diagram representing the RationalNumberType, which is a data type used within ISO 15118-20 for defining numerical values with precision. It shows that RationalNumberType consists of two main components: Exponent and Value. This structure is essential for accurately representing power profiles and other numerical parameters in EV charging communications between EVCC and SECC.

Entities:
- RationalNumberType
- Exponent
- Value

Relations:
- RationalNumberType contains Exponent and Value

Protocol elements:
- RationalNumberType
- Exponent
- Value

Security observations:
-

Attack surface hints:
-

Protocol relevance:
- Understanding the RationalNumberType is crucial for correctly interpreting power profiles and other numerical data exchanged during ISO 15118-20 sessions.

Visible text:
- RationalNumberType
- Exponent
- Value
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 105 — Schema diagram - RationalNumberType</div>


The elements of this message are used according to Table 102.

<div style="text-align: center;">Table 102 — Semantics and type definition for RationalNumberType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Exponent (exp)</td><td style='text-align: center; word-wrap: break-word;'>simpleType: ExponentType xs:byte</td><td style='text-align: center; word-wrap: break-word;'>The exponent to base 10 (dec). The final physical value is determined by:  $ x_{\text{RationalNumberType}} = y \times 10^{\text{exp}} $</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Value (y)</td><td style='text-align: center; word-wrap: break-word;'>simpleType xs:short</td><td style='text-align: center; word-wrap: break-word;'>Value which shall be multiplied</td></tr></table>

NOTE For more information on the aspect of measurement tolerances of RationalNumberType elements see Annex I.

###### 8.3.5.3.9 EVPowerProfileType

[V2G20-1316] The SECC and the EVCC shall implement this type as defined in Table 103 and Figure 106.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.9 EVPowerProfileType
Caption: Figure 106 — Schema diagram - EVPowerProfileType | Table 103 — Semantics and type definition for EVPowerProfileType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_208_846_914_1033.jpg
Diagram type: architecture_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of EVPowerProfileType in ISO 15118-20.

Detailed description:
This schema diagram represents the composition of the EVPowerProfileType data structure within the ISO 15118-20 standard. It shows EVPowerProfileType as the root entity, which contains multiple instances of TimeAnchor. Each TimeAnchor further branches into Dynamic_EVPPTControlMode and Scheduled_EVPPTControlMode, alongside EVPowerProfileEntries. This structure is crucial for defining power profiles during EV charging sessions, enabling flexible control modes and entries for scheduling purposes.

Entities:
- EVPowerProfileType
- TimeAnchor
- Dynamic_EVPPTControlMode
- Scheduled_EVPPTControlMode
- EVPowerProfileEntries

Relations:
- EVPowerProfileType contains multiple TimeAnchor instances
- Each TimeAnchor connects to both Dynamic_EVPPTControlMode and Scheduled_EVPPTControlMode
- EVPowerProfileEntries are also linked under each TimeAnchor

Protocol elements:
- EVPowerProfileType
- TimeAnchor
- Dynamic_EVPPTControlMode
- Scheduled_EVPPTControlMode
- EVPowerProfileEntries

Security observations:
- The structure does not directly indicate security mechanisms but implies the need for secure transmission and integrity checks for power profile data.

Attack surface hints:
- Potential tampering with power profile data could disrupt charging schedules or control modes.
- External interfaces for setting or modifying TimeAnchor values may introduce vulnerabilities.

Protocol relevance:
- Understanding this structure is essential for implementing correct power profile management in EVCC and SECC communications.
- It supports the flexibility required for dynamic and scheduled charging scenarios as per ISO 15118-20.

Visible text:
- EVPowerProfileType
- TimeAnchor
- Dynamic_EVPPTControlMode
- Scheduled_EVPPTControlMode
- EVPowerProfileEntries
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 106 — Schema diagram - EVPowerProfileType</div>


The elements of this message are used according to Table 103.

<div style="text-align: center;">Table 103 — Semantics and type definition for EVPowerProfileType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>TimeAnchor</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:unsignedLong</td><td style='text-align: center; word-wrap: break-word;'>The time that defines the starting point for the first EVPowerProfileEntry in this power profile.The value is encoded at microseconds resolution in SECC time, a concept that is defined in 8.3.3.3.Commonly the TimeAnchor will define a time that either is the present or some point in the near future.</td></tr></table>