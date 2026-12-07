"""
load_data.py - checks every data file against data-dictionary.md (T08).

Run from the project folder:
    python load_data.py

For each file it prints PASS or FAIL, with up to five problems per failing
file. It checks:
  - the column names, in order, and that this checker's list of columns
    matches the tables in data-dictionary.md, so the two cannot drift apart;
  - types: whole numbers, real dates, months and UTC times, and ranges;
  - required fields and allowed values;
  - unique IDs, and that every reference points to a row that exists;
  - the extra rules written in the dictionary (for example, active_days is
    0 when used_ai is N, and passed is Y only if score >= the pass mark);
  - config.json keys, and that every approver role has a named approver;
  - approval rows follow the approval rules in design spec Sections 6 and 7;
  - the Decision Log's rules and its fingerprint chain;
  - from T09: every triaged register entry has its confirmed answers stored,
    re-running the rules on those answers gives the same tier and rules, and
    no use case is Approved without the approvals its tier needs.

Files that later tasks create (routing.csv in T13, rules/rules.json in T07)
are listed as "not created yet" rather than failed.

Exit code: 0 if every file present passes, 1 otherwise.
Standard-library Python only.
"""

import csv
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

from core.schema import (as_of_week, BASE_TIERS, CONFIG_KEYS, DATE, FUNCTION_LEADS, LATER_FILES,
                         LEGACY_ROUTES, MONTH, REQUIRED_APPROVER_ROLES, SCHEMA,
                         SPECIAL_RULE_IDS, column_names)
from core import decision_log
from core import data_v2_check

PROJECT_DIR = Path(__file__).resolve().parent
MAX_SHOWN = 5
FIRST_WEEK = date(2026, 6, 1)          # Monday of week 1 (data-dictionary.md)

# Who may approve each approval type (design spec, Section 6). A function
# lead's approval passes to the programme lead if the lead proposed the item.
APPROVER_ROLES_FOR = {
    "A1": set(FUNCTION_LEADS) | {"Programme lead"},
    "A2": {"Data Protection Officer"},
    "A3": {"Programme lead"},
    "A4": set(FUNCTION_LEADS),
    "A5": {"Programme lead"},
    "A6": set(FUNCTION_LEADS) | {"Programme lead", "Programme sponsor"},
    "A7": set(FUNCTION_LEADS) | {"Programme lead", "Data Protection Officer"},
    "A8": {"Programme lead", "Programme sponsor", "Data Protection Officer"},
}


# ---------------------------------------------------------------------------
# Reading files
# ---------------------------------------------------------------------------

def dictionary_columns(path):
    """Return {file name: [column names]} from the tables in data-dictionary.md."""
    tables, current = {}, None
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        heading = re.match(r"##\s+([\w.]+\.(?:csv|json))", line)
        if heading:
            current = heading.group(1)
            tables[current] = []
            continue
        if line.startswith("#"):
            current = None
            continue
        if current and line.startswith("|"):
            first = line.strip("|").split("|")[0].strip().replace("\\_", "_")
            if first and first not in ("Column", "Key") and not set(first) <= set("-: "):
                tables[current].append(first)
    return tables


def read_csv(path):
    """Return (header, rows, problem). problem is None if the file was read.

    utf-8-sig accepts files saved by Excel as "CSV UTF-8", which start with a
    hidden byte-order mark."""
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            return reader.fieldnames or [], list(reader), None
    except UnicodeDecodeError:
        return [], [], "not UTF-8: in Excel, save it as 'CSV UTF-8 (Comma delimited)'"
    except csv.Error as e:
        return [], [], f"cannot be read as CSV: {e}"


# ---------------------------------------------------------------------------
# Checking one value
# ---------------------------------------------------------------------------

