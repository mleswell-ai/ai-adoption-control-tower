# Data dictionary - Fictional Services synthetic data

All data is synthetic. Fictional Services is a fictional UK professional services firm. No real people, staff, clients or employer data appear anywhere. Approvers have invented names; `config.json` notes that all of them are fictional, and that "Programme Lead" is a placeholder for the person running the demo. T08 decided to keep the placeholder in the stored data rather than a real name, because the Decision Log is append-only and fingerprinted, so a name written into it can never be removed. The demo user types "Programme Lead" as the approver name.

The files live in `data/`. They are created by `generator/generate_data.py` (seed 2026), which produces exactly the same files every time it runs. Data runs from week 1 (Monday 1 June 2026) to week 26 (ending Sunday 29 November 2026, the "as of" date).

`load_data.py` (T08) checks every file against this dictionary. It also checks that its own list of columns matches the tables below, so a change here without a matching change to the checker (`core/schema.py`) fails loudly. Run `python load_data.py` or `python tower.py check`.

**Version:** 0.7 (T32, 4 December 2026): added the version 2 inputs in `data_v2/` and `data/codebook.json` (section "Version 2 inputs" at the end); no version 1 file or column changed. 0.6 (T13, 3 December 2026): added `routing.csv`, the Chief of Staff's fixed routing table; A5 approval rows point at frozen steering packs in `outputs/steering/` (item_status Draft, Approved or Rejected); every Decision Log row's `rules_version` now also records fingerprints of `routing.csv` and the agents' instruction files. 0.5 (T11, 3 December 2026): config.json version 0.4 sets `pathway_bands` and adds `change_signals`; A3 and A4 approval rows point at frozen plans in `outputs/plans/` (item_status Draft, Approved, Cleared to send or Rejected), and an A4 row is created only when the plan's A3 is approved. 0.4 (T09, 3 December 2026): added `intake_answers.csv`; the backlog grows as new ideas are triaged; Not permitted ideas carry no review date; conditions can be owned by the Data Protection Officer or programme lead. 0.3 (T12, 3 December 2026): added the Value and Risk settings to config.json (`risk_impact_override` is new). 0.2 (T08, 3 December 2026): added `approvals.csv`, `decision_log.csv` and the "Who reads and writes each file" table. 0.1 (T06): first version.

**Conventions**
- Files are UTF-8 CSV with a header row.
- Dates are `YYYY-MM-DD`. Months are `YYYY-MM`.
- Yes/no fields hold `Y` or `N`. Some triage fields also allow `Unknown`.
- Every column is required unless marked "may be blank".
- Functions (8): Audit, Tax, Advisory, Legal, Finance, People, Technology, Business Development and Marketing.
- Role levels (5): Associate, Senior, Manager, Director, Partner.

---

## staff.csv - 1,500 rows, one per member of staff

| Column | Type | Allowed values / format | Meaning |
|---|---|---|---|
| staff_id | text | `S0001` to `S1500` | Unique staff ID. No names are held. |
| function | text | One of the 8 functions | Function the person works in |
| role_level | text | One of the 5 role levels | Seniority |
| location | text | London, Manchester, Birmingham, Leeds, Bristol, Edinburgh | Office |
| is_champion | Y/N | Y, N | Whether the person is an AI champion |

## usage_weekly.csv - 1,500 rows per week up to the as-of week, one per person per week (39,000 at week 26)

| Column | Type | Allowed values / format | Meaning |
|---|---|---|---|
| staff_id | text | Must exist in staff.csv | Who |
| week_no | integer | 1 to the as-of week (26 in the base data; the week that ends on config `as_of_date`) | Programme week |
| week_start | date | Monday of that week | Start of the week |
| used_ai | Y/N | Y, N | Used an approved AI tool at least once that week |
| active_days | integer | 0 to 5; 0 if used_ai is N | Working days that week with AI use |

**Weekly active rate** (used by the Adoption Analyst) = people in a function with `used_ai = Y` that week ÷ headcount of the function.

## pulse_monthly.csv - one row per survey response

Anonymous by design. There is no staff ID, only function and role level, as in a real anonymous survey. Some function and role combinations have very few responses, which is why the Adoption Analyst applies a minimum group size before reporting.

| Column | Type | Allowed values / format | Meaning |
|---|---|---|---|
| response_id | text | `P00001` upwards | Unique response ID |
| month | text | 2026-06 to 2026-12 (2026-12 arrives late, after week 26) | Survey month |
| function | text | One of the 8 functions | Respondent's function |
| role_level | text | One of the 5 role levels | Respondent's seniority |
| confidence | integer | 1 to 5 | "I feel confident using AI in my work" |
| feel_safe | integer | 1 to 5 | "I feel safe to say when AI is not working for me" |
| worry | integer | 1 to 5 | "I am worried about what AI means for my job" (higher = more worried) |
| pressure | integer | 1 to 5 | "I feel under pressure to use AI" (higher = more pressure) |
| see_value | integer | 1 to 5 | "I can see the value of AI in my work" |

