# Diagrams

All data is synthetic. These diagrams show the design in [design-spec.md](../design-spec.md). The stage order in Diagram 3 follows `run_pack` in [core/pack_run.py](../core/pack_run.py) and [RUNTIME.md](../RUNTIME.md).

## Diagram 1: weekly flow

```mermaid
flowchart TB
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

Code works out the flags. One model call picks investigations from a fixed menu. Investigators run in parallel through read-only tools. Code joins the reports and checks every figure. A person approves.

## Diagram 2: role inventory

Colour key: green is Rules (no model), blue is Model, yellow is Person. Where a role is rules plus a bounded model call, the model call is drawn as its own box.

```mermaid
flowchart LR
    subgraph CS["Chief of Staff"]
        CS1["Routing, menu limits, pack, figures, log"]
        CS2["Choice of investigations, steer"]
    end
    subgraph IT["Intake and Triage"]
        IT1["Form, tier, route, register"]
        IT2["Vendor terms extraction (not built)"]
    end
    INV["Investigator"]
    CE["Change and Enablement"]
    RV["Reviewer"]
    LB["Text labelling"]
    RU["Triage rules, arithmetic, approvals, log, follow-up"]
    PE["Programme lead and named approvers"]
    classDef rules fill:#d1e7dd,stroke:#0f5132
    classDef model fill:#cfe2ff,stroke:#052c65
    classDef person fill:#fff3cd,stroke:#664d03
    class CS1,IT1,RU rules
    class CS2,IT2,INV,CE,RV,LB model
    class PE person
```

The role inventory as a table is at the end of this page.

## Diagram 3: one pack run

Stage order from `run_pack` in [core/pack_run.py](../core/pack_run.py). The run is refused before any model call if a gate fails.

```mermaid
sequenceDiagram
    participant PL as Programme lead
    participant CS as Chief of Staff code
    participant M as Model
    participant IV as Investigators
    participant CE as Change and Enablement
    participant RV as Reviewer
    participant LG as Decision Log
    PL->>CS: Request the weekly pack
    CS->>CS: Gates - week, log chain, data check
    CS->>LG: Log the route
    CS->>CS: Base run, flags, eligible menu items
    CS->>M: Plan call - choose from menu
    M-->>CS: Menu IDs with reasons
    CS->>CS: Enforce menu and budget
    par Run 1
        CS->>IV: Investigator run 1
    and Run 2
        CS->>IV: Investigator run 2
    and Run 3
        CS->>IV: Investigator run 3
    end
    IV-->>CS: Reports and fact ledgers
    CS->>CS: Join reports in code
    CS->>LG: Log rows in menu order
    CS->>CS: Follow-up checks that are due
    CS->>CE: Plan for the top issue
    CE->>RV: Draft plan after code checks
    RV-->>CE: Verdict
    CS->>M: Steer call - short text
    M-->>CS: Steer
    CS->>CS: Provenance check on every figure
    CS->>RV: Review the pack draft
    RV-->>CS: Verdict
    CS->>PL: Pack and A5 card
    PL->>LG: decide - name, reason, checked figure
```

Notes:

- Only the orchestrator writes to the Decision Log, after the parallel runs have finished.
- A failed run shows as "Not available this week" and the pack still builds.
- A pass from the Reviewer is logged and not displayed. A fail is shown with the draft.
- Limits (steps, seconds, tokens, runs) are enforced in code. Values are in [RUNTIME.md](../RUNTIME.md).

## Diagram 4: testing pyramid

Layers are stacked with the narrowest, slowest and costliest at the top and the widest, cheapest and most repeatable at the bottom. Counts are from [run-data/RESULTS.md](run-data/RESULTS.md). The model layers (agent-session runs and the three-way evaluation) are agent-session checks (Claude models acting through files), not paid API runs. Commands and detail are in [TESTING.md](TESTING.md).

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

## Diagram 5: governance

Three approval tiers and the eight named points. Detail is in [GOVERNANCE.md](GOVERNANCE.md).

```mermaid
flowchart TB
    subgraph T1["Tier 1: sets rules or accepts high risk"]
        A2["A2 Red use case"]
        A8["A8 Rules and settings"]
    end
    subgraph T2["Tier 2: commits the firm to act"]
        A1["A1 New use case"]
        A3["A3 Intervention plan"]
        A4["A4 Message to staff"]
    end
    subgraph T3["Tier 3: confirms a record or report"]
        A5["A5 Steering pack"]
        A6["A6 Benefit baseline"]
        A7["A7 Close a condition"]
    end
    AG["Agents recommend only"]
    PE["Named person runs decide"]
    LOG[("Decision Log - hash chained")]
    AG --> A1 & A3 & A4 & A5
    AG -.->|flags| A6 & A7
    A1 --> A2
    A1 & A2 & A3 & A4 & A5 & A6 & A7 & A8 --> PE
    PE --> LOG
    classDef tier1 fill:#f8d7da,stroke:#842029
    classDef tier2 fill:#fff3cd,stroke:#664d03
    classDef tier3 fill:#d1e7dd,stroke:#0f5132
    class A2,A8 tier1
    class A1,A3,A4 tier2
    class A5,A6,A7 tier3
```

## Role inventory

Source: the code as built, after [design-spec.md](../design-spec.md), Section 3.1. The spec states plainly that only the Investigator is an agent by its definition. The system is called multi-agent because several Investigator runs work in parallel under an orchestrator and a separate Reviewer checks the result. The classes are defined by a test: Rules means no model is called; Single model call means one request and one answer with no tools; Model call with tools is a short bounded exchange with a few named read-only tools; Model loop means the model chooses the next step and decides when to stop, within limits set in code.

| Role | What it does | Rules / Model loop / Single model call / Person |
|---|---|---|
| Chief of Staff | Applies fixed routes and refusals. Chooses investigations from a fixed menu within a budget. Assembles the one-page pack | Rules, plus two single model calls per pack (choice, steer) and at most one rewrite of the steer after review |
| Intake and Triage | Turns a new idea into a tier, route, conditions and register entry by fixed rules | Rules |
| Investigator | Plans its own read-only analysis for one menu question. Returns ranked hypotheses with evidence for and against | Model loop |
| Change and Enablement | Drafts a targeted plan for a stalling group from the evidence pack | Model call with tools (three read-only tools in a fixed order, small step limit). This class is not in the list above |
| Reviewer | Checks a draft against its evidence in a separate context. Returns pass or fail with reasons. Cannot edit, approve or send | Single model call per review round, at most two rounds per draft |
| Text labelling (a pipeline step, not a role) | Gives each comment, ticket or champion note one code from a fixed list | Single model calls, in batches |
| Triage rules, arithmetic, approvals, Decision Log, follow-up check | Decide every tier, do every sum, record every decision | Rules |
| Programme lead and named approvers | Approve or reject at A1 to A8 by running `decide` themselves | Person |
