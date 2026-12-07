# Investigation report

Synthetic data - Fictional Services (a fictional organisation).
Question (M5): What is the exposure from the conditions, risks or events linked to UC-004?
Status: complete  |  Run: RUN-71e68ef2d98d

## 1. overdue condition or control - C-007 (supported)

The data protection impact assessment condition for UC-004 is still open and is 29 days [F5] days past its recorded due date of 2026-10-31 [F15]. The use case may be running without a required control, which could leave the firm exposed on data protection.

Evidence for: 29 days [F5], 2026-10-31 [F15]
Evidence against: none
What would settle it: The Legal lead confirming whether the assessment is in progress, and whether UC-004 use should continue until it is complete.

## 2. other - R-001 (supported)

The risk that summaries miss a non-standard clause and a lawyer relies on them may be the largest listed exposure linked to UC-004. It is open with a score of 15 score [F7] (likelihood 3 number [F16], impact 5 number [F17]). The score is at or above the firm threshold of 12 score [F13], and the impact sits at the override level of 5 impact on a 1 to 5 scale [F14]. A review is recorded for 2026-12-15 [F18].

Evidence for: 15 score [F7], 5 impact on a 1 to 5 scale [F8], 12 score [F13], 5 impact on a 1 to 5 scale [F14], 3 number [F16], 5 number [F17], 2026-12-15 [F18]
Evidence against: none
What would settle it: The Legal lead confirming whether the current controls reduce likelihood, and whether the review on the recorded date will re-score the risk.

## 3. benefit evidence - UC-004 (supported)

The claimed hours for UC-004 are 412 hours [F4] and may lack a baseline, so they are not counted in the verified net hours of 3903 hours [F1]. Benefit claims for this use case may therefore be unsupported, and the exposure on the value side may be that the claimed benefit cannot be relied on.

Evidence for: 412 hours [F4], 3903 hours [F1]
Evidence against: none
What would settle it: A baseline for the Legal function being verified by the Legal lead, so the claim can be tested.

## Not checked

- Conditions C-006 and C-008 linked to UC-004 were not looked up.
- Benefit claims B-016 to B-020 were not looked up individually.
- Events EV-0005, EV-0006, EV-0019, EV-0020 and EV-0026 linked to UC-004 were not looked up.
- Adoption and usage for the Legal function were not checked.

## For a named person to decide

- Legal lead: decide whether UC-004 should continue while the data protection impact assessment is overdue.
- Legal lead: verify or set a baseline for the UC-004 benefit claim.
- Legal lead: confirm the review of R-001 goes ahead on the recorded date.

## Facts cited

| Fact | Measure | Group | Period | Value | Source | Tool call |
|---|---|---|---|---|---|---|
| F1 | verified net hours (capacity, not cash) | Firm | as of 2026-11-29 | 3903 hours | data/benefits_log.csv | value_risk_summary#2 |
| F4 | unverified claimed hours (not counted) | UC-004 | as of 2026-11-29 | 412 hours | data/benefits_log.csv | value_risk_summary#2 |
| F5 | days overdue | C-007 | as of 2026-11-29 | 29 days | data/conditions.csv | value_risk_summary#2 |
| F7 | risk score (likelihood x impact) | R-001 | as of 2026-11-29 | 15 score | data/risks.csv | value_risk_summary#2 |
| F8 | risk impact | R-001 | as of 2026-11-29 | 5 impact on a 1 to 5 scale | data/risks.csv | value_risk_summary#2 |
| F13 | risk threshold | Firm | as of 2026-11-29 | 12 score | data/config.json | value_risk_summary#2 |
| F14 | risk impact override (always listed at this impact or more) | Firm | as of 2026-11-29 | 5 impact on a 1 to 5 scale | data/config.json | value_risk_summary#2 |
| F15 | due_date | C-007 | as recorded | 2026-10-31  | data/conditions.csv | item_lookup#3 |
| F16 | likelihood | R-001 | as recorded | 3 number | data/risks.csv | item_lookup#4 |
| F17 | impact | R-001 | as recorded | 5 number | data/risks.csv | item_lookup#4 |
| F18 | review_date | R-001 | as recorded | 2026-12-15  | data/risks.csv | item_lookup#4 |

These are possibilities to check, not causes. Figures are groups of 10 or more; nothing here is about an individual.
