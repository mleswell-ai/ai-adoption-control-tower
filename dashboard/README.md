# Adoption dashboard (T15, updated for Control Tower version 2 in T39)

One page with two views, for Fictional Services, a fictional UK professional services firm of 1,500 staff. **All data is synthetic, and the system run it shows is a simulation: an agent-session check, not a live model run.**

Live page: not published (the design canvas is private)

## View 1: For the steering group

Reader: the AI steering group. It is steering pack SP-0001 as a page, and it leads with one decision.

1. **The decision first.** Approve or reject the Finance intervention plan, with the finding behind it (Finance at 34.0%, 17.3 points below the rest of the firm) and the Chief of Staff's one-line steer.
2. **Decisions needed this week.** Three at most, each with who decides, the options, what happens if nobody decides, and its tier.
3. **Top finding.** The Investigator's best-supported possible explanation, with the strongest evidence for and against and what would settle it. Anything the report checker held back is listed as Not available this week.
4. **The T15 measures, unchanged:** headline measures, weekly use by function against the 50% target, confidence against worry, capability, verified against unverified hours, pipeline and risks.
5. **New in version 2:** licence cost beside verified hours with where released time goes (synthetic), and the four-week follow-up check, shown as a comparison and not proof of cause.

## View 2: How the system worked

Reader: the system owner, and an interviewer. It is built only from one saved run of the whole system (`dashboard/run_capture`), the T14 evaluation summary and the system's own follow-up check. It shows:

- the run in six numbers (system check 12 of 12, 10 model runs, 3 Investigators at once, estimated tokens against the limit, 68 figures checked, run checker 14 of 14);
- ten stages, each marked Rules, Model or Person;
- the fixed menu of six question types, the 26 that were eligible, the four chosen and the logged reason for each;
- the four Investigators: steps, estimated tokens, the tools each called in order, ranked possible explanations with evidence for and against, and the one report the checker blocked;
- the Change and Enablement plan (starting hypothesis, pathway, drafts, code check, Reviewer verdict, the planted instruction it reported and ignored);
- the five approvals by tier, the refused wrong approver, the Red triage of a new idea and the Decision Log chain;
- the T14 three-way evaluation after its fix round, with intervals, reported as measured: no gain from several agents is shown, and the open weaknesses are listed on the page;
- every model run in the pack, by role and kind.

## Which version 2 items are on the page, and why

| Item in the T39 brief | Decision | Reader and the decision it feeds |
|---|---|---|
| Lead decision and top finding | In, View 1 | Steering group: approve or reject the plan |
| Weekly use across six weekly snapshots | Out | No six-week run exists (T38 was rescoped on 6 December 2026). One week is shown. |
| Comment themes, helpdesk categories, champion activity by function | Part in | Only the Finance theme ranks that the top finding rests on. Finance ticket counts were under 10 and stay suppressed. A firm-wide theme table had no decision depending on it. |
| Benefit claims by status, licence cost, capacity redeployed to | In, View 1 | Steering group: which function leads to ask where released time goes |
| Follow-up check | In, View 1 | Steering group: carry on, or re-diagnose |
| Triage mismatch flags | Out | T36 was cut. The register by tier and status stays. |
| System owner view | In, as View 2 | System owner: is the run safe to rely on, and what is still weak |

All layout choices are judgement calls.

## How it is built

```
data/*.csv, config.json            (T06 generator, T08 data layer)
        |  core/adoption.py, core/value_risk.py       - the agents' own modules, reused
        |
dashboard/run_capture/             (T39: one saved run of the whole system, see CAPTURE.md)
docs/T14 Evaluation/summary.json   (T14 results)
snapshots/week_32                  (for core/follow_up.py)
        |  dashboard/system_view.py                   - copies and counts, calculates nothing new
        v
dashboard/build_dashboard_data.py  -> dashboard_metrics.json   (every figure; "v2" holds the system view)
                                   -> function_summary.csv     (one row per function, with licence columns)
        v
dashboard/render_dashboard.py      -> Main.dc.html             (the page)
                                   -> metric_definitions.csv   (23 metrics defined)
```

