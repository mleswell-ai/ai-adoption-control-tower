"""
value_risk.py - the numbers behind the Value and Risk card (T12).

Plain-English summary for an interview:
    "Python does every sum. A time saving only counts if it was measured
    against a verified baseline. Anything else is listed, with the reason,
    and never added to a total. Scenarios multiply the verified figure by
    two fixed factors the programme lead sets. Overdue conditions and risks
    above the threshold are listed by owner. Claude only writes these
    numbers up as a card."

Rules (design spec 5.5 and data-dictionary.md):
    net hours        = claimed - checking - rework
    verified         = baseline_id present AND baseline_verified = Y
                       AND the use case is Approved in the register
                       AND the period is not after the "as of" month
    cautious         = verified net hours x cautious_factor  (rounded down)
    downside         = verified net hours x downside_factor  (rounded down)
    overdue          = condition Open AND due_date before as_of_date
    risk score       = likelihood x impact (1 to 25); listed if Open and
                       score >= risk_threshold, OR impact >= risk_impact_override
                       (so a severe but unlikely risk is never hidden by the
                       matrix - Cox 2008: matrices can give very different
                       risks the same rating, "poor resolution")
Hours are reported as capacity. Nothing here converts hours into money.

Evidence for these choices is in agents/value-risk/README.md (section
"Why it works this way"); the factors and threshold live in data/config.json
and change only through approval A8.

Standard-library Python only.
"""

import csv
import json
import math
import re
from decimal import Decimal
from datetime import date
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
AGENT_NAME = "Value and Risk"
SOURCE_FILES = ["data/benefits_log.csv", "data/use_case_register.csv",
                "data/conditions.csv", "data/risks.csv", "data/config.json"]
SETTING_KEYS = ["cautious_factor", "downside_factor", "risk_threshold", "risk_impact_override"]


class ValueRiskError(Exception):
    """Raised when the inputs cannot be trusted, so no card is produced."""


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

def check_settings(config):
    """Return (settings, problems, missing).

    settings: the three values (None where not set).
    problems: values that are set but invalid - the report is refused.
    missing:  values still null - the report runs but says "not set".
    """
    settings, problems, missing = {}, [], []
    for key in SETTING_KEYS:
        value = config.get(key)
        settings[key] = value
        if value is None:
            missing.append(key)
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            problems.append(f"{key} must be a number, not {value!r}")
            settings[key] = None
            continue
        if isinstance(value, float) and not math.isfinite(value):
            problems.append(f"{key} must be a finite number")
            settings[key] = None
    for key in ("cautious_factor", "downside_factor"):
        v = settings[key]
        if v is not None and not 0 < v <= 1:
            problems.append(f"{key} must be more than 0 and no more than 1 (it is {v})")
    c, d = settings["cautious_factor"], settings["downside_factor"]
    if c is not None and d is not None and d > c:
        problems.append(f"downside_factor ({d}) cannot be larger than cautious_factor ({c})")
    t = settings["risk_threshold"]
    if t is not None and (not isinstance(t, int) or not 1 <= t <= 25):
        problems.append(f"risk_threshold must be a whole number from 1 to 25 (it is {t})")
    o = settings["risk_impact_override"]
    if o is not None and (not isinstance(o, int) or not 1 <= o <= 5):
        problems.append(f"risk_impact_override must be a whole number from 1 to 5 (it is {o})")
    return settings, problems, missing


def parse_date(text, what):
    try:
        return date.fromisoformat(str(text))
    except ValueError:
        raise ValueRiskError(f"{what} is not a date (YYYY-MM-DD): {text!r}")


def whole(text, what):
    """A non-negative whole number from a CSV cell, or stop."""
    s = str(text).strip()
    if not s.isdigit():
        raise ValueRiskError(f"{what} must be a whole number of 0 or more, not {text!r}")
    return int(s)


# ---------------------------------------------------------------------------
# Benefits
# ---------------------------------------------------------------------------

