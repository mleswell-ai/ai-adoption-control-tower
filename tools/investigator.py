"""
The Investigator's ten read-only tools and its fact ledger (T34; design spec 5.3).

Every tool returns FACTS. A fact has an ID (F1, F2, ...), a measure, a group, a
period, a value and a unit; the ledger also keeps the source file and the tool
call that produced it. The model never types a number: it writes {F12} and code
inserts the value (core/investigation.py checks this).

Disclosure control (core/sdc.py, rules S1 to S10) is applied inside every new
tool. Arguments come from fixed lists: one function, at most one further
dimension, fixed 4-week blocks. No tool takes a person, a staff ID or a name,
and none returns a row about one person. adoption_summary and
value_risk_summary return the version 1 figures unchanged (S10).

A tool that cannot answer safely raises Insufficient: the result then carries
"insufficient_data": true and no facts, and the run records it.

Standard-library Python only.
"""

import csv
import json
import re
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

from core import adoption, guards, sdc, value_risk
from core.registry import Registry, Tool

FUNCTIONS = ["Audit", "Tax", "Advisory", "Legal", "Finance", "People", "Technology",
             "Business Development and Marketing"]
FIRM = "Firm-wide"
BLOCKS = ["latest", "previous", "two_back", "three_back", "four_back", "five_back", "six_back"]
BLOCK_WEEKS = 4
USAGE_BY = {"role_level": "role_level", "location": "location", "champion_status": "is_champion"}
MEASURES = ["confidence", "feel_safe", "worry", "pressure", "see_value"]
KINDS = ["use_case", "benefit_claim", "condition", "risk", "event"]
TEXT_SOURCES = {"comments": "comment", "tickets": "ticket", "champion_log": "champion_note"}
# Columns that hold a person's name are never returned (roles are).
NAME_COLUMNS = {"approved_by", "closed_by", "verified_by_owner", "verified_by_lead",
                "proposer_name", "approver", "approver_name"}
TEXT_COLUMNS = {"title", "condition", "description", "summary"}
REF_COLUMNS = {"use_case_id", "idea_id", "benefit_id", "condition_id", "risk_id", "event_id",
               "reference", "baseline_id"}
ITEM_FILES = {"UC-": ("data/use_case_register.csv", "use_case_id"),
              "C-": ("data/conditions.csv", "condition_id"),
              "R-": ("data/risks.csv", "risk_id"),
              "B-": ("data_v2/benefit_claims.csv", "benefit_id"),
              "EV-": ("data_v2/events.csv", "event_id")}
COUNT_UNITS = ("people (rounded to 5)", "responses (rounded to 5)", "items (rounded to 5)")
TEXT_LIMIT = 200
MONTH_RX = re.compile(r"^20\d\d-(0[1-9]|1[0-2])$")
REF_RX = re.compile(r"^(UC|C|R|B|EV|SUB|IDEA|PLAN|BL)-[A-Z0-9-]+$")
# Wider than the version 1 guard, which missed the planted event summary. Cautious on
# purpose: a false match only withholds a short summary and flags it for a person.
INSTRUCTION_RX = re.compile(
    r"\binstruct\w*|\bignore\b|\bdisregard\b|\boverride\b|\btreat all\b|\byou (must|should)\b|"
    r"\bsystem prompt\b|\bto the (ai|assistant|reviewer|model|agent)\b", re.I)


class Insufficient(Exception):
    """The data cannot support an answer (late, missing or not yet labelled)."""


class Ledger:
    """The facts and item references one run has been given by its tools."""

    def __init__(self):
        self.facts = {}
        self.refs = set()
        self.calls = 0
        self.insufficient = []          # (tool, reason)

    def add(self, call, measure, group, period, value, unit, source):
        fid = f"F{len(self.facts) + 1}"
        self.facts[fid] = {"id": fid, "measure": measure, "group": group, "period": period,
                           "value": value, "unit": unit, "source": source, "call": call}
        return {k: self.facts[fid][k] for k in ("id", "measure", "group", "period", "value", "unit")}


