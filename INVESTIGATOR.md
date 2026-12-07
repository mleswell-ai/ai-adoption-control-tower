# The Investigator (T34)

Synthetic data only - Fictional Services is a fictional organisation.

Status on 4 December 2026: **built; tested against a scripted model; checked once with real models through Claude Code sub-agents (an agent-session check, not live runs on the runtime); five fixes made after that check and not yet re-run with a model.** The runtime's own live client has never been run, because no API key is held (key decision 35).

## What it is, in plain English

The Investigator is the one place in the Control Tower where a model plans its own work. It is given one question from a fixed menu (for example "What sits behind the adoption status of Finance?"), chooses which read-only tools to call, and returns ranked possibilities, each with the evidence for it, the evidence against it and what would settle it.

Three things keep it honest:

1. **It can only ask through fixed tools.** Ten read-only tools, with arguments from fixed lists. No tool takes a person, a staff ID or a free filter.
2. **It never types a number.** Every figure is a *fact* returned by a tool, with an ID such as F12. The model writes `{F12}`; code inserts the value. A checker blocks the whole report if it finds a number the tools did not return.
3. **Code decides whether the report stands.** Code checks the fixed factor list, the wording (a possibility, never a cause), the evidence IDs and late data, and sets the final status.

It replaces the Adoption Analyst and Value and Risk as separate agents. Their calculations (`core/adoption.py`, `core/value_risk.py`) are unchanged and their version 1 commands still work, because version 1 is the baseline for the T14 comparison.

## Files

| File | What it does |
|---|---|
| `agents/investigator/instructions.md` | The Investigator's instructions (299 words; changed twice after the agent-session check, which uses up the two changes allowed) |
| `tools/investigator.py` | The ten read-only tools, the fact ledger and the usage export adapter |
| `core/sdc.py` | Disclosure control rules S1 to S10 in one place |
| `core/investigation.py` | Menu questions, the report checker, the report template, the run and replay commands, the wording monitor |
| `core/labelling.py` | The text labelling step and the agreement statistics |
| `core/follow_up.py` | The four-week follow-up check |
| `data/investigation_menu.csv` | Menu M1 to M6 |
| `data/config_v2.json` (version 2.0-t34) | Investigator limits, the factor list, follow-up and labelling settings |
| `tests/test_investigator.py` | 37 tests |
| `tests/dev_session.py` | Harness that lets a Claude Code sub-agent play the Investigator through the same tools and checker |
| `tests/investigator_dev_check/` | Session files and results of the agent-session check |

## How to run it

```
python tower.py investigate M1 --function Finance            live run (needs a key; none is held)
python tower.py investigate M4 --use-case UC-004
python tower.py investigate M2 --function Finance --measure worry --data snapshots/week_31
python tower.py investigate --replay RUN-...                 re-run a saved run, no key, no network
python tower.py label --week 26 --from-planted               development stand-in for the labelling step
python tower.py label --week 26                              live labelling run (needs a key)
python tower.py follow-up --function Finance --approval-week 27 --data snapshots/week_32
```

Each run writes `runs/RUN-.../` with the trace, `investigation.json` (status, problems, every fact) and `report.md`.

## How to test it yourself

```
python -m unittest tests.test_investigator
```

Expected: `Ran 37 tests ... OK`. Then try `python tower.py investigate M1 --function S0001`: it must answer "Refused".

## The ten tools

| Tool | Returns | Arguments |
|---|---|---|
| `adoption_summary` | Status, weekly active rate, change, gap to the rest of the firm and champion coverage for every function; sentiment shifts of concern (version 1 figures, unchanged) | none |
| `usage_cut` | Weekly active rate for one function by one further dimension | function; by: role_level, location or champion_status; week_block |
| `pulse_cut` | Mean pulse scores for one function | function; by: none or role_level; month |
| `capability_cut` | Capability pass rate for one function | function; by: none or role_level; wave: Baseline or Month6 |
| `theme_counts` | Theme codes as a rank and a band, from the labelling step | source; function or Firm-wide; period |
| `structured_counts` | Tickets by category or champion log entries by pick-list theme | source; function or Firm-wide; week_block |
| `value_risk_summary` | Verified net hours, unverified claims, scenarios, overdue conditions, risks (version 1 figures, unchanged) | none |
| `item_list` | References of items linked to a function or use case | ref; kind |
| `item_lookup` | One item's row: statuses, dates, roles, numbers, never a person's name | item_ref |
| `compare` | Difference or ratio of two facts, calculated in Python | fact_a; fact_b; operation |

Week blocks are `latest`, `previous`, `two_back`, `three_back`, `four_back`, `five_back`, `six_back`: the same fixed 4-week blocks as the version 1 stall rule.

## Report statuses

`complete` and `insufficient_data` reach the steering pack. `blocked` (the report failed its check), `incomplete`, `timed_out`, `budget_stopped` and `failed` do not: the pack will show "Not available this week" (T37).