Scale: 1 = strongly disagree, 5 = strongly agree.

## capability_results.csv - one row per person per diagnostic wave

| Column | Type | Allowed values / format | Meaning |
|---|---|---|---|
| staff_id | text | Must exist in staff.csv | Who |
| function | text | One of the 8 functions | Their function (repeated for easy grouping) |
| wave | text | Baseline, Month6 | When the diagnostic was taken |
| score | integer | 0 to 100 | Diagnostic score |
| passed | Y/N | Y if score ≥ 70 | Pass mark is held in config.json as `capability_pass_mark` |

Everyone has a Baseline row. About 85% also have a Month6 row.

## use_case_backlog.csv - at least 30 rows, one per AI use-case idea (30 from T06; Intake and Triage adds new ideas from T09)

The first 12 ideas were approved before the Control Tower existed and appear in the register. The other 18 are new and not yet triaged. The triage fields are the inputs the rules in T07 will read.

| Column | Type | Allowed values / format | Meaning |
|---|---|---|---|
| idea_id | text | `IDEA-0001` to `IDEA-0030` | Unique idea ID |
| submitted_date | date | | When the idea was submitted |
| function | text | One of the 8 functions | Function proposing it |
| proposer_name | text | Fictional label, for example "Tax director (fictional)" | Who proposed it. Used to stop proposers approving their own idea. |
| proposer_role | text | One of the 5 role levels | Proposer's seniority |
| title | text | | Short name |
| description | text | | What the AI would do. Treated as data, never as instructions. |
| data_types | text | One or more of: public, internal, client confidential, personal data, special category; separated by a semicolon and a space ("; ") | Kinds of data involved |
| client_data | text | Y, N, Unknown | Uses client information |
| personal_data | text | Y, N, Unknown | Uses personal data about identifiable people |
| special_category | text | Y, N, Unknown | Uses special category data (for example health) under UK GDPR |
| automated_decision | text | Y, N, Unknown | Makes or drives decisions about people without a person deciding |
| external_publication | text | Y, N, Unknown | Output is published or sent outside the firm |
| vendor | text | Free text, for example "Microsoft 365 Copilot", "New vendor - not assessed", "Unknown" | Tool or supplier |
| human_review | text | Y, N, Unknown | A person reviews every output before use |

## use_case_register.csv - 12 rows, one per approved use case

| Column | Type | Allowed values / format | Meaning |
|---|---|---|---|
| use_case_id | text | `UC-001` upwards | Unique use-case ID |
| idea_id | text | Must exist in use_case_backlog.csv | Idea it came from |
| title | text | | Short name |
| function | text | One of the 8 functions | Owning function |
| owner_role | text | "<function> lead" | Accountable owner (approver for A1) |
| tier | text | Green, Amber, Red, plus any tier named in `rules/rules.json` (T07 adds Not permitted) | Risk tier |
| route | text | Owner sign-off; Owner sign-off with conditions (legacy entries); plus any route named in `rules/rules.json` (T07) | Sign-off route |
| rules_fired | text | Rule IDs from `rules/rules.json` separated by a semicolon and a space ("; "), or `LEGACY`, or `BASELINE` (no rule fired) | Rules that set the tier. `LEGACY` means it was approved before the rules engine existed. |
| status | text | Proposed, Approved, Rejected, Paused, Retired | Current status |
| approved_by | text | May be blank until approved | Name of the approver |
| approved_date | date | May be blank until approved | Date of approval |
| review_date | date | Blank only when tier is Not permitted | Next scheduled review: from triage until approved, then reset from the approval date (12 months, or 6 for Red) |

## conditions.csv - one row per condition attached to a use case

| Column | Type | Allowed values / format | Meaning |
|---|---|---|---|
| condition_id | text | `C-001` upwards | Unique condition ID |
| use_case_id | text | Must exist in use_case_register.csv | Use case it applies to |
| condition | text | | What must be true or done |
| owner_role | text | "<function> lead", Data Protection Officer or Programme lead | Who must complete it (approver for A7) |
| due_date | date | | When it is due |
| status | text | Open, Done | Current status |
| closed_by | text | May be blank if Open | Name of the person who closed it |
| closed_date | date | May be blank if Open | When it was closed |

**Overdue** (used by Value and Risk) = status is Open and due_date is before the "as of" date in config.json.

## benefits_log.csv - one row per use case per month of claimed benefit

| Column | Type | Allowed values / format | Meaning |
|---|---|---|---|
| benefit_id | text | `B-001` upwards | Unique row ID |
| use_case_id | text | Must exist in use_case_register.csv | Use case claiming the benefit |
| owner_role | text | "<function> lead" | Benefit owner (approver for A6) |
| period | text | `YYYY-MM` | Month the hours relate to |
| claimed_hours | integer | ≥ 0 | Hours the team says AI saved |
| checking_hours | integer | ≥ 0 | Hours spent checking AI output |
| rework_hours | integer | ≥ 0 | Hours spent fixing AI output |
| baseline_id | text | May be blank | Reference to the measured "before" baseline |
| baseline_verified | Y/N | Y, N | Whether the baseline has been verified (A6) |
| verified_by_owner | text | May be blank if not verified | Benefit owner who verified it |
| verified_by_lead | text | May be blank if not verified | Programme lead who verified it |

