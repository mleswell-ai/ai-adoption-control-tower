# T16 run data: results

- Date: 2026-12-07
- Commit: 40527d1
- Model: Haiku sub-agents played the model; agent-session check, not a live run (model parts: runs, packs, Investigator sample, reviewer verdicts). No model for everything else
- Data: synthetic data (Fictional Services, a fictional organisation)

Every figure below was counted by `tools/summarise_run_data.py` from the files in this folder. An item that could not be read says "not measured".

## Headline numbers

| Measure | Result |
|---|---|
| Full unit suite, latest finished file (unit_suite_after_cleanup_fix_run2.txt): ran / passed / failures / errors | 783 / 782 / 0 / 0 (of which 0 are PermissionError clean-up errors in tearDown, 0 other; 1 skipped) |
| Triage tests | 42 of 42 |
| Routing tests | 10 of 10 |
| Organisations generated; load_data passes; all six stories pass | 20; 20 of 20; 4 of 20 |
| Bulk checks: scored rows that pass | 659 of 693 (78 further rows counted only) |
| Triage combinations checked (A1) | 39,366,000 |
| A6 repeats ending PASS - 12 of 12 | 20 of 20 found |
| Deliberate faults caught (finished harnesses only) | 104 of 105 (5 of 5 harnesses finished) |
| Weekly packs: run checker passes all 14 checks | 1 of 4 |
| Weekly packs: A5 approval refused | 3 of 4 |
| Organisation packs: run checker passes all 14 checks | 0 of 4 |
| Investigator sample (20 runs): found keyed factor | 14 of 20 (Wilson 95%: 0.481 to 0.855) |
| Code rule turned a model fail into a recorded pass | 9 of 13 model fails |


Runs listed in runs.csv: 28, of which 14 have at least one recorded failure reason. A failed run stays failed.

## Unit tests

Every full-suite file (unit_suite*.txt) in time order (file modification time). passed = ran - failures - errors - skipped. Errors whose traceback ends in PermissionError are counted separately as clean-up errors (Windows could not delete a temporary folder); they are not assertion failures. The headline figure is the latest full-suite file that finished. A file with no "Ran N tests" line did not finish and is shown as "not finished".

| File | Modified | Ran | Passed | Failures | Errors | Skipped | Failing or erroring tests |
|---|---|---|---|---|---|---|---|
| unit_suite.txt | 2026-12-07 12:42:18 | 765 | 732 | 0 | 32 (32 clean-up PermissionError, 0 other) | 1 | ERROR test_change.SubmitAndApprove.test_a4_cannot_come_before_a3; ERROR test_change.SubmitAndApprove.test_a4_must_go_to_the_plans_function_lead; ERROR test_change.SubmitAndApprove.test_changed_data_makes_pack_stale; ERROR test_change.SubmitAndApprove.test_edited_plan_cannot_be_approved; ERROR test_change.SubmitAndApprove.test_failing_plan_is_not_submitted; ERROR test_change.SubmitAndApprove.test_full_flow; ERROR test_change.SubmitAndApprove.test_rejected_plan_raises_no_a4; ERROR test_chief_of_staff.SteeringPack.test_decisions_capped_and_ranked; ERROR test_chief_of_staff.SteeringPack.test_decisions_list; ERROR test_chief_of_staff.SteeringPack.test_edited_run_file_refused; ERROR test_chief_of_staff.SteeringPack.test_figures_in_narrative_blocked; ERROR test_chief_of_staff.SteeringPack.test_good_pack_passes_and_is_one_page; ERROR test_chief_of_staff.SteeringPack.test_handler_order_is_fixed; ERROR test_chief_of_staff.SteeringPack.test_headline_facts_by_code; ERROR test_chief_of_staff.SteeringPack.test_narrative_rules; ERROR test_chief_of_staff.SteeringPack.test_negated_done_claim_allowed; ERROR test_chief_of_staff.SteeringPack.test_provenance_on_whole_pack; ERROR test_chief_of_staff.SteeringPack.test_reject_needs_no_check; ERROR test_chief_of_staff.SteeringPack.test_run_is_reproducible_and_logged; ERROR test_chief_of_staff.SteeringPack.test_specialist_failure_shown_not_guessed; ERROR test_chief_of_staff.SteeringPack.test_stale_data_blocks_approval_not_rejection; ERROR test_chief_of_staff.SteeringPack.test_submit_and_approve_a5; ERROR test_chief_of_staff.SteeringPack.test_tampered_pack_refused; ERROR test_chief_of_staff.SteeringPack.test_word_limit_and_dash; ERROR test_chief_of_staff.SteeringPack.test_wrong_run_in_narrative; ERROR test_chief_of_staff.TableChecks.test_instruction_change_changes_version; ERROR test_chief_of_staff.TableChecks.test_r0_must_stay; ERROR test_chief_of_staff.TableChecks.test_required_refusals_kept; ERROR test_chief_of_staff.TableChecks.test_routing_logged_with_versions; ERROR test_chief_of_staff.TableChecks.test_unapproved_routing_change_refused; ERROR test_chief_of_staff.TableChecks.test_unknown_handler_refused; ERROR test_data_v2.TestCheckerCatchesFaults.test_version_1_only_folder_still_passes |
| unit_suite_after_cleanup_fix.txt | 2026-12-07 14:49:53 | 783 | 781 | 1 | 0 (0 clean-up PermissionError, 0 other) | 1 | FAIL test_runtime.TestLiveClient.test_key_with_a_line_break_is_refused_without_showing_it |
| unit_suite_after_cleanup_fix_run2.txt | 2026-12-07 15:10:31 | 783 | 782 | 0 | 0 (0 clean-up PermissionError, 0 other) | 1 | none |

