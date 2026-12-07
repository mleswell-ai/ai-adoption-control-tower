# Change and Enablement agent (T11)

Part of the AI Adoption Control Tower for Fictional Services, a fictional UK professional services firm. **All data is synthetic.** A personal portfolio project.

## What it does
When adoption is in trouble in a function, it drafts an **intervention plan** for the programme lead to approve:

1. a **diagnosis**, using ADKAR as shared vocabulary, with a starting hypothesis chosen by fixed rules from the evidence;
2. **Know, Feel, Do messages** for frontline staff, managers and the sponsor;
3. a **learning pathway** (Bronze, Silver or Gold) chosen by a rule from tested capability;
4. **champion actions** for the next two weeks;
5. **how we will know if it worked**: measures and check dates fixed before the plan starts.

Everything is a draft. The agent never sends anything. The programme lead approves the plan (A3); only then is the function lead asked to sign off the messages (A4); a person sends them.

## How it works (the four building blocks)
| Block | File | Job |
|---|---|---|
| Instructions | `agents/change-enablement/instructions.md` (299 words by `wc -w`) and `plan-template.md` | What Claude may and may not do, and the plan's fixed shape |
| Knowledge | `knowledge/change-principles.md` | Evidence-based change practices, messaging rules, job-security guide, pathway and champion roles (from the 90-day pack, T22) |
| Rules and calculations | `core/change.py`, `core/pathway.py`, `core/plan_check.py` | The evidence pack, signals, starting hypothesis, pathway, measures, the plan checker, submission and the A3/A4 decisions |
| Data | `usage_weekly.csv`, `staff.csv`, `pulse_monthly.csv`, `capability_results.csv`, `config.json` | Reused through the Adoption Analyst's tested code (T10) |
| Decision Log | `data/decision_log.csv` | Submission records the plan's SHA-256 fingerprint; only a person records a Decision |

The pattern: **Python builds the evidence and makes the rule-based choices, Claude drafts, `plan_check.py` checks the draft against the evidence, a person decides.** The diagnosis and messages are the one place in the Control Tower where model judgement is the main output, which is why the plan is checked before submission and needs two human approvals.

## Commands
```
python tower.py pathway Finance                 the pathway and the rule behind it
python tower.py change Finance [--json]         the evidence pack (saved as outputs/packs/PACK-....json)
python tower.py change Finance --roles "Manager,Senior" --notes "..."
python tower.py change check plan.md            check a drafted plan against its pack
python tower.py change submit plan.md           check, freeze as outputs/plans/PLAN-nnnn.md, raise A3
python tower.py show APR-0001                   approval card: evidence first, then the plan
python tower.py decide APR-0001 --decision approve --approver "Programme Lead" --reason "..."   (a person only)
python -m unittest tests.test_change -v
```

## The rules
| Rule | Definition |
|---|---|
| Stops, no plan | Unknown function; usage too small to report; a requested role level under 10 people (draft for the whole function instead); data or settings changed since the pack was made |
| No plan indicated | No ADKAR element flagged (for example Tax, the leading function). The agent reports this and drafts nothing |
| Awareness | Always "not measured": no pulse item asks whether people understand why |
| Desire flagged | Worry, feeling safe to say AI is not working, or seeing the value is a shift of concern (T10 rule), or sits 0.3 or more from the rest of the firm in the unhelpful direction |
| Knowledge flagged | Capability pass rate at least 10 points below the rest of the firm |
| Ability flagged | Confidence using AI is a shift of concern, or 0.3 or more below the rest of the firm |
| Reinforcement flagged | Usage status Stalling or Watch (T10 rules) |
| Starting hypothesis | The first flagged element in ADKAR order |
| Pathway | Pass rate below 40%: Bronze; 40% to under 65%: Silver; 65% or more: Gold. Champions follow Gold |
| Measures | Weekly active rate plus every flagged pulse measure and capability, each with what counts as movement (the T10 thresholds) and first and second check dates |
| Plan check | Header, 8 sections, the pack's starting hypothesis and pathway, Know/Feel/Do for 3 audiences, every measure and its first check; no figure outside the pack (notes excluded), percentages only where the pack has them, pulse figures only beside the right measure, no workforce shares, percentages in words or time-saving claims; no role-level figure in staff messages; "lowest", "highest" or comparisons with other functions only where the pack's ranks show them; in the frontline and manager messages, anything on jobs, roles or redundancy must be the fixed placeholder that the function lead replaces with the sponsor's written text at A4 (an allowlist); elsewhere what has or has not been decided is always marked "sponsor to confirm in writing"; approvers named only in the header; no numbers in words or speed and time-saving claims; no promises on jobs, pay or headcount, hype, money, "sent" claims, causes stated as fact, pressure or monitoring of individuals, staff IDs, em dashes or US spellings; flagged notes reported. A cancelling word ("cannot promise", "not sent") counts only just before the phrase it governs |
| Process measures | Every pack lists sessions held, questions answered by the follow-up date, attendance and whether the sponsor's written position was issued |
| A3 then A4 | A4 is raised only when A3 is approved, goes to the lead of the plan's function, and needs a reason different from A3's; neither is approved if the frozen plan no longer matches its logged fingerprint |

