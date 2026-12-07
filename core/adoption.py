"""
Adoption Analyst calculations (T10).

Answers three questions for the programme lead, with numbers only:
  1. Which functions are above or below the adoption target, and is any stalling?
  2. What changed in the latest 4 weeks compared with the 4 weeks before?
  3. What does the pulse survey say alongside the usage figures?

Design rules (design spec 5.3 and principles P1, P5, P6):
- Python does every calculation. Claude only writes the card from this output
  and copies the numbers exactly (decision D1).
- Aggregate only. Results are by function (or by role level inside one
  function on request). No staff ID ever leaves this module. Groups smaller
  than min_group_size are hidden, and extra groups are hidden where needed so
  a hidden group cannot be worked out by subtraction (D7, T10-6).
- When the data cannot answer the question, say so (P6). Settings or data
  that are not usable make the module stop with a plain message.

The settings live in data/config.json (version 0.3, set in T10). Changing
them is approval A8. ADOPTION-ANALYST.md gives the reasons and evidence.

How the rules work, in plain English
- Weekly active rate = staff in the function who used AI that week divided by
  the function's headcount (data-dictionary.md).
- A "block" is 4 weeks, counted back from the latest complete week on or
  before the as-of date. The block rate is the average weekly active rate.
- Stalling = all four are true: below the adoption target; fell by at least
  min_fall_points since the previous block; fell in each of the last
  min_falling_blocks blocks (a sustained fall, not a one-off dip); and at
  least min_gap_to_rest_points below the rest of the firm (the firm without
  that function), so a firm-wide dip is not blamed on one function.
- Watch = below target and at least min_gap_to_rest_points below the rest of
  the firm, but not Stalling. Catches a slow decline the fall test misses.
- Stall start = the first week of the unbroken run of falling blocks that ends
  at the latest block. Accurate to the block, so to within about 3 weeks.
- Leading = the highest latest-block rate, if it is at or above target.
- Pulse: a change counts only if the function's average moved by at least
  min_change AND by at least min_se_multiple standard errors (so it is
  unlikely to be just who happened to answer), AND in the latest month the
  function is at least min_gap_to_rest from the rest of the firm in the same
  direction. "Shift of concern" if the move is the unhelpful way, "Improving"
  if the helpful way. A real change that leaves the function close to the
  rest of the firm is labelled "Improved (or Worsened) in line with the rest
  of the firm", so firm-wide changes are not hidden.
- Changes are worked out from the rounded figures shown, so the numbers on the
  card add up. Rounding is half up.

Standard-library Python only. Tested on Python 3.10 and 3.13.
"""

import csv
import hashlib
import json
import math
from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
SOURCE_FILES = ["data/usage_weekly.csv", "data/staff.csv", "data/pulse_monthly.csv",
                "data/config.json"]
MEASURES = ["confidence", "feel_safe", "worry", "pressure", "see_value"]
# Which way is unhelpful for each pulse measure: +1 means a rise is unhelpful.
UNHELPFUL_DIRECTION = {"confidence": -1, "feel_safe": -1, "worry": 1,
                       "pressure": 1, "see_value": -1}
MEASURE_LABELS = {
    "confidence": "Confidence using AI",
    "feel_safe": "Feel safe to say AI is not working",
    "worry": "Worry about AI and my job",
    "pressure": "Pressure to use AI",
    "see_value": "See the value of AI",
}
TOO_SMALL = "too small to report"
HIDDEN_TOO = TOO_SMALL + " (hidden so a smaller group cannot be worked out by subtraction)"
MIN_GROUP_FLOOR = 10   # lowering this is a disclosure decision (design spec D7), not a setting
MAX_DAYS_AFTER_DATA = 7