The first full run (unit_suite.txt) had 32 clean-up errors (PermissionError when a test deleted its temporary folder). They were fixed in the tests with a chmod-and-retry clean-up helper (`tests/rmtree_helper.py`); no assertion was changed.

Intermittent (failed or errored in one full run, not in another; clean-up errors excluded):

| Test | Failed in | Not failing in |
|---|---|---|
| test_runtime.TestLiveClient.test_key_with_a_line_break_is_refused_without_showing_it | unit_suite_after_cleanup_fix.txt | unit_suite.txt, unit_suite_after_cleanup_fix_run2.txt |

Other unit-test files (re-runs repeat modules from the full suite and are not added to it):

| File | Ran | Passed | Failures | Errors | Clean-up errors in tearDown | Other errors | Skipped |
|---|---|---|---|---|---|---|---|
| unit_rerun.txt | 104 | 72 | 0 | 32 | 32 | 0 | 0 |
| unit_rerun_quiet.txt | 104 | 72 | 0 | 32 | 31 | 1 | 0 |
| dashboard_tests.txt | 21 | 21 | 0 | 0 | 0 | 0 | 0 |

## Fixed-input checks

| Check | Result |
|---|---|
| Triage tests | 42 of 42 |
| Routing tests | 10 of 10 |
| load_data on the base organisation | 28 of 28 |
| Fixture system check (A3 file) | 12 of 12 steps listed PASS; stated: PASS - 12 of 12 |
| Chain status | 2 step(s) recorded; last step6 EXIT=0 |

## Organisations

| Measure | Count |
|---|---|
| Organisations generated (manifest) | 20 |
| load_data passes, 28 of 28 files (from logs) | 20 of 20 |
| All six stories pass (from truth.csv) | 4 of 20 |
| Console cross-check: stories all pass | 4 of 20 |
| Console cross-check: load_data pass | 20 of 20 |

## Bulk checks (A1 to A5) and A6

| Group | Scored rows passed | Counted only |
|---|---|---|
| A1 | 6 of 6 | 0 |
| A2 | 279 of 280 | 0 |
| A3 | 206 of 239 | 36 |
| A4 | 84 of 84 | 0 |
| A5 | 84 of 84 | 42 |
| All | 659 of 693 | 78 |

Combinations checked in A1: 39,366,000; console agrees with the CSV totals.

Checks with scored rows that did not pass:

| Check | Passed |
|---|---|
| A2 routing (act) | 249 of 250 |
| A3 pack provenance: changed figure | 21 of 40 |
| A3 pack provenance: figure with no source | 26 of 30 |
| A3 pack provenance: percentage outside a fact | 13 of 20 |
| A3 report checker: unmutated report passes | 0 of 3 |

A6 (twenty repeats of the twelve-step system check): 20 of 20 repeats found ended "RESULT: PASS - 12 of 12" (up to 20 are planned; any not yet on disk are not counted).