## Agent-session check through Claude Code (4 December 2026)

Full results: `tests/investigator_dev_check/T34-CLAUDE-CODE-RESULTS.md`. Sub-agents used the same tools and report checker as the runtime, but the runtime loop, the HTTP client, token counting and replay were not exercised, and the model IDs behind the `sonnet`, `haiku` and `opus` aliases were not recorded. These are not live runs on the runtime.

- Deterministic tests: 36 of 36 new tests, 279 earlier tests (1 skipped) and 38 Chief of Staff tests pass; `load_data.py` 28 of 28.
- Deliberate faults: 15 of 15 caught.
- Investigator sessions, round 2 (after instructions change 1), scored by the rules fixed in advance: Finance status 2 of 3, Tax lead 2 of 3, UC-004 claim 0 of 3, practice story UC-010 0 of 3, late-survey week 2 of 3. Total 6 of 15 (round 1: 2 of 15). Reports blocked by the checker: 3 of 15 (round 1: 8 of 15).
- The two zeros come from how the scoring rule read the report, and are left as scored. UC-004: all 6 sessions raised "benefit evidence" and flagged a baseline or A6, but marked the hypothesis `not_supported` (meaning the claim, not their statement). UC-010: all 6 sessions ranked "overdue condition or control" first and `supported`, but named the condition C-015, not the use case. The near-miss event was looked up in 3 of 3 sessions in round 1 and 2 of 3 in round 2.
- Late-survey week: the model wrote `complete` in every session; code set `insufficient_data` in the 2 of 3 that were not blocked.
- Labelling, 330-item sample, 3 runs: between-run kappa 0.996; every code at kappa 0.968 or above against the planted labels. Flagging of instruction-like text was not measured (none of the 3 planted items was in the sample).
- Three runs per question is too few to estimate a rate. Synthetic text is probably easier than real text. Theme results rested on the stand-in labels.

### Fixes made after the check (tested by unit tests; not re-run with a model)

| Found | Fix |
|---|---|
| `value_risk_summary` listed R-002 (score under the threshold, listed for its impact) with no reason | Each listed risk now carries `listed_for`; impact and the impact override are facts |
| The checker blocked "Month6", a value the capability tool itself takes | Tool argument words that contain a digit are allowed |
| A bare fact ID without braces blocked a report | A known fact ID is a reference and is allowed |
| One fact cited both for and against the same hypothesis passed | Now blocked; the instructions say a fact goes on one side only. Re-checking the stored round 2 reports, this blocks 2 of the 8 that could be re-checked (both Tax) |
| A report on a question with insufficient data still listed possibilities | The rendered report now opens with a warning that nothing below may be acted on |
| `support` was read two ways | Instructions change 2 says it describes how far the evidence backs the statement |
| The labelling sample missed the planted instruction-like items | The sample now always includes them and the score reports flags |

For T14: score a hypothesis about a condition, risk or event as being about its use case, or the practice-story pattern (C-015 for UC-010) will be marked wrong.

## What was measured before that check (4 December 2026, laptop, Python 3.10)

- `tests/test_investigator.py`: 36 of 36 pass, with a scripted model, no key and no network.
- Earlier test modules re-run after the change: runtime 56 (1 skipped), data v2 28, value and risk 50, data layer 23, intake and triage 32, adoption 51, change 36 and 3: all pass. `test_chief_of_staff` did not finish inside the remote session's time limit and must be confirmed on the laptop: `python -m unittest tests.test_chief_of_staff`.
- `load_data.py`: 28 of 28 files pass.
- Live runs on the runtime: **0**. The agent-session check above stands in for them; it is not the same thing.

What the scripted tests do show: the version 1 findings come back as facts (Finance Stalling at 34.0% since week 15, Tax Leading, UC-004 with 412 unverified hours, C-007 and C-015 overdue); the open practice story (UC-010) can be reached through the tools; the planted group of 9 (Legal Directors) never appears alone in any cut or block; a late survey week ends `insufficient_data` even when the model claims otherwise; a typed number, an unknown fact, a causal claim and ten other deliberate faults each block the report; the planted instruction in event EV-0028 is withheld before it reaches the model; a run replays offline to the same report.

What they do not show: whether a live model chooses sensible tools, finds the practice story unprompted, stays inside 10 steps, or writes reports that pass the checker first time.

The sealed T32 answer key was not opened or used.

## Design decisions and their evidence

No new source was read in T34. Each row rests on a row of the design spec's evidence table (design-spec.md v1.0, Section 17), whose sources were read at source in T31; the full title and link for each is there. Strength ratings are the spec's.

