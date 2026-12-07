# How it works

This page follows one weekly steering pack from the first check to the approval and the log. The worked example is week 26 (as-of date 2026-11-29), taken from the files in [run-data](run-data/RESULTS.md). All data is synthetic, for a fictional firm. Model parts of the run were played by Claude models acting through files: these are agent-session checks, not paid API runs.

The one-line version: code does the arithmetic and decides risk, a model plans and explains inside limits, a separate model reviews, a checker re-tests the whole run, and a named person approves. Every recommendation and decision goes into a hash-chained log.

Other pages: [GOVERNANCE.md](GOVERNANCE.md) for the controls, [diagrams.md](diagrams.md) for the role inventory and other views, [EVALUATION.md](EVALUATION.md) for the measurements, [LIMITATIONS.md](LIMITATIONS.md) for what is not done.

## The week at a glance

| Step | What happens | Model or code | What it leaves behind |
|---|---|---|---|
| 1 | Gates and data load | Code | A refusal before any model call, or a clean start |
| 2 | Triage of new ideas (a separate request, run alongside the week) | Rules, no model sets the tier | A register row, an A1 approval request, a log row |
| 3 | Route, flags and the menu of eligible investigations | Code | A routing row in the log |
| 4 | One planning call | Model, then code enforces the menu and budget | The chosen investigations, with reasons |
| 5 | Investigators run in parallel | Model loop with read-only tools, limits in code | One report and one fact ledger per run |
| 6 | Join, report check, follow-up check | Code | Log rows in menu order |
| 7 | Intervention plan and review loop | Model with fixed tools, code checks, a separate Reviewer | A plan or "No plan this week", plus verdicts |
| 8 | Pack assembly, steer and provenance check | Code builds the pack, model writes a short steer | A one-page draft pack |
| 9 | Run checker | Code | 14 pass or fail checks |
| 10 | Approvals | A named person | Decision rows |
| 11 | Decision Log chain | Code | An intact or broken chain |

## 1. Gates and data load

`python tower.py pack-v2 --week 26` starts the run. Before any model is called, `run_pack` in [core/pack_run.py](../core/pack_run.py) refuses the run if any of these fails:

- the week asked for is the week of the project's snapshot, and matches the `as_of_date` in the config;
- the Decision Log chain verifies;
- `load_data` passes. It checks every data file against the data dictionary. In week 26 it passed 28 of 28 files.

A refused run calls no model and writes no pack, approval or log row. These gates exist because an earlier four-week test found packs built on data that failed its own check (T41 findings F2 and F8, both fixed).

## 2. Triage

A new use-case idea is triaged by `triage.py` applying `rules/rules.json`. The tier (Green, Amber, Red or Not permitted) comes from the rules and the proposer's confirmed answers. The model does not set it, and free text in the idea cannot change it. The result is a register row, an A1 approval request for the use-case owner, and a log row. A Red idea needs a second approval (A2) before it can be used. In week 26 the driver triaged one idea and the rules placed it at Red. Triage is its own route, separate from the steering pack, but the pack reports what is waiting for a decision.

## 3. Route and flags

The request "Prepare this week's steering pack" is matched by `router_v2.py` against a fixed routing table (route R1). Matching is by fixed phrases, not by a model. Requests to approve, send or name individuals are refused here. Code then builds the week's flags from deterministic functions (for example, a function whose use is stalling, a benefit claim not yet verified, a condition overdue) and works out which investigations from the fixed menu are eligible.

## 4. The planning call

One model call chooses investigations from the eligible menu items and gives a one-line reason for each. Code then enforces the menu and the budget: anything not eligible is dropped, the first slot always goes to the top issue found by rule, and the model fills at most 3 more. In week 26 the plan had 4 runs and 0 choices were dropped (menu items M1 and M3 for Finance, M4 and M5 for UC-004). The budget is 4 Investigator runs per pack, 3 at once and 800,000 tokens per pack (`data/config_v2.json`).

## 5. Investigators

Each chosen investigation is an Investigator session: a model loop that plans which read-only tools to call, reads the results and ranks hypotheses, each with evidence for, evidence against and "what would settle it". Several run at once (most at once in week 26: 3). Three controls sit in code, not in the model:

- **Tools return suppressed aggregates.** Groups smaller than the minimum group size are not reported, and no tool returns a staff ID or a comment.
- **A fact ledger.** Every figure a tool returns gets an ID such as `F36`. The model cites IDs and writes `{F36}` in its text. Code puts the number in. The model is told never to type a number, and the report check in step 6 blocks a report that contains one the tools did not return.
- **Limits.** Steps, seconds and tokens per run are capped in code.

## 6. Join and check

Code checks each report (schema, facts cited exist, no stray numbers, wording as a possibility rather than a cause) and joins them. A run that fails shows as "Not available this week" and the pack is still built. Only the orchestrator writes to the Decision Log, after the parallel runs finish, in menu order. A follow-up check runs for any plan approved four weeks earlier. In week 26 none was due.

## 7. Plan and review loop