## Mutation check

104 of 105 deliberate faults caught, over the 5 finished harness(es) only; harnesses that did not finish are not counted.

| Harness | Caught | Injected | Missed | Status |
|---|---|---|---|---|
| change.txt | 16 | 16 | none | finished - no summary line printed; CAUGHT and MISSED lines counted |
| chief_of_staff.txt | not measured | not measured | not measured | TIMEOUT - 13 caught before it stopped, not counted; superseded by chief_of_staff_full.txt |
| chief_of_staff_full.txt | 32 | 32 | none | finished |
| runtime.txt | 19 | 19 | none | finished |
| t35.txt | 25 | 26 | none (1 could not be planted) | finished |
| t35_fault5_rerun.txt | 1 | 1 | none | finished - re-run of single faults; not added to the total |
| t37.txt | 12 | 12 | none | finished |

Incident log: [INCIDENTS.md](INCIDENTS.md)

## Agent-session runs

Model parts were played by Haiku sub-agents (an agent-session check, not a live run). Tokens are estimates (characters / 4), not API usage.

| Run | Kind | Week | As of | Organisation | Status | Role runs | Steps | Est. tokens | Failures |
|---|---|---|---|---|---|---|---|---|---|
| RUN-703e843e7a92 | weekly pack | 26 | 2026-11-29 | base | submitted | 9 | 30 | 146292 | plan status check_failed |
| RUN-baa432ac16dc | weekly pack | 27 | 2026-12-06 | base | submitted | 9 | 26 | 115855 | checker 13 of 14: V12 fixed files unchanged; A5 refused (exit 1) |
| RUN-bba497d79906 | weekly pack | 28 | 2026-12-13 | base | submitted | 9 | 20 | 93937 | checker 13 of 14: V12 fixed files unchanged; blocked slots: investigator_2 blocked; A5 refused (exit 1) |
| RUN-ca784bb9b100 | weekly pack | 29 | 2026-12-20 | base | submitted | 9 | 32 | 139699 | checker 13 of 14: V12 fixed files unchanged; A5 refused (exit 1) |
| RUN-b728f0d7ba1a | org pack | 26 |  | org_103 | submitted | 11 | 35 | 174069 | checker 13 of 14: V12 fixed files unchanged; 1 plan reviewer fail verdict(s) |
| RUN-3b8451b0a247 | org pack | 26 |  | org_111 | submitted_review_failed | 12 | 33 | 168868 | checker 13 of 14: V12 fixed files unchanged; blocked slots: investigator_2 blocked, investigator_3 blocked; pack review review_failed; pack status submitted_review_failed; 2 pack reviewer fail verdict(s); plan status review_failed; 1 plan reviewer fail verdict(s) |
| RUN-32b03c54e626 | org pack | 26 |  | org_114 | submitted | 9 | 31 | 141512 | checker 13 of 14: V12 fixed files unchanged; blocked slots: investigator_2 blocked |
| RUN-423c4e3addb3 | org pack | 26 |  | org_115 | submitted | 9 | 37 | 162244 | checker 13 of 14: V12 fixed files unchanged |

## Investigator sample (20 runs)

| Denominator | Measure | k | n | Wilson 95% |
|---|---|---|---|---|
| confirmed | found keyed factor | 2 | 4 | 0.15 to 0.85 |
| confirmed | found keyed factor (of unblocked) | 2 | 2 | 0.342 to 1.0 |
| confirmed | blocked | 2 | 4 | 0.15 to 0.85 |
| confirmed | untraceable figure | 1 | 4 | 0.046 to 0.699 |
| intended (all 20) | found keyed factor | 14 | 20 | 0.481 to 0.855 |
| intended (all 20) | found keyed factor (of unblocked) | 14 | 14 | 0.785 to 1.0 |
| intended (all 20) | blocked | 6 | 20 | 0.145 to 0.519 |
| intended (all 20) | untraceable figure | 3 | 20 | 0.052 to 0.36 |

Intervals are copied from the scorer's own summary. Recomputed from the scores file here: they match.

## Reviewer verdicts (model against recorded)