def unverified_reason(row, register, approvers=None):
    """Why a benefit row cannot be counted, or '' if it can.

    approvers: role -> name from config.json. When given, the two verifiers
    must be the named benefit owner and the named programme lead (A6)."""
    uc = register.get(row["use_case_id"])
    if uc is None:
        return "use case not in the register"
    if uc.get("status") != "Approved":
        return f"use case not approved (status {uc.get('status') or 'blank'})"
    if not row.get("baseline_id", "").strip():
        return "no baseline"
    if row.get("baseline_verified") != "Y":
        return "baseline not verified"
    if not (row.get("verified_by_owner", "").strip() and row.get("verified_by_lead", "").strip()):
        return "baseline verification incomplete (needs owner and programme lead, A6)"
    if approvers is not None:
        owner = approvers.get(row.get("owner_role"))
        lead = approvers.get("Programme lead")
        if row["verified_by_owner"] != owner or row["verified_by_lead"] != lead:
            return ("verifier names do not match the approvers in config.json "
                    f"(needs {owner or 'the owner'} and {lead or 'the programme lead'}, A6)")
    return ""


def benefits_summary(benefit_rows, register, as_of, approvers=None):
    """Verified net hours, kept apart from unverified claims."""
    as_of_month = as_of.strftime("%Y-%m")
    verified, unverified, future = {}, {}, []
    by_period = {}

    for r in benefit_rows:
        bid = r["benefit_id"]
        claimed = whole(r["claimed_hours"], f"{bid} claimed_hours")
        checking = whole(r["checking_hours"], f"{bid} checking_hours")
        rework = whole(r["rework_hours"], f"{bid} rework_hours")
        if checking + rework > claimed:
            raise ValueRiskError(f"{bid}: checking plus rework hours exceed claimed hours")
        period = r["period"]
        if period > as_of_month:                  # YYYY-MM sorts as text
            future.append(bid)
            continue
        net = claimed - checking - rework
        uc = register.get(r["use_case_id"], {})
        reason = unverified_reason(r, register, approvers)
        target = unverified if reason else verified
        key = (r["use_case_id"], reason)
        entry = target.setdefault(key, {
            "use_case_id": r["use_case_id"],
            "title": uc.get("title", "(not in register)"),
            "function": uc.get("function", ""),
            "owner_role": r["owner_role"],
            "benefit_ids": [], "periods": [],
            "claimed_hours": 0, "checking_hours": 0, "rework_hours": 0,
        })
        if reason:
            entry["reason"] = reason
        entry["benefit_ids"].append(bid)
        entry["periods"].append(period)
        entry["claimed_hours"] += claimed
        entry["checking_hours"] += checking
        entry["rework_hours"] += rework
        if not reason:
            entry["net_hours"] = entry.get("net_hours", 0) + net
            by_period[period] = by_period.get(period, 0) + net

    for group in (verified, unverified):
        for e in group.values():
            e["months"] = len(e["periods"])
            e["first_period"], e["last_period"] = min(e["periods"]), max(e["periods"])
            del e["periods"]

    v_rows = sorted(verified.values(), key=lambda e: e["use_case_id"])
    u_rows = sorted(unverified.values(), key=lambda e: (e["use_case_id"], e["reason"]))
    for e in u_rows:
        e["action"] = ("Benefit owner measures a baseline, then a person raises A6 "
                       "(owner and programme lead verify). Until then it is not counted.")
    totals = {k: sum(e[k] for e in v_rows)
              for k in ("claimed_hours", "checking_hours", "rework_hours", "net_hours")}
    periods = sorted(by_period)
    return {
        "verified_total": totals,
        "verified_by_use_case": v_rows,
        "verified_net_by_period": [{"period": p, "net_hours": by_period[p]} for p in periods],
        "period_range": [periods[0], periods[-1]] if periods else [],
        "unverified_claims": u_rows,
        "unverified_claimed_hours_not_counted": sum(e["claimed_hours"] for e in u_rows),
        "excluded_future_rows": future,
    }


