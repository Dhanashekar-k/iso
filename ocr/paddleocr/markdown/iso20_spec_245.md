[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 97 — Schema diagram - VehicleCheckOutRes | Table 93 — Semantics and type definition for VehicleCheckOutRes
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_253_174_818_382.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema diagram illustrating the structure of VehicleCheckOutResType within the ISO 15118-20 protocol.

Detailed description:
This schema diagram details the composition of the VehicleCheckOutResType, which extends v2gci_ct:V2GResponseType. It includes a Header, ResponseCode, and EVSECheckOutStatus as its components. This structure is crucial for defining the response format during the checkout process between the EVCC and SECC in ISO 15118-20 communications.

Entities:
- VehicleCheckOutResType
- v2gci_ct:V2GResponseType
- Header
- ResponseCode
- EVSECheckOutStatus

Relations:
- VehicleCheckOutResType extends v2gci_ct:V2GResponseType
- VehicleCheckOutResType contains Header, ResponseCode, and EVSECheckOutStatus

Protocol elements:
- VehicleCheckOutResType
- v2gci_ct:V2GResponseType
- Header
- ResponseCode
- EVSECheckOutStatus

Security observations:
- The structure ensures that critical information like EVSECheckOutStatus is included in the response, which is essential for secure state transitions during checkout.

Attack surface hints:
- Potential tampering with ResponseCode or EVSECheckOutStatus could disrupt the checkout process, indicating the need for integrity checks.

Protocol relevance:
- Understanding this schema is vital for implementing correct message formats in the checkout phase of ISO 15118-20.
- It defines how the SECC communicates the status of the checkout process back to the EVCC.

Visible text:
- VehicleCheckOutResType
- v2gci_ct:V2GResponseType (extension)
- Header
- ResponseCode
- EVSECheckOutStatus
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 97 — Schema diagram - VehicleCheckOutRes</div>


<div style="text-align: center;">Table 93 — Semantics and type definition for VehicleCheckOutRes</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Header</td><td style='text-align: center; word-wrap: break-word;'>complexType:MessageHeaderTyperefer to 8.3.3</td><td style='text-align: center; word-wrap: break-word;'>Contains general information, used for all messages.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>ResponseCode</td><td style='text-align: center; word-wrap: break-word;'>simpleType:responseCodeTypeenumerationrefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>ResponseCode indicating the acknowledgment status of any of the V2G messages received by the SECC.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVSECheckOutStatus</td><td style='text-align: center; word-wrap: break-word;'>simpleType:evseCheckOutStatusTypeenumerationrefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Set &quot;scheduled&quot; or &quot;completed&quot;. This element is used to inform to the EVCC the CheckOut status.</td></tr></table>

#### 8.3.5 Complex data types

##### 8.3.5.1 Overview

This subclause defines complex data types (complexType), which are used in the messages. Complex data types are composed of several elements which themselves are based on simple data types.

NOTE Types starting with xs: are defined by W3C XML Schema 2 documents.

##### 8.3.5.2 Physical Values

[V2G20-1813] The absolute value of the element defining the maximum shall always be greater than the absolute value defining the matching minimum, e.g. EVMaximumChargePower and EVMimimumChargeCurrent. This relationship shall also be maintained if the values of an element pair get communicated in two different messages.

[V2G20-1204] For all message elements of type RationalNumberType the SECC and the EVCC shall apply the value range and unit definition as according to Table 94.

Table 94 — Value range and unit definition for message elements using RationalNumberType


<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Physical unit</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>BatteryEnergyCapacity</td><td style='text-align: center; word-wrap: break-word;'>Wh</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVEnergyRequest</td><td style='text-align: center; word-wrap: break-word;'>Wh</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EVMaximumChargeCurrent</td><td style='text-align: center; word-wrap: break-word;'>A</td></tr></table>

Copied with the permission of ANSI on behalf of ISO in connection with USDOT National Electric Vehicle Infrastructure (NEVI) Formula Program. Copying not permitted. ©ISO. All rights reserved.