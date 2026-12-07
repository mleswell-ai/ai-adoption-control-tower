"""
Adoption dashboard renderer (T15, extended for Control Tower version 2 in T39).

Reads dashboard/dashboard_metrics.json (made by build_dashboard_data.py) and
writes the dashboard page, dashboard/Main.dc.html, by putting a prepared
"view" of those figures into dashboard/Main.dc.template.html.

Every figure on the page comes from dashboard_metrics.json. This script only
formats numbers and works out bar lengths; it calculates nothing new.
It also writes dashboard/metric_definitions.csv from the same definitions the
page shows, so the page and the table cannot drift apart.

Run from the project folder, after build_dashboard_data.py:
    python dashboard/render_dashboard.py

Standard-library Python only.
"""

import csv
import json
from datetime import date
from pathlib import Path

DASH = Path(__file__).resolve().parent

ORANGE, BLUE, AMBER, INK, MUTED = "#B04A0E", "#1F4FD8", "#7A5A00", "#142033", "#56637A"
SHORT_NAMES = {"Business Development and Marketing": "BD and Marketing"}
STATUS_STYLE = {
    "Stalling": (ORANGE, "#FBEDE4"), "Watch": (AMBER, "#F7F0DC"),
    "Leading": (BLUE, "#E6ECFC"), "Joint leading": (BLUE, "#E6ECFC"),
    "On target": (BLUE, "#FFFFFF"), "Below target": (MUTED, "#FFFFFF"),
}

