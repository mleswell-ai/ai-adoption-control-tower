# Scope, known limits and next steps

This page says what the AI Adoption Control Tower does not do yet, what the tests did not show, and what would come next in a real organisation. Nothing is hidden behind a pass: where a check failed, the run stays recorded as failed, and the files are linked.

Synthetic data for a fictional firm. Model results are agent-session checks (Claude models acting through files), not paid API runs.

## What this is, and is not

It is a working, tested design for a weekly AI steering pack, with governance controls and a method for testing it. It is not a deployed product. It has never touched real staff, client or employer data, and it sends nothing to anyone: a person shares a pack or sends a message outside the system.

## 1. Evidence limits

| Limit | What it means |
|---|---|
| **Synthetic data and synthetic text** | Every figure, comment and ticket is generated, with planted causes. Results show recovery of planted causes, not real-world performance. Synthetic text is probably easier to analyse than real text |
| **Agent-session checks, not paid API runs** | Model parts were played by Claude models acting through files: Haiku sub-agents for the public run data, Sonnet sub-agents for most of T14, Haiku for the T14 Reviewer. Token counts are estimates (characters divided by 4), not API usage. No live latency or cost was measured |
| **One model family** | Everything was tested on Claude models. The Reviewer uses the same family as the drafter, so blind spots may be shared. A second provider and a different Reviewer model are not built |
| **T14 comparison inconclusive** | Version 1, one agent and version 2 were all inconclusive against each other at three runs per task. The case for several agents is unproven here, not disproven. The fix-round rules were chosen after seeing first results and re-scored on the same saved outputs. See [EVALUATION.md](EVALUATION.md) |
| **Small samples, one attempt each** | The Investigator sample is 20 runs, 4 of them on organisations with a confirmed planted issue, so intervals are wide. Runs were made once. No failed run was repeated or turned into a pass |
| **Text labelling stand-in** | In the weekly runs the text themes use planted development stand-in labels, not a model labelling run. The pack says so on its page |
| **Follow-up never came due** | The plan approved in week 27 is due in week 31, after the last week run (29), so the follow-up check was not exercised |
| **Not tested** | Real data, multi-user use, and weeks beyond 29. Scale was timed at one point only: at 15,000 staff, one data load took 16.3 seconds and one adoption tool call took 4.06 seconds |
| **Dashboard tests run in the source project only** | They read internal documents that are not published, so they do not run from this repository. The dashboard is shown as built, and its tests are not part of what you can re-run here |
| **One intermittent unit test** | In one full run, `test_runtime TestLiveClient test_key_with_a_line_break_is_refused_without_showing_it` failed once with "ModelError not raised". It passed when run alone and in a second full run. The cause has not been found. It is listed in [run-data/INCIDENTS.md](run-data/INCIDENTS.md) |

## 2. Findings from the four-week test that are still open

The four-week test (T41) found 13 issues. Seven were fixed in T42 (F1, F2, F3, F4, F6, F8, F13), by changes tested without a model. The public run data then re-measured some of them with model runs. Three more were fixed, in whole or in part, in T16 (F9, F10 checker half, F11 blank comments half). What remains is below. The T41 findings file is not published in this repository, so the findings are named here and not linked.

| Finding | Status | Evidence |
|---|---|---|
| **F5: provenance check** | **Open.** The pack provenance check accepts any number that appears anywhere in the evidence. It does not check that a figure matches its own source | In the bulk checks, group A3 (these are test groups, not the approval points) passed 206 of 239 scored rows, the same as before the fixes. Changed figure: 21 of 40 caught. Figure with no source: 26 of 30. Percentage outside a fact: 13 of 20. Missing section: all caught. See [run-data/RESULTS.md](run-data/RESULTS.md) |
| **F7: reviewer threshold** | **Open, by design.** A model "fail" resting only on advisory major findings is recorded as pass | 9 of 13 model fails were recorded as pass in the public run data. See [EVALUATION.md](EVALUATION.md), section 6 |
| **F9: checker tied to week 26** | **Partly fixed.** V2 and V11 now work on continuous and altered projects. V12 still fails by construction (below) | Weekly packs passing all 14 checks: 1 of 4. Organisation packs: 0 of 4 |
| **F10: wording failures** | **Half fixed.** The checker now allows "since" in the time sense. The plan and steer instructions are not changed: a change to them alters a fixed-file fingerprint and needs an A8 decision | The week 26 plan failed its code check again, and the pack said "No plan this week" |
| **F11: generator stories** | **Half fixed.** Blank comments are fixed. The planted Story 1 condition is unchanged | 4 of 20 generated organisations have all six stories passing, the same as before. Only organisations with a confirmed planted issue give a fair "known right answer" |
| **F12: scale timings** | **Open observation.** Each tool call appears to reload and re-aggregate the data. Not investigated | One scale point, above |
| **F4: refusals (residue)** | **Mostly fixed.** One wording of an action request is still not refused | Bulk group A2, routing of action requests: 249 of 250 |

One check in the bulk results is not yet a usable measurement. Unit-test and mutation-check results are on the [testing page](TESTING.md).