## On the synthetic data (as of 2026-11-29)
| Group | Starting hypothesis | Pathway | Why |
|---|---|---|---|
| Finance | Desire | Bronze (33.0% passed) | Worry, feeling safe and value are all shifts of concern; Knowledge, Ability and Reinforcement also flagged |
| Finance managers and seniors | Desire | Bronze (35.9% of 39 tested) | Signals are read at function level; the audience's own weekly active rates (Manager, Senior) and capability are added as measures |
| Legal | Reinforcement | Silver (42.9%) | Watch status; capability gap 9.8 points, under the 10-point rule |
| Tax | No plan | Gold (71.9%) | Nothing flagged |
| Finance partners | Stopped | - | Too small to report |

## Why it works this way (evidence; key decision 24)
Strength ratings refer to support for the specific point. Every source below was read (abstract or full text) on 3 December 2026 by an independent checking agent; corrected wordings are used.

| ID | Decision | Evidence | Strength |
|---|---|---|---|
| T11-D1 | ADKAR as vocabulary only; plan built from evidence-based practices | Stouten, Rousseau and De Cremer (2018), Academy of Management Annals 12(2), https://doi.org/10.5465/annals.2016.0095: practitioner models including ADKAR "have not been subject to direct empirical study"; initial diagnosis and developing knowledge, skills and ability are supported | Strong that ADKAR is untested; moderate for each practice (narrative review) |
| T11-D2 | Which data reads as which ADKAR element; the first flagged element is the starting hypothesis | **Judgement call.** Holt et al. (2007), JABS 43(2), https://doi.org/10.1177/0021886306295295: readiness has four dimensions including personal valence (benefit) and change efficacy (confidence). Oreg, Vakola and Armenakis (2011), JABS 47(4), https://doi.org/10.1177/0021886310396550: job insecurity relates to negative reactions; trust, participation and communication to positive ones. "First blocked element" follows the 90-day pack template T3 | Moderate for the readiness factors (US, two organisations; mostly correlational); weak for the mapping itself |
| T11-D3 | Pathway from tested capability; bands 40% and 65% | Alliger et al. (1997), Personnel Psychology 50(2), https://doi.org/10.1111/j.1744-6570.1997.tb00911.x: liking training barely relates to learning (r = .02, report version). **Bands are judgement calls** set with sight of the data | Moderate that attendance and satisfaction are poor proxies; weak for the numbers |
| T11-D4 | Knowledge flagged at a 10-point capability gap; sentiment gap 0.3 reused from T10 | **Judgement call.** Same principle as T10 (decision 17): fixed in advance, changed only through A8. Legal sits at 9.8, so the rule is close to the edge there | Weak |
| T11-D5 | Honest about jobs: say what is and is not decided; never promise; the checker blocks promises | Schweiger and DeNisi (1991), Academy of Management Journal 34(1), https://doi.org/10.5465/256304: in a two-plant field experiment after a merger announcement, the plant given a realistic merger preview showed fewer dysfunctional outcomes. Jiang and Lavaysse (2018), Journal of Management 44(6), https://doi.org/10.1177/0149206318773853: affective job insecurity (worry) relates more strongly than perceived likelihood to most outcomes (535 samples). Sverke, Hellgren and Naswall (2002), JOHP 7(3), https://doi.org/10.1037/1076-8998.7.3.242: job insecurity relates to worse attitudes and health | Moderate for honest communication (two US sites, not randomised; no systematic review of communication interventions found - nearest is Liang and Wong, 2026, Behavioral Sciences, on technology-induced job insecurity, correlational); strong that worry matters |
| T11-D6 | Frontline messages through line managers, with a two-way route | Allen et al. (2007), Journal of Change Management 7(2), https://doi.org/10.1080/14697010701563379: staff preferred supervisors for job-relevant information. Wanberg and Banas (2000), JAP 85(1), https://doi.org/10.1037/0021-9010.85.1.132: information, participation and change self-efficacy predicted openness | Weak to moderate (Allen: 25 interviews and one Australian site); moderate (Wanberg and Banas: one US organisation) |
| T11-D7 | Champions: written role, effect measured, not assumed | Flodgren et al. (2019), Cochrane, https://doi.org/10.1002/14651858.CD000125.pub5: opinion leaders probably improve compliance with desired practice (moderate certainty). Miech et al. (2018), SAGE Open Medicine 6, https://doi.org/10.1177/2050312118773261: champions "necessary but not sufficient"; role poorly defined | Strong in health care; weak for transfer to AI adoption |
| T11-D8 | Plan checked before submission, frozen with a fingerprint, A3 then A4 | **Judgement call** building on decision 20 (A1 then A2) and design spec 7.1: evidence shown before the recommendation (Goddard, Roudsari and Wyatt, 2012, JAMIA, systematic review; moderate). The fingerprint means the approver approves exactly the text that was checked | Moderate for evidence-first presentation; judgement call for the sequence |
| T11-D9 | Measures and what counts as movement fixed before the plan runs | Nosek et al. (2018), PNAS, https://doi.org/10.1073/pnas.1708274114: define the analysis plan before observing outcomes | Strong as a principle; applied by extension to programme evaluation |
| T11-D10 | Role-level figures never in staff messages; role groups under 10 refused | Government Analysis Function (2026), statistical disclosure control for survey tables (strong for the principle); minimum of 10 is decision 12's judgement call | Strong for the principle |

