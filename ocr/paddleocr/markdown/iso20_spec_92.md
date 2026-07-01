If the V2GTP header contains wrong data (e.g. not supported payload type, wrong payload length, or not supported V2GTP version) the V2GTP entity shall ignore this message.

[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 11 — V2GTP generic header handler
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_480_264_780_1082.jpg
Diagram type: state_machine
Normative status: normative

Short summary:
A state machine illustrating the V2GTP header validation process within ISO 15118-20.

Detailed description:
This state machine diagram outlines the sequential steps involved in validating a V2GTP header during message processing in an EV charging session. It begins with 'Start header check', followed by checks for version and inverse version fields, payload type, and payload length. Each step is associated with a specific requirement code (V2G20-XXX). The process concludes with 'Stop header check'. This flow ensures that only valid messages proceed further in the protocol stack, maintaining integrity and security.

Entities:
- V2GTP entity
- EVCC
- SECC

Relations:
- Sequential relationship between header check steps
- Transition from start to stop based on validation outcomes

Protocol elements:
- V2GTP header
- version field
- inverse version field
- payload type
- payload length
- V2GTP entity
- message validation

Security observations:
- Ensures only correctly formatted messages are processed, reducing risk of malformed data attacks
- Version checking helps prevent compatibility issues and potential exploitation of outdated protocols

Attack surface hints:
- Potential vulnerability if version or payload checks are bypassed
- External input validation is critical at the V2GTP entity interface

Protocol relevance:
- This figure is crucial for understanding how message integrity is maintained in ISO 15118-20
- It highlights the importance of header validation in preventing protocol misuse

Visible text:
- Start header check
- [V2G20-090]
- check version and inverse version field
- [V2G20-092]
- check payload type
- [V2G20-094]
- check payload length
- [V2G20-096]
- stop header check
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 11 — V2GTP generic header handler</div>


### 7.9 Presentation layer

#### 7.9.1 XML and efficient XML interchange (EXI)

##### 7.9.1.1 Overview

For the purpose of describing the V2G message set the presentation layer uses the widely adopted XML data representation. The document defines messages (i.e. data structures and data types) based on XML schema which allows the type aware use of XML and enables simplified validity evaluation of exchanged messages.

## [V2G20-097]

When transmitting V2G messages defined in this document by using XML all V2G entities shall use encoding format according to definitions of W3C EXI 1.0.

##### 7.9.1.2 Efficient XML interchange