# One row per metric shown. Also written to metric_definitions.csv.
DEFINITIONS = [
    ("weekly_active_pct", "Weekly active rate",
     "Staff who used an approved AI tool at least once in a week, divided by headcount, "
     "averaged over the latest 4 weeks (weeks 23 to 26).",
     "usage_weekly.csv, staff.csv", "Adoption Analyst"),
    ("change_points", "Change on previous 4 weeks",
     "Latest 4-week rate minus the 4 weeks before (weeks 19 to 22), in percentage points.",
     "usage_weekly.csv", "Adoption Analyst"),
    ("status", "Adoption status",
     "Stalling: below target, fell at least 3 points, fell in each of the last 2 blocks and is "
     "at least 5 points below the rest of the firm. Watch: below target and 5 or more points "
     "below the rest of the firm, but not Stalling. Leading: highest rate, at or above target.",
     "config.json (stall_rule)", "Adoption Analyst"),
    ("adoption_target", "Adoption target",
     "50% weekly active. A judgement call set in T10 from published pilot figures; "
     "changing it needs approval A8.", "config.json", "Programme lead"),
    ("confidence_worry", "Confidence and worry",
     "Average pulse survey score in the latest month on a 1 to 5 scale. Confidence: "
     "'I feel confident using AI in my work'. Worry: 'I am worried about what AI means for "
     "my job' (higher is more worried). Groups under 10 responses are hidden.",
     "pulse_monthly.csv", "Adoption Analyst"),
    ("shift_of_concern", "Shift of concern",
     "A pulse measure that moved the unhelpful way by at least 0.3 and at least 2 standard "
     "errors over 3 months, and is at least 0.3 away from the rest of the firm.",
     "pulse_monthly.csv", "Adoption Analyst"),
    ("capability_pass_pct", "Capability pass rate",
     "People who scored 70 or more on the capability diagnostic, divided by people who took "
     "that wave (baseline or month 6).", "capability_results.csv", "Dashboard (count only)"),
    ("verified_net_hours", "Verified net hours",
     "Claimed hours minus checking and rework hours, counted only where a measured baseline "
     "has been verified by the benefit owner and programme lead (A6). Capacity, not cash.",
     "benefits_log.csv", "Value and Risk"),
    ("scenarios", "Cautious and downside",
     "Verified net hours multiplied by 0.5 (cautious) and 0.25 (downside), rounded down. "
     "Judgement calls set in T12 following Green Book optimism-bias guidance.",
     "config.json", "Value and Risk"),
    ("unverified_hours", "Unverified hours",
     "Hours claimed with no verified baseline. Shown, never counted.",
     "benefits_log.csv", "Value and Risk"),
    ("pipeline", "Use-case pipeline",
     "Register entries by risk tier and status, plus backlog ideas not yet triaged. Tiers come "
     "only from the T07 rules, applied by Intake and Triage.",
     "use_case_register.csv, use_case_backlog.csv", "Intake and Triage"),
    ("overdue_conditions", "Overdue conditions",
     "Conditions still Open after their due date, as at 29 November 2026.",
     "conditions.csv", "Value and Risk"),
    ("risks_listed", "Risks listed",
     "Open risks scoring 12 or more (likelihood x impact), or with impact 5.",
     "risks.csv", "Value and Risk"),
    # T39: version 2 measures. Sources are files defined in data-dictionary.md or the saved run.
    ("decision_tier", "Decision tier",
     "The eight named approval points grouped by consequence. Tier 1 sets the rules or accepts a "
     "high risk (A2, A8); tier 2 approves a use case, a plan or its messages (A1, A3, A4); tier 3 "
     "confirms a record or a report (A5, A6, A7).",
     "approvals.csv, core/pack_v2.py", "Chief of Staff"),
    ("finding_support", "Finding support",
     "An Investigator's own rating of a possible explanation: supported, mixed or not supported. "
     "It is never a cause. Every figure in a report must trace to a tool result, or code blocks "
     "the report and the pack shows Not available this week.",
     "run_capture: pack_run.json", "Investigator"),
    ("licence_cost", "Licence cost this quarter",
     "Licences held by the function multiplied by the quarter's list price. Synthetic. Shown "
     "beside verified net hours and never netted into a cash figure.",
     "data_v2/licence_costs.csv", "Chief of Staff (pack)"),
    ("capacity_redeployed", "Capacity redeployed to",
     "What the function lead says released hours now go to. Synthetic; Not yet stated where blank.",
     "data_v2/licence_costs.csv", "Chief of Staff (pack)"),
    ("follow_up", "Follow-up check",
     "Change in the function's weekly active rate from the 4 weeks before an approved "
     "intervention to the 4 weeks after, minus the same change for the rest of the firm. Moved "
     "means 3 points or more. A comparison, not proof of cause.",
     "usage_weekly.csv (week 32 snapshot), config_v2.json", "Rules (core/follow_up.py)"),
    ("agent_steps", "Steps",
     "One model call plus any tool calls it asks for. An Investigator stops at 10 steps.",
     "run_capture: trace.jsonl", "Runtime"),
    ("tokens_estimated", "Estimated tokens",
     "Characters divided by 4, as the runtime records in an agent-session check. Not API usage "
     "and not a cost. The limit is 800,000 per pack.",
     "run_capture: cost.json", "Runtime"),
    ("figures_checked", "Figures checked",
     "Numbers on the pack that the provenance check matched to a tool or rule output. A pack "
     "with an unmatched figure is not submitted.",
     "run_capture: pack_run.json", "Rules (core/pack_v2.py)"),
    ("wilson_interval", "Runs passed, with interval",
     "Runs scored correct by script against the answer key, out of runs scored, with a 95% "
     "Wilson interval. Where intervals overlap the difference is called inconclusive.",
     "docs/T14 Evaluation/summary.json", "T14 evaluation"),
    ("system_check", "Whole-system check",
     "Twelve steps that drive the real command line through one week, re-run from saved model "
     "answers with no model and no network.",
     "run_capture: system_check_output.txt", "Rules (tests/system_check.py)"),
]


def num(x, places=1):
    return f"{x:,.{places}f}"


def signed(x):
    return ("+" if x > 0 else "") + f"{x:.1f}"


def long_date(iso):
    d = date.fromisoformat(iso)
    return f"{d.day} {d.strftime('%B %Y')}"