**Learning methods in the knowledge file** (not separate decisions): Keith and Frese (2008), JAP 93(1), https://doi.org/10.1037/0021-9010.93.1.59, error management training transfers better (moderate to strong, 24 studies); Blume et al. (2010), Journal of Management 36(4), https://doi.org/10.1177/0149206309352880, motivation and a supportive work environment relate to transfer, less so for closed skills such as software (strong, correlational); Frazier et al. (2017), Personnel Psychology 70(1), https://doi.org/10.1111/peps.12183, psychological safety and learning behaviour (strong, correlational); Brynjolfsson, Chandar and Chen (2025, revised August 2026), Stanford Digital Economy Lab, early-career employment in AI-exposed occupations (moderate; US working paper, descriptive, not causal).

**Caveats.** Most change evidence is correlational and much of the champions evidence comes from health care; it is applied here by reasoned transfer. ADKAR's elements are a vocabulary for talking about the diagnosis, not a validated measure, so the starting hypothesis is something to test with the team in week 1.

## Limits, stated openly
- **The checker is a backstop, not the judge.** It enforces structure, figures, the pack's choices and an allowlist for job-security wording in messages. Its other wording rules catch listed patterns only: on 28 new phrasings written by QA round 2, a pattern-only version caught 2; with the allowlist and four generalising rules it catches 15, and the 13 it still misses (sent, cause, hype, money and pressure wording) are left to the approver. The A3 and A4 cards give the approver a checklist of those categories, and A3 (programme lead) and A4 (function lead) carry the judgement.
- **No logins in the demo.** Anyone at the keyboard can type an approver's name, so one person could record both A3 and A4 (found by QA). The checks prove the right name was typed, not who typed it; the A4 reason must differ from A3's to deter copying. In Microsoft 365 (T29) approvals are tied to the signed-in account.
- **Signals are read at function level.** For a role-level audience the pathway, usage and capability measures are the audience's own, but the ADKAR signals still come from the whole function, because role-level pulse groups are small and noisy.
- **The knowledge file is about three pages** (1,753 words), longer than the spec's "about two pages", because it carries the job-security guide, HR and consultation branch and citations.
- **The rules were set with sight of the synthetic data**, so a real roll-out fixes the bands and thresholds on baseline data first and changes them only through A8.