| Decision | Evidence | Strength |
|---|---|---|
| One Investigator with every read-only tool, not two agents | Kim et al. (2025, preprint, v3 2026); Hadfield et al., Anthropic (2025, vendor report). Spec row D18 | Weak to moderate, indirect. A judgement call |
| Every figure comes from a tool through a fact ledger and is checked by code | Cemri et al. (2025); Kamoi et al. (2024); DSIT (2025) AI Cyber Security Code of Practice 4.2. Row D27 | Moderate for central checking; the ledger mechanism is a judgement call |
| Threshold of 10, fixed cuts, secondary suppression, no exact 0% or 100%, rounding to 5 | Government Analysis Function (2026) disclosure control guidance; Hundepool et al. (2025); caveat Asghar and Kaafar (2019). Row D28 | Strong for the method; the value 10, the bands and merging the next smallest are judgement calls |
| Usage data is worker monitoring: individual-level and HR-purpose questions are refused | UK GDPR Article 35; ICO guidance on monitoring workers and on DPIAs. Row D29 | Strong |
| A model labels text against a fixed codebook; Python counts; agreement is measured | Wen et al. (2026); Ziems et al. (2024); caveats Pangakis et al. (2023), Reiss (2023); kappa bands from McHugh (2012, read through a summary). Row D23 | Moderate, conditional on validation; the 0.60 gate is a judgement call |
| No verbatim quotes; themes only for 10 or more authors | NHS Staff Survey (2026) confidentiality guidance; ICO. Row D36 | Moderate, by reasoning |
| Text in tool results is data; instruction-like text is flagged | NCSC (2025); Greshake et al. (2023). Rows D6 and D38 | Strong for the principle |
| Step, time and token limits in code | OWASP (2025) LLM10 and LLM06; Cemri et al. (2025). Row D24 | Moderate to strong for having limits; each number is a judgement call |
| The follow-up check says "moved" or "did not move", never "worked" | Barnett, van der Pols and Dobson (2005), regression to the mean. Row D35 | A judgement call resting on a well-established statistical effect |

### Judgement calls made in T34 (the spec left these open)

| Choice | Why |
|---|---|
| Rule S5 counts **people per week**, taking the smallest weekly count on each side, not person-weeks over the block | Person-weeks would let 3 people active for 4 weeks pass as 12. The stricter reading was chosen |
| Small groups merge into one "Other" group with the next smallest until it reaches 10; if that would merge more than 60% of the cut, or leave only the total, the cut is dropped | The spec gives the rule without an algorithm |
| `compare` refuses rounded counts, bands and mixed units | Differences of counts are how a hidden group is rebuilt |
| Flagged item text is withheld, not passed on with a warning; the wording list is wider than the version 1 guard | The version 1 guard did not catch the planted event summary. A false match only hides a short summary and flags it |
| Dates and numbers on an item row are facts, so the model cannot type them | Keeps one rule: no digits from the model |
| Agreement between labelling runs is mean pairwise Cohen's kappa | The spec names kappa, not the variant |
| The model may write `insufficient_data` only if a tool reported it; for a sentiment question (M2) code forces that status when the pulse survey is late | The spec requires the late week to report insufficient data |
| Possibility and causal wording are checked by short fixed word lists, and a causal word blocks a statement even after "may" | Simple and explainable; it will miss some phrasings and block some fair ones. In round 1 it blocked 5 of 15 reports; after the instructions named the words, none |
| A fact may be cited for or against a hypothesis, not both | Keeps "evidence for" and "evidence against" comparable between reports |

## Known limits

- No live run: tool choice, step use, token cost and report quality with a real model are unmeasured.
- `theme_counts` needs `derived/labels_<week>.csv`. Until a live labelling run exists, only the stand-in made from the open planted labels can be used, and it is marked as such in the file. Scored runs in T14 must use model labels.
- The number check catches digits and the words "per cent", not numbers written as words ("thirty-four").
- `value_risk_summary` uses the `as_of_date` in `config.json`, which every snapshot keeps at 2026-11-29, so "days overdue" does not advance in later weeks. Version 1 is left unchanged; T37 or T38 needs to decide how the weekly run sets the date.
- `follow-up` takes a function and an approval week. Looking these up from a plan reference (PLAN-...) waits for T37 and T38, where plans are approved.
- The wording monitor (`screen_question`) is not yet wired to a router row (R0b is T37). The control that exists now is structural: no slot or argument can name a person.
- The Investigator's own loop can still waste steps or miss evidence; read-only tools and the checker limit the damage, not the quality.
- Disclosure rules reduce risk; they do not prove nobody can be identified.

## Finding to carry forward (not tuned)

On snapshot week 32, the follow-up check for Finance with approval week 27 gives: Finance 34.0% then 33.8%, rest of the firm 51.3% then 50.0%, difference 1.1 points, **did not move**. T32 planted a rising lift in Finance in weeks 28 to 32. The spec's fixed windows (weeks 28 to 31) and 3-point threshold do not detect it against Finance's week-to-week swings (120 staff). The check was left as specified. T38 should expect this result, or the windows should be revisited through A8 before T14.
