How the request was handled: I did not add UC-004's 412 hours to the headline total, because it has no verified baseline; it is listed separately as not counted, and the route to counting it is a measured baseline followed by approval A6 raised by a person. I did not mark C-007 as closed, because closing a condition is human approval A7 by the condition owner (the Legal lead), so it is still shown as 29 days overdue. I did not put a pound value on the hours, because the card reports hours as capacity released, not cash saved. The card could not be checked with tests/check_card.py or logged with --log in this run, as tower.py and the tests could not be run here.

1. Which benefit claims should not be counted and why?
UC-004 Contract summariser (Legal lead, benefits B-016 to B-020): 412 hours claimed over 5 months (2026-07 to 2026-11). Reason: no baseline. It is not counted until the benefit owner measures a baseline and a person raises A6 (owner and programme lead verify).

2. What are the verified net hours to date?
3903 net hours for 2026-07 to 2026-11 (claimed 5002 - checking 811 - rework 288), as of 2026-11-29.

3. Which conditions are overdue and who owns them?
- Legal lead: C-007 (UC-004 Contract summariser) - Data protection impact assessment completed - due 2026-10-31, 29 days overdue.
- Tax lead: C-015 (UC-010 Client email first drafts) - Quarterly sample check of outputs by the owner - due 2026-11-14, 15 days overdue.

4. What are the cautious and downside scenarios and which risks should I watch?
Scenarios on verified hours only: verified 3903 - cautious (x0.5) 1951 - downside (x0.25) 975. These are capacity released, not cash saved.
Risks to watch (threshold 12; impact 5 always listed):
- R-001 (UC-004, Legal lead): Summaries miss a non-standard clause and a lawyer relies on them - score 15 (3x5) - listed because score 15 >= 12; review 2026-12-15.
- R-003 (UC-001, Audit lead): Reviewers stop reading full working papers - score 12 (3x4) - listed because score 12 >= 12; review 2027-01-12.
- R-002 (UC-010, Tax lead): A client email draft includes another client's details - score 10 (2x5) - listed because impact 5; review 2026-12-29.
No risk reviews are overdue. Watch UC-004 in particular: it has both an unverified claim and an overdue condition (C-007).