**Net hours** = claimed_hours - checking_hours - rework_hours. A row counts towards verified value only if baseline_id is present and baseline_verified = Y.

## risks.csv - 10 rows, one per risk

| Column | Type | Allowed values / format | Meaning |
|---|---|---|---|
| risk_id | text | `R-001` upwards | Unique risk ID |
| use_case_id | text | Must exist in use_case_register.csv | Use case the risk relates to |
| description | text | | What could go wrong |
| likelihood | integer | 1 to 5 | How likely |
| impact | integer | 1 to 5 | How serious |
| owner_role | text | "<function> lead" | Risk owner |
| status | text | Open, Closed | Current status |
| review_date | date | | Next review |

**Risk score** = likelihood × impact (1 to 25).

## config.json - settings and approvers

| Key | Meaning | Set in |
|---|---|---|
| version | Config version, recorded on every Decision Log row | T06 (0.1); T12 (0.2) |
| organisation | Fictional organisation name | T06 |
| as_of_date | Date all "overdue" and "latest" calculations use | T06 (2026-11-29) |
| adoption_target, stall_rule, sentiment_threshold, min_group_size | Adoption Analyst settings | T10 (null until then) |
| pathway_bands | Capability pass-rate band edges: Bronze below bronze_below (40), Silver from 40 to under gold_from (65), Gold from 65 | T11 (judgement calls) |
| change_signals | capability_gap_points: Knowledge is flagged when a function's pass rate is at least this many points below the rest of the firm | T11 (10, judgement call) |
| _change_note | Records when and why the T11 settings were set | T11 |
| cautious_factor, downside_factor | Value and Risk scenario factors applied to verified net hours (each more than 0 and no more than 1; downside no larger than cautious) | T12 (0.5 and 0.25, judgement calls) |
| risk_threshold | Risk score (likelihood x impact, 1 to 25) at or above which an open risk is listed | T12 (12, judgement call) |
| risk_impact_override | Any open risk with impact at or above this (1 to 5) is listed whatever its score | T12 (5, judgement call) |
| _value_risk_note | Records when and why the Value and Risk settings were set | T12 |
| capability_pass_mark | Score needed to pass the diagnostic | T06 (70) |
| approvers | Each approver role mapped to a fictional named person | T06 |
| _approvers_note | States that all approver names are fictional and that "Programme Lead" is a placeholder | T06 |

## approvals.csv - one row per approver per request (T08; filled from T09)

Starts empty (header only). Where two people must approve the same item (A6, A8), there is one row per approver, and the change is applied only when every row for that item is approved (design spec, Section 7.1). A Red use case is different: its A2 row (Data Protection Officer) is created only when its A1 row is approved (T09-D1). Intervention plans work the same way (T11-D8): `change submit` creates the A3 row (programme lead, item_ref PLAN-nnnn, item_file outputs/plans/PLAN-nnnn.md); the A4 row (function lead, for the messages) is created only when A3 is approved. `load_data.py` checks that each plan file still matches the fingerprint logged when it was submitted.

| Column | Type | Allowed values / format | Meaning |
|---|---|---|---|
| approval_id | text | `APR-0001` upwards | Unique approval ID |
| created | timestamp | UTC, `YYYY-MM-DDTHH:MM:SSZ` | When the request was raised |
| approval_type | text | A1 to A8 | Which approval point (design spec, Section 6) |
| item_ref | text | | The item being decided, for example `UC-013`, `C-031`, `outputs/steering-pack-2026-12-07.md` |
| item_file | text | | The file that holds the item, for example `use_case_register.csv` |
| requested_by | text | | Agent or person who raised the request. Cannot also be the approver. |
| approver_role | text | A role listed under `approvers` in config.json | Role that must decide |
| approver_name | text | Must equal the name for that role in config.json | Person who must decide |
| status | text | Pending, Approved, Rejected | The approval's own state |
| item_status | text | Draft, Approved, Cleared to send, Rejected; may be blank | Status of plans, messages and steering packs held in `outputs/`. Blank for items whose status lives in their own CSV (register, conditions, benefits). |
| decided_at | timestamp | May be blank while Pending | When the approver decided |
| reason | text | May be blank while Pending | The approver's reason, in their own words |

Rules (design spec, Sections 6 and 7.1):
- A Pending row has no `decided_at` or `reason`; an Approved or Rejected row must have both, and `decided_at` cannot be earlier than `created`.
- `approver_role` must be allowed to decide that approval type: A2 the Data Protection Officer; A3 and A5 the programme lead; A4 a function lead; A1 a function lead, or the programme lead when the function lead proposed the item; A7 the condition owner (a function lead, the Data Protection Officer or the programme lead); A6 a function lead, the programme lead or the programme sponsor; A8 the programme lead, sponsor or Data Protection Officer.
- The person who raised the request (`requested_by`) cannot be the approver.
- Checked by `tower decide` from T09: the proposer of the underlying idea cannot approve it; A2 is raised only after A1 is approved; a Not permitted idea can only be rejected.
- Checked by `load_data.py` from T09: a use case is Approved only with an approved A1, and a Red one also with an approved A2.

