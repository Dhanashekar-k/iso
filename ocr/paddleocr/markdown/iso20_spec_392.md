[V2G20-1400] The EVCC shall wait for the pre charging to finish, indicated by the EV determining that the EVSE output voltage, as measured inside the EV, has sufficiently been adjusted to the EV RESS voltage.

[V2G20-706] The EVCC shall stop waiting for the pre charging to finish and stop monitoring the V2G_EVCC_DC_PreCharge_Timer when V2G_EVCC_DC_PreCharge_Timer is equal or larger than V2G_EVCC_DC_PreCharge_Timeout. It shall then apply the error handling as defined in 8.6.

[V2G20-1401] The EVCC shall stop monitoring the V2G_EVCC_DC_PreCharge_Timer when V2G_EVCC_DC_PreCharge_Timer is smaller than V2G_EVCC_DC_PreCharge_Timeout and pre charging has finished, indicated by the EV determining that the EVSE output voltage, as measured inside the EV, has sufficiently been adjusted to the EV RESS voltage. It shall then process the response message as defined in 8.6.

##### 8.5.5.3 WPT specific timings

Operational timing requirements are given in IEC 61980-2.

#### 8.5.6 V2G message synchronization for AC and DC with IEC 61851-1 signalling

##### 8.5.6.1 Overview

ISO 15118 based energy transfer control extends PWM signal over a control pilot wire according to IEC 61851-1:2017, Annex A. For this, the messaging on application layer is synchronized with the CP states defined in IEC 61851-1:2017, Annex A.

ISO 15118 based messaging is able to manage the AC and DC charging process for a complete charging session from the beginning to the end in 5 % or 100 % duty cycle case.

In this subclauses, terms and definitions in requirements are applied as defined in ISO 15118-3 and IEC 61851-1:2017, Annex A.

Figure 214 shows an example for AC energy transfer with BC and HLC-C in relation to service session and phases of data link setup, V2G setup and V2G power transfer loop during a V2G communication session.

[IMAGE_DESCRIPTION]
Clause context: 8.5.6.1 Overview
Caption: Figure 214 — AC example for BC and HLC-C energy transfer in relation to service session
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_151_1066_1113_1350.jpg
Diagram type: sequence_diagram
Normative status: illustrative

Short summary:
Sequence diagram illustrating AC energy transfer phases including plug-in, data link setup, V2G setup, power transfer, and plug-out within a service session.

Detailed description:
This sequence diagram depicts the AC energy transfer process according to ISO 15118-20, specifically focusing on the BC and HLC-C modes. It outlines the chronological progression from plug-in through various phases including data link setup, V2G setup, power transfer, and finally plug-out. Key messages exchanged between the EVCC and SECC are highlighted, such as D-LINK_READY.indication, SessionSetupReq, PowerDeliveryRes, and SessionStopRes. The diagram emphasizes the transition points and the relationship between different phases within a service session.

Entities:
- EVCC
- SECC
- Service session
- V2G communication session
- BC

Relations:
- Plug-in initiates the sequence
- D-LINK_READY.indication confirms link establishment
- SessionSetupReq starts the V2G setup phase
- PowerDeliveryRes with ResponseCode=OK enables power transfer
- SessionStopRes concludes the session before plug-out

Protocol elements:
- D-LINK_READY.indication
- SessionSetupReq
- PowerDeliveryRes
- SessionStopRes
- Data link setup
- V2G setup
- Power transfer
- V2G communication session
- Service session
- BC
- HLC-C

Security observations:
- The diagram implies secure message exchanges during critical phases like V2G setup and power transfer, likely involving TLS and authentication mechanisms.
- The establishment of a valid control pilot and link ensures a secure initial connection.

Attack surface hints:
- Potential vulnerabilities exist at the data link setup and V2G setup phases where interception or tampering could disrupt the session.
- The power transfer phase may be targeted for unauthorized access if not properly secured.

Protocol relevance:
- This figure is crucial for understanding the sequence of events in an AC energy transfer session as per ISO 15118-20.
- It clarifies the interaction between the EVCC and SECC during different phases of a service session.
- The diagram aids in identifying entry and exit conditions for the V2G power transfer loop, which is essential for normal operation.

Visible text:
- D-LINK_READY.indication(Link established)
- Valid control pilot
- SessionSetupReq
- Data link setup
- V2G setup
- Power transfer
- BC
- V2G communication session
- Service session
- time
- Plug-in
- Plug-out
- PowerDeliveryRes(ResponseCode = OK)
- SessionStopRes
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 214 — AC example for BC and HLC-C energy transfer in relation to service session</div>


The V2G power transfer loop is defined as V2G messaging phase for controlling the energy transfer process by the ISO 15118 series in normal operation. The power transfer phase under control of the ISO 15118 series is defined as high level communication charging (HLC-C).

The entry and exit conditions for the V2G power transfer loop are as follows: