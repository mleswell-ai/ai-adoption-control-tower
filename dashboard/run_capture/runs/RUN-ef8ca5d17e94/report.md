# Investigation report

Synthetic data - Fictional Services (a fictional organisation).
Question (M4): Is the benefit claim for UC-004 supported?
Status: complete  |  Run: RUN-ef8ca5d17e94

## 1. benefit evidence - UC-004 (supported)

The benefit claim for UC-004 may lack a baseline: the claimed hours of 412 hours [F4] are unverified and not counted in the verified total of 3903 hours [F1], and the one claim row examined (B-016, claimed hours 43 number [F16]) records no baseline method, a self-report diary as its claim method, and a validation status of awaiting baseline. The claim may therefore not be supported as it stands.

Evidence for: 412 hours [F4], 3903 hours [F1], 43 number [F16]
Evidence against: none
What would settle it: A verified baseline for the Legal function, agreed by the Legal lead, and a validation of the logged claims against it.

## 2. overdue condition or control - C-007 (mixed)

An overdue condition attached to UC-004 (C-007, owned by the Legal lead, overdue by 29 days [F5] days) may mean that a control the benefit depends on is not yet in place, which could weaken confidence in the claim. Its content was not examined, so the link to the benefit claim is unconfirmed.

Evidence for: 29 days [F5]
Evidence against: none
What would settle it: The condition row and its status, to see whether it relates to how the benefit is measured or to a separate control.

## Not checked

- Benefit claims B-017, B-018, B-019 and B-020 for UC-004 were not looked up
- Conditions C-006 and C-008 and the linked events were not looked up
- Risk R-001 row was not looked up

## For a named person to decide

- Legal lead to verify or set a baseline for UC-004 and confirm whether the logged claims can be validated
- Legal lead to review the overdue condition C-007
- Risk R-001 is listed for UC-004 at or above the threshold (15 score [F7] against 12 score [F13]) and may need owner review

## Facts cited

| Fact | Measure | Group | Period | Value | Source | Tool call |
|---|---|---|---|---|---|---|
| F1 | verified net hours (capacity, not cash) | Firm | as of 2026-11-29 | 3903 hours | data/benefits_log.csv | value_risk_summary#1 |
| F4 | unverified claimed hours (not counted) | UC-004 | as of 2026-11-29 | 412 hours | data/benefits_log.csv | value_risk_summary#1 |
| F5 | days overdue | C-007 | as of 2026-11-29 | 29 days | data/conditions.csv | value_risk_summary#1 |
| F16 | claimed_hours | B-016 | as recorded | 43 number | data_v2/benefit_claims.csv | item_lookup#3 |

These are possibilities to check, not causes. Figures are groups of 10 or more; nothing here is about an individual.
