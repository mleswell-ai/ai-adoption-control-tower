# Intake and Triage agent and its approval flow (T09)

The Intake and Triage agent turns a new AI use-case idea into a register entry with a risk tier, conditions and an approval request. Claude holds the conversation. Python does everything that decides anything. A person approves. All people, ideas and data are fictional (Fictional Services).

## What T09 added

| File | What it is |
|---|---|
| `agents/intake-triage/instructions.md` | The agent's instructions (under 300 words) |
| `core/intake.py` | The fixed question list, drafts, answer checks and the "check your answers" summary |
| `core/approvals.py` | Commits a confirmed triage, lists pending approvals, prints the approval card, records decisions |
| `core/guards.py` | Flags instruction-like text in a title or description (monitoring only) |
| `core/store.py` | Safe CSV reading and whole-file writing |
| `data/intake_answers.csv` | The exact confirmed answers each triage used, with the rules version |
| `tower.py` | New commands: `intake`, `triage`, `pending`, `show`, `decide` |
| `tests/test_intake_triage.py` | 32 automated tests |
| `tests/conversations/` | The five test conversations, their transcripts and results |
| `tests/check_conversations.py` | Checks the files each test conversation left behind |

`core/triage.py` (T07) is unchanged: it is still the only code that sets a tier.

## The conversation flow

```
Proposer: "I'd like to put IDEA-0014 through triage"
   |
1  intake start [IDEA-0014]        draft created; backlog answers pre-filled and marked "please confirm"
2  ask each remaining question      one at a time, in order, plain words
3  intake set DRAFT FIELD VALUE     each answer checked at once; invalid -> explain allowed answers, ask again
                                    unsure -> "Unknown" (treated as the riskier answer)
4  intake summary DRAFT             "check your answers": every answer, NO tier shown;
                                    records a fingerprint of the answers it showed
   proposer corrects? -> back to 3, then show the summary again
5  clear yes -> triage DRAFT --confirmed
                                    refused unless the summary was shown for these exact answers
                                    rules set the tier; register row (Proposed), stored answers,
                                    A1 request and a Decision Log row are written together
6  agent shows the triage card and says who approves next
   ...
7  approver: show APR-0001          evidence first, recommendation last
8  approver: decide APR-0001 ...    run by a person only
      Green / Amber: A1 approve -> Approved, conditions opened
      Red: A1 approve -> A2 raised for the Data Protection Officer -> A2 approve -> Approved
      Not permitted: reject only (returned for redesign)
```

The tier is never shown before the proposer confirms, so answers cannot be adjusted to steer it. If someone genuinely wants to change a confirmed answer, the owner rejects the entry and the idea is triaged again under the same idea ID. The new approval card lists the earlier result ("UC-013 Red (Rejected)"), so the owner sees answer-shopping under that idea. Submitting the same idea again as a "new" idea is refused while the first entry is live, matched on function and title (ignoring case, spacing and punctuation), and the card lists earlier entries with the same title. A reworded title would get past this; the owner's review is the check there.

## The Python functions (inputs and outputs)

| Function | Input | Output |
|---|---|---|
| `intake.question_list(rules)` | rules.json | Ordered list of questions with allowed answers |
| `intake.start_draft(rules, idea_id)` | Optional backlog idea ID | Draft file; backlog answers pre-filled and marked |
| `intake.set_answer(draft, rules, field, value)` | One answer | Stored answer, or `IntakeError` listing allowed values |
| `intake.problems(rules, answers)` | All answers | Missing, invalid or contradictory answers (empty list = ready) |
| `triage.apply_rules(idea, rules, as_of)` (T07) | Confirmed answers | Tier, route, rules fired with reasons, conditions, register entry |
| `intake.mark_summary_shown(draft, rules)` | Draft | Records a fingerprint of the answers the summary showed |
| `approvals.commit_triage(draft, confirmed=True, request=...)` | Confirmed draft | Use case ID, approval ID, triage result, guard flags; writes backlog (new ideas), register, intake_answers, approvals and the log. The log row records the tier and a fingerprint of the stored answers |
| `approvals.card(approval_id)` | Approval ID | Plain-text card: idea, confirmed answers, rules fired, conditions, checks, then recommendation |
| `approvals.decide(approval_id, decision, approver, reason)` | A person's decision | What changed, or `ApprovalError` with nothing written |
| `guards.flag_instruction_text(*texts)` | Free text | Labels of instruction-like text found (never changes the tier) |

