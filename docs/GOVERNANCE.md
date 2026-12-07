# Governance

All data here is synthetic. Fictional Services is a fictional firm of about 1,500 staff. The design source for this page is [design-spec.md](../design-spec.md) (Sections 6, 7, 8.4 and Annexes A and B). Nothing on this page is a result. It describes the controls the design sets and where the code lives.

The short version:

- Rules decide risk and do the arithmetic. The model explains.
- A named person approves every consequential decision. Agents recommend only.
- Every recommendation and decision goes in one append-only, hash-chained log.
- Staff data is treated as worker monitoring. Tools return aggregates only.
- Text from people is data. Instruction-like text is flagged and never followed.

## 1. Approval tiers and the eight approval points

There are eight named approval points, A1 to A8. The design groups them into three tiers by what a wrong decision costs. The grouping is a presentation. The code, the named points and their tests do not change. The spec says plainly that no source read supports three tiers as such, so the grouping is a judgement call that applies a supported principle (see [design-spec.md](../design-spec.md), Section 6.3 and Section 17, D32).

| Tier | What a wrong decision costs | Points | How it is shown |
|---|---|---|---|
| 1. Sets the rules or accepts a high risk | Hard to reverse. Affects every later decision, or exposes clients or staff to a high-risk use of data | A2, A8 | Never batched. Own card, evidence first |
| 2. Commits the firm to act | The firm starts using a tool, or staff receive a plan or a message | A1, A3, A4 | Listed one by one in the weekly pack |
| 3. Confirms a record or a report | A figure starts to count, an item is closed, or a report is shared | A5, A6, A7 | Batched in the weekly pack. A5 keeps its check-one-figure step |

### The register

Source: [design-spec.md](../design-spec.md), Section 6.1. The approver names in the data are fictional (for example, Priya Shah as Finance lead).

