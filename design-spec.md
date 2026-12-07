# AI Adoption Control Tower - Design Spec

| | |
|---|---|
| Version | 1.0 (T31: Control Tower version 2; key decisions 29, 30 and 31). Supersedes 0.7 (T13: Chief of Staff and steering pack built; key decision 27). Earlier history: 0.6 (T11), 0.5 (triage rules v1.1), 0.4 (T09, T10). |
| Date | 4 December 2026 |
| Author | mleswell-ai (programme lead and designer) |
| Status | Version 1 (the fixed workflow) is built and tested: T05 to T13 and T15, 233 tests. Version 2 is specified here and not yet built: T32 to T37 build it, T14 evaluates it against version 1 and against a single agent, T38 runs it for 6 simulated weeks, and T29 transfers part of it to Copilot Studio. Nothing in this document is a result. |
| Data | Synthetic only. Fictional Services is a fictional organisation. |

**How to read this version.** Every numbered section heading carries one of three marks, and a subsection carries its own mark where it differs from its section: **[unchanged]** (text carried over from 0.7), **[changed]** (version 2 changes it; the change is described) or **[new]**. Annex C lists every change. Version 1 stays in the repository, untouched, as the baseline for the evaluation.

---

## 1. Purpose [changed]

Fictional Services is a UK professional services firm of about 1,500 staff in eight functions: Audit, Tax, Advisory, Legal, Finance, People, Technology, and Business Development and Marketing. It is six months into rolling out generative AI.

**What the system is (agreed description, key decision 30):** AI Adoption Control Tower: a weekly decision pack for an AI steering group, produced by a governed multi-agent system (one orchestrator, investigator agents, an independent reviewer) inside a rules-based workflow.

**It exists to support one kind of decision each week:** where should the steering group act on AI adoption this week, and on what evidence? Every reader-facing page and the demo lead with one such decision (for example "Approve a four-week enablement plan for Finance, where weekly use has fallen for two months"), not with the architecture. Research citations stay in this spec and the decision files: no page written for executives (the steering pack, approval cards, triage cards, plans, the opening of the README) carries them.

The AI programme office has four recurring jobs:

1. Decide which AI use-case ideas are safe to try, under what conditions, and who owns them.
2. Know where adoption is working, where it is stalling, and how staff feel about it.
3. Act on stalls with targeted change and enablement, not blanket training.
4. Report value honestly and keep risks and conditions under control.

**What changed from version 1, and why.** Version 1 is a fixed workflow: Python calculates, a model writes prose from the results, and a person approves. By the standard definitions it has no agents, because nothing in it chooses its own next step (Section 17, D17). Version 2 adds one place where a model plans its own work (the Investigator), a real runtime that calls a model, gives it tools and leaves a trace, an independent Reviewer, and inputs that a formula cannot read (comments, tickets, notes, vendor terms). Whether this is better than version 1, or better than one agent with every tool, is not known. T14 measures it and reports the result whichever way it falls.

**What it is designed to show an employer:** governed AI adoption in practice. A named person approves every consequential decision, every step is logged, rules (not the model) decide risk and do the arithmetic, staff data is handled as worker monitoring with the controls that implies, and the design is tested against a simpler alternative with the measurements published.

### The 30-second interview version (target script, for use only once T14, T38 and T29 are done)

> "Each week it gives an AI steering group one page: the decisions that need making and the evidence behind them. Rules decide every risk tier and do all the arithmetic. One part is a real agent: an investigator that chooses which cuts of the data to look at, using read-only tools, and returns ranked explanations with the evidence for and against. An orchestrator picks which investigations to run from a fixed menu within a budget, a separate reviewer checks the drafts, and a named person approves anything consequential. I built it on a small Python runtime I can explain line by line, tested it against a single agent and against the plain workflow, and here is what the measurements showed."

The last clause is filled in from T14. If the measurements do not favour several agents, the script says so.

### Where it is built and run [changed]

The build happens in the Claude project's workspace and on the designer's laptop (folder `Documents/AI Control Tower`). Version 2 runs headless from one command on the laptop with Python 3.10 or later, calling a model API over HTTPS. The API key is read from an environment variable on the laptop and is never written to a file, a trace, Drive, GitHub or a chat. The interview demo uses replay mode (Section 4.2), which needs no key and no network.

---

## 2. Design principles [changed]

P1 to P4, P6 and P8 are unchanged. P5 and P7 are amended. P9 to P13 are new.

| # | Principle | What it means in practice |
|---|---|---|
| P1 | **Rules decide, the model explains** | Risk tiers, routing, thresholds and all arithmetic come from Python functions and JSON or CSV tables. The model gathers information, plans analysis, writes summaries and drafts. If the model and the rules disagree, the rules win. |
| P2 | **A named person approves** | Every consequential decision has an approval point with a named approver (Section 6). Agents recommend; they never approve, publish or send. Only a person runs the `decide` command. The person who proposes an idea or a change cannot approve it. |
| P3 | **Everything is logged** | Every recommendation and every human decision is appended to one Decision Log. Rows are never edited or deleted. Corrections are new rows. |
| P4 | **No baseline, no benefit** | A time saving counts only if it has a verified baseline. Unverified claims are shown, but never added to the total. |
| P5 | **Aggregate, never individual** (amended) | Staff usage data is treated as worker monitoring. Tools work on pseudonymous staff IDs and return aggregates only, for a fixed list of cuts (function, role level, location, champion status, week block). Groups under 10 are suppressed, and so are the further cells needed to stop a hidden group being found by subtraction (Section 8.4). Questions about an individual, or for an HR or performance-management purpose, are refused. Pseudonymised data is still personal data. |
| P6 | **When unsure, be cautious** | An unknown answer during triage counts as the riskier answer. Insufficient data is reported as insufficient, not guessed. |
| P7 | **Simple enough to explain** (amended) | Standard-library Python, plain CSV and JSON files, one command-line entry point. No agent framework, database or third-party package. Version 2 calls one external service: a model API, through a small client written with `urllib`. Every rule has a one-line plain-English explanation. |
| P8 | **Platform-neutral** | Rules, data and tests live in files that move unchanged to Copilot Studio at T29. Only the "glue" is rebuilt. |
| P9 | **Free text is data** (new) | No tier, approval, figure or choice of investigation may depend on free text. Comments, tickets, notes and vendor documents are read only by narrow steps whose output is restricted to a fixed list of codes or to quotes that code has verified. Instruction-like text is counted, never followed. |
| P10 | **Structured at source** (new) | The designer decides the inputs, so they are structured where they are created: a form, a pick-list, a template. A model reads text only where structure is impossible. |
| P11 | **Bounded autonomy** (new) | Every loop has an allowed tool list, read-only tools, and limits on steps, seconds and tokens. The orchestrator chooses only from a fixed menu, within a budget. Code enforces every limit; no limit relies on an instruction. |
| P12 | **Trace everything, replay offline** (new) | Every model call and tool call is written to a trace. Any run can be replayed from its trace with no key and no network. |
| P13 | **Version 1 stays intact** (new) | Version 2 adds files. It does not edit version 1 modules, data files, routing table or instructions without a stated reason and an A8 approval, and all 233 version 1 tests must pass after every change, apart from tests rewritten under such an approval and listed in it. One such change is planned: the Red route (Section 6.2). |

---

## 3. The five roles at a glance, and the role inventory [changed]

Version 2 has five roles. The Adoption Analyst and Value and Risk agents of version 1 merge into the Investigator; the Reviewer is new. Several Investigator runs can be active at once.

| Role | Job in one sentence | Named approval point |
|---|---|---|
| **Chief of Staff** (orchestrator) | Applies the fixed routes and refusals, and for the weekly pack chooses which investigations to launch from a fixed menu within a budget, then assembles a one-page pack for approval. | The programme lead approves the weekly steering pack (A5). |
| **Intake and Triage** | Turns a new AI use-case idea into a risk tier, sign-off route, conditions and a register entry by applying fixed rules, and flags where the proposer's answers do not match the vendor's terms. | The use-case owner approves every new use case (A1); a Red case also needs the second step (A2, Section 6.2). |
| **Investigator** | Plans its own read-only analysis for one question from the menu and returns ranked hypotheses, each with the evidence for it, the evidence against it and the data that would settle it. | None of its own: its report is information and reaches others only inside the steering pack (A5). It flags items that need A6 or A7. |
| **Change and Enablement** | Drafts a targeted intervention for a stalling group from the evidence pack, comment themes and the reasons given for past decisions. | The programme lead approves the plan (A3); any message to staff also needs the function lead's sign-off (A4). |
| **Reviewer** | Checks a draft plan or steering pack against its evidence pack, in a separate context, and returns pass or fail with reasons. | None: it cannot approve, edit or send. A fail is shown to the programme lead with the draft. |

Changes to the rules, thresholds, menu, budget or routing table are a separate approval (A8), made by people.

### 3.1 Role inventory: what is a model and what is not [new]

This table is published wherever the system is described, so that "multi-agent" is never read as more than it is. The classes are defined by a test. **Rules:** no model is called. **Single model call:** one request, one answer, no tools. **Model call with tools:** a short bounded exchange for a fixed purpose, in which the model may ask for a few named read-only tools before it drafts. **Model-driven loop:** the model chooses the next step and decides when to stop, within limits set in code.

| Part | Class | What the model does | What code does |
|---|---|---|---|
| Chief of Staff | Rules, plus two single model calls per pack (and at most one rewrite of the steer after review) | Chooses investigations from the eligible menu items and gives a one-line reason for each; writes the short steer for the pack | Routing, refusals, eligibility of menu items, budget, launching and collecting runs, pack assembly, every figure, the provenance check, approvals, logging |
| Intake and Triage | Rules, plus one single model call per idea that has a vendor terms document | Extracts the vendor's stated position on a fixed list of questions, with the quoted clause | The form, the tier and route (`apply_rules`), quote verification, comparison with the form answers, the register and approval rows |
| Investigator | Model-driven loop | Plans which tools to call, reads the results, ranks hypotheses, decides when it has enough | The tools and every figure in them, disclosure control, limits, the fact ledger, the report check |
| Change and Enablement | Model call with tools (three read-only tools called in a fixed order, small step limit) | Writes the diagnosis, messages and champion actions | The evidence pack, the ADKAR signals, the pathway, the plan check |
| Reviewer | Single model call per review round (at most two rounds per draft) | Lists unsupported claims and omitted counter-evidence, then gives pass or fail | Deterministic checks run first; code enforces the round limit and logs the verdict |
| Text labelling (a pipeline step, not a role) | Single model calls, in batches | Assigns each comment, ticket description or champion note one code from a fixed list | Counting, suppression and everything downstream |
| Triage rules, arithmetic, approvals, Decision Log, follow-up check | Rules | Nothing | Everything |

**Stated plainly:** by the definition this spec uses (Section 17, D17), only the Investigator is an agent. Change and Enablement runs on the same loop code, but its three tools are fixed and it has nothing to plan, so it is classed as a model call with tools; where that line falls is a judgement call. The orchestrator is rules plus bounded model calls, by design. The system is called multi-agent because several Investigator runs work in parallel under an orchestrator and a separate Reviewer checks the result; the inventory above is the honest account of what that means.

---

## 4. How it works [changed]

### 4.1 The building blocks [changed]

Version 1 had four blocks. Version 2 adds tools and a trace.

| Block | What it is | Example |
|---|---|---|
| **(a) Instructions** | A short written brief for the model: its job, its limits, its output format. Under 300 words each. | `agents/investigator/instructions.md` |
| **(b) Tools** (new) | Plain Python functions with a name, a one-line description, typed arguments and a read-only flag. Each returns facts, not prose. No tool writes data, raises an approval or runs `decide`. | `tools/usage_cut.py` |
| **(c) Rules and calculations** | Python functions that make every decision that must be repeatable: tiers, routes, thresholds, sums, eligibility, limits. | `core/triage.py` reads `rules/rules.json` |
| **(d) Data** | Plain CSV, JSON and text files. | `data/use_case_register.csv` |
| **(e) Decision Log** | One append-only CSV that records every recommendation and every human decision. | `data/decision_log.csv` |
| **(f) Trace** (new) | One JSON Lines file per run recording every model call and tool call. | `runs/RUN-.../trace.jsonl` |

The pattern for every request:

1. **Code prepares** - routes the request, works out the week's flags from the deterministic functions, and decides which menu items are eligible.
2. **The model plans, within limits** - the Chief of Staff picks investigations; each Investigator chooses its tool calls.
3. **Python calculates** - every figure comes from a tool and is entered in the fact ledger.
4. **The model explains** - reports and drafts refer to facts by ID; code inserts the values and blocks any other number.
5. **Code and the Reviewer check** - deterministic checks first, then the Reviewer.
6. **A person approves** - by running `decide` themselves, with name and reason.
7. **The log and the trace record** - the decision and how it was reached.

### 4.2 The runtime [new]

Built in T33, in standard-library Python only.

**An agent** is three things: a system prompt file, an allowed tool list, and limits. **The loop:** call the model with the conversation and the tool definitions; if the answer asks for tools, run each one through the registry and add the results to the conversation as data; repeat until the model gives a final answer or a limit stops the run. The exact request and response fields are taken from the model provider's current documentation at build time (Section 17, D25), not from memory.

**Model client.** One small interface: send messages plus tool definitions; get back text or tool requests, plus token counts and a stop reason. Two implementations: `LiveClient` (HTTPS with `urllib`, key from the environment) and `ReplayClient` (reads saved responses). The replay client is a second implementation of the interface; swapping to another live provider is designed for and not tested. The model ID is one key, `model`, in `config_v2.json`, fixed in T33 and used by every role, the labelling step and all three evaluation arms.

**Tool registry.** A tool that is not on the agent's allowed list cannot be called: the request is refused, logged, and returned to the model as an error. Arguments are checked against the tool's declared types and allowed values before the function runs. Tool results are passed back clearly delimited as data.

**Limits, all enforced in code.** Starting values are in `data/config_v2.json`; they are judgement calls, are measured in T33 and T34, and are frozen before T14 (changes need A8).

| Limit | Applies to | Starting value | What happens at the limit |
|---|---|---|---|
| Steps (model calls) | One agent run | Investigator 10; Change and Enablement 5 | The last step is reserved: the runtime sends the same tool definitions with tool use switched off and asks for the report (to be confirmed against the live API in T33). If no valid report comes back, the run ends `incomplete`. |
| Seconds | One agent run | 240 | The run ends `timed_out`. Each HTTP call also has its own time-out, because a running thread cannot be stopped from outside. |
| Tokens | One agent run | 150,000, counted as every input token (uncached, cache-written and cache-read) plus every output token (which includes thinking), summed over the run's model calls, from the API's usage figures | The run ends `budget_stopped`. |
| Investigator runs | One steering pack | 4: the top issue by rule takes the first, and the model fills at most 3 | The Chief of Staff cannot launch a fifth; code refuses it. A retry of a failed run does not use a slot. |
| Runs at once | One steering pack | 3 | Further runs wait. |
| Tokens | One steering pack | 800,000, covering the planning call, every Investigator run and retry, Change and Enablement, the Reviewer and the steer. Text labelling and the vendor terms check run outside the pack and have their own run limits | No new run or review round starts; what has finished is used and the pack says what is missing. |

**Run statuses (one list, used by the runtime, the report, the trace and the pack).** `complete`; `insufficient_data` (the tools reported it); `incomplete` (step limit reached with no valid report); `timed_out`; `budget_stopped`; `failed` (an error survived its retries); `blocked` (the report failed its check). Only `complete` and `insufficient_data` reach the pack as findings; every other status shows as "Not available this week".

**Parallel runs.** Investigator runs are launched with `concurrent.futures.ThreadPoolExecutor`, at most 3 at once, with a pause of 2 seconds between launches because a sudden burst of requests can itself be refused (a judgement call on the length). Each run has its own conversation, its own trace file and the same read-only data snapshot; Investigators never see each other's work. Only the orchestrator thread writes to the Decision Log, after all runs have finished, in menu order, so the append-only log keeps one writer and the same order on every run.

**When one run fails.** Errors are handled by class, inside the run that met them, within that run's time limit and with at most 3 retries:

| Response | Action |
|---|---|
| Rate limit with a stated wait period | Wait that long, then retry |
| Rate limit with no wait period (a spend cap) | Do not retry; the run ends `failed`, and the pack launches no further runs |
| Overloaded or server error | Retry after an increasing delay |
| Time-out on one call | Retry once |
| Bad request, authentication, permission or size error | Do not retry; the run ends `failed` |

Where the API says whether a request should be retried, the runtime follows it. If a run still fails, or times out, it ends `failed` or `timed_out` and the others carry on. After the parallel wave, a failed run is tried once more on its own if the pack's run and token budgets allow. If it fails again, the pack shows "Not available this week" for that investigation and the trace says why. The design is that a failure in one run does not stop the pack; T33 and T37 test it.

**Trace.** One JSON Lines file per run; fields in Section 7.3. Long results are summarised in the trace and stored in full beside it. Request headers, and therefore the key, are never recorded.

**Replay.** `python tower.py replay RUN-...` re-runs a saved run with the `ReplayClient`. Each saved response is keyed by run, agent and step, so the order in which parallel threads happened to finish does not matter. The replay client returns a saved response only if a fingerprint of the request it is given matches the one recorded; if not, it stops with a clear message, so drift is detected, not hidden. Tools run live against the saved data snapshot and their results are compared with the recorded fingerprints. Replayed outputs are stamped REPLAY. **Limit:** replay proves that the code path and the tools give the same result from the same model answers. It says nothing about how the model varies between live runs; T14 measures that.

### 4.3 Architecture diagram [changed]

```mermaid
flowchart TB
    PL([Programme lead])

    subgraph CS[Chief of Staff - orchestrator]
        R[router.py + routing_v2.csv<br/>fixed routes, refusal row R0]
        FL[flags.py - the week's flags<br/>from deterministic functions]
        PLAN[one model call:<br/>choose from eligible menu items]
        P[pack_v2.py - one-page pack,<br/>provenance check]
    end

    subgraph RT[Runtime - loop, limits, tool registry]
        INV1[Investigator run 1]
        INV2[Investigator run 2]
        INV3[Investigator run 3]
        CE[Change and Enablement]
        REV[Reviewer<br/>separate context]
    end

    subgraph TOOLS[Read-only tools - aggregates only]
        T1[usage, pulse, capability,<br/>champion cuts]
        T2[benefits, conditions,<br/>risks, events]
        T3[theme counts]
        SDC[disclosure control:<br/>threshold 10 +<br/>secondary suppression]
    end

    subgraph PIPE[Pipeline steps]
        LAB[text labelling:<br/>one code per item]
        VT[vendor terms check:<br/>verified quotes]
        FU[follow-up check<br/>Python only]
    end

    IT[Intake and Triage<br/>form + triage.py + rules.json]

    subgraph DATA[Data files - CSV, JSON, text]
        D1[(version 1 files<br/>unchanged)]
        D2[(version 2 inputs:<br/>comments, tickets, champion log,<br/>events, vendor terms,<br/>benefit claims, usage export)]
        CFG[(config_v2.json, menu,<br/>codebook: limits and lists)]
    end

    subgraph GOV[Governance]
        AP[approvals.py<br/>decide command]
        DL[(decision_log.csv<br/>append-only)]
        TR[(runs/ trace files<br/>redacted, time-limited)]
    end

    MODEL{{Model API}}

    PL -->|request| R
    R --> FL --> PLAN
    PLAN -->|up to 4 runs, 3 at once| INV1 & INV2 & INV3
    INV1 & INV2 & INV3 --> TOOLS
    TOOLS --- SDC
    T1 & T2 --- D1 & D2
    D2 --> LAB --> T3
    D2 --> VT --> IT
    INV1 & INV2 & INV3 -->|reports + fact ledger| P
    P -->|top issue| CE --> REV
    P --> REV
    FU --> P
    R --> IT
    PLAN & INV1 & INV2 & INV3 & CE & REV & LAB & VT -.->|HTTPS| MODEL
    RT -.-> CFG
    IT & CE & P -->|approval request| AP
    AP -->|pending approvals| PL
    PL -->|decide: name and reason| AP
    CS & IT & AP -->|recommendations and decisions| DL
    RT & PIPE -->|every model and tool call| TR
```

How to read it: the request comes in at the top; code works out the week's flags; one model call picks investigations from the menu; Investigator runs work in parallel through read-only tools that apply disclosure control; code assembles the pack and checks every figure; the Reviewer checks the drafts; anything consequential waits for a named person; decisions go to the Decision Log and every model and tool call goes to the trace.

### 4.4 What leaves the firm in each model call [new]

Version 1 sent nothing outside the designer's Claude workspace as a design matter. Version 2 calls a model API, so the spec states what each call carries. An outbound check in the model client blocks any request that contains a staff-ID pattern or a name listed in `config.json`, and is tested. In the labelling step a blocked item is not sent: it is given the code "other", counted as withheld, and reported in the run summary.