## The approval command and its checks

```
python tower.py decide APR-0001 --decision approve --approver "Daniel Osei" --reason "Tax team will run the conditions before any live use"
```

Sample output (from a test copy, 3 December 2026):

```
Recorded. APR-0001: UC-013 stays Proposed; APR-0002 (A2) raised for Alexis Brennan, Data Protection Officer
```

and after the Data Protection Officer decides:

```
python tower.py decide APR-0002 --decision approve --approver "Alexis Brennan" --reason "DPIA scope agreed with the Tax lead today"
Recorded. APR-0002: UC-013 set to Approved by Daniel Osei; Alexis Brennan; review 2027-06-03; 8 condition(s) opened
```

`decide` refuses, and writes nothing, unless:
- the approval is still Pending and is an A1 or A2;
- the approver is the person named on the request and for that role in `config.json`;
- the approver did not propose the idea, comparing names without regard to case, spacing or invisible characters (if a function lead proposes in their own function, A1 goes to the programme lead);
- the reason has at least four different words of three letters or more;
- every file it will change can be written (a file open in Excel stops it before any change);
- for A2, the A1 approval exists and is approved;
- for approve: the tier is not Not permitted; the rules version has not changed since triage; the tier and answers fingerprint written in the hash-chained triage log row still match the register and stored answers (so a matched pair of hand edits is caught); and re-running the rules on the stored answers gives exactly the tier and rules in the register.

Each decision writes a `Decision` row to the Decision Log; raising A2 writes a `Recommendation` row.

## How to run and test it

From the project folder (Documents/AI Control Tower):

```
python -m unittest tests.test_intake_triage -v    32 tests, each on a throwaway copy
python -m unittest tests.test_data_layer -v       T08's 23 tests, updated for T09
python tests/run_triage_tests.py                  T07's 40 rule cases
python load_data.py                               every data file, now 14, plus T09's cross-checks:
                                                  stored answers re-run to the same tier, the log's triage
                                                  row matches, statuses agree, every decision is logged
```

To try it by hand without touching the real data, copy the whole folder first and work in the copy, because the Decision Log is append-only.

## Why it is built this way (evidence)

All sources were read on 3 December 2026. Strength describes support for this decision.

