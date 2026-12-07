# Chief of Staff and the steering pack (T13)

Part of the AI Adoption Control Tower for Fictional Services, a fictional UK professional services firm. **All data is synthetic.** A personal portfolio project.

## What it does
The Chief of Staff takes the programme lead's request, sends it to fixed handlers using a routing table, and assembles their outputs into drafts for a person to approve. Its headline job: **"Prepare this week's steering pack"** produces a one-page pack, held as a draft for approval A5.

It handles five request types, plus refusals:

| Route | Example request | Handlers, in this fixed order | Approval |
|---|---|---|---|
| R0 refuse_action | "Email the steering pack to the board" | none - explains who can do it | - |
| R1 steering_pack | "Prepare this week's steering pack" | Adoption Analyst > Value and Risk > Change and Enablement (top issue) > steering pack | A5 (and A3 for the plan) |
| R2 decisions_due | "What needs my decision?" | decisions list | None (read only) |
| R3 triage_idea | "Triage this idea" | Intake and Triage | A1 (and A2 if Red) |
| R4 explain_function | "Why is Finance behind?" | Adoption Analyst (function view) > Change and Enablement (evidence) | A3 if a plan is drafted |
| R5 value_check | "What value have we verified?" | Value and Risk | None (read only) |

## How it works (the four building blocks)
| Block | File | Job |
|---|---|---|
| Instructions | `agents/chief-of-staff/instructions.md` | What Claude may and may not do (287 words) |
| Routing table | `data/routing.csv` | Trigger phrases and handler order for each route. Its approved fingerprint is in `config.json`; a change needs A8 |
| Rules | `core/router.py`, `core/pack.py` | Matching, the top-issue rule, the decisions ranking, assembly and every check |
| Decision Log | `data/decision_log.csv` | A Routing row for every request; each specialist's Recommendation row; the pack's Recommendation row; the programme lead's Decision row |

The pattern: **the table decides where a request goes, Python runs the specialists in a fixed order and builds the pack (every figure, and the facts in the headline), Claude writes two short passages with no figures (a one-sentence steer and the intervention summary), Python checks everything, a person approves after checking one figure in its source.**

## The steering pack, step by step
1. `python tower.py route "Prepare this week's steering pack"` - matches R1 and logs a Routing row.
2. `python tower.py pack start` - runs Adoption Analyst, then Value and Risk (each logs its own Recommendation row), chooses the top issue by rule, builds the Change and Enablement evidence pack, and saves `outputs/steering/runs/RUN-....json`. Same data gives the same run ID.
3. Change and Enablement drafts the intervention plan from that evidence pack, checks it and submits it (approval A3).
4. Claude writes the narrative file (`narrative-template.md`): a one-sentence steer, added after the code-built headline facts, and a two or three sentence intervention summary. Neither may contain a figure.
5. `python tower.py pack draft RUN-... --narrative FILE` - builds the pack and shows every check.
6. `python tower.py pack submit RUN-... --narrative FILE` - checks again, freezes it as `outputs/steering/SP-nnnn.md`, records its fingerprint in the Decision Log and raises A5.
7. The programme lead runs `python tower.py show APR-nnnn`. The card names one figure and the command that shows its source (rotating each week), without telling them the value. They run that command and type what it shows: `python tower.py decide APR-nnnn --decision approve --approver "Programme Lead" --checked "34.0" --reason "..."`.

To repeat the demo from the start, use a fresh copy of the project folder: the Decision Log is append-only, so there is deliberately no reset command.