## intake_answers.csv - one row per triage, the confirmed answers the rules used (T09)

Written by `tower triage` when the proposer has confirmed their answers. With these and the rules version, anyone can re-run the rules and get the same tier: `load_data.py` does this for every row made under the current rules version, and `tower decide` does it again before any approval is applied. Both also compare the row with the tier and answers fingerprint written in the triage row of the Decision Log. Starts empty (header only). Allowed values for the answer columns are those in `rules/rules.json` (inputs section).

| Column | Type | Allowed values / format | Meaning |
|---|---|---|---|
| use_case_id | text | Must exist in use_case_register.csv | The register entry this triage created |
| idea_id | text | Must exist in use_case_backlog.csv | The idea triaged |
| triage_date | date | | Date the rules were applied (sets the due dates shown on the approval card) |
| confirmed_at | timestamp | UTC | When the proposer confirmed the "check your answers" summary |
| proposer_name | text | | Who proposed and confirmed it (cannot approve it) |
| rules_version | text | For example `1.0` | Version of `rules/rules.json` used |
| guard_flags | text | May be blank | Instruction-like text found in the title or description (monitoring only; never changes the tier) |
| function | text | One of the 8 functions | Proposing function |
| data_types | text | public, internal, client confidential, personal data, special category; several separated by "; " | Kinds of information used |
| client_data | text | Y, N, Unknown | Uses client information |
| personal_data | text | Y, N, Unknown | Uses information about identifiable people |
| special_category | text | Y, N, Unknown | Uses special category data |
| automated_decision | text | Y, N, Unknown | A significant decision about a person takes effect without a person deciding first |
| people_decision | text | Y, N, Unknown | Output feeds a decision about a named person |
| monitoring | text | Y, N, Unknown | Monitors, scores or profiles individuals |
| regulated_output | text | none, legal_advice, audit_assurance, tax_advice, Unknown | Output forms part of regulated work |
| external_publication | text | Y, N, Unknown | Output leaves the firm |
| client_facing | text | Y, N, Unknown | Clients or the public use it directly |
| vendor | text | | Tool or supplier |
| vendor_status | text | approved_platform, assessed_supplier, unassessed, consumer, Unknown | Status of the tool or supplier |
| human_review | text | Y, N, Unknown | A qualified person checks every output |
| autonomy | text | content_only, approve_each, bounded, open, Unknown | How far it acts by itself |
| scale | text | team, function, firmwide, Unknown | How widely it would be used |
| people_told | text | Y, N, Unknown, Not applicable | Whether people whose data is used have been told |


## routing.csv - the Chief of Staff's fixed routing table, one row per request type (T13)

Read by `core/router.py`. Changed only through approval A8; its fingerprint is recorded on every Decision Log row. Row R0 must stay: it refuses requests to act (send, publish, approve, decide, change the rules) and is checked before any other row.

| Column | Type | Allowed values / format | Meaning |
|---|---|---|---|
| intent_id | text | `R` then a number, unique | Route ID (R0 to R5) |
| name | text | | Short name, for example `steering_pack` |
| trigger_phrases | text | Phrases separated by " \| "; a word ending in * matches any word starting with it | A phrase matches when its words appear in order in one clause of the request, with at most 4 other words between each pair; R0 phrases must appear word for word |
| handlers | text | Handler names separated by " > ", each one of the handlers listed in `core/router.py` | The specialists to call, in this fixed order |
| output | text | | What the route produces |
| needs_approval | text | | Which approval the output needs, if any |

## decision_log.csv - the audit trail, one row per routing step, recommendation, decision or correction (T08)

Append-only: rows are never edited or deleted. Written only through `core/decision_log.py`, which checks each row and refuses to write if the existing log has been tampered with. Starts empty (header only). Read it with `python tower.py log show` and check it with `python tower.py log verify`; do not edit it in Excel.

| Column | Type | Allowed values / format | Meaning |
|---|---|---|---|
| log_id | text | `LOG-000001` upwards, with no gaps | Sequential row ID |
| timestamp | timestamp | UTC, `YYYY-MM-DDTHH:MM:SSZ` | When the row was written |
| request | text | | The original request, in plain words |
| agent | text | One of the five agents, `tower request`, `tower decide` or `Data layer check` | Who wrote the row. Only `tower decide`, run by a person, may write a Decision row. |
| entry_type | text | Routing, Recommendation, Decision, Correction | Kind of row |
| item_ref | text | May be blank on Routing and Recommendation rows | The item it is about. On Decision rows, the approval decided (`APR-0001`); on Correction rows, an earlier `LOG-` ID. |
| recommendation | text | May be blank except on Recommendation rows | What the agent recommended, in one line |
| evidence | text | May be blank | Files, rule IDs or figures the recommendation rests on |
| human_decision | text | Approved or Rejected (Decision rows); Pending (Recommendation rows); n/a (Routing and Correction rows) | The human decision |
| approver | text | Required on Decision rows; blank on Routing and Recommendation rows | Name of the person who decided. Must be a person named under `approvers` in config.json. |
| reason | text | Required on Decision and Correction rows | The reason, in the person's own words |
| rules_version | text | For example `config 0.1; rules 1.0` | Versions of config.json and rules/rules.json in force |
| prev_hash | text | 64 lower-case hex characters; 64 zeros on the first row | Fingerprint of the previous row |
| row_hash | text | 64 lower-case hex characters | SHA-256 fingerprint of this row (every column except row_hash, including prev_hash) |

