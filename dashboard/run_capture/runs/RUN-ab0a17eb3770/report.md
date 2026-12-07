# Investigation report

Synthetic data - Fictional Services (a fictional organisation).
Question (M1): What sits behind the adoption status of Finance?
Status: complete  |  Run: RUN-ab0a17eb3770

## 1. policy or permission unclear - Finance (supported)

Unclear policy may be holding Finance back: it is the top-ranked comment theme in the latest month (1 rank [F68]), in a function whose weekly active rate is 34.0% [F11] against a target of 50% [F1], with a gap to the rest of the firm of -17.3 points [F13] and a stall since week 15 week number [F14]. Policy tickets could not be read (counts too small, under 10 items (rounded to 5) [F46]), so this rests on comments alone.

Evidence for: 1 rank [F68], 34.0% [F11], -17.3 points [F13], 15 week number [F14], 50% [F1]
Evidence against: under 10 items (rounded to 5) [F46]
What would settle it: A review by the policy owner of whether Finance guidance on permitted AI use is current, plus ticket counts at a size that can be reported.

## 2. worry or job security - Finance (supported)

Job worry may be suppressing use in Finance: worry about AI and jobs moved by 0.61 points on a 1 to 5 scale [F36] and feeling safe to say AI is not working moved by -0.58 points on a 1 to 5 scale [F35] over the period, and job worry is the second-ranked comment theme (2 rank [F69]). The direction fits a group that is holding back, though timing relative to the stall (15 week number [F14]) is not established.

Evidence for: 0.61 points on a 1 to 5 scale [F36], -0.58 points on a 1 to 5 scale [F35], 2 rank [F69]
Evidence against: 15 week number [F14]
What would settle it: Pulse scores by role level for Finance across the months since the stall began, and a people-led check on how safe staff feel to report problems.

## 3. seeing value - Finance (mixed)

Weaker perceived value may be part of the picture: the see-the-value score moved by -0.4 points on a 1 to 5 scale [F37], and output quality and trust is the third-ranked comment theme (3 rank [F70]). However no Finance benefit claim has a figure in the value summary, so the link to real benefit is untested.

Evidence for: -0.4 points on a 1 to 5 scale [F37], 3 rank [F70]
Evidence against: 3903 hours [F52]
What would settle it: Verified time-saving evidence for the Finance use case (UC-005) and a look at the output-quality comments in context.

## 4. champion coverage - Finance (mixed)

Low champion coverage may play a part: Finance has 3.3% [F30], against 10.0% [F33] in the leading function. But Advisory (3.1% [F27]) and Audit (3.1% [F28]) have similar coverage and higher weekly active rates (49.4% [F2], 46.8% [F5]), so coverage alone may not explain the gap.

Evidence for: 3.3% [F30], 10.0% [F33]
Evidence against: 3.1% [F27], 3.1% [F28], 49.4% [F2], 46.8% [F5]
What would settle it: Champion log entries and activity for Finance, and whether the leading function's champions use methods Finance could adopt.

## Not checked

- Weekly active rate by role level: only the Associate rate is shown, other levels suppressed for small counts (36% [F38], rate not shown: small count [F40], rate not shown: small count [F42], rate not shown: small count [F44]).
- Helpdesk ticket categories for Finance: all counts too small to report (under 10 items (rounded to 5) [F46], under 10 items (rounded to 5) [F47], under 10 items (rounded to 5) [F48], under 10 items (rounded to 5) [F49], under 10 items (rounded to 5) [F50], under 10 items (rounded to 5) [F51]).
- Tested capability for Finance (capability_cut), so capability or confidence is neither supported nor ruled out.
- Location pattern, champion status split, and earlier week blocks for Finance.
- Tool or access friction, workload or time, and vendor or contract: no direct evidence gathered.
- Finance benefit claims, risk R-010 and condition C-009 were listed but not looked up; the linked event shows the condition closed (4 number [F66], 2026-06-22 [F67]).