- Python does every calculation. The page displays `dashboard_metrics.json`. The only script in the page holds which view is open and which Investigator is selected.
- No model is involved in building the dashboard.
- Aggregates only. No staff, response or ticket ID and no text written by staff leaves the project; counts come from tools that round to 5 and hide groups under 10.
- No research citations on the page (key decision 30). They are in this README and the task write-up.

## Run and test it

From the project folder (`Documents/AI Control Tower`):

```
python dashboard/build_dashboard_data.py
python dashboard/render_dashboard.py
python -m unittest dashboard/test_dashboard.py -v
```

Expected: 21 tests pass (the 11 from T15 and 10 new). One T15 test changed: `test_finding_leads_the_page` now expects the pack's first decision in the page's only `<h1>`, with the T15 finding in the sentence after it, because key decision 30 says to lead with one decision. `test_every_metric_is_defined` lists 10 more metrics.

The new tests check that every figure in the system view equals the saved run, the steering pack page, the T14 summary or the follow-up check; that every evidence figure is a fact the Investigator's tools recorded; that every source file exists; that nothing below group level or written by staff is on the page; that the labels are present and citations absent; that the rebuild is byte-identical; and that every placeholder in the page template has a value.

## Screenshots for the README (T16)

1. Open the canvas link, which opens the page full window. Set the browser window to 1440 wide and zoom 100%.
2. View 1: capture from the top of the page down to the end of the Top finding section. That one image shows the decision, the three decisions and the evidence.
3. Click "How the system worked". Capture (a) the heading and six numbers, (b) the ten stages, (c) the Investigators with M3 Finance selected, which shows a report the checker blocked, and (d) the evaluation chart with the weaknesses box beside it.
4. Keep the "Synthetic data, simulated run" chip or the orange agent-session banner in every image, so no screenshot can be read as a live system.
5. Windows: Win + Shift + S, rectangle. Save as PNG in `docs/T39 Adoption dashboard v2/screenshots/`.

## Moving it to Microsoft 365 at T29

The design keeps the data and the display separate, so only the display layer changes.

| Today (Claude build) | At T29 (Microsoft 365) | What changes |
|---|---|---|
| `dashboard_metrics.json` | Power BI: Get data, JSON (Power Query) | Nothing. Power Query flattens the JSON automatically; nested lists (blocks, months) need one Expand step each. |
| `function_summary.csv` | Power BI table, or a SharePoint list | Nothing. Flat, one row per function, so it loads with no transformation. Simplest starting point. |
| `metric_definitions.csv` | Power BI tooltip or a definitions page; SharePoint list | Nothing. |
| `build_dashboard_data.py` | Runs unchanged on a schedule, or becomes a Power Automate flow that refreshes the CSV in SharePoint | Fallback if no script can run: keep the Python, upload the outputs by hand before each steering meeting. |
| The design canvas page | A Power BI report page with the same order: finding, decisions, measures, charts, definitions | Rebuilt by hand. Power BI's smart narrative or a text box holds the headline; the "Waiting for a person" list maps to the Approvals connector's pending items. |
| Chief of Staff (T13) | Copilot Studio agent with the dashboard as knowledge | The agent cites the dashboard figures; it does not recalculate them. |

Trial limit to check at T29: Power BI publishing and sharing may need a Power BI Pro or Fabric trial in the tenant. Fallback: build in Power BI Desktop and demo locally, or show this canvas page.

## Design decisions and evidence