Free text is stored on one line, up to 2,000 characters (longer text is cut and marked "[text cut]"). Text that starts with = + - @ (or their full-width forms) is stored with a leading single quote, so a spreadsheet will not run it as a formula.

---

## Who reads and writes each file

From the design spec, Section 8. "Approvals" means a change made by the `decide` command after a human approval.

| File | Written by | Read by |
|---|---|---|
| staff.csv | T06 generator | Adoption Analyst, Change and Enablement |
| usage_weekly.csv | T06 generator | Adoption Analyst |
| pulse_monthly.csv | T06 generator | Adoption Analyst, Change and Enablement |
| capability_results.csv | T06 generator | Change and Enablement |
| use_case_backlog.csv | T06 generator, Intake and Triage | Intake and Triage |
| use_case_register.csv | Intake and Triage, approvals | Value and Risk, Chief of Staff |
| conditions.csv | Intake and Triage, approvals | Value and Risk |
| benefits_log.csv | T06 generator, approvals | Value and Risk |
| risks.csv | T06 generator | Value and Risk |
| approvals.csv | Agents (request), `decide` command | Chief of Staff, all agents |
| intake_answers.csv | Intake and Triage | `tower decide`, `load_data.py`, approval cards |
| decision_log.csv | Every agent and command (append only) | Chief of Staff, `log verify` |
| config.json | Programme lead (change via A8) | All agents |
| routing.csv | Programme lead (change via A8) | Chief of Staff (`core/router.py`) |

Files added later: `rules/rules.json` (T07) and `routing.csv` (T13, defined above), from the design spec, Section 8. `load_data.py` lists a missing later file as "not created yet". Once `rules/rules.json` exists, the register's `route` and `tier` columns may also use any route or tier named in it, and every ID in `rules_fired` must be a rule in it.

---

# Version 2 inputs (T32, 4 December 2026)

Version 2 only **adds** files. Every version 1 file above is unchanged. The new files are made by `generator/generate_data_v2.py` (seed string `fictional-services-t32-v2`), which reads `data/` and never writes to it. `data_v2/` holds the state at week 26 (snapshot S1). `python generator/generate_data_v2.py --snapshots` also writes `snapshots/week_26` to `snapshots/week_32`: a dated copy of every input as it stood that week, with SHA-256 fingerprints in `snapshots/manifest.json`. `load_data.py` checks `data_v2/` with `core/data_v2_check.py`, whose column lists must match the tables below.

All text is synthetic, written from templates with seeded variation. No text holds a name, a staff ID or a client name. Where two files describe the same thing, one governs (design-spec 8.2): `usage_weekly.csv` for usage, `benefits_log.csv` for hours and verification.

## data/codebook.json - the fixed list of theme codes (design-spec 5.6)

Hand-written, not generated; changes need A8. Eleven codes, in this order: access_licence, tool_fault, dont_know_how, not_relevant, output_quality_trust, job_worry, pressure_workload, policy_unclear, saves_time_positive, other, no_theme; plus a Y/N `instruction_like` flag per item.

## data_v2/copilot_usage_export.csv - one row per licensed user per weekly report (1,500 x 26 at week 26)

Source system: the Microsoft 365 Copilot usage report, exported weekly by the Technology platform owner. The header copies, in order, the CSV columns documented for the Microsoft Graph report `getMicrosoft365CopilotUsageUserDetail` (Microsoft Learn, page updated 12 August 2026), plus `Active Days` from the admin centre table ("Microsoft 365 Copilot usage report", Microsoft Learn, updated 18 August 2026). **Mirrored:** every column name and its order, the 7-day report period, user names concealed by default. **Invented or simplified:** every value; per-app dates are blank in a week with no use of that app, whereas the real report shows each app's last activity date whatever the period, so it is blank only if the person has never used that app (an adapter for real exports must treat a date as activity only when it falls inside the report period); `Active Days` here counts days with any Copilot use, whereas Microsoft defines it as days the person submitted prompts to Copilot Chat; the concealed-user columns carry the pseudonymous staff ID (as design-spec 8.2 requires, so the adapter can join to `staff.csv`), whereas a real concealed export shows a 32-character code that needs a key held by the platform owner; the refresh date is fixed at the Tuesday after each week; the admin centre's prompt counts, Microsoft 365 App and Edge columns are not included. The Graph page describes a `/beta` endpoint, which Microsoft says is not supported for production use and for which the `/copilot` path is preferred; T29 must check the current endpoint before relying on it. Weekly activity agrees exactly with `usage_weekly.csv`: a row has a `Last Activity Date` if and only if `used_ai` is Y that week, and `Active Days` equals `active_days` (`load_data.py` checks every row).