def view(m):
    target = m["settings"]["adoption_target_pct"]
    scale = 80.0                                   # bar scale 0 to 80%, so target sits at 62.5%
    fin = next(f for f in m["functions"] if f["function"] in (m["headline"]["stalling"] or ["Finance"]))
    rest_gap = -fin["gap_to_rest_points"]

    rows = []
    for f in sorted(m["functions"], key=lambda f: -f["weekly_active_pct"]):
        colour, bg = STATUS_STYLE.get(f["status"], (MUTED, "#FFFFFF"))
        is_alert = f["status"] in ("Stalling", "Watch")
        blocks = [{"h": f"{round(r / scale * 44, 1)}px",
                   "c": colour if (is_alert and i >= 3) else "#AEB8C6"}
                  for i, r in enumerate(f["block_rates_pct"])]
        rows.append({
            "name": f["short_name"], "head": f"{f['headcount']:,}",
            "rate": num(f["weekly_active_pct"]) + "%",
            "barW": f"{round(f['weekly_active_pct'] / scale * 100, 2)}%",
            "barC": colour if f["status"] != "Below target" else "#8794A8",
            "chg": signed(f["change_points"]),
            "chgC": ORANGE if f["change_points"] <= -3 else MUTED,
            "status": f["status"] + (f" since week {f['stalling_since_week']}"
                                     if f.get("stalling_since_week") else ""),
            "sC": colour, "sBg": bg, "blocks": blocks,
        })

    sent = []
    for f in m["functions"]:
        alert = bool(f["sentiment_shifts_of_concern"])
        sent.append({
            "name": f["short_name"],
            "conf": num(f["confidence"], 2), "worry": num(f["worry"], 2),
            "confL": f"{round((f['confidence'] - 1) / 4 * 100, 2)}%",
            "worryL": f"{round((f['worry'] - 1) / 4 * 100, 2)}%",
            "nameC": ORANGE if alert else INK, "weight": "600" if alert else "400",
            "n": str(f["pulse_responses"]),
        })

    cap = []
    for f in sorted(m["functions"], key=lambda f: -(f["capability_month6_pass_pct"] or 0)):
        b, s = f["capability_baseline_pass_pct"], f["capability_month6_pass_pct"]
        cap.append({
            "name": f["short_name"], "b": num(b) + "%", "s": num(s) + "%",
            "bL": f"{b}%", "w": f"{round(s - b, 2)}%",
            "gain": signed(s - b), "c": ORANGE if s - b < 10 else BLUE,
        })

    v = m["value"]
    peak = max(x["net_hours"] for x in v["verified_net_by_month"])
    months = [{"m": date.fromisoformat(x["period"] + "-01").strftime("%b"),
               "v": f"{x['net_hours']:,}",
               "h": f"{round(x['net_hours'] / peak * 96, 1)}px"} for x in v["verified_net_by_month"]]

    p = m["pipeline"]
    tiers = [{"tier": t["tier"], "approved": str(t["approved"]), "proposed": str(t["proposed"]),
              "other": str(t["paused"] + t["rejected"] + t["retired"])} for t in p["by_tier_status"]]

    decisions = [{
        "what": f"Finance adoption is stalling ({num(fin['weekly_active_pct'])}%, "
                f"since week {fin['stalling_since_week']})",
        "next": "Change and Enablement drafts an intervention plan. Nothing is sent until the "
                "programme lead approves it.",
        "who": "Programme lead", "from": "Adoption Analyst"}]
    for u in v["unverified_claims"]:
        decisions.append({
            "what": f"{u['use_case_id']} {u['title']}: {u['claimed_hours']:,} hours claimed, "
                    f"{u['reason']}",
            "next": "Measure a baseline, then verify it (A6). Until then the hours are not counted.",
            "who": f"{u['owner_role']} and programme lead", "from": "Value and Risk"})
    for c in m["overdue_conditions"]:
        decisions.append({
            "what": f"{c['condition_id']} {c['condition']} ({c['use_case_title']}), "
                    f"{c['days_overdue']} days overdue",
            "next": "Complete the condition, then close it (A7).",
            "who": c["owner_role"], "from": "Value and Risk"})
    decisions.append({
        "what": f"{p['awaiting_triage']} ideas awaiting triage, "
                f"{p['awaiting_with_personal_data']} involving personal data",
        "next": "Intake and Triage applies the rules. Red tier ideas also go to the Data "
                "Protection Officer (A2).",
        "who": "Function leads", "from": "Intake and Triage"})

    risks = [{"id": r["risk_id"], "uc": r["use_case_id"], "d": r["description"],
              "score": str(r["score"]), "owner": r["owner_role"]} for r in m["risks_listed"]]

    lead_blocks = [{"h": f"{round(r / scale * 120, 1)}px", "v": num(r),
                    "c": ORANGE if i >= 3 else "#AEB8C6",
                    "wk": wk} for i, (r, wk) in enumerate(zip(
                        fin["block_rates_pct"], ["3-6", "7-10", "11-14", "15-18", "19-22", "23-26"]))]

    fm = {f["function"]: f for f in m["functions"]}
    finance_sent = next(g for g in m["functions"] if g is fin)
    firm = m["firm"]
    return {
        "asOf": long_date(m["as_of_date"]),
        "weeks": m["latest_block"]["weeks"],
        "config": m["config_version"],
        "fingerprint": m["data_fingerprint"][:12],
        "finRate": num(fin["weekly_active_pct"]) + "%",
        "finGap": num(rest_gap),
        "finWorry": num(finance_sent["worry"], 2),
        "finSafe": num(finance_sent["feel_safe"], 2),
        "finValue": num(finance_sent["see_value"], 2),
        "taxRate": num(fm["Tax"]["weekly_active_pct"]) + "%",
        "targetPct": f"{target}%",
        "leadTargetB": f"{round(target / scale * 120, 1)}px",
        "rowTargetL": f"{round(target / scale * 100, 2)}%",
        "leadBlocks": lead_blocks,
        "firmRate": num(firm["weekly_active_pct"]) + "%",
        "firmChg": signed(firm["change_points"]),
        "onTarget": f"{firm['functions_at_or_above_target']} of {len(m['functions'])}",
        "onTargetNames": ", ".join(f["short_name"] for f in sorted(m["functions"], key=lambda f: -f["weekly_active_pct"])
                                   if f["weekly_active_pct"] >= target),
        "leadAria": f"{fin['function']} weekly active rate by 4-week block: "
                    + ", ".join(num(r) + "%" for r in fin["block_rates_pct"]),
        "capBase": num(firm["capability_baseline_pass_pct"]) + "%",
        "capNow": num(firm["capability_month6_pass_pct"]) + "%",
        "capTook": f"{firm['capability_month6_took']:,}",
        "netHours": f"{v['verified_net_hours']:,}",
        "cautious": f"{v['cautious_hours']:,}", "downside": f"{v['downside_hours']:,}",
        "claimed": f"{v['verified_claimed_hours']:,}",
        "checking": f"{v['verified_checking_hours'] + v['verified_rework_hours']:,}",
        "unverified": f"{v['unverified_claimed_hours']:,}",
        "rows": rows, "sent": sent, "cap": cap, "months": months, "tiers": tiers,
        "awaiting": str(p["awaiting_triage"]), "awaitingPd": str(p["awaiting_with_personal_data"]),
        "registerTotal": str(p["register_total"]),
        "decisions": decisions, "decisionCount": str(len(decisions)),
        "risks": risks, "openRisks": str(m["open_risks"]),
        "defs": [{"name": d[1], "text": d[2], "src": d[3], "by": d[4]} for d in DEFINITIONS],
        "sources": ", ".join(s.replace("data/", "") for s in m["built_from"]),
    }