| Decision | Evidence | Strength |
|---|---|---|
| Lead with the finding as a headline sentence | Government Analysis Function (2022), *Data visualisation: charts*: the headline title should communicate the chart's main message. https://analysisfunction.civilservice.gov.uk/policy-store/data-visualisation-charts. ONS Service Manual, *Chart text*, says users remember the main trend better when it is in the title. https://service-manual.ons.gov.uk/data-visualisation/guidance/chart-text | Moderate (government guidance; ONS cites research but the page does not name the study) |
| Bars start at zero; the target is drawn on the scale | Analysis Function (2022), as above: do not break a bar chart's numerical axis; include important points such as a policy target. The same guidance urges caution with dashed lines, so the target line is also named in a key and in each section title. | Moderate |
| Colour is never the only signal | Analysis Function (2022), as above: do not rely on colour alone (WCAG 1.4.1). Statuses are written in words; confidence and worry use different shapes; blue and orange rather than red and green. | Moderate (guidance plus WCAG standard) |
| Compare 4-week blocks, not single weeks | NHS England, *Making Data Count* (2018, 2019) and Perla et al. (2011): two-point comparisons mislead. Inherited from T10 (decision 17). | Strong for the problem; the 4-week block is a judgement call |
| Every metric defined on the page and in a CSV | Government Data Quality Framework (2020, 2026): document definitions so users can judge fitness for use. Inherited from T08. | Moderate |
| Show who decides and which agent raised each item | ICO and Turing Institute, *Explaining decisions made with AI* (documentation); Parasuraman and Manzey (2010) and Goddard et al. (2012) on automation bias: show the evidence with each recommendation. Inherited from T05 and T09. | Strong (ICO) to moderate |
| Show unverified hours but never count them | IPA (2017) benefits guidance on baselines; HM Treasury Green Book (2026) optimism bias. Inherited from T12. | Strong to moderate (by analogy) |
| Separate data (JSON and CSV) from display for the Copilot move | Microsoft Learn, *JSON (Power Query connector)*, updated 9 October 2026: Power Query Desktop imports a local JSON file and flattens it automatically. https://learn.microsoft.com/en-us/power-query/connectors/json | Vendor documentation, used only for how the product works |
| Look: one sans-serif family, cool grey ground, ink, one blue and one orange | Judgement call, following the frontend-design skill: plain, legible, distinct from template dashboards. | Judgement call |
| Lead the page with one decision, not the architecture | Key decision 30 (simulated panel review: opinion, not evidence). Government Analysis Function (2022) supports leading with the main message. | Moderate for message first; the choice of decision over finding is a judgement call |
| Aggregates only, groups under 10 hidden, counts rounded, no free text | Government Analysis Function (2026), statistical disclosure control guidance; ICO, Employment practices and data protection: monitoring workers. Both read at source in T31 (design spec Section 17), not re-read in T39. | Strong for the method |
| Show the evaluation with intervals and call overlaps inconclusive | Bowyer et al. (2025), ICML, on reporting model evaluations with Wilson intervals. Read at source in T14, not re-read in T39. | Strong |
| Two views, a dark second view, ten stages marked Rules, Model or Person | Judgement calls. No study shows this layout helps a steering group or an interviewer. | Judgement call |

Not evidenced: no study shows that this layout improves steering decisions. It follows government chart guidance; it has not been tested with users.

## Limits

- Synthetic data. Thresholds were set in T10 and T12 with sight of this data.
- Usage shows that people used an approved tool, not that the use was good or saved time.
- Capability pass rates count only people who took that wave (1,261 of 1,500 took the month 6 diagnostic).
- Hours are capacity released, not cash saved.
- The canvas page needs its design-canvas runtime. For an offline backup at interview, export it from the canvas (Share, Export) as a PDF or image.
- The system view shows one run. It says nothing about how often a run is clean or how the system behaves over weeks.
- Every model result is an agent-session check: sub-agents answered the model requests. No live model ran, so no timings are shown and tokens are the runtime's estimate (characters / 4).
- The saved run is a re-run of the T38 whole-system check from its saved answers, made after the T14 fix round changed the Reviewer and report code, so its run IDs differ from run 2 in `docs/T38 System check`; the answers are the same.
- Comment themes in the run come from the planted practice labels, not a model labelling run.
- Approvals in the run are test stand-ins under fictional names.
- The evaluation figures are those after the T14 fix round of 6 December 2026 (commit 76e6357). Its thresholds were set after seeing the first results, so they are post-tuning figures. Still open: no measured gain from several agents, the two harder planted stories recovered by no system, and a Reviewer that passed 10 of 18 sound drafts. The weekly pack path does not yet use the new abstention rule.
- The page is light with one dark view; it has no separate dark theme. Web fonts did not load in my check, so number spacing may differ slightly on screen.
