"""
Adoption dashboard data builder (T15, extended for Control Tower version 2 in T39).

Turns the Control Tower's CSV files into one file the dashboard reads:
dashboard/dashboard_metrics.json. It also writes two flat tables that load
straight into Power BI or a SharePoint list at T29:
    dashboard/function_summary.csv   one row per function
    dashboard/metric_definitions.csv one row per metric on the dashboard

Design rules
- No new calculations where an agent already makes one. Adoption figures come
  from core/adoption.py (Adoption Analyst, T10) and value figures from
  core/value_risk.py (Value and Risk, T12), so the dashboard can never
  disagree with the agents' cards.
- The two figures no agent produces yet (capability pass rate and the
  use-case pipeline) are simple counts, defined in metric_definitions.csv.
- Aggregate only. Nothing below function level leaves this script, and the
  agents' minimum group size (10) still applies.
- Deterministic: the same data and config always give the same file.
- Synthetic data only (Fictional Services is a fictional organisation).

Run from the project folder:
    python dashboard/build_dashboard_data.py

T39 adds one block, "v2" (built by dashboard/system_view.py from one saved run of the whole
system), and three licence columns in function_summary.csv. The T15 figures are unchanged.

Standard-library Python only.
"""

import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))

from core import adoption, value_risk  # noqa: E402  (agent modules, reused as they are)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import system_view  # noqa: E402  (T39: the saved whole-system run)

OUT_DIR = PROJECT_DIR / "dashboard"
FUNCTIONS = ["Audit", "Tax", "Advisory", "Legal", "Finance", "People", "Technology",
             "Business Development and Marketing"]
SHORT = {"Business Development and Marketing": "BD and Marketing"}