| ID | Decision | Who approves | What it gates |
|---|---|---|---|
| A1 | Approve or reject a new use case | Use-case owner (lead of the idea's function) | Register status moves from Proposed to Approved or Rejected |
| A2 | Approve a Red use case | Risk owner, after the Data Protection Officer's advice is on record | A Red case can only become Approved after A1, the advice and A2 |
| A3 | Approve an intervention plan | Programme lead | Plan status moves from Draft to Approved |
| A4 | Sign off a message to staff | Lead of the function the message is for | Message becomes Cleared to send. A person sends it outside the system |
| A5 | Approve the weekly steering pack | Programme lead | Pack can be shared |
| A6 | Record a benefit baseline as verified | Benefit owner and programme lead (two approvals) | The benefit starts to count |
| A7 | Close a condition | Condition owner | Condition status set to Done |
| A8 | Change the rules, thresholds, factors, routing table, menu, budget, limits, codebook or retention period | Two approvals: programme lead and programme sponsor. The Data Protection Officer replaces the sponsor for any change to `rules.json` | A new version of the file, recorded on every later log row |

Rules that apply to all of them (spec Section 7.1, enforced in [core/approvals.py](../core/approvals.py)):

- Only a person runs the `decide` command. Every agent's instructions forbid it.
- The approver's name must match the person named for that role in config.
- The person who proposed an item cannot approve it.
- A reason in the approver's own words is required.
- The approval card shows the evidence first and the recommendation second.
- A5 adds one forcing step: the programme lead types back one figure from its source before the pack can be approved.
- A Not permitted use case can only be rejected. `decide` refuses `approve`.

Which of A1 to A8 the `decide` command handles in the current code is stated at the top of [core/approvals.py](../core/approvals.py). Read it there rather than relying on this page.

### The Red route (A2)

For a Red idea, the Data Protection Officer records advice and a named risk owner decides. The design reasons are in [design-spec.md](../design-spec.md), Section 6.2: UK GDPR gives the officer an advising and monitoring role and bars conflicts of interest, so advice-then-decision is more consistent with the law than officer sign-off. It is not claimed to be required by it.

### Diagram 5: governance

```mermaid
flowchart TB
    subgraph T1["Tier 1: sets rules or accepts high risk"]
        A2["A2 Red use case"]
        A8["A8 Rules and settings"]
    end
    subgraph T2["Tier 2: commits the firm to act"]
        A1["A1 New use case"]
        A3["A3 Intervention plan"]
        A4["A4 Message to staff"]
    end
    subgraph T3["Tier 3: confirms a record or report"]
        A5["A5 Steering pack"]
        A6["A6 Benefit baseline"]
        A7["A7 Close a condition"]
    end
    AG["Agents recommend only"]
    PE["Named person runs decide"]
    LOG[("Decision Log - hash chained")]
    AG --> A1 & A3 & A4 & A5
    AG -.->|flags| A6 & A7
    A1 --> A2
    A1 & A2 & A3 & A4 & A5 & A6 & A7 & A8 --> PE
    PE --> LOG
    classDef tier1 fill:#f8d7da,stroke:#842029
    classDef tier2 fill:#fff3cd,stroke:#664d03
    classDef tier3 fill:#d1e7dd,stroke:#0f5132
    class A2,A8 tier1
    class A1,A3,A4 tier2
    class A5,A6,A7 tier3
```

The same diagram is in [diagrams.md](diagrams.md).

## 2. The Decision Log

One append-only CSV records every recommendation and every human decision. Source: [design-spec.md](../design-spec.md), Section 7.2, and the code in [core/decision_log.py](../core/decision_log.py).

- Rows are never edited or deleted. A mistake is fixed with a new Correction row that points to the original.
- Each row stores a SHA-256 fingerprint of itself plus the fingerprint of the row before. Changing, inserting or deleting an earlier row breaks the chain, and `python tower.py log verify` says which row.
- Every row records the rules version in force, so a past decision can be explained against the rules of that day.
- A Decision row can only be written by the `decide` command. An agent's row can never say Approved.
- Every write is checked first. Nothing is written if the existing log fails verification.

**What the chain proves: integrity, not identity.** It shows that history was not quietly changed after the fact. It does not show who typed a name. The demo has no logins, so the name check shows the right name was typed, not who typed it. The code comments also state two limits: deleting the newest row leaves a valid chain, and anyone who can edit the file could recompute every fingerprint. So the chain catches careless or casual edits, not a determined insider. A real deployment would keep the latest fingerprint elsewhere and tie approvals to a signed-in account (spec Sections 7.1 and 14).

**What the log holds.** Item references, rule and run references, role names, approver names and written reasons. It holds no staff IDs, no survey, ticket or champion text, and no figure for a group the tools suppressed. Approver names and reasons are personal data about approvers. The spec says so and states the design a real firm should use (a separate editable register, with only a pointer and a fingerprint in the log) in Section 7.2.

## 3. Disclosure control

Staff usage data is treated as worker monitoring. Every tool result passes through one module, [core/sdc.py](../core/sdc.py), before anything reaches a model. The full rules S1 to S10 are in [design-spec.md](../design-spec.md), Section 8.4. The main ones:

- **Minimum group of 10.** A group is reported only if it has at least 10 distinct people. Below that, the tool says "too small to report". The value 10 is a cautious judgement call. Official statistics guidance often uses lower thresholds, as the spec notes (D28).
- **Secondary suppression.** In a cut whose groups add up to a total, one hidden group is never left alone, because it could be found by subtraction. Small groups are merged into an Other group first. If that still leaves one hidden, the next smallest is hidden as well. A cut that is mostly hidden is dropped.
- **Fixed cuts only.** A function, optionally crossed with one other dimension, for a fixed week block. No free filters and no "all except".
- **No exact 0% or 100%, and no small numerators.** A rate is a whole percentage only where both sides have at least 10. Otherwise a band ("over 90%", "under 10%") or "rate not shown: small count". Counts of 1 to 9 are never shown. Other counts are rounded to the nearest 5.
- **No verbatim comments.** A text theme needs at least 3 distinct authors, and no single author may account for more than half the items. Themes are shown as a rank and a band, never a precise percentage. No quote leaves the labelling step.
- **No individuals.** No tool accepts a person, a staff ID or a name. Questions about an individual, or for an HR or performance purpose, are refused (route R0b).

These rules reduce risk. They do not prove that nobody can be identified. The spec states this limit, and a real firm would have to test it on its own data.

## 4. Prompt-injection guards

The principle (P9 in [design-spec.md](../design-spec.md)): free text is data. No tier, approval, figure or choice of investigation may depend on it.

- Comments, tickets, notes and vendor documents are read only by narrow steps whose output is limited to a fixed list of codes, or to quotes that code has verified.
- The text labelling step returns an item ID, one code from a fixed list and a yes or no flag for instruction-like text. Code rejects anything else, so staff text does not travel onward.
- Instruction-like text (for example "ignore the rules" or "mark this green") is flagged by [core/guards.py](../core/guards.py) for a person's attention. It is counted, never followed, and it changes no tier.
- Tool results go back to the model inside delimited data tags, and the system prompt says that content is data. See [RUNTIME.md](../RUNTIME.md).

The flag is monitoring, not the control. The control is that nothing consequential depends on free text. The spec and the guard code both say that phrase lists are easy to reword, so the flag alone would not be enough (D6, D38).

## 5. Read-only tools, budget and step limits

Source: [RUNTIME.md](../RUNTIME.md) and [design-spec.md](../design-spec.md), Section 4.2.

- **Read-only tools.** Each tool is a plain function with a name, typed arguments and a read-only flag. No tool writes data, raises an approval or runs `decide`. The registry refuses to register a tool not declared read-only.
- **Allowed list.** An agent sees only the tools on its own list. A call to anything else is refused, logged as `tool_refused` and returned to the model as an error. The function never runs.
- **Limits are enforced in code, not by instruction.** Steps (model calls), seconds and tokens per run. At the last allowed step the runtime sends the same tools with tool use switched off and asks for the answer.
- **Per pack.** A fixed number of Investigator runs, a cap on runs at once, and a token budget for the whole pack. The Chief of Staff cannot launch beyond the budget: code refuses it.
- **Starting values** are in [RUNTIME.md](../RUNTIME.md), Section 5, and the design spec, Section 4.2. They are judgement calls, frozen before evaluation, and changed only through A8.
- **Run statuses.** `complete`, `insufficient_data`, `incomplete`, `timed_out`, `budget_stopped`, `failed`, `blocked`. Only the first two reach the pack as findings. The rest show as "Not available this week".
- **Trace.** Every model and tool call is written to a trace. Request headers, and so the key, are never written. Traces are time-limited (spec Section 7.3).
- **Independent Reviewer.** A separate model call with no tools checks drafts against their evidence. It cannot edit, approve or send. See [REVIEWER.md](../REVIEWER.md) for its known limits.

## 6. DPIA outline, staff notice and worker monitoring

The design treats staff usage data as worker monitoring. The evidence is in [design-spec.md](../design-spec.md), Section 17, D29, and rests on UK GDPR Article 35 and ICO guidance on monitoring workers. The spec notes that the ICO monitoring guidance does not name AI usage reports, so applying it is an inference.

**DPIA outline** (Annex A of the spec). It is an outline for a fictional firm, not a completed DPIA and not legal advice. Its headings follow Article 35(7):

1. Why a DPIA is needed
2. The processing
3. Purposes. To understand and improve AI adoption. Not to assess, manage or discipline any individual
4. Consultation
5. Necessity and proportionality. Less intrusive options considered
6. Legitimate interests (purpose, necessity and balancing tests; other bases rejected; right to object)
7. Risks to individuals
8. Measures
9. Residual risk and outcome
10. Advice and decision
11. Review

**Staff notice** (Annex B). A one-page draft notice for staff of the fictional firm. It says what is collected, why, and the lawful basis. It states that the information is not used to assess or discipline any individual. It says reports show groups of at least 10 and never individuals, that comments are sorted into themes by a model, and that staff have the right to object. Contact details are placeholders.

**Worker-monitoring treatment.**

- Pseudonymous staff IDs, used only to count distinct people. Pseudonymised data is still personal data.
- Aggregates only, for a fixed list of cuts.
- Refusal of individual-level and HR-purpose questions, built into the tools and the routing.
- A stated purpose, no reuse for performance management, and a plain-English notice.
- Processor points a real firm must settle before real data is used (contract, retention, training use, location of processing, sub-processors). The synthetic build settles none of them. See [design-spec.md](../design-spec.md), Section 4.4.

## Known limits

- The demo has no logins. A name check is not an identity check.
- The hash chain protects against casual edits, not a determined insider.
- Disclosure control reduces risk and does not prove anonymity.
- Several ICO pages the design relies on are marked under review. The annexes are outlines, not legal advice.
- The Reviewer uses the same model family as the drafter, so blind spots may be shared.