Change and Enablement drafts an intervention plan for the top issue from the evidence pack, theme counts and the reasons given for past decisions. The order is fixed:

1. `plan_check.py` runs deterministic checks on the draft.
2. The Reviewer, a separate model call in a separate context, lists unsupported claims and omitted counter-evidence and returns a verdict.
3. At most one revision and a second review.

The Reviewer cannot approve, edit or send. Code sets the recorded verdict from the findings (see [EVALUATION.md](EVALUATION.md), "How the reviewer verdict is recorded").

Week 26 shows the control working. Both plan attempts ran and the plan still failed the code check, so the plan stage ended `check_failed` and nothing was submitted. The pack says so in plain words. Line 70 of [run-data/weeks/packs/SP-0001.md](run-data/weeks/packs/SP-0001.md) reads:

```
No plan this week - the draft plan failed its checks and was not submitted.
```

In weeks 27, 28 and 29 the plan passed its code checks and was submitted for approval A3 as PLAN-0001, PLAN-0002 and PLAN-0003. In each of those three plan reviews the Reviewer model said fail on one advisory major finding, and the code rule recorded the verdict as pass, with the finding passed on as a comment ([EVALUATION.md](EVALUATION.md), section 6, and [run-data/reviewer_verdicts.csv](run-data/reviewer_verdicts.csv)). Each of those packs then lists "Approve or reject the Finance intervention plan" among its decisions, for example [SP-0002](run-data/weeks/packs/SP-0002.md). The README leads with the same decision, shown there from the saved whole-system check run.

## 8. Pack assembly, steer and provenance

`pack_v2.py` builds the pack from structured data. Code writes every figure and table. The only model text written at this stage is a short steer sentence. The Investigator statements on the page come from the reports checked in step 6, cut to a fixed length, with their figures inserted by code. The pack is capped at 1,100 words (the week 26 pack was 1,045). Then the provenance check traces every figure on the page back to the evidence: in week 26, 68 figures were checked and 0 were unmatched. The check is set membership against all the evidence numbers, not a per-figure match to its own source, and that is an open limit ([LIMITATIONS.md](LIMITATIONS.md)). The Reviewer then reviews the draft pack once, with at most one rewrite of the steer and a second review. In week 26 the pack review passed in one round.

## 9. The run checker

A separate script, `tests/check_steering_run_v2.py`, re-tests the finished run. Its expected answers were fixed before any run, from the design contract and the week 26 flags, so it cannot be tuned to what a run produced. Two checks were amended after the earlier four-week test (T41 finding F9): V2 now works out the base lines again from the data, and V11 looks only at approvals made in the run under check. It has 14 checks:

| Check | What it tests |
|---|---|
| V1 | Routed to R1, word for word, and logged as Routing |
| V2 | The base figures appear on the page |
| V3 | Slot 1 is M1 for Finance, chosen by rule |
| V4 | At most 4 Investigator runs, at most 3 chosen by the model, each an eligible menu item |
| V5 | At least two Investigators overlapped |
| V6 | Every unusable run says "Not available this week" and the pack was still built |
| V7 | Every figure traced to the evidence |
| V8 | Reviewer rounds are 1 or 2, and the verdict is reported as measured |
| V9 | Wording: no "worked", no pass badge, no citation on the page |
| V10 | Pack tokens within budget, and every run has tokens and seconds |
| V11 | Nobody approved anything in this run |
| V12 | Fixed files unchanged |
| V13 | The Decision Log chain verifies and `load_data` passes |
| V14 | Replaying the pack from the saved record gives an equal pack |

Week 26 passed 14 of 14. Weeks 27, 28 and 29 passed 13 of 14, failing only V12, which fails by construction on a continuous project whose weekly data changes (see [LIMITATIONS.md](LIMITATIONS.md)). A failed check is recorded as failed.

## 10. Approvals A1 to A5

Only a named person can approve, by running `decide` in their own terminal. Agent instructions forbid it, and the code refuses unless:

- the approval is still pending;
- the approver's name matches the person named for that role in the config;
- the approver is not the person who proposed the item;
- a reason is given, of at least 4 different words in the approver's own words.

| Point | Decision | Approver | Tier |
|---|---|---|---|
| A1 | Approve a new use case | Use-case owner | 2 |
| A2 | Approve a Red use case | Data Protection Officer in the code today | 1 |
| A3 | Approve an intervention plan | Programme lead | 2 |
| A4 | Sign off a message to staff | Function lead | 2 |
| A5 | Approve the weekly pack | Programme lead | 3 |

The tier column is `TIER_OF` in [core/pack_v2.py](../core/pack_v2.py), and each decision in the pack carries its tier. The design ([design-spec.md](../design-spec.md), Section 6.3) sets how tiers are presented: tier 1 is never batched, and tier 3 is batched in the weekly pack. The decision code covers A1 to A5. A6 to A8 are defined in the register and in the schema but their decision code is not built (see [LIMITATIONS.md](LIMITATIONS.md)).

