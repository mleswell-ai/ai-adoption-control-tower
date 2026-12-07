"""
The four-week follow-up check (T34; design spec 8.3).

For an intervention approved at A3 in week W for one function:
  baseline window   = the 4 weeks before W
  comparison window = the 4 weeks after W
  statistic         = the function's change in mean weekly active rate between
                      the windows, minus the same change for the rest of the
                      firm, in percentage points. All four rates are shown.
"Moved" means at least 3 points in the function's favour (a judgement call,
set in config_v2.json); anything less is "did not move". Never "worked".

This is a comparison, not proof of cause. A function chosen because it was low
tends to rise anyway (regression to the mean), and nothing here rules out
other changes in the same weeks. A staggered rollout, in which functions start
at different times, would be the stronger design; it is named, not built.
Sources and strength ratings are in INVESTIGATOR.md.

  python tower.py follow-up --function Finance --approval-week 27 --data snapshots/week_32

Standard-library Python only.
"""

from pathlib import Path

from core import runtime
from core.runtime import PROJECT_DIR
from tools.investigator import FUNCTIONS, Data

CAVEAT = "This is a comparison, not proof of cause."


def follow_up(data_root, function, approval_week, settings):
    if function not in FUNCTIONS:
        raise ValueError(f"unknown function {function!r}")
    n_base, n_comp = settings["baseline_weeks"], settings["comparison_weeks"]
    baseline = list(range(approval_week - n_base, approval_week))
    comparison = list(range(approval_week + 1, approval_week + 1 + n_comp))
    data = Data(data_root)
    active, _ = data.usage
    base = {"function": function, "approval_week": approval_week,
            "baseline_weeks": f"{baseline[0]} to {baseline[-1]}",
            "comparison_weeks": f"{comparison[0]} to {comparison[-1]}", "caveat": CAVEAT}
    missing = [w for w in baseline + comparison if w not in active]
    if missing:
        return dict(base, status="insufficient_data",
                    reason=f"not due yet: usage for week(s) {missing[0]} to {missing[-1]} "
                           "is not in this snapshot")
    inside = {sid for sid, s in data.staff.items() if s["function"] == function}
    outside = set(data.staff) - inside

    def rate(people, weeks):
        return 100.0 * sum(len(people & active[w]) for w in weeks) / (len(people) * len(weeks))

    f0, f1 = rate(inside, baseline), rate(inside, comparison)
    r0, r1 = rate(outside, baseline), rate(outside, comparison)
    difference = round((f1 - f0) - (r1 - r0), 1)
    moved = difference >= settings["moved_threshold_points"]
    return dict(base, status="complete",
                function_baseline_pct=round(f0, 1), function_comparison_pct=round(f1, 1),
                rest_of_firm_baseline_pct=round(r0, 1), rest_of_firm_comparison_pct=round(r1, 1),
                function_change_points=round(f1 - f0, 1), rest_of_firm_change_points=round(r1 - r0, 1),
                difference_points=difference, threshold_points=settings["moved_threshold_points"],
                result="moved" if moved else "did not move")


def render(r):
    lines = [f"Follow-up check: {r['function']}, intervention approved in week {r['approval_week']}",
             "Synthetic data - Fictional Services (a fictional organisation)."]
    if r["status"] != "complete":
        return "\n".join(lines + [f"Insufficient data: {r['reason']}", r["caveat"]])
    return "\n".join(lines + [
        f"Weekly active rate, weeks {r['baseline_weeks']} then weeks {r['comparison_weeks']}:",
        f"  {r['function']}: {r['function_baseline_pct']}% then {r['function_comparison_pct']}% "
        f"(change {r['function_change_points']} points)",
        f"  Rest of the firm: {r['rest_of_firm_baseline_pct']}% then "
        f"{r['rest_of_firm_comparison_pct']}% (change {r['rest_of_firm_change_points']} points)",
        f"Difference: {r['difference_points']} points; threshold {r['threshold_points']} points.",
        f"Result: {r['result']}.",
        r["caveat"] + " A function chosen because it was low tends to rise anyway. "
        "A staggered rollout would be the stronger test."])


def main(args, out=print):
    def opt(name):
        return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else None
    try:
        settings = runtime.load_config_v2(PROJECT_DIR)["follow_up"]
        root = PROJECT_DIR / opt("--data") if opt("--data") else PROJECT_DIR
        out(render(follow_up(Path(root), opt("--function"), int(opt("--approval-week")), settings)))
    except (TypeError, ValueError, KeyError, OSError, runtime.RuntimeConfigError) as e:
        out("Usage: python tower.py follow-up --function Finance --approval-week 27 "
            f"[--data snapshots/week_32]\n{type(e).__name__}: {e}")
        return 2
    return 0