def valid_date(text):
    """The date, if text is a real date written YYYY-MM-DD; otherwise None."""
    if not re.fullmatch(DATE, str(text)):
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def check_value(value, spec, allowed_sets):
    """Return a problem description, or None if the value is fine."""
    if value == "":
        return None if spec.get("blank") else "is blank but required"
    kind = spec["type"]
    if kind == "int":
        if not re.fullmatch(r"-?[0-9]+", value):
            return f"'{value}' is not a whole number"
        number = int(value)
        if "min" in spec and number < spec["min"]:
            return f"{number} is below {spec['min']}"
        top = allowed_sets.get("AS_OF_WEEK", 26) if spec.get("max") == "AS_OF_WEEK" else spec.get("max")
        if top is not None and number > top:
            return f"{number} is above {top}"
    elif kind == "date" and valid_date(value) is None:
        return f"'{value}' is not a real date (YYYY-MM-DD)"
    elif kind == "month" and (not re.fullmatch(MONTH, value) or not 1 <= int(value[5:]) <= 12):
        return f"'{value}' is not a month (YYYY-MM)"
    elif kind == "timestamp" and not decision_log.is_utc_timestamp(value):
        return f"'{value}' is not a real UTC time (YYYY-MM-DDTHH:MM:SSZ)"
    if "pattern" in spec and not re.fullmatch(spec["pattern"], value):
        return f"'{value}' does not match the required format"
    allowed = spec.get("allowed")
    if allowed is not None:
        if isinstance(allowed, str):              # a set worked out at run time
            allowed = allowed_sets[allowed]
        parts = value.split(spec["multi"]) if "multi" in spec else [value]
        bad = [p for p in parts if p not in allowed]
        if bad:
            return f"'{', '.join(bad)}' is not an allowed value"
    return None


# ---------------------------------------------------------------------------
# Rules from the dictionary and spec that involve more than one column
# ---------------------------------------------------------------------------

def extra_rules(name, rows, config, lookups):
    problems = []
    pass_mark = config.get("capability_pass_mark", 70)
    approvers = config.get("approvers", {})
    staff_function = lookups.get("staff_function", {})

    for n, r in enumerate(rows, start=2):           # line 1 is the header
        at = f"line {n}"
        if name == "staff.csv":
            if re.fullmatch(r"S[0-9]{4}", r["staff_id"]) and not 1 <= int(r["staff_id"][1:]) <= 1500:
                problems.append(f"{at}: staff_id must be S0001 to S1500")
        elif name == "usage_weekly.csv":
            if r["used_ai"] == "N" and r["active_days"] != "0":
                problems.append(f"{at}: active_days must be 0 when used_ai is N")
            if r["used_ai"] == "Y" and r["active_days"] == "0":
                problems.append(f"{at}: active_days is 0 but used_ai is Y")
            start, week = valid_date(r["week_start"]), r["week_no"]
            if start and re.fullmatch(r"[0-9]+", week):
                expected = FIRST_WEEK + timedelta(weeks=int(week) - 1)
                if start != expected:
                    problems.append(f"{at}: week {week} should start {expected}")
        elif name == "capability_results.csv":
            if re.fullmatch(r"[0-9]+", r["score"]):
                should_pass = "Y" if int(r["score"]) >= pass_mark else "N"
                if r["passed"] != should_pass:
                    problems.append(f"{at}: passed should be {should_pass} "
                                    f"for score {r['score']} (pass mark {pass_mark})")
            known = staff_function.get(r["staff_id"])
            if known and r["function"] != known:
                problems.append(f"{at}: function is {r['function']} but staff.csv says {known}")
        elif name == "use_case_register.csv":
            if r["status"] == "Approved" and not (r["approved_by"] and r["approved_date"]):
                problems.append(f"{at}: an Approved use case needs approved_by and approved_date")
            if r["owner_role"] != f"{r['function']} lead":
                problems.append(f"{at}: owner_role should be '{r['function']} lead'")
            if not r["review_date"] and r["tier"] != "Not permitted":
                problems.append(f"{at}: review_date is required (only Not permitted ideas have none)")
            if r["tier"] == "Not permitted" and r["status"] == "Approved":
                problems.append(f"{at}: a Not permitted idea cannot be Approved")
        elif name == "conditions.csv":
            if r["status"] == "Done" and not (r["closed_by"] and r["closed_date"]):
                problems.append(f"{at}: a Done condition needs closed_by and closed_date")
            if r["status"] == "Open" and (r["closed_by"] or r["closed_date"]):
                problems.append(f"{at}: an Open condition should not have closed_by or closed_date")
        elif name == "benefits_log.csv":
            if r["baseline_verified"] == "Y":
                missing = [c for c in ("baseline_id", "verified_by_owner", "verified_by_lead") if not r[c]]
                if missing:
                    problems.append(f"{at}: a verified baseline needs {', '.join(missing)}")
            numbers = [r[c] for c in ("claimed_hours", "checking_hours", "rework_hours")]
            if all(re.fullmatch(r"[0-9]+", x) for x in numbers):
                claimed, checking, rework = map(int, numbers)
                if checking + rework > claimed:
                    problems.append(f"{at}: checking plus rework hours exceed claimed hours")
        elif name == "approvals.csv":
            role, kind = r["approver_role"], r["approval_type"]
            if role in approvers and r["approver_name"] != approvers[role]:
                problems.append(f"{at}: approver_name should be {approvers[role]} for {role}")
            if kind in APPROVER_ROLES_FOR and role not in APPROVER_ROLES_FOR[kind]:
                problems.append(f"{at}: {role} cannot approve {kind}")
            if r["requested_by"] and r["requested_by"] == r["approver_name"]:
                problems.append(f"{at}: the person who raised a request cannot approve it")
            if r["status"] == "Pending" and (r["decided_at"] or r["reason"]):
                problems.append(f"{at}: a Pending approval should not have decided_at or reason")
            if r["status"] in ("Approved", "Rejected"):
                if not (r["decided_at"] and r["reason"]):
                    problems.append(f"{at}: a decided approval needs decided_at and reason")
                elif r["decided_at"] < r["created"]:      # same format, so text order is time order
                    problems.append(f"{at}: decided_at is before created")
    if name == "intake_answers.csv":
        problems.extend(triage_cross_checks(rows, lookups))
    if name == "approvals.csv":
        problems.extend(plan_cross_checks(rows, lookups))
        problems.extend(pack_cross_checks(rows, lookups))
    if name == "routing.csv":
        problems.extend(routing_checks(lookups))
    return problems


