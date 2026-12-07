"""
Learning pathway (T11): picks Bronze, Silver or Gold for a group from its
tested capability, using fixed bands in config.json.

Why tested capability, not attendance: how much people liked training is
almost unrelated to how much they learned (Alliger et al., 1997, Personnel
Psychology, meta-analysis), so the pathway is chosen from the scenario
diagnostic's pass rate (capability_results.csv), never from course
completions (design spec Section 17, D14).

The pathway is the next step for most of the group:
  Bronze  - pass rate below bronze_below: most people have not yet shown safe,
            basic use, so foundations first (data rules, spotting errors,
            knowing when not to use AI).
  Silver  - pass rate from bronze_below up to gold_from: role-based practice
            on the group's own tasks, including an error to find.
  Gold    - pass rate at or above gold_from: enough capability to grow
            builders and reviewers in the group.
Champions follow the Gold track whatever the band (90-day pack, T6).

The band edges (40 and 65) are judgement calls (decision T11-D3): no source
sets them. They were chosen with sight of the synthetic data, so a real
roll-out fixes them on baseline data before looking at results, and changes
them only through approval A8.

Small groups: a pass rate is reported only if at least min_group_size people
took the diagnostic. For a part of a function (for example its managers),
the rest of the function must also be at least min_group_size, otherwise the
part could be worked out by subtraction from the function total
(Government Analysis Function, 2026, statistical disclosure control).

Standard-library Python only.
"""

from collections import defaultdict
from pathlib import Path

from core import adoption

WAVE_NOW, WAVE_BEFORE = "Month6", "Baseline"
BANDS_HELP = ("pathway_bands must be an object with whole numbers bronze_below and "
              "gold_from, where 0 < bronze_below < gold_from <= 100")


class PathwayError(Exception):
    """Raised when the pathway cannot be chosen. Nothing is guessed."""


def load_bands(config):
    bands = config.get("pathway_bands")
    if not isinstance(bands, dict):
        raise PathwayError("pathway_bands is not set in config.json. " + BANDS_HELP)
    lo, hi = bands.get("bronze_below"), bands.get("gold_from")
    if not all(isinstance(v, int) and not isinstance(v, bool) for v in (lo, hi)):
        raise PathwayError(BANDS_HELP)
    if not 0 < lo < hi <= 100:
        raise PathwayError(BANDS_HELP)
    return {"bronze_below": lo, "gold_from": hi}


def band_for(rate, bands):
    """Bronze, Silver or Gold for a pass rate (per cent)."""
    if rate < bands["bronze_below"]:
        return "Bronze"
    if rate < bands["gold_from"]:
        return "Silver"
    return "Gold"


def _rate(passed, tested):
    return adoption.rnd(100.0 * passed / tested, 1) if tested else None


def capability(function, role_levels=None, project_dir=adoption.PROJECT_DIR, config=None):
    """Pass rates for a function (or some of its role levels), the rest of the
    firm, and the change since baseline. Returns a dictionary; groups that are
    too small carry a 'status' instead of figures."""
    config = config or adoption.load_config(project_dir)
    settings = adoption.load_settings(config)
    min_group = settings["min_group_size"]
    staff = {s["staff_id"]: s for s in adoption.read_csv(
        Path(project_dir) / "data" / "staff.csv")}
    rows = adoption.read_csv(Path(project_dir) / "data" / "capability_results.csv")
    if function not in {s["function"] for s in staff.values()}:
        raise PathwayError(f"unknown function '{function}'")

    def in_group(sid):
        s = staff.get(sid)
        if not s or s["function"] != function:
            return False
        return role_levels is None or s["role_level"] in role_levels

    counts = defaultdict(lambda: [0, 0])          # (scope, wave) -> [tested, passed]
    for r in rows:
        if r.get("wave") not in (WAVE_NOW, WAVE_BEFORE) or r.get("passed") not in ("Y", "N"):
            continue
        s = staff.get(r["staff_id"])
        if s is None:
            continue
        if in_group(r["staff_id"]):
            scope = "group"
        elif s["function"] == function:
            scope = "rest_of_function"
        else:
            scope = "rest_of_firm"
        counts[(scope, r["wave"])][0] += 1
        counts[(scope, r["wave"])][1] += r["passed"] == "Y"

    def summary(scope):
        now_t, now_p = counts[(scope, WAVE_NOW)]
        was_t, was_p = counts[(scope, WAVE_BEFORE)]
        return {"tested": now_t, "pass_rate_pct": _rate(now_p, now_t),
                "baseline_tested": was_t, "baseline_pass_rate_pct": _rate(was_p, was_t),
                "change_points": (adoption.diff(_rate(now_p, now_t), _rate(was_p, was_t), 1)
                                  if now_t and was_t else None)}

    group = summary("group")
    rest_fn = counts[("rest_of_function", WAVE_NOW)][0]
    too_small = group["tested"] < min_group or (role_levels is not None and 0 < rest_fn < min_group)
    firm = summary("rest_of_firm")
    out = {"scope": function if role_levels is None else f"{function}: {', '.join(role_levels)}",
           "wave": WAVE_NOW, "baseline_wave": WAVE_BEFORE,
           "pass_mark": config.get("capability_pass_mark"),
           "rest_of_firm": firm, "min_group_size": min_group}
    if too_small:
        out["status"] = adoption.TOO_SMALL
        return out
    out.update(group)
    out["gap_to_rest_points"] = adoption.diff(group["pass_rate_pct"], firm["pass_rate_pct"], 1)
    return out


def pathway(function, role_levels=None, project_dir=adoption.PROJECT_DIR, config=None):
    """The pathway for a group, with the rule and figures behind it."""
    config = config or adoption.load_config(project_dir)
    bands = load_bands(config)
    cap = capability(function, role_levels, project_dir, config)
    if "status" in cap:
        return {"pathway": None, "reason": f"capability {cap['status']}", "bands": bands,
                "capability": cap}
    level = band_for(cap["pass_rate_pct"], bands)
    rule = (f"pass rate {cap['pass_rate_pct']}% of {cap['tested']} tested at {WAVE_NOW}: "
            f"Bronze below {bands['bronze_below']}%, Silver {bands['bronze_below']}% to under "
            f"{bands['gold_from']}%, Gold {bands['gold_from']}% or more")
    return {"pathway": level, "reason": rule, "bands": bands, "capability": cap,
            "champions": "Champions follow the Gold track whatever the band."}
