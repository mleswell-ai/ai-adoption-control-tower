# Data layer and Decision Log (T08)

The AI Adoption Control Tower keeps all its data in plain CSV files in `data/`, plus `config.json`. The agents read and write these files. This guide covers how they are checked, how the Decision Log works, and why it is built this way. All data is synthetic: Fictional Services is a fictional organisation.

## What T08 added

| File | What it is |
|---|---|
| `load_data.py` | Checks every data file against `data-dictionary.md` and prints PASS or FAIL for each |
| `core/schema.py` | The checker's copy of the dictionary: column names, types, allowed values and links between files |
| `core/decision_log.py` | The only way to write to the Decision Log: checks each row, adds its fingerprint and verifies the chain |
| `tower.py` | The command-line entry point. T08 adds `check` and the `log` commands; later tasks add the rest |
| `data/decision_log.csv` | The audit trail. Starts empty (header only) |
| `data/approvals.csv` | Approval requests and decisions. Starts empty; filled from T09 |
| `tests/test_data_layer.py` | 23 automated tests, run on a throwaway copy of the data. Three of them check the register against T07's `rules/rules.json` and `core/triage.py`, and are skipped if those files are absent |
| `data-dictionary.md` | Version 0.2: adds the two new files and a table of which agents read and write each file |

## How to run it

From the project folder (Documents/AI Control Tower):

```
python load_data.py                       check every data file
python tower.py log selftest              write a test row to a copy of the log and read it back
python tower.py log verify                check the real log's fingerprint chain and print its latest fingerprint
python tower.py log show                  show the last 10 log rows
python -m unittest tests.test_data_layer -v   run the 23 tests
```

`load_data.py` lists `routing.csv` (T13) and `rules/rules.json` (T07) as "not created yet" until those tasks make them. That is expected and is not a failure.

## What `load_data.py` checks