def read_csv(name):
    with open(PROJECT_DIR / "data" / name, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def pct(part, whole):
    return round(100 * part / whole, 1) if whole else None


def capability(pass_mark, min_group):
    """Pass rate by function and wave: people who passed / people who took that wave."""
    counts = defaultdict(lambda: [0, 0])
    for r in read_csv("capability_results.csv"):
        key = (r["function"], r["wave"])
        counts[key][0] += 1
        counts[key][1] += 1 if int(r["score"]) >= pass_mark else 0
    rows = []
    for fn in FUNCTIONS:
        row = {"function": fn}
        for wave in ("Baseline", "Month6"):
            took, passed = counts[(fn, wave)]
            row[wave.lower() + "_took"] = took
            row[wave.lower() + "_pass_pct"] = pct(passed, took) if took >= min_group else None
        rows.append(row)
    firm = {}
    for wave in ("Baseline", "Month6"):
        took = sum(counts[(fn, wave)][0] for fn in FUNCTIONS)
        passed = sum(counts[(fn, wave)][1] for fn in FUNCTIONS)
        firm[wave.lower() + "_took"] = took
        firm[wave.lower() + "_pass_pct"] = pct(passed, took)
    return rows, firm


def pipeline():
    """Use cases by tier and status, plus ideas not yet triaged."""
    register = read_csv("use_case_register.csv")
    in_register = {r["idea_id"] for r in register}
    awaiting = [r for r in read_csv("use_case_backlog.csv") if r["idea_id"] not in in_register]
    by_tier_status = Counter((r["tier"], r["status"]) for r in register)
    tiers = ["Green", "Amber", "Red", "Not permitted"]
    statuses = ["Proposed", "Approved", "Paused", "Rejected", "Retired"]
    grid = [{"tier": t, **{s.lower(): by_tier_status.get((t, s), 0) for s in statuses}}
            for t in tiers]
    personal = [r["idea_id"] for r in awaiting
                if "Y" in (r["personal_data"], r["special_category"])]
    return {
        "register_total": len(register),
        "by_tier_status": grid,
        "awaiting_triage": len(awaiting),
        "awaiting_by_function": dict(Counter(r["function"] for r in awaiting)),
        "awaiting_with_personal_data": len(personal),
        "awaiting_with_personal_data_ids": personal,
    }


def build():
    a = adoption.analyse(PROJECT_DIR)
    v = value_risk.build_report(PROJECT_DIR, check=False)
    with open(PROJECT_DIR / "data" / "config.json", encoding="utf-8-sig") as f:
        config = json.load(f)
    settings = a["settings"]
    cap_rows, cap_firm = capability(config["capability_pass_mark"], settings["min_group_size"])

    usage = {g["group"]: g for g in a["usage"]["groups"]}
    sentiment = {g["group"]: g for g in a["sentiment"]["groups"]}
    cap = {r["function"]: r for r in cap_rows}

    functions = []
    for fn in FUNCTIONS:
        u, s, c = usage[fn], sentiment.get(fn, {}), cap[fn]
        m = s.get("measures", {})
        functions.append({
            "function": fn,
            "short_name": SHORT.get(fn, fn),
            "headcount": u["headcount"],
            "weekly_active_pct": u["latest_rate_pct"],
            "previous_active_pct": u["previous_rate_pct"],
            "change_points": u["change_points"],
            "gap_to_rest_points": u["gap_to_rest_points"],
            "status": u["status"],
            "stalling_since_week": u.get("stalling_since_week"),
            "block_rates_pct": [b["rate_pct"] for b in u["block_rates_pct"]],
            "confidence": m.get("confidence", {}).get("latest"),
            "worry": m.get("worry", {}).get("latest"),
            "feel_safe": m.get("feel_safe", {}).get("latest"),
            "see_value": m.get("see_value", {}).get("latest"),
            "pulse_responses": s.get("responses_latest"),
            "sentiment_shifts_of_concern": [m[k]["label"] for k in s.get("shifts_of_concern", [])],
            "capability_baseline_pass_pct": c["baseline_pass_pct"],
            "capability_month6_pass_pct": c["month6_pass_pct"],
            "capability_month6_took": c["month6_took"],
        })

    b = v["benefits"]
    unverified_hours = sum(x["claimed_hours"] for x in b["unverified_claims"])
    overdue = [dict(cond, owner_role=g["owner_role"])
               for g in v["overdue_conditions"] for cond in g["conditions"]]
    stalling = a["headlines"]["stalling"]

    return {
        "dashboard": "AI adoption dashboard",
        "label": "Synthetic data - Fictional Services is a fictional organisation",
        "organisation": a["organisation"],
        "as_of_date": a["as_of_date"],
        "config_version": a["config_version"],
        "data_fingerprint": a["data_fingerprint"],
        "built_from": sorted(set(a["sources"]) | set(v["sources"]) |
                             {"data/capability_results.csv", "data/use_case_backlog.csv"}),
        "latest_block": a["usage"]["latest_block"],
        "previous_block": a["usage"]["previous_block"],
        "pulse_months": {"latest": a["sentiment"].get("latest_month"),
                         "earlier": a["sentiment"].get("earlier_month")},
        "settings": {"adoption_target_pct": settings["adoption_target"],
                     "min_group_size": settings["min_group_size"],
                     "capability_pass_mark": config["capability_pass_mark"],
                     "cautious_factor": v["settings"]["cautious_factor"],
                     "downside_factor": v["settings"]["downside_factor"],
                     "risk_threshold": v["settings"]["risk_threshold"]},
        "headline": {
            "stalling": stalling,
            "watch": a["headlines"]["watch"],
            "leading": a["headlines"]["leading"],
            "below_target": a["headlines"]["below_target"],
            "sentiment_shifts_of_concern": a["headlines"]["sentiment_shifts_of_concern"],
        },
        "firm": {
            "headcount": a["usage"]["firm"]["headcount"],
            "weekly_active_pct": a["usage"]["firm"]["latest_rate_pct"],
            "previous_active_pct": a["usage"]["firm"]["previous_rate_pct"],
            "change_points": a["usage"]["firm"]["change_points"],
            "functions_at_or_above_target": len(a["headlines"]["at_or_above_target"]),
            "capability_baseline_pass_pct": cap_firm["baseline_pass_pct"],
            "capability_month6_pass_pct": cap_firm["month6_pass_pct"],
            "capability_month6_took": cap_firm["month6_took"],
        },
        "functions": functions,
        "champions": a["champions"],
        "value": {
            "verified_claimed_hours": b["verified_total"]["claimed_hours"],
            "verified_checking_hours": b["verified_total"]["checking_hours"],
            "verified_rework_hours": b["verified_total"]["rework_hours"],
            "verified_net_hours": b["verified_total"]["net_hours"],
            "cautious_hours": v["scenarios"].get("cautious_hours"),
            "downside_hours": v["scenarios"].get("downside_hours"),
            "verified_net_by_month": b["verified_net_by_period"],
            "unverified_claimed_hours": unverified_hours,
            "unverified_claims": [{k: x[k] for k in ("use_case_id", "title", "function",
                                                     "owner_role", "claimed_hours", "reason")}
                                  for x in b["unverified_claims"]],
            "note": v["reporting_note"],
        },
        "pipeline": pipeline(),
        "overdue_conditions": overdue,
        "risks_listed": v["risks"]["at_or_above_threshold"],
        "open_risks": v["risks"]["open_risks"],
        "limits": a["limits"] + [
            "Capability pass rates count only people who took that wave; about 85% took the "
            "month 6 diagnostic.",
            "Hours are capacity released, not cash saved.",
        ],
        "v2": system_view.build(PROJECT_DIR),
    }


def write_tables(m):
    cols = ["function", "headcount", "weekly_active_pct", "previous_active_pct", "change_points",
            "gap_to_rest_points", "status", "stalling_since_week", "confidence", "worry",
            "feel_safe", "see_value", "pulse_responses", "capability_baseline_pass_pct",
            "capability_month6_pass_pct"]
    licence = {r["function"]: r for r in m["v2"]["licence"]["rows"]}   # T39: from the pack run, synthetic
    extra = ["licence_cost_quarter_gbp_synthetic", "verified_net_hours", "capacity_redeployed_to_synthetic"]
    with open(OUT_DIR / "function_summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["as_of_date"] + cols + extra)
        w.writeheader()
        for row in m["functions"]:
            lic = licence[row["function"]]
            w.writerow({"as_of_date": m["as_of_date"], **{c: row[c] for c in cols},
                        extra[0]: lic["quarter_cost_gbp"], extra[1]: lic["verified_net_hours"],
                        extra[2]: lic["capacity_redeployed_to"]})


def main():
    metrics = build()
    OUT_DIR.mkdir(exist_ok=True)
    with open(OUT_DIR / "dashboard_metrics.json", "w", encoding="utf-8", newline="\n") as f:
        json.dump(metrics, f, indent=2, ensure_ascii=False)
        f.write("\n")
    write_tables(metrics)
    print(f"Built dashboard data as of {metrics['as_of_date']} (config {metrics['config_version']})")
    print(f"  stalling: {', '.join(metrics['headline']['stalling']) or 'none'}; "
          f"leading: {', '.join(metrics['headline']['leading']) or 'none'}")
    print(f"  verified net hours {metrics['value']['verified_net_hours']}, "
          f"unverified {metrics['value']['unverified_claimed_hours']} (not counted), "
          f"overdue conditions {len(metrics['overdue_conditions'])}")
    v2 = metrics["v2"]
    print(f"  system view: pack run {v2['run']['pack_run_id']} ({v2['run']['mode']}), "
          f"{len(v2['investigators'])} Investigators, system check "
          f"{v2['system_check']['passed']} of {v2['system_check']['out_of']}")
    print("  wrote dashboard/dashboard_metrics.json and dashboard/function_summary.csv")


if __name__ == "__main__":
    main()
