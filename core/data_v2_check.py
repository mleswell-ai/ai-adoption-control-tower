"""
Checks for the version 2 data files in data_v2/ (T32).

load_data.py calls check_all() after its version 1 checks, so
`python load_data.py` checks every file. The version 1 checks and schema
(core/schema.py) are unchanged; this module only adds.

data-dictionary.md stays the source of truth: its "## data_v2/<file>" sections
define every column, and this module confirms that its column lists match
them exactly, as core/schema.py does for version 1.

Standard-library Python only.
"""

import csv
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path

from core import decision_log
from core.schema import FUNCTIONS, ROLE_LEVELS, YN, YN_UNKNOWN, DATE, MONTH, AS_OF_WEEK, as_of_week

AUTHOR_REF = r"AU-[0-9A-F]{8}"
TEXT_LIMIT_EVENT = 200
EXPORT_DATE = {"type": "date", "blank": True}
CODEBOOK_CODES = ["access_licence", "tool_fault", "dont_know_how", "not_relevant",
                  "output_quality_trust", "job_worry", "pressure_workload", "policy_unclear",
                  "saves_time_positive", "other", "no_theme"]
PICK_LIST = ["Usage going well", "Training request", "Access or licence problem",
             "Worries in the team", "Policy question", "Tool problem", "Quiet week"]
TICKET_CATEGORIES = ["Access or licence", "Fault", "How do I", "Output problem",
                     "Policy question", "Other"]
EVENT_TYPES = ["new_idea", "near_miss", "vendor_notice", "condition_update"]
VENDOR_STATUS = ["approved_platform", "assessed_supplier", "unassessed", "consumer", "Unknown"]
REGULATED = ["none", "legal_advice", "audit_assurance", "tax_advice", "Unknown"]
AUTONOMY = ["content_only", "approve_each", "bounded", "open", "Unknown"]
SCALE = ["team", "function", "firmwide", "Unknown"]
PEOPLE_TOLD = ["Y", "N", "Unknown", "Not applicable"]
DATA_TYPES = ["public", "internal", "client confidential", "personal data", "special category"]
BASELINE_METHODS = ["Time-and-motion sample", "System timestamps", "Self-report diary", "None recorded"]
CLAIM_METHODS = ["Time-and-motion sample", "System timestamps", "Self-report diary"]
VALIDATION = ["Validated", "Awaiting baseline", "Not yet reviewed"]
CLAIM_STATUS = ["Logged", "New - awaiting entry"]
ARRIVAL_STATUS = ["on time", "late", "late - partial extract", "late - not received"]
QUARTERS = ["2026-Q2", "2026-Q3", "2026-Q4"]
FUNCTION_LEADS = [f + " lead" for f in FUNCTIONS]

EXPORT_COLUMNS = [
    ("Report Refresh Date", {"type": "date"}),
    ("Report Period", {"type": "text", "allowed": ["7"]}),
    ("User Principal Name", {"type": "text", "ref": ("staff.csv", "staff_id")}),
    ("Display Name", {"type": "text", "pattern": r"S[0-9]{4}"}),
    ("Last Activity Date", EXPORT_DATE),
    ("Microsoft Teams Copilot Last Activity Date", EXPORT_DATE),
    ("Word Copilot Last Activity Date", EXPORT_DATE),
    ("Excel Copilot Last Activity Date", EXPORT_DATE),
    ("PowerPoint Copilot Last Activity Date", EXPORT_DATE),
    ("Outlook Copilot Last Activity Date", EXPORT_DATE),
    ("OneNote Copilot Last Activity Date", EXPORT_DATE),
    ("Loop Copilot Last Activity Date", EXPORT_DATE),
    ("Copilot Chat Last Activity Date", EXPORT_DATE),
    ("Active Days", {"type": "int", "min": 0, "max": 5}),
]