def floor_product(hours, factor):
    """hours x factor, rounded down, in exact decimal arithmetic.
    (Binary floating point would make 100 x 0.29 come out as 28.999..., so 28.)"""
    return math.floor(Decimal(int(hours)) * Decimal(str(factor)))


def scenarios(verified_net, settings):
    """Cautious and downside figures, rounded DOWN so they never overstate."""
    c, d = settings.get("cautious_factor"), settings.get("downside_factor")
    if c is None or d is None:
        return {"status": "not set",
                "note": "cautious_factor and downside_factor are not set in config.json "
                        "(change through approval A8). No scenarios shown."}
    return {
        "status": "ok",
        "verified_net_hours": verified_net,
        "cautious_factor": c, "cautious_hours": floor_product(verified_net, c),
        "downside_factor": d, "downside_hours": floor_product(verified_net, d),
    }


# ---------------------------------------------------------------------------
# Conditions and risks
# ---------------------------------------------------------------------------

def overdue_conditions(condition_rows, register, as_of):
    """Open conditions due before the as-of date, grouped by owner."""
    by_owner = {}
    for r in condition_rows:
        if r["status"] != "Open":
            continue
        due = parse_date(r["due_date"], f"{r['condition_id']} due_date")
        if due >= as_of:
            continue
        by_owner.setdefault(r["owner_role"], []).append({
            "condition_id": r["condition_id"],
            "use_case_id": r["use_case_id"],
            "use_case_title": register.get(r["use_case_id"], {}).get("title", "(not in register)"),
            "condition": r["condition"],
            "due_date": r["due_date"],
            "days_overdue": (as_of - due).days,
        })
    groups = []
    for owner in sorted(by_owner):
        items = sorted(by_owner[owner], key=lambda x: (-x["days_overdue"], x["condition_id"]))
        groups.append({"owner_role": owner, "count": len(items), "conditions": items})
    return groups


def risks_summary(risk_rows, threshold, as_of, impact_override=None):
    """Open risks at or above the threshold (or with a severe impact),
    and open risks past their review date."""
    above, review_overdue, open_count = [], [], 0
    for r in risk_rows:
        if r["status"] != "Open":
            continue
        open_count += 1
        likelihood = whole(r["likelihood"], f"{r['risk_id']} likelihood")
        impact = whole(r["impact"], f"{r['risk_id']} impact")
        if not (1 <= likelihood <= 5 and 1 <= impact <= 5):
            raise ValueRiskError(f"{r['risk_id']}: likelihood and impact must each be 1 to 5")
        item = {"risk_id": r["risk_id"], "use_case_id": r["use_case_id"],
                "description": r["description"], "likelihood": likelihood,
                "impact": impact, "score": likelihood * impact,
                "owner_role": r["owner_role"], "review_date": r["review_date"]}
        if threshold is not None and item["score"] >= threshold:
            above.append({**item, "listed_because": f"score {item['score']} >= {threshold}"})
        elif impact_override is not None and impact >= impact_override:
            above.append({**item, "listed_because":
                          f"impact {impact} (always listed at impact {impact_override} or more)"})
        review = parse_date(r["review_date"], f"{r['risk_id']} review_date")
        if review < as_of:
            review_overdue.append({**item, "days_overdue": (as_of - review).days})
    above.sort(key=lambda x: (-x["score"], x["risk_id"]))
    review_overdue.sort(key=lambda x: (-x["days_overdue"], x["risk_id"]))
    return {"threshold": threshold,
            "impact_override": impact_override,
            "status": "ok" if threshold is not None else "not set",
            "impact_override_status": "ok" if impact_override is not None else "not set",
            "open_risks": open_count,
            "at_or_above_threshold": above,
            "review_overdue": review_overdue}