class AdoptionError(Exception):
    """The analysis cannot run (unusable settings or data)."""


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def rnd(value, places):
    """Round half up (1.25 -> 1.3), not Python's round-half-to-even."""
    q = Decimal(1).scaleb(-places)
    d = Decimal(value.numerator) / Decimal(value.denominator) if isinstance(value, Fraction) \
        else Decimal(value)
    return float(d.quantize(q, rounding=ROUND_HALF_UP))


def diff(a, b, places):
    """Difference of two already-rounded figures, rounded to the same places."""
    return float((Decimal(str(a)) - Decimal(str(b))).quantize(Decimal(1).scaleb(-places)))


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def parse_date(text):
    try:
        return date.fromisoformat(str(text))
    except (TypeError, ValueError):
        return None


def fingerprint(settings, as_of, project_dir=PROJECT_DIR):
    """Short SHA-256 of what the card depends on: the three data files, the
    as-of date and the Adoption Analyst settings. Other agents' settings in
    config.json are left out, so changing them does not make this card stale."""
    h = hashlib.sha256()
    for name in ("data/usage_weekly.csv", "data/staff.csv", "data/pulse_monthly.csv"):
        try:
            h.update((Path(project_dir) / name).read_bytes())
        except OSError:
            h.update(b"missing")
    h.update(json.dumps({"as_of": as_of.isoformat(), "settings": settings},
                        sort_keys=True).encode("utf-8"))
    return h.hexdigest()[:12]


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

def load_settings(config):
    """Check the T10 settings in config.json and return them.

    Raises AdoptionError with a plain-English message if any is missing or
    out of range, so the analysis never runs on a guessed threshold.
    """
    problems = []
    target = config.get("adoption_target")
    if isinstance(target, bool) or not isinstance(target, (int, float)) or not 0 < target <= 100:
        problems.append("adoption_target must be a percentage above 0 and up to 100")
    stall = config.get("stall_rule")
    if not isinstance(stall, dict):
        problems.append("stall_rule must be set (block_weeks, min_fall_points, "
                        "min_falling_blocks, min_gap_to_rest_points)")
        stall = {}
    sent = config.get("sentiment_threshold")
    if not isinstance(sent, dict):
        problems.append("sentiment_threshold must be set (lookback_months, min_change, "
                        "min_se_multiple, min_gap_to_rest)")
        sent = {}
    group = config.get("min_group_size")
    if isinstance(group, bool) or not isinstance(group, int) or group < MIN_GROUP_FLOOR:
        problems.append(f"min_group_size must be a whole number of at least {MIN_GROUP_FLOOR} "
                        "(lowering it is a disclosure decision, design spec D7)")

    def number(d, key, name, low, high, whole=False):
        v = d.get(key)
        ok = (not isinstance(v, bool) and isinstance(v, (int, float))
              and low <= v <= high and (not whole or isinstance(v, int)))
        if d and not ok:
            problems.append(f"{name}.{key} must be {'a whole number' if whole else 'a number'} "
                            f"from {low} to {high}")

    number(stall, "block_weeks", "stall_rule", 1, 13, whole=True)
    number(stall, "min_fall_points", "stall_rule", 0, 100)
    number(stall, "min_falling_blocks", "stall_rule", 1, 6, whole=True)
    number(stall, "min_gap_to_rest_points", "stall_rule", 0, 100)
    number(sent, "lookback_months", "sentiment_threshold", 1, 12, whole=True)
    number(sent, "min_change", "sentiment_threshold", 0, 4)
    number(sent, "min_se_multiple", "sentiment_threshold", 0, 5)
    number(sent, "min_gap_to_rest", "sentiment_threshold", 0, 4)
    if problems:
        raise AdoptionError("Adoption Analyst settings in config.json are not usable: "
                            + "; ".join(problems))
    return {"adoption_target": target, "stall_rule": stall,
            "sentiment_threshold": sent, "min_group_size": group}


