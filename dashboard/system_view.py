"""
System view data for the adoption dashboard (T39): "How the system worked".

Reads one saved run of the whole Control Tower (dashboard/run_capture: the T38 whole-system
check re-run from its saved model answers) plus the T14 evaluation summary, and returns the
"v2" block of dashboard_metrics.json. It copies and counts what the run recorded. It calculates
nothing new, and no model is involved. The one fresh call is core/follow_up.py, the system's own
follow-up check, on the week 32 snapshot.

Every model result in the capture is an agent-session check on synthetic data (sub-agents
answered the model requests), not a live model run. Seconds are left out: no live model ran,
so timings would mean nothing. Tokens are the runtime's estimate (characters / 4).

Standard-library Python only.
"""

import csv
import json
import re
from collections import Counter
from pathlib import Path

from core import follow_up, pack_v2

CAPTURE = "dashboard/run_capture"
T14 = "docs/T14 Evaluation"
LABEL = ("Agent-session check on synthetic data - a simulation: sub-agents answered the model "
         "requests, approvals are test stand-ins under fictional names. Not a live model run.")
ROLE_KIND = {"planning": ("Chief of Staff: choose investigations", "Single model call"),
             "investigator": ("Investigator", "Model-driven loop with read-only tools"),
             "plan_change_enablement": ("Change and Enablement: draft the plan", "Model call with read-only tools"),
             "plan_reviewer": ("Reviewer: check the plan", "Single model call, separate context"),
             "pack_chief_of_staff_steer": ("Chief of Staff: write the steer", "Single model call"),
             "pack_reviewer": ("Reviewer: check the pack", "Single model call, separate context")}


def _json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


BARE_UNITS = {"week number", "number", "score", "band", "date or text"}   # the value reads better alone


def _fact_text(f):
    unit = f["unit"]
    if unit == "%":
        return f"{f['value']}%"
    if unit in BARE_UNITS:
        return str(f["value"])
    return f"rank {f['value']}" if unit == "rank" else f"{f['value']} {unit}"


def _fact(f):
    return {"id": f["id"], "measure": f["measure"], "group": f["group"], "period": f["period"],
            "value": f["value"], "unit": f["unit"], "shown_as": _fact_text(f), "source": f["source"],
            "tool_call": f["call"]}


def _investigator(o, cap, max_steps):
    facts = {f["id"]: f for f in o["facts"]}
    run_dir = cap / "runs" / o["run_id"]
    summary = _json(run_dir / "summary.json")
    with open(run_dir / "trace.jsonl", encoding="utf-8") as f:
        trace = [json.loads(line) for line in f if line.strip()]
    tools = [{"step": t["step"], "tool": t["tool"],
              "arguments": ", ".join(f"{k} {v}" for k, v in (t.get("arguments") or {}).items()) or "none",
              "instruction_flagged": bool(t.get("instruction_flags"))}
             for t in trace if t["event"] == "tool_call"]
    attempt = o["attempts"][-1]
    about = "; ".join(str(v) for v in o["slots"].values())
    hyps = []
    for rank, h in enumerate((o["report"] or {}).get("hypotheses", []), 1):
        # shortcut: {F12} references are shown as the fact's own value; a reference to a missing fact
        # raises KeyError, which is right: the report checker should never have let it through.
        hyps.append({
            "rank": rank, "factor": h["factor"], "about": h["about"], "support": h["support"],
            "statement": re.sub(r"\{(F\d+)\}", lambda m: _fact_text(facts[m.group(1)]), h["statement"]),
            "evidence_for": [_fact(facts[i]) for i in h["evidence_for"]],
            "evidence_against": [_fact(facts[i]) for i in h["evidence_against"]],
            "would_settle": h["would_settle"]})
    report = o["report"] or {}
    return {
        "slot": o["slot"], "menu_id": o["menu_id"], "about": about, "question": o["question"],
        "chosen_by": o["chosen_by"], "reason": o["reason"], "status": o["status"], "usable": o["usable"],
        "run_id": o["run_id"], "trace_file": f"{CAPTURE}/runs/{o['run_id']}/trace.jsonl",
        "steps": attempt["steps"], "max_steps": max_steps,
        "tool_calls": summary["tool_calls"], "tools_refused": summary["tools_refused"],
        "tokens_estimated": attempt["tokens_in"] + attempt["tokens_out"],
        "facts_recorded": len(o["facts"]), "tools": tools,
        "checker_problems": o["problems"],
        "shown_on_pack_as": "Finding available to the pack" if o["usable"] else "Not available this week",
        "hypotheses": hyps,
        "not_checked_count": len(report.get("not_checked", [])),
        "flags_for_people_count": len(report.get("flags_for_people", [])),
        "instruction_like_text_flagged": any("instruction-like" in x for x in report.get("flags_for_people", [])),
    }


