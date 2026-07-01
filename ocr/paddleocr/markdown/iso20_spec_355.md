## Figure 193 — Schema diagram - Alternative SECCType

The elements of this message are used according to Table 184.

<div style="text-align: center;">Table 184 — Semantics and type definition for AlternativeSECCType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>SSID</td><td style='text-align: center; word-wrap: break-word;'>simpleType: identifierType refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional: SSID (Service Set ID) of the WLAN of the SECC</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>BSSID</td><td style='text-align: center; word-wrap: break-word;'>simpleType: bSSIDType refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional: BSSID (Basic Service Set ID) of the WLAN of the SECC (MAC address of the AP)</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>IPAddress</td><td style='text-align: center; word-wrap: break-word;'>simpleType: ipaddressType refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional: IP address of the SECC</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Port</td><td style='text-align: center; word-wrap: break-word;'>simpleType: xs:unsignedShort</td><td style='text-align: center; word-wrap: break-word;'>Optional: TCP port number of the SECC</td></tr></table>

###### 8.3.5.6.3 Data types related to power transfer

The following complex data types are used in messages which are controlling power transfer.

####### 8.3.5.6.3.1 WPT EVPC Power Control Parameter Type

[V2G20-5104] The EVCC and the SECC shall implement this type as defined in Figure 194 and Table 185.

[IMAGE_DESCRIPTION]
Clause context: 8.3.5.6.3.1 WPT EVPC Power Control Parameter Type
Caption: Figure 194 — Schema diagram - WPT_EVPCPowerControlParameterType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_198_1032_922_1221.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the composition of the WPT_EVPCPowerControlParameterType in ISO 15118-20.

Detailed description:
This schema diagram represents the structure of the WPT_EVPCPowerControlParameterType, which is a data type used in the ISO 15118-20 standard for wireless power transfer (WPT) between an Electric Vehicle (EV) and a Charging Station. It shows the hierarchical relationship where WPT_EVPCPowerControlParameterType contains four child elements: EVPCCoilCurrentRequest, EVPCCoilCurrentInformation, EVPCCurrentOutputInformation, and EVPCVoltageOutputInformation. These elements are likely used to convey control parameters related to current and voltage during the WPT process.

Entities:
- WPT_EVPCPowerControlParameterType
- EVPCCoilCurrentRequest
- EVPCCoilCurrentInformation
- EVPCCurrentOutputInformation
- EVPCVoltageOutputInformation

Relations:
- WPT_EVPCPowerControlParameterType contains EVPCCoilCurrentRequest
- WPT_EVPCPowerControlParameterType contains EVPCCoilCurrentInformation
- WPT_EVPCPowerControlParameterType contains EVPCCurrentOutputInformation
- WPT_EVPCPowerControlParameterType contains EVPCVoltageOutputInformation

Protocol elements:
- WPT_EVPCPowerControlParameterType
- EVPCCoilCurrentRequest
- EVPCCoilCurrentInformation
- EVPCCurrentOutputInformation
- EVPCVoltageOutputInformation

Security observations:
- No explicit security mechanisms are depicted in this schema diagram.
- The integrity and confidentiality of the WPT_EVPCPowerControlParameterType and its elements should be ensured through higher-level protocol security measures.

Attack surface hints:
- Potential tampering with the values of EVPCCoilCurrentRequest, EVPCCoilCurrentInformation, EVPCCurrentOutputInformation, and EVPCVoltageOutputInformation could affect the safety and efficiency of the WPT process.

Protocol relevance:
- Understanding the structure of WPT_EVPCPowerControlParameterType is crucial for implementing correct data exchange between the EVCC and SECC in WPT scenarios.
- This schema helps ensure consistency in the definition and usage of power control parameters across different implementations of ISO 15118-20.

Visible text:
- WPT_EVPCPowerControlParameterType
- EVPCCoilCurrentRequest
- EVPCCoilCurrentInformation
- EVPCCurrentOutputInformation
- EVPCVoltageOutputInformation
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 194 — Schema diagram - WPT_EVPCPowerControlParameterType</div>


The elements of this message are used according to Table 185.