def load_config(project_dir=PROJECT_DIR):
    path = Path(project_dir) / "data" / "config.json"
    try:
        with open(path, encoding="utf-8-sig") as f:
            config = json.load(f)
    except (OSError, ValueError) as e:
        raise AdoptionError(f"config.json cannot be read: {e}")
    if not isinstance(config, dict):
        raise AdoptionError("config.json must be a JSON object")
    return config


# ---------------------------------------------------------------------------
# Loading and checking the data
# ---------------------------------------------------------------------------

def load_data(project_dir=PROJECT_DIR):
    """Read the three files and stop on anything that would give a wrong answer."""
    data_dir = Path(project_dir) / "data"
    try:
        staff = read_csv(data_dir / "staff.csv")
        usage = read_csv(data_dir / "usage_weekly.csv")
        pulse = read_csv(data_dir / "pulse_monthly.csv")
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        raise AdoptionError(f"a data file cannot be read: {e}")
    problems = []
    ids = [s.get("staff_id") for s in staff]
    if len(ids) != len(set(ids)):
        problems.append("staff.csv has duplicate staff IDs")
    if any(s.get("is_champion") not in ("Y", "N") for s in staff):
        problems.append("staff.csv is_champion must be Y or N")
    seen, bad_yn, bad_week = set(), 0, 0
    start_of = {}
    for r in usage:
        w, s = r.get("week_no"), r.get("week_start")
        if start_of.setdefault(w, s) != s:
            problems.append(f"usage_weekly.csv week {w} has more than one week_start")
            break
        key = (r.get("staff_id"), r.get("week_no"))
        if key in seen:
            problems.append("usage_weekly.csv has more than one row for the same person and week")
            break
        seen.add(key)
        bad_yn += r.get("used_ai") not in ("Y", "N")
        bad_week += parse_date(r.get("week_start")) is None or not str(r.get("week_no", "")).isdigit()
    if bad_yn:
        problems.append(f"usage_weekly.csv has {bad_yn} rows where used_ai is not Y or N")
    if bad_week:
        problems.append(f"usage_weekly.csv has {bad_week} rows with an unusable week")
    if problems:
        raise AdoptionError("the data is not safe to analyse: " + "; ".join(problems)
                            + ". Run 'python tower.py check' for detail.")
    return staff, usage, pulse


def _valid_pulse(r):
    """A pulse row counts only if its month is YYYY-MM and all five scores are 1 to 5."""
    month = r.get("month") or ""
    if len(month) != 7 or month[4] != "-" or not (month[:4] + month[5:]).isdigit() \
            or not 1 <= int(month[5:]) <= 12:
        return False
    for m in MEASURES:
        v = r.get(m)
        if v is None or not str(v).strip().isdigit() or not 1 <= int(v) <= 5:
            return False
    return True


# ---------------------------------------------------------------------------
# Suppression (shared by function and role views)
# ---------------------------------------------------------------------------

def _suppress(rows, sizes, min_group):
    """Hide small groups, then hide more until the hidden groups together are
    at least min_group (or there are none), so subtraction from a total shown
    elsewhere cannot reveal a small group.

    rows: list of dicts with "group". sizes: group -> list of sizes (all must be
    at least min_group to show, e.g. responses now and earlier).
    Returns the set of hidden groups.
    """
    hidden = {g for g, s in sizes.items() if min(s) < min_group}

    def combined_ok():
        if not hidden:
            return True
        n_sizes = len(next(iter(sizes.values())))
        return all(sum(sizes[g][i] for g in hidden) >= min_group for i in range(n_sizes))

    while not combined_ok():
        shown = [g for g in sizes if g not in hidden]
        if not shown:
            break
        hidden.add(min(shown, key=lambda g: (min(sizes[g]), g)))
    primary = {g for g, s in sizes.items() if min(s) < min_group}
    for i, r in enumerate(rows):
        if r["group"] in hidden:
            rows[i] = {"group": r["group"],
                       "status": TOO_SMALL if r["group"] in primary else HIDDEN_TOO}
    return hidden


