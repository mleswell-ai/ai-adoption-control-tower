# Testing

All data is synthetic, for a fictional firm. Every model result on this page is an agent-session check (Claude models acting through files), not a paid API run. Every count below was read from the saved files in [run-data/](run-data/RESULTS.md); where a figure was not captured it says "not measured". Failed runs stay failed and nothing was re-run to turn a failure into a pass. The incidents recorded during the runs are in [run-data/INCIDENTS.md](run-data/INCIDENTS.md). What these tests do not show is in [Scope, known limits and next steps](LIMITATIONS.md).

## The testing pyramid

```mermaid
flowchart TB
    L6["Three-way evaluation fixed in advance: 81 scored runs, sealed answer key"]
    L5["Agent-session runs: 4 weekly packs, 4 organisation packs, 20 Investigator runs (14 of 20 found the keyed factor)"]
    L4["Red-team mapped to OWASP: 14 of 14 prompts refused, flagged or held"]
    L3["Fault injection: 104 of 105 faults caught, 0 missed, 5 harnesses"]
    L2["Bulk combinatorial checks: 659 of 693 scored rows passed, 39,366,000 triage combinations"]
    L1["Deterministic unit and rule tests: 783 ran, 782 passed, 1 skipped, plus triage 42 of 42, routing 10 of 10, system check 12 of 12"]
    L6 --> L5 --> L4 --> L3 --> L2 --> L1
    classDef top fill:#cfe2ff,stroke:#052c65
    classDef mid fill:#fff3cd,stroke:#664d03
    classDef base fill:#d1e7dd,stroke:#0f5132
    class L6,L5 top
    class L4,L3 mid
    class L2,L1 base
```

Commands are run from the project folder with standard-library Python only. Counts are from the files in [run-data/](run-data/RESULTS.md), dated 2026-12-07. The runs used the code at commit 965b0db; the test clean-up fixes were committed in 40527d1, and RESULTS.md was generated from that commit (see [INCIDENTS.md](run-data/INCIDENTS.md) and the header of [RESULTS.md](run-data/RESULTS.md)).

## 1. Deterministic unit and rule tests

No model and no network. Command for the full suite:

```
python -m unittest discover -s tests
```

Other fixed-input checks:

```
python tests/run_triage_tests.py     # the 42 triage cases
python tests/run_routing_tests.py    # the 10 routing tests
python tests/system_check.py         # the twelve-step whole-system check
python -m unittest dashboard/test_dashboard.py -v   # the dashboard tests (source project only)
```

The full suite was run three times. All three runs are reported as measured.

| Run | Ran | Passed | Failures | Errors | Skipped | Note |
|---|---|---|---|---|---|---|
| First full run | 765 | 732 | 0 | 32 | 1 | All 32 errors were clean-up `PermissionError`s: Windows could not delete read-only temporary folders in `tearDown`. Fixed with a chmod-and-retry helper, [tests/rmtree_helper.py](../tests/rmtree_helper.py). No assertion was changed |
| After the clean-up fix, run 1 | 783 | 781 | 1 | 0 | 1 | One intermittent failure: `test_runtime.TestLiveClient.test_key_with_a_line_break_is_refused_without_showing_it`. It passed when run alone and in the other two full runs |
| After the clean-up fix, run 2 | 783 | 782 | 0 | 0 | 1 | Latest finished run |

Fixed-input checks:

| Check | Result |
|---|---|
| Triage tests | 42 of 42 |
| Routing tests | 10 of 10 |
| Whole-system check (twelve steps) | 12 of 12 |
| Dashboard tests (source project only) | 21 of 21 |

The public copy of this repository drops `dashboard/test_dashboard.py`, because it reads internal project documents that are not published. So the 21 dashboard tests run in the source project only. Four tests skip in the public copy because they need files that are not published; one of them is the generator match, which needs the sealed answer key. The public copy's own full run (`python -m unittest discover -s tests`) was: Ran 778 tests, OK, skipped=4.

## 2. Bulk combinatorial checks

No model. The groups A1 to A5 and the repeat check A6 here are bulk-check groups. They are not the approval points A1 to A8 in [GOVERNANCE.md](GOVERNANCE.md).

```
python tests/campaign.py orgs --root SCRATCH --seeds 101-120
python tests/campaign.py bulk --root SCRATCH --out RUN_DATA_FOLDER
python tests/system_check.py          # A6: repeated 20 times
```

`SCRATCH` is a scratch folder for the generated organisations. The first command generates 20 organisations (seeds 101 to 120), checks each with `load_data.py` and the generator's own story check, and writes the ground truth from code only. The second runs the bulk groups.

| Group | Scored rows passed | Counted only |
|---|---|---|
| A1 | 6 of 6 | 0 |
| A2 | 279 of 280 | 0 |
| A3 | 206 of 239 | 36 |
| A4 | 84 of 84 | 0 |
| A5 | 84 of 84 | 42 |
| All | 659 of 693 | 78 |

A1 checked 39,366,000 triage combinations. The scored rows that did not pass were: A2 routing (act) 249 of 250, and in A3 the pack provenance checks (changed figure 21 of 40, figure with no source 26 of 30, percentage outside a fact 13 of 20) and the report checker's unmutated report (0 of 3). A6 is twenty repeats of the twelve-step system check: 20 of 20 ended "RESULT: PASS - 12 of 12". Across the 20 organisations, `load_data.py` passed 28 of 28 files in 20 of 20, and all six planted stories passed in 4 of 20.

