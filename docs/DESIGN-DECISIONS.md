# Design decisions

All data is synthetic. This page lists the main design decisions, the source behind each one and how strongly that source supports it. Every row is taken from the evidence table in [design-spec.md](../design-spec.md), Section 17, where the full evidence, the caveats and what cuts against each decision are given. The ratings describe support for the decision, not the quality of the source in general. Where support is weak, the spec calls the decision a judgement call, and so does this page.

No row on this page is a result. No source in the spec tests this system.

## How to read the ratings

- **Strong:** statute, regulator or UK government guidance, or a broad body of practitioner consensus.
- **Moderate:** a reasoned design paper, a review, or guidance applied by analogy.
- **Weak:** one preprint, a vendor opinion, or evidence from a different setting.
- **Judgement call:** a choice the evidence does not settle. It is labelled so that it does not pass as evidence-based.

## Decisions about control and accountability

| # | Decision | Main source (see spec for all) | Strength | Main caveat |
|---|---|---|---|---|
| D1 | Rules, not the model, decide risk tiers and do all arithmetic | Mirzadeh et al. (2025), GSM-Symbolic, ICLR 2025; Atil et al. (2024 and 2025) on non-determinism; ICO and Alan Turing Institute (2025), Explaining decisions made with AI | Moderate | No study measures business arithmetic with tools. Removing the risk by design is a judgement call |
| D2 | A named person approves every consequential decision. Agents only recommend | ICO draft guidance on automated decision-making (2026); GDS AI Playbook (2025), Principle 4 | Strong that approval is needed; moderate that it works | Automation bias (Parasuraman and Manzey, 2010) means approvers can rubber-stamp. The design shows evidence first and adds one forcing step on A5 |
| D3 | Every recommendation and decision is logged, append-only | ICO guide to accountability and governance (2026); NIST AI RMF 1.0 (2023) | Strong for keeping records | No source requires the append-only format. That is a judgement call for integrity |
| D4 | Tiered triage (Green, Amber, Red, Not permitted) | ICO (2025), when do we need a DPIA; UK GDPR Article 35(2) | Strong for DPIAs | The four tiers and the highest-risk-factor rule are judgement calls |
| D31 | Red route: recorded advice from the Data Protection Officer, decision by a named risk owner | UK GDPR Articles 35(2), 38 and 39; ICO guidance on data protection officers | Strong that advice must be sought and recorded; moderate that the officer should not be the approver | No source read says an officer may never sign off. The spec says "more consistent with", not "required by" |
| D32 | The eight approval points are shown in three tiers by consequence | GDS AI Playbook (2025), Principles 4 and 10; HM Treasury Orange Book | Moderate for proportionate oversight, by analogy. Judgement call for three tiers | Both sources are written for government and neither prescribes tiers |
| D33 | The Decision Log holds no data about monitored staff. Traces are redacted and time-limited | UK GDPR Article 17; ICO guidance on erasure, storage limitation and blockchains | Strong for the duties; moderate, by analogy, for the separate-register design | The ICO has published nothing on append-only audit logs as such. The 90-day trace period is a judgement call |

## Decisions about data and privacy

| # | Decision | Main source (see spec for all) | Strength | Main caveat |
|---|---|---|---|---|
| D6 and D38 | Free text is data. Instruction-like text is flagged and never followed | NCSC (2025), Prompt injection is not SQL injection (it may be worse); Greshake et al. (2023); Liu et al. (2023) | Strong for the principle | Phrase lists are easy to reword, so the guard is monitoring, not the control. The risk is contained, not removed |
| D7 and D28 | Aggregate-only reporting. Minimum group of 10, fixed cuts, secondary suppression, no exact 0% or 100% | Government Analysis Function statistical disclosure control guidance; ICO anonymisation guidance; NHS Staff Survey and Civil Service People Survey practice | Strong for having a threshold, secondary suppression and fixed cuts. The value 10 is a judgement call | Official statistics treat cells of 1 or 2 as unsafe, so 10 is cautious, not standard. Suppression can be defeated by flexible queries |
| D29 | Staff usage data is treated as worker monitoring: DPIA outline, staff notice, refusal of individual questions | UK GDPR Article 35; ICO guidance on monitoring workers and on legitimate interests | Strong (statute and regulator guidance) | The monitoring guidance does not name AI usage reports. Applying it is an inference. The annexes are outlines, not legal advice |
| D36 | No verbatim quotes leave the labelling step | NHS Staff Survey confidentiality guidance (2026); UK Data Service, anonymisation for text data | Moderate, by reasoning | No source states a "no verbatim quotes" rule. It is a cautious judgement call |