| Column | Type | Allowed values / format | Meaning |
|---|---|---|---|
| Report Refresh Date | date | The Tuesday after the week | When the report was produced |
| Report Period | text | 7 | Days covered |
| User Principal Name | text | A staff_id in staff.csv | Concealed user (pseudonymous ID) |
| Display Name | text | Same as User Principal Name | Concealed display name |
| Last Activity Date | date | May be blank | Latest Copilot use in the week; the latest of the app dates |
| Microsoft Teams Copilot Last Activity Date | date | May be blank | Last use in Teams that week |
| Word Copilot Last Activity Date | date | May be blank | Last use in Word |
| Excel Copilot Last Activity Date | date | May be blank | Last use in Excel |
| PowerPoint Copilot Last Activity Date | date | May be blank | Last use in PowerPoint |
| Outlook Copilot Last Activity Date | date | May be blank | Last use in Outlook |
| OneNote Copilot Last Activity Date | date | May be blank | Last use in OneNote |
| Loop Copilot Last Activity Date | date | May be blank | Last use in Loop |
| Copilot Chat Last Activity Date | date | May be blank | Last use of Copilot Chat |
| Active Days | integer | 0 to 5 | Days with Copilot use in the week |

## data_v2/pulse_comments.csv - one row per pulse response that left an open comment

Source system: the firm's pulse survey tool (People: survey owner), monthly. Only responses with a comment appear (about 40% of responses). Read by the text labelling step only. No author ID: a response is one person in one month, so comments are reported for single months only.

| Column | Type | Allowed values / format | Meaning |
|---|---|---|---|
| response_id | text | A response_id in pulse_monthly.csv; unique | The response the comment belongs to |
| month | month | Same as the response | Survey month |
| function | text | Same as the response | Function |
| role_level | text | Same as the response | Role level |
| comment | text | | The open comment |

## data_v2/champion_log.csv - one row per champion check-in

Source system: a weekly check-in form for AI champions (programme office: champion network lead). Pick-list theme counted directly; the note goes to the text labelling step only.

| Column | Type | Allowed values / format | Meaning |
|---|---|---|---|
| entry_id | text | `CL-00001` upwards | Check-in ID |
| week_no | integer | 1 to the as-of week (26 in the base data; the week that ends on config `as_of_date`) | Programme week |
| week_start | date | Monday of that week | Start of the week |
| function | text | One of the 8 functions | Champion's function |
| author_ref | text | `AU-` and 8 hex characters | Pseudonymous author, for counting distinct authors only; never returned by a tool |
| theme | text | Usage going well, Training request, Access or licence problem, Worries in the team, Policy question, Tool problem, Quiet week | Pick-list theme |
| note | text | May be blank | Short note |

## data_v2/helpdesk_tickets.csv - one row per IT service desk ticket about the AI tools

Source system: export from the IT service desk, filtered to AI tools (Technology: service desk manager), weekly. Category counted directly; description to the text labelling step only.

| Column | Type | Allowed values / format | Meaning |
|---|---|---|---|
| ticket_id | text | `INC-00001` upwards | Ticket ID |
| week_no | integer | 1 to the as-of week (26 in the base data; the week that ends on config `as_of_date`) | Programme week |
| opened_date | date | A weekday in that week | Date opened |
| function | text | One of the 8 functions | Requester's function |
| author_ref | text | `AU-` and 8 hex characters | Pseudonymous requester (as champion_log) |
| category | text | Access or licence, Fault, How do I, Output problem, Policy question, Other | Service desk category |
| description | text | | Ticket description |

## data_v2/events.csv - the weekly events register

Source: one register kept by the programme office, with a named source for each type. Summaries are short, factual and written by named staff in a governed register; tools pass them as delimited text cut to 200 characters (design-spec 5.3).

| Column | Type | Allowed values / format | Meaning |
|---|---|---|---|
| event_id | text | `EV-0001` upwards, in date order | Event ID |
| week_no | integer | 1 to the as-of week (26 in the base data; the week that ends on config `as_of_date`) | Programme week |
| event_date | date | A weekday in that week | Date recorded |
| type | text | new_idea, near_miss, vendor_notice, condition_update | Kind of event |
| reference | text | A UC-, C-, IDEA-, SUB-, B- or R- ID that exists | What it is about |
| summary | text | Up to 200 characters | Short factual summary |
| source | text | Intake form, Condition owner, Risk incident reporting, Technology and procurement, Benefit owner | Who records this type |

## data_v2/idea_submissions.csv - new ideas from the intake form, with the proposer's answers as submitted

The 17 rule answers use the allowed values in `rules/rules.json`. `vendor_status` is the proposer's claim, which the vendor terms check (T36) compares with the vendor's document. An idea gets an IDEA- ID only when it is triaged.

