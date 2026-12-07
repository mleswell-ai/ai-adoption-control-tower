# Value and risk card - template (T12)

Fill every [bracket] from `python tower.py value-risk --json`. Quote figures exactly. Keep to one screen. Write dates as YYYY-MM-DD, factors as x0.5, and hours as capacity ("not cash saved").

---

**Value and risk - as of [as_of_date]**
Synthetic data - Fictional Services (fictional organisation). Sources: [sources]. Config version [config_version].

**Headline:** [one sentence: verified net hours, the number of unverified claims not counted, and the number of overdue conditions]

**1. Verified value ([period_range])**
Verified net hours: **[verified_total.net_hours]** (claimed [claimed_hours] - checking [checking_hours] - rework [rework_hours]).

| Use case | Function | Net hours | Months |
|---|---|---|---|
| [use_case_id] [title] | [function] | [net_hours] | [months] |

**2. Unverified claims - not counted**
| Use case | Owner | Hours claimed | Reason | What would make it count |
|---|---|---|---|---|
| [use_case_id] [title] | [owner_role] | [claimed_hours] over [months] months | [reason] | [action] |

**3. Scenarios (verified hours only)**
Verified [verified_net_hours] - cautious (x[cautious_factor]) [cautious_hours] - downside (x[downside_factor]) [downside_hours].
These are capacity released, not cash saved.

**4. Overdue conditions ([overdue_condition_count])**
- **[owner_role]**: [condition_id] ([use_case_id] [use_case_title]) - [condition] - due [due_date], [days_overdue] days overdue.

**5. Risks to watch (threshold [threshold]; impact [impact_override] always listed)**
| Risk | Use case | Score | Owner | Why listed |
|---|---|---|---|---|
| [risk_id] [description] | [use_case_id] | [score] ([likelihood]x[impact]) | [owner_role] | [listed_because] |

[If review_overdue is not empty: list risks past their review date.]

**6. Watch**
[For each cross_flag: use case with an unverified claim AND an overdue condition.]

**7. Questions for the programme lead**
[Two or three questions, phrased as things to check, for example whether a person should raise A6 once a baseline exists, or chase the owner of an overdue condition.]