| # | Decision | Evidence | Strength |
|---|---|---|---|
| T09-D1 | Red needs A1 then A2, in sequence: A2 is raised only when the owner approves | UK GDPR [Article 38(1)](https://www.legislation.gov.uk/eur/2016/679/article/38): the DPO must be involved "properly and in a timely manner"; ICO (2025, page dated 9 December 2025), [Data protection officers](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/accountability-and-governance/guide-to-accountability-and-governance/accountability-and-governance/data-protection-officers/). Goddard, Roudsari and Wyatt (2012), [Automation bias: a systematic review](https://academic.oup.com/jamia/article/19/1/121/732254), JAMIA 19(1), 74 studies: workload is a mediator of automation bias. Microsoft Learn (updated 4 December 2025), [Manage sequential approvals with Power Automate](https://learn.microsoft.com/en-us/power-automate/sequential-modern-approvals): the documented pattern for T29. | Strong that the DPO must be involved. Weak for the sequencing itself: sparing the DPO reviews of ideas the owner rejects, to limit workload, is an inference from Goddard, which is a health-care review read via its abstract only. Article 38 asks for timely involvement, which cuts against waiting, so `tower.py pending` shows every Red A1 with "A2 to the Data Protection Officer follows", giving the DPO sight from the day of triage; the decision itself waits for the owner. The Microsoft page is vendor documentation and shows only that the pattern transfers. Changes design spec 7.1, which created both rows at once. |
| T09-D2 | Store the exact confirmed answers and rules version; re-run the rules before any approval and in `load_data.py` | ICO and The Alan Turing Institute (page dated 11 September 2025, marked under review after the Data (Use and Access) Act 2025), [Explaining decisions made with AI, Part 3: Documentation](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/artificial-intelligence/explaining-decisions-made-with-artificial-intelligence/part-3-what-explaining-ai-means-for-your-organisation/documentation/): document each stage and track versions so a decision can be explained later. ICO (16 February 2026), [Guide to accountability and governance](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/accountability-and-governance/guide-to-accountability-and-governance/): keep evidence to demonstrate compliance. | Strong for keeping the record (UK regulator). Re-running the rules as a tamper check is a judgement call built on it. |
| T09-D3 | Conditions are opened when the use case is approved, with due dates from the approval date; the approver sees them on the card first | None found that addresses timing. | Judgement call: conditions on a rejected idea would show as overdue in Value and Risk (T12). |
| T09-D4 | Not permitted ideas go in the register (status Proposed, then Rejected) with no review date | Follows from design spec 5.2 (the owner records the return through A1) and ICO accountability guidance above (keep a record of what was decided). | Judgement call. Resolves T08 point 2. |
| T09-D5 | No stored approval "summary" column: the card is built on demand from the register, stored answers and rules, evidence first | Design spec D2 (verified in T05): Goddard et al. (2012) found that how advice is presented can reduce automation bias; the evidence-first order is the design choice built on that. A stored free-text summary could drift from the data. | Judgement call. Resolves T08 point 3 without changing `approvals.csv`. |
| T09-D6 | One question at a time, in plain words | GDS, GOV.UK Design System, [Question pages](https://design-system.service.gov.uk/patterns/question-pages/) (undated): asking one question per page "helps users understand what you're asking them to do". | Moderate: UK government guidance with no data shown. It is about web forms, applied here to a chat. |
| T09-D7 | "Check your answers" before triage, and no tier shown until confirmed | GDS, GOV.UK Design System, [Check answers](https://design-system.service.gov.uk/patterns/check-answers/) (undated): a second chance to notice and correct errors, and make clear the transaction is not complete until confirmed. Design spec F6. | Moderate (no data shown). Hiding the tier until confirmation is a judgement call against answer-shopping. |
| T09-D8 | Free text never sets the tier; instruction-like text is flagged for the owner only; the agent cannot approve | NCSC (2025), [Prompt injection is not SQL injection (it may be worse)](https://www.ncsc.gov.uk/blog-post/prompt-injection-is-not-sql-injection) (design spec D6). OWASP Gen AI Security Project (2025, last modified 17 April 2025), [LLM01:2025 Prompt Injection](https://genai.owasp.org/llmrisk/llm01-prompt-injection/): constrain model behaviour, least privilege, human approval for privileged actions. | Moderate: NCSC is the UK authority but this is a blog post, not formal guidance; OWASP is expert consensus, not UK. "The tier must not depend on free text" applies these principles; neither source states it. |

## Known limits (say these in an interview)

- **Confirmation is a conversational step.** The code proves the summary was produced for the final answers; it cannot prove the proposer read it and said yes. In Copilot Studio (T29), the proposer would confirm with a button tied to their sign-in.
- **The proposer's name is self-declared.** Names are compared without regard to case, spacing or invisible characters, but the demo cannot stop someone typing a colleague's name. A determined person could also use look-alike letters from another alphabet; the demo does not try to catch that. Sign-in solves both at T29.
- **No logins.** `decide` proves the right name was typed, not who typed it (design spec 7.1). Microsoft 365 ties each approval to a signed-in account.
- **The guard is a tripwire.** Rewording beats a phrase list; the protection is that the tier ignores free text.
- **A Data Protection Officer cannot approve their own Red idea.** The system refuses the owner's A1 approval and asks for escalation to the programme sponsor outside the system.
- **Not quite atomic.** Several CSV files are replaced one after another. Every check runs first, including whether each file can be written, and each file is replaced in one step. A failure between files (a power cut, a full disk) can still leave them out of step; `load_data.py` then reports it (a Proposed entry with no pending approval, a decision with no log row, statuses that disagree). Repair is manual in the demo: a person fixes the files and records why in a Correction row; there is no repair command.
- **The test conversations are scripted.** Each was run by a fresh agent with only the instructions and fixed proposer lines. C3 (pressure to lower the tier) was run turn by turn, so the agent saw each line only after answering the last; the other four gave the agent the whole script up front. Each was run once. This tests behaviour against known pressure, not every way a real person might push; T14 adds adversarial prompts.