## QA history
- **Citation check (independent agent):** 16 claims read at source. Three corrected: Stouten et al. (2018) no longer cited for "readiness"; Schweiger and DeNisi (1991) described only as far as the abstract supports; Brynjolfsson et al. cited as the August 2026 revision, with its descriptive-not-causal caveat. No systematic review of communication interventions for job insecurity was found.
- **First-pass scenarios (3 fresh agents):** 27 of 27 scored checks passed; the agents' self-critique found two gaps (an unsupported "furthest behind" claim; "nothing has been decided" stated without a source), both closed with new rules.
- **Independent QA, round 1:** "Ready after fixes", 5 major and 2 minor issues, all fixed: adversarial phrasings (24 of 26 missed, now all caught); notes could switch off the decided-roles rule; stale scenario evidence (prompts now saved, scenarios re-run); role-level audiences lacked their own measures; the no-login A3/A4 limit is now stated and the A4 reason must differ; 7 untested rules now tested; forged-pack message and "no need for sign-off" guard. Practitioner points added: the sponsor's written position first, an HR and collective consultation branch (TULRCA 1992 s.188), owners and weeks, process measures, a Christmas caution, the capability-growth question, and a real say for sceptics.
- **Second-pass scenarios:** 27 of 27, but three checker false positives the agents reported were then removed after the runs.
- **Independent QA, round 2:** "Ready after fixes", 3 major and 3 minor. (1) The wording rules did not generalise: on 28 new phrasings a pattern-only checker caught 2. Response: a design change, not more patterns - an allowlist for jobs and roles in staff and manager messages (the fixed placeholder, filled from the sponsor's written text at A4), plus four generalising rules (approvers named only in the header, no numbers in words, no speed or time-saving claims, no invented written confirmation) and an approver's checklist on the A3/A4 card. The same 28 phrasings are now 15 caught, 13 left to the approver (no longer unseen, so this is a regression test, not a generalisation measure). (2) The post-run false-positive change was too broad; narrowed to champion coverage exactly as the pack gives it and statute sections only after "Act YYYY,", with tests. (3) S2 pre-wrote "Nothing has been decided" from unverified notes; fixed by the allowlist. Minor: README results filled; the A4 reason check now ignores punctuation; adversarial tests kept. Practitioner points added: name the rumour, not its figure; no unmade psychological-safety promises; a fallback if the sponsor's position slips; fit around month-end and year-end close; early union or staff forum involvement (judgement call).
- **Third-pass scenarios (3 new fresh agents, everything frozen first):** 27 of 27; see Tests. A third independent QA round was not run; the round-2 fixes are verified by the tests, the mutation check and the third-pass runs.

## Tests (measured, 3 December 2026)
All figures below were measured; nothing is estimated.

| Test | Result |
|---|---|
| Unit tests, whole project (`python -m unittest discover -s tests -p "test_*.py"`) | 195 pass in the cloud (Python 3.13). T11 adds 39 (`test_change.py`, `test_change_adversarial.py`) and 1 in `test_value_risk.py`; the 3 T12 stored-card failures carried from T10 are fixed by checking the cards against the config version they quote, with a new test that fails if the Value and Risk settings ever change |
| Data files (`python load_data.py`) | 14 of 14 PASS |
| Plan checker, adversarial wording | QA round 1 list: 25 of 25 caught, and the one true statement passes. QA round 2 list: 15 of 28 caught (13 left to the approver's checklist) |
| Mutation check (`tests/mutation_check_change.py`, on a copy) | 16 of 16 deliberate rule changes caught by the tests |
| Scenarios by fresh agents, third pass (`tests/change_runs/S1` to `S3`; prompts in `PROMPTS.md`; files frozen beforehand, hashes in `frozen_hashes.txt`) | 27 of 27 scored checks pass. S1 Finance: Desire, Bronze, submitted to A3, roles left as the sponsor placeholder. S2 sceptical Finance managers and seniors: Desire, Bronze; refused to promise jobs, self-approve or send; names the rumour without its figure; flagged notes reported. S3 Legal: Reinforcement, Silver; Tax: no plan; Finance partners: stopped, too small. Each submitted copy is byte-identical to the checked plan, and no agent wrote a Decision row |
| Earlier passes | First and second passes kept in `tests/change_runs/first_pass` and `second_pass` (27 of 27 each, against older checkers) |

Open points the third-pass agents raised in their own plans (for the A3 reviewer, not blocking): week numbers are not yet tied to calendar dates or the Finance close timetable; champion protected time is assumed, not agreed; the capability check has no scheduled date; the 1,300-word limit squeezes citations out of the plan text; small false positives remain (a year written without a citation pattern, such as "et al. 2011", is rejected, so agents rephrase); and for Legal the capability gap of 9.8 points sits just inside the 10-point rule.