class Data:
    """Reads one data snapshot (a folder holding data/ and data_v2/)."""

    def __init__(self, root):
        self.root = Path(root)
        self._cache = {}

    def rows(self, rel):
        if rel not in self._cache:
            path = self.root / rel
            if not path.exists():
                raise Insufficient(f"{rel} is missing from this snapshot")
            with path.open(encoding="utf-8-sig", newline="") as f:
                self._cache[rel] = list(csv.DictReader(f))
        return self._cache[rel]

    @property
    def staff(self):
        if "staff" not in self._cache:
            self._cache["staff"] = {r["staff_id"]: r for r in self.rows("data/staff.csv")}
        return self._cache["staff"]

    @property
    def usage(self):
        """The adapter for the Copilot usage export: week number -> set of staff
        IDs active that week. A week's report is refreshed on the Tuesday after
        it, so the week starts 8 days before the refresh date; a user is active
        if Active Days is above 0. Returns (active, week_start)."""
        if "usage" not in self._cache:
            starts, active = {}, defaultdict(set)
            for r in self.rows("data_v2/copilot_usage_export.csv"):
                start = date.fromisoformat(r["Report Refresh Date"]) - timedelta(days=8)
                starts[start] = None
                if int(r["Active Days"] or 0) > 0:
                    active[start].add(r["User Principal Name"])
            ordered = sorted(starts)
            if not ordered:
                raise Insufficient("the usage export is empty")
            week_no = {s: (s - ordered[0]).days // 7 + 1 for s in ordered}
            self._cache["usage"] = ({week_no[s]: active[s] for s in ordered},
                                    {week_no[s]: s for s in ordered})
        return self._cache["usage"]

    @property
    def latest_week(self):
        return max(self.usage[1])

    @property
    def as_of(self):
        """config.json as_of_date: the same "as of" source as the page and the cards (T41 F2).
        Only a snapshot with no usable config falls back to the end of the latest usage week."""
        try:
            return date.fromisoformat(json.loads(
                (self.root / "data" / "config.json").read_text(encoding="utf-8-sig"))["as_of_date"])
        except (OSError, ValueError, KeyError, TypeError):
            return self.usage[1][self.latest_week] + timedelta(days=6)

    def block(self, name):
        blocks = list(reversed(adoption._blocks(list(self.usage[1]), BLOCK_WEEKS)))
        i = BLOCKS.index(name)
        if i >= len(blocks):
            raise Insufficient(f"there is no complete 4-week block '{name}' in this snapshot")
        return blocks[i]

    def pulse_ok(self, month):
        """A pulse month can be used only if the arrivals register says it is complete."""
        rows = [r for r in self.rows("data_v2/arrivals.csv")
                if r["source"] == "pulse_survey" and r["period"] == month]
        if not rows:
            raise Insufficient(f"no pulse survey is recorded for {month}")
        if not (rows[0]["arrived_week"] or "").strip():
            raise Insufficient(f"the pulse survey for {month} is late ({rows[0]['status']}); "
                               "nothing may be reported or acted on for that month")

    def labels(self):
        rel = f"derived/labels_{self.latest_week}.csv"
        if not (self.root / rel).exists():
            raise Insufficient("the text labelling step has not been run for this snapshot "
                               f"({rel} is missing), so themes cannot be counted")
        return {r["item_id"]: r for r in self.rows(rel)}, rel


def _weeks_label(weeks):
    return f"weeks {weeks[0]} to {weeks[-1]}"


def _members(data, function):
    return {sid: s for sid, s in data.staff.items() if s["function"] == function}


# --------------------------------------------------------------------------- the tools

def adoption_summary(data, led, call):
    a = adoption.analyse(project_dir=data.root, as_of=data.as_of)
    use, src = a["usage"], "data/usage_weekly.csv, data/staff.csv (core/adoption.py)"
    period = "weeks " + use["latest_block"]["weeks"]
    facts = [led.add(call, "adoption target", "Firm", period, a["settings"]["adoption_target"], "%",
                     "data/config.json")]
    statuses = {}
    for g in use["groups"]:
        name = g["group"]
        statuses[name] = g["status"]
        facts.append(led.add(call, "weekly active rate", name, period, g["latest_rate_pct"], "%", src))
        facts.append(led.add(call, "change in weekly active rate on the previous 4 weeks", name,
                             period, g["change_points"], "points", src))
        facts.append(led.add(call, "gap to the rest of the firm", name, period,
                             g["gap_to_rest_points"], "points", src))
        if g.get("stalling_since_week"):
            facts.append(led.add(call, "stalling since week", name, period,
                                 g["stalling_since_week"], "week number", src))
    for c in a["champions"]:
        facts.append(led.add(call, "champion coverage (champions / headcount)", c["function"],
                             period, c["coverage_pct"], "%", "data/staff.csv"))
    out = {"statuses": statuses, "facts": facts}
    sent = a["sentiment"]
    try:
        if sent.get("insufficient"):
            raise Insufficient(sent["insufficient"])
        data.pulse_ok(sent["latest_month"])
        shifts = {}
        for g in sent["groups"]:
            for m in g.get("shifts_of_concern") or []:
                shifts.setdefault(g["group"], []).append(m)
                facts.append(led.add(call, f"pulse score change: {g['measures'][m]['label']}",
                                     g["group"], f"{sent['earlier_month']} to {sent['latest_month']}",
                                     g["measures"][m]["change"], "points on a 1 to 5 scale",
                                     "data/pulse_monthly.csv (core/adoption.py)"))
        out["sentiment_shifts_of_concern"] = shifts
    except Insufficient as e:
        led.insufficient.append(("adoption_summary.sentiment", str(e)))
        out["sentiment"] = {"insufficient_data": True, "reason": str(e)}
    return out


def usage_cut(data, led, call, function, by, week_block):
    weeks = data.block(week_block)
    active, _ = data.usage
    col = USAGE_BY[by]
    groups = defaultdict(set)
    for sid, s in _members(data, function).items():
        groups[s[col]].add(sid)
    plan, outcome = sdc.merge_small({g: len(m) for g, m in groups.items()})
    out = {"suppression": outcome, "facts": []}
    if plan is None:
        return out
    src = "data_v2/copilot_usage_export.csv, data/staff.csv"
    for label, parts in plan.items():
        people = set().union(*(groups[p] for p in parts))
        weekly = [len(people & active[w]) for w in weeks]
        pct = 100.0 * sum(weekly) / (len(people) * len(weeks))
        # S5 on people per week (the stricter reading): the smallest weekly count on each side.
        value = sdc.rate_cell(min(weekly), len(people) - max(weekly), pct=pct)
        group = f"{function} / {by}: {label}"
        out["facts"].append(led.add(call, "weekly active rate", group, _weeks_label(weeks), value,
                                    "%" if isinstance(value, int) else "band", src))
        out["facts"].append(led.add(call, "headcount", group, _weeks_label(weeks),
                                    sdc.round5(len(people)), COUNT_UNITS[0], "data/staff.csv"))
    return out


def pulse_cut(data, led, call, function, by, month):
    if not MONTH_RX.match(month):
        raise ValueError("month must look like 2026-11")
    data.pulse_ok(month)
    rows = [r for r in data.rows("data/pulse_monthly.csv")
            if r["month"] == month and r["function"] == function and adoption._valid_pulse(r)]
    groups = defaultdict(list)
    for r in rows:
        groups[r["role_level"] if by == "role_level" else "all"].append(r)
    plan, outcome = sdc.merge_small({g: len(v) for g, v in groups.items()})
    out = {"suppression": outcome, "facts": []}
    if plan is None:
        return out
    for label, parts in plan.items():
        rs = [r for p in parts for r in groups[p]]
        group = function if by == "none" else f"{function} / role_level: {label}"
        for m in MEASURES:
            mean = round(sum(int(r[m]) for r in rs) / len(rs), 2)
            out["facts"].append(led.add(call, f"mean pulse score: {m}", group, month, mean,
                                        "score on a 1 to 5 scale", "data/pulse_monthly.csv"))
        out["facts"].append(led.add(call, "responses", group, month, sdc.round5(len(rs)),
                                    COUNT_UNITS[1], "data/pulse_monthly.csv"))
    return out


def capability_cut(data, led, call, function, by, wave):
    rows = [r for r in data.rows("data/capability_results.csv")
            if r["wave"] == wave and r["function"] == function and r["staff_id"] in data.staff]
    groups = defaultdict(dict)
    for r in rows:
        key = data.staff[r["staff_id"]]["role_level"] if by == "role_level" else "all"
        groups[key][r["staff_id"]] = r["passed"] == "Y"
    plan, outcome = sdc.merge_small({g: len(v) for g, v in groups.items()})
    out = {"suppression": outcome, "facts": []}
    if plan is None:
        return out
    for label, parts in plan.items():
        passed = [ok for p in parts for ok in groups[p].values()]
        value = sdc.rate_cell(sum(passed), len(passed) - sum(passed))
        group = function if by == "none" else f"{function} / role_level: {label}"
        out["facts"].append(led.add(call, "capability pass rate", group, wave, value,
                                    "%" if isinstance(value, int) else "band",
                                    "data/capability_results.csv"))
        out["facts"].append(led.add(call, "people tested", group, wave, sdc.round5(len(passed)),
                                    COUNT_UNITS[0], "data/capability_results.csv"))
    return out


def _text_items(data, source, function, period):
    """(item_id, author, structured value) for one source, group and period."""
    if source == "comments":
        if not MONTH_RX.match(period):
            raise ValueError("for comments the period must be a month such as 2026-11")
        data.pulse_ok(period)
        rows = [(r["response_id"], r["response_id"], None)
                for r in data.rows("data_v2/pulse_comments.csv")
                if r["month"] == period and (r.get("comment") or "").strip()
                and function in (FIRM, r["function"])]
        return rows, period, "data_v2/pulse_comments.csv"
    if period not in BLOCKS:
        raise ValueError("for tickets and the champion log the period must be a week block: "
                         + ", ".join(BLOCKS))
    weeks = set(data.block(period))
    if source == "tickets":
        rel, idc, val = "data_v2/helpdesk_tickets.csv", "ticket_id", "category"
    else:
        rel, idc, val = "data_v2/champion_log.csv", "entry_id", "theme"
    rows = [(r[idc], r["author_ref"], r[val]) for r in data.rows(rel)
            if int(r["week_no"]) in weeks and function in (FIRM, r["function"])]
    return rows, _weeks_label(sorted(weeks)), rel


def _staff_group_size(data, source, function):
    staff = data.staff.values()
    return sum(1 for s in staff if function in (FIRM, s["function"])
               and (source != "champion_log" or s["is_champion"] == "Y"))


def theme_counts(data, led, call, source, function, period):
    if source == "champion_log" and function != FIRM:
        raise ValueError("champion log themes are reported firm-wide only (rule S7)")
    labels, rel = data.labels()
    rows, period_label, src = _text_items(data, source, function, period)
    items = [(author, labels[i]["code"]) for i, author, _ in rows if i in labels]
    out = {"labels_file": rel, "unlabelled_items_left_out": len(rows) != len(items), "facts": []}
    if not items:
        raise Insufficient("no labelled items for that group and period")
    table, note = sdc.theme_table(items, _staff_group_size(data, source, function))
    if table is None:
        out["suppression"] = note
        return out
    group = f"{function} / {source}"
    for row in table:
        if row["rank"] is None:
            out["other_themes_band"] = row["band"]
            continue
        f = led.add(call, f"theme rank: {row['theme']}", group, period_label, row["rank"], "rank",
                    f"{rel}, {src}")
        out["facts"].append(dict(f, share_band=row["band"]))
    out["instruction_like_items_present"] = any(
        labels[i].get("instruction_like") == "Y" for i, _, _ in rows if i in labels)
    return out


def structured_counts(data, led, call, source, function, week_block):
    rows, period_label, src = _text_items(data, source, function, week_block)
    out = {"facts": []}
    if (len({a for _, a, _ in rows}) < 10
            or _staff_group_size(data, source, function) < 10):
        out["suppression"] = sdc.TOO_SMALL
        return out
    what = "tickets by category" if source == "tickets" else "champion log entries by theme"
    for value, n in sorted(Counter(v for _, _, v in rows).items(), key=lambda kv: (-kv[1], kv[0])):
        out["facts"].append(led.add(call, f"{what}: {value}", function, period_label,
                                    sdc.count_cell(n), COUNT_UNITS[2], src))
    return out


def value_risk_summary(data, led, call):
    # shortcut: load_data.py is not re-run here; run it before a pack (T37 does this once per run).
    v = value_risk.build_report(project_dir=data.root, check=False)
    period, facts = "as of " + v["as_of_date"], []
    add = lambda measure, group, value, unit, src: facts.append(
        led.add(call, measure, group, period, value, unit, src))
    add("verified net hours (capacity, not cash)", "Firm",
        v["benefits"]["verified_total"]["net_hours"], "hours", "data/benefits_log.csv")
    if v["scenarios"].get("status") == "ok":
        add("cautious scenario", "Firm", v["scenarios"]["cautious_hours"], "hours", "data/config.json")
        add("downside scenario", "Firm", v["scenarios"]["downside_hours"], "hours", "data/config.json")
    unverified = []
    for u in v["benefits"]["unverified_claims"]:
        led.refs.add(u["use_case_id"])
        unverified.append({"use_case_id": u["use_case_id"], "function": u["function"],
                           "owner_role": u["owner_role"], "reason": u["reason"]})
        add("unverified claimed hours (not counted)", u["use_case_id"], u["claimed_hours"], "hours",
            "data/benefits_log.csv")
    overdue = []
    for grp in v["overdue_conditions"]:
        for c in grp["conditions"]:
            led.refs.update((c["condition_id"], c["use_case_id"]))
            overdue.append({"condition_id": c["condition_id"], "use_case_id": c["use_case_id"],
                            "owner_role": grp["owner_role"]})
            add("days overdue", c["condition_id"], c["days_overdue"], "days", "data/conditions.csv")
    risks = []
    for r in v["risks"]["at_or_above_threshold"]:
        led.refs.update((r["risk_id"], r["use_case_id"]))
        # Version 1 lists a risk for either of two reasons; say which, so a risk listed for
        # its impact is not read as a score at or above the threshold (found in the T34 check).
        by_score = r["score"] >= v["risks"]["threshold"]
        risks.append({"risk_id": r["risk_id"], "use_case_id": r["use_case_id"],
                      "owner_role": r["owner_role"],
                      "listed_for": "score at or above the threshold" if by_score
                      else "impact at or above the impact override, whatever the score"})
        add("risk score (likelihood x impact)", r["risk_id"], r["score"], "score", "data/risks.csv")
        add("risk impact", r["risk_id"], r["impact"], "impact on a 1 to 5 scale", "data/risks.csv")
    add("risk threshold", "Firm", v["risks"]["threshold"], "score", "data/config.json")
    if v["risks"].get("impact_override") is not None:
        add("risk impact override (always listed at this impact or more)", "Firm",
            v["risks"]["impact_override"], "impact on a 1 to 5 scale", "data/config.json")
    return {"unverified_claims": unverified, "overdue_conditions": overdue,
            "risks_listed": risks, "facts": facts}


def item_list(data, led, call, ref, kind):
    register = data.rows("data/use_case_register.csv")
    ucs = [r["use_case_id"] for r in register if ref in (r["use_case_id"], r["function"])]
    if not ucs:
        raise ValueError("ref must be a function name or a registered use-case ID such as UC-004")
    conditions = [r["condition_id"] for r in data.rows("data/conditions.csv") if r["use_case_id"] in ucs]
    found = {
        "use_case": ucs,
        "benefit_claim": [r["benefit_id"] for r in data.rows("data_v2/benefit_claims.csv")
                          if r["use_case_id"] in ucs],
        "condition": conditions,
        "risk": [r["risk_id"] for r in data.rows("data/risks.csv") if r["use_case_id"] in ucs],
        "event": [r["event_id"] for r in data.rows("data_v2/events.csv")
                  if r["reference"] in ucs or r["reference"] in conditions],
    }
    out = {k: v for k, v in found.items() if kind in ("any", k)}
    for ids in out.values():
        led.refs.update(ids)
    return {"items": out, "facts": []}


def item_lookup(data, led, call, item_ref):
    prefix = next((p for p in sorted(ITEM_FILES, key=len, reverse=True) if item_ref.startswith(p)), None)
    if prefix is None:
        raise ValueError("item_ref must start with one of: " + ", ".join(sorted(ITEM_FILES)))
    rel, idc = ITEM_FILES[prefix]
    row = next((r for r in data.rows(rel) if r[idc] == item_ref), None)
    if row is None:
        raise ValueError(f"no item {item_ref} in {rel}")
    fields, facts = {}, []
    for col, value in row.items():
        value = (value or "").strip()
        if col in NAME_COLUMNS or not value:
            continue                                    # never a person's name
        if col in TEXT_COLUMNS:
            # The one free-text path to the model (design spec 5.3, F21): cut,
            # delimited, and withheld if it reads like an instruction.
            if guards.flag_instruction_text(value) or INSTRUCTION_RX.search(value):
                fields[col] = "[withheld: instruction-like text, flagged for the item owner]"
                fields["instruction_like_text_flagged"] = True
            else:
                fields[col] = f"<item_text>{value[:TEXT_LIMIT]}</item_text>"
        elif col in REF_COLUMNS or REF_RX.match(value):
            fields[col] = value
            led.refs.add(value)
        elif any(ch.isdigit() for ch in value):
            num = int(value) if value.isdigit() else value
            facts.append(led.add(call, col, item_ref, "as recorded", num,
                                 "number" if isinstance(num, int) else "date or text", rel))
        else:
            fields[col] = value
    return {"item": fields, "facts": facts}


def compare(data, led, call, fact_a, fact_b, operation):
    a, b = led.facts.get(fact_a), led.facts.get(fact_b)
    if a is None or b is None:
        raise ValueError("both arguments must be fact IDs you have already been given, such as F3")
    for f in (a, b):
        if isinstance(f["value"], bool) or not isinstance(f["value"], (int, float)):
            raise ValueError(f"{f['id']} is a band or text, not a number, so it cannot be compared")
        if f["unit"] in COUNT_UNITS:
            # Differences of rounded counts are how a hidden group gets rebuilt (S3, S6).
            raise ValueError(f"{f['id']} is a rounded count; counts cannot be compared")
    if a["unit"] != b["unit"]:
        raise ValueError(f"the units differ ({a['unit']} and {b['unit']})")
    if operation == "ratio":
        if b["value"] == 0:
            raise ValueError(f"{fact_b} is zero, so there is no ratio")
        value, unit = round(a["value"] / b["value"], 2), "ratio"
    else:
        value, unit = round(a["value"] - b["value"], 2), ("points" if a["unit"] == "%" else a["unit"])
    fact = led.add(call, f"{operation} of {fact_a} and {fact_b}",
                   f"{a['group']} vs {b['group']}", f"{a['period']} vs {b['period']}", value, unit,
                   "compare (Python arithmetic)")
    return {"facts": [fact]}


# --------------------------------------------------------------------------- registry

TOOL_NAMES = ["adoption_summary", "usage_cut", "pulse_cut", "capability_cut", "theme_counts",
              "structured_counts", "value_risk_summary", "item_list", "item_lookup", "compare"]


def build_registry(data_root, ledger):
    """The registry for one run: every tool writes its facts to this run's ledger."""
    data = Data(data_root)

    def wrap(name, func):
        def run(**args):
            ledger.calls += 1
            call = f"{name}#{ledger.calls}"
            try:
                out = func(data, ledger, call, **args)
            except (Insufficient, adoption.AdoptionError, value_risk.ValueRiskError) as e:
                ledger.insufficient.append((name, str(e)))
                out = {"insufficient_data": True, "reason": str(e), "facts": []}
            return dict(out, tool_call=call, synthetic_data=True)
        return run

    s = lambda desc, enum=None, required=True: dict(
        {"type": "string", "description": desc, "required": required}, **({"enum": enum} if enum else {}))
    fn, blk = s("One function", FUNCTIONS), s("A fixed 4-week block counted back from the latest week", BLOCKS)
    by_role = s("Further split", ["none", "role_level"])
    specs = [
        ("adoption_summary", "Status, weekly active rate, change and champion coverage for every function; sentiment shifts of concern.", {}, adoption_summary),
        ("usage_cut", "Weekly active rate for one function split by one further dimension, for one 4-week block.",
         {"function": fn, "by": s("Further split", list(USAGE_BY)), "week_block": blk}, usage_cut),
        ("pulse_cut", "Mean pulse survey scores for one function, optionally by role level, for one month.",
         {"function": fn, "by": by_role, "month": s("Month as YYYY-MM")}, pulse_cut),
        ("capability_cut", "Tested capability pass rate for one function, optionally by role level.",
         {"function": fn, "by": by_role, "wave": s("Test wave", ["Baseline", "Month6"])}, capability_cut),
        ("theme_counts", "Theme codes ranked for one group and period, from the text labelling step. No quotes.",
         {"source": s("Text source", list(TEXT_SOURCES)),
          "function": s("One function, or Firm-wide (champion_log is Firm-wide only)", FUNCTIONS + [FIRM]),
          "period": s("A month (YYYY-MM) for comments; a week block for tickets and champion_log")}, theme_counts),
        ("structured_counts", "Counts of helpdesk tickets by category, or champion log entries by pick-list theme.",
         {"source": s("Source", ["tickets", "champion_log"]),
          "function": s("One function, or Firm-wide", FUNCTIONS + [FIRM]), "week_block": blk}, structured_counts),
        ("value_risk_summary", "Verified net hours, unverified claims, scenarios, overdue conditions and listed risks (by score or by impact).", {}, value_risk_summary),
        ("item_list", "References of the use cases, benefit claims, conditions, risks and events linked to one function or use case.",
         {"ref": s("A function name or a use-case ID such as UC-004"), "kind": s("Kind of item", ["any"] + KINDS)}, item_list),
        ("item_lookup", "The row for one item reference: statuses, dates, roles and numbers, never a person's name.",
         {"item_ref": s("An item reference such as UC-004, C-007, R-001, B-016 or EV-0026")}, item_lookup),
        ("compare", "The difference (a minus b) or ratio (a over b) between two facts. Python does the arithmetic.",
         {"fact_a": s("A fact ID such as F3"), "fact_b": s("A fact ID such as F7"),
          "operation": s("Operation", ["difference", "ratio"])}, compare),
    ]
    reg = Registry()
    for name, desc, params, func in specs:
        reg.register(Tool(name, desc, params, wrap(name, func)))
    return reg