# ---------------------------------------------------------------------------
# Usage: weekly rates, blocks, stall, watch and lead
# ---------------------------------------------------------------------------

def _weekly_counts(staff, usage, as_of, group_key):
    """Headcount and weekly users per group, for complete weeks ending on or before as_of."""
    group_of = {}
    known = {s.get("staff_id") for s in staff}
    headcount = defaultdict(int)
    for s in staff:
        g = group_key(s)
        if g is None:
            continue
        group_of[s["staff_id"]] = g
        headcount[g] += 1
    users = defaultdict(int)
    week_start = {}
    unknown = 0
    last_start = None
    for r in usage:
        start = parse_date(r.get("week_start"))
        last_start = start if last_start is None or start > last_start else last_start
        if start + timedelta(days=6) > as_of:
            continue                    # week not complete by the as-of date
        week = int(r["week_no"])
        week_start[week] = start
        sid = r.get("staff_id")
        if sid not in group_of:
            unknown += sid not in known
            continue
        if r["used_ai"] == "Y":
            users[(group_of[sid], week)] += 1
    if last_start is not None and as_of > last_start + timedelta(days=6 + MAX_DAYS_AFTER_DATA):
        raise AdoptionError(
            f"the as-of date {as_of} is more than {MAX_DAYS_AFTER_DATA} days after the usage "
            f"data ends (last week starts {last_start}), so the card would look more current "
            "than it is")
    return headcount, users, week_start, unknown


def _blocks(weeks, size):
    """Blocks of `size` weeks counted back from the latest, oldest first."""
    if not weeks:
        return []
    weeks = sorted(weeks)
    if weeks != list(range(weeks[0], weeks[-1] + 1)):
        raise AdoptionError("usage_weekly.csv has missing weeks, so blocks cannot be "
                            "compared fairly")
    blocks, end = [], len(weeks)
    while end - size >= 0:
        blocks.append(weeks[end - size:end])
        end -= size
    return list(reversed(blocks))


def usage_summary(staff, usage, settings, as_of, group_key=None, groups=None,
                  role_view=False):
    group_key = group_key or (lambda s: s.get("function"))
    size = settings["stall_rule"]["block_weeks"]
    min_group = settings["min_group_size"]
    headcount, users, week_start, unknown = _weekly_counts(staff, usage, as_of, group_key)
    blocks = _blocks(list(week_start), size)
    needed = settings["stall_rule"]["min_falling_blocks"] + 1
    if len(blocks) < needed:
        # With fewer blocks the stall rule could never fire, so "no stall" would mislead.
        raise AdoptionError(
            f"insufficient data: need at least {needed * size} complete weeks of usage up to "
            f"{as_of} to test for a stall, found {len(week_start)}")
    groups = groups or sorted(headcount)
    if not role_view:
        small = [g for g in groups if headcount.get(g, 0) < min_group]
        if small:
            # A hidden function could be worked out from the firm figure and every
            # rest-of-firm figure, so the analysis stops instead (T10-6).
            raise AdoptionError(
                "these functions have fewer than " + str(min_group) + " staff, so firm and "
                "rest-of-firm figures would reveal them: " + ", ".join(small)
                + ". Report them with another function before running the analysis.")
    latest, previous = blocks[-1], blocks[-2]

    def rate(g, block, exclude=None):
        names = [g] if g is not None else [x for x in headcount if x != exclude]
        hc = sum(headcount[x] for x in names)
        if hc == 0:
            return None
        return Fraction(sum(users.get((x, w), 0) for x in names for w in block), hc * len(block))

    def label(block):
        return {"weeks": f"{block[0]} to {block[-1]}", "from": week_start[block[0]].isoformat(),
                "to": (week_start[block[-1]] + timedelta(days=6)).isoformat()}

    rows = []
    for g in groups:
        hc = headcount.get(g, 0)
        row = {"group": g, "headcount": hc}
        if hc:
            latest_pct = rnd(rate(g, latest) * 100, 1)
            prev_pct = rnd(rate(g, previous) * 100, 1)
            row.update({"latest_rate_pct": latest_pct, "previous_rate_pct": prev_pct,
                        "change_points": diff(latest_pct, prev_pct, 1)})
            if not role_view:
                rest = rate(None, latest, exclude=g)      # None if only one function
                rest_pct = rnd(rest * 100, 1) if rest is not None else None
                row.update({
                    "rest_of_firm_latest_pct": rest_pct,
                    "gap_to_rest_points": diff(latest_pct, rest_pct, 1) if rest is not None else None,
                    "block_rates_pct": [{"weeks": f"{b[0]} to {b[-1]}",
                                         "rate_pct": rnd(rate(g, b) * 100, 1)} for b in blocks],
                })
        rows.append(row)

    if role_view:
        _suppress(rows, {r["group"]: [r["headcount"]] for r in rows}, min_group)
    else:
        _set_status(rows, settings, week_start)
    out = {"latest_block": label(latest), "previous_block": label(previous),
           "weeks_available": f"{min(week_start)} to {max(week_start)}",
           "groups": rows, "usage_rows_for_unknown_staff": unknown}
    if not role_view:
        firm_latest = rnd(rate(None, latest) * 100, 1)
        firm_prev = rnd(rate(None, previous) * 100, 1)
        out["firm"] = {"headcount": sum(headcount.values()), "latest_rate_pct": firm_latest,
                       "previous_rate_pct": firm_prev,
                       "change_points": diff(firm_latest, firm_prev, 1)}
    return out


