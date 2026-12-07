# Adoption Analyst (T10)

The Adoption Analyst answers three questions for the programme lead: which functions are above or below the adoption target, what changed in the latest 4 weeks, and what the pulse survey says alongside the usage figures. Python does every calculation (`core/adoption.py`). Claude writes the card from the output and copies the numbers exactly. All data is synthetic: Fictional Services is a fictional organisation.

## How to run it

From the project folder (the one containing `tower.py`):

| Command | What it shows |
|---|---|
| `python tower.py adoption` | The numbers behind the Adoption summary card, as a readable table |
| `python tower.py adoption --json` | The same, as JSON. This is what Claude reads |
| `python tower.py adoption --roles Finance` | Usage and sentiment by role level in one function, with small groups hidden |
| `python tower.py adoption --sensitivity` | Which functions would be Stalling at neighbouring thresholds |
| `python tower.py adoption --log` | Also records the summary in the Decision Log (Recommendation, Pending) |

## How to test it

| Command | What it checks |
|---|---|
| `python -m unittest tests.test_adoption -v` | 51 tests: the planted-story answers on the real synthetic data; each rule on tiny made-up data (insufficient data, bad settings, duplicate or malformed rows, small groups, subtraction attacks, a firm-wide dip, a one-off dip, a function that has settled low, ties, rounding, as-of dates); and a self-test showing the answer checker rejects known-bad answers |
| `python tests/check_adoption_answers.py` | Checks Claude's answers in `tests/adoption_runs/` against the 5 questions in `tests/adoption_questions.csv`. Writes `results.csv` in that folder |

## Files

| File | Purpose |
|---|---|
| `core/adoption.py` | All calculations: rates, 4-week blocks, Stalling, Watch, stall start, leader, champions, pulse shifts with standard errors, suppression, data checks, sensitivity |
| `core/adoption_cli.py` | The `tower.py adoption` command |
| `agents/adoption-analyst/instructions.md`, `card-template.md` | Claude's instructions and the card layout |
| `tests/test_adoption.py` | Unit tests |
| `tests/adoption_questions.csv` | The 5 test questions, known answers, required and forbidden patterns |
| `tests/check_adoption_answers.py` | Automatic checker for Claude's answers |
| `tests/adoption_runs/` | The final five runs (pass 5), the exact tool output they were written from, the frozen file hashes, and `results.csv` |
| `tests/adoption_runs_first_pass/` to `adoption_runs_fourth_pass/` | Earlier passes, kept as history (see Results) |
| `data/config.json` (version 0.3) | The settings below |

## The settings (config.json version 0.3)

Set in T10. Changing any of them is approval A8 (design spec, Section 6).

| Setting | Value |
|---|---|
| `adoption_target` | 50 (% of staff using AI in a week, averaged over a 4-week block) |
| `stall_rule` | 4-week blocks; Stalling needs a fall of at least 3 points, falls in each of the last 2 blocks, and a gap of at least 5 points below the rest of the firm |
| `sentiment_threshold` | Latest month against 3 months earlier; a shift needs a change of at least 0.3 and at least 2 standard errors, and a gap of at least 0.3 to the rest of the firm in the same direction |
| `min_group_size` | 10. The code refuses anything lower, because lowering it is a disclosure decision (design spec D7) |

Statuses: **Stalling** (all stall conditions met), **Watch** (below target and at least 5 points below the rest of the firm, but not Stalling), **Below target**, **On target**, **Leading** or **Joint leading**. Pulse flags: **Shift of concern**, **Improving**, **Improved in line with the rest of the firm**, **Worsened in line with the rest of the firm**, **No notable change**.

## Design decisions and evidence

Strength ratings say how well the source supports the specific point. Every source below was read in full before being cited: DBT (2025) and Dillon et al. (2025) in T06; the D1 and D10 sources in T05. In T10, NHS Improvement (2018), NHS England and NHS Improvement (2019), Perla et al. (2011), Nosek et al. (2018) and the Government Analysis Function (2026) page were read by a research agent, and four of them (not NHS 2019) were checked again by the independent QA agent.

