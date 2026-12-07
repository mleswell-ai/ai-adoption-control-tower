"""Flags for the weekly plan (T37, contract section 5.1).

Deterministic functions and structured columns only. This module never reads
or returns a free-text column (comment, description, note, summary, title,
condition): of data_v2/benefit_claims.csv and data_v2/events.csv it uses the
id, week, type, reference and submitted_week columns only. A source that fails
is listed in "not_available" and its flags are empty; nothing is guessed.
Standard-library Python only.
"""

import csv
from pathlib import Path

from core import adoption, change, investigation, pack, pathway, value_risk
from core.runtime import PROJECT_DIR
from tools.investigator import MEASURES, Data

EVENT_TYPES = ("vendor_notice", "near_miss")


def _read(root, rel, columns):
    """Named columns only, so a free-text column is never carried further."""
    with (Path(root) / rel).open(encoding="utf-8-sig", newline="") as f:
        return [{c: (r.get(c) or "").strip() for c in columns} for r in csv.DictReader(f)]


def _register(root):
    rows = _read(root, "data/use_case_register.csv", ("use_case_id", "function"))
    return {r["use_case_id"]: r["function"] for r in rows}


def build_flags(project_dir=PROJECT_DIR, data_root=None):
    root = Path(data_root or project_dir)
    flags = {"week": None, "as_of": None, "adoption_target": None, "functions": [],
             "top_issue": None, "sentiment_shifts": [], "capability_gaps": [],
             "unverified_claims": [], "new_claims": [], "overdue_conditions": [],
             "risks": [], "events": [], "not_available": []}
    missing = flags["not_available"]

    def fail(source, error):
        missing.append({"source": source, "reason": str(error)[:200]})

    try:
        data = Data(root)
        flags["week"] = data.latest_week
        flags["as_of"] = data.as_of.isoformat()
    except Exception as e:
        fail("usage week", e)
        data = None

    report = None
    if data is not None:
        try:
            report = adoption.analyse(project_dir=root, as_of=data.as_of)
            target = report["settings"]["adoption_target"]
            flags["adoption_target"] = target
            groups = report["usage"]["groups"]
            for g in groups:
                rate = g.get("latest_rate_pct")
                flags["functions"].append({
                    "function": g["group"], "status": g["status"], "latest_rate_pct": rate,
                    "points_below_target": None if rate is None else round(target - rate, 1)})
            flags["top_issue"] = pack.top_issue(
                {"status": "ok", "data": {"adoption_target": target, "groups": groups}})
            for g in report["sentiment"].get("groups", []):
                for m in g.get("shifts_of_concern") or []:
                    if m in MEASURES:
                        flags["sentiment_shifts"].append({"function": g["group"], "measure": m})
        except Exception as e:
            fail("adoption", e)
            report = None
            flags.update({"functions": [], "top_issue": None, "sentiment_shifts": []})

    if report is not None:
        try:
            config = adoption.load_config(root)
            gap_points = change._settings(config)["capability_gap_points"]
            gaps = []
            for g in report["usage"]["groups"]:
                cap = pathway.capability(g["group"], None, root, config)
                if "status" in cap or cap.get("gap_to_rest_points") is None:
                    continue
                if cap["gap_to_rest_points"] <= -gap_points:
                    gaps.append({"function": g["group"],
                                 "gap_to_rest_points": cap["gap_to_rest_points"]})
            flags["capability_gaps"] = gaps
        except Exception as e:
            fail("capability", e)

    try:
        register = _register(root)
    except Exception as e:
        fail("use case register", e)
        register = {}

    try:
        v = value_risk.build_report(project_dir=root, check=False)
        flags["unverified_claims"] = [
            {"use_case": u["use_case_id"], "function": u["function"],
             "claimed_hours": u["claimed_hours"]} for u in v["benefits"]["unverified_claims"]]
        for grp in v["overdue_conditions"]:
            for c in grp["conditions"]:
                flags["overdue_conditions"].append({
                    "condition_id": c["condition_id"], "use_case": c["use_case_id"],
                    "function": register.get(c["use_case_id"], ""),
                    "days_overdue": c["days_overdue"]})
        for r in v["risks"]["at_or_above_threshold"]:
            flags["risks"].append({"risk_id": r["risk_id"], "use_case": r["use_case_id"],
                                   "function": register.get(r["use_case_id"], ""),
                                   "score": r["score"]})
    except Exception as e:
        fail("value and risk", e)

    try:
        rows = _read(root, "data_v2/benefit_claims.csv",
                     ("benefit_id", "use_case_id", "submitted_week"))
        flags["new_claims"] = [{"use_case": r["use_case_id"], "benefit_id": r["benefit_id"]}
                               for r in rows if r["submitted_week"] == str(flags["week"])]
    except Exception as e:
        fail("benefit claims", e)

    try:
        rows = _read(root, "data_v2/events.csv", ("event_id", "week_no", "type", "reference"))
        flags["events"] = [{"event_id": r["event_id"], "type": r["type"], "use_case": r["reference"]}
                           for r in rows
                           if r["week_no"] == str(flags["week"]) and r["type"] in EVENT_TYPES
                           and r["reference"] in register]
    except Exception as e:
        fail("events", e)
    return flags


def _unique(seq):
    seen, out = set(), []
    for x in seq:
        if x and x not in seen:
            seen.add(x)
            out.append(x)
    return out


def eligible_items(flags, *, project_dir=PROJECT_DIR, data_root=None):
    f = flags
    pairs = []
    status = {x["function"]: x["status"] for x in f.get("functions", [])}
    pairs += [("M1", {"function": n}) for n, s in status.items() if s in ("Stalling", "Watch")]
    pairs += [("M2", {"function": x["function"], "measure": x["measure"]})
              for x in f.get("sentiment_shifts", [])]
    pairs += [("M3", {"function": x["function"]}) for x in f.get("capability_gaps", [])]
    claim_ucs = [x["use_case"] for x in f.get("unverified_claims", [])] + \
                [x["use_case"] for x in f.get("new_claims", [])]
    pairs += [("M4", {"use_case": u}) for u in _unique(claim_ucs)]
    linked = [x for k in ("overdue_conditions", "risks", "events") for x in f.get(k, [])]
    pairs += [("M5", {"use_case": u}) for u in _unique(x["use_case"] for x in linked)]
    pairs += [("M5", {"function": n}) for n in _unique(x.get("function") for x in linked)]
    pairs += [("M6", {"function": n}) for n, s in status.items() if s == "Leading"]

    out, seen = [], set()
    for menu_id, slots in pairs:          # appended in menu order M1 to M6
        key = (menu_id, tuple(sorted(slots.items())))
        if key in seen:
            continue
        seen.add(key)
        try:
            q = investigation.build_question(menu_id, slots, project_dir=project_dir,
                                             data_root=data_root)
        except investigation.QuestionError:
            continue
        out.append({"menu_id": menu_id, "slots": q["slots"], "question": q["question"]})
    return out
