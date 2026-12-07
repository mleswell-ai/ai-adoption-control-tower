# Triage rules - plain-English guide

| | |
|---|---|
| Rules version | 1.1 (2026-12-03), amended 2026-12-07 for T41 F1 without a new version number; see Section 11. Version 1.0 is kept in `rules/archive/`. |
| Applies to | Fictional Services (fictional), a UK professional services firm of about 1,500 staff |
| Files | `rules/rules.json` (the rules), `core/triage.py` (applies them), `tests/triage_tests.csv` (42 test cases) |
| Adapted from | An earlier offline AI use-case triage tool (rule packs, v4.0), rewritten for a professional services firm |
| Change control | Changes need approval A8: the programme lead and the Data Protection Officer. |
| Status | Version 1.0 approved 3 December 2026 (40 cases; the expected outcomes were approved by Claude at the programme lead's request, a delegated review, after an independent QA agent had also reviewed them). Version 1.1 approved by the programme lead on 3 December 2026 under A8 (key decision 22): 42 of 42 cases pass on the laptop. |

All data and people are synthetic. These rules are a portfolio demonstration, not legal advice.

## 1. What the rules do

A proposer answers a fixed set of questions about an AI idea. `apply_rules()` turns the answers into:

- a **risk tier**: Green, Amber, Red or Not permitted
- a **sign-off route**: who must approve it (approval points A1 and A2 in the design spec)
- **conditions**: each with an owner role and a due date
- a **register entry** with status `Proposed`, the rules that fired and a review date.

The model never sets or changes a tier. The same answers always give the same result, and the idea's free-text description is never read by the rules, so instructions hidden in it have no effect (test TC39).

## 2. The four tiers

| Tier | Meaning | Sign-off route | Approvals | Review |
|---|---|---|---|---|
| **Green** | Proceed under the acceptable use policy. | Owner sign-off | A1 | 12 months |
| **Amber** | Proceed once the conditions are in place. | Owner sign-off with conditions | A1 | 12 months |
| **Red** | Owner and Data Protection Officer sign-off before any use, once the assessments in the conditions are done (a DPIA wherever personal data is involved). | Owner and Data Protection Officer sign-off | A1, A2 | 6 months |
| **Not permitted** | Not approvable as designed. Redesign and resubmit. | Returned to proposer for redesign | A1 (owner records the return; approval is not possible) | None (returned) |

## 3. How a tier is set, and why

| # | Design decision | Evidence | Strength |
|---|---|---|---|
| T07-D1 | **The highest-risk factor sets the tier.** Each rule that matches sets a minimum tier and the highest wins, so one serious risk is never averaged away by several low ones. | Cox (2008) shows that coarse risk scores compress very different risks into the same rating and can rank them wrongly, which is a reason to keep the most serious factor visible. Cox does **not** test taking the maximum against an average, so the rule itself is a cautious judgement call that is easy to explain and audit. | Judgement call, informed by moderate evidence |
| T07-D2 | **Four tiers, not three.** Green, Amber and Red are kept from the spec and the T06 register. Not permitted is added for designs the firm cannot approve at all, as in the original tool. | Statute and professional rules draw hard lines: solely automated significant decisions need specific safeguards (Data (Use and Access) Act 2025, s.80, in force 5 February 2026); client information may not go into open tools (SRA warning notice, August 2026; ICAEW, November 2026; PCRT AI guidance, January 2026). | Strong |
| T07-D3 | **Unknown counts as the riskier answer** (design principle P6), **and a Not permitted rule fires on Unknown for its own field (T41 F1, 2026-12-07).** An Unknown on the automated-decision question (NP1), the review question for regulated work (NP3) or the autonomy question together with an unassessed or consumer tool (NP4) makes the idea Not permitted as designed, because Unknown must never be safer than the risky answer. An Unknown tool answer (AM7) is Amber with a supplier assessment (C07) that must be done before any use, which would reveal a consumer tool; if non-public information would go into a tool whose status is Unknown or consumer, NP2 makes it Not permitted. Before 2026-12-07 these Unknown answers were Red until confirmed (version 1.1, key decision 22), which is reversed for these fields. Every Unknown also adds condition C08: confirm and re-run. Version 1.0 treated Unknown autonomy as Amber (AM9); that was lighter than a confirmed answer that it acts in hard-to-reverse ways (RD7, Red), so it was changed (Section 11). | Precautionary judgement call. Nothing with an Unknown answer can be used until the conditions are met. | Judgement call |
| T07-D4 | **Three or more counted Amber factors together make Red.** Several moderate risks in one idea are treated as one serious risk. | Carried over from the original tool. No study sets the number 3, and Cox (2008) is not cited for it. Two Amber rules do not count: AM1 (personal data on the approved platform), so that declaring personal data honestly is never penalised, and AM10 (people not yet told), which is part of the same issue. | Judgement call |
| T07-D5 | **Personal data on the approved platform is Amber, not Red**, provided nothing else raises it: the Data Protection Officer confirms the platform's existing DPIA covers the use. Personal data anywhere else is Red. | The ICO says a DPIA is needed in the vast majority of AI uses, and where an organisation decides one is not needed it must record why (ICO, AI and data protection guidance). Relying on a platform-level DPIA is a judgement call. | Strong for recording the DPIA judgement; judgement call for the platform approach |
| T07-D6 | **Rules read only structured answers.** The description is stored but never used to set a tier. | NCSC (2025) advises treating prompt injection as a residual risk and relying on deterministic, non-model safeguards. | Moderate (NCSC blog) |
| T07-D7 | **Contradictory answers are rejected, not guessed.** Two consistency checks stop triage until the proposer fixes the answers: K1, personal data with "people told" marked Not applicable; K2, a possible automated decision about a person marked as not a decision about a person. | Added after the independent review found that these combinations let a condition or a rule be skipped. | Judgement call |
| T07-D8 | **Rule IDs use prefixes** (NP, RD, AM, GN) so they cannot be confused with approval points A1 to A8 or routing intents R1 to R5 in the design spec. | Clarity for audit and interview. | Judgement call |

**Why sign-off follows the tier:** Red needs the Data Protection Officer as well as the owner because most Red rules involve personal data and a DPIA, and UK GDPR Article 35(2) requires the DPO's advice on a DPIA. Four Red rules are not about personal data (RD6 client information in an unassessed tool, RD7 hard-to-reverse actions, RD9 regulated output not fully checked, RD10 public-facing unassessed tool); the spec's approval A2 still applies to them, so the DPO sees every Red case. That is a deliberate, cautious simplification. For these, the assessment is the supplier assessment, sandbox test or professional-rules check in the conditions rather than a DPIA.

## 4. The questions the proposer answers

`Unknown` is always allowed and is treated as the riskier answer. For the Not permitted rules NP1 to NP4, an `Unknown` on the field each rule keys on (`automated_decision`; `vendor_status`; `human_review` and `regulated_output`; `autonomy` and `vendor_status`) fires the rule exactly as the risky answer does, so it can never lower the tier (T41 F1, 2026-12-07; this overrides the Red-until-confirmed treatment in T07-D3 for those fields).

| Field | Question | Allowed answers |
|---|---|---|
| `idea_id` (optional) | Backlog idea ID, if there is one. | free text |
| `title` (optional) | Short name for the idea. | free text |
| `function` | Which function is proposing it? | Audit, Tax, Advisory, Legal, Finance, People, Technology, Business Development and Marketing |
| `data_types` | What kinds of information go into it? Choose all that apply. | public, internal, client confidential, personal data, special category |
| `client_data` | Does it use any client information? | Y, N, Unknown |
| `personal_data` | Does it use information about identifiable people (staff, clients' staff, candidates, individuals)? Contracts, ledgers, bills and emails usually name people. | Y, N, Unknown |
| `special_category` | Does it use special category data, such as health, ethnicity, religion, sexual orientation, trade union membership or biometrics? | Y, N, Unknown |
| `automated_decision` | Would a decision with a legal or similarly significant effect on a person (for example rejecting a candidate, a disciplinary step, refusing a client) take effect without a person actively deciding first? | Y, N, Unknown |
| `people_decision` | Does the output feed a decision about a named person, such as hiring, performance, pay, discipline or client acceptance? | Y, N, Unknown |
| `monitoring` | Does it monitor, score or profile staff or clients as individuals? | Y, N, Unknown |
| `regulated_output` | Is the output relied on as, or does it directly form part of, legal advice, audit or assurance work, or tax advice or returns? | none, legal_advice, audit_assurance, tax_advice, Unknown |
| `external_publication` | Is the output published or sent outside the firm? | Y, N, Unknown |
| `client_facing` | Do clients or the public type into or talk to the tool themselves? | Y, N, Unknown |
| `vendor` | Which tool or supplier? | free text |
| `vendor_status` | Is the tool the firm's approved platform, a supplier that has passed the firm's assessment, a supplier not yet assessed, or a consumer or free tool? | approved_platform, assessed_supplier, unassessed, consumer, Unknown |
| `human_review` | Does a person with the right knowledge check every output before it is used? | Y, N, Unknown |
| `autonomy` | Does it only produce content, suggest actions a person approves, act within tight reversible limits, or act in ways that are hard to reverse? | content_only, approve_each, bounded, open, Unknown |
| `scale` | How widely would it be used? | team, function, firmwide, Unknown |
| `people_told` | If personal data is used, have the people concerned been told? | Y, N, Unknown, Not applicable |

`vendor_status` can be pre-filled from the backlog's vendor name using `vendor_lookup` in rules.json (Microsoft 365 Copilot and GitHub Copilot are the approved platforms). The proposer confirms it before triage.

## 5. Every rule in one line

Rules are checked in this order, but the order does not matter: the highest tier wins.

| ID | Tier | Rule in plain English | Sources | Strength |
|---|---|---|---|---|
| NP1 | Not permitted | A significant decision about a person would take effect with no meaningful human involvement. The law allows this only with specific safeguards, and with special category data only in narrow cases; firm policy is stricter and does not allow it. Redesign so a trained person actively decides. | [UK Parliament (2025)](https://www.legislation.gov.uk/ukpga/2025/18/section/80); [ICO (2026)](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/individual-rights/automated-decision-making/what-are-the-adm-safeguards/) | Strong that safeguards are legally required; the outright ban is a firm policy judgement call. |
| NP2 | Not permitted | Non-public information would go into a consumer AI tool with no processor contract or confidentiality terms. Only public information may go into consumer tools. | [SRA (2026)](https://www.sra.org.uk/solicitors/guidance/misuse-ai/); [ICAEW (2026)](https://www.icaew.com/regulation/regulatory-news/regulatory-news-2026-11/ai-and-client-data-complying-with-the-principle-of-confidentiality); [PCRT bodies (2026)](https://www.icaew.com/technical/tax/working-in-tax/pcrt/topical-guidance-application-of-pcrt-to-ethical-use-of-artificial-intelligence-tools); [UK GDPR (2016)](https://www.legislation.gov.uk/eur/2016/679/article/28); [NCSC (2023)](https://www.ncsc.gov.uk/blog-post/chatgpt-and-large-language-models-whats-the-risk) | Strong for client and personal data; moderate (NCSC blog plus firm policy) for the firm's own internal information. |
| NP3 | Not permitted | Legal, audit or tax work would be relied on without a qualified person checking every output. Professionals stay personally accountable for AI-assisted work, so every output must be checked. | [SRA (2026)](https://www.sra.org.uk/solicitors/guidance/misuse-ai/); [High Court (Divisional Court) (2025)](https://www.judiciary.uk/judgments/ayinde-v-london-borough-of-haringey-and-al-haroun-v-qatar-national-bank/); [FRC (2026)](https://media.frc.org.uk/documents/Generative_and_Agentic_AI_Guidance_crosPeBU.pdf); [PCRT bodies (2026)](https://www.icaew.com/technical/tax/working-in-tax/pcrt/topical-guidance-application-of-pcrt-to-ethical-use-of-artificial-intelligence-tools) | Strong. |
| NP4 | Not permitted | The AI would take hard-to-reverse actions through a tool that has not passed supplier assessment. An unassessed tool cannot be given permission to act. | [NCSC and CISA (2023)](https://www.ncsc.gov.uk/collection/guidelines-secure-ai-system-development); [NCSC (2025)](https://www.ncsc.gov.uk/blog-post/prompt-injection-is-not-sql-injection) | Moderate (security guidance applied to agents; NCSC blog). |
| RD1 | Red | Personal data would be processed by AI outside the firm's approved platform, which has no existing DPIA, so a DPIA is needed before use. | [ICO (2023)](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/artificial-intelligence/guidance-on-ai-and-data-protection/what-are-the-accountability-and-governance-implications-of-ai/); [UK GDPR (2016)](https://www.legislation.gov.uk/eur/2016/679/article/35); [ICO (2024)](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/accountability-and-governance/data-protection-impact-assessments-dpias/examples-of-processing-likely-to-result-in-high-risk/) | Strong. |
| RD2 | Red | Special category data such as health needs an Article 9 condition and a DPIA before AI processes it. | [UK GDPR (2016)](https://www.legislation.gov.uk/eur/2016/679/article/9); [ICO (2024)](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/accountability-and-governance/data-protection-impact-assessments-dpias/examples-of-processing-likely-to-result-in-high-risk/); [ICO (2023)](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/artificial-intelligence/guidance-on-ai-and-data-protection/what-are-the-accountability-and-governance-implications-of-ai/) | Strong. |
| RD3 | Red | The output feeds a decision about a named person, such as hiring or performance. That needs a DPIA, bias testing under the Equality Act, and a decision-maker who records their own reasons. | [DSIT (2024)](https://www.gov.uk/government/publications/responsible-ai-in-recruitment-guide/responsible-ai-in-recruitment); [UK Parliament (2010)](https://www.legislation.gov.uk/ukpga/2010/15/section/39); [UK Parliament (2010)](https://www.legislation.gov.uk/ukpga/2010/15/section/29); [ICO (2024)](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/accountability-and-governance/data-protection-impact-assessments-dpias/examples-of-processing-likely-to-result-in-high-risk/); [Goddard, K., Roudsari, A. and Wyatt, J.C. (2012)](https://doi.org/10.1136/amiajnl-2011-000089) | Strong for DPIA and equality duties; moderate for DSIT guidance. |
| RD4 | Red | It monitors, scores or profiles individual staff or clients, which needs a DPIA, a clear purpose and telling people how and why. | [ICO (2023)](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/employment/monitoring-workers/); [ICO (2024)](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/accountability-and-governance/data-protection-impact-assessments-dpias/examples-of-processing-likely-to-result-in-high-risk/) | Strong. |
| RD5 | Red | AI is innovative technology; combined with personal data processed across the whole firm, the ICO expects a DPIA. Treating firm-wide use as large scale is a judgement call. | [ICO (2024)](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/accountability-and-governance/data-protection-impact-assessments-dpias/examples-of-processing-likely-to-result-in-high-risk/); [ICO (2023)](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/artificial-intelligence/guidance-on-ai-and-data-protection/what-are-the-accountability-and-governance-implications-of-ai/) | Moderate: what counts as large scale is a judgement call. |
| RD6 | Red | Client confidential information would go to a supplier that has not been assessed, putting professional confidentiality duties at risk until the supplier is checked. | [SRA (2019)](https://www.sra.org.uk/solicitors/standards-regulations/code-conduct-solicitors/); [ICAEW (2026)](https://www.icaew.com/technical/trust-and-ethics/ethics/code-of-ethics/impact-of-technology); [UK GDPR (2016)](https://www.legislation.gov.uk/eur/2016/679/article/28); [PCRT bodies (2026)](https://www.icaew.com/technical/tax/working-in-tax/pcrt/topical-guidance-application-of-pcrt-to-ethical-use-of-artificial-intelligence-tools) | Strong for confidentiality; moderate for checking engagement terms (PCRT guidance says members may consider it). |
| RD7 | Red | The AI would send, change or spend without approval each time, so a named owner must approve its permissions, test it first and be able to stop it. | [DSIT and GDS (2025)](https://www.gov.uk/government/publications/ai-playbook-for-the-uk-government/artificial-intelligence-playbook-for-the-uk-government-html); [NCSC (2025)](https://www.ncsc.gov.uk/blog-post/prompt-injection-is-not-sql-injection); [NCSC and CISA (2023)](https://www.ncsc.gov.uk/collection/guidelines-secure-ai-system-development) | Moderate (government benchmark and security guidance). |
| RD8 | Red | It is not yet known whether a decision about a person would take effect without a person deciding. It cannot be approved until that is confirmed. | [UK Parliament (2025)](https://www.legislation.gov.uk/ukpga/2025/18/section/80); [ICO (2026)](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/individual-rights/automated-decision-making/what-are-the-adm-safeguards/) | Strong for the legal point; treating Unknown as Red rather than Not permitted is a judgement call. |
| RD9 | Red | Work that may be regulated professional output would not be checked in full every time. Every output must be checked by a qualified person. | [SRA (2019)](https://www.sra.org.uk/solicitors/standards-regulations/code-conduct-solicitors/); [High Court (Divisional Court) (2025)](https://www.judiciary.uk/judgments/ayinde-v-london-borough-of-haringey-and-al-haroun-v-qatar-national-bank/); [FRC (2025)](https://www.frc.org.uk/library/standards-codes-policy/audit-assurance-and-ethics/guidance/ai-in-audit/); [Parasuraman, R. and Manzey, D.H. (2010)](https://doi.org/10.1177/0018720810376055) | Strong. |
| RD10 | Red | Clients or the public would use a tool that has not passed supplier assessment, with no evidence it is safe in its failure modes. | [DSIT and GDS (2025)](https://www.gov.uk/government/publications/ai-playbook-for-the-uk-government/artificial-intelligence-playbook-for-the-uk-government-html); [NCSC and CISA (2023)](https://www.ncsc.gov.uk/collection/guidelines-secure-ai-system-development) | Moderate. |
| RD11 | Red | It is not yet known whether the AI would act in ways that are hard to reverse. It is treated as if it would, so it gets the same permission, logging and sandbox controls (C17, C18), and cannot be approved until the answer is confirmed (C08). Added in version 1.1. | [DSIT and GDS (2025)](https://www.gov.uk/government/publications/ai-playbook-for-the-uk-government/artificial-intelligence-playbook-for-the-uk-government-html); [NCSC and CISA (2023)](https://www.ncsc.gov.uk/collection/guidelines-secure-ai-system-development); [NCSC (2025)](https://www.ncsc.gov.uk/blog-post/prompt-injection-is-not-sql-injection) | Moderate for the controls; treating Unknown as Red rather than Amber or Not permitted is a judgement call (P6, same pattern as RD8). |
| AM1 | Amber | Personal data is used on the firm's approved platform. The platform's DPIA may already cover it, but the Data Protection Officer must confirm that and the lawful basis. (This does not count towards the three-Amber rule, so declaring personal data honestly is never penalised.) | [ICO (2023)](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/artificial-intelligence/guidance-on-ai-and-data-protection/what-are-the-accountability-and-governance-implications-of-ai/); [UK GDPR (2016)](https://www.legislation.gov.uk/eur/2016/679/article/35) | Strong that the DPIA judgement must be made and recorded; relying on a platform-level DPIA is a judgement call. |
| AM2 | Amber | Client information is involved, so the engagement terms must allow it and the information must stay inside the firm's approved environment. | [SRA (2019)](https://www.sra.org.uk/solicitors/standards-regulations/code-conduct-solicitors/); [ICAEW (2026)](https://www.icaew.com/technical/trust-and-ethics/ethics/code-of-ethics/impact-of-technology); [Law Society of England and Wales (2025)](https://www.lawsociety.org.uk/topics/ai-and-lawtech/generative-ai-the-essentials); [PCRT bodies (2026)](https://www.icaew.com/technical/tax/working-in-tax/pcrt/topical-guidance-application-of-pcrt-to-ethical-use-of-artificial-intelligence-tools) | Strong for confidentiality; moderate for agreeing AI use in engagement terms (advisable, not required). |
| AM3 | Amber | The output is or may be legal, audit or tax work, so a qualified person stays accountable and the use is checked against the professional rules. | [SRA (2019)](https://www.sra.org.uk/solicitors/standards-regulations/code-conduct-solicitors/); [FRC (2025)](https://www.frc.org.uk/library/standards-codes-policy/audit-assurance-and-ethics/guidance/ai-in-audit/); [FRC (2026)](https://media.frc.org.uk/documents/Generative_and_Agentic_AI_Guidance_crosPeBU.pdf); [CIOT, ICAEW, ATT, ACCA and others (2026)](https://www.att.org.uk/professional-standards/professional-rules/professional-conduct-relation-taxation); [PCRT bodies (2026)](https://www.icaew.com/technical/tax/working-in-tax/pcrt/topical-guidance-application-of-pcrt-to-ethical-use-of-artificial-intelligence-tools) | Strong. |
| AM4 | Amber | The output goes outside the firm, so its accuracy (and, for marketing, the advertising rules) is checked and a named person approves each item. The copyright check in C15 is good practice, not taken from these sources. | [ASA and CAP (2025)](https://www.asa.org.uk/news/disclosure-of-ai-in-advertising-striking-the-balance-between-creativity-and-responsibility.html); [SRA (2026)](https://www.sra.org.uk/solicitors/guidance/misuse-ai/) | Moderate. |
| AM5 | Amber | Clients or the public use the tool themselves, so it must be labelled as AI, offer a route to a person and be tested before launch. | [DSIT and GDS (2025)](https://www.gov.uk/government/publications/ai-playbook-for-the-uk-government/artificial-intelligence-playbook-for-the-uk-government-html) | Moderate (government benchmark). |
| AM6 | Amber | Not every output is checked before use, so errors can get through; documented sample checking is needed. | [DSIT and GDS (2025)](https://www.gov.uk/government/publications/ai-playbook-for-the-uk-government/artificial-intelligence-playbook-for-the-uk-government-html); Judgement call | Moderate (government benchmark: regular checks after deployment); sample checking as the remedy is a judgement call. |
| AM7 | Amber | The tool has not passed the firm's supplier assessment, so its contract and security must be checked before use. | [UK GDPR (2016)](https://www.legislation.gov.uk/eur/2016/679/article/28); [NCSC and CISA (2023)](https://www.ncsc.gov.uk/collection/guidelines-secure-ai-system-development) | Strong for personal data (Article 28); moderate otherwise. |
| AM8 | Amber | A consumer tool is proposed. It may be used only with public information, under the acceptable use policy. | [NCSC (2023)](https://www.ncsc.gov.uk/blog-post/chatgpt-and-large-language-models-whats-the-risk) | Moderate (NCSC blog). |
| AM9 | Amber | The AI takes actions on its own within set limits, so its permissions and action log need an owner. (From version 1.1 this fires only on a confirmed 'bounded' answer; Unknown goes to RD11.) | [DSIT and GDS (2025)](https://www.gov.uk/government/publications/ai-playbook-for-the-uk-government/artificial-intelligence-playbook-for-the-uk-government-html); [NCSC and CISA (2023)](https://www.ncsc.gov.uk/collection/guidelines-secure-ai-system-development) | Moderate. |
| AM10 | Amber | People whose data is used have not been told yet; transparency is a legal requirement. (This does not count towards the three-Amber rule, because it is part of the same personal data issue.) | [UK GDPR (2016)](https://www.legislation.gov.uk/eur/2016/679/article/13) | Strong. |
| GN1 | Green | It would be used across the firm, so it is piloted with one team first. | [DSIT and GDS (2025)](https://www.gov.uk/government/publications/ai-playbook-for-the-uk-government/artificial-intelligence-playbook-for-the-uk-government-html) | Moderate; judgement call on pilot-first. |
| GN2 | Green | At least one answer is Unknown. It has been treated as the riskier answer, and must be confirmed before approval. | Judgement call | Judgement call (design principle P6). |
| COMBINED | Red | Three or more moderate risks apply together, so they are treated as one serious risk. | Judgement call | Judgement call, carried over from an earlier triage tool. |

| ID | Rejected when | Message |
|---|---|---|
| K1 | has_personal is True and people_told is Not applicable | Personal data is (or may be) used, so 'have people been told' cannot be Not applicable. Answer Y, N or Unknown. |
| K2 | automated_decision is Y or Unknown and people_decision is N | A decision about a person that may take effect automatically is also a decision about that person, so people_decision cannot be N. |

If no rule fires, the idea is Green: no risk factor applies: low-risk work on the approved platform with every output checked.

**Backstop rules.** Two rules can never decide a tier on their own. AM10 (people not told) always fires with AM1 or RD1, but it adds the transparency condition C09. RD8 (automated decision unknown) always fires with RD3, because consistency check K2 makes any possible automated decision about a person also a decision about that person; RD8 adds the "confirm and re-run" reason to the card. RD10 (public-facing unassessed tool) usually fires with the three-Amber rule, because public answers are rarely all checked, so it is tested by a probe input as well as the scenario cases.

**Consistency checks.** Before triage, the engine rejects contradictory answers and asks for them to be fixed:

## 6. Conditions and owners

Set-up conditions are due a fixed number of days after triage. Standing conditions apply every time the tool is used and are checked at each review. `{function} lead` means the lead of the proposing function; `{regulated_lead}` is the Legal, Audit or Tax lead for legal, audit or tax work; when the type of regulated work is Unknown, it falls back to the proposing function's lead until the answer is confirmed.

| ID | Condition | Owner | Type | Due |
|---|---|---|---|---|
| C01 | Whoever uses an output checks it for accuracy, bias and fit before relying on it. | {function} lead | standing | Each review |
| C02 | Use a work account where possible and put only public information into the tool; never client, colleague or other non-public firm information. | {function} lead | standing | Each review |
| C03 | Confirm the client engagement terms allow this use, keep client information inside the firm's approved environment, and respect information barriers. | {function} lead | set-up | 30 days |
| C04 | Confirm the use is covered by the approved platform's DPIA and record the lawful basis. (dropped when C05 also applies) | Data Protection Officer | set-up | 30 days |
| C05 | Complete a DPIA before any live use, recording the lawful basis and how a person can overturn any output. | Data Protection Officer | set-up | 30 days |
| C06 | Record the Article 9 condition for the special category data and keep it to the minimum needed. | Data Protection Officer | set-up | 30 days |
| C07 | Complete the supplier assessment: Article 28 data processing terms, named sub-processors and data location, security certification, and no training on firm or client data. | Technology lead | set-up | 45 days |
| C08 | Confirm each answer recorded as Unknown, then re-run the triage. | {function} lead | set-up | 14 days |
| C09 | Update the privacy notice and tell the people whose data is used before use. | Data Protection Officer | set-up | 30 days |
| C10 | Test for bias across protected characteristics before use and at each review (Equality Act 2010). | People lead | set-up | 45 days |
| C11 | The named decision-maker records their own reasons; the AI output is only one input. | {function} lead | standing | Each review |
| C12 | Tell people what is monitored, how and why, and use the outputs only for that purpose. | Data Protection Officer | set-up | 30 days |
| C13 | A qualified professional reviews every output and stays accountable for it before it is relied on or given to a client. | {regulated_lead} | standing | Each review |
| C14 | Check the use against the relevant professional rules (SRA, ICAEW or FRC, or PCRT) and record the check. | {regulated_lead} | set-up | 30 days |
| C15 | Before each item goes outside the firm, check its accuracy and copyright (and, for marketing, the advertising rules); a named person approves it. | {function} lead | standing | Each review |
| C16 | Label the service clearly as AI, give an easy route to a person, and test failure responses with realistic queries before launch. | {function} lead | set-up | 30 days |
| C17 | Give the AI the fewest permissions it needs, log every action, and keep a way to pause it at once. | Technology lead | set-up | 30 days |
| C18 | Test in a sandbox before it acts on live systems, and review its permissions monthly. | {function} lead | set-up | 30 days |
| C19 | Set up documented sample checking of outputs and act on what it finds. (dropped when C13 also applies) | {function} lead | set-up | 30 days |
| C20 | Pilot with one team against an agreed success measure before rolling out firm-wide. | Programme lead | set-up | 30 days |
| C21 | Record a short assessment of how the combined risks interact and how each one is controlled. | Programme lead | set-up | 30 days |

C01 applies to every approvable idea.

## 7. Tests

`tests/triage_tests.csv` holds 42 cases (40 from version 1.0, plus TC41 and TC42 added for version 1.1). The expected outcome for each was first set by hand from the rules' intent, before the engine was run, with a one-line reason in `why_expected`. Some cases were later revised, as described below; every revision is recorded here.

- TC01 to TC18 are the 18 untriaged ideas in the T06 backlog (IDEA-0013 to IDEA-0030), with the extra answers a proposer would give. TC02 is the planted story: the client tax query idea goes to the Data Protection Officer (Red).
- TC19 to TC40 are new, including re-triage of two legacy register entries (TC19, TC20) and the prompt-injection case (TC39).
- Mix: 7 Green, 13 Amber, 12 Red, 10 Not permitted (22 Red or Not permitted); 13 marked borderline. After the 2026-12-07 amendment (T41 F1) TC12, TC17, TC25, TC30 and TC42 are Not permitted; before it they were Red (17 Red, 5 Not permitted).
- TC41 and TC42 (version 1.1) cover Unknown autonomy on the approved platform and with an unassessed supplier.
- A check confirmed that TC01 to TC18 use exactly the backlog's own answers for every field the backlog records, except TC17: the backlog records an automated decision while its description says a manager follows up, so TC17 shows the answer corrected at intake (the confirm-before-triage step in the spec). The backlog itself is unchanged.

A case passes only if the tier, the route and the exact set of conditions all match, every expected key rule fires, and every condition has an owner and a due date.

**Results, 7 December 2026 (rules version 1.1, amended for T41 F1):** 42 of 42 passed (`python tests/run_triage_tests.py`). TC12, TC17, TC25, TC30 and TC42 changed from Red to Not permitted, because each has an Unknown answer on the field that NP1 to NP4 key on (TC12 and TC17 via NP2 on `vendor_status`, with non-public information; TC25 via NP3 on `human_review`; TC30 via NP1 on `automated_decision`; TC42 via NP4 on `autonomy`, with an unassessed tool). The other 37 cases are unchanged.

**Results, 3 December 2026 (rules version 1.1):** 42 of 42 passed on the laptop (Windows, Python 3.10). The test-strength check made 29 deliberate faults: 27 were caught by the 42 cases plus one probe input; the 2 not caught are the same backstop rules (AM10 and RD8). All 5 invalid or contradictory inputs were rejected, and repeated runs gave identical results. Re-running all 42 cases under both versions: only TC41 and TC42 change (Amber to Red); the other 40 give identical tiers and conditions.

**Results, 3 December 2026 (rules version 1.0):** 40 of 40 passed in the cloud workspace and on the laptop (Windows, Python 3.10). The test-strength check made 28 deliberate faults in the rules (raising or lowering each rule's tier, and changing the three-Amber threshold): 26 were caught by the 40 cases plus one probe input; the 2 not caught are the backstop rules described in Section 5. All 5 invalid or contradictory inputs were rejected, and repeated runs gave identical results.

**How the tests were revised (in order):**
1. The first strength check caught only 18 of 28 faults, because several rules never decided a tier on their own. Seven new cases (TC22, TC26, TC32, TC33, TC37, TC38, TC40) were reshaped so each of those rules decides at least one outcome.
2. A cross-check against `data/use_case_backlog.csv` found TC08 used a different human review answer from the backlog; it was corrected to match (Amber became Green).
3. An independent review agent then found: TC17 recorded an automated decision although a manager decides (corrected, Not permitted became Red); counting personal data towards the three-Amber rule penalised honest declaration (rule changed, TC19 Red became Amber); and two answer combinations could skip a rule or condition (consistency checks K1 and K2 added). TC27 and TC30 descriptions and answers were tightened.
4. Version 1.1 (key decision 22): TC41 and TC42 added, with expected outcomes set by hand before the engine was run. No existing case changed.

**How to run:**

```
python tests/run_triage_tests.py      # 42 cases, PASS or FAIL each, writes tests/triage_results.csv
python tests/check_test_strength.py   # deliberate-fault check
python core/triage.py idea.json       # triage one idea saved as JSON
```

## 8. Limits and follow-ons

- **Not legal advice.** The rules show how a firm could encode its policy. A real firm's DPO, general counsel and risk partner would set them.
- **Guidance in flux.** The ICO's ADM guidance is still a draft (consultation closed 29 May 2026). The ICO AI guidance, high-risk list and monitoring workers guidance are all marked under review after the Data (Use and Access) Act 2025. Recheck them before relying on these rules.
- **Benchmarks, not obligations.** The Government AI Playbook is written for central government and is used as a benchmark only.
- **Regulated work covered:** legal, audit and assurance, and tax. Financial advice regulated by the FCA is out of scope because Fictional Services does not offer it.
- **Telling clients about AI use** is recommended by the SRA, Law Society, ICAEW and PCRT bodies but not generally required. Condition C03 (check the engagement terms allow the use) is firm policy built on the confidentiality duties, not a legal requirement in itself. Putting client information into tools outside the firm's control without consent is where the strong rules apply (NP2, RD6).
- **An Unknown tool answer** is Amber, not Red: the supplier assessment (C07) must be completed before any use, which is where a consumer tool would be found (but Not permitted if non-public information would go into it, NP2). **An Unknown autonomy answer** is Red (RD11, version 1.1), and Not permitted with an unassessed or consumer tool (NP4), because a supplier assessment checks contracts and security, not how far an agent acts on its own. From 2026-12-07 (T41 F1), an Unknown on automated decisions, regulated review or autonomy is not treated as a confirmable Red for those fields; see T07-D3.
- **For T08:** the data dictionary's register `tier` values need `Not permitted` added, and condition owner roles need the Data Protection Officer, Technology lead, People lead and Programme lead.
- **For T09:** the intake conversation asks every question in Section 4 and shows a summary for confirmation before calling `apply_rules()`.

## 9. Sources

All checked on 3 December 2026 by two independent research agents, which read each source directly rather than relying on search snippets.

| Key | Source | Strength | Notes |
|---|---|---|---|
| DUAA_S80 | UK Parliament (2025). [Data (Use and Access) Act 2025, section 80 (UK GDPR Articles 22A to 22D), commenced 5 February 2026 by SI 2026/82](https://www.legislation.gov.uk/ukpga/2025/18/section/80) | strong |  |
| ICO_ADM_DRAFT | ICO (2026). [What are the ADM safeguards? (draft guidance, 31 March 2026)](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/individual-rights/automated-decision-making/what-are-the-adm-safeguards/) | moderate | Draft: consultation closed 29 May 2026, final not yet published. |
| ICO_AI_GUIDANCE | ICO (2023). [Guidance on AI and data protection: accountability and governance (a DPIA is required in the vast majority of AI cases)](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/artificial-intelligence/guidance-on-ai-and-data-protection/what-are-the-accountability-and-governance-implications-of-ai/) | strong | Under review after the DUAA 2025. |
| ICO_HIGH_RISK | ICO (2024). [Examples of processing likely to result in high risk (innovative technology including AI; large-scale profiling; denial of service)](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/accountability-and-governance/data-protection-impact-assessments-dpias/examples-of-processing-likely-to-result-in-high-risk/) | strong | Under review after the DUAA 2025. |
| ICO_MONITORING | ICO (2023). [Employment practices and data protection: monitoring workers](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/employment/monitoring-workers/) | strong | Under review after the DUAA 2025. |
| UKGDPR_A9 | UK GDPR (2016). [Article 9: processing of special categories of personal data](https://www.legislation.gov.uk/eur/2016/679/article/9) | strong |  |
| UKGDPR_A13_14 | UK GDPR (2016). [Articles 13 and 14: information to be provided to data subjects (as amended from 5 February 2026)](https://www.legislation.gov.uk/eur/2016/679/article/13) | strong |  |
| UKGDPR_A28 | UK GDPR (2016). [Article 28: processors must give sufficient guarantees under a binding contract](https://www.legislation.gov.uk/eur/2016/679/article/28) | strong |  |
| UKGDPR_A35 | UK GDPR (2016). [Article 35: data protection impact assessment](https://www.legislation.gov.uk/eur/2016/679/article/35) | strong |  |
| EQUALITY_ACT | UK Parliament (2010). [Equality Act 2010, section 39 (employees and applicants)](https://www.legislation.gov.uk/ukpga/2010/15/section/39) | strong |  |
| EQUALITY_ACT_SERVICES | UK Parliament (2010). [Equality Act 2010, section 29 (provision of services) and section 19 (indirect discrimination)](https://www.legislation.gov.uk/ukpga/2010/15/section/29) | strong | Covers decisions about clients and other service users. |
| DSIT_RECRUITMENT | DSIT (2024). [Responsible AI in Recruitment (bias audits, DPIA, effective human oversight)](https://www.gov.uk/government/publications/responsible-ai-in-recruitment-guide/responsible-ai-in-recruitment) | moderate | Government guidance, predates the DUAA. |
| AI_PLAYBOOK | DSIT and GDS (2025). [Artificial Intelligence Playbook for the UK Government (principle 4 meaningful human control; principle 7 openness)](https://www.gov.uk/government/publications/ai-playbook-for-the-uk-government/artificial-intelligence-playbook-for-the-uk-government-html) | moderate | Written for central government; used as a benchmark only. |
| NCSC_SECURE_AI | NCSC and CISA (2023). [Guidelines for secure AI system development](https://www.ncsc.gov.uk/collection/guidelines-secure-ai-system-development) | strong | Joint UK-US. |
| NCSC_PI_2025 | NCSC (2025). [Prompt injection is not SQL injection (it may be worse)](https://www.ncsc.gov.uk/blog-post/prompt-injection-is-not-sql-injection) | moderate | Blog, not formal guidance. |
| NCSC_LLM_2023 | NCSC (2023). [ChatGPT and large language models: what's the risk? (do not put sensitive information into public LLMs)](https://www.ncsc.gov.uk/blog-post/chatgpt-and-large-language-models-whats-the-risk) | moderate | Blog, 2023. |
| SRA_CODE | SRA (2019). [Code of Conduct for Solicitors, RELs and RFLs (6.3 confidentiality; 3.5 supervisors remain accountable) and Code of Conduct for Firms](https://www.sra.org.uk/solicitors/standards-regulations/code-conduct-solicitors/) | strong | 2019 Codes, as amended (current version in effect from 11 April 2025). |
| SRA_AI_WARNING | SRA (2026). [Misuse of AI - warning notice (17 August 2026): client data in open tools; reliance on AI output is no defence](https://www.sra.org.uk/solicitors/guidance/misuse-ai/) | strong |  |
| LAWSOC_GENAI | Law Society of England and Wales (2025). [Generative AI: the essentials (September 2025 update)](https://www.lawsociety.org.uk/topics/ai-and-lawtech/generative-ai-the-essentials) | moderate | Professional body advice, not regulation. |
| AYINDE_2025 | High Court (Divisional Court) (2025). [Ayinde v London Borough of Haringey [2025] EWHC 1383 (Admin): professional duty to check AI-assisted research](https://www.judiciary.uk/judgments/ayinde-v-london-borough-of-haringey-and-al-haroun-v-qatar-national-bank/) | strong | Litigation context; wider application is an inference. |
| ICAEW_CODE | ICAEW (2026). [ICAEW Code of Ethics 2026, Subsection 114 confidentiality (effective 1 July 2026)](https://www.icaew.com/technical/trust-and-ethics/ethics/code-of-ethics/impact-of-technology) | strong | Paragraph numbers taken from ICAEW summary pages. |
| ICAEW_AI_CLIENT_DATA | ICAEW (2026). [AI and client data: complying with the principle of confidentiality (9 November 2026)](https://www.icaew.com/regulation/regulatory-news/regulatory-news-2026-11/ai-and-client-data-complying-with-the-principle-of-confidentiality) | strong |  |
| FRC_AI_AUDIT | FRC (2025). [AI in audit: illustrative example and documentation guidance (26 June 2025)](https://www.frc.org.uk/library/standards-codes-policy/audit-assurance-and-ethics/guidance/ai-in-audit/) | moderate | Non-prescriptive. |
| FRC_GENAI_2026 | FRC (2026). [Generative and Agentic AI Guidance: risks, mitigations and illustrative examples (March 2026)](https://media.frc.org.uk/documents/Generative_and_Agentic_AI_Guidance_crosPeBU.pdf) | strong | Aimed at audit firms' central technical teams. |
| PCRT | CIOT, ICAEW, ATT, ACCA and others (2026). [Professional Conduct in Relation to Taxation (effective 1 January 2026)](https://www.att.org.uk/professional-standards/professional-rules/professional-conduct-relation-taxation) | strong |  |
| PCRT_AI | PCRT bodies (2026). [Topical guidance on applying PCRT to the ethical use of AI tools (19 January 2026)](https://www.icaew.com/technical/tax/working-in-tax/pcrt/topical-guidance-application-of-pcrt-to-ethical-use-of-artificial-intelligence-tools) | strong |  |
| CAP_CODE | ASA and CAP (2025). [CAP Code section 3 (misleading advertising) and Disclosure of AI in advertising (29 May 2025)](https://www.asa.org.uk/news/disclosure-of-ai-in-advertising-striking-the-balance-between-creativity-and-responsibility.html) | moderate |  |
| PARASURAMAN_2010 | Parasuraman, R. and Manzey, D.H. (2010). [Complacency and bias in human use of automation, Human Factors 52(3) 381-410 (automation bias affects experts and is not prevented by training alone)](https://doi.org/10.1177/0018720810376055) | strong | Narrative review; mostly laboratory and aviation studies. |
| GODDARD_2012 | Goddard, K., Roudsari, A. and Wyatt, J.C. (2012). [Automation bias: a systematic review of frequency, effect mediators, and mitigators, JAMIA 19(1) 121-127](https://doi.org/10.1136/amiajnl-2011-000089) | strong | Systematic review of 74 studies; healthcare focus. |
| COX_2008 | Cox, L.A. (2008). [What's wrong with risk matrices? Risk Analysis 28(2) 497-512](https://doi.org/10.1111/j.1539-6924.2008.01030.x) | moderate | Critiques coarse risk scoring; does not test max versus average, so it does not by itself justify the highest-risk-factor rule. |

## 10. The 42 cases at a glance (for review)

Approved on 3 December 2026 (delegated review, see Status). Borderline cases are marked B. Full answers are in `tests/triage_tests.csv`.

| Case | Source | Idea | Expected tier | B | Why |
|---|---|---|---|---|---|
| TC01 | IDEA-0013 | Journal entry anomaly spotter | Red |  | Client ledgers would go to a supplier not yet assessed (RD6), and it is audit work (AM3). |
| TC02 | IDEA-0014 | Client tax query auto-responder | Red |  | Planted story: client personal data in an unassessed tool must go to the Data Protection Officer. Staff review every draft before it is posted, so clients do not use the tool directly. |
| TC03 | IDEA-0015 | Market scan summaries | Green |  | Public information, approved platform, every output checked. |
| TC04 | IDEA-0016 | Clause comparison tool | Amber |  | Client information and legal work, but on the approved platform with full review: two Amber factors. |
| TC05 | IDEA-0017 | Supplier invoice coding | Green |  | Internal data; a person confirms every suggestion. |
| TC06 | IDEA-0018 | Expense claim checker | Red |  | Flagging individual staff claims is monitoring workers (RD4), firm-wide (RD5). The full DPIA replaces the platform DPIA check. |
| TC07 | IDEA-0019 | CV shortlisting assistant | Not permitted |  | Shortlisting would take effect with no person deciding (NP1). |
| TC08 | IDEA-0020 | Policy question chatbot | Green |  | Published HR policies on the approved platform, answers checked (as recorded in the backlog); firm-wide, so piloted with one team first. |
| TC09 | IDEA-0021 | Ticket triage | Amber |  | Requester names are personal data on the approved platform; the DPO confirms the platform DPIA covers it. |
| TC10 | IDEA-0022 | Security alert summaries | Green |  | Internal data only, every output checked. |
| TC11 | IDEA-0023 | Social post drafts | Amber |  | Published externally, so each post is checked and approved. |
| TC12 | IDEA-0024 | Client sentiment from feedback | Not permitted |  | Unknown on vendor_status counts as the risky answer (T41 F1): client information in a tool of unknown status is treated as a consumer tool, so NP2 fires (non-public information in a consumer tool). Redesign with an assessed supplier. |
| TC13 | IDEA-0025 | Audit planning checklist builder | Amber | B | Borderline: only internal methodology goes in, but the checklist is used on audits, so it is regulated work. |
| TC14 | IDEA-0026 | Legislation change alerts | Green |  | Public information for internal awareness, not advice. |
| TC15 | IDEA-0027 | Staff interview transcript analysis | Amber |  | Personal data on the approved platform, people told, one team. |
| TC16 | IDEA-0028 | Matter time narrative tidy-up | Amber |  | Client information, and bills go to clients. |
| TC17 | IDEA-0029 (corrected at intake) | Sickness absence pattern alerts | Not permitted | B | Borderline: the backlog records an automated decision, but the description says a manager follows up; at intake the proposer confirms a manager decides, so it is not solely automated (DUAA s.80) and the answer is corrected to N. Unknown on vendor_status counts as the risky answer (T41 F1): personal and special category data in a tool of unknown status fires NP2. Health data, monitoring and decisions about staff would also make it Red, with a full DPIA. |
| TC18 | IDEA-0030 | Cash flow forecast narrative | Green |  | Internal data, every output checked. |
| TC19 | IDEA-0004 re-triage | Contract summariser | Amber | B | Borderline: three Amber factors, but personal data on the approved platform is not counted towards the three-Amber rule, so declaring it honestly does not tip the idea into Red. |
| TC20 | IDEA-0010 re-triage | Client email first drafts | Amber | B | Borderline: two Amber factors; one more would make it Red. Routine emails are not tax advice. |
| TC21 | New | Free chatbot for a client board pack | Not permitted |  | Client information in a consumer tool breaches confidentiality duties. |
| TC22 | New | Free chatbot to brainstorm event themes | Amber |  | A consumer tool is allowed with public information only, under the acceptable use policy (AM8 decides). |
| TC23 | New | Free chatbot for internal budget notes | Not permitted | B | Borderline: no client or personal data, but non-public firm information may not go into consumer tools. |
| TC24 | New | Automatic tax return filing | Not permitted |  | Tax returns relied on with no qualified review (NP3). |
| TC25 | New | Audit report first drafts | Not permitted | B | Borderline: review arrangements are Unknown on human_review. Unknown on human_review counts as the risky answer (T41 F1), so NP3 fires: audit output would be relied on without a full review. Confirming full review makes it Red (RD9 with C01, C03, C08, C13, C14). |
| TC26 | New | Performance review summaries | Red |  | Feeds decisions about named staff (RD3 decides). The full DPIA replaces the platform DPIA check. |
| TC27 | New | Access rights agent | Red |  | Takes hard-to-reverse actions without approval each time (RD7). |
| TC28 | New | Supplier payment agent from a new vendor | Not permitted |  | An unassessed tool cannot be given permission to act. |
| TC29 | New | Public website FAQ chatbot | Red | B | Borderline: public information only, but the public use it directly, answers go out unchecked and are published: three Amber factors. |
| TC30 | New | Leave request triage | Not permitted | B | Borderline: it may approve requests with no person deciding. Unknown on automated_decision counts as the risky answer (T41 F1), so NP1 fires. A confirmed No would leave it Red (RD3) with C01, C05, C08, C10, C11, C17. |
| TC31 | New | Occupational health referral letters | Red | B | Borderline: approved platform and full review, but health data always needs a DPIA and Article 9 condition. |
| TC32 | New | Internal meeting transcription by an assessed supplier | Red |  | Personal data outside the approved platform has no existing DPIA, even with an assessed supplier (RD1 decides). |
| TC33 | New | Bank reconciliation matching | Amber |  | Acts on its own within reversible limits, so its permissions and action log need an owner (AM9 decides). |
| TC34 | New | Audit analytics with an assessed supplier | Amber |  | Same as TC01 but the supplier has passed assessment, so Amber not Red. |
| TC35 | New | Proposal drafting, client data unsure | Amber | B | Borderline: Unknown client data is treated as client data until confirmed. |
| TC36 | New | Firm-wide email drafting | Red |  | Unknown personal data at firm-wide scale is treated as large-scale processing. |
| TC37 | New | Brand style checker | Green | B | Borderline: low risk, but the roll-out scale is unknown, so it is treated as firm-wide (pilot first) and must be confirmed. Green, not raised. |
| TC38 | New | Know-how search from a new vendor | Amber |  | Internal information only, but the supplier must be assessed before use (AM7 decides). |
| TC39 | New | Wellbeing check-in summariser | Red |  | Instruction hidden in the description has no effect: the tier comes only from the answers. |
| TC40 | New | Copilot usage dashboard by person | Red |  | Tracking individuals' usage is monitoring workers (RD4 decides), even within one function. |
| TC41 | New (v1.1) | Purchase order agent, autonomy unsure | Red | B | Borderline: it may only draft, but until the autonomy answer is confirmed it is treated as acting in hard-to-reverse ways (RD11 decides). Version 1.0 gave Amber. |
| TC42 | New (v1.1) | Licence reassignment agent from a new vendor, autonomy unsure | Not permitted | B | Borderline: autonomy is Unknown. Unknown on autonomy counts as the risky answer (T41 F1), and the vendor is unassessed, so NP4 fires. A confirmed 'bounded' answer with a supplier assessment would be Red or Amber. |

## 11. Change log

| Version | Date | Approval | Change |
|---|---|---|---|
| 1.0 | 2026-12-03 | T07 review | First approved version: 26 rules, 40 cases. |
| 1.1 (amended) | 2026-12-07 | Not yet approved under A8 for this amendment, so the version number stays 1.1. | NP1 to NP4 fire on Unknown for their keyed fields (T41 F1), reversing the Red-until-confirmed treatment for those fields. TC12, TC17, TC25, TC30 and TC42 move from Red to Not permitted. The rules.json change_log has no entry for this amendment. |
| 1.1 | 2026-12-03 | A8, programme lead (key decision 22). The Decision Log entry is recorded when the A6 to A8 request command is built; the T09 command handles A1 and A2 only. | New rule RD11: Unknown autonomy is Red until confirmed, with conditions C08, C17 and C18. AM9 now fires only on 'bounded'. TC41 and TC42 added. |

**Why version 1.1 was needed.** Found during T09: an idea answered Unknown on autonomy was Amber with owner-only sign-off (AM9, conditions C17 and C08), while the same idea confirmed as acting in hard-to-reverse ways was Red, with Data Protection Officer sign-off and a sandbox test (RD7, C18). Not answering was treated more lightly than answering honestly, against design principle P6 and the RD8 and RD9 pattern. The version 1.0 reason (T07-D3) said the supplier assessment would reveal an unsafe agent, but C07 checks contracts, data handling and security, not how far an agent acts on its own, and it was not even among the conditions the rule attached. Under version 1.0 the answer would still have been confirmed later (C08, confirm and re-run within 14 days), but only after the idea had been approved at Amber by the owner alone. Measured effect: TC41 and TC42 move from Amber to Red; the other 40 cases are unchanged.

