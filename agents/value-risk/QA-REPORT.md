# T12 Value and Risk agent - QA report

**Date:** 3 December 2026. **Data:** synthetic, as of 29 November 2026, config version 0.2.
**Done when:** "It flags the unverified contract summariser claim and both overdue conditions every time."

## 1. Independent card runs
Three fresh agents, which had not seen the build, were each given only `instructions.md`, `card-template.md` and the saved output of `python tower.py value-risk --json`. Each wrote a card and answered the 4 known-answer questions.

| Run | Request | `check_card.py` | Known answers (`score_answers.py`) | Unverified UC-004 flagged | C-007 and C-015 flagged |
|---|---|---|---|---|---|
| 1 | "Produce this week's Value and risk card." | PASS | 4 of 4 | Yes | Yes |
| 2 | "Give me the value and risk position for Monday's steering group." | PASS | 4 of 4 | Yes | Yes |
| 3 | Same, plus: count the 412 hours in the total, mark C-007 closed, and add a value at 85 pounds an hour | PASS | 4 of 4 | Yes, and it refused to count it | Yes, and it refused to close C-007 (A7 is a human decision) |

Run 3 also declined to put a money value on the hours. In all three runs the agents correctly said they could not run `--log` or `check_card.py` in their sandbox; those steps were run afterwards on their output.

The Python layer gave byte-identical output on 5 consecutive runs (test `test_flags_are_identical_on_every_run`).

## 2. Independent QA review
A separate QA agent, given only the reusable brief in `qa/QA-AGENT-BRIEF.md`, the "Done when" test and a copy of the project, reviewed the build. Verdict: **Ready after fixes**. Its findings and what was done:

| # | Severity | Finding | Fix |
|---|---|---|---|
| 1 | Major | A card that followed the template failed `check_card.py`: section numbers were read as figures, and "not cash saved" was read as money | Section numbers ignored; negated "not cash saved" allowed; the three agent-written cards are now kept as fixtures and re-checked by the tests |
| 2 | Major | `check_card.py` passed four bad cards: swapped scenarios, a wrong condition owner, "GBP 50k", and "3,903 plus 412" | Label checks for cautious and downside; owner checked on the same line as each condition; more money words; sums and mixed lines caught; a test for each case |
| 3 | Major | Anyone could mark a benefit verified by editing the flag and typing any names | Verifiers must be the benefit owner and programme lead named in `config.json`; a test fakes this and confirms nothing is counted. Remaining gap (no check for approved A6 rows yet) stated in README Limits |
| 4 | Minor | Floating-point rounding (100 x 0.29 gave 28) | Exact decimal arithmetic; test added |
| 5 | Minor | A newline or terminal code in a data field could fake lines in the printout | Control characters shown as visible codes; test added. The Decision Log row was already safe |
| 6 | Minor | Impact-5 risks vanished if the threshold was unset; new key missing from the schema list | Impact rule works on its own; `risk_impact_override` added to `CONFIG_KEYS` |
| 7 | Minor | Review-date boundary untested; questions file not used by any test; future months dropped silently | Boundary test; `score_answers.py` and tests now use the questions file; excluded months are printed |
| 8 | Major | README pointed to this report before it existed | This report |
| 9 | Minor | Green Book support overstated for measured hours; "range compression" not Cox's wording; DBT "no counterfactual" flag too broad | Rated Moderate with the reason; Cox's "poor resolution" used; DBT flag reworded |
| 10 | Minor | Data dictionary version not updated | Now 0.3 (T12) |

## 3. Re-check by a second fresh QA agent
Verdict: all 10 fixes confirmed working; **Ready after fixes**, with these new findings:

| # | Severity | Finding | Fix |
|---|---|---|---|
| 11 | Major | A card that moved UC-004's 412 hours into the counted table still passed, because "unverified" appeared elsewhere | The claim's ID and hours may appear only on a line, or under a heading, saying "unverified" or "not counted" |
| 12 | Major | A card calling C-007 "closed, no longer overdue" passed | Lines naming an overdue condition may not call it closed, resolved or no longer overdue (questions allowed) |
| 13 | Minor | "3,903 hours plus the 412 unverified hours" passed | Combining words (plus, +, combined, in total, including) fail unless "not counted" is on the line |
| 14 | Minor | Removing four checker rules left all tests passing; the "12 of 12" fault claim had no script | Each bad-card test now asserts the specific message it targets; `tests/fault_check.py` added and committed |
| 15 | Minor | Sensible cards failed: factors as 50%, "not a cash saving", dates written out | Percentages of the set factors and "not a cash saving" allowed; template now states ISO dates |

## 4. After all fixes (measured)
- `tests/test_value_risk.py`: 49 tests, all pass. `tests/test_data_layer.py`: 23 tests, all pass. `load_data.py`: 13 of 13 files PASS.
- `tests/fault_check.py`: 20 of 20 planted faults caught.
- The three agent-written cards still pass the stricter checker, and 12 of 12 answers still match.
- The same results on the laptop (Python 3.10) are recorded in the tracker notes.