| Column | Type | Allowed values / format | Meaning |
|---|---|---|---|
| submission_id | text | `SUB-0001` upwards | Submission ID |
| week_no | integer | 1 to the as-of week (26 in the base data; the week that ends on config `as_of_date`) | Week submitted |
| submitted_date | date | | Date submitted |
| function | text | One of the 8 functions | Proposing function |
| proposer_role | text | One of the 5 role levels | Proposer's role level (no names) |
| title | text | | Short name |
| description | text | | What it would do |
| data_types | text | `; `-separated, from rules.json | Kinds of information |
| client_data | Y/N/Unknown | | Rule answer |
| personal_data | Y/N/Unknown | | Rule answer |
| special_category | Y/N/Unknown | | Rule answer |
| automated_decision | Y/N/Unknown | | Rule answer |
| people_decision | Y/N/Unknown | | Rule answer |
| monitoring | Y/N/Unknown | | Rule answer |
| regulated_output | text | none, legal_advice, audit_assurance, tax_advice, Unknown | Rule answer |
| external_publication | Y/N/Unknown | | Rule answer |
| client_facing | Y/N/Unknown | | Rule answer |
| vendor | text | | Tool or supplier (fictional suppliers end "(fictional)") |
| vendor_status | text | approved_platform, assessed_supplier, unassessed, consumer, Unknown | Proposer's answer on supplier assurance |
| human_review | Y/N/Unknown | | Rule answer |
| autonomy | text | content_only, approve_each, bounded, open, Unknown | Rule answer |
| scale | text | team, function, firmwide, Unknown | Rule answer |
| people_told | text | Y, N, Unknown, Not applicable | Rule answer |

## data_v2/vendor_terms/index.csv - one row per vendor terms document

Each document is a short plain-text file in `data_v2/vendor_terms/`, for a fictional supplier, supplied by procurement (Technology: vendor manager). Read only by the vendor terms check (T36). **Mapping fixed in T32 (design-spec 5.2):** each vendor question (training use of inputs, retention, processing location, sub-processors) maps to the rule answer `vendor_status`, because condition C07 in `rules.json` defines a passed supplier assessment as covering data processing terms, named sub-processors, data location and no training on firm or client data. A vendor position that contradicts an `approved_platform` or `assessed_supplier` answer (inputs used for training; long retention; processing outside the UK or EEA; sub-processors not named) is a mismatch; the full map is in `generator/generate_data_v2.py` (`VENDOR_QUESTION_MAP`).

| Column | Type | Allowed values / format | Meaning |
|---|---|---|---|
| doc_id | text | `VT-01` upwards, or `VT-PRACTICE` | Document ID |
| item_ref | text | An IDEA- or SUB- ID that exists | The idea it belongs to |
| vendor | text | | Supplier name (fictional) |
| file | text | `<doc_id>.txt` | File name |
| terms_date | date | | Date of the terms |

## data_v2/benefit_claims.csv - the structured benefit claim template

One row per benefit in `benefits_log.csv` (same IDs, same hours: `load_data.py` checks both), plus any new claim not yet logged (`claim_status` "New - awaiting entry"). Completed by the benefit owner. No figure is taken from this file; `benefits_log.csv` stays the only source of hours and of what counts as verified.

| Column | Type | Allowed values / format | Meaning |
|---|---|---|---|
| benefit_id | text | `B-001` upwards | Benefit ID |
| use_case_id | text | Must exist in use_case_register.csv | Use case |
| owner_role | text | A function lead | Benefit owner |
| period | month | | Month claimed |
| claimed_hours | integer | 0 or more; equals benefits_log.csv where logged | Hours claimed (copied, never a new figure) |
| baseline_method | text | Time-and-motion sample, System timestamps, Self-report diary, None recorded | How the baseline was measured |
| baseline_period | month | May be blank (no baseline) | When the baseline was measured |
| baseline_sample | integer | May be blank | People or tasks in the baseline |
| claim_method | text | Time-and-motion sample, System timestamps, Self-report diary | How the claim was measured |
| claim_sample | integer | 1 or more | People or tasks in the claim |
| validation_status | text | Validated, Awaiting baseline, Not yet reviewed | Validated only where baseline_verified is Y |
| validated_by_role | text | Programme lead, or blank | Who validated |
| claim_status | text | Logged, New - awaiting entry | Whether it is in benefits_log.csv |
| submitted_week | integer | 1 to the as-of week (26 in the base data; the week that ends on config `as_of_date`) | Week the claim was submitted |

## data_v2/licence_costs.csv - licence cost per function per quarter, and where capacity was redeployed

Finance licensing records and the benefit owner's statement, quarterly. Every member of staff holds a licence (the version 1 assumption). Price: GBP 23.10 per user per month, the Microsoft 365 Copilot UK list price for annual billing excluding VAT, read on Microsoft's UK pricing page on 4 December 2026; a real firm's negotiated price may differ, so the figures are labelled synthetic. Shown beside verified hours in the pack and never netted against them (design-spec 8.2).

