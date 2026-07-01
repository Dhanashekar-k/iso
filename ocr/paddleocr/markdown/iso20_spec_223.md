[V2G20-5028]

The EVCC and the SECC shall implement the message elements as defined in Table 79 and Figure 83.



[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 83 — Schema diagram - WPT_ChargeLoopRes | Table 79 — Semantics and type definition for WPT_ChargeLoopRes
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_182_244_912_967.jpg
Diagram type: certificate_structure
Normative status: normative

Short summary:
Schema diagram illustrating the structure of WPT_ChargeLoopResType, extending v2gci_ct:ChargeLoopResType, relevant for EVSE-EVCC communication in ISO 15118-20.

Detailed description:
The schema diagram depicts the hierarchical structure of WPT_ChargeLoopResType, which extends v2gci_ct:ChargeLoopResType. It includes mandatory elements like Header, ResponseCode, EVSEStatus, MeterInfo, and Receipt. Additionally, it shows optional elements related to power requests and diagnostics, such as EVPCPowerRequest, SDPowerInput, SPCMaxOutputPowerLimit, SPCMinOutputPowerLimit, SPCChargeDiagnostics, SPCEperatingFrequency, SPCPowerControlParameter, and ManufacturerSpecificDataContainer. This structure is crucial for defining the message format during wireless power transfer charge loop responses between the EVCC and SECC.

Entities:
- WPT_ChargeLoopResType
- v2gci_ct:ChargeLoopResType
- Header
- ResponseCode
- EVSEStatus
- MeterInfo
- Receipt
- EVPCPowerRequest
- SDPowerInput
- SPCMaxOutputPowerLimit
- SPCMinOutputPowerLimit
- SPCChargeDiagnostics
- SPCOperatingFrequency
- SPCPowerControlParameter
- ManufacturerSpecificDataContainer

Relations:
- WPT_ChargeLoopResType extends v2gci_ct:ChargeLoopResType
- Header, ResponseCode, EVSEStatus, MeterInfo, and Receipt are direct children of v2gci_ct:ChargeLoopResType
- EVPCPowerRequest, SDPowerInput, SPCMaxOutputPowerLimit, SPCMinOutputPowerLimit, SPCChargeDiagnostics, SPCEperatingFrequency, SPCPowerControlParameter, and ManufacturerSpecificDataContainer are nested under WPT_ChargeLoopResType

Protocol elements:
- WPT_ChargeLoopResType
- v2gci_ct:ChargeLoopResType
- Header
- ResponseCode
- EVSEStatus
- MeterInfo
- Receipt
- EVPCPowerRequest
- SDPowerInput
- SPCMaxOutputPowerLimit
- SPCMinOutputPowerLimit
- SPCChargeDiagnostics
- SPCOperatingFrequency
- SPCPowerControlParameter
- ManufacturerSpecificDataContainer

Security observations:
- The structure ensures that critical information like EVSEStatus and MeterInfo is included in every response, enhancing transparency and security in EVSE-EVCC communications.
- Optional elements like SPCChargeDiagnostics provide additional data integrity checks but may also expose more internal system details.

Attack surface hints:
- Potential vulnerabilities could arise if optional diagnostic elements are misused to infer internal states of the EVSE or EVCC.
- The inclusion of ManufacturerSpecificDataContainer suggests a possible entry point for proprietary data manipulation attacks.

Protocol relevance:
- This figure is essential for understanding the message format of WPT_ChargeLoopRes, ensuring interoperability between different EVSE and EVCC implementations.
- It provides a clear definition of required and optional elements, aiding in the development of compliant software stacks.

Visible text:
- WPT_ChargeLoopResType
- v2gci_ct:ChargeLoopResType (extension)
- Header
- ResponseCode
- EVSEStatus
- MeterInfo
- Receipt
- EVPCPowerRequest
- SDPowerInput
- SPCMaxOutputPowerLimit
- SPCMinOutputPowerLimit
- SPCChargeDiagnostics
- SPCOperatingFrequency
- SPCPowerControlParameter
- ManufacturerSpecificDataContainer
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 83 — Schema diagram - WPT_ChargeLoopRes</div>


The elements of this message are used according to Table 79.

<div style="text-align: center;">Table 79 — Semantics and type definition for WPT_ChargeLoopRes</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTyperefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVPCPowerRequest</td><td style='text-align: center; word-wrap: break-word;'>complexTypeRationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Power value which was requested by the EVCC</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>SDPowerInput</td><td style='text-align: center; word-wrap: break-word;'>complexTypeRationalNumberTyperefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:DC power consumed from the MF-WPT system input by the supply device in Watt. The EVCC compares the value with the received EVPCPowerOutput in order to detect possible misbehavior. This value is for information only without any impact on safety relative actions.</td></tr></table>