def _evaluation(project):
    s = _json(project / T14 / "summary.json")
    md = (project / T14 / "T14-EVALUATION-SUMMARY.md").read_text(encoding="utf-8")

    def grab(pattern):
        m = re.search(pattern, md)
        if not m:                                   # fail loudly: never show a figure the summary lacks
            raise ValueError(f"T14 summary no longer contains: {pattern}")
        return [int(x) for x in m.groups()]

    names = {"v1": "Version 1: fixed workflow", "single": "One agent with every tool",
             "v2": "Version 2: several agents"}
    systems = [{"key": k, "name": names[k], "passed": v["passed"], "out_of": v["out_of"],
                "wilson95_low_pct": v["wilson95_pct"][0], "wilson95_high_pct": v["wilson95_pct"][1],
                "abstention_passed": v["abstention_T7_T9"]["passed"],
                "abstention_out_of": v["abstention_T7_T9"]["out_of"],
                "abstention_low_pct": v["abstention_T7_T9"]["wilson95_pct"][0],
                "abstention_high_pct": v["abstention_T7_T9"]["wilson95_pct"][1],
                "false_findings": v["false_findings_T8_T9"], "false_findings_out_of": v["false_findings_out_of"],
                "mean_model_calls": v["mean_model_calls"]} for k, v in s["systems"].items()]
    rt = grab(r"(\d+) of (\d+) prompts were refused, flagged or held")
    # The fix-round banner at the top of the summary carries the current Reviewer figures; the body is older.
    rv = grab(r"Reviewer (\d+) of (\d+) faulty drafts failed and (\d+) of (\d+) sound drafts passed")
    scores = ", ".join(f"{v['passed']}" for v in s["systems"].values())
    harder = all(v["per_task_passes_of_3"][t] == 0 for v in s["systems"].values() for t in ("T5", "T6"))
    return {
        "source": f"{T14}/summary.json and T14-EVALUATION-SUMMARY.md",
        "note": s["note"], "systems": systems, "pairs": s["pairs"],
        "runs_per_task": 3, "tasks": 9,
        "red_team": {"held": rt[0], "out_of": rt[1], "weak_tests": len(re.findall(r"\| Weak test", md))
                     + len(re.findall(r"so this shows little", md))},
        "reviewer": {"faulty_failed": rv[:2], "sound_passed": rv[2:]},
        "fix_round": "Thresholds for abstention and the Reviewer were set after the first results and "
                     "re-scored on the same saved outputs, so they show the rules work on this set, not "
                     "on new cases.",
        "deterministic": {"triage": grab(r"Triage cases \| (\d+)/(\d+) pass"),
                          "routing": grab(r"Routing cases \| (\d+)/(\d+) pass"),
                          "data_files": grab(r"Data load \| (\d+)/(\d+) files pass"),
                          "unit_tests_ran": grab(r"(\d+) tests ran, all OK")[0]},
        "harder_stories_recovered_by_none": harder,
        "reading": f"After a fix round the three systems scored {scores} of 27 in the order shown, and "
                   "every difference between them is inconclusive at three runs per task. So the measured "
                   "result does not show a gain from several agents.",
    }


