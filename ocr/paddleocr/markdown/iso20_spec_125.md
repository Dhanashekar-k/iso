[V2G20-139] An SDP client shall send SECC discovery request message to the destination local-link multicast address (FF02:1) as defined in IETF RFC 4291.

[V2G20-1254] The SDP client shall send the SECC discovery request message with payload type SDPRequestPayloadID as defined in Table 14.

[V2G20-141] The SDP client shall send the SECC discovery request message with the payload length 2.

[V2G20-142] The SDP client shall send the SECC discovery request message with the payload as defined in Figure 30.

[V2G20-622] An SDP client shall send the payload in the order as shown in Figure 30. A byte with a lower number shall be sent before a byte with a higher number. The payload starts with byte 1 and ends with byte 2.

Byte No.

[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 30 — SECC discovery request message payload | Table 21 — SDP security and protocol option encoding
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_556_567_662_622.jpg
Diagram type: generic_technical_figure
Normative status: illustrative

Short summary:
Illustration of byte numbering for SECC discovery request message payload in ISO 15118-20.

Detailed description:
The image depicts a simplified representation of byte numbering for the SECC discovery request message payload as specified in ISO 15118-20. It shows two adjacent boxes labeled '1' and '2', indicating the sequential order of bytes within the payload. This visualization supports the textual requirement that a byte with a lower number should be transmitted before a byte with a higher number, starting from byte 1 and ending at byte 2. The figure is illustrative and complements the normative text describing the byte ordering in the SDP client's message payload.

Entities:
- SECC
- SDP client
- message payload

Relations:
- Sequential transmission of bytes in the message payload

Protocol elements:
- byte numbering
- message payload
- SDP client

Security observations:
-

Attack surface hints:
-

Protocol relevance:
- This figure helps clarify the byte ordering in the SECC discovery request message payload, which is crucial for correct implementation of the SDP process in ISO 15118-20.

Visible text:
- 12
[/IMAGE_DESCRIPTION]


[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 30 — SECC discovery request message payload | Table 21 — SDP security and protocol option encoding
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_557_648_664_758.jpg
Diagram type: message_flow
Normative status: normative

Short summary:
Illustration of the SECC discovery request message payload structure focusing on security and transport protocol options.

Detailed description:
The image depicts the structure of the SECC discovery request message payload as per ISO 15118-20, specifically highlighting the 'security' and 'transport protocol' fields. It shows how these parameters are encoded within the payload, which is crucial for establishing secure communication between the EVCC and SECC during the SDP phase. The payload's byte order is significant, with lower-numbered bytes being transmitted first, starting from byte 1 and ending at byte 2.

Entities:
- SECC
- EVCC
- SDP client

Relations:
- SECC discovery request message payload includes security and transport protocol fields
- SDP client sends payload in specified byte order

Protocol elements:
- SECC discovery request
- payload structure
- security option
- transport protocol
- byte order
- SDP phase
- TLS
- TCP

Security observations:
- The security field indicates the level of transport layer security used
- The transport protocol field specifies the underlying communication protocol

Attack surface hints:
- Potential tampering with the security and transport protocol fields could disrupt secure communication
- External manipulation of the payload byte order may lead to protocol errors

Protocol relevance:
- This figure is essential for understanding how the SDP client encodes security and transport protocol options in the discovery request
- It clarifies the byte-level structure of the payload, ensuring correct transmission and interpretation by the SECC

Visible text:
- security
- transport protocol
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 30 — SECC discovery request message payload</div>


[V2G20-623] An SDP client shall use the encoding for the requested security option and the requested transport protocol as defined in Table 21.

<div style="text-align: center;">Table 21 — SDP security and protocol option encoding</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Description</td><td style='text-align: center; word-wrap: break-word;'>Security</td><td style='text-align: center; word-wrap: break-word;'>Transport protocol</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Byte no. SDP request message</td><td style='text-align: center; word-wrap: break-word;'>1</td><td style='text-align: center; word-wrap: break-word;'>2</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Byte no. SDP response message</td><td style='text-align: center; word-wrap: break-word;'>19</td><td style='text-align: center; word-wrap: break-word;'>20</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>Applicable values</td><td style='text-align: center; word-wrap: break-word;'>0x00 = secured with TLS\n0x01-0x0F = reserved\n0x10 = No transport layer security\n0x11-0xFF = reserved</td><td style='text-align: center; word-wrap: break-word;'>0x00 = TCP\n0x01-0x0F = reserved\n0x10 = reserved for UDP\n0x11-0xFF = reserved</td></tr></table>

NOTE In this document, all communication after the SDP handshake uses TLS and TCP. Therefore, the parameter "Security" is typically set to "TLS" and the parameter "Transport Protocol" is typically set to "TCP". The value "No transport layer security" for the parameter "Security" is used to continue with unencrypted communication according to DIN SPEC 70121 or ISO 15118-2 with EIM.

##### 7.10.1.6 SECC discovery response message for communication according to ISO 15118-3

The SDP server uses the SDP response message to respond to an SDP request message and provide the IP-address and the port of the SECC to the client.

[V2G20-143]

The SDP server shall be able to extract the source IP address and source port of a received UDP packet (client IP address and port number) and send a UDP packet to the identified IP address and port number.

