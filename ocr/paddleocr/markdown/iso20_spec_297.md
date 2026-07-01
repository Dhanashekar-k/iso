###### 8.3.5.3.55 OverstayRuleListType

This type represents rules used to discourage EVs from staying too long at an EVSE. The typical scenario would be an EV finishes charging, but the driver does not return to move the car for several hours causing other people to not be able to charge.

The overstay would become active by either a time trigger (OverstayTimeThreshold) or a power level trigger (OverstayPowerThreshold). Once either of those triggers become active, then the OverstayRule becomes active. The price of the overstay is defined in list of OverstayRules.

Once the overstay is triggered, the OverstayRules become active when the time from triggering is greater than their StartTime.

[V2G20-1909]

The SECC and the EVCC shall implement this type as defined in Figure 158 and Table 149.



[IMAGE_DESCRIPTION]
Clause context: 8.3.5.3.55 OverstayRuleListType
Caption: Figure 158 — Schema diagram - OverstayRuleListType | Table 149 — Semantics and type definition for OverstayRuleListType
Image path: OCR_output_1.5/markdown/imgs/img_in_image_box_281_570_842_734.jpg
Diagram type: schema_diagram
Normative status: normative

Short summary:
Schema representation of OverstayRuleListType showing its relationship with OverstayRule and associated thresholds.

Detailed description:
This schema diagram illustrates the structure of OverstayRuleListType within the ISO 15118-20 standard. It shows that OverstayRuleListType contains multiple instances (1..5) of OverstayRule, each associated with OverstayTimeThreshold and OverstayPowerThreshold. This structure defines how overstay rules are organized and activated based on time and power thresholds during EV charging sessions.

Entities:
- OverstayRuleListType
- OverstayRule
- OverstayTimeThreshold
- OverstayPowerThreshold

Relations:
- OverstayRuleListType contains 1 to 5 instances of OverstayRule
- Each OverstayRule is associated with OverstayTimeThreshold and OverstayPowerThreshold

Protocol elements:
- OverstayRuleListType
- OverstayRule
- OverstayTimeThreshold
- OverstayPowerThreshold

Security observations:
- The structure ensures clear definition of overstay conditions, reducing ambiguity in rule activation.
- Proper implementation of thresholds is critical to prevent unauthorized or unintended overstay scenarios.

Attack surface hints:
- Potential manipulation of OverstayTimeThreshold or OverstayPowerThreshold could lead to evasion of overstay rules.
- External factors affecting time or power measurements may impact the correct application of overstay rules.

Protocol relevance:
- This figure is essential for understanding how overstay rules are structured and applied in EV charging sessions.
- It provides a basis for implementing consistent overstay detection and management across EVCC and SECC.

Visible text:
- OverstayRuleListType
- OverstayTimeThreshold
- OverstayPowerThreshold
- OverstayRule
- 1..5
[/IMAGE_DESCRIPTION]


<div style="text-align: center;">Figure 158 — Schema diagram - OverstayRuleListType</div>


The elements of this message are used according to Table 149.

<div style="text-align: center;">Table 149 — Semantics and type definition for OverstayRuleListType</div>



<table border=1 style='margin: auto; word-wrap: break-word;'><tr><td style='text-align: center; word-wrap: break-word;'>Element name</td><td style='text-align: center; word-wrap: break-word;'>Type</td><td style='text-align: center; word-wrap: break-word;'>Semantics</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>OverstayTimeThreshold</td><td style='text-align: center; word-wrap: break-word;'>simpleTypexs:unsignedInt</td><td style='text-align: center; word-wrap: break-word;'>Optional:Time till overstay is applied.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>OverstayPowerThreshold</td><td style='text-align: center; word-wrap: break-word;'>complexType:RationalNumberTypeRefer to 8.3.5.3.8</td><td style='text-align: center; word-wrap: break-word;'>Optional:Power threshold at which the overstay applies.</td></tr><tr><td style='text-align: center; word-wrap: break-word;'>OverstayRule</td><td style='text-align: center; word-wrap: break-word;'>complexType:OverstayRuleTypeRefer to 8.3.5.3.56</td><td style='text-align: center; word-wrap: break-word;'>Overstay rules that will be applied.</td></tr></table>

[V2G20-1910] There shall be only one overstay active at any time.

[V2G20-1911] The OverstayRule(s) shall become active when the time matches the OverstayTimeThreshold + the time when the OverstayRuleList became active or when the power being transferred is less than OverstayPowerThreshold.

[V2G20-1912] When a new overstay becomes active, the overstay that was previously active shall become inactive.

[V2G20-1913] Each OverstayListID shall be unique.

NOTE 1 Overstay rules are active in parallel to PriceRules.

[V2G20-2159] Once the overstay is triggered (e.g. by low power levels or timer), then the overstay remains triggered until replaced by another overstay.