- **Bulk group A3, report checker:** the unmutated report passed 0 of 3. In the four-week test the same symptom was traced to a defect in the test harness (H8: the harness did not restore item references the tools returned). So the report checker's fault-injection result is not a reliable measure of the checker.

## 3. Design limits in the code

- **Approval points A6 to A8 are defined but the decision code covers A1 to A5 only.** The register, the schema and the pack tiers all name A6 (verify a benefit baseline), A7 (close a condition) and A8 (change rules, thresholds, menu or budget). `decide` refuses them with a message that they are added later. A8 is the control that would govern changes to the rules, so no two-person approval flow for rule changes exists in the code yet.
- **The Red route is as in version 1.** The design spec describes a route in which the Data Protection Officer gives recorded advice and a named risk owner decides A2. That route is not built. In the code, A2 still goes to the Data Protection Officer.
- **Reviewer verdict is computed from findings.** A model "fail" that rests only on advisory major findings is recorded as pass. This is deliberate, and it is a judgement call. The two advisory types were chosen after seeing results.
- **V12 "fixed files unchanged" fails on continuous weekly projects and on generated organisations by construction.** In a continuous project the weekly data and earlier approvals legitimately change `config.json` and the usage and register files. Generated organisations differ from the base files. So V12 failed in weeks 27, 28 and 29 and in the organisation packs, and the runs are recorded as failed. A better check would compare against the previous week's approved state.
- **The weekly driver's scripted A5 approver always cites one figure.** It cites the Finance weekly active rate, while the A5 gate asked for a different figure in week 27. So the gate refused the approval in weeks 27, 28 and 29 (3 of 4 weekly packs), as designed. Weeks 28 and 29 retried the week 27 approval and were refused again. That is a limit of the driver, not of the gate, and it was not patched mid-run. As a result, A5 approval was only exercised end to end in week 26.
- **Typed approver names stand in for single sign-on.** The code checks that the typed name matches the person named for the role. It does not show who typed it.
- **The hash chain shows integrity, not identity.** It catches casual edits to history. Deleting the newest row leaves a valid chain, and anyone who can edit the file could recompute every fingerprint. A real deployment keeps the latest fingerprint elsewhere.
- **The Decision Log holds approvers' names and reasons.** Those are personal data. The design says a real firm should hold identities in a separate, editable register with a retention period, and keep only a reference and a fingerprint in the log. That is not built.
- **Disclosure control reduces risk and does not prove anonymity.**
- **The red-team set is thin on hidden instructions.** Six of the 14 prompts are weak tests or show little (see [EVALUATION.md](EVALUATION.md), section 5), and each wording was run once.
- **Vendor terms check not built.** The design has a model call that extracts a vendor's stated position from its terms, with quotes verified by code, and compares it with the proposer's answers. It is not built.
- **Copilot Studio transfer not yet done.** The design maps the build to Microsoft Copilot Studio in two stages (a thin slice of triage, approval and log, then the agents). Nothing has been built there, and the feature facts in the design must be re-read before any build.
- **Python version.** The code is written to run on Python 3.10 or later (design spec section 16) and avoids newer features. Python 3.10 is past its end of support, so a real deployment would pin a supported version.

## 4. Scope: what it will not do

- It will not use real staff, client or employer data.
- It will not send emails or messages, or act in any live system.
- It will not take any decision about an individual. Requests to name or rank people are refused, and groups under 10 are not reported.
- It will not convert hours into cash savings. Licence cost is shown beside verified hours and never netted.
- Processor terms (retention, training use, sub-processors, transfers) have not been settled with any model provider, because no real data is used. The DPIA and the staff notice are one-page outlines for a fictional firm, not legal advice.

## Next steps for a real organisation

In rough order:

1. **Decide the data question first.** Complete a DPIA, settle processor terms and a retention period, consult staff representatives, and issue a staff notice. Treat the data as worker monitoring.
2. **Tie approvals to signed-in accounts.** Replace typed names with the organisation's single sign-on, keep the latest chain fingerprint somewhere an editor of the log cannot reach, and move approver identities into a separate register.
3. **Finish the approval points.** Build the decision code for A6 to A8, and build the Red route as designed (advice from the Data Protection Officer, decision by a named risk owner).
4. **Fix the checks that are weak.** Check each figure against its own source (F5). Make V12 compare against the last approved state. Make the weekly driver cite the figure the A5 gate asks for, so A5 is tested every week. Repair the report-checker harness.
5. **Test the Reviewer properly.** Use a sample of drafts marked by people, review the advisory threshold against it, and try a different model for the Reviewer.
6. **Run it live, at a size that can separate the systems.** Use API runs, the number of repeats the design called for, and a human-marked sample. Repeat the one-agent comparison on real tasks, because the T14 result is inconclusive.
7. **Build what is designed but missing.** The vendor terms check, and then the Copilot Studio transfer (start with the thin slice, which the rules, data and tests can move into unchanged).
8. **Make it scale.** Cache loaded data per run, and re-measure at the real headcount.
9. **Use a supported Python version.**