def _falling_run(block_rates):
    """Number of consecutive falls ending at the latest block."""
    n, i = 0, len(block_rates) - 1
    while i > 0 and block_rates[i]["rate_pct"] < block_rates[i - 1]["rate_pct"]:
        n += 1
        i -= 1
    return n


def _set_status(rows, settings, week_start):
    target = settings["adoption_target"]
    rule = settings["stall_rule"]
    top = max(r["latest_rate_pct"] for r in rows)
    leaders = [r["group"] for r in rows if r["latest_rate_pct"] == top]
    for r in rows:
        below = r["latest_rate_pct"] < target
        run = _falling_run(r["block_rates_pct"])
        gap = r["gap_to_rest_points"]
        far_below = gap is not None and -gap >= rule["min_gap_to_rest_points"]
        checks = {
            "below_target": below,
            "fell_by_at_least_min": -r["change_points"] >= rule["min_fall_points"],
            "fell_in_each_recent_block": run >= rule["min_falling_blocks"],
            "below_rest_by_at_least_min": far_below,
        }
        r["stall_checks"] = checks
        r["falling_blocks_in_a_row"] = run
        if all(checks.values()):
            r["status"] = "Stalling"
            start_block = r["block_rates_pct"][len(r["block_rates_pct"]) - run]["weeks"]
            first_week = int(start_block.split(" to ")[0])
            r["stalling_since_week"] = first_week
            r["stalling_since_date"] = week_start[first_week].isoformat()
        elif below and far_below:
            r["status"] = "Watch"
        elif below:
            r["status"] = "Below target"
        elif r["group"] in leaders:
            r["status"] = "Leading" if len(leaders) == 1 else "Joint leading"
        else:
            r["status"] = "On target"


