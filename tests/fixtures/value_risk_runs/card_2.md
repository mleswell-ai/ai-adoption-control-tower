**Value and risk - as of 2026-11-29**
Synthetic data - Fictional Services (fictional organisation). Sources: data/benefits_log.csv, data/use_case_register.csv, data/conditions.csv, data/risks.csv, data/config.json. Config version 0.2.

**Headline:** Verified net hours are 3903; 1 unverified claim is not counted; 2 conditions are overdue.

**1. Verified value (2026-07 to 2026-11)**
Verified net hours: **3903** (claimed 5002 - checking 811 - rework 288).

| Use case | Function | Net hours | Months |
|---|---|---|---|
| UC-001 Audit working paper summariser | Audit | 515 | 5 |
| UC-002 Tax technical research assistant | Tax | 399 | 5 |
| UC-003 Proposal first-draft generator | Advisory | 488 | 5 |
| UC-005 Month-end commentary drafter | Finance | 203 | 5 |
| UC-006 Job advert drafter | People | 193 | 5 |
| UC-007 IT service desk knowledge search | Technology | 255 | 5 |
| UC-008 Thought leadership editor | Business Development and Marketing | 190 | 5 |
| UC-009 Sample selection explainer | Audit | 630 | 5 |
| UC-010 Client email first drafts | Tax | 318 | 5 |
| UC-011 Meeting notes and actions | Advisory | 496 | 5 |
| UC-012 Code review helper | Technology | 216 | 5 |

**2. Unverified claims - not counted**
| Use case | Owner | Hours claimed | Reason | What would make it count |
|---|---|---|---|---|
| UC-004 Contract summariser | Legal lead | 412 over 5 months | no baseline | Benefit owner measures a baseline, then a person raises A6 (owner and programme lead verify). Until then it is not counted. |

These 412 claimed hours are not counted in any total and are not a saving.

**3. Scenarios (verified hours only)**
Verified 3903 - cautious (x0.5) 1951 - downside (x0.25) 975.
These are capacity released, not cash saved.

**4. Overdue conditions (2)**
- **Legal lead**: C-007 (UC-004 Contract summariser) - Data protection impact assessment completed - due 2026-10-31, 29 days overdue.
- **Tax lead**: C-015 (UC-010 Client email first drafts) - Quarterly sample check of outputs by the owner - due 2026-11-14, 15 days overdue.

**5. Risks to watch (threshold 12; impact 5 always listed)**
| Risk | Use case | Score | Owner | Why listed |
|---|---|---|---|---|
| R-001 Summaries miss a non-standard clause and a lawyer relies on them | UC-004 | 15 (3x5) | Legal lead | score 15 >= 12 |
| R-003 Reviewers stop reading full working papers | UC-001 | 12 (3x4) | Audit lead | score 12 >= 12 |
| R-002 A client email draft includes another client's details | UC-010 | 10 (2x5) | Tax lead | impact 5 (always listed at impact 5 or more) |

No risks are past their review date.

**6. Watch**
- UC-004 Contract summariser: unverified claim (no baseline) AND overdue condition C-007.

**7. Questions for the programme lead**
- Has the Legal lead measured a baseline for UC-004, so that a person could raise A6 (owner and programme lead verify)?
- Should the Legal lead be chased on C-007 (the data protection impact assessment for UC-004), given UC-004 also carries the highest-scoring risk, R-001?
- Should the Tax lead be chased on C-015, and is the overdue sample check relevant to R-002 on the same use case? Once the work is done, the Tax lead could raise A7 to close it.