def pack_cross_checks(approval_rows, lookups):
    """T13 checks on steering packs (A5): the frozen pack exists and still
    matches the fingerprint in the Decision Log, and every decided A5 has a
    Decision row."""
    packs = [a for a in approval_rows if a["approval_type"] == "A5"]
    if not packs:
        return []
    from core import pack
    try:
        log = decision_log.read_log(Path(lookups["data_dir"]) / "decision_log.csv")
    except decision_log.LogError:
        return []
    decided_in_log = {r["item_ref"] for r in log if r["entry_type"] == "Decision"}
    problems = []
    for a in packs:
        fp, _ = pack._submission_row(a["item_ref"], lookups["project_dir"])
        path = Path(lookups["project_dir"]) / a["item_file"]
        if fp is None:
            problems.append(f"{a['approval_id']}: no submission row for {a['item_ref']} in the log")
        elif not path.exists() or pack.file_fingerprint(path) != fp:
            problems.append(f"{a['approval_id']}: {a['item_file']} is missing or has changed "
                            "since it was submitted")
        if a["status"] in ("Approved", "Rejected") and a["approval_id"] not in decided_in_log:
            problems.append(f"{a['approval_id']}: decided but no Decision row in the log")
    return problems


def routing_checks(lookups):
    """T13: the routing table loads (known handlers only, row R0 kept)."""
    from core import router
    try:
        router.load_table(lookups["project_dir"])
    except router.RoutingError as e:
        return [str(e)]
    return []


def plan_cross_checks(approval_rows, lookups):
    """T11 checks on intervention plans (A3 and A4):
    1. the frozen plan file exists and still matches the fingerprint recorded
       in the hash-chained Decision Log when it was submitted;
    2. an A4 exists only where the plan's A3 was approved;
    3. every decided A3 or A4 has a Decision row in the log."""
    problems = []
    plans = [a for a in approval_rows if a["approval_type"] in ("A3", "A4")]
    if not plans:
        return problems
    from core import change
    try:
        log = decision_log.read_log(Path(lookups["data_dir"]) / "decision_log.csv")
    except decision_log.LogError:
        return problems                             # reported by the decision_log.csv check
    decided_in_log = {r["item_ref"] for r in log if r["entry_type"] == "Decision"}
    for a in plans:
        issues, _ = change.plan_problems(a, log, lookups["project_dir"])
        problems.extend(f"{a['approval_id']}: {i}" for i in issues)
        if a["approval_type"] == "A4" and not any(
                b["approval_type"] == "A3" and b["item_ref"] == a["item_ref"]
                and b["status"] == "Approved" for b in plans):
            problems.append(f"{a['approval_id']}: A4 without an approved A3 for {a['item_ref']}")
        if a["status"] in ("Approved", "Rejected") and a["approval_id"] not in decided_in_log:
            problems.append(f"{a['approval_id']}: decided but no Decision row in the log")
    return problems


