### 7.2 Service primitive concept of OSI layered architecture

#### 7.2.1 Overview

This subclause explains how the OSI layered architecture is applied for the purpose of this document. It is intended to provide simple means for describing the interfaces between the individual communication protocol layers required by this document and furthermore allows for defining timing requirements more precisely.

Services are specified by describing the service primitives and parameters that characterize a service. This is an abstract definition of services and does not force a particular implementation.

Figure 3 depicts a simplified view of OSI layer interaction sufficient to understand the OSI layered architecture principles for the context of this document.

[IMAGE_DESCRIPTION]
Clause context: 7.2.1 Overview
Caption: Figure 3 — OSI layered architecture principles
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_117_561_1011_1161.jpg
Diagram type: architecture_diagram
Normative status: illustrative

Short summary:
Simplified OSI layer interaction for V2G entities showing data exchange between peer entities at different layers.

Detailed description:
The diagram illustrates the OSI layered architecture principles within the context of V2G (Vehicle-to-Grid) communication. It shows two V2G entities, m and m+1, interacting through layers i and i+1. Layer i handles the actual data transmission between peer entities using PDUs (Protocol Data Units), while layer i+1 manages request and response data. The interaction includes I-DATA.request, I-DATA.confirmation, I-DATA.indication, and I-DATA.response primitives, demonstrating how data is encapsulated with Protocol Control Information (PCI) and Service Data Units (SDU) during transmission.

Entities:
- V2G entity m
- V2G entity m+1
- layer i
- layer i+1

Relations:
- data transmission between peer entities
- I-DATA.request(i-SDU_m)
- I-DATA.confirmation(i-SDU_m+1)
- I-DATA.indication(i-SDU_m)
- I-DATA.response(i-SDU_m+1)

Protocol elements:
- i-PDU_m [i-PCI+i-SDU]
- i-PDU_m+1 [i-PCI+i-SDU]
- layer i+1 request data_m
- layer i+1 response data_m+1
- layer i+1 request data_m+1

Security observations:
- The diagram does not explicitly show security mechanisms but implies that data integrity and confidentiality should be considered at each layer.
- PCI may contain security-related information necessary for proper data handling.

Attack surface hints:
- Potential interception or manipulation of i-PDUs during data transmission between peer entities.
- Possible tampering with SDUs or PCIs if not properly secured.

Protocol relevance:
- This figure is crucial for understanding how data is structured and transmitted between V2G entities according to OSI principles.
- It highlights the importance of layer-specific protocols and their roles in V2G communication.
- Understanding this interaction is essential for designing secure and efficient V2G communication systems.

Visible text:
- V2G entity m
- V2G entity m+1
- layer i+1
- layer i
- I-DATA.request(i-SDU_m)
- I-DATA.confirmation(i-SDU_m+1)
- I-DATA.indication(i-SDU_m)
- I-DATA.response(i-SDU_m+1)
- i-PDU_m [i-PCI+i-SDU]
- i-PDU_m+1 [i-PCI+i-SDU]
- data transmission between peer entities
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 3 — OSI layered architecture principles</div>


When a layer i+1 instance of V2G entity m exchanges data with a layer i+1 instance of V2G entity m+1 each instance uses services of an instance of layer i. A service is defined as a set of service primitives.

#### 7.2.2 Syntax of service primitives

Service primitives are described with the following syntax:

- [Initial of layer]-[NAME].[primitive type](parameter list);

## 18 

Copied with the permission of ANSI on behalf of ISO in connection with USDOT National Electric Vehicle Infrastructure (NEVI) Formula Program. Copying not permitted. ©ISO. All rights reserved.