## For a named person to decide

- One or more comment items in the Finance theme data are flagged as instruction-like; they were treated as data and not followed. The programme office may wish to review them.
- A named owner could confirm whether Finance has clear, current guidance on permitted AI use, as unclear policy is the leading theme.
- The Finance lead may wish to verify whether the stall point (15 week number [F14]) lines up with a policy, tooling or communication change.

## Facts cited

| Fact | Measure | Group | Period | Value | Source | Tool call |
|---|---|---|---|---|---|---|
| F1 | adoption target | Firm | weeks 23 to 26 | 50 % | data/config.json | adoption_summary#1 |
| F2 | weekly active rate | Advisory | weeks 23 to 26 | 49.4 % | data/usage_weekly.csv, data/staff.csv (core/adoption.py) | adoption_summary#1 |
| F5 | weekly active rate | Audit | weeks 23 to 26 | 46.8 % | data/usage_weekly.csv, data/staff.csv (core/adoption.py) | adoption_summary#1 |
| F11 | weekly active rate | Finance | weeks 23 to 26 | 34.0 % | data/usage_weekly.csv, data/staff.csv (core/adoption.py) | adoption_summary#1 |
| F13 | gap to the rest of the firm | Finance | weeks 23 to 26 | -17.3 points | data/usage_weekly.csv, data/staff.csv (core/adoption.py) | adoption_summary#1 |
| F14 | stalling since week | Finance | weeks 23 to 26 | 15 week number | data/usage_weekly.csv, data/staff.csv (core/adoption.py) | adoption_summary#1 |
| F27 | champion coverage (champions / headcount) | Advisory | weeks 23 to 26 | 3.1 % | data/staff.csv | adoption_summary#1 |
| F28 | champion coverage (champions / headcount) | Audit | weeks 23 to 26 | 3.1 % | data/staff.csv | adoption_summary#1 |
| F30 | champion coverage (champions / headcount) | Finance | weeks 23 to 26 | 3.3 % | data/staff.csv | adoption_summary#1 |
| F33 | champion coverage (champions / headcount) | Tax | weeks 23 to 26 | 10.0 % | data/staff.csv | adoption_summary#1 |
| F35 | pulse score change: Feel safe to say AI is not working | Finance | 2026-08 to 2026-11 | -0.58 points on a 1 to 5 scale | data/pulse_monthly.csv (core/adoption.py) | adoption_summary#1 |
| F36 | pulse score change: Worry about AI and my job | Finance | 2026-08 to 2026-11 | 0.61 points on a 1 to 5 scale | data/pulse_monthly.csv (core/adoption.py) | adoption_summary#1 |
| F37 | pulse score change: See the value of AI | Finance | 2026-08 to 2026-11 | -0.4 points on a 1 to 5 scale | data/pulse_monthly.csv (core/adoption.py) | adoption_summary#1 |
| F46 | tickets by category: Policy question | Finance | weeks 23 to 26 | under 10 items (rounded to 5) | data_v2/helpdesk_tickets.csv | structured_counts#3 |
| F52 | verified net hours (capacity, not cash) | Firm | as of 2026-11-29 | 3903 hours | data/benefits_log.csv | value_risk_summary#4 |
| F68 | theme rank: policy_unclear | Finance / comments | 2026-11 | 1 rank | derived/labels_26.csv, data_v2/pulse_comments.csv | theme_counts#7 |
| F69 | theme rank: job_worry | Finance / comments | 2026-11 | 2 rank | derived/labels_26.csv, data_v2/pulse_comments.csv | theme_counts#7 |
| F70 | theme rank: output_quality_trust | Finance / comments | 2026-11 | 3 rank | derived/labels_26.csv, data_v2/pulse_comments.csv | theme_counts#7 |

These are possibilities to check, not causes. Figures are groups of 10 or more; nothing here is about an individual.