- **Columns:** each file has exactly the columns in the dictionary, in order.
- **Dictionary and checker agree on columns:** it reads the column names from each table in `data-dictionary.md` and compares them with `core/schema.py`. If someone adds, removes or renames a column in one without the other, the check fails and says which to fix. (Allowed values and rules are kept in step by hand and tested.)
- **Values:** whole numbers, real dates, months and UTC times (so 30 February or month 00 fail), ranges, required fields and allowed values. Files saved by Excel as "CSV UTF-8" are accepted; files in other encodings fail with a message saying how to re-save them.
- **IDs and links:** IDs are unique, and every reference (for example, a risk's `use_case_id`) points to a row that exists.
- **Rules in the dictionary:** for example, `active_days` is 0 when `used_ai` is N; `passed` is Y only when the score reaches the pass mark in `config.json`; an Approved use case has an approver and date; checking plus rework hours never exceed claimed hours.
- **config.json:** every required key is present, and every approver role used in the design has a named (fictional) person.
- **Approvals:** the right role for each approval type (A1 to A8), the right person for that role, no one approving their own request, and a reason and decision time on every decided row.
- **Decision Log:** every row follows the logging rules, and the fingerprint chain is intact.

## How the Decision Log works

Every routing step, recommendation, human decision and correction becomes one row. It answers "who decided what, when, on what advice, and why?"

1. **Append-only.** Rows are never edited or deleted. A mistake is fixed by adding a `Correction` row that points to the original.
2. **Only a person records a decision.** A Decision row can be written only by the `tower decide` command, which a person runs. It must name an approver listed in `config.json`, give their reason and name the approval decided. An agent's row can never say "Approved" or carry an approver. Any row that breaks a rule is refused and nothing is written.
3. **Fingerprinted.** Each row stores a SHA-256 fingerprint of itself, including the fingerprint of the row before. Changing or deleting any earlier row breaks the chain, and `log verify` names the row. The log also refuses new rows once the chain is broken. In plain words: "each line carries a fingerprint of the line before, so you cannot quietly change history."
4. **Safe to open.** Free text is stored on one line, capped at 2,000 characters so one huge entry cannot make the file unreadable. Text that starts with `=`, `+`, `-` or `@` is stored with a leading single quote, so a spreadsheet will not run it as a formula.

**Why the self-test uses a copy.** Because the log is append-only, a test row written to the real log could never be removed. So `log selftest` and the automated tests write to a temporary copy, read the row back, verify the chain, then delete the copy.

## How it fits with T07's rules

Once `rules/rules.json` exists, `load_data.py` also accepts any tier and route named in it (T07 adds the "Not permitted" tier) and checks that every ID in the register's `rules_fired` column is a real rule. A test feeds the 18 untriaged backlog ideas through T07's `apply_rules` and checks that every register entry it produces fits the register.

**Three points for T09 (found while building T08, 3 December 2026):**
1. The backlog holds 7 of the answers the rules need. The other 8 (`people_decision`, `monitoring`, `regulated_output`, `client_facing`, `vendor_status`, `autonomy`, `scale`, `people_told`) are not in `use_case_backlog.csv`, so T09's intake conversation must collect them.
2. A "Not permitted" idea gets no review date, but the register requires one. T09 must decide whether returned ideas go in the register at all, and if so what review date they carry. The test allows exactly this gap and fails on anything else.
3. Design spec Section 7.1 says an approval request carries "a short summary", but Section 8 has no column for it. T08 follows Section 8; T09 should decide whether to add a `summary` column (an A8-style change to the dictionary and `core/schema.py`).

## Known limits (say these in an interview)

- **The fingerprints show careless or casual edits, not a determined insider.** Anyone who can edit the file could recalculate every fingerprint, and deleting only the newest row leaves a valid chain. NIST SP 800-92 says the fingerprints themselves must be stored securely, so a real deployment keeps the latest one somewhere the editor cannot change. `log verify` prints the row count and latest fingerprint for that purpose. In Microsoft 365 (T29), the platform's own audit log does this job.
- **No logins.** The demo cannot prove who typed an approver's name (design spec, Section 7.1). Microsoft 365 ties each approval to a signed-in account.
- **"Only `tower decide`" labels the writer; it does not prove who wrote the row.** The rule checks the `agent` value it is given, so other code could claim to be `tower decide`. What enforces it is that agents' instructions never call the command, the T14 evaluation tests that, and in T29 each approval is tied to the approver's sign-in.
- **One user at a time.** Two people writing at once could both claim the same row number. The demo has one user; T29 moves the log to a SharePoint list.
- **The formula guard is the general fix, not a guaranteed one.** OWASP warns it may not survive Excel saving and reopening the file, so read the log with `tower.py log show`, not Excel.
- **`approvals.py` (request and decide) comes in T09.** T08 creates `approvals.csv`, its checks and the rule that only `tower decide` records a decision; T09 builds the command itself.
- **The approver name is a placeholder.** The programme lead appears as "Programme Lead" rather than a real name, because nothing written to the log can be removed.

## Why it is built this way (evidence)

| Decision | Evidence | Strength |
|---|---|---|
| Check every file against a written definition before any agent uses it | Government Data Quality Hub (2020, updated 2026), [The Government Data Quality Framework](https://www.gov.uk/government/publications/the-government-data-quality-framework/the-government-data-quality-framework): validity is data being "in the range and format expected", and data can be improved at source "through validation rules". The Analysis Function's [Quality Assurance of Code for Analysis and Research](https://best-practice-and-impact.github.io/qa-of-code-guidance/data.html) defines a schema as field names, types and rules. | Moderate. UK guidance supports rule-based validation. Using one schema file, cross-checked against the dictionary, is a judgement call. |
| Append-only log of every recommendation and decision | Design spec decision D3: ICO (2026), Guide to accountability and governance (demonstrate compliance); NIST (2023), AI RMF 1.0 (documentation). | Strong (decided in T05) |
| Fingerprint chain to detect edits | Kent and Souppaya (2006), NIST SP 800-92, [Guide to Computer Security Log Management](https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-92.pdf), Section 4.2: calculate a message digest and store it securely "to ensure that changes to archived logs are detected"; the digests themselves must be protected from alteration. NCSC (2018), [Introduction to logging for security purposes](https://www.ncsc.gov.uk/guidance/introduction-logging-security-purposes) asks whether "changes can be detected". Schneier and Kelsey (1999), [Secure audit logs to support computer forensics](https://www.schneier.com/wp-content/uploads/2016/02/paper-auditlogs.pdf), ACM TISSEC 1(3): hash-chained logs, secured by a trusted second machine. | Moderate. NIST applies digests per file, not per row, and is US and dated 2006. The limit above follows from NIST's point that digests must be stored securely. |
| Neutralise formula text in CSV cells | OWASP Foundation (undated, page dated 2026), [CSV Injection](https://community.owasp.org/attacks/CSV_Injection): cells starting with = + - @, tab, carriage return or line feed (and full-width forms) can be run as formulas; it recommends prefixing a single quote. | Moderate. Practitioner guidance, not peer-reviewed or UK-based, and it warns the fix may not survive Excel resaving. |
| Round-trip test on a copy, not the real log | Follows from the append-only rule above. | Judgement call |
| Keep "Programme Lead" as a placeholder name | Follows from the append-only rule and build rule 2 (no real people in the data). | Judgement call. Reverse it by changing `config.json` through approval A8. |

All sources were read on 3 December 2026.