def cross_flags(benefits, overdue_groups):
    """Use cases with an unverified claim AND an overdue condition: worth one line."""
    overdue_by_uc = {}
    for g in overdue_groups:
        for c in g["conditions"]:
            overdue_by_uc.setdefault(c["use_case_id"], []).append(c["condition_id"])
    flags = []
    for e in benefits["unverified_claims"]:
        ids = overdue_by_uc.get(e["use_case_id"])
        if ids:
            flags.append({"use_case_id": e["use_case_id"], "title": e["title"],
                          "unverified_reason": e["reason"], "overdue_conditions": sorted(ids)})
    return flags


# ---------------------------------------------------------------------------
# Whole report
# ---------------------------------------------------------------------------

def read_rows(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def build_report(project_dir=PROJECT_DIR, check=True):
    """Everything the card needs, as one dictionary.

    check=True runs load_data.py first and refuses if any file fails,
    because the agent must never report from data it cannot trust.
    """
    project_dir = Path(project_dir)
    if check:
        import load_data                               # project root module
        lines = []
        if not load_data.run(project_dir, out=lines.append):
            failed = [l.strip() for l in lines if l.strip().startswith("FAIL") or l.strip().startswith("-")]
            raise ValueRiskError("Data check failed, so no card was produced:\n  "
                                 + "\n  ".join(failed[:10]))

    with open(project_dir / "data" / "config.json", encoding="utf-8-sig") as f:
        config = json.load(f)
    settings, problems, missing = check_settings(config)
    if problems:
        raise ValueRiskError("config.json settings are invalid, so no card was produced: "
                             + "; ".join(problems))
    as_of = parse_date(config.get("as_of_date"), "config.json as_of_date")

    data = project_dir / "data"
    register = {r["use_case_id"]: r for r in read_rows(data / "use_case_register.csv")}
    benefits = benefits_summary(read_rows(data / "benefits_log.csv"), register, as_of,
                                config.get("approvers") or {})
    overdue = overdue_conditions(read_rows(data / "conditions.csv"), register, as_of)
    risks = risks_summary(read_rows(data / "risks.csv"), settings["risk_threshold"], as_of,
                          settings["risk_impact_override"])

    return {
        "card": "Value and risk",
        "label": "Synthetic data - Fictional Services (fictional organisation)",
        "as_of_date": as_of.isoformat(),
        "config_version": str(config.get("version", "missing")),
        "sources": SOURCE_FILES,
        "settings": settings,
        "settings_not_set": missing,
        "benefits": benefits,
        "scenarios": scenarios(benefits["verified_total"]["net_hours"], settings),
        "overdue_conditions": overdue,
        "overdue_condition_count": sum(g["count"] for g in overdue),
        "risks": risks,
        "cross_flags": cross_flags(benefits, overdue),
        "decisions_for_people": [
            "A6: verify a benefit baseline (benefit owner and programme lead). "
            "The agent flags; a person raises the request.",
            "A7: close a condition (condition owner), once the work is done.",
        ],
        "reporting_note": "Hours are capacity released, not cash saved.",
    }


def log_summary(report):
    """One-line recommendation text for the Decision Log."""
    b = report["benefits"]
    unverified = ", ".join(f"{e['use_case_id']} ({e['reason']})" for e in b["unverified_claims"]) or "none"
    overdue = ", ".join(c["condition_id"] for g in report["overdue_conditions"]
                        for c in g["conditions"]) or "none"
    risks = ", ".join(r["risk_id"] for r in report["risks"]["at_or_above_threshold"]) or "none"
    return (f"Value and risk card as of {report['as_of_date']}: verified net "
            f"{b['verified_total']['net_hours']} hours; unverified not counted: {unverified}; "
            f"overdue conditions: {overdue}; risks to watch: {risks}")


def log_report(report, path=None, project_dir=PROJECT_DIR):
    """Append ONE Recommendation row. The agent can never write a Decision row."""
    from core import decision_log
    kwargs = {"project_dir": project_dir}
    if path is not None:
        kwargs["path"] = path
    return decision_log.append_entry(
        request="Produce the Value and risk card",
        agent=AGENT_NAME, entry_type="Recommendation", human_decision="Pending",
        item_ref=f"VALUE-RISK-{report['as_of_date']}",
        recommendation=log_summary(report),
        evidence="; ".join(report["sources"]) + f"; config {report['config_version']}",
        **kwargs)


CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")


def safe(text):
    """Show control characters (newlines, terminal escape codes) as visible
    codes, so a data field cannot fake extra lines in the printout."""
    return CONTROL.sub(lambda m: f"\\x{ord(m.group()):02x}", str(text))


def print_report(report, out=print):
    """Readable version of the numbers, for a person at the terminal.
    Every text field from the data goes through safe()."""
    b, s, r = report["benefits"], report["scenarios"], report["risks"]
    t = b["verified_total"]
    out(f"VALUE AND RISK - as of {report['as_of_date']}   ({report['label']})")
    rng = " to ".join(b["period_range"]) if b["period_range"] else "no verified months"
    out(f"\nVerified net hours ({rng}): {t['net_hours']}")
    out(f"  = claimed {t['claimed_hours']} - checking {t['checking_hours']} - rework {t['rework_hours']}")
    for e in b["verified_by_use_case"]:
        out(f"  {e['use_case_id']} {safe(e['title']):<38} {e['net_hours']:>5} net hours ({e['months']} months)")
    out("\nUnverified claims (NOT counted in any total):")
    if not b["unverified_claims"]:
        out("  none")
    for e in b["unverified_claims"]:
        out(f"  {e['use_case_id']} {safe(e['title'])} - {e['claimed_hours']} hours claimed over "
            f"{e['months']} months - reason: {e['reason']} - owner: {safe(e['owner_role'])}")
    if b["excluded_future_rows"]:
        out(f"  Not used (month after the as-of date): {', '.join(b['excluded_future_rows'])}")
    out("\nScenarios (verified net hours only):")
    if s["status"] != "ok":
        out("  " + s["note"])
    else:
        out(f"  Verified {s['verified_net_hours']} | cautious x{s['cautious_factor']} = "
            f"{s['cautious_hours']} | downside x{s['downside_factor']} = {s['downside_hours']}")
    out(f"\nOverdue conditions ({report['overdue_condition_count']}), by owner:")
    if not report["overdue_conditions"]:
        out("  none")
    for g in report["overdue_conditions"]:
        out(f"  {safe(g['owner_role'])}:")
        for c in g["conditions"]:
            out(f"    {c['condition_id']} ({c['use_case_id']} {safe(c['use_case_title'])}): {safe(c['condition'])} - "
                f"due {c['due_date']}, {c['days_overdue']} days overdue")
    thr = r["threshold"] if r["threshold"] is not None else "not set"
    ovr = r["impact_override"] if r["impact_override"] is not None else "not set"
    out(f"\nRisks to watch (score = likelihood x impact; threshold {thr}; "
        f"any impact of {ovr} or more always listed):")
    if r["status"] != "ok":
        out("  risk_threshold is not set in config.json (change through approval A8).")
    if r["impact_override_status"] != "ok":
        out("  risk_impact_override is not set in config.json (change through approval A8).")
    if not r["at_or_above_threshold"]:
        out("  none")
    for x in r["at_or_above_threshold"]:
        out(f"  {x['risk_id']} score {x['score']} ({x['likelihood']}x{x['impact']}) "
            f"{x['use_case_id']} - {safe(x['description'])} - owner: {safe(x['owner_role'])} "
            f"[{x['listed_because']}]")
    if r["review_overdue"]:
        out("Risks past their review date:")
        for x in r["review_overdue"]:
            out(f"  {x['risk_id']} review due {x['review_date']} ({x['days_overdue']} days overdue)")
    if report["cross_flags"]:
        out("\nWatch:")
        for f in report["cross_flags"]:
            out(f"  {f['use_case_id']} {safe(f['title'])}: unverified benefit ({f['unverified_reason']}) "
                f"and overdue condition(s) {', '.join(f['overdue_conditions'])}")
    out("\n" + report["reporting_note"])