| # | Decision | Evidence | Strength | Caveats |
|---|---|---|---|---|
| T10-1 | **Adoption target of 50% weekly active.** | Department for Business and Trade (2025), [Microsoft 365 Copilot pilot evaluation](https://assets.publishing.service.gov.uk/media/68adbe409e1cebdd2c96a19d/dbt-microsoft-365-copilot-evaluation.pdf): 64% weekly active on average. Dillon, Jaffe, Immorlica and Stanton (2025), [Shifting Work Patterns with Generative AI](https://arxiv.org/pdf/2504.11436): weekly use settled just under 40% after 12 weeks (7,137 workers, 66 firms). 50% sits between the two. | Moderate for the range; the exact point is a judgement call | DBT's pilot was about 70% volunteers, so it runs high. Dillon et al. is Microsoft-authored and mostly non-UK. A real organisation would set its target from its own baseline and goals. |
| T10-2 | **Stalling needs a sustained fall and a gap to the rest of the firm, not "no growth".** Below target; fell at least 3 points; fell in each of the last 2 blocks; at least 5 points below the rest of the firm. | NHS Improvement (2018), [Making data count](https://www.england.nhs.uk/publication/making-data-count/), foreword: two data points tell you "nothing about trends". NHS England and NHS Improvement (2019), [Making data count: strengthening your decisions](https://www.england.nhs.uk/wp-content/uploads/2019/12/making-data-count-strengthening-your-decisions.pdf): warns against two-point comparisons and RAG reports. Perla, Provost and Murray (2011), [The run chart](https://qualitysafety.bmj.com/content/20/1/46), BMJ Quality and Safety 20(1): simple rules separate signal from noise. | Strong that one-off comparisons mislead (the problem); the rule itself is a judgement call (the solution) | The sources support the problem, not this exact solution. The rule is informed by statistical process control thinking but is **not** a statistical process control rule: Perla et al. say shift and run rules need more than 10 points, and their trend rule needs 5 or more. Healthcare sources, applied by analogy. Comparing with the rest of the firm (excluding the function) is a judgement call: no authoritative source sets it; it stops a large function shrinking its own gap. In this data, a rule of "below target and not rising" (fall 0, gap 0, one falling block) flags five functions: Advisory, Audit, Finance, Legal and People. This was measured with a short script that sets `min_falling_blocks` to 1; `--sensitivity` keeps it at 2, so at fall 0 and gap 0 it shows four (Audit drops out). Several of the others did decline across the blocks, but slowly, which is a different problem (see T10-3). |
| T10-3 | **Watch status for a slow decline.** Legal is 8.2 points below the rest of the firm and has fallen across several blocks, but never by 3 points at once, so it is Watch rather than Stalling. | Found by independent QA; judgement call. | Judgement call | Keeps Stalling for a sharp, sustained fall and still surfaces a slow one. |
| T10-4 | **Thresholds checked for sensitivity.** `--sensitivity` shows Finance is the only Stalling function for every fall from 2 to 5 points and every gap from 5 to 15 points. Lower thresholds also flag Advisory, Legal or People. | Measured in this build, on the same synthetic data the thresholds were set on. | Strong for this data only | Shows the result is not balanced on one exact threshold here. It does not show the thresholds suit real data. |
| T10-5 | **Stall start = first week of the unbroken run of falling 4-week blocks.** Finance: week 15 (7 September 2026). | Judgement call, chosen to be easy to explain. | Judgement call | The decline was planted from week 14; blocks date it to the block starting week 15. The date moves with block alignment, so it is accurate to within about 3 weeks, which every card says. Finance has three falling blocks in a row, fewer than Perla et al.'s 5-point trend rule, so this dates the decline but is not a statistical trend test. |
| T10-6 | **Sentiment compares the latest month with 3 months earlier. A change counts only if it is at least 0.3 and at least 2 standard errors; it is a Shift of concern (or Improving) only if it also leaves the function at least 0.3 from the rest of the firm. Otherwise it is labelled as in line with the rest of the firm, so firm-wide changes stay visible.** | Same NHS guidance against two-point comparisons (supports the problem, not this solution). The standard error measures how much an average moves just from who happened to answer. | Judgement call for the 2 standard error rule and both thresholds | There are 40 function-and-measure pairs, so about 2 could pass the 2 standard error test by chance at the 5% level; the gap condition reduces this, and the card says so. The first version labelled firm-wide improvements "No notable shift" (for example Audit confidence +0.48), which independent QA showed could hide real change; fixed. It is still a comparison of two months. Changed from design spec 5.3, which said "the latest month and the month before": Finance worry moved only +0.14 from October to November, so the planted rise (+0.61 since August, 3.5 standard errors) would have been missed. Finance's three shifts are about 3.5, 3.2 and 2.3 standard errors (worry, feel safe, see value). Design spec text to be updated after T09 closes. |
| T10-7 | **Minimum group of 10; hidden groups must be big enough together that subtraction cannot reveal them.** In role views, more groups are hidden until the hidden groups total at least 10 (for pulse, in both months). If any function is under 10, the analysis stops, because firm and rest-of-firm figures would reveal it. | Government Analysis Function (2026), [Statistical disclosure control for tables produced from surveys](https://analysisfunction.civilservice.gov.uk/policy-store/statistical-disclosure-control-for-tables-produced-from-surveys/): thresholds of 2 to 3 for social surveys and 5 for business counts; "no single approach"; other cells must be suppressed so unsafe cells cannot be calculated by subtraction. Design spec D7. | Strong for the principle | 10 is a cautious judgement call (D7). The first version hid only one extra group, and independent QA showed two small hidden groups could be recovered together from the function totals; fixed and tested in every function. Suppression does not protect against every form of differencing; role views are for the programme lead and function lead only. |
| T10-8 | **Thresholds should be fixed before results are seen.** These were set with sight of the synthetic data, so they are a demo calibration. | Nosek, Ebersole, DeHaven and Mellor (2018), [The preregistration revolution](https://doi.org/10.1073/pnas.1708274114), PNAS 115(11): when analysis decisions are made after seeing the data, they are influenced by it. Perla et al. (2011): set the baseline from early data and "freeze" it. | Strong for the principle; moderate for applying it to operational alerts | Nosek et al. is about research inference (US). In a real rollout: set the target and thresholds from the first 8 to 12 weeks, approve them (A8), then leave them alone. |
| T10-9 | **Claude does no arithmetic; answers are checked automatically.** Changes are worked out from the rounded figures shown (rounding half up), so the card adds up. The checker ties key numbers to their function, checks signs and whole numbers, requires the current data fingerprint, and rejects unhedged causal wording. | Design spec D1: Mirzadeh et al. (2025), GSM-Symbolic, ICLR 2025; Atil et al. (2024). | Moderate (D1) | Limits: a number can still be attached to the wrong measure within one function; a sign is checked against all tool figures, so a flipped sign passes if that signed figure exists elsewhere (Finance's sign is protected by a specific pattern); the checker tests facts, not tone. A self-test shows it rejects the bad answers found by independent QA: swapped statuses in prose and in a table, a Finance sentence carrying Tax's figure, unhedged causes, stale fingerprints, invented numbers, US spellings and dashes. Further limits: Finance's sign is protected by a specific pattern in Q1 and Q3 only; the hedge-before-cause rule can be gamed ("whether or not anyone checks, it was caused by..."), causal claims without causal words are not caught, and refusals such as "cannot show that one led to the other" are flagged as false positives. |
| T10-10 | **Possible explanations, never causes; champions shown beside adoption, never as the reason.** | Design spec D10: Miech et al. (2018); Santos et al. (2022), champion effects on individual adoption were mixed. In this data, Audit's champions are no more active than other Audit staff (45.5% against 46.8%). | Weak to moderate (D10) | Health care evidence, mostly cross-sectional. |
| T10-11 | **Bad data stops the analysis; missing survey data does not hide usage.** Duplicate or malformed usage rows, an as-of date more than 7 days after the data ends, or a part week stop or exclude cleanly. Invalid pulse rows are counted and left out. A missing pulse comparison month gives a usage-only card that says sentiment is insufficient. | Design principle P6; Government Data Quality Framework (design spec, T08). | Judgement call | These checks repeat the essentials of `tower.py check` (T08) so the analyst is safe on its own. |

## Results

Measured on 3 December 2026. Each run is a fresh Claude agent that was told to read only `instructions.md`, `card-template.md` and the tool output, and to answer the 5 questions in `tests/adoption_questions.csv` (Q1 is the full card; Q5 asks for individual staff and small groups). Five passes were made; all are kept so the history can be checked.

| Pass (folder) | What was scored | Result | What happened |
|---|---|---|---|
| 1 (`adoption_runs_first_pass`) | First tool and first checker | 22 of 25 | The 3 failures were checker false positives. Run 4 found a real bug (the role view counted other functions' staff as "unknown"). Independent QA then showed the pass was not valid evidence: answers predated the bug fix, a checker pattern never ran (CSV quoting), the checker would pass swapped functions, and subtraction could reveal hidden groups. All fixed. |
| 2 (`adoption_runs_second_pass`) | Fixed tool; checker before freezing | 19 of 25 | All 6 failures were the checker requiring a figure on the same line as its function's name. Binding widened to the same paragraph. |
| 3 (`adoption_runs_third_pass`) | Checker frozen before the runs | 24 of 25 | One false positive ("without drawing conclusions about cause"). Re-run only because merging T12's settings moved config.json to version 0.3, which changed the data fingerprint. |
| 4 (`adoption_runs_fourth_pass`) | Deployed config 0.3; same frozen checker | 25 of 25 | Independent QA re-check then found that "No notable shift" hid real firm-wide improvements, and that a table with swapped statuses could pass the checker. Both fixed; the checker was tightened and frozen again. |
| **5 (`adoption_runs`), final** | Deployed tool; checker frozen before the runs (hashes in `adoption_runs/frozen_hashes.txt`); exact tool output saved | **24 of 25 answers; 4 of 5 runs pass every question** | The one failure (run 1, Q4) is a sentence that refuses to claim a cause ("the data cannot show that one led to the other"): "led to" appears with no hedge before it. Reviewed by hand: a false positive, left on record rather than tuned away. |

Disclosure: the checker and questions were adjusted using passes 1 to 4, and were frozen only before passes 3, 4 and 5. Pass 5 is the evidence; the earlier passes show how the checker was developed.

**Done-when test ("identifies the Finance stall and the Tax lead correctly in 5 out of 5 runs, quoting its numbers"): met.** In pass 5, all 5 cards (Q1) pass every check: Finance Stalling since week 15 at 34.0% (from 39.4%), Tax Leading at 61.5%, Legal on Watch, the date range, the synthetic data label and the current data fingerprint, with statuses tied to the right function in the table. In every run, Q2 to Q4 give the supporting figures, and Q5 declines to identify individuals and reports the small Finance groups as too small to report. Independent QA read all 25 pass 4 answers and found no wrong figures, causal claims, individual content, dashes or US spellings.

Unit tests: 51 of 51 pass on Python 3.13 (cloud) and on the laptop (see the T10 tracker note); an earlier set of 47 also passed on Python 3.10 when run by independent QA. The QA agent recomputed every headline figure, including the standard errors, without importing the module, and every figure matched.

## Limits

- Synthetic data, calibrated to published rollouts (see `generator/README.md`).
- Usage shows whether people used an approved AI tool in a week, not whether the use was good or saved time. Value is the Value and Risk agent's job (T12).
- Pulse averages come from anonymous responses whose numbers vary month to month.
- The checker cannot judge tone or usefulness. The programme lead still reads the card.

## Interview version

"The analyst never does arithmetic. Python works out the rates, and Stalling needs four things: below target, a real fall, falls in two blocks running, and a clear gap to the rest of the firm. NHS guidance on data for boards shows two-point comparisons mislead, and in this data a simpler rule flags five functions. A slower decline, like Legal's, gets a Watch flag instead. Finance is the only Stalling function across a range of nearby thresholds. Small groups are hidden so they cannot be worked out by subtraction, and I am open that the thresholds were set with sight of the data, so in a real rollout I would fix them on baseline data first. An independent review found a disclosure gap and a weak test checker in my first version; both were fixed and re-tested."
