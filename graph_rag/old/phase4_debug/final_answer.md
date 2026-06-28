# AC Message Timeouts

## Answer
AC message timeouts are defined in **Table 216** of the ISO 15118-20 standard. These timeouts are referenced by requirements **V2G20-1500** and **V2G20-1499** and are implemented by both the Supply Equipment Communication Controller (SECC) and Electric Vehicle Communication Controller (EVCC). However, the specific timeout values are not provided in the available evidence snippets, as Table 216 is not included.

These timeouts are part of the AC-specific message sequence and session timing, as indicated by the evidence.

## Supporting Details
The AC message timeouts are critical for ensuring proper communication and session management between the SECC and EVCC during AC charging. They define the time limits for message exchanges and expected responses, ensuring the charging process remains efficient and reliable.

## Evidence Summary
| Evidence ID                                  | Type          | Section                                      | Why Selected                                      |
|---------------------------------------------|---------------|---------------------------------------------|--------------------------------------------------|
| evidence:text:text-unit:002972              | text/text     | WPT specific message sequence and session timing | References AC message timeouts in Table 216      |
| evidence:text:text-unit:002967              | text/text     | DC specific message sequence and session timing | Mentions timeout requirements for AC messages   |
| evidence:text:text-unit:002971              | text/text     | WPT specific message sequence and session timing | Links timeouts to AC message sequence            |
| evidence:text:text-unit:002970              | text/text     | WPT specific message sequence and session timing | Provides context for AC timeout implementation   |
| evidence:text:text-unit:002969              | text/text     | DC specific message sequence and session timing | References Table 216 for AC timeouts            |
| evidence:text:text-unit:002966              | text/text     | AC specific message sequence and session timing | Directly related to AC message timeouts         |
| evidence:text:text-unit:002965              | text/text     | AC specific message sequence and session timing | Defines AC timeout requirements                 |

## Uncertainty/Notes
- The specific timeout values for AC messages are not provided in the evidence snippets, as they are contained in **Table 216**, which is referenced but not included. This limits the ability to provide exact numerical values for the timeouts.
- The evidence pool lacks the specific tables (e.g., Table 216) that contain the AC message timeouts, which are crucial for a complete answer. While text snippets mention these tables, their absence means the exact details are missing.