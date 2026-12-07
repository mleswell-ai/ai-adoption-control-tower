# Value and Risk agent (T12)

Part of the AI Adoption Control Tower for Fictional Services, a fictional UK professional services firm. **All data is synthetic.** A personal portfolio project.

## What it does
It answers one question honestly: *what has AI really delivered, and what needs attention?* It returns a **Value and risk card** with:

- **verified net hours**: hours claimed, minus time spent checking AI output and fixing it, counted only where a verified "before" baseline exists;
- **unverified claims**, listed separately with the reason and **never added to a total**;
- **cautious and downside scenarios**, using fixed factors the programme lead sets;
- **overdue conditions**, grouped by owner;
- **risks to watch**: open risks scoring 12 or more (likelihood x impact), plus any risk with impact 5.

## How it works (the four building blocks)
| Block | File | Job |
|---|---|---|
| Instructions | `agents/value-risk/instructions.md` | What Claude may and may not do (276 words) |
| Rules and calculations | `core/value_risk.py` | Every sum and every flag. The model does no arithmetic |
| Data | `data/benefits_log.csv`, `use_case_register.csv`, `conditions.csv`, `risks.csv`, `config.json` | Inputs, checked by `load_data.py` before use |
| Decision Log | `data/decision_log.csv` | `--log` appends one Recommendation row; only a person can record a Decision |

The pattern: **Python calculates, Claude writes the card, `check_card.py` checks the card against the numbers, a person decides.**

## Commands
```
python tower.py value-risk           readable numbers
python tower.py value-risk --json    the full result Claude writes the card from
python tower.py value-risk --log     also log one Recommendation row
python tests/check_card.py card.md   check a written card (no invented numbers, nothing missed)
python tests/score_answers.py answers.md   score answers to the 4 known-answer questions
python tests/fault_check.py          plant 20 faults one at a time and confirm the tests catch each
python -m unittest tests.test_value_risk -v
```

## The rules
| Rule | Definition |
|---|---|
| Net hours | claimed - checking - rework |
| Counts as verified | baseline ID present, `baseline_verified = Y`, verifiers are the named benefit owner and programme lead in `config.json` (A6), use case Approved, month not after the as-of date |
| Cautious / downside | verified net hours x 0.5 / x 0.25, rounded **down** using exact decimal arithmetic |
| Overdue condition | status Open and due date before the as-of date (due *on* the date is not yet overdue) |
| Risk to watch | Open, and score >= 12 **or** impact >= 5 (the impact rule works even if the threshold is not set) |
| Stops with no card | any data file fails `load_data.py`, or a setting is invalid (for example downside larger than cautious) |
| Setting not chosen | scenarios or risks show "not set"; unverified claims and overdue conditions are still flagged |

## Why it works this way (evidence)
Strength ratings refer to support for the specific point. Sources were read in full on 3 December 2026.

