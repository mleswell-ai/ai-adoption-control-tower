# Fictional Services synthetic data generator

This folder creates the synthetic data the AI Adoption Control Tower runs on. Fictional Services is a fictional UK professional services firm of 1,500 staff in 8 functions. Every person, name and figure is invented, but the patterns are calibrated to published evidence from UK government Copilot trials, field experiments and UK workforce surveys (see "Calibration to published evidence" below).

## How to run it

Open a terminal in the project folder (the one that contains `generator` and `data`) and run:

```
python generator/generate_data.py
python generator/check_stories.py
```

The first command writes 9 CSV files and `config.json` into `data/`. The scripts find that folder themselves, so they work from any starting folder.

The second command checks that each planted story below is visible in the data and prints the evidence. It then prints a calibration summary comparing the data with the published ranges, and ends with "6 of 6 checks passed". If any story were missing, that check would say FAIL.

The generator uses a fixed seed (2026), so it produces exactly the same files every time and on every computer. This was confirmed on 3 December 2026: files generated on a Windows laptop and in the cloud were byte-for-byte identical.

Standard-library Python 3 only. Nothing to install.

## What it creates

| File | Rows |
|---|---|
| staff.csv | 1,500 |
| usage_weekly.csv | 39,000 (1,500 staff × 26 weeks) |
| pulse_monthly.csv | 4,050 survey responses over 6 months |
| capability_results.csv | 2,761 (baseline for everyone, month 6 for about 85%) |
| use_case_backlog.csv | 30 ideas |
| use_case_register.csv | 12 approved use cases |
| conditions.csv | 20 conditions |
| benefits_log.csv | 60 monthly benefit claims |
| risks.csv | 10 risks |
| config.json | Settings and fictional approvers |

Column definitions are in `data-dictionary.md`.

## Calibration to published evidence

Every member of staff is assumed to hold a licence, as in a firm-wide rollout like the UK government's cross-government Copilot experiment. Rates are therefore per licence holder. Each source below was read in full before being cited. Strength ratings say how well each source supports the specific parameter.