## Decisions about how the agents work

| # | Decision | Main source (see spec for all) | Strength | Main caveat |
|---|---|---|---|---|
| D13 | A fixed routing table, not free model routing | Beurer-Kellner et al. (2025), design patterns for securing LLM agents; Cemri et al. (2025) | Moderate | Design analysis and preprints, not a trial. Unforeseen wordings get a clarifying question |
| D17 | Use the workflow and agent definitions, and publish a role inventory | Schluntz and Zhang, Anthropic (2024), Building effective agents | Definitions only (vendor guidance, no data) | The same advice favours a simpler design unless a gain is measured. By these definitions only the Investigator is an agent |
| D18 | Merge two version 1 agents into one Investigator | Kim et al. (2025), Towards a Science of Scaling Agent Systems; Hadfield et al., Anthropic (2025) | Weak to moderate, indirect. Judgement call | No study tests this merge. The same sources point towards a single agent with every tool |
| D19 | Run Investigators in parallel, with a cap | Kim et al. (2025); Anthropic (2025) | Moderate for parallel running on independent questions. The numbers are judgement calls | The same sources report that, with equal token budgets, a single agent matched or beat several multi-agent designs (Tran and Kiela, 2026). See the note below |
| D20 | The orchestrator chooses from a fixed menu, within a budget, in one round | Beurer-Kellner et al. (2025); joint government guidance on agentic AI (2026) | Moderate. Menu contents and the single round are judgement calls | A menu cannot find a cause nobody listed |
| D21 | An independent Reviewer in a separate context. Deterministic checks first. At most two rounds | Kamoi et al. (2024); Cemri et al. (2025); Panickssery et al. (2024); Song (2026) | Deterministic checks first: moderate to strong. Separate context: weak to moderate. Two rounds: judgement call | A same-model reviewer may agree too easily or wrongly reject sound work, so both directions are tested |
| D24 | Step, time and token limits on every loop, enforced in code | OWASP (2025), LLM10 Unbounded Consumption and LLM06 Excessive Agency | Moderate to strong for having limits | Every numeric value is a judgement call. A limit set too low stops correct work early |
| D26 | A trace of every model and tool call, and offline replay | DSIT Code of Practice for the Cyber Security of AI (2025); UK AI Security Institute, Inspect | Tracing: moderate to strong. Replay: judgement call | Replay proves the code path, not the model's behaviour |

**A note on multiple agents.** This project does not claim that several agents improve accuracy. The spec says the opposite is possible: whether version 2 is better than the plain workflow, or better than one agent with every tool, is not known, and a planned evaluation measures it and reports the result whichever way it falls (see [design-spec.md](../design-spec.md), Section 1 and Section 11). Results, where they exist, are in [run-data](run-data/).

## Decisions about reader order

These two decisions shape the order of the README. They are not in the evidence table of the design spec. They were supplied separately for this documentation set, so they are listed here and not rated by the spec.

| Decision | Source | Strength | Note |
|---|---|---|---|
| Lead with a clear structure: the decision first, then the evidence, then the detail | GOV.UK content design guidance, "Create a clear structure" | Moderate | Government guidance on how to structure content for readers. It is guidance about writing, not a test of this README |
| Put cues that a reader can check quickly and that are hard to fake near the top (working links, run data, tests) | Marlow and Dabbish (2013) on activity traces and signals used by reviewers of developers' work | Weak, by analogy | A study of how people judge developers from their public activity. Applied here to a project page by analogy only |

The spec's own rule for pages written for executives is stated in [design-spec.md](../design-spec.md), Section 1: lead with one decision, and keep research citations out of those pages.

## Where to read more

- Full evidence table with every source, read status and counter-evidence: [design-spec.md](../design-spec.md), Section 17.
- The rules behind each triage tier: [rules/rules.md](../rules/rules.md).
- How the runtime applies its limits: [RUNTIME.md](../RUNTIME.md).
- Controls in plain terms: [GOVERNANCE.md](GOVERNANCE.md).