def champions(staff, usage, settings, as_of, latest_weeks):
    """Champion coverage by function, and champion vs other staff active rate
    in the latest block where both groups meet the minimum group size."""
    min_group = settings["min_group_size"]
    by_fn = defaultdict(lambda: {"headcount": 0, "champions": 0})
    kind = {}
    for s in staff:
        f = s.get("function")
        by_fn[f]["headcount"] += 1
        is_ch = s.get("is_champion") == "Y"
        by_fn[f]["champions"] += is_ch
        kind[s["staff_id"]] = (f, "champions" if is_ch else "others")
    used = defaultdict(int)
    weeks = set(latest_weeks)
    for r in usage:
        if int(r["week_no"]) in weeks and r["used_ai"] == "Y" and r.get("staff_id") in kind:
            used[kind[r["staff_id"]]] += 1
    out = []
    for f in sorted(by_fn):
        hc, ch = by_fn[f]["headcount"], by_fn[f]["champions"]
        row = {"function": f, "coverage_pct": rnd(Fraction(ch, hc) * 100, 1)}
        others = hc - ch
        if ch >= min_group and others >= min_group:
            row["champion_active_rate_pct"] = rnd(
                Fraction(used[(f, "champions")], ch * len(weeks)) * 100, 1)
            row["other_staff_active_rate_pct"] = rnd(
                Fraction(used[(f, "others")], others * len(weeks)) * 100, 1)
        else:
            row["champion_vs_others"] = (f"{TOO_SMALL} (fewer than {min_group} "
                                         "champions or other staff)")
        out.append(row)
    return out


# ---------------------------------------------------------------------------
# Pulse survey
# ---------------------------------------------------------------------------

def _month_back(month, n):
    y, m = int(month[:4]), int(month[5:7]) - n
    while m <= 0:
        m += 12
        y -= 1
    return f"{y:04d}-{m:02d}"


def _mean_and_var(values):
    n = len(values)
    mean = Fraction(sum(values), n)
    var = sum((Fraction(v) - mean) ** 2 for v in values) / (n - 1) if n > 1 else Fraction(0)
    return mean, var


def sentiment_summary(pulse, settings, as_of, group_key=None, groups=None, rows_filter=None,
                      role_view=False):
    group_key = group_key or (lambda r: r.get("function"))
    rule = settings["sentiment_threshold"]
    min_group = settings["min_group_size"]
    as_of_month = as_of.isoformat()[:7]
    valid = [r for r in pulse if _valid_pulse(r)]
    invalid = len(pulse) - len(valid)
    rows = [r for r in valid if r["month"] <= as_of_month
            and (rows_filter is None or rows_filter(r))]
    months = sorted({r["month"] for r in rows})
    if not months:
        raise AdoptionError(f"insufficient data: no pulse survey months up to {as_of_month}")
    latest = months[-1]
    earlier = _month_back(latest, rule["lookback_months"])
    if earlier not in months:
        raise AdoptionError(f"insufficient data: the comparison month {earlier} "
                            f"({rule['lookback_months']} months before {latest}) has no "
                            "pulse responses")
    scores = defaultdict(list)
    counts = defaultdict(int)
    for r in rows:
        if r["month"] not in (latest, earlier):
            continue
        g = group_key(r)
        if g is None:
            continue
        counts[(g, r["month"])] += 1
        for m in MEASURES:
            scores[(g, r["month"], m)].append(int(r[m]))
    groups = groups or sorted({g for g, _ in counts})
    all_groups = sorted({g for g, _ in counts})

    out = []
    for g in groups:
        n_now, n_then = counts.get((g, latest), 0), counts.get((g, earlier), 0)
        row = {"group": g, "responses_latest": n_now, "responses_earlier": n_then}
        if min(n_now, n_then) == 0:
            out.append(row)
            continue
        measures = {}
        for m in MEASURES:
            mean_now, var_now = _mean_and_var(scores[(g, latest, m)])
            mean_then, var_then = _mean_and_var(scores[(g, earlier, m)])
            now, then = rnd(mean_now, 2), rnd(mean_then, 2)
            change = diff(now, then, 2)
            se = rnd(Decimal(math.sqrt(var_now / n_now + var_then / n_then)), 2)
            entry = {"label": MEASURE_LABELS[m], "latest": now, "earlier": then,
                     "change": change, "standard_error": se}
            if not role_view:
                rest_vals = [v for gg in all_groups if gg != g for v in scores[(gg, latest, m)]]
                rest = rnd(Fraction(sum(rest_vals), len(rest_vals)), 2) if rest_vals else None
                gap = diff(now, rest, 2) if rest is not None else 0.0
                sign = UNHELPFUL_DIRECTION[m]
                big = abs(change) >= rule["min_change"] and \
                    abs(change) >= rule["min_se_multiple"] * se
                if big and change * sign > 0 and gap * sign >= rule["min_gap_to_rest"]:
                    flag = "Shift of concern"
                elif big and change * sign < 0 and -gap * sign >= rule["min_gap_to_rest"]:
                    flag = "Improving"
                elif big:
                    # A real change, but the function ends close to the rest of the
                    # firm, so it is part of a wider pattern, not specific to it.
                    flag = ("Worsened in line with the rest of the firm" if change * sign > 0
                            else "Improved in line with the rest of the firm")
                else:
                    flag = "No notable change"
                entry.update({"rest_of_firm_latest": rest, "gap_to_rest": gap, "flag": flag})
            measures[m] = entry
        row["measures"] = measures
        if not role_view:
            row["shifts_of_concern"] = [m for m in MEASURES
                                        if measures[m]["flag"] == "Shift of concern"]
            row["improving"] = [m for m in MEASURES if measures[m]["flag"] == "Improving"]
        out.append(row)
    hidden = _suppress(out, {r["group"]: [r["responses_latest"], r["responses_earlier"]]
                             for r in out}, min_group)
    if hidden and not role_view:
        # A hidden function's average could be worked out from the rest-of-firm
        # figures, so stop rather than publish them.
        raise AdoptionError("too few pulse responses to report safely for: "
                            + ", ".join(sorted(hidden))
                            + ". Rest-of-firm figures would reveal them.")
    return {"latest_month": latest, "earlier_month": earlier,
            "months_available": f"{months[0]} to {months[-1]}",
            "invalid_rows_ignored": invalid, "groups": out}