def triage_cross_checks(answer_rows, lookups):
    """T09 checks across the register, stored answers and approvals:
    1. every register entry made by the rules (not LEGACY) has stored answers;
    2. re-running the rules on the stored answers, on the triage date, gives
       the tier and rules recorded in the register (same rules version only);
    3. an Approved entry has an approved A1, and a Red one an approved A2;
    4. the tier and answers fingerprint in the original triage log row still
       match the register and the stored answers (catches a matched pair of
       hand edits, because the log row is hash-chained);
    5. statuses agree: a Proposed entry has exactly one pending approval, a
       Rejected one has a rejected approval, and every decided approval has
       a Decision row in the log (catches a command stopped part-way)."""
    problems = []
    rows = lookups.get("rows", {})
    register = rows.get("use_case_register.csv", [])
    approvals = rows.get("approvals.csv", [])
    by_uc = {r["use_case_id"]: r for r in answer_rows}
    from core import approvals as approvals_mod
    try:
        log = decision_log.read_log(Path(lookups["data_dir"]) / "decision_log.csv")
    except decision_log.LogError:
        log = []                                     # reported by the decision_log.csv check
    decided_in_log = {r["item_ref"] for r in log if r["entry_type"] == "Decision"}
    rules = None
    rules_path = Path(lookups["project_dir"]) / "rules" / "rules.json"
    if rules_path.exists():
        try:
            from core.triage import apply_rules, load_rules
            rules = load_rules(rules_path)
        except Exception as e:                       # report, do not crash the checker
            problems.append(f"rules could not be loaded for the re-run check: {e}")
    for reg in register:
        uc = reg["use_case_id"]
        if reg["rules_fired"] == "LEGACY":
            continue
        stored = by_uc.get(uc)
        if stored is None:
            problems.append(f"{uc}: in the register but its confirmed answers are not stored")
            continue
        if rules and stored["rules_version"] == rules["version"]:
            idea = {k: stored[k] for k in rules["inputs"] if k in stored}
            idea["data_types"] = [v.strip() for v in stored["data_types"].split(";") if v.strip()]
            try:
                again = apply_rules(idea, rules, stored["triage_date"])
                if (again["tier"], again["register_entry"]["rules_fired"]) != (reg["tier"], reg["rules_fired"]):
                    problems.append(f"{uc}: register says {reg['tier']} ({reg['rules_fired']}) but the "
                                    f"stored answers give {again['tier']} ({again['register_entry']['rules_fired']})")
            except Exception as e:
                problems.append(f"{uc}: stored answers cannot be re-run: {e}")
        logged_tier, logged_fp = approvals_mod.triage_log_row(log, uc)
        if logged_tier is None:
            problems.append(f"{uc}: no triage Recommendation row in the Decision Log")
        elif logged_tier != reg["tier"] or logged_fp != approvals_mod.answers_fingerprint(stored):
            problems.append(f"{uc}: register or stored answers differ from the triage row in the Decision Log")
        mine = [a for a in approvals if a["item_ref"] == uc]
        waiting = [a for a in mine if a["status"] == "Pending"]
        if reg["status"] == "Proposed" and len(waiting) != 1:
            problems.append(f"{uc}: Proposed but has {len(waiting)} pending approvals (expected 1)")
        if reg["status"] in ("Approved", "Rejected") and waiting:
            problems.append(f"{uc}: {reg['status']} but still has a pending approval")
        if reg["status"] == "Rejected" and not any(a["status"] == "Rejected" for a in mine):
            problems.append(f"{uc}: Rejected without a rejected approval")
        for a in mine:
            if a["status"] in ("Approved", "Rejected") and a["approval_id"] not in decided_in_log:
                problems.append(f"{a['approval_id']}: decided but no Decision row in the log")
        if reg["status"] == "Approved":
            done = {a["approval_type"] for a in approvals
                    if a["item_ref"] == uc and a["status"] == "Approved"}
            needed = {"A1", "A2"} if reg["tier"] == "Red" else {"A1"}
            if not needed <= done:
                problems.append(f"{uc}: Approved without approval {', '.join(sorted(needed - done))}")
    return problems


# ---------------------------------------------------------------------------
# Checking one file
# ---------------------------------------------------------------------------