A5 has an extra step against rubber-stamping. The approver must check one figure in the pack against its source and type it with `--checked`. If it does not match, the code refuses the approval. In week 26 the A5 approval went through (exit 0). In week 27 the gate asked for the verified net hours, the scripted approver typed the Finance weekly active rate instead, and the code refused the approval (exit 1). The script retried that same week 27 approval (APR-0005) in weeks 28 and 29 and was refused both times. Each refusal was recorded.

## 11. The Decision Log hash chain

`data/decision_log.csv` is append-only. Each row stores a SHA-256 fingerprint of itself plus the fingerprint of the row before. The first row uses 64 zeros as its previous fingerprint. `python tower.py log verify` recalculates the chain and names the first broken row. Every write is checked first, and nothing is written if the existing log fails verification.

In the four weekly runs the chain was verified at the end of each week and held every time: 15 rows after week 26, then 30, 47 and 62 rows after weeks 27, 28 and 29. The chain shows that history was not quietly changed. It does not show who typed a name. See [GOVERNANCE.md](GOVERNANCE.md), section 2.

## One real line from a run

Every pack run prints a per-role run record at the end. This is a run record, not a JSON Lines trace event. Each run also writes a trace file with one event per model or tool call (design spec, section 7.3), for example `dashboard/run_capture/runs/RUN-71e68ef2d98d/trace.jsonl`. The line below is quoted exactly from `run-data/weeks/week_26_console.txt`, with its header line above it.

```
role                               run              status         steps        in      out     secs   max s
investigator_1                     RUN-c30fca7827c2 complete           6    22,354      721  192.187    3600
```

| Field | Meaning |
|---|---|
| `role` | Which part ran. Here the first Investigator slot of the pack |
| `run` | The run ID. The pack run itself was `RUN-703e843e7a92`, and this is one of the 9 role runs it launched |
| `status` | How the run ended. `complete` means it returned a report |
| `steps` | Model and tool steps in its loop. 6 here, against a pack total of 30 |
| `in`, `out` | Estimated tokens in and out. Estimated as characters divided by 4, not API usage |
| `secs` | How long the sub-agent took to answer, in seconds |
| `max s` | The seconds limit in force for that run, enforced in code. In these agent-session runs it was 3,600, because the scratch copy of `data/config_v2.json` was edited to raise `max_seconds` for every agent, as sub-agents answer slower than a model API (`config_edit` in `tests/system_check.py`; the run checker allows `max_seconds` to differ). `data/config_v2.json` as shipped sets 240 for an Investigator run |

After the nine role rows, the same file reports the pack total: 146,292 estimated tokens against a limit of 800,000 (18.3% used).

## Sequence diagram: one pack run

Stage order follows `run_pack` in [core/pack_run.py](../core/pack_run.py). The same flow appears in [diagrams.md](diagrams.md) as Diagram 3. This version adds the run checker and the numbers from week 26.

```mermaid
sequenceDiagram
    participant PL as Programme lead
    participant CS as Chief of Staff code
    participant M as Model
    participant IV as Investigators
    participant CE as Change and Enablement
    participant RV as Reviewer
    participant CK as Run checker
    participant LG as Decision Log
    PL->>CS: pack-v2 for the week
    CS->>CS: Gates - week, log chain, data check
    CS->>LG: Log the route
    CS->>CS: Flags and eligible menu items
    CS->>M: Planning call - choose from menu
    M-->>CS: Menu IDs with reasons
    CS->>CS: Enforce menu and budget
    par Investigator slots
        CS->>IV: Run 1
    and
        CS->>IV: Run 2
    and
        CS->>IV: Run 3
    end
    IV-->>CS: Reports and fact ledgers
    CS->>CS: Check and join reports in code
    CS->>LG: Log rows in menu order
    CS->>CE: Draft plan for the top issue
    CE->>CE: Plan check in code
    CE->>RV: Draft plan
    RV-->>CE: Findings, code sets verdict
    CS->>M: Steer call - one short sentence
    M-->>CS: Steer
    CS->>CS: Provenance check on every figure
    CS->>RV: Review the pack draft
    RV-->>CS: Findings, code sets verdict
    CS->>PL: Pack and A5 card
    PL->>CK: Re-test the run - 14 checks
    CK-->>PL: Pass or fail per check
    PL->>LG: decide with name, reason, checked figure
    PL->>LG: log verify - chain intact
```

The diagram shows three slots. In week 26 the plan had 4 runs (the first set by rule), and the run record shows no more than 3 active at once.

## Where each piece lives

| Piece | File |
|---|---|
| Pack run and stage order | [core/pack_run.py](../core/pack_run.py) |
| Pack assembly and tiers | [core/pack_v2.py](../core/pack_v2.py) |
| Reviewer verdict rule | [core/reviewer.py](../core/reviewer.py) |
| Approvals | [core/approvals.py](../core/approvals.py) |
| Decision Log and hash chain | [core/decision_log.py](../core/decision_log.py) |
| Run checker | [tests/check_steering_run_v2.py](../tests/check_steering_run_v2.py) |
| Design specification | [design-spec.md](../design-spec.md) and [RUNTIME.md](../RUNTIME.md) |