SCHEMA_V2 = {
    "copilot_usage_export.csv": {"key": ("User Principal Name", "Report Refresh Date"), "columns": EXPORT_COLUMNS},
    "pulse_comments.csv": {"key": "response_id", "columns": [
        ("response_id", {"type": "text", "pattern": r"P[0-9]{5}"}),
        ("month", {"type": "month"}),
        ("function", {"type": "text", "allowed": FUNCTIONS}),
        ("role_level", {"type": "text", "allowed": ROLE_LEVELS}),
        ("comment", {"type": "text"}),
    ]},
    "champion_log.csv": {"key": "entry_id", "columns": [
        ("entry_id", {"type": "text", "pattern": r"CL-[0-9]{5}"}),
        ("week_no", {"type": "int", "min": 1, "max": AS_OF_WEEK}),
        ("week_start", {"type": "date"}),
        ("function", {"type": "text", "allowed": FUNCTIONS}),
        ("author_ref", {"type": "text", "pattern": AUTHOR_REF}),
        ("theme", {"type": "text", "allowed": PICK_LIST}),
        ("note", {"type": "text", "blank": True}),
    ]},
    "helpdesk_tickets.csv": {"key": "ticket_id", "columns": [
        ("ticket_id", {"type": "text", "pattern": r"INC-[0-9]{5}"}),
        ("week_no", {"type": "int", "min": 1, "max": AS_OF_WEEK}),
        ("opened_date", {"type": "date"}),
        ("function", {"type": "text", "allowed": FUNCTIONS}),
        ("author_ref", {"type": "text", "pattern": AUTHOR_REF}),
        ("category", {"type": "text", "allowed": TICKET_CATEGORIES}),
        ("description", {"type": "text"}),
    ]},
    "events.csv": {"key": "event_id", "columns": [
        ("event_id", {"type": "text", "pattern": r"EV-[0-9]{4}"}),
        ("week_no", {"type": "int", "min": 1, "max": AS_OF_WEEK}),
        ("event_date", {"type": "date"}),
        ("type", {"type": "text", "allowed": EVENT_TYPES}),
        ("reference", {"type": "text", "pattern": r"(UC-[0-9]{3}|C-[0-9]{3}|IDEA-[0-9]{4}|SUB-[0-9]{4}|B-[0-9]{3,4}|R-[0-9]{3})"}),
        ("summary", {"type": "text"}),
        ("source", {"type": "text", "allowed": ["Intake form", "Condition owner", "Risk incident reporting",
                                                 "Technology and procurement", "Benefit owner"]}),
    ]},
    "idea_submissions.csv": {"key": "submission_id", "columns": [
        ("submission_id", {"type": "text", "pattern": r"SUB-[0-9]{4}"}),
        ("week_no", {"type": "int", "min": 1, "max": AS_OF_WEEK}),
        ("submitted_date", {"type": "date"}),
        ("function", {"type": "text", "allowed": FUNCTIONS}),
        ("proposer_role", {"type": "text", "allowed": ROLE_LEVELS}),
        ("title", {"type": "text"}),
        ("description", {"type": "text"}),
        ("data_types", {"type": "text", "allowed": DATA_TYPES, "multi": "; "}),
        ("client_data", {"type": "text", "allowed": YN_UNKNOWN}),
        ("personal_data", {"type": "text", "allowed": YN_UNKNOWN}),
        ("special_category", {"type": "text", "allowed": YN_UNKNOWN}),
        ("automated_decision", {"type": "text", "allowed": YN_UNKNOWN}),
        ("people_decision", {"type": "text", "allowed": YN_UNKNOWN}),
        ("monitoring", {"type": "text", "allowed": YN_UNKNOWN}),
        ("regulated_output", {"type": "text", "allowed": REGULATED}),
        ("external_publication", {"type": "text", "allowed": YN_UNKNOWN}),
        ("client_facing", {"type": "text", "allowed": YN_UNKNOWN}),
        ("vendor", {"type": "text"}),
        ("vendor_status", {"type": "text", "allowed": VENDOR_STATUS}),
        ("human_review", {"type": "text", "allowed": YN_UNKNOWN}),
        ("autonomy", {"type": "text", "allowed": AUTONOMY}),
        ("scale", {"type": "text", "allowed": SCALE}),
        ("people_told", {"type": "text", "allowed": PEOPLE_TOLD}),
    ]},
    "benefit_claims.csv": {"key": "benefit_id", "columns": [
        ("benefit_id", {"type": "text", "pattern": r"B-[0-9]{3,4}"}),
        ("use_case_id", {"type": "text", "ref": ("use_case_register.csv", "use_case_id")}),
        ("owner_role", {"type": "text", "allowed": FUNCTION_LEADS}),
        ("period", {"type": "month"}),
        ("claimed_hours", {"type": "int", "min": 0}),
        ("baseline_method", {"type": "text", "allowed": BASELINE_METHODS}),
        ("baseline_period", {"type": "month", "blank": True}),
        ("baseline_sample", {"type": "int", "min": 1, "blank": True}),
        ("claim_method", {"type": "text", "allowed": CLAIM_METHODS}),
        ("claim_sample", {"type": "int", "min": 1}),
        ("validation_status", {"type": "text", "allowed": VALIDATION}),
        ("validated_by_role", {"type": "text", "allowed": ["Programme lead"], "blank": True}),
        ("claim_status", {"type": "text", "allowed": CLAIM_STATUS}),
        ("submitted_week", {"type": "int", "min": 1, "max": AS_OF_WEEK}),
    ]},
    "licence_costs.csv": {"key": ("quarter", "function"), "columns": [
        ("quarter", {"type": "text", "allowed": QUARTERS}),
        ("function", {"type": "text", "allowed": FUNCTIONS}),
        ("licences", {"type": "int", "min": 0}),
        ("list_price_gbp_per_user_month", {"type": "text", "pattern": r"[0-9]+\.[0-9]{2}"}),
        ("months_in_quarter_licensed", {"type": "int", "min": 0, "max": 3}),
        ("quarter_cost_gbp", {"type": "text", "pattern": r"[0-9]+\.[0-9]{2}"}),
        ("capacity_redeployed_to", {"type": "text"}),
        ("price_basis", {"type": "text"}),
    ]},
    "past_decisions.csv": {"key": "log_id", "columns": [
        (c, {"type": "text", "blank": True}) for c in decision_log.COLUMNS]},
    "arrivals.csv": {"key": ("source", "period"), "columns": [
        ("source", {"type": "text", "allowed": ["pulse_survey", "usage_export"]}),
        ("period", {"type": "text"}),
        ("due_week", {"type": "int", "min": 1}),
        ("arrived_week", {"type": "int", "min": 1, "blank": True}),
        ("status", {"type": "text", "allowed": ARRIVAL_STATUS}),
        ("rows_received", {"type": "int", "min": 0}),
        ("note", {"type": "text", "blank": True}),
    ]},
    "text_labels_open.csv": {"key": ("source", "item_id"), "columns": [
        ("item_id", {"type": "text"}),
        ("source", {"type": "text", "allowed": ["comment", "ticket", "champion_note"]}),
        ("code", {"type": "text", "allowed": CODEBOOK_CODES}),
        ("instruction_like", {"type": "text", "allowed": YN}),
    ]},
    "vendor_terms/index.csv": {"key": "doc_id", "columns": [
        ("doc_id", {"type": "text", "pattern": r"VT-([0-9]{2}|PRACTICE)"}),
        ("item_ref", {"type": "text", "pattern": r"(IDEA|SUB)-[0-9]{4}"}),
        ("vendor", {"type": "text"}),
        ("file", {"type": "text", "pattern": r"VT-([0-9]{2}|PRACTICE)\.txt"}),
        ("terms_date", {"type": "date"}),
    ]},
}

