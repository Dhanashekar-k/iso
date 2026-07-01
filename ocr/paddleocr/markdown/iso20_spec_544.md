[IMAGE_DESCRIPTION]
Clause context:
Caption: Figure H.13 — Activities required for OEM certificate provisioning
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_157_156_1103_1061.jpg
Diagram type: sequence_diagram
Normative status: illustrative

Short summary:
Sequence of activities for OEM certificate provisioning in ISO 15118-20, covering vehicle production, delivery, contract conclusion, and first charging session.

Detailed description:
This sequence diagram illustrates the process of OEM certificate provisioning within the ISO 15118-20 framework. It begins with vehicle production where a unique OEM provisioning certificate is created and installed in each vehicle. During vehicle delivery, the CertID of the OEM provisioning certificate is provided to the customer. At contract conclusion, the CertID is sent to the contract partner (such as a mobility provider or utility) who assigns the vehicle to the contract. Finally, during the first charging session, the OEM provisioning certificate is transmitted to the SECC, which forwards it to the clearing house/utility. The clearing house checks the OEM provisioning certificate, identifies the contract, creates a contract certificate including its private key, and sends it back to the SECC. The SECC then stores the contract certificate in the vehicle while retaining the OEM provisioning certificate.

Entities:
- Vehicle
- OEM provisioning certificate
- Customer
- Contract partner (mobility provider/utility)
- Clearing house/utility
- SECC

Relations:
- create and install OEM provisioning certificate in vehicle
- transmit CertID to customer
- send CertID to contract partner
- transmit OEM provisioning certificate to SECC
- forward OEM provisioning certificate to clearing house
- check OEM provisioning certificate and create contract certificate
- store contract certificate in vehicle

Protocol elements:
- OEM provisioning certificate
- CertID
- contract certificate
- private key
- SECC
- clearing house/utility
- first charging session

Security observations:
- OEM provisioning certificate is unique per vehicle ensuring individual identification
- CertID is shared between multiple parties requiring secure handling
- Private key inclusion in contract certificate implies need for strong encryption and secure storage

Attack surface hints:
- Potential interception of CertID during transmission
- Risk of unauthorized access to private key in contract certificate
- Trust boundary between vehicle, SECC, and clearing house/utility

Protocol relevance:
- This diagram is crucial for understanding the certificate provisioning process in ISO 15118-20
- It highlights the importance of secure certificate management throughout the vehicle lifecycle
- The sequence ensures proper authentication and authorization for EV charging sessions

Visible text:
- Vehicle production:
- create OEM provisioning certificate (unique for each individual vehicle)
- install in vehicle
- Vehicle delivery:
- CertID of the OEM provisioning certificate is given to customer (e.g. in an information sheet/customer letter)
- Contract conclusion:
- when confirming a contract: send CertID of the OEM provisioning certificate to the contract partner (mobility provider/utility)
- Clearing house/utility: assign vehicle (CertID) to the contract
- First charging (with this contract):
- transmit OEM provisioning certificate
- store contract certificate in vehicle (OEM provisioning cert. remains in the vehicle)
- forward OEM provisioning certificate
- create and send a contract certificate (incl. its private key)
- check OEM provisioning certificate and identify contract
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure H.13 — Activities required for OEM certificate provisioning</div>


#### H.5.1 Processes

##### H.5.1.1 Vehicle production

At EV production time, unique OEM provisioning certificates and the corresponding private keys are installed in each EV (refer to Figure H.13 – Step 1). Each OEM provisioning certificate contains a unique ID (for short: PCID) and is derived from the OEM provisioning root certificate of the issuing OEM.

##### H.5.1.2 Vehicle hand-over

At or before EV hand-over, the customer is informed about his/her PCID (refer to Figure H.13, step 2), e.g. by distributing information sheets, integrating the PCID in the EV documentation, offering online access to the PCID, etc.

##### H.5.1.3 Contract conclusion