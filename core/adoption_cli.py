"""
Command-line front end for the Adoption Analyst (T10).

    python tower.py adoption                  the numbers behind the Adoption summary card
    python tower.py adoption --json           the same, as JSON (what Claude reads)
    python tower.py adoption --roles Finance  usage and sentiment by role level in one
                                              function, with small groups suppressed
    python tower.py adoption --sensitivity    which functions would be flagged as stalling
                                              at neighbouring thresholds
    python tower.py adoption --log            also record the summary in the Decision Log
                                              as a Recommendation (Pending)

Kept in its own file so tower.py only needs one line per command.
Standard-library Python only.
"""

import json

from core import adoption


def _pct(v):
    return "-" if v is None else f"{v:.1f}%"


def _pts(v):
    return "-" if v is None else f"{v:+.1f}"


def text_summary(r):
    u, s = r["usage"], r["sentiment"]
    target = r["settings"]["adoption_target"]
    out = [f"ADOPTION SUMMARY - {r['organisation']} - SYNTHETIC DATA",
           f"As of {r['as_of_date']}. Latest 4 weeks: weeks {u['latest_block']['weeks']} "
           f"(from {u['latest_block']['from']}); previous: weeks {u['previous_block']['weeks']}.",
           f"Adoption target: {target:.1f}% weekly active. Firm: {_pct(u['firm']['latest_rate_pct'])} "
           f"(previous {_pct(u['firm']['previous_rate_pct'])}, change {_pts(u['firm']['change_points'])} points).",
           "",
           f"{'Function':<36}{'Staff':>6}{'Latest':>9}{'Prev':>8}{'Change':>8}{'vs rest':>9}"
           f"{'Champions':>11}  Status"]
    champ = {c["function"]: c for c in r["champions"]}
    for g in u["groups"]:
        c = champ.get(g["group"], {})
        if "latest_rate_pct" not in g:
            out.append(f"{g['group']:<36}{'':>6}  {g['status']}")
            continue
        status = g["status"]
        if status == "Stalling":
            status += f" since week {g['stalling_since_week']} ({g['stalling_since_date']})"
        out.append(f"{g['group']:<36}{g['headcount']:>6}{_pct(g['latest_rate_pct']):>9}"
                   f"{_pct(g['previous_rate_pct']):>8}{_pts(g['change_points']):>8}"
                   f"{_pts(g['gap_to_rest_points']):>9}{_pct(c.get('coverage_pct')):>11}  {status}")
    out.append("")
    out.append("Champions vs other staff, latest 4 weeks (only where both groups are big enough):")
    for c in r["champions"]:
        if "champion_active_rate_pct" in c:
            out.append(f"  {c['function']}: champions {_pct(c['champion_active_rate_pct'])}, "
                       f"other staff {_pct(c['other_staff_active_rate_pct'])}")
    out.append("")
    if "insufficient" in s:
        out.append("Pulse survey: " + s["insufficient"])
    else:
        out.append(f"Pulse survey: {s['latest_month']} compared with {s['earlier_month']} "
                   "(average score, 1 to 5; SE = standard error of the change).")
    for g in s["groups"]:
        if "measures" not in g:
            out.append(f"  {g['group']}: {g['status']}")
            continue
        notes = []
        for m, v in g["measures"].items():
            if v["flag"] != "No notable change":
                notes.append(f"{v['label']} {v['earlier']:.2f} -> {v['latest']:.2f} "
                             f"({v['change']:+.2f}, SE {v['standard_error']:.2f}; rest of firm "
                             f"{v['rest_of_firm_latest']:.2f}): {v['flag']}")
        out.append(f"  {g['group']} (n={g['responses_earlier']} then {g['responses_latest']}): "
                   + ("; ".join(notes) if notes else "no notable change"))
    out.append("")
    h = r["headlines"]
    out.append("Stalling: " + (", ".join(h["stalling"]) or "none")
               + ". Watch: " + (", ".join(h["watch"]) or "none")
               + ". Leading: " + (", ".join(h["leading"]) or "none") + ".")
    out.append("Sources: " + ", ".join(r["sources"]) + f". Config version {r['config_version']}; "
               f"data fingerprint {r['data_fingerprint']}.")
    return "\n".join(out)