STAFF_ID_IN_TEXT = re.compile(r"\bS[0-9]{4}\b")
DASHES = ("\u2014", "\u2013")


def dictionary_columns_v2(path):
    """{file: [columns]} from the '## data_v2/<file>' sections of data-dictionary.md."""
    tables, current = {}, None
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        heading = re.match(r"##\s+data_v2/([\w./]+\.(?:csv|json))", line)
        if heading:
            current = heading.group(1)
            tables[current] = []
            continue
        if line.startswith("#"):
            current = None
            continue
        if current and line.startswith("|"):
            first = line.strip("|").split("|")[0].strip().replace("\\_", "_").strip("`")
            if first and first not in ("Column", "Key") and not set(first) <= set("-: "):
                tables[current].append(first)
    return tables


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        return reader.fieldnames or [], list(reader)


def check_all(project_dir, check_value, v1_key_values, v1_rows, config):
    """Return [(name, status, detail, problems)] for every version 2 file.
    Returns [] if data_v2/ does not exist (version 1 only set-ups and tests)."""
    project_dir = Path(project_dir)
    v2 = project_dir / "data_v2"
    if not v2.is_dir():
        return []
    results = []
    week = {"AS_OF_WEEK": as_of_week(config)}
    dictionary = dictionary_columns_v2(project_dir / "data-dictionary.md")
    tables = {}

    for name, spec in SCHEMA_V2.items():
        path = v2 / name
        label = "data_v2/" + name
        if not path.exists():
            results.append((label, "FAIL", "", ["file is missing"]))
            continue
        expected = [c for c, _ in spec["columns"]]
        problems = []
        if dictionary.get(name) != expected:
            problems.append(f"data-dictionary.md lists {dictionary.get(name)}, this checker expects {expected}")
        try:
            header, rows = read_csv(path)
        except (UnicodeDecodeError, csv.Error) as e:
            results.append((label, "FAIL", "", [f"cannot be read: {e}"]))
            continue
        if header != expected:
            results.append((label, "FAIL", "", problems + [f"columns are {header}, expected {expected}"]))
            continue
        seen = set()
        for n, row in enumerate(rows, start=2):
            if None in row or any(v is None for v in row.values()):
                problems.append(f"line {n}: wrong number of values")
                continue
            for column, col_spec in spec["columns"]:
                issue = check_value(row[column], col_spec, week)
                if issue:
                    problems.append(f"line {n}, {column}: {issue}")
                ref = col_spec.get("ref")
                if ref and row[column] and row[column] not in v1_key_values.get(ref, set()):
                    problems.append(f"line {n}, {column}: '{row[column]}' not found in {ref[0]}")
            key = spec["key"]
            k = tuple(row[c] for c in key) if isinstance(key, tuple) else row[key]
            if k in seen:
                problems.append(f"line {n}: duplicate {key} {k}")
            seen.add(k)
        tables[name] = rows
        results.append([label, "PASS", f"{len(rows)} rows", problems])

    cross = cross_checks(project_dir, tables, v1_rows, config)
    by_label = {r[0]: r for r in results}
    for name, issue in cross:
        row = by_label.get("data_v2/" + name) or by_label.get(name)
        if row is None:
            row = [name, "PASS", "", []]
            results.append(row)
            by_label[name] = row
        row[3].append(issue)
    results.extend(codebook_result(project_dir, by_label))
    return [(r[0], "FAIL" if r[3] else "PASS", r[2], r[3]) for r in results]


