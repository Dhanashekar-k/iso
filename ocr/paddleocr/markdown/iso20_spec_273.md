[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 125 — Schema diagram - DisplayParametersType | Table 122 — Semantics and type definition for - DisplayParametersType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_248_166_871_657.jpg
Diagram type: cryptographic_data_structure
Normative status: normative

Short summary:
Schema diagram illustrating the structure of DisplayParametersType used in ISO 15118-20 for EV charging session display parameters.

Detailed description:
The schema diagram represents the data structure of DisplayParametersType, which includes various parameters related to the state of charge (SOC) and other relevant metrics for an EV charging session. It shows a composite structure with multiple attributes such as PresentSOC, MinimumSOC, TargetSOC, MaximumSOC, RemainingTimeToMinimumSOC, RemainingTimeToTargetSOC, RemainingTimeToMaximumSOC, ChargingComplete, BatteryEnergyCapacity, and InletHot. These parameters are likely used by the EVCC and SECC to communicate and display charging status information during a session.

Entities:
- DisplayParametersType
- PresentSOC
- MinimumSOC
- TargetSOC
- MaximumSOC
- RemainingTimeToMinimumSOC
- RemainingTimeToTargetSOC
- RemainingTimeToMaximumSOC
- ChargingComplete
- BatteryEnergyCapacity
- InletHot

Relations:
- DisplayParametersType contains multiple attributes related to SOC and charging status.

Protocol elements:
- DisplayParametersType
- attributes
- data structure
- state of charge (SOC)
- charging status

Security observations:
- The data structure does not inherently imply any direct security mechanisms but could be part of a larger secure communication framework within ISO 15118-20.

Attack surface hints:
- Potential tampering with SOC values or charging status could mislead the EV or charging station, affecting session management.

Protocol relevance:
- Understanding DisplayParametersType is crucial for implementing correct display logic in EVs and charging stations.
- The structure supports interoperability by defining a standardized format for SOC and charging status data.

Visible text:
- DisplayParametersType
- PresentSOC
- MinimumSOC
- TargetSOC
- MaximumSOC
- RemainingTimeToMinimumSOC
- RemainingTimeToTargetSOC
- RemainingTimeToMaximumSOC
- ChargingComplete
- BatteryEnergyCapacity
- InletHot
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 125 — Schema diagram - DisplayParametersType</div>


The elements of this message are used according to Table 122.

<div style="text-align: center;">Table 122 — Semantics and type definition for - DisplayParametersType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td rowspan="3">PresentSOC</td><td style='text-align: center; word-wrap: break-word;'>simpleType:</td><td style='text-align: center; word-wrap: break-word;'>Optional:</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>percentValueType</td><td style='text-align: center; word-wrap: break-word;'>Current State of Charge of the EV battery</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Mandatory when service parameter MobilityNeedsMode was set to 2</td></tr><tr><td rowspan="3">MinimumSOC</td><td style='text-align: center; word-wrap: break-word;'>simpleType:</td><td style='text-align: center; word-wrap: break-word;'>Optional:</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>percentValueType</td><td style='text-align: center; word-wrap: break-word;'>Minimum State of Charge EV needs after charging of the EV battery the EV to keep throughout the charging session.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Mandatory when service parameter MobilityNeedsMode was set to 2</td></tr><tr><td rowspan="3">TargetSOC</td><td style='text-align: center; word-wrap: break-word;'>simpleType:</td><td style='text-align: center; word-wrap: break-word;'>Optional:</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>percentValueType</td><td style='text-align: center; word-wrap: break-word;'>Target State of Charge of the EV battery EV needs after charging</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Mandatory when service parameter MobilityNeedsMode was set to 2</td></tr><tr><td rowspan="3">MaximumSOC</td><td style='text-align: center; word-wrap: break-word;'>simpleType:</td><td style='text-align: center; word-wrap: break-word;'>Optional:</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>percentValueType</td><td rowspan="2">The SOC at which the EV will prohibit any further charging.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>refer to Annex A for the type definition</td></tr></table>