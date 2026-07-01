[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 170 — Schema diagram - Dynamic_AC_CLReqControlModeType
The elements of this message are used according to Table 161. | Table 161 — Semantics and type definition for Dynamic_AC_CLReqControlModeType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_204_170_985_1016.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of Dynamic_AC_CLReqControlModeType showing its extension elements and their hierarchical structure.

Detailed description:
This schema diagram illustrates the structure of the Dynamic_AC_CLReqControlModeType element within the ISO 15118-20 standard. It shows how this type extends v2gci_ct:Dynamic_CLReqControlModeType and includes various child elements related to energy requests, charge power limits, and present power states. The diagram highlights the hierarchical relationship between the main type and its sub-elements, which are crucial for defining dynamic control modes during AC charging sessions.

Entities:
- Dynamic_AC_CLReqControlModeType
- v2gci_ct:Dynamic_CLReqControlModeType
- DepartureTime
- EVTargetEnergyRequest
- EVMaximumEnergyRequest
- EVMinimumEnergyRequest
- EVMaximumChargePower
- EVMinimumChargePower
- EVPresentActivePower
- EVPresentReactivePower

Relations:
- Dynamic_AC_CLReqControlModeType extends v2gci_ct:Dynamic_CLReqControlModeType
- DepartureTime, EVTargetEnergyRequest, EVMaximumEnergyRequest, and EVMinimumEnergyRequest are direct children of Dynamic_AC_CLReqControlModeType
- EVMaximumChargePower, EVMinimumChargePower, EVPresentActivePower, and EVPresentReactivePower have phase-specific variants (L2, L3)

Protocol elements:
- Dynamic_AC_CLReqControlModeType
- v2gci_ct:Dynamic_CLReqControlModeType
- DepartureTime
- EVTargetEnergyRequest
- EVMaximumEnergyRequest
- EVMinimumEnergyRequest
- EVMaximumChargePower
- EVMinimumChargePower
- EVPresentActivePower
- EVPresentReactivePower
- extension

Security observations:
- The schema does not directly indicate security mechanisms but defines data elements that could be part of secure message exchanges.
- Elements like DepartureTime and energy/power requests may require integrity protection to prevent tampering.

Attack surface hints:
- Potential manipulation of energy requests and charge power limits could impact charging session efficiency and grid stability.
- Tampering with departure time might affect scheduling and load management.

Protocol relevance:
- Understanding this schema is essential for implementing correct message structures in EVCC to SECC communications.
- It ensures interoperability by defining the required data elements for dynamic control mode requests in AC charging.

Visible text:
- Dynamic_AC_CLReqControlModeType
- v2gci_ct:Dynamic_CLReqControlModeType (extension)
- DepartureTime
- EVTargetEnergyRequest
- EVMaximumEnergyRequest
- EVMinimumEnergyRequest
- EVMaximumChargePower
- EVMaximumChargePower_L2
- EVMaximumChargePower_L3
- EVMinimumChargePower
- EVMinimumChargePower_L2
- EVMinimumChargePower_L3
- EVPresentActivePower
- EVPresentActivePower_L2
- EVPresentActivePower_L3
- EVPresentReactivePower
- EVPresentReactivePower_L2
- EVPresentReactivePower_L3
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 170 — Schema diagram - Dynamic_AC_CLReqControlModeType The elements of this message are used according to Table 161.</div>


<div style="text-align: center;">Table 161 — Semantics and type definition for Dynamic_AC_CLReqControlModeType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>DepartureTime</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs:unsignedInt</td><td style='text-align: center; word-wrap: break-word;'>Optional:DepartureTime given to the EVCC by the user, will overwrite the last given DepartureTime.This element is used to indicate when the EV intends to finish the energy transfer process.The value is encoded in seconds since the TimeStamp of the message header (see [V2G20-2104]).</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVTargetEnergyRequest</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>The energy request of the EV it needs to fulfil the target SOC as specified by the owner.</td></tr></table>