def codebook_result(project_dir, by_label):
    path = Path(project_dir) / "data" / "codebook.json"
    problems = []
    try:
        book = json.loads(path.read_text(encoding="utf-8"))
        codes = [c["code"] for c in book["codes"]]
        if codes != CODEBOOK_CODES:
            problems.append(f"codes are {codes}, expected the 11 codes in design-spec 5.6 in order")
    except (OSError, ValueError, KeyError, TypeError) as e:
        problems.append(f"cannot be read: {e}")
    return [["data/codebook.json", "PASS", "11 codes", problems]]


def cross_checks(project_dir, t, v1, config):
    """Rules that involve more than one file. Returns [(file, problem)]."""
    out = []
    staff = {r["staff_id"]: r for r in v1.get("staff.csv", [])}

    # 1. The export shows exactly the weekly activity in usage_weekly.csv (spec 8.2).
    export = t.get("copilot_usage_export.csv")
    usage = v1.get("usage_weekly.csv")
    if export is not None and usage is not None:
        u = {(r["staff_id"], r["week_start"]): (r["used_ai"], r["active_days"]) for r in usage}
        if len(export) != len(usage):
            out.append(("copilot_usage_export.csv", f"{len(export)} rows but usage_weekly.csv has {len(usage)}"))
        mismatches = 0
        for r in export:
            monday = date.fromordinal(date.fromisoformat(r["Report Refresh Date"]).toordinal() - 8).isoformat()
            used = "Y" if r["Last Activity Date"] else "N"
            if u.get((r["User Principal Name"], monday)) != (used, r["Active Days"]):
                mismatches += 1
            app_dates = [r[c] for c in r if c.endswith("Last Activity Date")
                         and c != "Last Activity Date" and r[c]]
            if used == "Y" and (not app_dates or max(app_dates) != r["Last Activity Date"]):
                mismatches += 1
        if mismatches:
            out.append(("copilot_usage_export.csv", f"{mismatches} rows disagree with usage_weekly.csv "
                                                    "(activity, active days or last activity date)"))

    # 2. Comments belong to real pulse responses with the same month, function and role.
    pulse = {r["response_id"]: r for r in v1.get("pulse_monthly.csv", [])}
    for c in t.get("pulse_comments.csv", []):
        p = pulse.get(c["response_id"])
        if p is None or (p["month"], p["function"], p["role_level"]) != (c["month"], c["function"], c["role_level"]):
            out.append(("pulse_comments.csv", f"{c['response_id']} does not match a pulse response"))

    # 3. Benefit claims: every logged benefit has exactly one claim, with the same hours.
    benefits = {r["benefit_id"]: r for r in v1.get("benefits_log.csv", [])}
    claims = {r["benefit_id"]: r for r in t.get("benefit_claims.csv", [])}
    for bid, b in benefits.items():
        c = claims.get(bid)
        if c is None:
            out.append(("benefit_claims.csv", f"{bid} in benefits_log.csv has no claim"))
            continue
        if c["claimed_hours"] != b["claimed_hours"] or c["use_case_id"] != b["use_case_id"] or c["period"] != b["period"]:
            out.append(("benefit_claims.csv", f"{bid}: hours, use case or period differ from benefits_log.csv"))
        if c["claim_status"] != "Logged":
            out.append(("benefit_claims.csv", f"{bid} is in benefits_log.csv so must be Logged"))
        if (b["baseline_verified"] == "Y") != (c["validation_status"] == "Validated"):
            out.append(("benefit_claims.csv", f"{bid}: validation_status disagrees with baseline_verified"))
    for bid, c in claims.items():
        if bid not in benefits and c["claim_status"] != "New - awaiting entry":
            out.append(("benefit_claims.csv", f"{bid} is not in benefits_log.csv so must be 'New - awaiting entry'"))
        if c["baseline_method"] == "None recorded" and c["validation_status"] == "Validated":
            out.append(("benefit_claims.csv", f"{bid}: validated with no baseline"))

    # 4. Licence costs: licences equal headcount; cost = licences x price x months.
    heads = Counter(r["function"] for r in staff.values())
    for r in t.get("licence_costs.csv", []):
        if int(r["licences"]) != heads.get(r["function"]):
            out.append(("licence_costs.csv", f"{r['quarter']} {r['function']}: licences differ from staff.csv"))
        cost = int(r["licences"]) * float(r["list_price_gbp_per_user_month"]) * int(r["months_in_quarter_licensed"])
        if f"{cost:.2f}" != r["quarter_cost_gbp"]:
            out.append(("licence_costs.csv", f"{r['quarter']} {r['function']}: cost does not add up"))

    # 5. Events refer to things that exist; summaries are short.
    known = ({r["use_case_id"] for r in v1.get("use_case_register.csv", [])}
             | {r["condition_id"] for r in v1.get("conditions.csv", [])}
             | {r["idea_id"] for r in v1.get("use_case_backlog.csv", [])}
             | {r["risk_id"] for r in v1.get("risks.csv", [])}
             | {r["submission_id"] for r in t.get("idea_submissions.csv", [])}
             | set(claims))
    for e in t.get("events.csv", []):
        if e["reference"] not in known:
            out.append(("events.csv", f"{e['event_id']} refers to unknown {e['reference']}"))
        if len(e["summary"]) > TEXT_LIMIT_EVENT:
            out.append(("events.csv", f"{e['event_id']} summary is over {TEXT_LIMIT_EVENT} characters"))
    subs = {r["submission_id"] for r in t.get("idea_submissions.csv", [])}
    for s in subs:
        if not any(e["reference"] == s and e["type"] == "new_idea" for e in t.get("events.csv", [])):
            out.append(("idea_submissions.csv", f"{s} has no new_idea event"))

    # 6. Vendor documents exist and belong to a known idea or submission.
    ideas = {r["idea_id"] for r in v1.get("use_case_backlog.csv", [])} | subs
    for r in t.get("vendor_terms/index.csv", []):
        if not (Path(project_dir) / "data_v2" / "vendor_terms" / r["file"]).exists():
            out.append(("vendor_terms/index.csv", f"{r['file']} is missing"))
        if r["item_ref"] not in ideas:
            out.append(("vendor_terms/index.csv", f"{r['doc_id']} refers to unknown {r['item_ref']}"))

    # 7. Past decisions: a valid fingerprint chain and fictional approvers only.
    path = Path(project_dir) / "data_v2" / "past_decisions.csv"
    if path.exists():
        ok, message = decision_log.verify_chain(path)
        if not ok:
            out.append(("past_decisions.csv", "fingerprint chain broken: " + message))
        names = set(config.get("approvers", {}).values())
        for r in t.get("past_decisions.csv", []):
            if r["approver"] not in names:
                out.append(("past_decisions.csv", f"{r['log_id']}: approver is not a fictional approver in config.json"))

    # 8. Open labels: every label points at an existing item.
    items = ({("comment", r["response_id"]) for r in t.get("pulse_comments.csv", [])}
             | {("ticket", r["ticket_id"]) for r in t.get("helpdesk_tickets.csv", [])}
             | {("champion_note", r["entry_id"]) for r in t.get("champion_log.csv", []) if r["note"]})
    labelled = Counter((r["source"], r["item_id"]) for r in t.get("text_labels_open.csv", []))
    for key in labelled:
        if key not in items:
            out.append(("text_labels_open.csv", f"label for unknown {key[0]} {key[1]}"))
    missing = [k for k in items if labelled.get(k, 0) != 1]
    if missing:
        out.append(("text_labels_open.csv", f"{len(missing)} text items do not have exactly one label, "
                                            f"for example {missing[0][0]} {missing[0][1]}"))

    # 9. Privacy and house style in every free-text field (spec 8.4; build rule 1).
    approver_names = [n for n in config.get("approvers", {}).values() if n != "Programme Lead"]
    for name, field in (("pulse_comments.csv", "comment"), ("helpdesk_tickets.csv", "description"),
                        ("champion_log.csv", "note"), ("events.csv", "summary")):
        for r in t.get(name, []):
            text = r[field]
            if STAFF_ID_IN_TEXT.search(text):
                out.append((name, f"a staff ID appears in free text: {text[:40]}"))
            if any(d in text for d in DASHES):
                out.append((name, f"an em or en dash appears in free text: {text[:40]}"))
            if any(n in text for n in approver_names):
                out.append((name, f"a person's name appears in free text: {text[:40]}"))
    for txt in sorted((Path(project_dir) / "data_v2" / "vendor_terms").glob("*.txt")):
        body = txt.read_text(encoding="utf-8")
        if any(d in body for d in DASHES):
            out.append(("vendor_terms/index.csv", f"{txt.name} contains an em or en dash"))
    return out