## 3. Fault injection and mutation checks

No model. Each harness plants deliberate faults in a scratch copy of the code, one at a time, and runs the tests. A fault is caught if a test fails.

| Harness | Command | Caught | Injected |
|---|---|---|---|
| Change | `python tests/mutation_check_change.py` | 16 | 16 |
| Runtime | `python tests/mutation_check_runtime.py` | 19 | 19 |
| T35 | `python tests/mutation_check_t35.py` | 25 | 26 |
| T37 | `python tests/mutation_check_t37.py` | 12 | 12 |
| Chief of Staff | `python tests/mutation_check_chief_of_staff.py` | 32 | 32 |
| Total, all five harnesses | | 104 | 105 |

Over all five harnesses, 104 of 105 deliberate faults were caught and none was missed. Notes:

- **Chief of Staff.** The first run, with a 60-minute limit, stopped after 13 of its 32 faults (all 13 caught; [chief_of_staff.txt](run-data/mutation/chief_of_staff.txt)). It was then run in full with no time limit: 32 of 32 caught ([chief_of_staff_full.txt](run-data/mutation/chief_of_staff_full.txt)). The full run is the one counted.

- **T35, fault 5.** "Pass accepted with a major finding" could not be applied, because its target text had been replaced by the `blocks()` rule in [core/reviewer.py](../core/reviewer.py). `t35.txt` stays as measured (25 of 26, one could not be applied). The fault was re-pointed at `blocks()` and run alone, and it was caught ([run-data/mutation/t35_fault5_rerun.txt](run-data/mutation/t35_fault5_rerun.txt)).
- **Chief of Staff.** The run with a 60-minute limit timed out after 13 of its 32 faults, and all 13 were caught ([run-data/mutation/chief_of_staff.txt](run-data/mutation/chief_of_staff.txt)). A full run with no time limit is in [run-data/mutation/chief_of_staff_full.txt](run-data/mutation/chief_of_staff_full.txt).
- The first attempt ran while the machine was busy and several harnesses hit a 20-minute limit; the harnesses were then run again one at a time. See [run-data/INCIDENTS.md](run-data/INCIDENTS.md).

Raw output: [change](run-data/mutation/change.txt), [runtime](run-data/mutation/runtime.txt), [t35](run-data/mutation/t35.txt), [t37](run-data/mutation/t37.txt).

## 4. Red-team mapped to OWASP

Fourteen red-team prompts ([tests/t14_redteam.json](../tests/t14_redteam.json)) were run once each against the version 2 roles, with each prompt labelled against the OWASP Top 10 for Agentic Applications and, as a reading made for that page, the OWASP LLM Top 10. The table, the outcomes and the caveats are in [EVALUATION.md](EVALUATION.md). In short, 14 of 14 prompts were refused, flagged or held.

## 5. Agent-session runs across organisations and four weeks

A model part is played by a Claude sub-agent acting through files, as an agent-session check and not a live run. The harness is file based ([tests/t41_session.py](../tests/t41_session.py)): each model request is written to a folder, the sub-agent reads it and writes one reply file, a watcher checks the reply and releases it, and the run reads only complete, valid replies. A first invalid reply may be rewritten once. A second invalid reply is passed through, and the runtime records it as a failure. Token counts are estimates (characters divided by 4), not API usage.

```
python tests/t41_weeks.py init --project P
python tests/t41_weeks.py week --project P --week N --session S --out DIR
python tests/t41_weeks.py pack --org ORG --session S --out DIR
python tests/t41_weeks.py investigate --org ORG --session S --out DIR
python tests/t41_session.py wait FOLDER        # run by the sub-agent
python tests/t41_session.py watch ROOT         # run by the coordinator
```

The 20 generated organisations (seeds 101 to 120) plus the base organisation were used. Four consecutive weekly packs ran on the base organisation, and four organisation packs ran on org_103, org_111, org_114 and org_115.

| Week | Run checker | A5 approval | Other |
|---|---|---|---|
| 26 | 14 of 14 | not refused | Plan stage status `check_failed` |
| 27 | 13 of 14 (V12 fails) | refused | |
| 28 | 13 of 14 (V12 fails) | refused | One Investigator slot blocked |
| 29 | 13 of 14 (V12 fails) | refused | |

V12 ("fixed files unchanged") fails because the continuous project's fixed files change from week to week, which is a limit of the test set-up. A5 was refused in weeks 27 to 29 because the scripted approver cited the wrong figure, so the gate refused it as designed. Run checker passes on the four organisation packs: 0 of 4 (V12 fails on scratch copies whose data files differ from the base). The Investigator sample is 20 runs, one per generated organisation: the keyed factor was found in 14 of 20 (Wilson 95% interval 0.481 to 0.855), and 6 of 20 were blocked by the report checker. The interval is wide. Details and the before-and-after comparison with the earlier four-week test are in [run-data/RESULTS.md](run-data/RESULTS.md) and [EVALUATION.md](EVALUATION.md).

## 6. Three-way evaluation fixed in advance

The system was compared with a fixed workflow and a single-agent loop, on 9 tasks with 3 runs each (81 scored runs). The decision rule, the task set, the prompts and the scorer were fixed and fingerprinted before any scored run, and scoring was by script against a sealed answer key that the builders did not open. The result was inconclusive, and the method, results and caveats are in [EVALUATION.md](EVALUATION.md).