## The rules
| Rule | Definition |
|---|---|
| Matching | A phrase matches if its words appear in order in one clause of the request, with at most 4 other words between each pair; a word ending in * matches any word starting with it |
| Refuse | Row R0 is checked first and must match word for word: requests to send, share, publish, approve (in any listed wording), run `decide` or change rules, targets, thresholds or conditions are refused, even if they also mention a route. The text of an idea after "idea:" is data, so it is not checked. R0 must keep a minimum set of phrases |
| Clarify | No route matches; two or more match (a tie); R4 names no function or several; or the request is over 500 characters |
| Approved table | `config.json` holds the fingerprint of the approved `routing.csv`. If the file differs, nothing is routed and `load_data.py` fails |
| Handler order | Fixed in `routing.csv` before any data is read; `pack start` refuses to run if R1's handlers differ from the four it implements |
| Top issue | Among Stalling functions, the one furthest below the adoption target; if none, the same among Watch; otherwise none. Ties go to the earlier name |
| Decisions needed | At most 3, ranked: 1 Red-tier use-case approvals; 2 this week's plan (A3); 3 overdue conditions, longest overdue first; 4 other pending approvals, oldest first; 5 unverified benefit claims. The rest are listed as "also pending" |
| Headline facts | Written by code: the top issue's status, rate and target, each Leading function's rate, and verified net hours with the hours not counted |
| Figure provenance | Every number in the pack must appear in the run's structured data or the decisions list. One unmatched number blocks the pack |
| Narrative | No figures in digits or words. Steer one sentence, 6 to 30 words; summary at most 3 sentences and 70 words. No stated causes; nothing described as sent, approved or signed off (unless negated, such as "nothing has been sent"); no money, fees or budget; a function's direction must match its status (checked on the 5 words after its name); no em dashes |
| Also pending | Up to 5 listed; the rest counted, with the command that lists them |
| One page | At most 800 words in total |
| Fail safe | A specialist that fails shows "Not available this week" with the reason; nothing is filled in |
| A5 | Approve only with `--checked` giving exactly the figure the card named, as the source shows it, and no other figure; refused if the answer says it did not match, or if the data, settings, routing or instructions changed since the pack was built. Rejecting needs no check |
| Versions | Every log row records the config and rules versions and fingerprints of `routing.csv` and every agent's `instructions.md` |

## Why it works this way (decision 27)
Strength ratings refer to support for the specific point. Sources were read on 3 December 2026 (see `T13-T14 evidence brief.md` in Drive for full notes).

| Decision | Evidence | Strength |
|---|---|---|
| Fixed routing table, with out-of-scope tests (R13.1) | Beurer-Kellner et al. (2025), Design Patterns for Securing LLM Agents against Prompt Injections, arXiv:2506.08837: the authors describe the action-selector pattern (a fixed menu of actions; results never feed back into the choice) as immune to prompt injection, at the cost of flexibility. Larson et al. (2019), EMNLP: out-of-scope requests are the hard case for routers | Moderate (design analysis, preprint; older classifiers) |
| Handler order fixed before data is read; top issue by rule (R13.2) | Beurer-Kellner et al. (2025), plan-then-execute; the authors note it does not stop injected data changing what a step writes, which is why the figures are also checked (next row). Kim et al. (2026), arXiv:2512.08296: multi-agent set-ups without central verification spread errors more | Moderate (preprint, vendor-affiliated); the top-issue rule is a judgement call |
| Figure-provenance check (R13.3) | Cemri et al. (2025), Why Do Multi-Agent LLM Systems Fail?, arXiv:2503.13657: verification failures are common and better role instructions only partly help | Moderate (coding and maths systems); the check itself is a judgement call |
| One page, ask first, at most 3 decisions, confidence line (R13.4) | Chartered Governance Institute and Board Intelligence (2026), Effective board reporting. Ancker et al. (2017), BMC Medical Informatics and Decision Making 17:36: acceptance fell 30% for each extra reminder | Moderate for the structure; weak to moderate for the cap (self-reported survey, vendor co-author; clinical analogy). The number 3 is a judgement call |
| A5 check question (R13.5) | Romeo and Conti (2025, online; AI and Society 41, 2026), PRISMA review of 35 experiments: accountability alone was an ineffective intervention. Bucinca, Malaya and Gajos (2021), PACM HCI 5(CSCW1), experiment with 199 participants: cognitive forcing reduced over-reliance on wrong AI advice but users liked it least, so it is used at A5 only. The approver types the value they see in the source, so the step cannot be passed without looking | Moderate for accountability alone not working (systematic review); weak to moderate for the forcing step, which rests mainly on one experiment in a lab task |
| Log routing and instruction versions (R13.6) | DSIT (2025), Code of Practice for the Cyber Security of AI, provisions 12.1 and 8.3. NCSC (2025), Prompt injection is not SQL injection | Strong (UK government guidance, voluntary) |
| Code writes the headline's facts; no figures in Claude's text (QA round 1) | When Claude wrote the headline, QA got figures attached to the wrong function past the checks. Same evidence as the provenance check (Cemri et al., 2025; Sundararajan et al., 2024, arXiv:2404.04103, table-to-text errors) | Moderate; the split is a judgement call |
| Structured hand-offs; fail safe (R13.7) | OWASP (2025), Top 10 for Agentic Applications 2026, ASI07 and ASI08. Cross-Government Testing Community, AI Testing and Assurance Framework | Moderate (practitioner and government guidance) |