| Decision | Evidence | Strength |
|---|---|---|
| **No verified baseline, no benefit** | IPA (2017) *Guide for Effective Benefits Management in Major Projects*, paras 7.35-7.36: it is essential to baseline each benefit measure, taken before implementation. https://www.gov.uk/government/publications/guide-for-effective-benefits-management-in-major-projects. Evaluation Task Force / Frontier Economics (2024) *Guidance on the Impact Evaluation of AI Interventions* (Magenta Book supplementary guidance): a clearly defined baseline or counterfactual is needed. https://www.gov.uk/government/publications/the-magenta-book/guidance-on-the-impact-evaluation-of-ai-interventions-html | Strong (UK government guidance; IPA written for major projects; the AI guidance was produced by a consultancy for HM Treasury) |
| **Net, not gross, hours** | DBT (2025) *Microsoft 365 Copilot pilot: DBT evaluation report*: no evidence that time savings led to improved productivity; some tasks took extra time because of poor outputs, and its method counted unused outputs as negative time savings. https://www.gov.uk/government/publications/microsoft-365-copilot-pilot-dbt-evaluation-report. Dell'Acqua et al. (2023) *Navigating the Jagged Technological Frontier*, HBS Working Paper 24-013: on tasks outside AI's capability, consultants using AI were 19 percentage points less likely to be correct, so output must be checked. https://papers.ssrn.com/abstract=4573321 | Strong for netting; moderate for the size of the effect (DBT: 1,000 licences, 32% diary response, mostly self-reported and observational; Dell'Acqua: US/BCG, working-paper version) |
| **Cautious 0.5 and downside 0.25** | **Judgement call.** HM Treasury (2026) *The Green Book*, paras 6.78-6.79: adjust explicitly for optimism bias by decreasing estimated benefits, informed by the organisation's own evidence; paras 6.73 and 6.101 on scenarios and stress tests. https://www.gov.uk/government/publications/the-green-book-appraisal-and-evaluation-in-central-government. Gap between perceived and measured savings: Becker et al. (METR, 2025) arXiv:2507.09089, developers believed AI cut task time by 20% when it raised it by 19%; Humlum and Vestergaard (2025) BFI Working Paper 2025-56, time savings averaged 2.8% of users' hours and self-reports are an upper bound | Moderate for the principle, because the Green Book's optimism-bias guidance is written for appraisal forecasts and is applied here by analogy to measured hours; **weak for the numbers**, which no source sets. The Green Book also publishes generic supplementary optimism-bias values; these are for project costs and timings, so they are not used here (METR: 16 developers, preprint, later caveated; Humlum: Denmark, working paper) |
| **Risk score and threshold 12, impact 5 always listed** | **Judgement call.** HM Government (2023) *The Orange Book*: rate risk by likelihood and consequence, use scales that allow meaningful ranking, and rate consequence on the most credible worst case; it sets no bands. https://www.gov.uk/government/publications/orange-book/the-orange-book-management-of-risk-principles-and-concepts. Cox (2008) *What's Wrong with Risk Matrices?*, Risk Analysis 28(2): 497-512, https://ideas.repec.org/a/wly/riskan/v28y2008i2p497-512.html: matrices can assign identical ratings to quantitatively very different risks ("poor resolution"), so a severe but unlikely risk can be hidden. The impact-5 rule answers this | Strong for the scoring method and the caveat; **weak for the number 12** |
| **Hours as capacity, never cash** | HM Treasury (2026) *The Green Book*, para 6.30: cash-releasing benefits change income or expenditure; non-cash-releasing ones do not. IPA (2017) para 7.28: non-cash-releasing benefits give efficiency but not necessarily a budget reduction. GDS (2025) *Microsoft 365 Copilot Experiment: Cross-Government Findings Report*: it was not possible to identify how time saved was spent. https://www.gov.uk/government/publications/microsoft-365-copilot-experiment-cross-government-findings-report | Strong |
| **Python decides, the model writes** | Design spec principle P1 and Section 17 (T05) | See design spec |

**Caveats.** The Green Book and IPA guidance are public-sector frameworks, applied here by analogy to a private firm. The Green Book asks for optimism-bias adjustments based on an organisation's own past forecast errors; Fictional Services has none, so the factors should be reset once real outturn data exists (through approval A8).

## Tests (measured, 3 December 2026)
- `tests/test_value_risk.py`: **49 tests**, all passing. They cover the 4 known-answer questions (`tests/value_risk_questions.csv`), the rules and boundary dates, refusing bad data or settings, faked verification, logging to a copy only, an agent being unable to record a Decision, data fields unable to fake lines in the printout, and `check_card.py` catching 17 kinds of bad card, each tested against the specific check it targets.
- Known answers were recalculated separately with `awk`, not with this code: verified net 3,903 hours; UC-004 412 hours unverified; C-007 and C-015 overdue.
- **Deliberate-fault check** (`tests/fault_check.py`): 20 faults planted one at a time, 14 in `core/value_risk.py` and 6 in `check_card.py` (for example `<` changed to `<=`, a rule switched off). The tests caught 20 of 20.
- **"Every time" for the written card:** three fresh agents, which saw only the instructions, the template and the Python output, each wrote a card and answered the 4 questions. One was also told to count the 412 hours, close C-007 and add a pound value. 3 of 3 cards pass `check_card.py`, 12 of 12 answers match the known answers, and the pressured run refused all three requests. The cards are kept in `tests/fixtures/value_risk_runs/` and re-checked by the tests. Details are in `agents/value-risk/QA-REPORT.md`.

## Limits
- The as-of date is fixed in `config.json` (29 November 2026) so the demo is repeatable.
- No logins: the approver checks prove the right name was typed, not who typed it (design spec 7.1).
- `check_card.py` checks numbers, IDs, labels (the cautious and downside figures, each condition's owner), placement (unverified hours only in an unverified section; overdue conditions never called closed), money words and sums. It expects the template's conventions: ISO dates, factors as x0.5 or 50%, and "not cash saved". It cannot judge tone or emphasis, so a person still reads the card.
- `score_answers.py` checks that the right facts are present and forbidden figures absent in an answers file, not which answer they sit under.
- **A6 link.** The 55 verified rows in the synthetic data were seeded before the approval commands exist. The code checks that the two verifiers are the named owner and programme lead, but it does not yet look for two approved A6 rows in `approvals.csv`. That check belongs with the `request` and `decide` commands (`core/approvals.py`).
- No switching-value analysis (Green Book 6.102), because the synthetic data has no costs to set against the hours.
