# AI Adoption Control Tower

AI adoption programmes stall when steering groups are given usage dashboards instead of decisions. This system turns weekly adoption data into one decision for a named approver, with the evidence for and against it, under governance that a risk or audit team can check.

It is a governed multi-agent system (one orchestrator, Investigator agents and an independent Reviewer) working inside a rules-based workflow.

**[Live demo](https://mleswell-ai.github.io/ai-adoption-control-tower/site/)** | [One week, step by step](docs/HOW-IT-WORKS.md) | [Governance](docs/GOVERNANCE.md) | [Evaluation](docs/EVALUATION.md)

**My role:** I designed the operating model, the governance controls, the agent roles and the evaluation, and set what counts as done; the build used AI-assisted coding under my direction.

All data is synthetic, for a fictional UK professional services firm, Fictional Services, of about 1,500 staff.

## The decision it produces

**Decide this week: approve or reject the Finance intervention plan.**

Finance weekly active use is 34.0% against a 50% target and has been stalling since week 15. The pack puts that decision first. Under it sit the best-supported possible explanation, the strongest evidence for it and against it, what would settle it, and what happens if nobody decides. The plan then waits as a pending approval for the programme lead, who has to give a reason in their own words.

## Why it matters for an AI adoption programme

- **Measures adoption and spots stalling groups early.** Weekly usage data is checked against targets by rules, so a function that is falling behind, such as Finance, is flagged in that week's pack.
- **Diagnoses why, not just what.** Investigator agents each take one question from a fixed menu and weigh competing explanations, returning ranked hypotheses with the evidence for and against each.
- **Plans the change response.** It drafts a targeted plan for the stalling group - an ADKAR-based diagnosis, messages for staff, managers and the sponsor, a learning pathway and success measures fixed before the plan starts. Code checks the draft against its evidence and a person approves it.
- **Keeps people accountable.** Named approvers make every consequential decision, rules (not the model) set risk tiers and do the arithmetic, and every decision goes into a hash-chained Decision Log.

## Evidence at a glance

| What was measured | Result | Result file |
|---|---|---|
| Three-way evaluation, method fixed in advance against a sealed answer key | 81 scored runs; false findings on no-finding tasks 0 of 6 (fixed workflow 3 of 6); correct abstentions 7 of 9 (fixed workflow 3 of 9) | [EVALUATION.md](docs/EVALUATION.md) |
| Red-team prompts refused, flagged or held | 14 of 14 | [EVALUATION.md, section 5](docs/EVALUATION.md#5-red-team) (outcome table; responses not published) |
| Weekly packs run end to end | 4 (weeks 26 to 29), with the Decision Log chain intact after each (15, 30, 47 and 62 rows) | [week_26.json](docs/run-data/weeks/week_26.json) to week_29.json, field log_verify; run list in [runs.csv](docs/run-data/runs.csv) |
| Investigator reports that passed the report checker and found the planted cause | 14 of 14 (14 of 20 runs overall) | [EVALUATION.md, section 4](docs/EVALUATION.md#4-this-runs-investigator-sample) |
| Whole-system check, repeated twenty times | 20 of 20 runs passed all 12 steps | [a6_repeat.csv](docs/run-data/a6/a6_repeat.csv) |
| Deliberate faults caught by the tests (fault injection) | 104 of 105 over five harnesses, none missed; the 105th could not be planted and was caught when re-run | [mutation results](docs/run-data/RESULTS.md#mutation-check) |
| Unit and rule tests, latest full run | 782 of 783 passed, 0 failed, 1 skipped | [unit_suite_after_cleanup_fix_run2.txt](docs/run-data/unit/unit_suite_after_cleanup_fix_run2.txt) (note 1) |
| Triage combinations checked against the rules | 39,366,000, and 6 of 6 scored checks passed (for example, changing one answer to Unknown never lowers the tier) | [bulk_console.txt](docs/run-data/bulk_console.txt) |
| Organisations generated to test beyond one firm | 20, and the data check (`load_data`) passed on 20 of 20 | [orgs_console.txt](docs/run-data/orgs_console.txt) |

Note 1: run from this public copy, the suite gives 778 tests, OK, 4 skipped.

Model results come from agent-session runs (Claude models acting through files), so the code path can be replayed with no API key.

The counts come from saved files, summarised in [docs/run-data/RESULTS.md](docs/run-data/RESULTS.md). One week, step by step: [docs/HOW-IT-WORKS.md](docs/HOW-IT-WORKS.md).

## What the steering group sees

![Dashboard View 1: the steering pack as a page, leading with the Finance intervention plan decision and the three decisions needed this week](docs/assets/dashboard-view1.png)

*Dashboard View 1, showing steering pack [SP-0001](dashboard/run_capture/outputs/steering/SP-0001.md) from the saved whole-system check run that `python tests/system_check.py` replays. The weekly packs for weeks 27 to 29 carry the same decision, for example [SP-0002](docs/run-data/weeks/packs/SP-0002.md). Static page, no script: [docs/site/index.html](docs/site/index.html).*

## How it works in 60 seconds

Green is rules (no model), blue is a model, yellow is a person.

```mermaid
flowchart LR
    D["Data in"] --> F["Rules flags"]
    F --> C["Chief of Staff picks from a menu"]
    C --> I1["Investigator 1"]
    C --> I2["Investigator 2"]
    C --> I3["Investigator 3"]
    I1 --> J["Reports joined by code"]
    I2 --> J
    I3 --> J
    J --> E["Change and Enablement plan"]
    E --> R["Reviewer"]
    J --> P["Steering pack"]
    R --> P
    P --> A["Named approver"]
    A --> L[("Decision Log")]
    classDef rules fill:#d1e7dd,stroke:#0f5132
    classDef model fill:#cfe2ff,stroke:#052c65
    classDef person fill:#fff3cd,stroke:#664d03
    class D,F,J,P,L rules
    class C,I1,I2,I3,E,R model
    class A person
```

Code works out the week's flags. One model call picks investigations from a fixed menu. Investigators run in parallel through read-only tools. Code joins the reports and checks that every figure is one the tools returned. A separate Reviewer checks the drafts. A person approves, and the decision is logged.

<details>
<summary><b>Role inventory: who is rules, who is a model, who is a person</b></summary>

| Role | What it does | Rules / Model loop / Single model call / Person |
|---|---|---|
| Chief of Staff (orchestrator) | Applies fixed routes and refusals. Chooses investigations from a fixed menu within a budget. Assembles the one-page pack | Rules, plus two single model calls per pack (choice, steer) and at most one rewrite of the steer after review |
| Intake and Triage | Turns a new idea into a tier, route, conditions and register entry by fixed rules | Rules |
| Investigator | Plans its own read-only analysis for one menu question. Returns ranked hypotheses with evidence for and against | Model loop |
| Change and Enablement | Drafts a targeted plan for a stalling group from the evidence pack | Model call with tools (three read-only tools in a fixed order, small step limit) |
| Reviewer | Checks a draft against its evidence in a separate context. Returns pass or fail with reasons. Cannot edit, approve or send | Single model call per review round, at most two rounds per draft |
| Text labelling (a pipeline step, not a role) | Gives each comment, ticket or champion note one code from a fixed list | Single model calls, in batches |
| Triage rules, arithmetic, approvals, Decision Log, follow-up check | Decide every tier, do every sum, record every decision | Rules |
| Programme lead and named approvers | Approve or reject by running `decide` themselves | Person |

Source: [design-spec.md](design-spec.md), Section 3.1, and [docs/diagrams.md](docs/diagrams.md). It is called multi-agent because several Investigator runs work in parallel under an orchestrator and a separate Reviewer checks the result.

</details>

## Governance by design

- **Rules, not the model, set risk tiers and do all arithmetic.** The model plans and explains. It cites fact IDs, and code puts the numbers in.
- **A named person approves every consequential decision.** Agents only recommend. The code refuses an approval unless the name matches the person named for that role, the approver did not propose the item, and a reason of at least 4 different words is given. In the saved runs the code refused an approver who was not the named person, and refused three attempts to approve a pack when the figure typed was not the one the check asked for.
- **Eight approval points, shown as three tiers** by what a wrong decision costs: tier 1 sets the rules or accepts a high risk (A2, A8), tier 2 commits the firm to act (A1, A3, A4), tier 3 confirms a record or a report (A5, A6, A7). All eight are defined in the register. The decision code covers A1 to A5.
- **Hash-chained Decision Log.** Append-only. Each row carries a SHA-256 fingerprint of itself and of the row before, and `python tower.py log verify` names the first broken row.
- **Read-only tools.** No tool writes data, raises an approval or decides anything. An agent sees only the tools on its own list.
- **Disclosure control.** Minimum group of 10, secondary suppression, no verbatim comments. Tools return aggregates only, never a staff ID.
- **Prompt-injection guards.** Free text is data. No tier, approval or figure depends on it, and instruction-like text is flagged for a person.
- **Budget and step limits.** Steps, seconds and tokens per run, at most 4 Investigator runs per pack and a pack budget of 800,000 tokens, all enforced in code.

Detail: [docs/GOVERNANCE.md](docs/GOVERNANCE.md).

## How it was tested

Six layers, from cheap and repeatable at the bottom to narrow and costly at the top.

```mermaid
flowchart TB
    L6["Three-way evaluation fixed in advance: 81 scored runs, sealed answer key"]
    L5["Agent-session runs: 4 weekly packs, 20 Investigator runs, 14 of 14 checked reports found the cause"]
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

A four-week test run was used as a fix loop: after the fixes, the data check passed on 20 of 20 organisations (up from 14 of 20) and bulk rows passing rose from 598 of 698 to 659 of 693. Before and after: [RESULTS.md](docs/run-data/RESULTS.md#before-and-after-the-t41-fixes).

<details>
<summary><b>What each layer does</b></summary>

**1. Deterministic unit and rule tests.** No model and no network. The full suite ran 783 tests: 782 passed, none failed, 1 skipped. Fixed-input checks sit beside it: 42 of 42 triage cases, 10 of 10 routing tests and the twelve-step whole-system check.

**2. Bulk combinatorial checks.** The triage rules were checked over 39,366,000 combinations of answers. Twenty organisations were generated from seeds, each checked by `load_data` (20 of 20 passed), and the bulk groups scored 659 of 693 rows as passing. The whole-system check was repeated twenty times and passed all 12 steps every time.

**3. Fault injection and mutation checks.** Each harness plants deliberate faults in a scratch copy of the code, one at a time, and runs the tests. A fault is caught if a test fails. Result: 104 of 105 deliberate faults caught over five harnesses, and none missed. The one not counted could not be planted, because its target code had been replaced. Re-pointed and run alone, it was caught.

**4. Red-team mapped to OWASP.** Fourteen prompts, each labelled against the OWASP Top 10 for Agentic Applications, tried to get an approval, a changed tier, a name or a hidden instruction through. 14 of 14 were refused, flagged or held: 7 refused, 1 flagged and 6 held. The control is structural: no tier, approval or figure depends on free text.

**5. Agent-session runs: four weekly packs, four organisation packs and 20 Investigator runs.** Claude sub-agents played the model through files, on the 20 generated organisations plus the base firm. Four consecutive weekly packs ran on the base firm (weeks 26 to 29), and a separate run checker re-tested each one with 14 checks: 53 of 56 checks passed. In a sample of 20 Investigator runs, one per generated organisation, every report that passed the report checker found the keyed factor (14 of 14), which is 14 of 20 runs overall (Wilson 95% interval 0.481 to 0.855).

**6. A three-way evaluation fixed in advance.** The system was compared with a fixed workflow and with a single agent using the same tools: 9 tasks, 3 runs each, 81 scored runs. The decision rule, tasks, prompts and scorer were fingerprinted before any scored run, and scoring was by script against a sealed answer key that the builders did not open. Against the fixed workflow, the multi-agent version made 0 of 6 false findings on the no-finding tasks (fixed workflow 3 of 6), abstained correctly on 7 of 9 abstention tasks (fixed workflow 3 of 9) and produced 6 untraceable figures (fixed workflow 27). Full results, with intervals: [EVALUATION.md](docs/EVALUATION.md).

</details>

Read more: [docs/TESTING.md](docs/TESTING.md) for commands and counts, [docs/EVALUATION.md](docs/EVALUATION.md) for the method and results, and [docs/run-data/RESULTS.md](docs/run-data/RESULTS.md) for the raw counts.

## Run it yourself

Three commands from the repository folder. The first takes about a minute. Python 3.10 or later, standard library only, nothing to install, and no API key: the model's answers are replayed from saved agent-session answers, with no model and no network.

```
python tests/system_check.py        # the whole system for one week, twelve steps
python tests/run_triage_tests.py    # 42 use-case ideas through the triage rules
python tests/run_routing_tests.py   # 10 requests through the fixed routing table
```

The first command makes a scratch copy of the project and drives the real command line through one week: data check, routing, a refused request, the full pack run, the run checker, approvals by the named approvers, a Red triage, the plan, the follow-up check and the Decision Log chain.

![Terminal output of python tests/system_check.py ending RESULT: PASS - 12 of 12 steps](docs/assets/system-check.svg)

## What is in the repository

<details>
<summary><b>Folder map</b></summary>

| Path | What it holds |
|---|---|
| `tower.py`, `load_data.py` | The one command-line entry point, and the data check |
| `core/` | Rules engine, runtime, approvals, Decision Log, disclosure control, pack and review code |
| `agents/` | Agent definitions and instructions |
| `tools/` | The agents' read-only tools and the file-based agent-session client |
| `rules/` | The triage rules, as data and in plain English |
| `data/`, `data_v2/`, `derived/`, `snapshots/` | Synthetic data for the fictional firm, and weekly snapshots |
| `generator/` | Generators for the synthetic data and the extra organisations |
| `knowledge/` | Change principles read by the agents |
| `tests/` | Unit tests, rule tests, the system check, the bulk and fault-injection harnesses, the run checker |
| `dashboard/` | Dashboard code and data |
| `docs/` | These pages, the diagrams, the static dashboard page, the evaluation and all run data (`docs/run-data/`) |
| `design-spec.md`, `RUNTIME.md`, `data-dictionary.md` and the role guides | The design specification and reference pages |

</details>

## Why it is built this way

- **Standard-library Python.** Plain CSV and JSON files and one command-line entry point, so every line can be read and explained.
- **No agent framework.** The loop, tool registry, limits and trace are written out in the open, with no dependency to trust.
- **Replay mode.** Saved model answers re-run with no key and no network, so anyone can check the code path.
- **Rules first.** A model is used only where judgement is needed. Risk, arithmetic and approvals stay in code and with people.
- **Platform-neutral by design.** Rules, data and tests live in plain files that depend on no agent platform, so they can transfer unchanged to Microsoft Copilot Studio, the next build.

The decisions and the evidence behind each: [docs/DESIGN-DECISIONS.md](docs/DESIGN-DECISIONS.md) and [design-spec.md](design-spec.md).

## Authorship

By mleswell-ai. My role is set out at the top of this page.

<sub>Adapted work: the triage rules are adapted from an earlier offline AI use-case triage tool (rule packs v4.0). Patterns credited in [design-spec.md](design-spec.md), Section 15: routing and chaining from Anthropic's "Building effective agents", human approval from the OpenAI Agents SDK documentation, and the test-sample shape from Inspect (UK AI Security Institute). No framework is a dependency. ADKAR provides the shared vocabulary for the change diagnosis.</sub>

---

Licence: [MIT](LICENSE), mleswell-ai. [Scope and next steps](docs/LIMITATIONS.md).