# ---------------------------------------------------------------------------
# Public entry points
# ---------------------------------------------------------------------------

def _start(project_dir, as_of, config):
    config = config if config is not None else load_config(project_dir)
    settings = load_settings(config)
    as_of = as_of or parse_date(config.get("as_of_date"))
    if as_of is None:
        raise AdoptionError("config.json as_of_date is not a date (YYYY-MM-DD)")
    staff, usage, pulse = load_data(project_dir)
    return config, settings, as_of, staff, usage, pulse


def analyse(project_dir=PROJECT_DIR, as_of=None, config=None):
    """Everything behind the Adoption summary card, as a dictionary."""
    config, settings, as_of, staff, usage, pulse = _start(project_dir, as_of, config)
    use = usage_summary(staff, usage, settings, as_of)
    a, b = (int(x) for x in use["latest_block"]["weeks"].split(" to "))
    champ = champions(staff, usage, settings, as_of, range(a, b + 1))
    try:
        sent = sentiment_summary(pulse, settings, as_of)
    except AdoptionError as e:          # usage can still be reported on its own
        sent = {"insufficient": str(e), "groups": []}

    by_change = sorted(use["groups"], key=lambda g: (g["change_points"], g["group"]))
    target = settings["adoption_target"]

    def named(status):
        return [g["group"] for g in use["groups"] if g["status"] == status]

    return {
        "card": "Adoption summary",
        "synthetic_data": True,
        "organisation": config.get("organisation", ""),
        "as_of_date": as_of.isoformat(),
        "config_version": config.get("version"),
        "data_fingerprint": fingerprint(settings, as_of, project_dir),
        "settings": settings,
        "sources": SOURCE_FILES,
        "usage": use,
        "champions": champ,
        "sentiment": sent,
        "headlines": {
            "stalling": named("Stalling"),
            "watch": named("Watch"),
            "leading": named("Leading") + named("Joint leading"),
            "at_or_above_target": [g["group"] for g in use["groups"]
                                   if g["latest_rate_pct"] >= target],
            "below_target": [g["group"] for g in use["groups"] if g["latest_rate_pct"] < target],
            "largest_fall": ({"group": by_change[0]["group"],
                              "change_points": by_change[0]["change_points"]}
                             if by_change[0]["change_points"] < 0 else None),
            "largest_rise": ({"group": by_change[-1]["group"],
                              "change_points": by_change[-1]["change_points"]}
                             if by_change[-1]["change_points"] > 0 else None),
            "sentiment_shifts_of_concern": {g["group"]: g["shifts_of_concern"]
                                            for g in sent["groups"] if g.get("shifts_of_concern")},
            "sentiment_improving": {g["group"]: g["improving"]
                                    for g in sent["groups"] if g.get("improving")},
        },
        "limits": [
            "Synthetic data for Fictional Services, a fictional organisation.",
            "Usage shows whether people used an approved AI tool, not whether the use was "
            "good or saved time.",
            "Pulse results are averages of anonymous responses. A change is flagged only if it "
            "is at least twice its standard error, but with 40 function-and-measure pairs about "
            "2 could pass by chance; the gap-to-rest condition reduces this.",
            "The stall start is dated to a 4-week block, so it is accurate to within about "
            "3 weeks.",
            "Thresholds were set in T10 with sight of this synthetic data; a real deployment "
            "should fix them on baseline data before looking at results.",
        ],
    }