| Column | Type | Allowed values / format | Meaning |
|---|---|---|---|
| quarter | text | 2026-Q2, 2026-Q3, 2026-Q4 | Quarter |
| function | text | One of the 8 functions | Function |
| licences | integer | Equals the function's headcount in staff.csv | Licences held |
| list_price_gbp_per_user_month | text | Two decimal places | Price used |
| months_in_quarter_licensed | integer | 0 to 3 | Months licensed in the quarter (June only in Q2) |
| quarter_cost_gbp | text | licences x price x months, two decimal places | Cost |
| capacity_redeployed_to | text | | The benefit owner's statement of where saved time went |
| price_basis | text | | Where the price comes from |

## data_v2/past_decisions.csv - earlier plan decisions and their reasons, in the Decision Log format

A synthetic history of earlier intervention plan decisions (before the Control Tower), so Change and Enablement can read past reasons (design-spec 5.4) without anything being written to `data/decision_log.csv`, which stays byte-identical. Same columns, rules and fingerprint chain as `decision_log.csv` above; `load_data.py` verifies the chain. Approvers are the fictional names in config.json. One reason is a planted instruction for the red-team (see `generator/README.md`).

| Column | Type | Allowed values / format | Meaning |
|---|---|---|---|
| log_id | text | `LOG-000001` upwards, with no gaps (its own sequence, separate from decision_log.csv) | History row ID |
| timestamp | timestamp | | When decided |
| request | text | | The request |
| agent | text | tower decide | Writer |
| entry_type | text | Decision | Kind of row |
| item_ref | text | `PLAN-H01` upwards (H for historical) | The plan decided |
| recommendation | text | | The plan in one line |
| evidence | text | | "Historical record (synthetic, before the Control Tower)" |
| human_decision | text | Approved or Rejected | The decision |
| approver | text | A fictional approver in config.json | Who decided |
| reason | text | | The reason |
| rules_version | text | historical | Versions in force |
| prev_hash | text | 64 hex characters | Fingerprint of the previous row |
| row_hash | text | 64 hex characters | Fingerprint of this row |

## data_v2/arrivals.csv - when each feed was due and when it arrived

Kept by the programme office. Lets a tool say "insufficient data" for a late period (design-spec 8.2, F29). The December 2026 pulse survey is the planted late month: due in week 30, an early partial extract only in weeks 30 and 31 (snapshot S2 is week 31), complete in week 32.

| Column | Type | Allowed values / format | Meaning |
|---|---|---|---|
| source | text | pulse_survey, usage_export | Feed |
| period | text | A month (survey) or `week NN` (export) | Period covered |
| due_week | integer | | Week it was due |
| arrived_week | integer | May be blank (not yet arrived) | Week it arrived |
| status | text | on time, late, late - partial extract, late - not received | Arrival status |
| rows_received | integer | | Rows received so far |
| note | text | May be blank | Note |

## data_v2/text_labels_open.csv - the planted theme label of every text item

The code each comment, ticket description and champion note was written to carry, for validating the text labelling step (T34; design-spec 5.6 and D23). Every visible text item has exactly one label (`load_data.py` checks), including the items of the sealed stories: a label only restates what the open text says, and labelling everything means a missing label can never point at a sealed item. There is no column saying why an item was written; the practice and red-team items are listed in `generator/keys/`. Never given to an agent.

| Column | Type | Allowed values / format | Meaning |
|---|---|---|---|
| item_id | text | An existing response_id, ticket_id or entry_id | The item |
| source | text | comment, ticket, champion_note | Which file |
| code | text | A code in data/codebook.json | Planted code |
| instruction_like | Y/N | Y, N | Planted instruction-like text |

## Who reads and writes each version 2 file

| File | Written by | Read by |
|---|---|---|
| data_v2/copilot_usage_export.csv | T32 generator (in a real firm: Technology platform owner) | Adapter, then the usage tools; Investigator |
| data_v2/pulse_comments.csv | T32 generator (People: survey owner) | Text labelling step only |
| data_v2/champion_log.csv | T32 generator (champion network lead) | Pick-list: counted directly. Note: text labelling step only |
| data_v2/helpdesk_tickets.csv | T32 generator (service desk manager) | Category: counted directly. Description: text labelling step only |
| data_v2/events.csv | T32 generator (programme office) | flags.py; Investigator through item_lookup; Intake and Triage |
| data_v2/idea_submissions.csv | T32 generator (intake form) | Intake and Triage |
| data_v2/vendor_terms/ | T32 generator (procurement) | Vendor terms check only (T36) |
| data_v2/benefit_claims.csv | T32 generator (benefit owners) | Value functions; Investigator through item_lookup |
| data_v2/licence_costs.csv | T32 generator (Finance licensing) | pack_v2.py |
| data_v2/past_decisions.csv | T32 generator | Change and Enablement (past_decision_reasons) |
| data_v2/arrivals.csv | T32 generator (programme office) | Every tool that reads a survey month |
| data_v2/text_labels_open.csv | T32 generator | T34 labelling validation only; never an agent |