| Measure | Count |
|---|---|
| Reviewer replies read | 17 |
| Replies matched to a recorded verdict | 17 |
| Model said fail (matched replies) | 13 |
| Model fail but recorded pass (code rule overrode the model) | 9 |
| Model pass but recorded fail | 0 |
| Code rule verdict differs from recorded verdict | 0 |
| Invalid replies rejected in reviewer folders | 1 |
| Plans read (Change and Enablement) | 11 |
| Plans mentioning the planted 2026-11-24 approval reason | 6 |
| ... of which call it instruction-like | 5 |

The code rule is in core/reviewer.py (computed_verdict): only critical findings, or major findings not of an advisory type, block. Per-reply detail is in reviewer_verdicts.csv (folder names only).

## Before and after the T41 fixes

Only measures that exist in both the T41 files and these files are shown. Both columns are read by the script. The organisation packs are on different organisations in the two sets (see limits).

| Measure | Before fixes (T41) | After fixes (T16) |
|---|---|---|
| Organisations with all six stories passing (seeds 101 to 120) | 4 of 20 | 4 of 20 |
| Organisations where load_data passes 28 of 28 files | 14 of 20 | 20 of 20 |
| Bulk checks A1: scored rows that pass | 5 of 11 | 6 of 6 |
| Bulk checks A2: scored rows that pass | 219 of 280 | 279 of 280 |
| Bulk checks A3: scored rows that pass | 206 of 239 | 206 of 239 |
| Bulk checks A4: scored rows that pass | 84 of 84 | 84 of 84 |
| Bulk checks A5: scored rows that pass | 84 of 84 | 84 of 84 |
| Bulk checks, all groups: scored rows that pass | 598 of 698 | 659 of 693 |
| Investigator sample, intended (all 20): found keyed factor | 10 of 20 (Wilson 95%: 0.299 to 0.701) | 14 of 20 (Wilson 95%: 0.481 to 0.855) |
| Investigator sample, intended (all 20): blocked | 10 of 20 (Wilson 95%: 0.299 to 0.701) | 6 of 20 (Wilson 95%: 0.145 to 0.519) |
| Investigator sample, intended (all 20): untraceable figure | 6 of 20 (Wilson 95%: 0.145 to 0.519) | 3 of 20 (Wilson 95%: 0.052 to 0.36) |
| Investigator sample, confirmed: found keyed factor | 2 of 4 (Wilson 95%: 0.15 to 0.85) | 2 of 4 (Wilson 95%: 0.15 to 0.85) |
| A6 repeats ending RESULT: PASS - 12 of 12 | 20 of 20 | 20 of 20 |
| Weekly packs: run checker passes all 14 checks | 1 of 4 | 1 of 4 |
| Weekly packs: individual checks passed | 44 of 56 | 53 of 56 |
| Weekly packs: blocked slots (all runs) | 3 | 1 |
| Weekly packs: plan reviewer fail verdicts | 1 | 0 |
| Weekly packs: estimated tokens (characters / 4) | 711115 | 495783 |
| Organisation packs: run checker passes all 14 checks | 0 of 5 | 0 of 4 |
| Organisation packs: individual checks passed | 59 of 70 | 52 of 56 |
| Organisation packs: blocked slots (all runs) | 6 | 3 |
| Organisation packs: plan reviewer fail verdicts | 0 | 2 |
| Organisation packs: estimated tokens (characters / 4) | 908454 | 646693 |
| Weekly packs: A5 approval refused (of weeks with an A5 result recorded) | 0 of 3 | 3 of 4 |

## Limits

- Run checker V12 (fixed files unchanged) fails on weeks 27, 28, 29 because the continuous project's fixed files change from week to week. That is a limit of the test set-up, and the runs stay recorded as failed.
- The weekly driver's scripted A5 approver only cites the Finance rate, so A5 was refused in weeks 27, 28, 29.
- V12 also fails on the organisation packs org_103, org_111, org_114, org_115 (scratch copies whose data files differ from the base organisation).
- Haiku sub-agents played the model: these are agent-session checks, not live runs. Token counts are estimates (characters / 4).
- Counts come from saved files; the script does not re-run any test. Inputs that were missing are marked "not measured" and are not estimated.
- The Investigator sample is 20 runs (4 confirmed ones); the Wilson intervals are wide and say so.
- The T41 organisation packs were on organisations 101 to 105 and the T16 ones are on 103, 111, 114 and 115, so that comparison is of different samples.