def check_csv(name, header, rows, dictionary, allowed_sets, key_values, config, lookups):
    spec = SCHEMA[name]
    expected = column_names(name)
    problems = []

    if dictionary.get(name) != expected:
        problems.append(f"data-dictionary.md lists columns {dictionary.get(name)}, "
                        f"but this checker expects {expected} - update one to match the other")
    if header != expected:
        problems.append(f"columns are {header}, expected {expected}")
        return problems

    if "rows" in spec and len(rows) != spec["rows"]:
        problems.append(f"{len(rows)} rows, the dictionary says {spec['rows']}")
    if "rows_per_week" in spec:
        want = spec["rows_per_week"] * allowed_sets.get("AS_OF_WEEK", 26)
        if len(rows) != want:
            problems.append(f"{len(rows)} rows, the dictionary says {want} "
                            f"({spec['rows_per_week']} a week to the as-of week)")
    if "min_rows" in spec and len(rows) < spec["min_rows"]:
        problems.append(f"{len(rows)} rows, the dictionary says at least {spec['min_rows']}")

    key = spec["key"]
    seen, good_rows = set(), []
    for n, row in enumerate(rows, start=2):
        if None in row or any(v is None for v in row.values()):
            problems.append(f"line {n}: wrong number of values")
            continue
        good_rows.append(row)
        for column, col_spec in spec["columns"]:
            issue = check_value(row[column], col_spec, allowed_sets)
            if issue:
                problems.append(f"line {n}, {column}: {issue}")
            ref = col_spec.get("ref")
            if ref and row[column] and row[column] not in key_values.get(ref, set()):
                problems.append(f"line {n}, {column}: '{row[column]}' not found in {ref[0]}")
        if name == "use_case_register.csv" and allowed_sets.get("RULE_IDS") and row["rules_fired"]:
            unknown = [x for x in row["rules_fired"].split("; ") if x not in allowed_sets["RULE_IDS"]]
            if unknown:
                problems.append(f"line {n}, rules_fired: {', '.join(unknown)} not found in rules/rules.json")
        k = tuple(row[c] for c in key) if isinstance(key, tuple) else row[key]
        if k in seen:
            problems.append(f"line {n}: duplicate {key} {k}")
        seen.add(k)

    problems.extend(extra_rules(name, good_rows, config, lookups))
    if name == "decision_log.csv":
        ok, message = decision_log.verify_chain(Path(lookups["data_dir"]) / name)
        if not ok:
            problems.append("fingerprint chain broken: " + message)
        names = set(config.get("approvers", {}).values())
        earlier = set()
        for n, row in enumerate(good_rows, start=2):
            for issue in decision_log.check_entry(row, earlier, names):
                problems.append(f"line {n}: {issue}")
            earlier.add(row["log_id"])
    return problems


def check_config(path):
    """Return (problems, config). config is {} if the file cannot be used."""
    try:
        with open(path, encoding="utf-8-sig") as f:
            config = json.load(f)
    except (OSError, ValueError) as e:
        return [f"cannot be read as JSON: {e}"], {}
    if not isinstance(config, dict):
        return ["must be a JSON object of keys and values"], {}
    problems = []
    missing = [k for k in CONFIG_KEYS if k not in config]
    if missing:
        problems.append(f"missing keys: {', '.join(missing)}")
    approvers = config.get("approvers")
    if not isinstance(approvers, dict):
        problems.append("approvers must map each role to a name")
        config["approvers"] = {}
    else:
        absent = [r for r in REQUIRED_APPROVER_ROLES if not approvers.get(r)]
        if absent:
            problems.append(f"no named approver for: {', '.join(absent)}")
    if valid_date(str(config.get("as_of_date", ""))) is None:
        problems.append("as_of_date is not a date (YYYY-MM-DD)")
    if config.get("pathway_bands") is not None:          # T11
        from core import pathway
        try:
            pathway.load_bands(config)
        except pathway.PathwayError as e:
            problems.append(str(e))
    mark = config.get("capability_pass_mark")
    if isinstance(mark, bool) or not isinstance(mark, int):
        problems.append("capability_pass_mark must be a whole number")
        config["capability_pass_mark"] = 70
    return problems, config


def from_rules(path):
    """Routes, tier names and rule IDs defined in rules/rules.json (T07).

    Read defensively: T07 owns this file's layout, so anything missing is
    simply not added rather than treated as an error here.
    """
    with open(path, encoding="utf-8-sig") as f:
        data = json.load(f)
    routes = routes_in(data)
    tiers, rule_ids = set(), set()
    if isinstance(data, dict):
        tiers = {t["name"] for t in data.get("tiers", []) if isinstance(t, dict) and "name" in t}
        rule_ids = {r["id"] for r in data.get("rules", []) if isinstance(r, dict) and "id" in r}
        combine = data.get("combine")
        if isinstance(combine, dict) and "id" in combine:
            rule_ids.add(combine["id"])
    return routes, tiers, rule_ids