def text_roles(r):
    out = [r["card"] + " - SYNTHETIC DATA",
           f"As of {r['as_of_date']}. Groups under {r['min_group_size']} people or responses "
           "are not shown.", r["note"], "",
           f"Usage, weeks {r['usage']['latest_block']['weeks']} vs {r['usage']['previous_block']['weeks']}:"]
    for g in r["usage"]["groups"]:
        if "latest_rate_pct" in g:
            out.append(f"  {g['group']:<10} {g['headcount']:>4} staff  {_pct(g['latest_rate_pct'])} "
                       f"(previous {_pct(g['previous_rate_pct'])}, {_pts(g['change_points'])})")
        else:
            out.append(f"  {g['group']:<10} {g['status']}")
    s = r["sentiment"]
    if "insufficient" in s:
        out.append("\nPulse: " + s["insufficient"])
        return "\n".join(out)
    out.append(f"\nPulse, {s['latest_month']} vs {s['earlier_month']}:")
    for g in s["groups"]:
        if "measures" in g:
            parts = [f"{v['label']} {v['earlier']:.2f} -> {v['latest']:.2f}"
                     for v in g["measures"].values()]
            out.append(f"  {g['group']:<10} n={g['responses_latest']}: " + "; ".join(parts))
        else:
            out.append(f"  {g['group']:<10} {g['status']}")
    return "\n".join(out)


def _log(result, request="Adoption summary", project_dir=None):
    from core import decision_log
    from pathlib import Path
    h = result["headlines"]
    u = result["usage"]
    stalls = []
    for g in u["groups"]:
        if g.get("status") == "Stalling":
            stalls.append(f"{g['group']} stalling since week {g['stalling_since_week']} "
                          f"({g['latest_rate_pct']:.1f}% vs target "
                          f"{result['settings']['adoption_target']:.1f}%)")
    recommendation = ("; ".join(stalls) or "No function stalling") + \
        ". Leading: " + (", ".join(h["leading"]) or "none") + "."
    s = result["sentiment"]
    pulse = (f"pulse_monthly.csv {s['earlier_month']} and {s['latest_month']}"
             if "latest_month" in s else "pulse_monthly.csv insufficient")
    evidence = (f"usage_weekly.csv weeks {u['previous_block']['weeks']} and "
                f"{u['latest_block']['weeks']}; {pulse}; as of {result['as_of_date']}")
    where = {} if project_dir is None else {
        "path": Path(project_dir) / "data" / "decision_log.csv", "project_dir": project_dir}
    row = decision_log.append_entry(
        request=request, agent="Adoption Analyst", entry_type="Recommendation",
        human_decision="Pending", recommendation=recommendation, evidence=evidence, **where)
    return row["log_id"]


def main(args):
    known = {"--json", "--roles", "--sensitivity", "--log"}
    unknown = [a for a in args if a.startswith("--") and a not in known]
    if unknown:
        print("Unknown option: " + ", ".join(unknown) + ". " + __doc__.split("Kept in")[0].strip())
        return 2
    try:
        if "--sensitivity" in args:
            grid = adoption.sensitivity()
            print("Functions flagged as stalling at each pair of thresholds "
                  "(the chosen setting is marked *):")
            cfg = adoption.load_settings(adoption.load_config())["stall_rule"]
            for g in grid:
                mark = "*" if (g["min_fall_points"] == cfg["min_fall_points"] and
                               g["min_gap_to_rest_points"] == cfg["min_gap_to_rest_points"]) else " "
                print(f" {mark} fall >= {g['min_fall_points']} points, gap >= "
                      f"{g['min_gap_to_rest_points']} points: {', '.join(g['stalling']) or 'none'}")
            return 0
        if "--roles" in args:
            i = args.index("--roles")
            if i + 1 >= len(args):
                print("Give a function after --roles, for example: --roles Finance")
                return 2
            result = adoption.analyse_roles(" ".join(a for a in args[i + 1:] if not a.startswith("--")))
            print(json.dumps(result, indent=2) if "--json" in args else text_roles(result))
            return 0
        result = adoption.analyse()
        print(json.dumps(result, indent=2) if "--json" in args else text_summary(result))
        if "--log" in args:
            print(f"\nRecorded in the Decision Log as {_log(result)} (Recommendation, Pending).")
        return 0
    except adoption.AdoptionError as e:
        print("STOPPED: " + str(e))
        return 1