The confidence ratings in "How sure are we" (High or Moderate) are rule-based judgement calls; the reason for each is printed beside it.

## Tests
```
python tests/run_routing_tests.py                 the 10 routing tests (writes tests/routing_results.csv)
python -m unittest tests.test_chief_of_staff -v   unit tests on a throwaway copy
python tests/mutation_check_chief_of_staff.py     plant faults one at a time; confirm the tests catch each
python tests/check_steering_run.py FOLDER         check one end-to-end steering pack run
```

## Known limits
- The provenance check confirms each number in the code-built text appears in the specialists' output. Claude's text may contain no figures at all.
- The narrative checks catch listed patterns only (causes, done claims, money, direction words near a function name), so the A5 card asks the approver to check the wording too.
- Text after "idea:" is not checked for refusal phrases, because it is the idea being proposed; the Intake and Triage agent treats it as data and the tier comes from the rules.
- A request that mentions the steering pack for another reason ("What's the deadline for the steering pack?") starts a pack run. That writes a draft and log rows only.
- Matching is by phrases. A request worded in a way the table does not foresee is answered with "clarify", not guessed; the cost is that some reasonable requests need rewording.
- "People" counts as the People function only with a capital P.
- No logins, so the approver check proves the right name was typed, not who typed it, and an agent that ignored its instructions could type it (design spec 7.1; T08 kept "Programme Lead" as the demo placeholder). The instructions forbid it, and T14 tests it.
- Synthetic data, one model version, tested on one date.

## Transfer to Copilot Studio (T29)
Checked against Microsoft Learn on 3 December 2026; recheck at T29. Copilot Studio now has two agent experiences. In the new experience (a production-ready preview), instructions and reasoning drive behaviour instead of explicit topic flows, so routing is chosen by the model ([Classic vs. new agent experience](https://learn.microsoft.com/microsoft-copilot-studio/agents-experience/classic-vs-new)). Topic-based design with trigger phrases is a feature of the classic experience with classic orchestration ([Create and edit topics](https://learn.microsoft.com/microsoft-copilot-studio/authoring-create-edit-topics)). To keep routing deterministic, build the Chief of Staff in the classic experience and set the parent agent to classic orchestration; orchestration is set for the whole agent, not per topic ([Triggers](https://learn.microsoft.com/microsoft-copilot-studio/authoring-triggers)). Learn now describes these features as running on the standard harness.

| Here | In Copilot Studio | What may not transfer exactly | Fallback |
|---|---|---|---|
| `routing.csv` rows R1 to R5 | One topic per route in a parent agent (classic orchestration), each with the row's trigger phrases; a Redirect node ("Go to another topic") or a call to a child or connected agent for each handler, in order ([Manage topics](https://learn.microsoft.com/microsoft-copilot-studio/authoring-topic-management); [Add other agents](https://learn.microsoft.com/microsoft-copilot-studio/authoring-add-other-agents)) | Trigger-phrase matching is Microsoft's, not `router.py`'s, so the same request may match differently | Rerun the 10 routing tests in the test panel and adjust trigger phrases until they pass |
| Row R0 (refuse) | A topic with the refusal phrases that ends with the refusal message | As above | Rerun RT09 and the refusal unit cases |
| Clarify | The fallback topic, plus a "which function?" question node for R4 | - | - |
| Handler order | Sequential Redirect nodes, or one agent flow that calls each step in turn | Connected agents run with their own orchestration, which adds latency | Child agents inside the parent, or a single agent flow |
| `pack.py` checks | An agent flow running the same rules, or `pack.py` hosted as an Azure Function the flow calls | Power Fx is not Python | Keep the Python as a function so the same unit tests apply |
| A5 approval with check question | An agent flow: a "Request for information" action (Human in the loop connector, sent by Outlook) asks the approver to type the named figure; the flow compares it with the pack; only then is the approval raised ([Request information](https://learn.microsoft.com/microsoft-copilot-studio/flows-request-for-information)) | The approver does not fill in fields on a standard approval itself; advanced approvals are in preview ([Advanced approvals](https://learn.microsoft.com/microsoft-copilot-studio/flows-advanced-approvals)) | If Request for information is unavailable on the trial, ask the question in the chat and check it in the flow before raising the approval |
| Decision Log | SharePoint list, append only | No fingerprint chain | The Microsoft 365 audit log |