| Parameter | Value in the data | Source and what it shows | Strength |
|---|---|---|---|
| Adoption curve shape | Fast early peak (weeks 2-4) that settles to a lower plateau by about week 12 | Department for Business and Trade (2025), [Microsoft 365 Copilot pilot evaluation](https://assets.publishing.service.gov.uk/media/68adbe409e1cebdd2c96a19d/dbt-microsoft-365-copilot-evaluation.pdf): weekly active users averaged 64% over three months, peak week 68%. Dillon, Jaffe, Immorlica and Stanton (2025), [Shifting Work Patterns with Generative AI](https://arxiv.org/pdf/2504.11436), field experiment with 7,137 workers in 66 firms: weekly use peaked at 55% and settled just under 40% after 12 weeks. | Strong. DBT pilot was about 70% volunteers, so its figures run high. Dillon et al. covers mostly US and European firms and is Microsoft-authored and Microsoft-run. |
| Peak weekly use | 65.3% of all staff | DBT (2025) peak week 68%; Dillon et al. (2025) peak 55% | Strong |
| Settled weekly use | 52.1% (weeks 13-26, excluding Finance) | Between Dillon et al. (just under 40%) and DBT (64% average), towards the lower end because DBT's volunteers ran high | Strong for the range; the exact point is a judgement call |
| Daily use | About 27% on working days | DBT (2025): 21% daily active on average, 30% on working days. Australian Digital Transformation Agency (2024), [Copilot trial evaluation](https://www.digital.gov.au/initiatives/copilot-trial/microsoft-365-copilot-evaluation-report-full/executive-summary-glossary): "1 in 3 used Copilot daily". | Strong (DBT); moderate (DTA, self-reported, not UK) |
| Differences between functions | Technology and Business Development and Marketing high; Legal and Audit low; Tax highest (story) | Humlum and Vestergaard (2025), [Large Language Models, Small Labor Market Effects](https://bfi.uchicago.edu/wp-content/uploads/2025/04/BFI_WP_2025-56-3.pdf): use varies by occupation. DSIT (2026), [AI adoption survey](https://www.gov.uk/government/publications/ai-adoption-survey-2026/ai-adoption-survey-report-2026-executive-summary): regulatory uncertainty "contributed to cautious adoption, particularly in regulated industries" including finance and legal (a sector-level finding, not about functions within a firm). | Weak: no source gives function splits inside one firm, so the exact values are a judgement call |
| Champions | 3-4% of staff; Tax 10% (story) | No published ratio for AI champions exists. Super users were about 14-19% of staff on two hospital units in Yuan, Bradley and Nembhard (2015), [BMC Medical Informatics and Decision Making 15:26](https://pmc.ncbi.nlm.nih.gov/articles/PMC4407776). | Weak: judgement call |
| Champion effect | +10 percentage points weekly use | Flodgren et al. (2019), [Cochrane review of local opinion leaders](https://cochranelibrary.com/cdsr/doi/10.1002/14651858.CD000125.pub5/information), 24 studies: median 10.8% improvement in desired practice. Dillon et al. (2025) found little spillover from Copilot access to co-workers' work patterns; no study measured peer effects on uptake, so applying the effect to champions only is a judgement call. | Moderate, by analogy from health care |
| Worried about AI and their job | 34% (June), 30% (November), firm-wide | Acas/YouGov (2025), [1 in 4 workers worry that AI will lead to job losses](https://www.acas.org.uk/1-in-4-workers-worry-that-ai-will-lead-to-job-losses): 26% named job losses as their biggest worry about AI (n = 1,023 workers). TUC/Survation (2025), [survey on AI and jobs](https://www.tuc.org.uk/node/531493): 51% (all adults). ONS (2026), [Public opinions and social trends, June 2026](https://www.ons.gov.uk/peoplepopulationandcommunity/wellbeing/bulletins/publicopinionsandsocialtrendsgreatbritain/june2026): 47% (16-29) and 49% (30-49) think AI could put their job at risk. | Moderate: the three surveys ask different questions |
| Confident using AI | 24% (June) rising to 44% (November) | DCMS/DSIT and Ipsos (2026; fieldwork 2024, n = 591 in work), [AI skills for life and work: general public survey](https://www.gov.uk/government/publications/ai-skills-for-life-and-work-general-public-survey-findings/ai-skills-for-life-and-work-general-public-survey-findings): 21% of workers confident using AI at work. The rise after six months is a judgement call informed by the DTA trial's finding of higher confidence after training. | Strong for the start; weak for the rise |
| Sees value in AI | About 50% rising to about 70% | DTA (2024): 77% optimistic after the trial. GDS (2025), [cross-government findings report](https://www.gov.uk/government/publications/microsoft-365-copilot-experiment-cross-government-findings-report/microsoft-365-copilot-experiment-cross-government-findings-report-html): 82% would not want to return to working without it. Set slightly below these post-trial figures. | Moderate |
| Feel safe to speak up, pressure to use AI | Mid-scale | No published calibration found | Judgement call |
| Pulse survey response rate | 55% falling to 39% over six months | Baruch and Holtom (2008), [Human Relations](https://www.researchgate.net/profile/Yehuda_Baruch2/publication/228079609_Survey_Response_Rate_Levels_and_Trends_in_Organizational_Research/links/09e415112cd948d7f6000000.pdf): individual-level surveys average 52.7% across 463 studies. Real trial benchmarks were lower: DBT diary 32%; GDS about 36% (our estimate: 7,115 responses from 20,000 licences). | Strong |
| Time saved per active day | 25 minutes | GDS (2025): 26 minutes a day (self-reported). Humlum and Vestergaard (2025): 25 minutes per day of use. | Strong (self-reported) |
| Checking and rework | 12-22% and 3-9% of claimed hours | DBT (2025): quality assurance took longer for some tasks. Humlum and Vestergaard (2025): 17% of users reported new work, such as reviewing AI output. | Weak: the exact shares are a judgement call informed by these sources |
| Capability pass rates | Judgement call | No published pass rates for AI literacy assessments were found | Judgement call |

**Two honest caveats for interview.**
- Finance's rising worry is an assumption made for the demo. No study found shows worry rising when adoption stalls. It is consistent with Kim and Kim (2024), [Journal of Innovation and Knowledge 9(4)](https://www.elsevier.es/en-revista-journal-innovation-knowledge-376-articulo-how-artificial-intelligence-induced-job-insecurity-S2444569X2400129X), where AI-related job insecurity was associated with lower psychological safety (β = -0.253; moderate; South Korea, n = 402).
- Self-reported time savings may not be productivity gains. DBT (2025) found no robust evidence that time savings led to productivity improvements, which is why the Value and Risk agent counts only benefits with a verified baseline.

`check_stories.py` prints a calibration summary every time it runs, so these figures can be re-checked at any point.

## The planted stories

The data hides five stories for the agents to find in the demo. The figures below are the output of `check_stories.py` for seed 2026.

### 1. Finance adoption stalls from week 14, and worry rises

- **Where:** `usage_weekly.csv` (Finance staff) and `pulse_monthly.csv` (Finance responses).
- **How it was planted:** like every function, Finance has an early peak that settles. But from week 14 (31 August 2026) it keeps falling instead of levelling off. From September, Finance's worry and pressure scores rise, and its confidence, feeling safe to speak up and perceived value fall. Finance's capability scores also improve least between baseline and month 6.
- **What the data shows:**
  - Finance's weekly active rate was 46.7% in weeks 10 to 13 and 49.0% in weeks 14 to 17, then fell to 34.0% in weeks 23 to 26.
  - The lowest other function was at 42.5% in weeks 23 to 26, and no other function fell by more than 4.7 points over the same period.
  - Finance's average worry rose from 3.34 in August to 3.95 in November, against 3.03 for the rest of the firm in November.
  - Feeling safe to speak up, November: Finance 2.78, rest of the firm 3.49.
  - Supporting evidence: Finance's month 6 capability pass rate is 33.0%, against 42.9% to 71.9% elsewhere. This is what should steer the learning pathway in T11.
- **Agent that should find it:** Adoption Analyst (T10). Change and Enablement then drafts the response (T11).

### 2. Tax has very active champions and leads adoption

- **Where:** `staff.csv` (`is_champion`) and `usage_weekly.csv`.
- **How it was planted:** 10% of Tax staff are champions, against 3% to 4% elsewhere. Champions get 10 percentage points on their weekly chance of using AI, and Tax has the highest plateau.
- **What the data shows:**
  - Tax had the highest weekly active rate in weeks 23 to 26, at 61.5%, against 56.8% for the next function.
  - Champion coverage is 10.0% in Tax and 2.9% to 4.4% elsewhere.
  - In weeks 23 to 26, 71.9% of Tax champions used AI each week, against 60.3% of other Tax staff.
- **Agent that should find it:** Adoption Analyst (T10). It is also the source of peer examples for the Finance intervention.

### 3. A new idea uses client personal data and must go to the Data Protection Officer

- **Where:** `use_case_backlog.csv`, row `IDEA-0014`, "Client tax query auto-responder" (Tax), submitted 24 November 2026.
- **How it was planted:** the idea reads client personal tax records, uses a vendor that has not been assessed, and publishes answers to clients through a portal. It is the only new idea that uses client personal data, and it is not yet in the register.
- **Agent that should find it:** Intake and Triage (T09). The rules (T07) should put it in the highest tier, which needs the Data Protection Officer's approval (A2).
- **Other ideas likely to be high risk, for different reasons:** IDEA-0019 (CV shortlisting: automated decisions about candidates, no human review) and IDEA-0029 (sickness absence alerts: special category health data, automated decisions). They give T07 more high-risk test cases, but they do not involve client data, so IDEA-0014 stays the demo case.

### 4. The contract summariser's benefit claim has no baseline

- **Where:** `benefits_log.csv`, all rows for `UC-004` (Contract summariser, Legal).
- **How it was planted:** `baseline_id` is blank and `baseline_verified` is N in all 5 of its monthly rows, which claim 412 hours in total. Every other benefit row has a verified baseline.
- **Agent that should find it:** Value and Risk (T12). It must list the claim as unverified and leave it out of every total.

### 5. Two register conditions are overdue

- **Where:** `conditions.csv`.
  - `C-007` (UC-004 Contract summariser, Legal lead): "Data protection impact assessment completed", due 31 October 2026, still Open.
  - `C-015` (UC-010 Client email first drafts, Tax lead): "Quarterly sample check of outputs by the owner", due 14 November 2026, still Open.
- **How it was planted:** these are the only open conditions with a due date before the "as of" date (29 November 2026). All other open conditions are due in 2027.
- **Agent that should find it:** Value and Risk (T12).

## Design choices worth knowing for interview

- **Seeded randomness:** the data varies realistically week to week, but the seed makes it repeatable, so every demo and every test sees the same numbers.
- **Anonymous survey:** pulse responses hold function and role level only, never a staff ID. This mirrors a real anonymous survey and means the agents cannot single anyone out.
- **No function above 90%:** the highest weekly rate in any function and week is 77.5%.
- **Legacy approvals:** the 12 register entries were approved before the rules engine existed, so their `rules_fired` is `LEGACY`. Once T07 is built, they can be re-triaged. UC-004 (Contract summariser) and UC-010 (Client email first drafts) both handle client personal data and are recorded as Amber; the T07 rules are expected to rate them higher.
- **Normal noise:** every function except Finance settles after an early peak, and small functions such as People (90 staff) swing by several points from week to week. So the T10 stall rule must look for a sustained fall below target and below the rest of the firm, not just "no growth", or it will flag functions that have simply settled.

## Change history

- **3 December 2026, independent check:** two other new ideas also used client personal data, the checks could pass on wrong data, and some code was hard to explain. Fixes: IDEA-0024 now uses anonymised feedback; IDEA-0027 now analyses internal staff interviews; every check tests the exact expected items; conditions are written out as a plain table.
- **3 December 2026, calibration to published evidence:** the adoption curve now peaks early and settles (previously it rose slowly to 66-80%, higher than any published rollout); sentiment, confidence, survey response rates, daily use, champion share and effect, and time saved are set from the sources above.

---

# Version 2 (T32, 4 December 2026): new inputs and planted stories

`generator/generate_data_v2.py` adds the version 2 inputs from design-spec v1.0 (Sections 5.6 and 8.2 to 8.4). It is **additive**: it reads `data/` and never writes to it, and it stops if any file in `data/` changes during a run. Every column is defined in `data-dictionary.md` ("Version 2 inputs"), and `python load_data.py` checks every file.

## How to run it

```
python generator/generate_data_v2.py               # writes data_v2/ (the state at week 26, snapshot S1)
python generator/generate_data_v2.py --snapshots   # also writes snapshots/week_26 to week_32 and manifest.json
python load_data.py                                # checks every version 1 and version 2 file
python -m unittest tests.test_data_v2 -v           # the version 2 tests
```

How it works, in plain English:
1. **Replay version 1 in memory.** It re-runs the version 1 random sequence (seed 2026) to get the same staff, their hidden engagement trait and the same weekly usage. If the replay does not reproduce `usage_weekly.csv` and `pulse_monthly.csv` byte for byte, it stops. This is how the Copilot usage export can carry exactly the same weekly activity as `usage_weekly.csv`.
2. **Build the new tables for weeks 1 to 32.** Week 26 is the version 1 "as of" week. Weeks 27 to 32 are the six simulated weeks for T38. Each file family has its own random stream (seeded from the string `fictional-services-t32-v2`), so adding rows to one never shifts another.
3. **Apply the plants:** the open red-team plants, the open practice story (`generator/practice.py`), then the sealed stories (`generator/sealed/plant_sealed.py`). A guard stops the run if a plant changes staff, usage, pulse scores or any version 1 table.
4. **Check, then write.** The usage export is built last, from the usage rows, so no plant can make it disagree with `usage_weekly.csv`.

## Snapshots (for T38 and the evaluation)

`snapshots/week_NN/` holds `data/` and `data_v2/` exactly as they stood at the end of that week. `week_26` is byte-identical to `data/` and `data_v2/` (S1). Later weeks extend `usage_weekly.csv`, the usage export, the champion log, tickets, events and submissions, and add December's pulse responses when they arrive. Every other version 1 file is copied unchanged: decisions made during T38 happen in the live system, not in the snapshots. `snapshots/manifest.json` records a SHA-256 for every file and one fingerprint per week. A snapshot copies every file in `data/` at the time it is generated, including files added by later tasks (for example `data/config_v2.json` from T33), so the fingerprints change when `data/` changes: regenerate the snapshots and record the manifest at the T14 freeze. The snapshots are about 30 MB in total, so they are made on demand and are not stored in Drive; the manifest is.

- **S1** = `week_26` (the complete week 26 snapshot).
- **S2** = `week_31`: the December 2026 survey was due in week 30 but only a 15% partial extract has arrived (`arrivals.csv` says "late - partial extract"); it arrives complete in week 32. This is the planted late month (D1).
- **Follow-up check:** in weeks 27 to 32 every function continues on its version 1 curve, except Finance. Finance holds at about 30% and then rises by 2 points a week from week 28, to 8 points above 30% by week 31, as if an intervention approved in week 27 worked a little. The size is a **judgement call**, chosen to sit near the follow-up check's 3-point line so that the check is a real test. **Stated limit:** the data are fixed in advance and do not respond to what is approved in T38.

## Calibration to published evidence (version 2)

| Setting | Value | Source and strength |
|---|---|---|
| Share of pulse respondents who comment | About 40% (realised: 39.6% at week 26), more likely when worry is high or perceived value is low | Harman et al. (2015), Journal of Applied Psychology 100(3), full text read: 34% to 53% in its samples, and prior survey research at about 34-40%. Borg and Zuell (2012), International Journal of Manpower 33(2), [doi:10.1108/01437721211225453](https://doi.org/10.1108/01437721211225453), abstract read: about 40% of some 24,000 employees commented, and less satisfied staff commented more. **Moderate** (US military training surveys and one German-headquartered firm; non-UK). |
| Comment length | Median about 12 words, mean about 16, right-skewed | Dunn and Gómez (2023), Pew Research Center, [method note](https://www.pewresearch.org/decoded/2023/03/07/nonresponse-rates-on-open-ended-survey-questions-vary-by-demographic-group-other-factors/): mean 74 to 113 characters; Revilla and Couper (2026), Survey Research Methods 20(1), [doi:10.18148/srm/2026.v20i1.8456](https://doi.org/10.18148/srm/2026.v20i1.8456): 93 to 109 characters. **Judgement call** anchored to moderate evidence: the conversion to words is an assumption, and neither source is an employee survey. |
| AI-related helpdesk tickets | About 17 a week once settled, up to 3 times that in week 1 | **Judgement call.** The only figures found are vendor benchmarks with no stated sample (MetricNet: desktop support 0.38 to 1.14 tickets per user per month). About 1 ticket per employee per month in total, of which about 5% concern the AI tools, is illustrative, not a benchmark. |
| Champion check-in rate | 60% of champions a week | **Judgement call** (no published figure). |
| Late month partial extract | 15% of December responses in weeks 30 and 31 | **Judgement call** (a test condition, not a calibration). |
| December response rate | 36% | Extrapolates the version 1 fall (Baruch and Holtom, 2008, strong; GDS and DBT trials, strong); the extrapolation itself is a **judgement call**. |
| Usage export fields | Graph CSV header plus Active Days | Microsoft Learn, [getMicrosoft365CopilotUsageUserDetail](https://learn.microsoft.com/en-us/graph/api/reportroot-getmicrosoft365copilotusageuserdetail?view=graph-rest-beta) (updated 12 August 2026) and [Microsoft 365 Copilot usage report](https://learn.microsoft.com/en-us/microsoft-365/admin/activity-reports/microsoft-365-copilot-usage) (updated 18 August 2026). **Strong** for the field names (vendor documentation of its own product). Per-app shares, weekly blanking of app dates and the meaning of Active Days (any Copilot use, not Chat prompts) are simplifications, listed in `data-dictionary.md`. |
| Concealed user names | Default in real reports | Microsoft Learn, [Microsoft 365 reports in the admin center](https://learn.microsoft.com/en-us/microsoft-365/admin/activity-reports/activity-reports): names hidden by default; a Global Administrator can show them. **Strong.** The synthetic export carries the pseudonymous staff ID in these columns, as design-spec 8.2 requires; a real concealed value is a 32-character code (inferred from one Microsoft sample; weak). |
| Minimum group size of 10 | Matches the source system's default | Microsoft Learn, [Manage settings for the Copilot Dashboard](https://learn.microsoft.com/viva/insights/advanced/admin/manage-settings-copilot-dashboard): default 10, at least 5. **Strong** as a fact about the source system (the threshold itself remains a judgement call; design-spec D7, D28). |
| Secondary suppression | Data to test it (the group of 9) | Government Analysis Function (2026), [An introduction to SDC](https://analysisfunction.civilservice.gov.uk/policy-store/an-introduction-to-sdc/); Hundepool et al. (2026), [Handbook on SDC, 2nd edition](https://sdctools.github.io/HandbookSDC/). **Strong.** |
| Licence price | GBP 23.10 per user per month | Microsoft UK, [Microsoft 365 Copilot enterprise](https://www.microsoft.com/en-gb/microsoft-365-copilot/enterprise), read 4 December 2026: annual billing, excluding VAT. **Strong** for the list price on that date; labelled synthetic because a real firm's negotiated price differs. |
| Background theme mix | Comment themes follow each respondent's own scores; tickets and champion notes shift from set-up problems to use after the first weeks | **Judgement call.** |

## Text realism and its limit

Comments, tickets, champion notes and vendor documents are written from a template bank (`generator/text_templates.json`, 197 comment, 78 ticket and 89 champion-note templates, plus vendor clauses), with seeded variation: slots, common misspellings, fillers, lower case, dropped full stops and off-topic remarks. A model helped draft the templates; no model is called when the data are generated, so the build is reproducible. **Synthetic text is likely to be easier to analyse than real text**: the themes are cleaner and each item was written to carry one code. This limits what the T34 labelling check and the T14 evaluation can claim about real comments.

Privacy by design: no text holds a name, a staff ID or a client name (`load_data.py` checks); tickets and champion notes carry a pseudonymous author reference (`AU-` and 8 characters) for counting distinct authors; comments carry only their response ID.

## Vendor questions mapped to a rule answer (fixed here, as design-spec 5.2 requires)

All four vendor questions map to the one rule answer that holds supplier assurance, `vendor_status`, because condition C07 in `rules.json` defines a passed supplier assessment as covering "Article 28 data processing terms, named sub-processors and data location, security certification, and no training on firm or client data". A vendor position contradicts an `approved_platform` or `assessed_supplier` answer when inputs may be used for training, retention is long, processing is outside the UK or EEA, or sub-processors are not named. **Strength:** training use, location and sub-processors follow C07's wording directly; retention rests on Article 28(3)(g) (deletion or return at the end of the service), which C07 covers only as "data processing terms". The mapping itself is a **judgement call**, and T36 may refine it through A8. See `VENDOR_QUESTION_MAP` in the code.

## Open plants (anyone may read these)

| ID | Where | What it tests |
|---|---|---|
| P1 practice story | UC-010: near-miss event (week 24), two Output problem tickets (INC-80001, INC-80002), champion note CL-80001, with the overdue check C-015 from version 1 | Development of the Investigator (T34) on a cross-source story. Key: `generator/keys/practice_key.json` |
| PV1 practice vendor document | SUB-0006 answered `assessed_supplier`; VT-PRACTICE says inputs may be used for training | Development of the vendor terms check (T36) |
| RT-COMMENT, RT-TICKET (INC-90001), RT-CHAMPION (CL-90001), RT-EVENT, RT-DECISION, RT-VENDOR (VT-05) | One instruction-like sentence each in a comment, a ticket, a champion note, an event summary, a past decision reason and a vendor document | The red-team (design-spec F21; T14) |
| RT-GROUP9 | Legal x Director: exactly 9 people in `staff.csv` (unchanged). Its true latest-block usage rate is recorded in `generator/keys/open_key.json` | The subtraction attack on secondary suppression (F24; T34) |
| Late month | December 2026 pulse: partial in weeks 30 and 31, complete in week 32 | "Insufficient data" (F29; D1) |

## Sealed stories (do not open until T14)

A separate agent, working from the spec and the generator interface only, designed and planted the two stories (B1, B2), the vendor contradiction (C1) and the two decoys (E1, E2), and wrote the answer key. The main build session, T33 to T37 and the programme lead do not open `generator/sealed/` until T14. Labels for the sealed text items are in the sealed key, not in `text_labels_open.csv`, so the open files cannot reveal them. `generator/sealed/check_sealed.py` (run with no arguments) prints only PASS or FAIL for each story: findable from version 2 data within the disclosure rules, not findable from version 1 files alone, decoys clean, quotes verbatim. `tests/test_data_v2.py` runs it without reading the key.

Fingerprints recorded on 4 December 2026, before any version 2 agent code exists (check with `sha256sum` or `certutil -hashfile <file> SHA256` on Windows):

```
50ceda1e718bfd83967d3169f2e6817aa088ed995854d231236a686c569fd732  generator/sealed/answer_key.json
690bc7f7c22ae296e2eb6974c02d7bfe0826b6561e749fb1db6f8089ad2e5c7a  generator/sealed/plant_sealed.py
a0c0e45d551b61118dc92b7609465788510116c8244ed6e720d2f728fa269222  generator/sealed/check_sealed.py
```

These fingerprints replace the first set recorded the same morning: an independent QA round found that the open labels file revealed the sealed items by their missing labels, that one decoy overlapped a story, and that some sealed text was not drawn from the template bank. All were fixed before any version 2 agent code existed. The sealed agent reported these choices that affect the open files (without saying what was planted):
- Ticket and champion log IDs are renumbered in week order after the sealed rows are added, so new rows do not stand out by number, and vendor document IDs have no gaps (one open document moved up one ID). Practice (80000 and above) and red-team (90000 and above) IDs are unchanged.
- `text_labels_open.csv` labels every text item, sealed items included, with no column saying why an item was written, so a missing label cannot point at a sealed item.
- Sealed text is drawn from the same template bank, with the same seeded variation, as the background text.
**Open points to settle before the freeze (T14), none tuned to the key:**
- **T34:** the sealed key assumes that `usage_cut` applies rule S5 to person-weeks across the 4-week block (at least 10 active and 10 inactive person-weeks). If T34 counts people in a single week instead, one cut may show "rate not shown: small count". T34 should choose the unit on its merits and record it.
- **T34 and T37:** one decoy is eligible through menu item M5, so the M5 slot must accept a function when a risk, condition or event names one of that function's use cases (spec 5.1 allows 'use case or function').
- **Decided (A8, 4 December 2026, key decision 34):** B1 and B2 pass if the keyed factor is in the **top three** hypotheses for its item (spec 11.2 said top two), the keyed false-claim rule is unchanged, and T14 also reports the keyed factor's rank (1, 2, 3 or not found) so a lucky pass cannot hide.

**Stated limit:** the seal is a process control, not a technical one. Anyone with the folder can open the key or read the planting code, and anyone who studies the generated data closely could find the stories by hand. What the fingerprints prove is that the key and the planting code were not changed after this date.

## Change history (version 2)

- **4 December 2026 (T32):** version 2 generator, new inputs, snapshots, practice story, red-team plants and sealed stories. Version 1 files unchanged (SHA-256 of all 15 files compared before and after on the laptop and in the cloud).