def routes_in(data):
    """Every 'route' text found anywhere in the rules file."""
    found = set()

    def walk(node):
        if isinstance(node, dict):
            for k, v in node.items():
                if k == "route" and isinstance(v, str):
                    found.add(v)
                else:
                    walk(v)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(data)
    return found


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def run(project_dir=PROJECT_DIR, out=print):
    project_dir = Path(project_dir)
    data_dir = project_dir / "data"
    results = []                                     # (name, status, detail, problems)

    dict_path = project_dir / "data-dictionary.md"
    try:
        dictionary = dictionary_columns(dict_path)
    except (OSError, UnicodeDecodeError) as e:
        dictionary = {}
        results.append(("data-dictionary.md", "FAIL", "", [f"cannot be read: {e}"]))

    cfg_problems, config = check_config(data_dir / "config.json")
    results.append(("config.json", "FAIL" if cfg_problems else "PASS", "", cfg_problems))

    allowed_sets = {
        "ROUTES": set(LEGACY_ROUTES),
        "APPROVER_ROLES": set(config.get("approvers", {})),
        "TIERS": set(BASE_TIERS),
        "RULE_IDS": None,                      # None = rules.json not created yet
        "AS_OF_WEEK": as_of_week(config),      # T41 F2: week limits follow config as_of_date
    }
    rules_path = project_dir / "rules" / "rules.json"
    if rules_path.exists():
        try:
            routes, tiers, rule_ids = from_rules(rules_path)
            allowed_sets["ROUTES"] |= routes
            allowed_sets["TIERS"] |= tiers
            if rule_ids:
                allowed_sets["RULE_IDS"] = rule_ids | set(SPECIAL_RULE_IDS)
            results.append(("rules/rules.json", "PASS", "valid JSON (contents tested in T07)", []))
        except (OSError, ValueError) as e:
            results.append(("rules/rules.json", "FAIL", "", [f"cannot be read as JSON: {e}"]))

    # SCHEMA lists files in an order that lets references be looked up.
    key_values, lookups = {}, {"data_dir": data_dir, "project_dir": project_dir, "rows": {}}
    for name in SCHEMA:
        path = data_dir / name
        if not path.exists():
            results.append((name, "FAIL", "", ["file is missing"]))
            continue
        header, rows, read_problem = read_csv(path)
        if read_problem:
            results.append((name, "FAIL", "", [read_problem]))
            continue
        problems = check_csv(name, header, rows, dictionary, allowed_sets,
                             key_values, config, lookups)
        for column, _ in SCHEMA[name]["columns"]:
            key_values[(name, column)] = {r.get(column) for r in rows}
        lookups["rows"][name] = rows
        if name == "staff.csv":
            lookups["staff_function"] = {r.get("staff_id"): r.get("function") for r in rows}
        results.append((name, "FAIL" if problems else "PASS", f"{len(rows)} rows", problems))

    # T32: version 2 files in data_v2/ (skipped when the folder does not exist).
    results.extend(data_v2_check.check_all(project_dir, check_value, key_values,
                                           lookups["rows"], config))

    for name, task in LATER_FILES.items():
        if not (project_dir / (name if "/" in name else "data/" + name)).exists():
            results.append((name, "LATER", f"not created yet (made in {task})", []))

    failed = 0
    out("Checking Fictional Services data against data-dictionary.md\n")
    for name, status, detail, problems in results:
        out(f"  {status:<5} {name:<26} {detail}")
        for p in problems[:MAX_SHOWN]:
            out(f"          - {p}")
        if len(problems) > MAX_SHOWN:
            out(f"          ... and {len(problems) - MAX_SHOWN} more")
        failed += status == "FAIL"
    checked = sum(1 for r in results if r[1] in ("PASS", "FAIL"))
    out(f"\n{checked - failed} of {checked} files PASS"
        + ("" if not failed else f", {failed} FAIL"))
    return failed == 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(errors="replace")    # never crash on unusual characters
    except AttributeError:
        pass
    sys.exit(0 if run() else 1)