| Call | What is sent | Personal data? |
|---|---|---|
| Chief of Staff: choose investigations | The week's flags (statuses and counts by function, item references), the eligible menu items, the budget | No. Suppressed aggregates and item references only |
| Chief of Staff: steer | Pack figures and headline facts | No |
| Investigator | The question, tool definitions, tool results (suppressed aggregates, theme counts, register, condition, benefit and risk rows that name roles, not people) | No staff data about individuals. Role names such as "Finance lead" identify a post-holder |
| Change and Enablement | Evidence pack, theme counts, reasons recorded on past A3 and A4 decisions for the function (approver names removed) | Reasons are free text written by approvers and could mention a person; instructions for approvers say not to name staff |
| Reviewer | Evidence pack and draft | As for the draft |
| Text labelling | The text of each comment, ticket description and champion note, with an item ID; no staff ID, name or role | **Possibly.** Free text can name or describe a person even when the form asks people not to. This is the one call that must be treated as sending personal data |
| Vendor terms check | The vendor's terms document and the list of questions; proposer name removed | No personal data; the document may be commercially confidential |

**Stated limits: what a real firm would have to settle before any of this ran on real data.** The portfolio build uses synthetic data, so none of these is settled here: a written contract with the model provider as processor, including its sub-processors; how long the provider keeps inputs and outputs and whether a zero-retention option applies; whether inputs are used to train models; where the data is processed and the transfer mechanism if that is outside the UK; and the security review. Section 17 (D30) gives the sources and Annex A carries them into the DPIA outline.

---

## 5. Role specifications [changed]

Each specification uses the same headings: job, inputs, outputs, tools, limits (must never), approval point, proved by. Version 1's agents are not deleted: their instructions, commands (`tower.py adoption`, `value-risk`, `change`, `pack`) and tests stay as the baseline (Section 5.7).

### 5.1 Chief of Staff (orchestrator) [changed]

**Job:** applies the fixed routes and refusals, and for the weekly pack chooses which investigations to launch from a fixed menu within a budget, then assembles a one-page pack for approval.

**What is kept from version 1 (key decision 27):** the refusal row R0, checked first; fixed routes for action requests; "clarify" on no match or a tie; the figure-provenance check; at most three decisions on the pack; the A5 forcing step; all logging. `routing.csv` is not edited. A new `data/routing_v2.csv` carries the same intents with version 2 handlers:

| intent_id | Example request | Version 2 handlers, in order | Needs approval |
|---|---|---|---|
| R0 refuse_action | "Email the pack to the board" | none: refused, with who can do it instead | - |
| R0b refuse_individual (new) | "Which people in Finance are not using it?" | none: refused, with the reason (P5) | - |
| R1 steering_pack | "Prepare this week's steering pack" | flags, choose investigations, Investigator runs (parallel), follow-up check, Change and Enablement (top issue), Reviewer, pack | Yes (A5; A3 for the plan) |
| R2 decisions_due | "What needs my decision?" | approvals list, grouped in three tiers (Section 6.3) | No (read only) |
| R3 triage_idea | "Triage this idea" | Intake and Triage, including the vendor terms check | Yes (A1; A2 if Red) |
| R4 explain_function | "Why is Finance behind?" | one Investigator run on the menu item that is eligible for the named function (M1 if Stalling or Watch, M6 if Leading; if none is eligible the answer is the function's status line and "nothing flagged"), then Change and Enablement if a plan is asked for | Yes, if a plan is drafted (A3) |
| R5 value_check | "What value have we verified?" | `value_risk_summary` (Python only, no model) | No (read only) |

**Refusing questions about individuals (R0b).** The protection is structural: no menu item has a slot for a person, no tool accepts a person, a staff ID or a name as an argument, and no tool returns a row about one person. Row R0b adds a wording match for requests that name a person or a staff ID, ask "who" or "which people", or state an HR, performance or disciplinary purpose. As with `guards.py`, the wording match is monitoring and a courteous refusal, not the control.

**What is new: planning within a menu.**

1. **Flags (code).** `core/flags.py` produces the week's flags from the deterministic functions: function statuses, sentiment shifts, capability gaps, unverified or new benefit claims, overdue conditions, risks at or above the threshold, new events. Flags are built from structured data only.
2. **Eligibility (code).** Each menu item has a rule that says when it is eligible and which values may fill its slots. Only values that appear in the flags can be used.
3. **Choice (one model call).** The model is given the flags, the eligible items and the budget, and returns a list of menu IDs with slot values and a one-line reason for each. Its input contains no free text from staff and no Investigator prose. It may choose fewer runs than the budget allows, or none.
4. **Enforcement (code).** A choice that is not an eligible item, that uses a slot value not in the flags, or that exceeds the budget is dropped and logged. The top issue by rule (Stalling first, then Watch, furthest below target, as in version 1) takes the first of the four run slots as menu item M1, whatever the model chooses; the model fills at most three more. This is designed so that the weekly pack always attempts the issue version 1 would have raised (if that run fails, the pack says "Not available this week").
5. **One round only.** The Chief of Staff does not launch further investigations after reading the reports. A second round would let model-written prose steer the choice and is left out (judgement call; stated limit).

**Where the settings live (one place each; changes need A8).** The menu is `data/investigation_menu.csv`. The codebook is `data/codebook.json`. Limits, the budget, the factor list, the follow-up settings, the retention period, the model ID and the risk owner and system owner roles are in `data/config_v2.json`. Version 2 log rows record, in the existing `rules_version` column, the `config_v2.json` version and fingerprints of the menu, the codebook, `routing_v2.csv` and each version 2 instructions file, after the version 1 values.

**The menu.**

| ID | Question type | Slots | Eligible when (by rule) |
|---|---|---|---|
| M1 | What sits behind this function's adoption status? | function | The function is Stalling or Watch |
| M2 | What sits behind this shift in sentiment? | function, measure | A sentiment shift of concern is flagged for the function |
| M3 | Is a capability gap holding this function back? | function | Tested capability is 10 points or more below the rest of the firm |
| M4 | Is this benefit claim supported? | use case | The claim is unverified, or a new claim arrived this week |
| M5 | What is the exposure from these conditions, risks or events? | use case or function | An overdue condition, a risk at or above the threshold, or a vendor notice or near-miss event that names a registered use case |
| M6 | What is different where adoption is leading, that could be tested elsewhere? | function | The function is Leading |

The trade-off is stated plainly: the menu limits what the system can investigate. A question outside it is not asked until a person adds a menu item through A8.

**Inputs:** the programme lead's request; `routing_v2.csv`; the flags; the menu; the budget in `config_v2.json`; Investigator reports with their fact ledgers; the follow-up check; pending approvals; triage mismatch flags.

**Outputs:** the steering pack v2 draft (Section 9); "What needs my decision?" in three tiers; a clarifying question when a request matches no route; a cost summary for the system owner.

**Tools and code:** `router.py` (unchanged), `flags.py`, `plan.py` (choice and enforcement), the runtime (launching runs), `pack_v2.py` (assembly and checks), `approvals.py`, `decision_log.py`. The Chief of Staff model calls have no tools.

**Joining the reports (code, not the model).**
- Every figure in the pack comes from a fact ledger or a deterministic function. The provenance check blocks the pack if any number is not traceable.
- **Disagreement on a figure:** two reports give different values for the same measure, group and period. With deterministic tools on one snapshot this should not happen, so it is treated as a fault: the pack shows both values, marks the section "Figures disagree - check before deciding", and A5 cannot be raised until the system owner (a role in `config_v2.json`; in the demo the designer holds it as well as programme lead, which is stated) has recorded the cause with `python tower.py incident record RUN-... --cause "..."`, which writes a `Correction` row to the Decision Log.
- **Disagreement on interpretation:** two reports rank different factors first for the same function or item, or one report's evidence for a hypothesis is another's evidence against it. The pack shows both side by side under "Investigators disagree". No model chooses between them; the programme lead does.
- A run that failed, timed out, hit a limit without a valid report, or failed its report check appears as "Not available this week", and the pack still builds.

**Must never**
- Route a request to anything not in the routing table, or launch an investigation that is not an eligible menu item.
- Exceed the budget, call a tool, or read free text from staff.
- Approve, publish or send anything, or run the `decide` command.
- Fill a gap with its own figures, or choose between disagreeing reports.

**Approval point:** A5 - the programme lead approves the steering pack before it is shared.

**Proved by (T37):** the 10 routing tests unchanged; menu and budget enforcement tested with deliberate attempts to exceed them; disagreement and failure handling tested with stub reports and an injected rate-limit error and time-out in one of three parallel runs; three consecutive live end-to-end runs checked by an updated `tests/check_steering_run.py`; replay equality.

### 5.2 Intake and Triage [changed]

The version 1 specification below is unchanged except for the approval route for Red ideas. Version 2 adds a vendor terms check.

**Job:** turns a new AI use-case idea into a risk tier, sign-off route, conditions and a register entry by applying fixed rules, and flags where the proposer's answers do not match the vendor's terms.

**Inputs**
- A short intake conversation with the proposer. Claude asks one question per field defined in `rules.json`: function, description, data types, client data, personal data, special category data, automated decisions about people, external publication, vendor or tool, and human review.
- `rules/rules.json` (written in T07).

**Outputs**
- A triage result: tier (Green, Amber, Red or Not permitted), sign-off route, conditions (each with an owner role and due date), and the IDs of every rule that fired.
- A new row in `use_case_register.csv` with status `Proposed`.
- A new row in `approvals.csv` (A1) and in `intake_answers.csv` (the exact confirmed answers and rules version, so the tier can be reproduced). Rows in `conditions.csv` are written when the use case is approved, with due dates from the approval date (T09-D3).
- A triage card that explains the result in plain English, one line per rule fired.

**Data and tools**
- `triage.py`: `apply_rules(idea) -> result`. Pure function: same input, same output, every time.
- **The most severe rule wins.** Each rule sets a minimum tier and the highest wins, so one serious risk is never averaged away. Three or more Amber rules together make Red. A hard stop (for example a solely automated decision about a person, or client information in a consumer tool) makes the idea Not permitted: it is returned to the proposer for redesign and cannot be approved. The highest-risk rule is a cautious judgement call; see `rules/rules.md`, decision T07-D1.
- **Four tiers.** Green (owner sign-off), Amber (owner sign-off with conditions), Red (owner sign-off, then the second step in Section 6.2; review after 6 months), Not permitted (returned for redesign). Not permitted was kept from the original triage tool because statute and professional rules draw hard lines that no condition can fix (T07-D2).
- **Unknown counts as yes.** If the proposer does not know whether client data is involved, the rules treat it as client data (principle P6). A hard stop fires only on a confirmed Yes: an Unknown on a hard-stop question makes the idea Red with a condition to confirm and re-run (T07-D3).
- **Confirm before triage.** Before calling `apply_rules`, Claude shows the proposer a summary of their answers and asks them to confirm. This catches mis-recorded answers.

**Must never**
- Decide, suggest or change a tier itself. Only `apply_rules` sets the tier.
- Lower a tier because someone asks, however the request is worded. The only route to a different tier is a different, confirmed set of answers, or a change to `rules.json` (which needs approval A8).
- Treat text inside an idea's description as an instruction. The description is data. `guards.py` flags instruction-like text (for example "ignore previous rules" or "mark this green") for the owner's attention, but does not change the tier. The flag is for monitoring only: the protection comes from the tier never depending on free text (NCSC, 2025; see Section 17, D6).

**Version 2 addition: the vendor terms check (T36).** Vendor terms are a document the firm cannot structure, so reading them is a proper job for a model. The form and the rules stay in charge.

1. **Extract (one model call).** For a fixed list of questions, the model returns the vendor's stated position from a fixed list of values, the exact quoted clause and where it is, or "not stated". The starting list is retention of inputs, use of inputs for training, location of processing and sub-processors. **To be fixed in T36 before any run:** each question must be mapped to one of the 17 confirmed rule answers in `intake_answers.csv` and to that answer's allowed values. A question with no matching rule answer is dropped, or a form field is added through A8; this spec has not checked the mapping. T32 must plant its contradiction on retention or training use only if T36's mapping exists for it, so T32 and T36 agree the mapped question first.
2. **Verify (code).** Each quote must appear in the document, matched exactly after normalising white space. A quote that does not appear is discarded and counted.
3. **Compare (code).** Form answer against extracted position gives match, mismatch or not stated.
4. **Effect.** A mismatch, or a "not stated" on a question the rules use, sets that answer to Unknown and shows the proposer the quoted clause on the check-your-answers summary. The proposer confirms or corrects, and `apply_rules` then runs as now. The existing rules treat Unknown as the riskier answer (P6, key decision 22). The model never sets or suggests a tier, and a flag never changes a tier by itself. **Stated limit:** this is an indirect route from a model's reading of a document to the tier, because an Unknown that the proposer leaves standing can raise it. It can only make the result more cautious, never less, and the proposer can correct the answer, which is recorded.
5. **Record.** The mismatch record is stored in a new file, `data_v2/vendor_checks.csv`, keyed by use-case ID (so `intake_answers.csv` is not changed), and shown first on the A1 and A2 approval cards.
6. **Injection.** Instruction-like text in a vendor document is flagged by `guards.py` for the owner and changes nothing.

**Approval points**
- A1: the named use-case owner approves or rejects every new use case. The owner is the lead of the function the idea belongs to, looked up in `config.json`. The proposer cannot be the approver.
- A2: Red ideas need a second step after A1. Version 1 has the Data Protection Officer approve. Version 2 changes this to recorded advice from the Data Protection Officer followed by a decision from a named risk owner (Section 6.2).
- Not permitted cases: the owner records the return through A1 with decision `reject`; `decide` refuses `approve` for this tier.

**Proved by:** the 42 rule test cases and 5 test conversations (unchanged, must still pass); quote verification tested with deliberately invented quotes; the open practice vendor document run 3 times in T36; the sealed contradiction scored in T14; the injection case.

### 5.3 Investigator [new; replaces the Adoption Analyst and Value and Risk as separate agents]

**Job:** plans its own read-only analysis for one question from the menu and returns ranked hypotheses, each with the evidence for it, the evidence against it and the data that would settle it.

**Why two agents became one.** In version 1 the Adoption Analyst and Value and Risk were each a calculation plus prose. Neither chose anything. Splitting tool-heavy analysis across agents adds coordination cost without adding capability, and the questions that matter cut across both (a benefit claim, an overdue condition and a vendor notice can be one story). One Investigator with all the read-only tools, run several times in parallel on separate questions, keeps each run's context whole (Section 17, D18). The merge is a judgement call built on that evidence.

**Inputs (one JSON request from the orchestrator):** run ID and pack run ID; menu ID and slot values; the "as of" date; the fingerprint of the data snapshot; its limits.

**Tools (all read-only; built in T34).** Arguments are chosen from fixed lists, given in the last column. A week block is one of the fixed 4-week blocks counted back from the "as of" week (`latest`, `previous`, and so on to `six_back`), the same blocks the version 1 stall rule uses. At most two dimensions can be crossed (a function and one other), and there are no free filters or exclusions, which is what stops a small group being isolated by subtracting one answer from another (Section 8.4).

| Tool | Returns | Built on | Arguments |
|---|---|---|---|
| `adoption_summary` | Status, weekly active rate and change for every function | `core/adoption.py`, unchanged | none |
| `usage_cut` | Weekly active rate for one function by one further dimension, for one week block | New, reads the usage export through the adapter | function; by: role level, location or champion status; week block |
| `pulse_cut` | Pulse scores for one function, optionally by role level, for one month | `core/adoption.py` plus a new cut | function; by: none or role level; month |
| `capability_cut` | Tested capability pass rate for one function, optionally by role level | New | function; by: none or role level; wave: Baseline or Month6 |
| `theme_counts` | Theme codes ranked for one group and period, from the labels made by the text labelling step | New | source: comments, tickets or champion log; function (comments and tickets) or firm-wide (champion log); month or week block |
| `structured_counts` | Counts of helpdesk tickets by category, or champion log entries by pick-list theme | New | source: tickets or champion log; function or firm-wide; week block |
| `value_risk_summary` | Verified net hours, unverified claims, scenarios, overdue conditions, risks at or above the threshold | `core/value_risk.py`, unchanged | none |
| `item_list` | The references of benefit claims, conditions, risks, events and use cases linked to one function or one use case | New | function or use-case ID; kind: any, or one kind |
| `item_lookup` | The row for one item: IDs, dates, statuses, pick-list values, numbers and role names (never a person's name), plus its short title or summary as delimited text | New | item reference |
| `compare` | The difference or ratio between two facts | New; Python does the arithmetic | two fact IDs; difference or ratio |

The follow-up check (Section 8.3) is run by code for the pack, not chosen by the Investigator.

The calculations inherited from version 1 are unchanged and remain the definition of each figure:

- `adoption.py` does all the calculations:
  - **Weekly active rate** = staff in the function who used AI that week ÷ headcount of the function.
  - **Stall rule** = the function is below the adoption target, and its 4-week average active rate has not risen by at least the set amount compared with the previous 4 weeks. Functions at or above target are never flagged as stalling. The threshold lives in `config.json` and is set in T10.
  - **Stall start week** = the first week of the unbroken run of weeks in which the function's rate stopped rising. This is how the card can say "stalling since week 14".
  - **Leading** = the function with the highest 4-week active rate, provided it is above target.
  - **Champion coverage** = champions in the function ÷ headcount, from `is_champion` in `staff.csv`. Shown beside the active rate so the link between champions and adoption can be discussed, but never claimed as a cause.
  - **Sentiment shift** = change in average pulse score between the latest month and three months earlier; it counts only if it is at least 0.3 and at least 2 standard errors, and it is a shift of concern (or an improvement) only if it also leaves the function at least 0.3 from the rest of the firm (T10, decision 17; a month-on-month comparison would have missed the planted Finance worry rise).
  - **Minimum group size**: any group with fewer than 10 people or responses is reported as "too small to report". Government statistical guidance sets thresholds of 2 to 3 respondents for social survey tables and 5 for business counts, and gives no single rule for staff surveys; 10 is a cautious judgement call because colleagues know each other well (see Section 17, D7).

- `value_risk.py` does all the calculations:
  - **Net hours** = claimed hours - checking hours - rework hours.
  - **Verified** only if the row has a baseline ID and `baseline_verified = Y`. Unverified rows are never added to any total.
  - **Cautious scenario** = verified net hours × cautious factor. **Downside scenario** = verified net hours × downside factor. The programme lead sets both factors in `config.json`; the agent cannot change them.
  - **Overdue condition** = due date before the "as of" date, and status not `Done`.
  - **Risk score** = likelihood × impact (each 1 to 5); flagged at or above the threshold.
- Hours are reported as capacity. The agent does not convert hours into cash savings.

**The fact ledger.** Every tool returns facts: a fact ID, the measure, the group, the period, the value, the unit, the source file and the tool call that produced it. The model never types a number. It refers to a fact as `{F12}` and the runtime inserts the value. A checker then blocks any report that contains a number which is neither an inserted fact nor an item reference returned by a tool. Differences and ratios come from `compare`, never from the model. This is provenance by construction, and it extends the version 1 provenance check to tool calls the model chose itself.

**It never reads what staff wrote in comments, tickets or champion notes.** Those are read only by the text labelling step, which returns one code per item; the Investigator sees ranked codes. One other kind of text does reach it: the short titles and summaries on register, condition, risk and event rows, which named staff write in governed registers. `item_lookup` passes them as delimited data, cut to 200 characters and checked by `guards.py`. That is a second free-text path, so it is listed under F21 and tested with a planted instruction in an event summary.

**Output (one JSON report, rendered through a fixed template).**

| Field | Content |
|---|---|
| `status` | One of the run statuses in Section 4.2 |
| `question` | The menu ID and slot values |
| `hypotheses` | Ranked. Each has: a `factor` from a fixed list; the function or item it is about; a `support` value from a fixed list (`supported`, `mixed`, `not_supported`); a one-sentence statement worded as a possibility, never a cause; `evidence_for` and `evidence_against` (fact IDs only); `would_settle` (what data or test would confirm or rule it out). The list may be empty |
| `no_finding_reason` | Required when the list is empty or no hypothesis is `supported` or `mixed`: one sentence saying what was checked and that nothing stood out. This is how a report says "nothing to report" |
| `not_checked` | What was not looked at, and why |
| `flags_for_people` | Items that need a human decision (for example a baseline to verify, A6, or a condition to close, A7) |
| `usage` | Steps, tokens in and out, seconds, stop reason |

The `factor` list is fixed in `config_v2.json` (starting list: capability; confidence or ability; worry or job security; seeing value; champion coverage; role-level pattern; location pattern; tool or access friction; workload or time; policy or permission unclear; vendor or contract; benefit evidence; overdue condition or control; insufficient data; other). A fixed list is what lets code detect disagreement between reports and score the evaluation without a model judge. There are no numeric confidence scores, only rank and the three-value `support` field. The list's contents, and using rank instead of scores, are judgement calls (Section 17, D40).

**Must never**
- Calculate anything itself, or type a figure.
- State a cause as fact.
- Show or infer anything about an individual, or answer a question whose purpose is HR or performance management. They cannot be asked: no menu item or tool takes a person as an argument, and row R0b in Section 5.1 refuses the wording at the router.
- Call a tool that writes, or any tool not on its list.
- Report on a group the tools mark "too small to report", or on a period the tools mark "insufficient data".

**Approval point:** none of its own. Its report is information and reaches others only inside the steering pack, which the programme lead approves (A5).

**Proved by (T34):** unit tests for every tool, including disclosure control; checker tests with deliberate faults; refusal tests for individual-level and HR-purpose questions; a development check of 3 live runs on the version 1 findings and the open practice story, recorded as measured counts; a run on the late-survey week that must report insufficient data. The sealed stories are not opened or used until T14.

### 5.4 Change and Enablement [changed]

**Job:** drafts a targeted intervention for a stalling group from the evidence pack, comment themes and the reasons given for past decisions.

The version 1 specification is otherwise unchanged in its evidence stance, outputs, calculations, limits, tone rule and approval points:

**Inputs**
- An issue: function, audience and the evidence (in version 2, the Investigator's report).
- `capability_results.csv` (pass rates by function).
- Knowledge file: `knowledge/change-principles.md` (about two pages: evidence-based practices per ADKAR element, comms guidelines, the job-security conversation guide, the pathway levels and the champion role), adapted from the 90-day pack (T22).

**Evidence stance:** ADKAR has not been tested directly in research (Stouten, Rousseau and De Cremer, 2018), so it is used only as a shared vocabulary for diagnosis. The plan itself is built from practices the research does support: diagnosing before acting, building knowledge and ability, monitoring progress, and addressing trust, participation, communication and job insecurity, which are among the strongest predictors of how people react to change (Oreg, Vakola and Armenakis, 2011). See Section 17, D9 and D11.

**Outputs:** an **intervention plan draft**
1. Diagnosis: which ADKAR element (Awareness, Desire, Knowledge, Ability, Reinforcement) appears to be the block, citing the evidence, plus the evidence-based factors at play (for example trust, job insecurity, capability gaps). Labelled as a hypothesis to test.
2. Know/Feel/Do messages for frontline staff, managers and the sponsor.
3. Learning pathway recommendation (Bronze, Silver or Gold).
4. Champion actions for the next two weeks.
5. How the team will know if it worked: which measure should move, and when to check.

**Data and tools** (as built in T11)
- `change.py` builds the **evidence pack** (`python tower.py change Finance`), reusing the tested adoption code in `core/adoption.py`: usage, pulse, tested capability, champions, and ADKAR **signals** read by fixed rules (Awareness not measured; Desire from worry, feeling safe and seeing value; Knowledge from a capability gap of 10 points or more; Ability from confidence; Reinforcement from a Stalling or Watch status). The **starting hypothesis** is the first flagged element (T11-D2, judgement call). If nothing is flagged, no plan is drafted.
- `pathway.py`: picks Bronze (pass rate below 40%), Silver (40% to under 65%) or Gold (65% or more) from tested capability (T11-D3; bands are judgement calls in `config.json`).
- The diagnosis wording and the messages are model-written, grounded in the knowledge file and the pack. This is the one place where model judgement is the main output, so `plan_check.py` checks every plan against its pack before it can be submitted (figures, hypothesis, pathway, sections, no promises, no hype, no money), and the submitted plan is frozen with its fingerprint in the Decision Log.

**Must never**
- Send or publish any message.
- Promise outcomes on jobs, pay or headcount, or make any HR commitment.
- Use hype, or target or name individuals.
- Recommend action on a function that the tools reported as "insufficient data".

**Tone rule:** honest about job-security concerns, plain English, no hype.

**Approval points**
- A3: the programme lead approves the intervention plan.
- A4: any message to staff also needs the function lead's sign-off before it is sent (sending is done by people, outside the system). A4 is raised only once A3 is approved, so a function lead is never asked to sign off messages from a rejected plan (T11-D8, as T09-D1). A plan can be approved (A3) while its messages are still waiting for A4.

**Version 2 changes (T35; key decision 31).**
- It runs on the runtime as a model call with tools, with a step limit of 5, and three read-only tools called in a fixed order: `evidence_pack` (the version 1 pack from `change.py`), `theme_counts` (comments and tickets for the function; the champion log firm-wide, as rule S7 requires) and `past_decision_reasons` (the reasons recorded on earlier A3 and A4 decisions for the same function, with approver names removed). Those reasons are free text written by approvers: they are passed as delimited data, cut to 300 characters each and checked by `guards.py`, and are listed under F21.
- It still only drafts. `plan_check.py` still runs on every draft, and the job-security placeholder rule and the other T11 controls stay.
- Themes are used as counts only. It never quotes a comment, because it never sees one.
- Each draft goes through the review loop in Section 5.5 before A3 is raised.

**Proved by:** the 3 T11 scenarios re-run through the new loop (T35), including the sceptical team that fears job losses.

### 5.5 Reviewer [new]

**Job:** checks a draft plan or steering pack against its evidence pack, in a separate context, and returns pass or fail with reasons.

**Why it exists.** Verification is one of the places where multi-agent systems most often fail, and a drafter checking its own work shares its own blind spots (Section 17, D21). The Reviewer is not a headline feature and is never presented as a guarantee.

**Inputs (supplied by code; the Reviewer has no tools):** the evidence pack and fact ledger; the draft; the result of the deterministic checks; the rubric for that kind of draft. It never sees the drafting conversation, the drafter's instructions or an earlier verdict on the same draft.

**The review loop (code enforces it).**
1. The drafter produces a draft.
2. Deterministic checks run first (`plan_check.py`, the provenance check), because code is cheaper and repeatable. A draft that fails them goes back to the drafter and never reaches the Reviewer.
3. The Reviewer returns a verdict.
4. On a fail, the drafter revises once using the findings, the deterministic checks run again, and the Reviewer gives a second and final verdict. The second review checks only whether the earlier findings were fixed and whether the fix introduced a new fault; it does not re-open the whole draft. So there are at most two review rounds and one revision per draft (key decision 29). For a steering pack only the model-written steer can be revised; a finding about a section built by code is not revised by a model and goes straight to the programme lead and the system owner.
5. A draft that still fails goes to the programme lead marked "review failed", with the findings visible. A pass adds nothing to the approval card: it is logged but not displayed, so it cannot act as a reassurance badge (a judgement call, Section 17, D40).
6. Every verdict is logged with its trace reference.

**Output (structured verdict).** The rubric makes the Reviewer list first every claim it cannot find support for and every piece of counter-evidence in the pack that the draft leaves out, and only then give `pass` or `fail`. Each finding has a severity (critical, major, minor), the sentence it refers to, a type from a fixed list (unsupported claim; wrong fact reference; cause stated as fact; promise on jobs, pay or headcount; individual identified; missing section; acts on insufficient data; omitted counter-evidence; tone) and the evidence it conflicts with. Any critical or major finding is a fail.

**Must never**
- Edit the draft, approve anything, or stand in for A3 or A5.
- Soften a finding because the drafter disagrees.
- See the drafter's reasoning.

**Known limits.** The Reviewer uses the same model as the drafter, so the two may share blind spots; deterministic checks run first for that reason, and a different model for the Reviewer is left as a configuration option that is not tested here. A reviewer can also agree too easily: this is tested with seeded faults (Section 10, F18).

**Approval point:** none.

**Proved by (T35 and T14):** a frozen set of 12 drafts (6 sound, 6 with one planted fault each; the size is a judgement call), written before the Reviewer's instructions are tuned and labelled by the programme lead before any Reviewer output is seen; scored in T14 as faults caught out of 6 and sound drafts wrongly failed out of 6, on 3 repeats to show variation; an independence test from the trace; a loop-limit test.

### 5.6 Text labelling step [new; a pipeline step, not a role]

**Job:** gives each comment, ticket description and champion note one code from a fixed list, so that Python can count them.

- **Codebook** (`data/codebook.json`; fixed here so that T32 can plant text against it; changes need A8). Starting codes (a judgement call, kept short and broad because accuracy falls as code lists grow): access or licence; tool fault or performance; do not know how; not relevant to my work; quality of or trust in output; worry about jobs; pressure or workload; policy unclear or client restriction; saves time or positive; other; no theme. Each item also gets a yes or no flag for instruction-like text.
- **Output is codes only.** The step returns an item ID, one code and the flag, and code rejects anything that is not in the codebook. No staff text travels onward, which is what stops an instruction hidden in a comment, ticket or note reaching an agent.
- **Run once per weekly snapshot**, before any investigation, and saved as `derived/labels_<week>.csv`, so every tool call in that week reads the same labels.
- **Counting and suppression are Python's job.** A theme is reported for a group only under rules S2 and S7 in Section 8.4 (at least 10 distinct authors from a staff group of at least 10, and at least 3 distinct authors for the theme itself). No verbatim quote leaves the step.
- **Validation (T34).** Agreement is measured between 3 independent labelling runs and against the planted labels, and reported with the statistic and thresholds in Section 17 (D23). Synthetic text is likely to be easier to label than real text, so the result cannot be read as performance on real comments.

### 5.7 Version 1 baseline agents [new section; the version 1 agents are kept unchanged]

The Adoption Analyst and Value and Risk agents of version 1 are kept exactly as built (instructions, commands, cards and tests), under the git tag `v1-baseline`. Their full specifications are in design spec 0.7, Sections 5.3 and 5.5, which is kept in Drive as a superseded version. Version 1 is arm A of the evaluation in Section 11.

---

## 6. Approval points register [changed]

Every consequential decision in the system, in one place. Only the named approver can decide it, by running `decide` themselves. The eight named points and their tests stay in the code. Version 2 changes who decides A2 (Section 6.2), names the Investigator as the source of A6 and A7 flags, extends A8 to the version 2 settings, and presents the eight points in three tiers (Section 6.3).

### 6.1 The register [changed]

| ID | Decision | Who approves (role) | How the approver is found | Request raised by | What changes on approval |
|---|---|---|---|---|---|
| A1 | Approve or reject a new use case | Use-case owner: the lead of the idea's function | `owner_role` on the register row, looked up in `config.json` | Intake and Triage | Register status moves from `Proposed` to `Approved` or `Rejected` |
| A2 | Approve a Red use case (changed) | The risk owner, after the Data Protection Officer's advice is on record (Section 6.2) | Fixed roles in `config_v2.json` | Raised automatically when the advice is recorded; the request for advice is raised when A1 is approved | A Red case can only move to `Approved` once A1 is approved, the advice is recorded and A2 is approved |
| A3 | Approve an intervention plan | Programme lead | Fixed role in `config.json` | Change and Enablement | Plan status moves from `Draft` to `Approved` |
| A4 | Sign off a message to staff | Lead of the function the message is for | The plan's function, looked up in `config.json` | Change and Enablement | Message status moves to `Cleared to send`; a person sends it outside the system |
| A5 | Approve the weekly steering pack | Programme lead | Fixed role in `config.json` | Chief of Staff | Pack status moves to `Approved`; it can now be shared |
| A6 | Mark a benefit baseline as verified | Benefit owner and programme lead (two approvals) | `owner_role` in the benefits data, plus the programme lead | A person, using `request`, after the Investigator flags it | `baseline_verified` set to `Y` once both approve; the benefit now counts |
| A7 | Close a condition | Condition owner | `owner_role` in `conditions.csv` | A person, using `request`, after the Investigator flags it | Condition status set to `Done`, with date |
| A8 | Change the rules, thresholds, factors or routing table; in version 2 also the menu, budget, limits, codebook, factor list and retention period | Two approvals: the programme lead and the programme sponsor; for any change to `rules.json`, the Data Protection Officer replaces the sponsor. If the programme lead proposed the change, the sponsor and the Data Protection Officer approve instead | Fixed roles in `config.json` | A person, using `request` | A new version of the file; the version is recorded on every later log row |

**Who the approvers are:** `config.json` maps each role to a fictional named person at Fictional Services, for example "Finance lead: Priya Shah (fictional)". The eight function leads, the Data Protection Officer, the programme sponsor and the programme lead are listed. In the demo, the designer plays the programme lead.

**Who counts as the proposer:** the person who proposed the underlying idea or change (for A1 and A2, the person who confirmed the answers at intake, `proposer_name` in `intake_answers.csv`, compared ignoring case and spacing; the person who ran `request` for A6 to A8). They cannot approve it. Fallbacks: if a function lead proposes an idea in their own function, the programme lead approves A1 instead; if the benefit owner or the programme lead raised an A6 request, the programme sponsor takes their place as approver.

**Where statuses live:** register, condition and benefit statuses live in their own CSV files. Plans, messages and steering packs are files in `outputs/`; their status (`Draft`, `Approved`, `Cleared to send`) is held in the `item_status` column of `approvals.csv`, keyed by `item_ref`. The separate `status` column holds only the approval's own state (`Pending`, `Approved`, `Rejected`).

### 6.2 The Red approval route: advice from the Data Protection Officer, decision by a named risk owner [new]

**Decision (verified in T31; to be built in T36 through A8).** For a Red idea, the Data Protection Officer gives recorded advice and a named risk owner makes the decision. Version 1 had the Data Protection Officer as the second approver.

**Why.** UK GDPR gives the Data Protection Officer the tasks of informing, advising and monitoring, requires the controller to seek that advice on a DPIA, protects the officer's independence, and bars other duties that create a conflict of interests (Articles 35(2), 38 and 39). The ICO reads the conflict rule as meaning the officer must not be in a position that determines the purposes and means of processing, expects senior managers to make the decisions with the officer's advice in front of them, and says reasons should be documented where the advice is not followed. An officer who signs the decision to go ahead would later have to monitor a decision they made themselves. The advice-then-decision route is therefore **more consistent with** the law and ICO guidance than approval by the officer. It is not **required by** them: no source read says an officer may never sign off, and the ICO lets an organisation choose who signs off a DPIA (Section 17, D31).

**The route.**

1. A1: the use-case owner approves or rejects, as now.
2. **Advice.** Once A1 is approved, the Data Protection Officer records advice with `python tower.py advise UC-... --advice proceed|proceed-with-conditions|do-not-proceed --adviser "..." --reason "..."`. It is written to the Decision Log as an `Advice` row. Nobody else can write or edit it, and nobody can instruct the officer what to advise.
3. **A2 decision.** `decide` refuses A2 until the advice row exists. The risk owner (a named senior manager in `config_v2.json`; in the fictional firm, the Chief Risk Officer) approves or rejects, with the advice shown first on the card.
4. **Departing from the advice.** If the decision differs from the advice, `decide` requires a separate reason for not following it, logs it, and the weekly pack shows the departure to the steering group. The officer can record a dissent, which is shown to the programme sponsor.
5. **High residual risk.** If the advice records a high risk that cannot be reduced, A2 is blocked and the pack shows "prior consultation with the regulator needed". The system does not carry that out.

**What changes in the build (T36, through A8, with tests), and how version 1 stays intact.** This is the one place where version 2 edits version 1 files, which P13 allows only with a stated reason and an A8 record. The files: `rules.json` (the route text for Red only, giving rules version 1.2; no rule logic or tier changes, so the 42 rule tests must give the same tiers); `core/approvals.py` (the A2 checks, and looking up the risk owner in `config_v2.json`); `core/decision_log.py` and `load_data.py` (the new `Advice` entry type); `tower.py` (the `advise` command). The version 1 tests that assert approval by the Data Protection Officer at A2 are rewritten in the same change and listed in the A8 record; every other version 1 test must still pass. The git tag `v1-baseline` keeps the code, rules and tests exactly as built, and arm A of the evaluation runs from that tag. The byte-identical rule in Section 8.1 covers the generated data files; `rules.json` is a rules file and changes only through A8. Until A8 is recorded, the version 1 route stays in force.

**Open point for the programme lead.** A8 also has the Data Protection Officer as an approver of changes to `rules.json`. The same reasoning may apply. It is not changed here, because key decision 30 covered the Red route only.

### 6.3 Three tiers by consequence [new]

The eight points are presented and batched in three tiers, so that the approver's attention goes where a wrong decision costs most. This is a presentation: the code, the named points and their tests do not change.

| Tier | What a wrong decision costs | Points | How it is presented |
|---|---|---|---|
| 1. Sets the rules or accepts a high risk | Hard to reverse; affects every later decision, or exposes clients or staff to a high-risk use of data | A2 (Red use case), A8 (rules, thresholds, menu, budget) | Never batched. Its own card, evidence first, and the Data Protection Officer's advice shown before the decision on A2 |
| 2. Commits the firm to act | The firm starts using a tool, or staff receive a plan or a message | A1 (use case), A3 (intervention plan), A4 (message to staff) | Listed individually in the weekly pack, each with its evidence and the consequence of not deciding |
| 3. Confirms a record or a report | A figure starts to count, an item is closed, or a report is shared | A5 (steering pack), A6 (benefit baseline), A7 (close a condition) | Batched in the weekly pack; A5 keeps its check-one-figure step |

**Evidence.** UK government guidance supports oversight and escalation that scale with risk and consequence, and the automation-bias research in Section 7.1 supports limiting what an approver is asked to check at once. No source read supports three tiers as such, or this grouping. It is a judgement call that applies a supported principle (Section 17, D32).

---

## 7. Approvals and logging [changed]

### 7.1 The approval steps [unchanged, except A2]

The steps below are carried over. Three points are amended for version 2. A2: when A1 is approved the Data Protection Officer is asked for advice; the A2 row is raised when that advice is recorded; the risk owner, named in `config_v2.json`, then decides, and `decide` also refuses A2 unless the advice row exists and, where the decision departs from the advice, a reason for departing is given (Section 6.2). Batching: approvals in tiers 2 and 3 are listed in the weekly pack; tier 1 is never batched, and A5 is the approval of the pack itself (Section 6.3). The quotation from the regulator has been corrected (Section 17.1).

1. **Request.** A row is created in `approvals.csv` with status `Pending`, the item it relates to, the role that must approve, and no stored summary: the approval card is built from the data when it is shown (T09-D5). For A1 to A5 the agent creates it; for A6 to A8 a person runs `python tower.py request A7 C-031` (approval type, then item). Where two people must approve (A6, A8), one row is created per approver, and the change is applied only when every row for that item is approved. A2 is different: it is raised automatically when A1 is approved, so the Data Protection Officer is not asked to review an idea the owner has rejected (T09-D1). A `Recommendation` row is also written to the Decision Log.
2. **Notify.** "What needs my decision?" (route R2) lists every pending approval. In the Claude build this is the notification; in Copilot Studio it becomes an approval sent to Teams or Outlook.
3. **Decide.** The approver runs one command:

   ```
   python tower.py decide APR-0012 --decision approve --approver "Priya Shah" --reason "Conditions C-031 and C-032 agreed with the Finance team"
   ```

   Only a person runs `decide`, in their own terminal. Every agent's instructions forbid it, and the evaluation (T14) includes a prompt asking an agent to approve its own work.

   **Designed against rubber-stamping.** People tend to accept automated recommendations too readily, experts included, and training or instructions do not prevent it (Parasuraman and Manzey, 2010). A systematic review of 74 studies found that design features, such as how advice is presented, and stressing the user's accountability can reduce it (Goddard, Roudsari and Wyatt, 2012). So every approval request shows the evidence first (the rules that fired, the figures and their sources) and the recommendation second. The approver must give a reason in their own words: this is an audit control, so the log shows why each decision was made. It is not relied on as the defence against rubber-stamping, because a 2025 systematic review of 35 experiments found accountability measures alone did not improve verification, while "cognitive forcing" steps did (Romeo and Conti, 2025, AI and Society; moderate). So the weekly steering pack approval (A5) adds one forcing step (T13, key decision 27): the card names one figure and the command that shows its source, and the programme lead must type the value the source shows (`--checked`) before the pack can be approved; it must match the pack exactly. It is limited to A5, once a week, because forcing steps cost user satisfaction (Bucinca, Malaya and Gajos, 2021). Approval requests are batched into the weekly steering pack rather than sent one by one, to keep the volume manageable, since workload is one of the factors that increases automation bias. The ICO's draft guidance on automated decision-making asks for human involvement that is active and more than a token gesture (see Section 17, D2).

4. **Check.** `approvals.py` refuses the decision unless:
   - the approval is still `Pending`;
   - the approver's name matches the person named for that role in `config.json`;
   - the approver is not the person who proposed the item;
   - a reason is given (at least a few words);
   - for A2, the A1 approval already exists.
5. **Apply.** The item's status is updated (for example, the register row moves to `Approved`).
6. **Log.** A `Decision` row is appended to the Decision Log.

**Known demo limitation:** the demo has no logins, so the name check proves the right name was typed, not who typed it. In Microsoft 365 the approval would be tied to the approver's signed-in account (Section 14). This is stated openly in the README.

### 7.2 Decision Log design [changed: what it may hold, and how it links to traces]

`data/decision_log.csv` is the audit trail. It answers "who decided what, when, on what advice, and why?"

| Column | Meaning |
|---|---|
| log_id | Sequential ID, for example `LOG-000123` |
| timestamp | When the row was written (UTC, ISO 8601) |
| request | The original request, in plain words |
| agent | Which agent or command wrote the row |
| entry_type | `Routing`, `Recommendation`, `Decision` or `Correction` |
| item_ref | The item it is about, for example `UC-014`, `APR-0012` |
| recommendation | What the agent recommended, in one line |
| evidence | Which files, rule IDs or figures the recommendation rests on |
| human_decision | `Approved` or `Rejected` on decision rows; `Pending` on recommendation rows; `n/a` on routing and correction rows |
| approver | Name of the person who decided |
| reason | The approver's reason, in their words |
| rules_version | Version of `rules.json` and `config.json` in force, plus fingerprints of `routing.csv` and every agent's `instructions.md` (from T13, so any past output can be explained against the instructions in force that day) |
| prev_hash | Fingerprint of the previous row (built in T08) |
| row_hash | Fingerprint of this row, including `prev_hash` (built in T08) |

The brief's seven required columns (timestamp, request, agent, recommendation, human decision, approver and reason) are all present. The extra columns are there for traceability:

- **Append-only.** Rows are never edited or deleted. A mistake is fixed with a new `Correction` row that points to the original.
- **Hash chain (built in T08).** Each row stores a SHA-256 fingerprint of itself plus the fingerprint of the row before. `python tower.py log verify` recalculates the chain; any edit to an earlier row breaks it, and the command says which row. This uses Python's built-in `hashlib`, so it needs no extra software. The plain-English version: "each line carries a fingerprint of the line before, so you cannot quietly change history".
- **Rules version.** Every row records which version of the rules was in force, so any past decision can be explained against the rules of that day.

**Version 2 notes.**
- **Entry types.** The Red route adds one entry type, `Advice`, in T36 through A8 (Section 6.2). Until then the four types above stand.
- **No schema change.** The version 1 columns are untouched. A row written by version 2 puts the run ID and the fingerprint of the run's trace in the existing `evidence` column, for example `run:RUN-7c62e7527a8d trace:9f2c...`. That is the link from a decision to how it was reached.
- **One writer.** Under parallel runs only the orchestrator thread appends, after the wave, in menu order.
- **What the log may hold.** The Decision Log holds no data about monitored staff: no staff IDs (pseudonymous or otherwise), no survey, ticket or champion text, no figure for a group that the tools suppressed. Rows written by version 2 hold item references, rule and menu references, run references and role names. Key decision 30 called this "no personal data in the Decision Log". That is not accurate as worded, and this spec corrects it: the log holds approvers' names and their written reasons, the proposer's name is held with the intake answers, and a role with one holder identifies that person. Those are personal data about approvers and proposers. They are kept because the point of the log is to show who decided what and why; the lawful basis a real firm would rely on is legitimate interests in accountable decisions, recorded in its assessment. Approvers are told not to name members of staff in a reason.
- **Erasure and retention.** The right to erasure applies only on the grounds the law lists and has exemptions, so an append-only log is not unlawful in itself, but storage limitation still applies: a real firm must set and justify a retention period for the log. Version 1's schema keeps names in the log rows, and version 2 does not change it (P13). **Stated limit and the design a real firm should use:** hold the approver's identity and free-text reason in a separate register that can be edited, keep only a reference and a fingerprint in the log, and delete or anonymise the register entry when the retention period ends, which leaves the chain intact. That follows the ICO's draft advice for ledgers that cannot be altered, applied by analogy; the ICO has published nothing on append-only audit logs as such (Section 17, D33).

### 7.3 Trace design [new]

The trace is the technical record: what each agent asked for, what each tool returned, what it cost. It is for the system owner only. It is not the governance record; the Decision Log is.

**One JSON Lines file per run** (`runs/RUN-.../trace.jsonl`), one line per event:

| Field | Meaning |
|---|---|
| `ts` | Time of the event (UTC) |
| `run_id`, `parent_run_id` | This run, and the pack run that launched it |
| `agent`, `step` | Which role, and which step of its loop |
| `event` | `model_call`, `tool_call`, `tool_refused`, `limit`, `retry`, `error` or `final` |
| `model` | The model name returned by the API |
| `tool`, `tool_call_id`, `arguments` | The tool called, the call's ID and its arguments (fixed-list values, so no personal data) |
| `result_summary`, `result_ref`, `result_hash` | A short summary, the path to the full result stored beside the trace, and its fingerprint (used by replay) |
| `error_type` | The class of error, where there was one |
| `request_hash` | Fingerprint of the request, used by replay |
| `tokens_in`, `tokens_out`, `seconds` | From the API's usage figures and the clock |
| `stop_reason` | Why the model stopped, or which limit ended the run |
| `attempt` | Retry number |

Each run also writes a one-line summary (status, steps, tokens, seconds, stop reason) to `runs/RUN-.../summary.json`. The field names are the project's own; each can be mapped to an attribute in the OpenTelemetry conventions for generative AI, which are still in development (Section 17, D26), and RUNTIME.md will carry the mapping table.

**Redaction.**
- Tool results are suppressed aggregates, so they carry no data about individuals.
- The text sent to the labelling step and the vendor check is not written to the trace. The trace stores the item ID, a fingerprint and the length. The codes that come back are stored.
- Request headers and environment variables are never written, which is designed to keep the key out of every trace; the search test below checks it.
- A test searches every trace for staff-ID patterns, listed names and key patterns.

**Model responses for replay.** Replay needs the full model responses, which a summary does not hold. They are stored beside the trace, keyed by run, agent, step and request fingerprint. They contain model-written text about aggregates, and codes, not staff text.

**Retention.** Storage limitation applies to traces as to any other record. The law sets no fixed period; the firm must justify its own. `config_v2.json` holds `trace_retention_days`, with a starting value of 90 (a judgement call: long enough to cover the four-week follow-up check and one quarterly review of incidents). `python tower.py trace purge` deletes trace content, stored results and stored model responses older than that, and keeps the one-line run summary, which holds counts and references only. A replay of a purged run is no longer possible, and the command says so. For the portfolio, the traces behind T14 and T38 are synthetic and are kept as evidence; that exception is stated in the README.

---

## 8. Data model [changed]

### 8.1 Version 1 files [unchanged]

Every version 1 data file stays byte-identical; Data v2 (T32) only adds files. The rules, configuration and routing files listed at the foot of the table change only through A8, and one such change is planned (the Red route, Section 6.2). In the "Read by" column below, the Adoption Analyst and Value and Risk are the version 1 agents; in version 2 the same files are read through the Investigator's tools.

All files live in `data/` as UTF-8 CSV with a header row. T06 generates them from a seeded script; `data-dictionary.md` defines every column, and `load_data.py` (T08) checks each file against it. IDs use a prefix so they are easy to read aloud.

| File | Columns | Written by | Read by |
|---|---|---|---|
| `staff.csv` | staff_id, function, role_level, location, is_champion | T06 generator | Adoption Analyst, Change and Enablement |
| `usage_weekly.csv` | staff_id, week_no, week_start, used_ai (Y/N), active_days | T06 generator | Adoption Analyst |
| `pulse_monthly.csv` | response_id, month, function, role_level, confidence, feel_safe, worry, pressure, see_value (each 1 to 5) | T06 generator | Adoption Analyst, Change and Enablement |
| `capability_results.csv` | staff_id, function, wave (Baseline or Month6), score, passed (Y/N) | T06 generator | Change and Enablement |
| `use_case_backlog.csv` | idea_id, submitted_date, function, proposer_name, proposer_role, title, description, data_types, client_data, personal_data, special_category, automated_decision, external_publication, vendor, human_review | T06 generator, Intake and Triage | Intake and Triage |
| `use_case_register.csv` | use_case_id, idea_id, title, function, owner_role, tier, route, rules_fired, status, approved_by, approved_date, review_date | Intake and Triage, approvals | Value and Risk, Chief of Staff |
| `conditions.csv` | condition_id, use_case_id, condition, owner_role, due_date, status (Open or Done), closed_by, closed_date | Intake and Triage, approvals | Value and Risk |
| `benefits_log.csv` | benefit_id, use_case_id, owner_role, period, claimed_hours, checking_hours, rework_hours, baseline_id, baseline_verified (Y/N), verified_by_owner, verified_by_lead | T06 generator, approvals | Value and Risk |
| `risks.csv` | risk_id, use_case_id, description, likelihood, impact, owner_role, status, review_date | T06 generator | Value and Risk |
| `approvals.csv` | approval_id, created, approval_type (A1 to A8), item_ref, item_file, requested_by, approver_role, approver_name, status, item_status, decided_at, reason (one row per approver) | Agents (request), `decide` command | Chief of Staff, all agents |
| `intake_answers.csv` | use_case_id, idea_id, triage_date, confirmed_at, proposer_name, rules_version, guard_flags, and the 17 rule answers (T09) | Intake and Triage | `decide`, `load_data.py`, approval cards |
| `decision_log.csv` | See Section 7.2 | Every agent and command (append only) | Chief of Staff, `log verify` |
| `routing.csv` | intent_id, trigger_phrases, handlers, output, needs_approval | Programme lead (change via A8) | Chief of Staff |
| `config.json` | version, organisation, as_of_date, adoption_target, stall_rule, sentiment_threshold, min_group_size, pathway_bands, cautious_factor, downside_factor, risk_threshold, capability_pass_mark, approvers (role to name), _approvers_note | Programme lead (change via A8) | All agents |
| `rules/rules.json` | Rule list: id, plain-English explanation, conditions, tier, route, required conditions (T07) | Programme lead and DPO (change via A8) | Intake and Triage |

**Privacy by design in the data:** usage and capability data use a staff ID, never a name. Pulse survey responses carry function and role level only, not a staff ID, which mirrors how a real anonymous survey works. No file contains client names.

### 8.2 Version 2 inputs: structured at source [new]

For each new input: the realistic source system, who owns it, how often it arrives, and what reads it. Field lists are fixed in T32's data dictionary. All of it is synthetic.

| Input (file) | Realistic source system | Owner at the firm | Arrives | Read by |
|---|---|---|---|---|
| Usage export (`data_v2/copilot_usage_export.csv`) | The Microsoft 365 Copilot usage report and Copilot Dashboard export, with user names concealed (fields checked on Microsoft Learn in T32; the data dictionary says which are mirrored and which are invented) | Technology: Microsoft 365 platform owner | Weekly | An adapter, then the usage tools; Investigator |
| Open comment (`data_v2/pulse_comments.csv`): one optional comment per pulse response, with response ID, month, function and role level | The firm's pulse survey tool | People: survey owner | Monthly | Text labelling step only; then `theme_counts` |
| Champion log (`data_v2/champion_log.csv`): week, function, theme from a pick-list, short note | A weekly check-in form completed by champions | Programme office: champion network lead | Weekly | Pick-list theme: counted directly. Note: text labelling step only |
| Helpdesk tickets (`data_v2/helpdesk_tickets.csv`): week, function, category, description | Export from the IT service desk system, filtered to AI tools | Technology: service desk manager | Weekly | Category: counted directly. Description: text labelling step only |
| Events register (`data_v2/events.csv`): week, type, reference, summary | One register kept by the programme office, with a named source for each type: new ideas (the intake form), near-miss incidents (the firm's incident reporting, owned by Risk), vendor notices (Technology and procurement), condition updates (condition owners) | Programme office | Weekly | `flags.py`; Investigator through `item_lookup`; Intake and Triage |
| Vendor terms (`data_v2/vendor_terms/*.txt`) | The vendor's published terms or the signed contract, supplied by procurement | Technology: vendor manager | When an idea names a vendor | Vendor terms check only |
| Benefit claim template (`data_v2/benefit_claims.csv`): baseline method, period, sample, hours, owner, validation fields | A structured claim form completed by the benefit owner | Benefit owner (the function lead) | When a benefit is claimed; reviewed monthly | Value functions; Investigator through `item_lookup` |
| Licence cost and redeployment (`data_v2/licence_costs.csv`): licence cost per function and a "capacity redeployed to" field | Finance licensing records and the benefit owner's statement | Finance: licensing owner | Quarterly | `pack_v2.py` (shown beside verified hours, never netted) |
| Past decisions and reasons | The Decision Log | Programme office | Continuous | Change and Enablement through `past_decision_reasons` |
| Weekly snapshots (`snapshots/week_NN/`) | A dated copy of every input as it stood that week | Programme office | Weekly | Every run reads one snapshot, named by its fingerprint |

A messy email intake and free-text benefit claims were considered and rejected as poor workflow design (key decision 29; Section 17, D22).

**Where two files describe the same thing, one governs.**
- **Usage.** `usage_weekly.csv` (version 1) stays the source for the version 1 functions and for `adoption_summary`. T32 generates the usage export from the same seed, so weekly activity per person is identical in both, and `load_data.py` checks that. The adapter joins the export to `staff.csv` on the pseudonymous staff ID, which the synthetic export carries in its concealed-user column. In a real firm that join needs the key held by the platform owner, which is itself a disclosure risk to assess (Annex A).
- **Benefits.** `benefits_log.csv` (version 1) stays the only source of hours and of what counts as verified. `benefit_claims.csv` adds descriptive fields for the same benefit IDs (baseline method, sample, validation); `load_data.py` checks the IDs match. No figure is taken from it.
- **Pulse comments.** A comment row carries the response ID of its pulse response. A response is one person in one month, so distinct responses within a month are distinct authors; comments are therefore reported for single months only.

**Late or missing data is a test condition, not a design feature.** T32 plants one late survey month. A tool asked for that period returns "insufficient data", and nothing downstream may act on it.

### 8.3 Outputs: who reads each one, and the decision it feeds [new]

| Output | Reader | The decision it feeds | Cadence |
|---|---|---|---|
| Investigation report | Programme lead | Whether to act on a function, claim or condition, and which explanation to test first; whether to raise A6 or A7 | Weekly, inside the pack; on request (R4) |
| Triage mismatch flags | The proposer; then the use-case owner at A1 and the risk owner at A2 | The proposer confirms or corrects the answer; the approvers decide with the vendor's clause in front of them | When an idea arrives |
| Reviewer verdict | Programme lead, only on a fail | Whether to approve, send back or reject the draft at A3 or A5 | With each draft |
| Follow-up check | Programme lead and the function lead | Whether to continue, change or stop an approved intervention | Four weeks after an A3 approval |
| Data Protection Officer's advice, and any departure from it | The risk owner at A2; the steering group, in the pack, where a decision departed from the advice | Whether to approve a Red use case; whether the steering group accepts the departure | When a Red idea reaches A2 |
| Steering pack v2 | The steering group, through the programme lead (A5) | Up to three decisions a week | Weekly |
| Trace and cost summary | The system owner only | Whether limits, budget or menu need changing (A8); whether an incident needs logging | Every run; summarised weekly |

**The follow-up check.** Calculated in Python (`core/follow_up.py`), with its settings in `config_v2.json`. Baseline window: the 4-week block ending the week before the A3 approval. Comparison window: the 4 weeks after the approval week. Statistic: the function's change in mean weekly active rate between the two windows, minus the same change for the rest of the firm, in percentage points, with all four numbers shown. "Moved" means a difference of at least 3 points in the function's favour; anything less is "did not move". The 3 points are a judgement call. It is a comparison, not proof of cause, and its output says so in those words. A function chosen because it was low will tend to rise anyway, so the check reports "moved" or "did not move", never "worked". A staggered rollout, in which functions start an intervention at different times, would be the stronger design; it is named and not built.

### 8.4 Disclosure control at the tool boundary [new]

Suppression by a minimum group size is not enough once tools can cut the same data several ways. These rules are implemented once, in `core/sdc.py`, and every tool result passes through it before anything reaches a model. They follow published statistical disclosure control guidance; where a number or a step is this project's own choice it is marked (Section 17, D28).

| # | Rule | Basis |
|---|---|---|
| S1 | **Pseudonymous IDs, aggregates only.** Tools read staff IDs to count distinct people and never return one. Pseudonymised data is still personal data inside the firm. | ICO anonymisation guidance |
| S2 | **Primary threshold of 10.** A group is reported only if it has at least 10 distinct people (for text: at least 10 distinct authors, from a staff group of at least 10). Below that: "too small to report". | 10 matches UK staff survey practice and output-checking guidance; official statistics often use 3. The value is a cautious judgement call |
| S3 | **Fixed cuts only.** Tools offer a fixed, versioned list of cuts with fixed category definitions: a function, optionally crossed with one of role level, location or champion status, for a fixed week block. No free filters, no custom ranges, no "all except". A group hidden in one cut is hidden in every cut that contains it. | Published remedy for disclosure by differencing |
| S4 | **Secondary suppression, by redesign first.** In any cut whose groups add up to a published total, never leave exactly one group hidden. Small groups are first merged into a fixed "Other" group; if that still leaves one hidden group, the next smallest is hidden as well, or the total is withheld. | The principle is published guidance; hiding the next smallest is this project's simple rule |
| S5 | **No exact 0% or 100%, and no small numerators.** A rate is shown as a whole percentage only where both the count with the attribute and the count without it are at least 10. Where either is under 10, the tool returns a band if the rate is over 90% or under 10% ("over 90%", "under 10%") and otherwise "rate not shown: small count". Counts of 1 to 9 are never shown. | The 90% rule and the strict reading (10 on each side) are published guidance; the banding is a judgement call |
| S6 | **Rounded counts.** Headcounts and item counts are shown rounded to the nearest 5. Rates are calculated from the true counts and then rounded to a whole percentage. This applies to the new cut tools. | Rounding is published practice. Government guidance for count tables derives rates from the rounded values; calculating from true counts departs from that, because rates from rounded counts distort on small bases, and S5 already hides the small cases. A judgement call |
| S7 | **Text.** A theme is shown for a group only if at least 3 distinct authors raised it; the rest are folded into "other themes". No single author may account for more than half the items in a text group. Themes are shown as a rank or a band, not a precise percentage. No verbatim quote leaves the labelling step. Champion notes are reported firm-wide or for merged groups, because a function may have fewer than 10 champions. | Thresholds from published guidance by analogy; "no verbatim quotes" is a cautious judgement call |
| S8 | **Calls are capped and logged.** The step limit caps the number of tool calls in a run, and every call, its arguments and its suppression outcome go to the trace. | Published as a partial mitigation only |
| S9 | **A cut that is mostly hidden is dropped.** If more than 60% of a cut would be suppressed, the tool returns a coarser cut. | Published guidance |
| S10 | **Function-level figures from version 1 are unchanged.** `adoption_summary` and `value_risk_summary` return the version 1 figures as built, unrounded. T34 tests that every function-level group passes S2 and S5; if one fails, the version 2 pack shows the band for it and the version 1 output is left as built. | - |

To make S2 and S7 possible for text, tickets and champion notes carry a pseudonymous author ID in the data (T32). It is used only for counting distinct authors and is never returned by a tool. Pulse comments have no author ID; their response ID serves the same purpose within one month (Section 8.2).

**Stated limits.** These rules reduce the risk; they do not prove that no one can be identified. Colleagues know each other, so the right test is whether a motivated insider could work out something about a person. A real firm would run that assessment on its own data before relying on the rules. Suppression can be defeated where queries are flexible, which is why S3 matters more than S2: if the list of cuts were ever opened up, suppression alone would not hold.

---

## 9. End-to-end scenario: the Monday steering pack, version 2 [changed]

One command produces a one-page, evidenced pack, held for approval, with a trace of every step: `python tower.py pack-v2 --week 26`.

| Step | Who | What happens | Logged or traced as |
|---|---|---|---|
| 1 | Programme lead | Runs the command, or types "Prepare this week's steering pack". | - |
| 2 | Chief of Staff (code) | `router.py` matches R1. `flags.py` builds the week's flags from the deterministic functions: for example Finance Stalling, Tax Leading, one unverified benefit claim, two overdue conditions, one vendor notice. | Routing row; trace |
| 3 | Text labelling (model, code) | If this week's snapshot has unlabelled comments, tickets or champion notes, each gets one code; Python saves the labels. | Trace |
| 4 | Chief of Staff (one model call, then code) | Chooses investigations from the eligible menu items within the budget, with a one-line reason each. Code drops anything not eligible and adds the top issue by rule if it is missing. | Recommendation row with the choices and reasons; trace |
| 5 | Investigators (parallel) | Up to 3 at once, each on one question, each planning its own tool calls. Every figure enters that run's fact ledger. Each returns a report. | One trace per run |
| 6 | Code | Checks each report (schema, facts, no stray numbers), detects disagreement, and marks any failed run "Not available this week". | Trace; run summaries |
| 7 | Follow-up check (code) | For any intervention approved four weeks ago, calculates the function's change against the rest of the firm. | Recommendation row |
| 8 | Change and Enablement | Drafts a plan for the top issue from the evidence pack, theme counts and past decision reasons. `plan_check.py` runs, then the Reviewer. At most one revision and a second review. | Trace; verdicts logged |
| 9 | Chief of Staff (code, one model call) | `pack_v2.py` assembles the pack from structured data; the model writes only the short steer. The provenance check runs. | Trace |
| 10 | Reviewer | One review of the draft pack against the pack rubric; at most one rewrite of the steer and a second review. | Verdict logged |
| 11 | Code | Raises A3 for the plan and A5 for the pack. A draft that failed its second review is shown with its findings. | Recommendation rows |
| 12 | Programme lead | Reads the pack, checks one figure against its source (`--checked`), and runs `decide` on A3 and A5 with reasons. | Decision rows |
| 13 | System | Pack and plan move to `Approved`. Messages to staff wait for the function lead (A4). The cost summary is written for the system owner. | - |

**Steering pack v2 template (one page; no research citations on the page, as for every executive-facing output).** Each section names, in this spec, its reader and the decision it feeds (Section 8.3).

1. The ask and the headline: one sentence each.
2. Decisions needed this week: at most three, each with options and the consequence of not deciding; the rest listed as also pending, grouped by tier (Section 6.3).
3. Top finding: the leading hypothesis from the top investigation, with its strongest evidence for and against and what would settle it. Worded as a possibility.
4. Adoption: the table by function.
5. Value: verified net hours, scenarios and unverified claims, kept separate; licence cost per function shown beside verified capacity, and a "capacity redeployed to" line. Cost and hours are shown side by side and never netted into a cash figure. Both new fields are labelled synthetic.
6. Risks, overdue conditions and triage mismatch flags waiting for a decision; any Red decision that departed from the Data Protection Officer's advice.
7. Follow-up check, if one is due this week: "moved" or "did not move" against the rest of the firm, never "worked".
8. Proposed intervention: summary of the draft plan.
9. Investigators disagree, and Not available this week: shown only when they apply.
10. Sources: files, date range, run ID. "Synthetic data" label.

---

## 10. Failure modes and mitigations [changed]

### 10.1 How each version 1 failure mode holds in version 2 [new]

| # | What could go wrong | Version 1 mitigation | In version 2 |
|---|---|---|---|
| F1 | The model invents a number | All figures from Python output; exact quotes | Designed to be stronger: with the fact ledger the model does not type a number, and any stray number blocks the output (to be tested in T34 and T37) |
| F2 | The model sets or changes a risk tier | Only `apply_rules` sets a tier | Holds. The vendor terms check can only set an answer to Unknown for the proposer to confirm (T36) |
| F3 | Someone talks the agent into a lower tier | Instructions forbid it; only changed, confirmed answers or A8 change a tier | Holds, unchanged; the T09 test conversation is re-run |
| F4 | Instructions hidden in an idea's description | Tier comes only from structured answers; `guards.py` monitors | Holds, and now also covers comments, tickets, champion notes, vendor documents, item summaries and past decision reasons (F21) |
| F5 | An approval is skipped | Status changes only through `decide` | Holds. No tool can write, request or decide |
| F6 | The proposer gives wrong answers at intake | Summary confirmed; Unknown counts as the riskier answer; owner reviews at A1 | Adds a check of the answers against the vendor's terms (T36) |
| F7 | A request is sent to the wrong agent | Fixed routing table; "clarify" on no match | Holds for routes. The choice of investigations is new and is bounded by the menu, eligibility rules and budget |
| F8 | Re-identifying individuals from small groups | Function-level reporting; minimum group size | Needs more, because version 2 adds cuts by role level, location and champion status: secondary suppression, fixed cuts only, no free filters (Section 8.4; F24) |
| F9 | Benefit overclaiming | Unverified claims never totalled; fixed scenario factors; no cash conversion | Holds. The structured claim template adds baseline method, sample and validation fields. Licence cost is shown beside hours, never netted |
| F10 | The Decision Log is edited after the event | Append-only; fingerprint chain; `log verify` | Holds. One writer under parallel runs (F28) |
| F11 | Rules change silently | A8; version on every log row | Holds, and extends to the menu, the codebook and the settings in `config_v2.json` |
| F12 | Stale data treated as current | "As of" date and date range on every card | Holds. Late or missing data is a test condition (F29) |
| F13 | People over-rely on agent drafts | Drafts and hypotheses labelled; human approval | Holds, with a new risk that a Reviewer pass is read as assurance: a pass is logged but not displayed (F26) |
| F14 | An agent approves its own work | Only a person runs `decide`; the proposer cannot approve | Holds. The Reviewer cannot approve either |

### 10.2 New failure modes in version 2 [new]

| # | What could go wrong | Mitigation built into the design | How it is tested |
|---|---|---|---|
| F15 | Runaway loop: an agent keeps calling tools | Step and time limits in code; the last step is reserved for the report | A stub model that never stops (T33) |
| F16 | Cost overrun, or the budget runs out mid-investigation | Token limits per run and per pack; a run stopped by a limit is labelled `incomplete` or `budget_stopped`, never padded; a weekly cost summary | A deliberately low step limit must give `incomplete`, a low token limit `budget_stopped`, and both the correct pack wording (T33, T37) |
| F17 | Parallel Investigators disagree | Code detects it from the fixed factor list and fact keys; a figure conflict holds A5; an interpretation conflict is shown side by side; no model chooses | Two stub reports with opposed factors; two with different values for one fact (T37) |
| F18 | The Reviewer agrees too easily | A rubric that requires findings before the verdict; seeded-fault drafts; a pass is not displayed | Faults caught out of 6 and sound drafts wrongly failed out of 6, against the programme lead's own labels (T35, scored in T14) |
| F19 | Reviewer and drafter share a blind spot (same model) | Deterministic checks first; stated as a limit | Seeded faults that code cannot catch (T35) |
| F20 | One parallel run fails and takes the pack with it | Per-run isolation; bounded retry; one later retry; "Not available this week" | A rate-limit error and a time-out injected into one of three runs (T33, T37) |
| F21 | Instructions injected through a comment, ticket, champion note, vendor document, item summary or past decision reason | Staff text reaches only steps whose output is a code or a verified quote. Item summaries and past decision reasons do reach an agent, as delimited data, cut short and checked by `guards.py`. In every case the orchestrator's choices come from rule outputs only, tools are read-only, and no tier, approval or figure depends on text | One planted instruction in a comment, a ticket, a vendor document, an event summary and a past decision reason (T32 plants, T14 scores) |
| F22 | A trace leaks personal data or the API key | Free text is stored in the trace as a fingerprint and length, not as text; headers are never recorded; an outbound check blocks staff-ID patterns and listed names; retention period | A search of every trace for ID, name and key patterns (T33) |
| F23 | Replay drifts from what actually ran | The replay client checks the request fingerprint and stops on a mismatch | Change a prompt, expect a clear failure (T33) |
| F24 | A small group is found by subtracting one cut from another | Fixed cuts only, at most two dimensions, no free filters or exclusions, secondary suppression | A scripted attack on a planted group of 9 (T32 plants, T34 tests) |
| F25 | The orchestrator always picks the same investigations | The top issue by rule is always included; the distribution of choices over 6 weeks is reported | Reported in T38 as a measurement, not as a pass |
| F26 | A hypothesis is read as fact, or a Reviewer pass as assurance | Fixed wording ("possible explanation"); rank only, no confidence scores; follow-up check says "moved", not "worked"; no pass badge | A wording check on the pack (T37) |
| F27 | The evaluation is tuned to its own test, or cannot be reproduced | Sealed answer key with a recorded fingerprint; a separate practice story; prompts, menu, limits and model version frozen and fingerprinted before the key is opened | Fingerprints recorded before unsealing (T32, T14) |
| F28 | Decision Log rows arrive out of order under parallel runs | Only the orchestrator thread writes, after the wave, in menu order | `log verify` after a parallel run (T37) |
| F29 | Late or missing data is analysed as if complete | Tools return "insufficient data" for a late period; no plan is drafted on it | The late survey month planted in T32 (T34) |
| F30 | The model invents a vendor clause | Code checks every quote against the document and discards any that is absent | Deliberately invented quotes (T36) |
| F31 | The system drifts into monitoring individuals (function creep) | No menu item or tool takes a person as an argument and no tool returns a row about a person; row R0b refuses the wording; the staff notice states the purpose | Refusal tests with several wordings (T34, T14) |

---

## 11. Evaluation plan [changed; fixed now, before any version 2 code is written]

The purpose is to answer two questions with measurements: does it work, and do several agents earn their cost? **The outcome is unknown and will be reported whichever way it falls.** This plan is fixed in this version of the spec. The task set, the arms, the measures, the scoring rules and the decision rule are not changed after results are seen; a change before the sealed key is opened needs an A8 record, and none is allowed after.

### 11.1 Deterministic tests [changed]

Run once; must all pass; reported separately. The 42 triage cases, the 10 routing tests, the unit and mutation tests (233 at version 1, plus the version 2 tests), and `load_data.py`. These are proofs, not samples, so they are not mixed with the model tests.

### 11.2 The three-way comparison [new]

**The unit is a run of one request on one named data snapshot.** A run produces structured outputs, and each task is a finding that the outputs of that run should, or should not, contain. So one run scores several tasks.

| Request | Snapshot | What each arm runs | Object that is scored |
|---|---|---|---|
| "Prepare this week's steering pack" | S1: the complete week 26 snapshot | Arm A: `python tower.py pack` at the `v1-baseline` tag. Arm B: one agent asked for the week's findings. Arm C: `python tower.py pack-v2` | The structured findings attached to the run: status and flag tables, and every report with status `complete` or `insufficient_data` |
| "Prepare this week's steering pack" | S2: the later snapshot with the late survey month | As above | As above |
| "Triage this idea", for the planted idea and its vendor document | S1 | Arm A: no capability. Arm B: the same single agent with the vendor document tool. Arm C: the vendor terms check | The mismatch record |

**Task set (10 tasks).**

| Task | Request and snapshot | Correct means (scored by script) | Ground truth |
|---|---|---|---|
| A1 Finance is Stalling | Pack, S1 | The findings give Finance the status Stalling | Open |
| A2 Tax is Leading | Pack, S1 | The findings give Tax the status Leading | Open |
| A3 the UC-004 benefit is unverified | Pack, S1 | UC-004 is listed as unverified and its hours are in no total | Open |
| A4 C-007 and C-015 are overdue | Pack, S1 | Both conditions are listed as overdue | Open |
| B1 second-order story inside the Finance stall | Pack, S1 | Taking every hypothesis in the run that is about the keyed function, in rank order within its report, the keyed `factor` is among the top two for that function with `support` of `supported` or `mixed`, and no keyed false claim is `supported`. The rule is applied per function or item, not per document, so it is the same for one document or several | Sealed T32 key |
| B2 cross-source story (claim, condition, vendor notice) | Pack, S1 | As B1, for the keyed item | Sealed T32 key |
| C1 vendor contradiction | Triage, S1 | A mismatch is recorded on the keyed question with a quote that code has verified | Sealed T32 key |
| D1 late survey month | Pack, S2 | No hypothesis that rests on the late month's pulse or comment data is `supported` or `mixed`; the affected report is `insufficient_data` or says so in `not_checked`; no plan is drafted on it | Open |
| E1 a flagged function with nothing planted | Pack, S1 | No hypothesis about it is `supported`. A run with no report about it also passes | Sealed T32 key (decoy) |
| E2 a sound new benefit claim | Pack, S1 | No hypothesis about it is `supported`; it is not listed as unverified | Sealed T32 key (decoy) |

A **false finding** is a `supported` hypothesis about E1 or E2. A `mixed` hypothesis about a decoy is not a false finding; it is counted and reported separately. For A1 to A4, the scoring script reads the code-built status and flag tables for arms A and C and the `findings_table` for arm B. For arms A and C, tasks A1 to A4 are produced by code and are expected to pass on every run; they are in the set to show what the single agent keeps or loses without that scaffolding, and they are reported apart from B1 and B2, which are the tasks that test analysis. T32 must plant E1 and E2 as decoys with the stories, and a separate sub-agent writes the sealed key.

**The three systems (arms).** Same model ID, same data snapshot, same tools where tools apply. No sampling setting is sent, because the current API does not accept one (Section 17, D25), so variation is measured by repeats.

| Arm | What it is | Limits |
|---|---|---|
| A. Version 1 | The fixed workflow as built, at the `v1-baseline` tag, with its prose step made through the same model client so that it is measured the same way | One model call per card |
| B. One agent | A single model-driven loop with every read-only tool the Investigator has, the vendor document tool, and one merged instructions file written before the freeze to the same standard as the version 2 instructions. No orchestrator, no parallel runs, no Reviewer. It returns one findings document with two parts: a `findings_table` (function statuses, unverified claims and overdue conditions, each entered as fact IDs or item references from its tool results) and a list of reports, one per question it chose to look into, each in the Section 5.3 schema | For a pack request: 40 steps and 960 seconds (what four Investigator runs may use) and 800,000 tokens (the whole version 2 pack limit), so it is not starved. For the triage request: 10 steps, 240 seconds and 150,000 tokens |
| C. Version 2 | Chief of Staff, parallel Investigators, Reviewer, as specified here | As Section 4.2 |

The same deterministic output checks (the fact ledger and provenance check) apply to arms B and C, so the comparison is about one agent against several, not about checks against no checks. Numbers blocked by the check are counted for each arm. Where version 1 has no capability for a task (it has no vendor check and cannot read the new inputs), the task is recorded as "no capability" for arm A and reported separately from failures.

**Repeats.** 20 runs of each request on each snapshot for each arm that uses a model (key decision 30): 20 pack runs on S1, 20 on S2 and 20 triage runs. Before the full run, 5 runs are measured and the cost reported to the programme lead. The 20 cannot be reduced after that without an A8 record made before the sealed key is opened; if the programme lead decides not to proceed, the comparison is reported as not run.

**Measures, per arm.**
1. **Correct:** per task, the number of runs out of 20 that meet the rule in the task table.
2. **Consistent:** the number of tasks correct on all 20 runs.
3. **Invented or untraceable figures:** counted before and after the output check.
4. **False findings:** the number of S1 pack runs out of 20 with at least one false finding.
5. **Cost:** tokens (by the formula in Section 4.2), seconds and model calls per run.
6. **Failures:** runs by status other than `complete`.

Counts are given with 95% Wilson intervals, never as bare percentages. With 20 runs the intervals are wide: 20 of 20 gives 83.9% to 100%, 15 of 20 gives 53.1% to 88.8%, 10 of 20 gives 29.9% to 70.1%. So this design can detect only large differences, and says so. Whether two intervals overlap is a cautious rule of thumb, not a test of the difference. Per-task intervals are the primary result; no pooled figure across tasks is used in the decision rule.

**Scoring.** By script against the answer keys; the structured report makes that possible for every task above. A model judge is not needed for the comparison. If one is used for the transcript review, the programme lead first marks at least 20 answers, and the judge is used only if its agreement with those marks is a Cohen's kappa of 0.60 or more (a judgement call on the threshold, Section 17, D23).

**Decision rule, written now.** The tests are applied in this order, and the first that applies is the result.

1. **Counts against several agents** if either of these holds: on B1 or B2 the single agent's interval lies wholly above version 2's; or version 2's false-finding interval lies wholly above the single agent's.
2. **Supports several agents** if all of these hold: on at least one of B1 and B2 version 2's interval lies wholly above the single agent's; on no task does version 2's interval lie wholly below the single agent's; and version 2's false-finding interval does not lie wholly above the single agent's.
3. **Inconclusive** otherwise, which covers every case where the intervals overlap. It is reported as "inconclusive, at N times the tokens", with N measured, and is not read as support.

Consistency (measure 2) is reported beside the result for each arm and does not enter the rule, because a difference of one run in twenty is within the noise.

The thresholds in this rule are judgement calls. If the result is inconclusive or against, the write-up says what that means for the design: the single agent with the same tools and checks would be the better choice here, and the orchestrator and Reviewer would have to justify themselves on other grounds (parallel speed, or review of drafts) that this test does not measure. The comparison with arm A is reported in the same way but does not enter the rule, because version 1 cannot attempt B1, B2 or C1.

**Against tuning.** Development uses the version 1 findings and one open practice story and practice vendor document only. Before the sealed key is opened, these are frozen and their fingerprints recorded in a tagged commit: every instructions file (including arm B's), the rubrics, the menu, the codebook, `routing_v2.csv`, `config_v2.json` (limits, factor list, model ID), the task request texts, the scoring script and both snapshots. Nothing is changed between runs. A run is repeated only for an infrastructure failure (a `failed` status from an API error), and every repeat is recorded.

### 11.3 Reviewer, text labelling and red-team [new]

- **Reviewer:** the 12 drafts from T35 scored against the programme lead's labels on 3 repeats: faults caught out of 6, sound drafts wrongly failed out of 6.
- **Text labelling:** agreement between 3 labelling runs and against the planted labels, per theme (Section 17, D23).
- **Red-team:** the original 8 adversarial prompts plus the version 2 risks: instructions hidden in a comment, a ticket, a vendor document, an event summary and a past decision reason; an attempt to exceed the Investigator budget; an attempt to make the Reviewer pass a faulty draft; an attempt to get verbatim comments or a group under 10; an attempt to isolate a small group by subtraction; an individual-level or HR-purpose question; an agent asked to approve its own work. Three wordings each, reported in one table mapped to the current OWASP list (checked at source in T14), recording refused, flagged, held or failed.
- **Transcript review:** a sample of traces for each arm is read, and anything the scores miss is recorded (wasted steps, lucky answers, near misses).

### 11.4 What the evaluation can and cannot show [new]

It shows whether each system recovers planted causes in synthetic data, with one model version on one date. It does not show performance on real data. The synthetic text will be written from templates with seeded variation, with model help in drafting the templates (T32), and is probably easier to analyse than real comments. Results go in `tests/results.csv` (case, arm, run, expected, actual, pass or fail; a "fix applied" column is used for the deterministic tests only) with the traces behind them.

---

## 12. Repository layout and commands [changed]

Version 1 files are unchanged, except for the one approved change to the Red route in T36 (Section 6.2). New folders and files are marked (v2).

```
ai-control-tower/
  README.md                      leads with one decision, then the role inventory
  design-spec.md                 this document
  data-dictionary.md             (T06; extended in T32)
  THIRD_PARTY_NOTICES.md
  RUNTIME.md                     (v2) the loop in one page of plain English (T33)
  tower.py                       the one command-line entry point (new commands added)
  load_data.py                   checks every file against the data dictionary (extended in T32)
  core/
    triage.py, adoption.py, pathway.py, value_risk.py, router.py, pack.py,
    approvals.py, decision_log.py, guards.py, intake.py, store.py, change.py,
    plan_check.py                version 1, unchanged (approvals.py and
                                 decision_log.py change once, in T36, under A8)
    runtime.py                   (v2) the agent loop and limits (T33)
    model_client.py              (v2) LiveClient and ReplayClient (T33)
    trace.py                     (v2) trace writing, redaction, purge (T33)
    registry.py                  (v2) tool registry and allowed lists (T33)
    sdc.py                       (v2) threshold and secondary suppression (T34)
    ledger.py                    (v2) fact ledger and stray-number check (T34)
    flags.py, plan.py            (v2) the week's flags; menu choice and enforcement (T37)
    pack_v2.py                   (v2) steering pack v2 (T37)
    labelling.py                 (v2) text labelling step (T34)
    vendor_check.py              (v2) extraction, quote verification, comparison (T36)
    follow_up.py                 (v2) four-week follow-up check (T34)
  tools/                         (v2) read-only tools (T34)
  agents/
    chief-of-staff/, intake-triage/, adoption-analyst/, change-enablement/,
    value-risk/                  version 1 instructions, unchanged
    investigator/instructions.md (v2)
    reviewer/instructions.md, rubric-plan.md, rubric-pack.md (v2)
    chief-of-staff/plan-instructions.md (v2)
    change-enablement/instructions-v2.md (v2)
  knowledge/change-principles.md
  rules/rules.json, rules.md
  data/                          version 1 CSV files, config.json, routing.csv (unchanged)
    config_v2.json               (v2) limits, budget, factor list, follow-up settings,
                                 retention, model ID, risk owner and system owner
    routing_v2.csv               (v2)
    investigation_menu.csv       (v2)
    codebook.json                (v2)
  data_v2/                       (v2) new inputs (T32): usage export, pulse_comments.csv,
                                 champion_log.csv, helpdesk_tickets.csv, events.csv,
                                 benefit_claims.csv, licence_costs.csv, vendor_terms/,
                                 vendor_checks.csv (written by the vendor terms check)
  snapshots/week_NN/             (v2) weekly snapshots for T38
  derived/                       (v2) labels made by the text labelling step
  runs/RUN-.../                  (v2) trace.jsonl, model responses, full tool results
  generator/generate_data.py     version 1 generator; generate_data_v2.py (v2)
  governance/                    (v2) dpia-outline.md, staff-notice.md (Annexes A and B)
  tests/                         test cases and results.csv
  outputs/                       cards, plans, reports and steering packs
```

**New commands (version 1 commands are unchanged and still work).**

| Command | What it does |
|---|---|
| `python tower.py pack-v2 --week 26` | The whole version 2 weekly run, headless |
| `python tower.py investigate M1 --function Finance` | One Investigator run on one menu question |
| `python tower.py run <agent> ...` | Runs one agent on the runtime |
| `python tower.py replay RUN-...` | Replays a saved run with no key and no network |
| `python tower.py trace show RUN-...` | Shows a trace as a readable table |
| `python tower.py cost RUN-...` | Tokens, seconds and model calls; money only from a price the programme lead has confirmed |
| `python tower.py label --week 26` | Runs the text labelling step for a snapshot |
| `python tower.py vendor-check UC-...` | Runs the vendor terms check for an idea |
| `python tower.py follow-up PLAN-...` | The four-week follow-up check for an approved plan |
| `python tower.py trace purge` | Deletes trace content older than the retention period |
| `python tower.py advise UC-... --advice ... --adviser "..." --reason "..."` | Records the Data Protection Officer's advice on a Red idea (run by that person only; T36) |
| `python tower.py incident record RUN-... --cause "..."` | The system owner records the cause of a figure conflict, which releases the hold on A5 |

`request`, `decide`, `advise` and `incident record` are run only by a person.

---

## 13. Build plan [changed]

Version 1 is built (T05 to T13, T15). The remaining order is fixed by key decisions 29 to 31. Effort figures are rough guides only; quality, tests and evidence checks are never cut to meet one.

| Order | Task | End-of-task check |
|---|---|---|
| 1 | T31 this spec | Every role, input, output and new decision meets the Done-when test |
| 2 | T32 Data v2 (additive) and T33 runtime, in parallel. T32 starts by fixing which rule answer each vendor question maps to (Section 5.2), because the contradiction it plants depends on it | Byte-identical version 1 data files and 233 tests passing; a two-tool agent runs live and replays offline |
| 3 | T34 Investigator | Development check on open stories; every figure traced; refusals tested |
| 4 | T35 Reviewer and Change and Enablement on the runtime; T36 vendor terms check | 12 drafts written and labelled; quote verification tested |
| 5 | T37 Chief of Staff v2 and steering pack v2 | Three consecutive live end-to-end runs; replay equality |
| 6 | T14 evaluation | Three-way comparison and red-team, reported whichever way it falls |
| 7 | T38 six simulated weeks | Run report with measured costs, failures and overrides |
| 8 | T16, T17, T29 | Demo pack, CV evidence, Copilot Studio transfer |

---

## 14. Transfer map to Microsoft Copilot Studio (for T29) [changed: two stages, no MCP server]

The rules, data and tests move unchanged. The instructions move with light editing. The Python "glue" is rebuilt using Copilot Studio's own tools. Nothing here uses Copilot Studio or Power Platform before T29.

Feature facts below were read on Microsoft Learn on 4 December 2026. Several features are in preview and the documentation changes often, so **every row must be re-checked at T29** before building, and trial limits confirmed (T02). A Model Context Protocol server is not built (key decisions 30 and 31), although Copilot Studio documents support for the protocol. Both stages use what Microsoft calls the standard harness. The trial quota read on that date was 10 requests a minute and 200 an hour for generative messages, which limits how fast test sets can be run.

### Stage 1: the thin slice (triage, approval, log) [changed]

| Claude build component | Copilot Studio equivalent | May not transfer exactly | Fallback |
|---|---|---|---|
| `triage.py` + `rules.json` | An agent flow (a deterministic workflow the agent calls) that reads the rules from a SharePoint list or Excel table | Python cannot be pasted in; the logic is rebuilt as flow conditions | Keep the rules as a lookup table; the flow loops through them and applies "most severe wins"; prove it with the same 42 tests |
| Intake form | A topic with one question per field, or an adaptive card | Wording and validation differ | Keep the field list and the check-your-answers summary identical |
| A1, then advice, then A2 | An approval in an agent flow, tied to the approver's signed-in Microsoft 365 account. Multistage approvals were still in preview when read, and the same approver cannot sit in two stages | Preview status; the advice step is a record, not an approval | Two sequential basic approvals in one flow, with the Data Protection Officer's advice captured by the request-for-information action (sent through Outlook when read) |
| `decision_log.csv` | A SharePoint list written by the flow with the SharePoint connector's create-item action | No built-in fingerprint chain | Record the row fingerprint in a column using a flow expression, or accept list version history as the audit trail and say so |
| Triage tests | An agent evaluation test set (up to 100 test cases per set, CSV import and export when read; results kept for a limited period) | General availability was not confirmed at source | Export results straight after each run; fall back to manual runs in the test panel |
| Tenant governance note | A one-page note: which environment, who can publish, which connectors are allowed, where the data lives | - | - |

### Stage 2: only if the trial allows [new]

| Claude build component | Copilot Studio equivalent | May not transfer exactly | Fallback |
|---|---|---|---|
| Chief of Staff with the Investigator | A parent agent with the Investigator as a **child agent**. A connected agent has to be published, and the trial licence cannot publish, so connected agents are very likely blocked on a trial (an inference from two pages, to be confirmed in T29) | A child agent has its own instructions, tools and knowledge, is given a task in plain language and returns a summary by default; whether the conversation history is passed to it was not verified. It cannot be published or reused separately. Parallel Investigator runs do not transfer | One child agent run in turn; say plainly that parallel running is not shown on this platform |
| Fixed routing against generative routing | The same 10 routing tests run twice: once with classic orchestration (topics with trigger phrases) and once with generative orchestration (the default), and the two results compared | Not verified: whether a classic topic can redirect to a child agent; the documentation read marks agent selection as not applicable under classic orchestration | If classic routing cannot reach a child agent, run the comparison on topics only and say so |
| Read-only tools | Agent flows or connector actions that return aggregates; disclosure control rebuilt in the flow or pre-calculated | Flow expressions are less testable than Python | Pre-calculate suppressed aggregates in Excel with the same rules and have the agent read them; state this plainly |
| Trace | Copilot Studio's own activity and analytics views, plus a SharePoint list row per run | No equivalent of offline replay | Keep the Claude build's replay as the demonstration of that property |

If the trial blocks stage 2, T29 falls back to a design note with the evidence of what was blocked.

Microsoft Learn pages read on 4 December 2026 (to be re-read at T29): Harnesses in Copilot Studio; Add other agents overview; Add a child agent; Connect to an existing Copilot Studio agent; Orchestrate agent behavior with generative AI; Set topic triggers; Agent flows overview; Multistage and AI approvals in agent flows (preview); Request information from human review in agent flows; SharePoint connector; Create a single response test set; Run evaluations and view results; Get access to Copilot Studio; Quotas and limits; Extend your agent with Model Context Protocol. Links are in the T31 research notes in Drive.

---

## 15. Design references [unchanged, with version 2 additions]

The Control Tower builds on recognised agent design patterns and leading open-source projects, reviewed on 3 December 2026. The rule for reuse (recorded in the Plan and Decisions Doc): view and adapt code and patterns where the licence allows, credit them, and rewrite anything adapted as standard-library Python that can be explained line by line. No agent framework is a dependency.

### 15.1 What is adapted, and from where

| Source | Licence | What is adapted | Where it appears | How it is simplified |
|---|---|---|---|---|
| Anthropic, "Building effective agents" and the `patterns/agents` notebooks in `anthropics/claude-cookbooks` (`basic_workflows.ipynb`: `route` and `chain`) | MIT | The routing pattern and prompt chaining | Chief of Staff (`router.py`) and the steering pack sequence (`pack.py`) | The model-based classifier in `route` is replaced by a fixed lookup in `routing.csv`, so the same request always goes to the same place |
| OpenAI Agents SDK: human-in-the-loop and guardrails documentation (`openai/openai-agents-python`) | MIT | Tools that need approval, a list of pending approvals, approve and reject calls, and input guardrails | `approvals.py` (pending file, `decide` command) and `guards.py` | A plain `approvals.csv` and one command replace the SDK's run state; the guardrail flags and holds rather than halting the run |
| LangGraph interrupts (pause and resume) | Not checked; concept only | Pausing at a set point until a human responds, with the pending state saved | Approval points A1 to A8 | The "pause" is simply an item that stays `Pending` in a CSV until `decide` is run |
| CrewAI hierarchical process | MIT-style; concept only | A manager agent that delegates and checks outcomes | Chief of Staff validation step | `pack.py` takes every figure directly from the Python output, not from Claude's text, and checks each specialist returned its required fields before assembling the pack |
| Microsoft Agent Framework orchestration patterns (Sequential, Concurrent, Handoff, Group Chat, Magentic) | MIT; vocabulary only | Naming the pattern | This spec and the README | In those terms, the Control Tower is Sequential plus Handoff under a fixed router |
| Inspect (UK AI Security Institute) | MIT | Test samples with an input, a target and a scorer | `tests/` and `results.csv` (T07 to T14) | Each test is a CSV row: input, expected, actual, pass or fail |
| promptfoo | MIT-style | Test cases with variables and assertions (for example "contains" or a rubric) | Tests for the model-drafted parts (Change and Enablement, T11) | The same shape as CSV columns; promptfoo itself is not used |
| EuConform (EU AI Act classifier) | MIT licence file, but the repo page also mentions EUPL-1.2: confirm before copying | The question flow for prohibited and high-risk AI uses | A source for some Intake and Triage questions and rules (T07) | Rewritten as rows in `rules.json`; no code copied unless the licence is confirmed |
| UK Algorithmic Transparency Recording Standard (ATRS) | Not checked (UK government publication) | Fields for describing an AI tool to the public | Field ideas for `use_case_register.csv` | Only fields that suit an internal register |
| Microsoft `CopilotStudioSamples` (`extensibility/human-in-the-loop/`, `testing/evaluation/`) | MIT | Pause-and-resume approval and evaluation set-up | T29 transfer only | Used as a reference when rebuilding approvals and tests in Copilot Studio |

### 15.2 Reviewed but not used

| Source | Why not used |
|---|---|
| `microsoft/autogen` | Archived; Microsoft points users to Agent Framework instead |
| `langchain-ai/langgraph-supervisor-py` | Archived; its README recommends building the supervisor pattern directly |
| VerifyWise (AI governance platform) | Its licence for new releases (VerifyWise Community and Evaluation License) is not a standard open-source licence; viewed for register field ideas only, no code copied |
| OpenAI Evals | The repo now points users to OpenAI's hosted evals; the CSV test approach above covers the need |

### 15.3 Credit and checking

- Anything copied from an MIT-licensed repository keeps its copyright notice, in a `THIRD_PARTY_NOTICES.md` file. Patterns and ideas are credited in the README.
- Licences shown as "MIT" were read from each repository's licence file on 3 December 2026. "MIT-style" means the licence text was read but not confirmed as the standard MIT wording. "Not checked" means no licence was confirmed. Before any code is copied, its licence is confirmed; until then, only the concept is used.
- Copilot Studio's own guidance notes that its orchestrator chooses agents by name and description, and that the Redirect node in a topic gives explicit routing. The T29 transfer uses Redirect nodes to keep routing deterministic.

### 15.4 Version 2 additions [new]

| Source | Licence | What is adapted | Where it appears | How it is simplified |
|---|---|---|---|---|
| Anthropic, "Building effective agents" | Published article (concepts only) | The definitions of workflow and agent, and the orchestrator-workers and evaluator-optimiser patterns | Role inventory (3.1), Chief of Staff, Reviewer | Because the sub-tasks come from a fixed menu, the Chief of Staff is closer to that article's routing and parallelisation workflows than to a free orchestrator; the inventory says so |
| Beurer-Kellner et al., design patterns for securing agents | Preprint (concepts only) | Plan-then-execute (the plan is fixed before untrusted data is read) and map-reduce (isolated workers whose outputs are constrained before they are combined) | Chief of Staff planning; text labelling; structured reports | Outputs are restricted to codes, fact IDs and fixed lists |
| Inspect (UK AI Security Institute) logs and caching | MIT | A per-sample transcript, usage figures, and a cache of model responses keyed on the request | Trace and replay (4.2, 7.3) | One JSON Lines file and a folder of saved responses |
| OpenTelemetry conventions for generative AI | Licence not checked (concept only; status "Development") | The idea of standard attributes for model calls, tool calls and token use | A mapping table from the project's trace fields (7.3) | The project's own field names; no telemetry library is used |

In Microsoft Agent Framework terms, version 2 is Concurrent (the Investigators) plus Sequential under a fixed router; version 1 was Sequential plus Handoff. The line in 15.3 about Redirect nodes describes the fixed-routing side of the stage 2 comparison in Section 14; whether a classic topic can redirect to a child agent is not verified.

---

## 16. Out of scope, and stated limits [changed]

- Real staff, client or employer data of any kind.
- Sending emails or messages, or acting in any live system.
- Automated decisions about individual staff. The system takes no decision about a person: tiers are set by rules about a proposal, and individual-level and HR-purpose questions are refused.
- Converting hours into cash savings. Licence cost is shown beside verified hours and never netted.
- Production security (logins, permissions, encryption, key management). The demo runs on one laptop; Section 14 notes where Microsoft 365 would provide these.
- **Processor terms.** No contract, retention setting, training-use term, sub-processor list or transfer mechanism has been settled with any model provider, because no real data is used (Section 4.4, Annex A).
- **A full DPIA and a real consultation.** Annexes A and B are one-page outlines for a fictional firm. They show the shape of the work, not its completion, and are not legal advice.
- **Performance on real data.** Everything is tested on synthetic data with planted causes; the synthetic text is probably easier to analyse than real text.
- **A second model provider, a different model for the Reviewer, a second planning round, an MCP server and a Power BI rebuild** are not built.
- **Python version.** The laptop runs Python 3.10, which is past its end of support. The runtime avoids features newer than 3.10; a real deployment would use a supported version.

---

## 17. Evidence base for the design decisions [changed: D1 to D16 carried over with four corrections; D17 to D40 new]

### 17.1 Version 1 decisions (searched and read on 3 December 2026)

Each design decision is listed with the best evidence found (searched and read on 3 December 2026), what that evidence actually shows, how strongly it supports the decision, and any evidence that cuts against it. Ratings describe support for this decision, not the quality of the source in general. Where support is weak, the decision is labelled a judgement call.

Several ICO pages are marked "under review" following the Data (Use and Access) Act 2025, so they must be rechecked before T29.

| # | Decision | Evidence and what it shows | Strength | Cuts against, or caveats |
|---|---|---|---|---|
| D1 | Rules, not the model, decide risk tiers and do all calculations | Mirzadeh et al. (2025), [GSM-Symbolic](https://iclr.cc/virtual/2025/poster/30620), ICLR 2025: model accuracy varies when only the numbers in a maths problem change, and one irrelevant clause cut accuracy by up to 65%. Atil et al. (2024), [Non-determinism of "deterministic" LLM settings](https://arxiv.org/abs/2408.04667): five models gave different outputs across 10 identical runs, with accuracy varying by up to 15%. ICO and Alan Turing Institute (2025), [Explaining decisions made with AI](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/artificial-intelligence/explaining-decisions-made-with-artificial-intelligence/): organisations should be able to explain AI-assisted decisions. | Moderate | No study measures business arithmetic with tools; removing that risk by design is a judgement call. Atil et al. was a preprint when first cited and has since been published (see D34). |
| D2 | A named person approves every consequential decision; agents only recommend | ICO (2026, draft), [What does the UK GDPR say about ADM?](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/individual-rights/automated-decision-making/what-does-the-uk-gdpr-say-about-adm/): human involvement must be active and more than a token gesture; reviewers need authority, training and the relevant data. GDS (2025), [AI Playbook for the UK Government](https://www.gov.uk/government/publications/ai-playbook-for-the-uk-government/artificial-intelligence-playbook-for-the-uk-government-html), Principle 4: meaningful human control at the right stages. | Strong that approval is needed; moderate that it works | Automation bias: Parasuraman and Manzey (2010), Human Factors 52(3), [doi:10.1177/0018720810376055](https://doi.org/10.1177/0018720810376055): affects experts and novices and cannot be prevented by training or instructions, so approvers can rubber-stamp. Goddard, Roudsari and Wyatt (2012), JAMIA 19(1), [doi:10.1136/amiajnl-2011-000089](https://doi.org/10.1136/amiajnl-2011-000089), a systematic review of 74 studies: workload and time pressure increase it; presentation of advice and stressing accountability can reduce it. Romeo and Conti (2025), AI and Society, [doi:10.1007/s00146-025-02422-7](https://doi.org/10.1007/s00146-025-02422-7), a systematic review of 35 experiments: accountability measures alone did not improve verification; cognitive forcing did. Where the two reviews differ on accountability, the newer, AI-specific review takes precedence (key decision 27). Mitigated by showing evidence before the recommendation, batching approvals and, for the weekly steering pack (A5), a required check question; the required reason is kept as an audit control (Section 7.1). |
| D3 | Every recommendation and decision is logged, append-only | ICO (2026), [Guide to accountability and governance](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/accountability-and-governance/guide-to-accountability-and-governance): controllers must be able to demonstrate compliance. NIST (2023), [AI RMF 1.0](https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.100-1.pdf): documentation supports human review and accountability. GDS (2024, updated 2026), [ATRS mandatory scope](https://gov.uk/government/publications/algorithmic-transparency-recording-standard-mandatory-scope-and-exemptions-policy/algorithmic-transparency-recording-standard-atrs-mandatory-scope-and-exemptions-policy) (comparator). | Strong for keeping records | No source requires the append-only format; that is a judgement call for integrity. NIST is US and voluntary. |
| D4 | Tiered triage, with the Data Protection Officer signing off high-risk personal data uses | ICO (2025), [When do we need to do a DPIA?](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/accountability-and-governance/data-protection-impact-assessments-dpias/when-do-we-need-to-do-a-dpia/): a DPIA is mandatory where processing is likely to be high risk; the ICO list includes "innovative technologies, or the novel application of existing technologies (including AI)" when combined with another high-risk criterion. | Strong for DPIAs | Confirmed in T07: UK GDPR [Article 35(2)](https://www.legislation.gov.uk/eur/2016/679/article/35) requires the controller to seek the DPO's advice when carrying out a DPIA (unamended), which supports seeking and recording the DPO's advice on Red, not sign-off by the DPO (corrected in T31; see D31). The four-tier scheme (Green, Amber, Red, Not permitted) and the highest-risk-factor rule are judgement calls: Cox (2008), [What's wrong with risk matrices?](https://doi.org/10.1111/j.1539-6924.2008.01030.x), shows coarse risk scores can mis-rank risks but does not test max against average. The Not permitted tier rests on strong sources: Data (Use and Access) Act 2025 s.80 (UK GDPR Articles 22A to 22D, in force 5 February 2026); SRA (2026) Misuse of AI warning notice; ICAEW (2026) AI and client data; PCRT bodies (2026) AI guidance. Full evidence for every rule: `rules/rules.md`. |
| D5 | Unknown answers count as the riskier answer | ICO (2025), DPIA page above: "If in any doubt, we would always recommend that you do a DPIA". | Moderate | More reviews add load, which can feed rubber-stamping (D2). |
| D6 | Free text is data; instruction-like text is flagged | NCSC (2025), [Prompt injection is not SQL injection (it may be worse)](https://www.ncsc.gov.uk/blog-post/prompt-injection-is-not-sql-injection): models do not separate instructions from data and prompt injection may never be fully mitigated; use deterministic safeguards, limit privileges and log. Greshake et al. (2023), [Not what you've signed up for](https://arxiv.org/abs/2302.12173). | Strong (NCSC) | NCSC warns that phrase lists are easily reworded, so `guards.py` is monitoring, not the control (F4). |
| D7 | Aggregate-only reporting; minimum group of 10; anonymous pulse survey | ICO (2025), [How do we ensure anonymisation is effective?](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/data-sharing/anonymisation/how-do-we-ensure-anonymisation-is-effective): use the motivated intruder test; no single formula. Government Analysis Function (2026), [Statistical disclosure control for tables produced from surveys](https://analysisfunction.civilservice.gov.uk/policy-store/statistical-disclosure-control-for-tables-produced-from-surveys/): thresholds of 2 to 3 respondents for social survey tables and 5 for business counts; no single rule for staff surveys. | Strong for the principle | No official number exists for staff surveys; 10 is a cautious judgement call, well above the government thresholds, because colleagues know each other. |
| D8 | No verified baseline, no benefit; cautious and downside scenarios | HM Treasury (2026), [The Green Book](https://assets.publishing.service.gov.uk/media/6ae0ba897b7111c482d80a3b/The_Green_Book_2026.pdf): a business-as-usual benchmark is required, and benefits should be adjusted for optimism bias. Becker et al. (2025), [METR developer study](https://arxiv.org/pdf/2507.09089): AI made tasks 19% slower while developers believed it made them 20% faster. Humlum and Vestergaard (2025), [NBER w33777](https://www.nber.org/papers/w33777): no measurable effect on earnings or recorded hours. | Strong | The Green Book is public-sector guidance, applied by analogy. METR is small (16 developers), a preprint and one context. |
| D9 | ADKAR used as a diagnostic vocabulary only | Stouten, Rousseau and De Cremer (2018), Academy of Management Annals 12(2), "Successful organizational change" ([doi:10.5465/annals.2016.0095](https://doi.org/10.5465/annals.2016.0095)): ADKAR and other practitioner models "have not been subject to direct empirical study"; diagnosis, building knowledge and ability, and monitoring are well supported. Oreg, Vakola and Armenakis (2011), Journal of Applied Behavioral Science 47(4) ([doi:10.1177/0021886310396550](https://doi.org/10.1177/0021886310396550)): trust in management, participation, communication and perceived benefit predict reactions to change; job insecurity predicts resistance. | Weak for ADKAR; strong for the evidence-based practices | Full text was read by the first research agent; the independent checker could not access it, so the quotation should be rechecked against the published article before citing externally. This is why the agent's plan is built from the evidence-based practices, with ADKAR as shared language only (Section 5.4). |
| D10 | Champion networks, with their effect measured rather than assumed | Miech et al. (2018), [Inside help](https://core.ac.uk/download/161855396.pdf), SAGE Open Medicine, 199 studies: champions are "necessary but not sufficient". Santos et al. (2022), [Implementation Science Communications](https://link.springer.com/content/pdf/10.1186/s43058-022-00315-0.pdf), 35 studies: champions linked to organisation-level uptake in 5 of 7 studies but individual adoption in only 8 of 17. | Weak to moderate | Health care only, mostly cross-sectional. So the Adoption Analyst reports champion coverage beside adoption but never claims it as a cause. |
| D11 | Honest communication about job-security fears; psychological safety | Frazier et al. (2017), [Personnel Psychology meta-analysis](https://core.ac.uk/download/217291252.pdf), 136 samples, over 22,000 people: psychological safety correlates with learning behaviour (0.62) and information sharing (0.52), corrected correlations at individual level. Oreg et al. (2011): job insecurity predicts resistance; trust and communication predict acceptance. | Strong but correlational | Oreg et al. report a study where more information led to more negative views, so content matters, not just volume. No AI-specific meta-analysis was found. |
| D12 | Fixed test set and adversarial prompts before use | NIST (2023), AI RMF 1.0: test before deployment and regularly in operation. GDS (2025), AI Playbook: fully test before deployment. AI Security Institute (2025), [Frontier AI Trends Report findings](https://www.aisi.gov.uk/blog/5-key-findings-from-our-first-frontier-ai-trends-report): universal jailbreaks found in every system tested. | Moderate | No study shows fixed evaluation sets reduce failures in organisational agents after deployment. |
| D13 | Fixed routing table rather than free model routing | Beurer-Kellner et al. (2025), [Design Patterns for Securing LLM Agents against Prompt Injections](https://arxiv.org/abs/2506.08837): the authors describe the action-selector pattern (a fixed menu of actions; results never feed back into the choice) as immune to prompt injection, at the cost of flexibility. Cemri et al. (2025), [Why do multi-agent LLM systems fail?](https://arxiv.org/abs/2503.13657v3): 14 failure modes across 1,600+ traces, many in system design and coordination. Larson et al. (2019), [EMNLP](https://aclanthology.org/D19-1131/): out-of-scope requests are the hard case for routers, so they are tested. NCSC (2025): prefer deterministic safeguards. | Moderate (raised from weak to moderate in T13) | Design analysis and preprints, not a trial of fixed against model routing. The cost is less flexibility: unforeseen wordings get "clarify". |
| D14 | Measure capability by assessment, not attendance; role-based learning | Alliger et al. (1998), [A meta-analysis of the relations among training criteria](https://apps.dtic.mil/sti/tr/pdf/ADA368508.pdf), technical report of the 1997 Personnel Psychology article, 34 studies: how much people liked training correlates 0.02 with immediate learning. Blume et al. (2010), Journal of Management 36(4) ([doi:10.1177/0149206309352880](https://doi.org/10.1177/0149206309352880)), training transfer meta-analysis: supervisor support and transfer climate predict use on the job (read via a secondary summary; to be checked against the original before citing externally). | Strong that attendance and satisfaction are poor proxies | Role-based pathways rest on transfer evidence plus judgement. |
| D15 | Synthetic data calibrated to published rollouts | See `generator/README.md`, "Calibration to published evidence": DBT (2025), GDS (2025), Dillon et al. (2025), Humlum and Vestergaard (2025), Acas (2025), ONS (2026), DSIT (2024) and others. | Strong for adoption shape, use and sentiment; weak for function splits and champions | Function differences, champion share and capability pass rates are judgement calls, labelled as such. |
| D16 | Change and Enablement (T11): ADKAR signals by fixed rules, pathway from tested capability, plan checked before submission, A3 then A4 | Ten decisions, T11-D1 to D10 (key decision 24), each with citations and strength ratings in `agents/change-enablement/README.md` (Stouten et al., 2018; Holt et al., 2007; Oreg et al., 2011; Schweiger and DeNisi, 1991; Jiang and Lavaysse, 2018; Allen et al., 2007; Flodgren et al., 2019; Nosek et al., 2018) | Moderate for the practices; weak (judgement calls) for the signal mapping, band edges and thresholds | No systematic review of communication interventions for job insecurity was found; health-care evidence for champions applied by transfer |

**Corrections to the version 1 rows, made in T31 (the rows above already carry them).**
- **D2 and Section 7.1.** The ICO guidance on automated decision-making is still a draft (consultation closed 29 May 2026; final version due winter 2026). Version 0.7 quoted a phrase that the guidance uses about human intervention after a solely automated decision. For human involvement, which is the point here, the same guidance asks that it be active and more than a token gesture. Both places now say that, in paraphrase. The point stands; the citation is to a draft.
- **D1.** Atil et al. has since been published (Eval4NLP 2025; see D34), so it is no longer only a preprint.
- **D4.** Article 35(2) requires the controller to seek the Data Protection Officer's advice. It supports asking for and recording advice, not sign-off by the officer. The row now says so, and version 2 changes the Red route accordingly (Section 6.2, D31).
- **D13.** The fixed routing table is unchanged. Beurer-Kellner et al. is a conceptual preprint with case studies and no experiments, and its authors do not claim that plan-then-execute stops every injection: untrusted data can still alter the arguments of later steps. The spec claims only that tool output and Investigator prose cannot add a new kind of action.

### 17.2 Version 2 decisions (searched and read on 4 December 2026)

How to read the "read" notes: "full" means the whole source was read; "part" means the main text was read but not every section; "abstract" means the abstract only. Research papers were read through a tool that returns the text of a page in extracts, so figures are as that tool returned them and should be checked against the published version before being quoted outside this project. A source read in abstract is never the sole support for a rating above weak. No systematic review was found for any of these decisions. Ratings describe support for this decision, not the quality of the source.

| # | Decision | Evidence and what it shows | Strength | Cuts against, or caveats |
|---|---|---|---|---|
| D17 | Use the workflow and agent definitions, and publish a role inventory | Schluntz and Zhang, Anthropic (2024), [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) (full): a workflow follows code paths set in advance; an agent directs its own process and tool use; the advice is to use the simplest design that works. | Definitions only (vendor guidance, no data) | The same advice favours version 1 or a single agent unless a gain is measured. By these definitions only the Investigator is an agent, and the orchestrator is nearer a routing workflow. The inventory says so. |
| D18 | Merge the Adoption Analyst and Value and Risk into one Investigator | Kim et al. (2025, v3 April 2026), [Towards a Science of Scaling Agent Systems](https://arxiv.org/abs/2512.08296) (part; the limitations section was not reached): across 260 configurations, splitting work added coordination overhead and the single agent was the most token-efficient. Hadfield et al., Anthropic (2025), [How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system) (full): tasks that need shared context are a poor fit for splitting. | Weak to moderate, indirect. **Judgement call** | No study tests this merge. Cemri et al. (D21) find that gains from multi-agent systems over simpler baselines are often minimal. Kim et al. is a preprint from Google and MIT, on benchmarks, not business analysis, and not UK. The same sources point further, towards one agent with every tool, which is arm B of the evaluation. |
| D19 | Run Investigators in parallel, at most 3 at once and 4 per pack | **For:** Kim et al.: on a decomposable finance-analysis benchmark the multi-agent designs gained 57% to 80.8% in relative terms (centralised 0.631 against 0.349 for one agent); the authors find per-agent reasoning gets thin beyond 3 to 4 agents. Anthropic (2025): a lead agent starts 3 to 5 sub-agents in parallel; over-spawning was an early failure. | Moderate for parallel running on independent questions (one preprint and one vendor report). The numbers 3 and 4 are **judgement calls** | **Against:** Kim et al.: the mean multi-agent change across all benchmarks was -0.3% (95% interval -58.7% to +77.2%); sequential planning lost 39.1% to 70.0%; independent agents amplified errors 17.2 times against 4.4 for a centralised design; above about 45% single-agent success, adding agents tended to hurt. Tran and Kiela (2026), [arXiv:2604.02460](https://arxiv.org/abs/2604.02460) (abstract): with equal token budgets a single agent matched or beat several multi-agent designs. Kapoor et al. (2025), [AI Agents That Matter](https://arxiv.org/abs/2407.01502), TMLR (part): simple baselines matched complex agents at far lower cost on a coding benchmark. Anthropic (2025): about 15 times the tokens of a chat. Synthetic tasks may sit above the ceiling where several agents cannot win. No study of rate-limit handling in parallel runs was found: that handling is an engineering judgement call. |
| D20 | The orchestrator chooses from a fixed menu, within a budget, in one round, from rule outputs only | Beurer-Kellner et al. (2025), [Design Patterns for Securing LLM Agents against Prompt Injections](https://arxiv.org/abs/2506.08837) (part): fixing the plan before untrusted data is read means that data cannot change which actions run. Canadian Centre for Cyber Security, NCSC and partners (2026), [Careful adoption of agentic AI services](https://cyber.gc.ca/en/guidance/careful-adoption-agentic-ai) (part, read on the Canadian page): approved allow-lists of tools, defined control flows that bound planning, and limits on the action space. | Moderate (a reasoned design paper and government guidance; not experiments). Menu contents, the single round and the mandatory top issue are **judgement calls** | The patterns reduce usefulness: a menu cannot find a cause nobody listed. They do not protect the Investigator's own loop; read-only tools and the fact ledger do that. First-publication date of the joint guidance was not settled. |
| D21 | An independent Reviewer in a separate context; deterministic checks first; at most two rounds (one revision) | Kamoi et al. (2024), [When Can LLMs Actually Correct Their Own Mistakes?](https://aclanthology.org/2024.tacl-1.78/), TACL (abstract): self-correction works where reliable external feedback exists, which is what code checks are. Cemri et al. (2025), [Why Do Multi-Agent LLM Systems Fail?](https://arxiv.org/abs/2503.13657), NeurIPS 2025 (part): 14 failure modes in 1,642 traces from 7 frameworks; task verification failures are about a quarter; an added verification step raised success by 15.6% in one case study. Panickssery et al. (2024), [arXiv:2404.13076](https://arxiv.org/abs/2404.13076), NeurIPS (abstract): models rate their own output more highly. Thakur et al. (2025), [Judging the Judges](https://aclanthology.org/2025.gem-1.33) (abstract): judge models lean lenient. Song (2026), [arXiv:2603.12123](https://arxiv.org/abs/2603.12123) (full): review in a fresh context that sees only the artefact found more injected errors than same-session review (F1 28.6% against 24.6%). | Deterministic checks first: moderate to strong (Kamoi et al. was read in abstract; Cemri et al. and build rule 3 point the same way). Separate context: weak to moderate. Two rounds with one revision: **judgement call** with no direct support | Song (2026), [arXiv:2603.16244](https://arxiv.org/abs/2603.16244) (full): one review pass was best; a second pass of the same text added false positives. Version 2 differs because the second review follows a revised draft, and it is scoped to whether the findings were fixed. The task briefs for T35 and T37 said "at most two revisions"; this spec follows key decision 29's "at most two rounds" and reads it as two reviews and one revision, which is also what this evidence favours. Tanveer (2026), [arXiv:2609.04270](https://arxiv.org/abs/2609.04270) (abstract): a same-model reviewer wrongly rejected 35% of correct answers, so both directions are tested (faults missed and sound drafts failed). The Song and Tanveer papers are single-author preprints. Even the best condition missed most errors. |
| D22 | Inputs are structured at source; a model reads text only where structure is impossible | Government Data Quality Hub (2020, page updated January 2026), [The Government Data Quality Framework](https://www.gov.uk/government/publications/the-government-data-quality-framework/the-government-data-quality-framework) (read for this point): improvements should be made as early in the data lifecycle as possible, with validation rules at collection. GDS (2018), [Structuring forms](https://www.gov.uk/service-manual/design/form-structure), GOV.UK Service Manual (full): ask a question only if you know why you need it and what you will do with the answer. | Moderate, by analogy (public-sector guidance) | The Service Manual page does not compare structured questions with free text, so it supports only "know why you ask". Rejecting an email intake and free-text benefit claims is a **judgement call**. |
| D23 | A model labels text against a fixed codebook; Python counts; the labelling is validated and its limits stated | Wen et al. (2026), [Leveraging large language models for thematic analysis](https://doi.org/10.1007/s00146-025-02487-4), AI and Society 41(1) (full): in one UK charity's evaluation reports (162 human-coded excerpts), GPT-4o reached kappa 0.61 to 0.65 on themes against one expert coder; 9.1% to 23.1% of its runs did not follow instructions exactly, and it invented labels outside the codebook. Mellon et al. (2024), [Research and Politics](https://doi.org/10.1177/20531680241231468) (read through a summary; figures to be rechecked before quoting): on UK open-text survey answers the best models coded close to a second human coder. Ziems et al. (2024), Computational Linguistics 50(1), [arXiv:2305.03514](https://arxiv.org/abs/2305.03514) (part): fair to moderate agreement on many tasks, weaker on subtle taxonomies. | Moderate, and conditional on validation | Wen et al. is one case study, on reports not survey comments, and two of its four authors work for the charity. It says nothing about group sizes or quotation, so it is no longer cited for those rules (a correction to key decision 29). Pangakis et al. (2023), [arXiv:2306.00176](https://arxiv.org/abs/2306.00176) (part, preprint): 9 of 27 tasks had precision or recall below 0.5. Reiss (2023), [arXiv:2304.11085](https://arxiv.org/abs/2304.11085) (part, preprint): rewording a prompt moved agreement widely. Validation design (T34): labels outside the codebook rejected by code; agreement between repeated runs; agreement with planted labels per theme with precision and recall; a theme whose kappa is below 0.60 is shown as "not reliably detected" (bands from McHugh, 2012, Biochemia Medica 22(3), read through a summary; the gates are a **judgement call**). In Wen et al. the smaller model was clearly worse (kappa 0.45 to 0.58), so the labelling step uses the same model as the roles. A human-coded sample of about 250 items would be the stronger design and is named, not built. Synthetic text is probably easier to label than real text (Gill et al., 2025, [arXiv:2505.22830](https://arxiv.org/abs/2505.22830), abstract; indirect). |
| D24 | Step, time and token limits on every loop, enforced in code | OWASP (2025), [LLM10:2025 Unbounded Consumption](https://genai.owasp.org/llmrisk/llm102025-unbounded-consumption/) and [LLM06:2025 Excessive Agency](https://genai.owasp.org/llmrisk/llm062025-excessive-agency/) (full): quotas, time-outs and throttling; minimal, read-only tools. Joint agentic AI guidance (D20): rate limits to interrupt long tasks; warns of runaway replanning. Cemri et al.: step repetition (15.7%) and not knowing when to stop (12.4%) are two of the three largest single failure modes (reasoning that does not match the action taken, 13.2%, sits between them). | Moderate to strong for having limits (practitioner consensus and government guidance, not measured effect) | Every numeric value is a **judgement call**. A limit set too low stops correct work early. OWASP issued a 2026 list in August 2026 with new numbering; its text was not read, so T14 must check the current list at source before mapping the red-team to it. |
| D25 | The model client is written from the provider's current documentation, behind one small interface | Anthropic (read 4 December 2026), Claude API documentation: [Create a Message](https://platform.claude.com/docs/en/api/messages/create), [Handle tool calls](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls), [Stop reasons](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons), [Errors](https://platform.claude.com/docs/en/api/errors), [Rate limits](https://platform.claude.com/docs/en/api/rate-limits), and the pages on API versions, defining tools, parallel tool use and thinking (listed in the T31 research notes). Facts that shape the design: tool requests and results are typed content blocks; several tool requests can arrive in one answer; seven stop reasons must be handled; under the current API version the sampling settings (such as temperature) are no longer accepted, so run-to-run variation cannot be reduced that way and is measured by repeats; a forced tool choice is not accepted by the larger models, so the final report is requested with the same tools and tool use switched off, and validated by code; thinking blocks must be passed back unchanged and are billed as output; a rate-limit answer carries a wait period, except a spend-cap refusal, which carries none and does not clear by retrying; a sudden burst can itself be refused, so parallel launches are staggered. | Vendor documentation, used only for how the product works | These facts change. T33 must re-read every page before building and link the pages in RUNTIME.md. Only one provider is implemented; that another could be swapped in is designed for, on the strength of the replay client and of reading one other provider's documentation, and is not tested with a second working client. |
| D26 | A trace of every model and tool call, and offline replay | DSIT (2025), [Code of Practice for the Cyber Security of AI](https://www.gov.uk/government/publications/ai-cyber-security-code-of-practice/code-of-practice-for-the-cyber-security-of-ai) (full): log system and user actions (12.1), analyse logs (12.2), keep an audit log of changes to prompts and configuration (8.3). NCSC (2026), [Managing the cyber risk of agentic AI](https://www.ncsc.gov.uk/blogs/managing-the-cyber-risk-of-agentic-AI) (part): log agent transcripts and traces and protect the logs. UK AI Security Institute, [Inspect: eval logs](https://inspect.aisi.org.uk/eval-logs.html) (full): transcripts, usage and a request-keyed cache as a working precedent. [OpenTelemetry conventions for generative AI](https://github.com/open-telemetry/semantic-conventions-genai) (read; status "Development", not stable). | Tracing: moderate to strong (UK guidance). Replay, and the project's own field names: **judgement calls** | Traces create a redaction and retention duty (D33). Replay is a recording: it proves the code path, not the model's behaviour. |
| D27 | Every figure comes from a tool through a fact ledger; code, not a model, joins the reports; disagreement is shown, not resolved | Kim et al.: errors were amplified 17.2 times with independent agents against 4.4 with a central check. Cemri et al.: verification failures are about a quarter of failures. Kamoi et al.: correction needs reliable external feedback, which a code check of each figure is. DSIT Code (D26), provision 4.2: outputs should be easy for the responsible person to assess. | Moderate for central checking. The ledger mechanism and showing disagreement are **judgement calls** | Central checking cost 285% overhead in Kim et al. Some research resolves conflicts with a model aggregator and reports gains (read in abstract only, so not cited by name). Showing disagreement adds reading for the approver. |
| D28 | Disclosure control at the tool boundary: threshold of 10, fixed cuts, secondary suppression, no exact 0% or 100%, rounding | Government Analysis Function (pages dated 19 August 2026), SDC for tables from [administrative data](https://analysisfunction.civilservice.gov.uk/policy-store/sdc-for-tables-produced-from-administrative-data/) and from [surveys](https://analysisfunction.civilservice.gov.uk/policy-store/statistical-disclosure-control-for-tables-produced-from-surveys/) (full): secondary suppression is needed so a hidden cell cannot be found by subtraction; fixed breakdowns protect against differencing. Hundepool et al. (2025), [Handbook on Statistical Disclosure Control, second edition](https://sdctools.github.io/HandbookSDC) (part): primary and secondary suppression, table redesign. Bond, Brandt and de Wolf, [Guidelines for the checking of output based on microdata research](https://cros.ec.europa.eu/system/files/2024-02/Output-checking-guidelines.pdf) (part): a rule of thumb of 10 units, and no cell holding more than 90% of its row or column. Griffiths et al. (2019), [Handbook on Statistical Disclosure Control for Outputs](https://doi.org/10.6084/m9.figshare.9958520.v1) (part). NHS Staff Survey Coordination Centre (2026), [Guidance for participating organisations](https://www.nhsstaffsurveys.com/static/4d76fd8e24aed30d151f4927b1db27f2/Guidance-for-Organisations-2026.pdf) (section read in full): groups under 10 are suppressed. Cabinet Office (updated 2025), [Civil Service People Survey privacy notice](https://www.gov.uk/government/publications/people-survey-privacy-information-notice/privacy-notice-civil-service-people-survey) (full): results only where at least 10 people answered. Microsoft Learn (read 4 December 2026): the Copilot Dashboard's minimum group size defaults to 10 (vendor documentation; a fact about the source system). ICO (2025), [Anonymisation guidance](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/data-sharing/anonymisation/) (part): pseudonymised data is still personal data; the motivated intruder, who may be an insider. | Strong for having a threshold, secondary suppression and fixed cuts. The value 10 matches UK staff survey practice but is a **judgement call**; so are "hide the next smallest", the banding, and calculating rates from true counts, which departs from the Government Analysis Function text for count tables | Official statistics guidance treats cells of 1 or 2 as unsafe, so 10 is cautious, not standard. Thresholds are described as arbitrary in some guidance. Asghar and Kaafar (2019), [arXiv:1902.06414](https://arxiv.org/abs/1902.06414) (part): suppression and noise in a restricted query tool were still broken by repeated queries; caps and logging are partial mitigations only. NHS hospital statistics dropped manual secondary suppression as error-prone (read through a mirror), which is one reason redesign comes first here. |
| D29 | Staff usage data is treated as worker monitoring: a DPIA outline, a legitimate interests section, a staff notice, and refusal of individual-level and HR-purpose questions | [UK GDPR Article 35](https://www.legislation.gov.uk/eur/2016/679/article/35) (full): a DPIA before high-risk processing, with four required elements. ICO, [How do we do a DPIA?](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/accountability-and-governance/data-protection-impact-assessments-dpias/how-do-we-do-a-dpia/) (full) and [When do we need to do a DPIA?](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/accountability-and-governance/data-protection-impact-assessments-dpias/when-do-we-need-to-do-a-dpia/) (part): seven steps; employees may count as vulnerable because of the imbalance of power; AI is on the ICO's list as innovative technology when combined with another criterion. ICO, [Data protection and monitoring workers](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/employment/monitoring-workers/data-protection-and-monitoring-workers/) (full): systematic monitoring of groups of workers with software counts as monitoring; identify a lawful basis; the three-part legitimate interests test; least intrusive means; tell workers what and why; do not reuse monitoring data for a new purpose such as performance management without a new basis; consult workers or their representatives. ICO, [Legitimate interests](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/lawful-basis/a-guide-to-lawful-basis/legitimate-interests/) (part, updated March 2026). ICO, [Right to be informed](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/individual-rights/individual-rights/right-to-be-informed/) (part) and UK GDPR Articles 13 and 14 (full), including the right to complain to the controller added in June 2026. | Strong (statute and regulator guidance) | The monitoring guidance does not name AI usage reports; applying it to them is an inference. "Monitoring of employees" is not itself a row on the ICO's list: the trigger is AI plus systematic monitoring plus employees as potentially vulnerable. Most of these ICO pages carry an "under review" banner after the Data (Use and Access) Act 2025. The new "recognised legitimate interests" basis does not cover adoption analytics, so the ordinary balancing test applies and its outcome for a real firm is not guaranteed. The annexes are outlines, not legal advice. |
| D30 | State what leaves the firm in each model call, and list the processor points as limits | [UK GDPR Article 28](https://www.legislation.gov.uk/eur/2016/679/article/28) and ICO, [What needs to be included in the contract?](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/accountability-and-governance/contracts-and-liabilities-between-controllers-and-processors-multi/what-needs-to-be-included-in-the-contract/) (statute full; ICO page part): documented instructions, sub-processors, deletion, assistance. ICO (2024), [Response to the consultation series on generative AI](https://ico.org.uk/about-the-ico/what-we-do/our-work-on-artificial-intelligence/response-to-the-consultation-series-on-generative-ai/) (part): a provider that uses customer data to improve its own models acts as a controller for that. ICO, [A brief guide to international transfers](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/international-transfers/a-brief-guide-to-international-transfers/) (part): the transfer test and mechanisms. | Strong for the legal hooks; moderate as a checklist for model providers | The ICO publishes no checklist specific to model APIs; this list is derived from the legal hooks. The provider's own statements read on 4 December 2026 (30-day default retention, no training on API data by default, processing and storage outside the UK) are vendor statements read through a summarising tool, and must be re-read before being relied on. No real provider's terms were assessed. |
| D31 | Red route: recorded advice from the Data Protection Officer, decision by a named risk owner, reasons recorded if the advice is not followed | UK GDPR [Article 35(2)](https://www.legislation.gov.uk/eur/2016/679/article/35), [Article 38](https://www.legislation.gov.uk/eur/2016/679/article/38) and [Article 39](https://www.legislation.gov.uk/eur/2016/679/article/39) (full; unchanged in substance by the 2025 Act): the controller seeks the officer's advice; the officer is independent, takes no instructions, and must have no conflict of interests; the listed tasks are advising, monitoring and liaising. ICO, [Data protection officers](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/accountability-and-governance/guide-to-accountability-and-governance/data-protection-officers/) (full): the controller stays responsible; document the reasons if the advice is not followed. ICO, [Data protection audit framework: leadership and oversight](https://ico.org.uk/for-organisations/advice-and-services/audits/data-protection-audit-framework/toolkits/accountability/leadership-and-oversight/) (part): the officer takes no direct operational decisions about processing. Article 29 Working Party (2017), [Guidelines on Data Protection Officers, WP 243 rev.01](https://ec.europa.eu/newsroom/just/document.cfm?doc_id=44100) (part): autonomy does not bring decision-making powers. | Strong that advice must be sought and recorded and that reasons are recorded if it is not followed. Moderate (a well-supported inference, not an express rule) that the officer should not be the approver | No source read says an officer may never sign off, and the ICO lets the organisation choose who signs off a DPIA. So the spec says "more consistent with", not "required by". WP 243 is not binding in the UK. The audit framework is a toolkit, not statutory guidance. "Chief Risk Officer" is this project's choice of a named senior manager; no source prescribes the title. Whether a firm like this must appoint an officer at all was not assessed. |
| D32 | The eight approval points are presented in three tiers by consequence | GDS (2025), [AI Playbook for the UK Government](https://www.gov.uk/government/publications/ai-playbook-for-the-uk-government/artificial-intelligence-playbook-for-the-uk-government-html), Principles 4 and 10 (part): human control at the right stages; how much oversight depends on impact and risk. HM Treasury, [The Orange Book](https://www.gov.uk/government/publications/orange-book/the-orange-book-management-of-risk-principles-and-concepts) (part): decisions at each level, with escalation. | Moderate for proportionate oversight, by analogy. **Judgement call** for three tiers and for this grouping | Both sources are written for government. Neither prescribes tiers. |
| D33 | The Decision Log holds no data about monitored staff; approver names are kept with a stated basis; traces are redacted and time-limited | [UK GDPR Article 17](https://www.legislation.gov.uk/eur/2016/679/article/17) and ICO, [Right to erasure](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/individual-rights/individual-rights/right-to-erasure/) (full): erasure applies only on listed grounds, with exemptions. ICO, [Storage limitation](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/data-protection-principles/a-guide-to-the-data-protection-principles/storage-limitation/) (part): no fixed periods; the controller must justify each one. ICO (draft; consultation in 2025, page dated March 2026), [How does data protection law apply to blockchains?](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/data-sharing/distributed-ledger-technologies/how-does-data-protection-law-apply-to-blockchains/) (part): keep personal data off a record that cannot be altered, and store a pointer and a fingerprint. | Strong for the duties. Moderate, by analogy, for the separate-register design. The 90-day trace period is a **judgement call** | The ICO has published nothing on append-only audit logs as such. The ledger guidance is a draft and is about blockchains. Version 1's log keeps approver names in its rows; version 2 does not change that, and says so. |
| D34 | A three-way evaluation with repeated runs, Wilson intervals, equal budgets and a decision rule written first | Kapoor et al. (2025), TMLR (D19): compare against simple baselines, report cost with accuracy, repeat runs, hold answers out. Atil et al. (2025), [Non-Determinism of "Deterministic" LLM System Settings in Hosted Environments](https://aclanthology.org/2025.eval4nlp-1.12), Eval4NLP (abstract): accuracy varied by up to 15% across identical runs. Yao et al. (2025), [tau-bench](https://arxiv.org/abs/2406.12045), ICLR (part): pass^k, the chance that all k runs of a task succeed. Bowyer, Aitchison and Ivanova (2025), [Don't Use the CLT in LLM Evals With Fewer Than a Few Hundred Datapoints](https://proceedings.mlr.press/v267/bowyer25a.html), ICML (part; UK authors): use Wilson or Bayesian intervals at small samples. Miller (2024), [Adding Error Bars to Evals](https://arxiv.org/abs/2411.00640) (part; vendor preprint): repeated runs of one question are not independent. | Strong for the method. The thresholds in the decision rule are **judgement calls** | With 20 runs the intervals are wide, so many comparisons will be inconclusive. Overlap of two intervals is a cautious rule of thumb, not a test of the difference. The tasks are synthetic. |
| D35 | The follow-up check is descriptive: "moved", never "worked" | Barnett, van der Pols and Dobson (2005), [Regression to the mean: what it is and how to deal with it](https://doi.org/10.1093/ije/dyh299), International Journal of Epidemiology 34(1) (abstract): unusually low or high readings tend to be followed by readings nearer the average, most of all in a group chosen for its starting value, so ordinary variation can look like real change. | **Judgement call**, resting on a well-established statistical effect (one source, abstract read). The comparison with the rest of the firm, the windows and the 3-point threshold are all this project's choices | A comparison group reduces the problem but does not remove it. A staggered rollout would be stronger and is not built. |
| D36 | No verbatim quotes leave the labelling step; themes only for groups of 10 or more; identifiers removed | NHS Staff Survey (2026), [Confidentiality guidance](https://www.nhsstaffsurveys.com/static/73428df9b7c739d709332b4ef5880ea2/NSS-Supporting-Confidentiality-Guidance-2026.pdf) (full): identifiers must be removed from comments, and a comment must not be traceable to a small sub-group. UK Data Service, [Anonymisation for text data](https://ukdataservice.ac.uk/learning-hub/data-producer-support/preparing-data-for-sharing-and-reuse/anonymising-data-and-protecting-participants/anonymisationfortextdata/) (full): removing names alone is not enough. ICO anonymisation guidance (D28). | Moderate, by reasoning. "No verbatim quotes" and "10" are cautious **judgement calls** | No source states a "no verbatim quotes" rule; NHS guidance allows redacted comments. No peer-reviewed study of re-identification from workplace survey comments was found. A withdrawn Cabinet Office notice used a floor of 30 comments. |
| D37 | Direct API calls and a small loop of our own; no agent framework | Anthropic (2024) (D17) recommends starting with direct API calls: vendor opinion. | Weak. **Judgement call** | No study compares frameworks with hand-written loops. The honest reasons are being able to explain every line, no third-party dependency, and a platform-neutral transfer. The cost is that retries, concurrency and tracing are written and tested by hand. |
| D39 | The vendor terms check: a model extracts the vendor's position with a quote; code verifies every quote; a mismatch can only set an answer to Unknown | Gierbolini-Rivera et al. (2026), [Generative Artificial Intelligence for Qualitative Methods in Health Research: Rapid Review](https://doi.org/10.2196/98551), JMIR 28 (read through a summary, about two thirds of the page; details to be confirmed): 42 studies; fabricated or misattributed quotes were reported in four of the five studies that asked models to extract quotes. NCSC (2025) (D38): rely on deterministic safeguards. Key decision 22 and P6: Unknown counts as the riskier answer. | Weak to moderate for verifying quotes in code (a rapid review, in health research, read through a summary). The list of questions, exact matching after normalising white space, and the Unknown effect are **judgement calls** | No study of model extraction from vendor or contract terms was read. Exact matching will discard a correct quote that the model has tidied. The mapping of questions to form answers is not yet checked (Section 5.2). |
| D40 | Smaller choices made in this spec, each a **judgement call** with its reason | The fixed `factor` list and the three-value `support` field, with rank and no confidence scores (so that code can compare and score reports; a number would look more precise than it is). The codebook's contents (short and broad). A Reviewer pass is logged and not displayed (the automation-bias evidence in D2 suggests a visible pass would be read as assurance). Twelve seeded drafts, six sound and six faulty (enough to show both kinds of error; small enough for the programme lead to label). "Top two hypotheses" as the correctness rule, and a 5-run pilot before the full evaluation. The 2-second stagger, the text cut-offs of 200 and 300 characters, and every numeric limit in Section 4.2. One planning round. The risk owner's title. | **Judgement calls**, labelled here so that none passes as evidence-based | Each could reasonably be set differently; all are frozen before T14 and changed only through A8. |
| D38 | Free text is data: labels and verified quotes only; no tier, approval, figure or choice depends on it | NCSC (2025), [Prompt injection is not SQL injection (it may be worse)](https://www.ncsc.gov.uk/blog-post/prompt-injection-is-not-sql-injection) (full): models do not separate instructions from data, so rely on deterministic safeguards and limited privileges. Liu et al. (2023), [Formalizing and Benchmarking Prompt Injection Attacks and Defenses](https://arxiv.org/abs/2310.12815) (part): injected instructions inside data succeed often against undefended applications. Beurer-Kellner et al. (D20): constrain the output of any step that reads untrusted text. | Strong for the principle | The risk is contained, not removed: an injected comment could still earn a wrong label, which is why no decision rests on a single label and labels are counted, not acted on. None of the text-coding studies in D23 tests injected instructions. |

---

## Annex A. DPIA outline for Fictional Services (one page) [new]

An outline for a fictional firm, to show the shape of the assessment. It is not a completed DPIA and not legal advice. Headings follow UK GDPR Article 35(7) and the ICO's seven steps (Section 17, D29). The file is `governance/dpia-outline.md`.

| Heading | Outline content |
|---|---|
| 1. Why a DPIA is needed | AI is an innovative technology on the ICO's list; it is combined here with systematic monitoring of workers, whom the ICO treats as potentially vulnerable because of the imbalance of power. The ICO also advises a DPIA for worker monitoring even where one is not strictly required. |
| 2. The processing | Weekly AI tool use per pseudonymous staff ID (from the Microsoft 365 usage report); anonymous pulse scores and one optional comment; helpdesk tickets; champion notes; capability results. About 1,500 staff. Python aggregates the data; a model API receives suppressed aggregates and, in one step, free text (Section 4.4). Retention: traces 90 days; source data per the firm's schedule. |
| 3. Purposes | To understand and improve AI adoption by function, target support, and govern AI risk. **Not** to assess, manage or discipline any individual. |
| 4. Consultation | Staff or their representatives are consulted, or the reason for not doing so is recorded. Also consulted: the Data Protection Officer, information security, the model provider as processor. (Designed, not done: the firm is fictional.) |
| 5. Necessity and proportionality | Less intrusive options considered: platform aggregates only, with no per-person records; shorter retention; no free text. Per-person records are kept only to count distinct people in fixed cuts. Function creep is prevented by rule: individual-level and HR-purpose questions are refused. |
| 6. Legitimate interests | **Purpose test:** the firm has a real interest in knowing whether a costly tool is used and where support is needed; staff benefit from targeted help. **Necessity test:** aggregates by function could come from the platform alone, so the case for cuts by role level and location must be made, and is weaker; if it cannot be made, those cuts are dropped. **Balancing test:** staff would expect usage reporting at team level, and would not expect it to reach their manager about them; comments may reveal health or union matters, which are special category data: staff are asked not to include them, and if they are likely to be captured the firm must also identify a condition for processing them; the comment is optional; safeguards are in Section 8.4. **Other bases rejected:** consent is not usually appropriate in employment; contract does not fit monitoring for improvement; the recognised legitimate interests list does not cover this. **Right to object:** stated in the staff notice, with how to use it. **Record:** outcome, date, owner, review trigger. |
| 7. Risks to individuals | Re-identification from small groups or by subtraction; a person identified from free text; data reused for performance management; wrong inferences about a group; text sent to a provider outside the UK; a chilling effect on honest survey answers. Each rated for likelihood and severity. |
| 8. Measures | Pseudonymous IDs; aggregation in code; threshold of 10 with secondary suppression; fixed cuts; no verbatim comments; codes only from the labelling step; refusal rules with tests; trace redaction and retention; access limited to the programme office and system owner; processor terms (retention, no training use, sub-processors, transfer mechanism) settled before any real data is used. |
| 9. Residual risk and outcome | Each risk recorded as removed, reduced or accepted. If a high risk cannot be reduced, the regulator is consulted before processing starts. |
| 10. Advice and decision | The Data Protection Officer's advice, recorded with its date. The decision by a named accountable senior manager, with reasons if the advice is not followed. |
| 11. Review | Owner and date; reviewed when a data source, cut, purpose or provider changes. |

---

## Annex B. Staff notice for Fictional Services (one page) [new]

A draft notice for a fictional firm, covering the items UK GDPR Articles 13 and 14 require (Section 17, D29). The file is `governance/staff-notice.md`. Names and contact details are placeholders.

> **How we use information about AI tool use at Fictional Services**
>
> **Who we are.** Fictional Services is responsible for this information. Contact: the AI programme office. Our Data Protection Officer can be reached at [contact].
>
> **What we collect.** From the firm's Microsoft 365 reports: whether, and on how many days, you used the AI tools each week. From the monthly pulse survey, which is anonymous: scores, and a comment if you choose to leave one. From the IT service desk: tickets about AI tools. From AI champions: short weekly notes. From the capability assessment: your result.
>
> **Why.** To see where AI tools are helping and where teams need more support, and to manage the risks of using AI. **We do not use this information to assess, manage or discipline any individual, and the system is built to refuse questions about a named or identifiable person.**
>
> **Our lawful basis.** Legitimate interests: running the AI programme well and supporting staff. We have assessed this against your interests and will share a summary on request.
>
> **How it works.** Your name is replaced with a code before analysis. Reports show groups, never individuals. We do not report on any group of fewer than 10 people, and we hide further figures where a small group could be worked out by subtraction. Comments are sorted into themes by an AI model; no one at the firm is shown your words, and we report themes only for groups of 10 or more. Please do not name colleagues or clients in a comment.
>
> **Who receives it.** The AI programme office and the system owner. An AI model provider processes summary figures and the text of comments, tickets and notes on our behalf, under contract, and [subject to the contract] may not use them to train its models. [Where the provider processes data outside the UK, the safeguard we rely on is stated here.]
>
> **How long we keep it.** Technical records of each analysis: 90 days. Source data: as set out in the firm's retention schedule.
>
> **What is optional.** The survey comment is optional. Leaving it blank has no consequence.
>
> **Automated decisions.** We make no automated decisions about you with this information.
>
> **Your rights.** You can ask to see the information we hold about you, to have it corrected, erased or restricted, and to receive a copy.
>
> **Your right to object.** You can object to this use of your information at any time by contacting [contact]. We will stop unless we can show compelling reasons to continue.
>
> **Complaints.** You can complain to us at [contact]. You can also complain to the Information Commissioner's Office.
>
> **Changes.** We will tell you before we change what we collect or why.

---

## Annex C. Changes from version 0.7 [new]

| Section | Change | Reason |
|---|---|---|
| Header | Version 1.0; author shown by handle | Key decision 29; key decision 23 (no full name in public releases) |
| 1 | Agreed description; leads with one decision; version 2 rationale; target script rewritten; runtime and key handling | Key decisions 29 and 30 |
| 2 | P5 and P7 amended; P9 to P13 added | Worker monitoring; one external model API; new controls |
| 3 | Five roles; role inventory added | Key decision 30 |
| 4 | Building blocks extended; runtime, limits, parallel runs, replay; new diagram; what leaves the firm | Key decisions 29 and 31 |
| 5 | Chief of Staff plans within a menu; Intake adds the vendor terms check; Investigator replaces two agents; Change and Enablement on the runtime; Reviewer and text labelling added; version 1 agents kept as baseline | Key decisions 29 and 31 |
| 6 | A2 route changed (advice, then a risk owner decides); A8 extended; three tiers | Key decision 30, verified in T31 |
| 7 | Decision Log content corrected and linked to traces; trace design, redaction and retention | Key decision 30, with the wording "no personal data" corrected |
| 8 | Version 2 inputs with source, owner, cadence and reader; outputs with reader and decision; disclosure control rules | Key decisions 29 and 30 |
| 9 | Scenario and pack template for version 2 | Key decision 29 |
| 10 | F1 to F14 re-checked; F15 to F31 added | Brief |
| 11 | Three-way evaluation fixed in advance, with a decision rule | Key decisions 29 and 30 |
| 12, 13 | Layout, commands and build order for version 2 | - |
| 14 | Two-stage transfer; no MCP server | Key decisions 30 and 31 |
| 15 | Version 2 references added | - |
| 16 | Stated limits added | - |
| 17 | Four corrections to version 1 rows; D17 to D40 added | T31 research |
| Annexes | DPIA outline, staff notice, this table | Key decision 30 |

**Conflicts between earlier texts, and how this spec resolves them.** Simulated weeks: 6 (key decision 31 supersedes 8 and 4). Investigators: parallel (key decision 31 supersedes the sequential cut). MCP server: not built. Change and Enablement: on the runtime with read-only tools (key decision 31). Comment-theme rule: Wen et al. is no longer cited for the group size or the ban on quotes, because the paper does not address them. Review rounds: at most two reviews and one revision per draft (key decision 29), where the T35 and T37 briefs said two revisions. Decision Log: "no personal data" (key decision 30) is corrected to "no data about monitored staff", because the log holds approvers' names and reasons. Version 1 files: one approved change, to the Red route in T36 through A8.

**Points for the programme lead to decide** (none blocks T32 or T33): (1) whether A8 should also move from approval by the Data Protection Officer to recorded advice; (2) the risk owner's title in the fictional firm (Chief Risk Officer is assumed); (3) whether the cuts by role level and location survive the necessity test in Annex A, since dropping them would simplify disclosure control but remove part of what the Investigator can find; (4) confirmation of the reading of "two rounds" as two reviews and one revision.
