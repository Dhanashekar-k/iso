[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure 162 — Schema diagram — ReceiptType | Table 153 — Semantics and type definition for ReceiptType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_390_168_870_482.jpg
Diagram type: certificate_structure
Normative status: normative

Short summary:
A schema diagram illustrating the structure of the ReceiptType element within the ISO 15118-20 standard, detailing its cost-related components.

Detailed description:
The image presents a schema diagram for the ReceiptType element, which is part of the ISO 15118-20 standard's data model. It shows ReceiptType as a container for various cost-related elements including TimeAnchor, EnergyCosts, OccupancyCosts, AdditionalServicesCosts, OverstayCosts, and TaxCosts. Each of these elements represents different types of costs that may be included in a charging session receipt. The diagram indicates that there can be up to ten instances of the TaxCosts element, suggesting flexibility in how taxes are reported.

Entities:
- ReceiptType
- TimeAnchor
- EnergyCosts
- OccupancyCosts
- AdditionalServicesCosts
- OverstayCosts
- TaxCosts

Relations:
- ReceiptType contains multiple cost-related elements
- TaxCosts can occur 0 to 10 times within ReceiptType

Protocol elements:
- ReceiptType
- cost elements
- data structure
- schema representation

Security observations:
- The structure does not directly imply any security mechanisms but is critical for accurate cost reporting, which could be a target for tampering if not properly secured.

Attack surface hints:
- Potential manipulation of cost elements within ReceiptType could lead to billing discrepancies.
- External systems relying on this data should validate the integrity of the ReceiptType structure.

Protocol relevance:
- Understanding the ReceiptType structure is essential for implementing correct cost calculation and reporting in EV charging sessions.
- The schema ensures consistency in how different cost components are communicated between EVCC and SECC.

Visible text:
- ReceiptType
- TimeAnchor
- EnergyCosts
- OccupancyCosts
- AdditionalServicesCosts
- OverstayCosts
- TaxCosts
- 0..10
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 162 — Schema diagram — ReceiptType</div>


The elements of this message are used according to Table 153.

<div style="text-align: center;">Table 153 — Semantics and type definition for ReceiptType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>TimeAnchor</td><td style='text-align: center; word-wrap: break-word;'>simpleType:xs-unsignedLong</td><td style='text-align: center; word-wrap: break-word;'>The time at which the receipt was issued. The value is encoded at microseconds resolution in SECC time, a concept that is defined in 8.3.3.3.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>EnergyCosts</td><td style='text-align: center; word-wrap: break-word;'>complexType:DetailedCostTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional:Energy cost - reported in amount (kWh) and costPerUnit (current per kWh).</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>OccupancyCosts</td><td style='text-align: center; word-wrap: break-word;'>complexType:DetailedCostTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional:Occupancy cost - reported in amount (duration) and costPerUnit (cost per duration).</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>AdditionalServicesCosts</td><td style='text-align: center; word-wrap: break-word;'>complexType:DetailedCostTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional:Cost of additional services - name of service, and cost of the service</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>OverstayCosts</td><td style='text-align: center; word-wrap: break-word;'>complexType:DetailedCostTyperefer to Annex A for the type definition</td><td style='text-align: center; word-wrap: break-word;'>Optional:Overstay cost - reported in amount (duration) and costPerUnit (current per duration).</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>TaxCosts</td><td style='text-align: center; word-wrap: break-word;'>complexType:DetailedTaxTyperefer to 8.3.5.3.60</td><td style='text-align: center; word-wrap: break-word;'>Optional:Tax cost - name of tax rule and cost of the tax</td></tr></table>

[V2G20-1918] There shall be at least one cost per ReceiptType.

[V2G20-1919] If the receipt is based on kWh measurements, then the associated MeterInfo shall be sent as well.

###### 8.3.5.3.60 Detailed Tax Type