The message header contains general information that is included in all messages. Figure 35 shows the schema definition of the V2G message header.

[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 35 — Schema diagram - message header | [V2G20-2676] The message elements of the message header shall be used as defined in Table 31. | Table 31 — Semantics and type definition for a V2G message header
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_315_245_807_386.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema definition of the V2G message header in ISO 15118-20, showing its structure and components.

Detailed description:
The diagram illustrates the schema definition of the V2G message header as per ISO 15118-20. It depicts 'MessageHeaderType' as the root element containing 'SessionID' and 'TimeStamp'. Additionally, it includes an optional 'xmlsig:Signature' element, indicating support for digital signatures for message integrity and authenticity. This structure ensures consistent and secure message exchange between EVCC and SECC.

Entities:
- MessageHeaderType
- SessionID
- TimeStamp
- xmlsig:Signature

Relations:
- MessageHeaderType contains SessionID
- MessageHeaderType contains TimeStamp
- MessageHeaderType optionally contains xmlsig:Signature

Protocol elements:
- MessageHeaderType
- SessionID
- TimeStamp
- xmlsig:Signature
- V2G message header

Security observations:
- The inclusion of 'xmlsig:Signature' suggests support for digital signatures, enhancing message integrity and non-repudiation.
- SessionID is a critical component for session management and message correlation.

Attack surface hints:
- Potential tampering with MessageHeaderType could disrupt session management.
- Forgery of 'xmlsig:Signature' could lead to unauthorized message acceptance.

Protocol relevance:
- This figure is crucial for understanding the structure of V2G message headers, which are fundamental for all message exchanges in ISO 15118-20.
- It highlights the importance of SessionID for maintaining session consistency and TimeStamp for temporal validation.

Visible text:
- MessageHeaderType
- SessionID
- TimeStamp
- xmlsig:Signature
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 35 — Schema diagram - message header</div>


<div style="text-align: center;">[V2G20-2676] The message elements of the message header shall be used as defined in Table 31.</div>


<div style="text-align: center;">Table 31 — Semantics and type definition for a V2G message header</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element Name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>SessionID</td><td style='text-align: center; word-wrap: break-word;'>simpleType: sessionIDType refer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>This message element is used by EVCC and SECC for uniquely identifying a V2G communication session. Refer to 8.3.4.1 for requirements relative to this message element.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>TimeStamp</td><td style='text-align: center; word-wrap: break-word;'>simpleType xs:unsignedLong</td><td style='text-align: center; word-wrap: break-word;'>Timestamp that marks the time of message creation. The value is encoded at microseconds resolution in SECC time, a concept that is defined in 8.3.3.3</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>xmlsig:Signature</td><td style='text-align: center; word-wrap: break-word;'>separate namespace: &quot;http://www.w3.org/2000/09/xmldig#&quot;</td><td style='text-align: center; word-wrap: break-word;'>Optional: This element is used if a certain V2G message requires to be signed.</td></tr></table>

[V2G20-182] Each V2G message containing signed elements shall include the xmlsig:Signature element in the header to be able to transmit the signature attached to signed body message elements of the respective message.

[V2G20-1022] After having received the SessionSetupRes, the EVCC shall check if the SessionID included in any following response messages is the same as the one received during SessionSetupRes.

##### 8.3.3.2 Coordinated activities

One of the primary design goals within this document is to provide the means to coordinate activities on the two sides of the charging cable. For the scheduled control mode, where power schedules are negotiated which then define future behavior, this leads to the necessity of a concept of coordinated time.

In addition, it is necessary to ensure the validity of certificates or to coordinate activities based on power or price schedules which have been created by external secondary actors outside the local communication network. So a clear definition of a relationship to coordinated universal time (UTC) is required.

While time appears like a trivial issue there are a number of technical requirements that need to be satisfied within this context. Besides the regular questions of the handling of leap seconds, time zones