# ---------------------------------------------------------------------------
# T39: version 2. Display only: every figure below is copied from metrics["v2"].
# ---------------------------------------------------------------------------
D_BLUE, D_ORANGE, D_MUTED, D_LINE = "#9DB8FF", "#F2A477", "#A9B6CA", "#2A3954"
WHO_STYLE = {"Rules": ("#101A2B", "#9DB8FF"), "Model": ("#101A2B", "#F2A477"),
             "Model inside rules": ("#101A2B", "#F2A477"), "Person": ("#101A2B", "#EAEFF7")}
SUPPORT_STYLE = {"supported": D_BLUE, "mixed": "#E3C46B", "not_supported": D_MUTED}


def _ev(f):
    return {"text": f"{f['measure']}, {f['group']}, {f['period']}: {f['shown_as']}",
            "src": f"{f['source']} ({f['tool_call']})"}


def view_v2(m):
    v = m["v2"]
    run, plan, cp, ev, fu = v["run"], v["planning"], v["change_plan"], v["evaluation"], v["follow_up"]
    flags = plan["flags_found_by_rules"]
    invs = v["investigators"]
    done = sum(i["usable"] for i in invs)
    by_rule = sum(c["chosen_by"] == "rule" for c in plan["chosen"])
    checker = next(s["detail"] for s in v["system_check"]["steps"] if s["code"] == "S05")

    def stage(n, title, who, text):
        fg, bg = WHO_STYLE[who]
        return {"n": str(n), "title": title, "who": who, "text": text, "fg": fg, "bg": bg}

    stages = [
        stage(1, "Request routed", "Rules",
              "The fixed routing table sent the request to the pack route. A request to approve the "
              "pack was refused."),
        stage(2, "Flags raised", "Rules",
              f"{flags['top_issue']['function']} is the top issue ({flags['top_issue']['status']}); "
              f"{flags['sentiment_shifts']} sentiment shifts, {flags['capability_gaps']} capability gap, "
              f"{flags['unverified_claims']} unverified claim, {flags['overdue_conditions']} overdue "
              f"conditions, {flags['risks_listed']} risks, {flags['events']} event."),
        stage(3, "Investigations chosen", "Model inside rules",
              f"{len(plan['chosen'])} of {plan['eligible_questions']} eligible questions: {by_rule} set by "
              f"rule, {len(plan['chosen']) - by_rule} chosen by the Chief of Staff with a logged reason."),
        stage(4, "Investigators run", "Model",
              f"{len(invs)} runs, at most {run['most_at_once']} at once, each with its own context and "
              "read-only tools."),
        stage(5, "Reports checked", "Rules",
              f"Every figure must trace to a tool result. {done} reports passed; "
              f"{len(invs) - done} was blocked and shown as Not available this week."),
        stage(6, "Plan drafted", "Model",
              f"Change and Enablement drafted {cp['plan_id']} for {cp['function']} in {cp['drafts']} drafts."),
        stage(7, "Plan reviewed", "Model inside rules",
              f"Code check first ({cp['code_check_problems']} problems), then the Reviewer in a separate "
              f"context: {cp['verdicts'][-1]}, {len(cp['findings'])} minor finding."),
        stage(8, "Pack built", "Rules",
              f"Code wrote every figure. {run['figures_checked']} figures checked against their source, "
              f"{run['figures_unmatched']} unmatched."),
        stage(9, "Pack reviewed", "Model",
              f"The Chief of Staff wrote a short steer with no figures. Reviewer: "
              f"{v['pack_review']['status']}, {v['pack_review']['findings']} findings."),
        stage(10, "Approval asked", "Person",
              f"{run['pack_id']} went to the programme lead as a draft. Nothing is shared before a "
              "named person approves."),
    ]

    menu = [{"id": x["menu_id"], "q": x["question"].replace("{use_case}{function}", "{use case or function}")
             .replace("{use_case}", "{use case}"), "n": str(plan["eligible_by_menu"].get(x["menu_id"], 0))}
            for x in plan["menu"]]
    chosen = [{"slot": str(c["slot"]), "id": c["menu_id"], "about": c["about"],
               "by": "Set by rule" if c["chosen_by"] == "rule" else "Chosen by the model",
               "byC": D_BLUE if c["chosen_by"] == "rule" else D_ORANGE, "reason": (c["reason"][0].upper() + c["reason"][1:]).rstrip(".")}
              for c in plan["chosen"]]

    inv_vm = []
    for i in invs:
        ok = i["usable"]
        inv_vm.append({
            "slot": i["slot"], "tab": f"{i['menu_id']} {i['about']}",
            "status": "Complete" if ok else "Blocked by the report checker",
            "statusC": D_BLUE if ok else D_ORANGE,
            "stepsTxt": f"{i['steps']} of {i['max_steps']} steps",
            "stepsW": f"{round(i['steps'] / i['max_steps'] * 100, 1)}%",
            "tokens": f"{i['tokens_estimated']:,}",
            "question": i["question"],
            "by": "Set by rule" if i["chosen_by"] == "rule" else "Chosen by the model",
            "facts": str(i["facts_recorded"]), "toolCalls": str(i["tool_calls"]),
            "refused": str(i["tools_refused"]), "traceFile": i["trace_file"], "runId": i["run_id"],
            "tools": [{"n": str(t["step"]), "tool": t["tool"], "args": t["arguments"]} for t in i["tools"]],
            "isBlocked": not ok, "isUsable": ok,
            "problems": [{"t": p[0].upper() + p[1:]} for p in i["checker_problems"]],
            "shownAs": i["shown_on_pack_as"],
            "injection": i["instruction_like_text_flagged"],
            "notChecked": str(i["not_checked_count"]), "flagsForPeople": str(i["flags_for_people_count"]),
            "hyps": [{"rank": str(h["rank"]), "factor": h["factor"][0].upper() + h["factor"][1:],
                      "about": h["about"], "support": h["support"].replace("_", " "),
                      "supC": SUPPORT_STYLE[h["support"]], "statement": h["statement"],
                      "forE": [_ev(f) for f in h["evidence_for"]],
                      "againstE": [_ev(f) for f in h["evidence_against"]],
                      "hasAgainst": bool(h["evidence_against"]), "noAgainst": not h["evidence_against"],
                      "settle": h["would_settle"]} for h in i["hypotheses"]],
        })

    tf = v["top_finding"]
    na = v["not_available"]
    decisions2 = [{"n": str(k), "what": d["decision"], "tier": f"Tier {d['tier']}",
                   "tierName": v["decisions"]["tier_names"][str(d["tier"])], "who": d["who"],
                   "options": d["options"], "ifNot": d["if_not_decided"][0].upper() + d["if_not_decided"][1:]}
                  for k, d in enumerate(v["decisions"]["needed"], 1)]
    pending = [{"what": d["decision"], "tier": f"Tier {d['tier']}", "who": d["who"]}
               for d in v["decisions"]["also_pending"]]

    lic_peak = max(float(r["quarter_cost_gbp"]) for r in v["licence"]["rows"])
    hrs_peak = max(r["verified_net_hours"] for r in v["licence"]["rows"])
    licence = [{"name": SHORT_NAMES.get(r["function"], r["function"]),
                "cost": f"{float(r['quarter_cost_gbp']):,.0f}", "hours": f"{r['verified_net_hours']:,}",
                "costW": f"{round(float(r['quarter_cost_gbp']) / lic_peak * 100, 1)}%",
                "hoursW": f"{round(r['verified_net_hours'] / hrs_peak * 100, 1)}%",
                "to": r["capacity_redeployed_to"],
                "toC": ORANGE if r["capacity_redeployed_to"] == "Not yet stated" else INK}
               for r in v["licence"]["rows"]]

    approvals = [{"id": a["approval_id"], "type": a["type"], "tier": f"Tier {a['tier']}", "item": a["item"],
                  "by": a["requested_by"], "who": f"{a['approver_role']} ({a['approver_name']})",
                  "status": a["status"], "reason": a["reason"]} for a in v["approvals"]]
    roles = [{"name": r["name"], "kind": r["kind"], "steps": str(r["steps"]),
              "tokens": f"{r['tokens_estimated']:,}", "status": r["status"].capitalize(),
              "sC": D_ORANGE if r["status"] == "blocked" else D_MUTED} for r in v["roles"]]

    systems = [{"name": s["name"], "count": f"{s['passed']} of {s['out_of']}",
                "lo": f"{s['wilson95_low_pct']}%", "w": f"{round(s['wilson95_high_pct'] - s['wilson95_low_pct'], 1)}%",
                "dot": f"{round(100 * s['passed'] / s['out_of'], 1)}%",      # position only; the label is the count
                "range": f"{s['wilson95_low_pct']}% to {s['wilson95_high_pct']}%",
                "abst": f"{s['abstention_passed']} of {s['abstention_out_of']}",
                "false": f"{s['false_findings']} of {s['false_findings_out_of']}",
                "calls": str(s["mean_model_calls"])} for s in ev["systems"]]
    det = ev["deterministic"]
    log = v["decision_log"]

    return {
        "v2Label": v["label"],
        "steer": v["steer"],
        "decisions2": decisions2, "pending": pending, "hasPending": bool(pending),
        "tfFactor": tf["factor"][0].upper() + tf["factor"][1:], "tfAbout": tf["about"],
        "tfSupport": tf["support"], "tfStatement": tf["statement"],
        "tfFor": _ev(tf["evidence_for"]), "tfAgainst": _ev(tf["evidence_against"]),
        "tfSettle": tf["would_settle"],
        "notAvail": [{"t": f"{n['menu_id']} {n['about']}", "why": n["why"][0].upper() + n["why"][1:]} for n in na],
        "hasNotAvail": bool(na),
        "licence": licence, "licQuarter": v["licence"]["quarter"],
        "fuFn": fu["function"], "fuWeek": str(fu["approval_week"]),
        "fuBase": fu["baseline_weeks"], "fuComp": fu["comparison_weeks"],
        "fuF0": f"{fu['function_baseline_pct']}%", "fuF1": f"{fu['function_comparison_pct']}%",
        "fuR0": f"{fu['rest_of_firm_baseline_pct']}%", "fuR1": f"{fu['rest_of_firm_comparison_pct']}%",
        "fuFchg": signed(fu["function_change_points"]), "fuRchg": signed(fu["rest_of_firm_change_points"]),
        "fuDiff": num(fu["difference_points"]), "fuThr": str(fu["threshold_points"]),
        "fuResult": fu["result"], "fuCaveat": fu["caveat"],
        "runId": run["pack_run_id"], "packId": run["pack_id"],
        "checkTxt": f"{v['system_check']['passed']} of {v['system_check']['out_of']}",
        "modelRuns": str(run["model_runs"]), "retries": str(run["retries"]),
        "atOnce": f"{run['most_at_once']} of {run['max_at_once_allowed']}",
        "tokens": f"{run['tokens_estimated']:,}", "tokenShare": f"{run['token_share_pct']}%",
        "tokenLimit": f"{run['token_limit']:,}",
        "figChecked": str(run["figures_checked"]), "figUnmatched": str(run["figures_unmatched"]),
        "checkerTxt": checker.replace(" checks pass", ""),
        "stages": stages, "menu": menu, "chosen": chosen,
        "eligible": str(plan["eligible_questions"]), "runsAllowed": str(plan["runs_allowed"]),
        "modelMay": str(plan["model_may_choose"]), "dropped": str(plan["choices_dropped_by_code"]),
        "invs": inv_vm, "roles": roles,
        "cpId": cp["plan_id"], "cpFn": cp["function"], "cpHyp": cp["starting_hypothesis"],
        "cpPath": cp["pathway"], "cpDrafts": str(cp["drafts"]), "cpCode": str(cp["code_check_problems"]),
        "cpVerdict": cp["verdicts"][-1].capitalize(),
        "cpFindings": ", ".join(f"1 {f['severity']} finding on {f['type']}" for f in cp["findings"]) or "no findings",
        "cpInjection": cp["planted_instruction_ignored"], "cpPlaceholder": cp["job_promise_placeholder_kept"],
        "prVerdict": v["pack_review"]["status"].capitalize(), "prFindings": str(v["pack_review"]["findings"]),
        "prRounds": str(v["pack_review"]["rounds"]),
        "approvals": approvals, "wrongRefused": v["wrong_approver_refused"],
        "triage": v["triage"]["recommendation"],
        "logRows": str(log["rows"]),
        "logTypes": ", ".join(f"{n} {t.lower()} entries" for t, n in log["by_type"].items()),
        "systems": systems, "evReading": ev["reading"],
        "rtHeld": f"{ev['red_team']['held']} of {ev['red_team']['out_of']}", "rtWeak": str(ev["red_team"]["weak_tests"]),
        "rvFaulty": "{} of {}".format(*ev["reviewer"]["faulty_failed"]),
        "rvSound": "{} of {}".format(*ev["reviewer"]["sound_passed"]),
        "evFixRound": ev["fix_round"],
        "detTriage": "{} of {}".format(*det["triage"]), "detRouting": "{} of {}".format(*det["routing"]),
        "detData": "{} of {}".format(*det["data_files"]), "detUnit": str(det["unit_tests_ran"]),
        "v2Sources": "; ".join(v["built_from"]),
    }


def main():
    with open(DASH / "dashboard_metrics.json", encoding="utf-8") as f:
        metrics = json.load(f)
    vm = view(metrics)
    vm.update(view_v2(metrics))
    template = (DASH / "Main.dc.template.html").read_text(encoding="utf-8")
    payload = json.dumps(vm, ensure_ascii=False).replace("</", "<\\/")
    page = template.replace("__VIEW_JSON__", payload)
    (DASH / "Main.dc.html").write_text(page, encoding="utf-8", newline="\n")
    with open(DASH / "metric_definitions.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["metric_id", "name", "definition", "source", "produced_by"])
        w.writerows(DEFINITIONS)
    print(f"Wrote dashboard/Main.dc.html ({len(page):,} characters) and "
          f"dashboard/metric_definitions.csv ({len(DEFINITIONS)} metrics)")


if __name__ == "__main__":
    main()