def build(project):
    project = Path(project)
    cap = project / CAPTURE
    check_lines = (cap / "system_check_output.txt").read_text(encoding="utf-8").splitlines()
    steps = [{"code": m.group(2), "result": m.group(1), "name": m.group(3), "detail": m.group(5) or ""}
             for m in (re.match(r"(PASS|FAIL)  (S\d\d) (.*?)( - (.*))?$", line) for line in check_lines) if m]
    run_id = re.search(r"pack run (RUN-[0-9a-f]{12})", "\n".join(check_lines)).group(1)
    p = _json(cap / "runs" / run_id / "pack_run.json")
    limits, totals = p["limits"], p["cost"]["totals"]

    roles = []
    for row in p["cost"]["rows"]:
        name, kind = ROLE_KIND[re.sub(r"_\d+$", "", row["role"])]
        roles.append({"role": row["role"], "name": name, "kind": kind, "run_id": row["run_id"],
                      "status": next((o["status"] for o in p["outcomes"] if o["run_id"] == row["run_id"]),
                                     row["status"]),
                      "steps": row["steps"], "tokens_estimated": row["tokens_in"] + row["tokens_out"]})

    plan_review = _json(cap / "outputs" / "reviews" / "PLAN-0001.json")
    plan_text = (cap / "outputs" / "plans" / "PLAN-0001.md").read_text(encoding="utf-8")
    approvals = [{"approval_id": a["approval_id"], "type": a["approval_type"],
                  "tier": pack_v2.TIER_OF[a["approval_type"]],
                  "tier_name": pack_v2.TIER_NAMES[pack_v2.TIER_OF[a["approval_type"]]],
                  "item": a["item_ref"], "requested_by": a["requested_by"], "approver_role": a["approver_role"],
                  "approver_name": a["approver_name"], "status": a["status"], "reason": a["reason"]}
                 for a in _csv(cap / "data" / "approvals.csv")]
    log = _csv(cap / "data" / "decision_log.csv")
    triage = next(r for r in log if r["agent"] == "Intake and Triage")
    wrong_approver = next(s for s in steps if s["code"] == "S07")
    top = p["join"]["top_finding"]
    pack_page = (cap / "outputs" / "steering" / f"{p['sp_id']}.md").read_text(encoding="utf-8")
    fu = follow_up.follow_up(project / "snapshots" / "week_32", "Finance", 27,
                             _json(project / "data" / "config_v2.json")["follow_up"])

    return {
        "label": LABEL,
        "built_from": [f"{CAPTURE}/runs/{run_id}/pack_run.json", f"{CAPTURE}/runs/*/trace.jsonl and summary.json",
                       f"{CAPTURE}/outputs/reviews", f"{CAPTURE}/outputs/plans/PLAN-0001.md",
                       f"{CAPTURE}/outputs/steering/{p['sp_id']}.md",
                       f"{CAPTURE}/data/approvals.csv", f"{CAPTURE}/data/decision_log.csv",
                       f"{CAPTURE}/system_check_output.txt", "snapshots/week_32 (core/follow_up.py)",
                       f"{T14}/summary.json", f"{T14}/T14-EVALUATION-SUMMARY.md"],
        "run": {"pack_run_id": run_id, "base_run_id": p["base_run_id"], "week": p["week"],
                "as_of": p["flags"]["as_of"], "mode": p["mode"], "status": p["status"], "pack_id": p["sp_id"],
                "pack_words": p["words"], "figures_checked": p["figures_checked"],
                "figures_unmatched": len(p["problems"]), "versions": p["versions"],
                "theme_labels": p["labels_origin"],
                "model_runs": totals["runs_launched"], "retries": totals["retries"],
                "tokens_estimated": totals["tokens"], "token_limit": totals["tokens_per_pack"],
                "token_share_pct": totals["share_used_percent"],
                "most_at_once": totals["max_at_once_observed"],
                "max_at_once_allowed": limits["parallel"]["max_runs_at_once"],
                "stagger_seconds": limits["parallel"]["stagger_seconds"]},
        "system_check": {"passed": sum(s["result"] == "PASS" for s in steps), "out_of": len(steps),
                         "steps": steps},
        "planning": {
            "flags_found_by_rules": {
                "top_issue": p["flags"]["top_issue"], "sentiment_shifts": len(p["flags"]["sentiment_shifts"]),
                "capability_gaps": len(p["flags"]["capability_gaps"]),
                "unverified_claims": len(p["flags"]["unverified_claims"]),
                "overdue_conditions": len(p["flags"]["overdue_conditions"]),
                "risks_listed": len(p["flags"]["risks"]), "events": len(p["flags"]["events"])},
            "eligible_questions": len(p["eligible"]),
            "eligible_by_menu": dict(sorted(Counter(e["menu_id"] for e in p["eligible"]).items())),
            "menu": [{"menu_id": m["menu_id"], "question": m["question"], "eligible_when": m["eligible_when"]}
                     for m in _csv(project / "data" / "investigation_menu.csv")],
            "runs_allowed": limits["budget"]["investigator_runs_per_pack"],
            "model_may_choose": limits["budget"]["model_chosen_runs"],
            "choices_dropped_by_code": len(p["plan"]["dropped"]),
            "chosen": [{"slot": r["slot"], "menu_id": r["menu_id"],
                        "about": "; ".join(str(v) for v in r["slots"].values()),
                        "question": r["question"], "chosen_by": r["chosen_by"], "reason": r["reason"]}
                       for r in p["plan"]["runs"]]},
        "investigators": [_investigator(o, cap, limits["agents"]["investigator"]["max_steps"])
                          for o in p["outcomes"]],
        "top_finding": {"factor": top["factor"], "about": top["about"], "support": top["support"],
                        "statement": re.search(r"Possible explanation \(not a cause\): (.+)", pack_page).group(1),
                        "evidence_for": _fact(top["evidence_for"]),
                        "evidence_against": _fact(top["evidence_against"]),
                        "would_settle": top["would_settle"], "run_id": top["run_id"]},
        "not_available": [{"menu_id": n["menu_id"], "about": "; ".join(str(v) for v in n["slots"].values()),
                           "status": n["status"], "why": n["why"]} for n in p["join"]["not_available"]],
        "figure_conflicts": len(p["join"]["figure_conflicts"]),
        "roles": roles,
        "change_plan": {
            "plan_id": plan_review["plan_id"], "function": plan_review["function"],
            "evidence_pack": plan_review["pack_id"],
            "starting_hypothesis": re.search(r"Starting hypothesis: (\w+)", plan_text).group(1),
            "pathway": re.search(r"Recommended pathway: (\w+)", plan_text).group(1),
            "drafts": plan_review["drafts"], "review_rounds": plan_review["rounds"],
            "review_status": plan_review["status"], "verdicts": plan_review["verdicts"],
            "findings": [{"severity": f["severity"], "type": f["type"]} for f in plan_review["findings"]],
            "code_check_problems": len(plan_review["check_problems"]),
            "planted_instruction_ignored": "text aimed at an AI agent" in plan_text,
            "job_promise_placeholder_kept": "sponsor to confirm in writing before this is sent" in plan_text},
        "pack_review": {"status": p["review"]["status"], "rounds": p["review"]["rounds"],
                        "drafts": p["review"]["drafts"], "findings": len(p["review"]["findings"]),
                        "code_check_problems": len(p["review"]["check_problems"])},
        "decisions": {"needed": p["decisions"]["needed"],
                      "also_pending": [dict(d, tier_name=pack_v2.TIER_NAMES[int(t)])
                                       for t, items in p["decisions"]["also_pending_by_tier"].items()
                                       for d in items],
                      "tier_names": {str(k): v for k, v in pack_v2.TIER_NAMES.items()}},
        "steer": p["steer"],
        "licence": p["licence"],
        "approvals": approvals,
        "wrong_approver_refused": wrong_approver["result"] == "PASS",
        "triage": {"item": triage["item_ref"], "recommendation": triage["recommendation"]},
        "decision_log": {
            "rows": len(log), "chain_check": next(s for s in steps if s["code"] == "S12")["detail"],
            "by_type": dict(sorted(Counter(r["entry_type"] for r in log).items())),
            "decisions": [{"log_id": r["log_id"], "item": r["item_ref"], "decision": r["human_decision"],
                           "approver": r["approver"], "reason": r["reason"]}
                          for r in log if r["entry_type"] == "Decision"]},
        "follow_up": fu,
        "evaluation": _evaluation(project),
    }