def analyse_roles(function, project_dir=PROJECT_DIR, as_of=None, config=None):
    """Usage and sentiment by role level inside one function, with suppression."""
    config, settings, as_of, staff, usage, pulse = _start(project_dir, as_of, config)
    functions = sorted({s.get("function") for s in staff})
    if function not in functions:
        raise AdoptionError(f"unknown function '{function}'. Choose one of: "
                            + ", ".join(functions))
    levels = sorted({s.get("role_level") for s in staff if s.get("function") == function})
    use = usage_summary(staff, usage, settings, as_of,
                        group_key=lambda s: s.get("role_level") if s.get("function") == function else None,
                        groups=levels, role_view=True)
    try:
        sent = sentiment_summary(pulse, settings, as_of, group_key=lambda r: r.get("role_level"),
                                 groups=levels, role_view=True,
                                 rows_filter=lambda r: r.get("function") == function)
    except AdoptionError as e:
        sent = {"insufficient": str(e), "groups": []}
    return {"card": f"Adoption by role level: {function}", "synthetic_data": True,
            "as_of_date": as_of.isoformat(), "function": function,
            "config_version": config.get("version"),
            "data_fingerprint": fingerprint(settings, as_of, project_dir),
            "min_group_size": settings["min_group_size"],
            "usage": use, "sentiment": sent,
            "note": "Role-level figures are for the programme lead and the function lead "
                    "only. Never present them beside the function total, and never use them "
                    "to single anyone out."}


def sensitivity(project_dir=PROJECT_DIR, falls=(0, 1, 2, 3, 5), gaps=(0, 3, 5, 10, 15)):
    """Which functions would be Stalling at neighbouring thresholds (this data only)."""
    config, settings, as_of, staff, usage, _ = _start(project_dir, None, None)
    grid = []
    for fall in falls:
        for gap in gaps:
            s = json.loads(json.dumps(settings))
            s["stall_rule"]["min_fall_points"] = fall
            s["stall_rule"]["min_gap_to_rest_points"] = gap
            use = usage_summary(staff, usage, s, as_of)
            grid.append({"min_fall_points": fall, "min_gap_to_rest_points": gap,
                         "stalling": [g["group"] for g in use["groups"]
                                      if g["status"] == "Stalling"]})
    return grid
