"""
Change and Enablement agent - the deterministic half (T11).

Claude drafts the intervention plan. This module does everything that must
be repeatable and checkable, so the plan rests on the same evidence every
time (design spec 5.4 and principle P1):

  1. build_pack(): the evidence pack for one function (or some of its role
     levels). It reuses the Adoption Analyst's tested calculations (T10),
     adds tested capability and the learning pathway (core/pathway.py), and
     turns the figures into ADKAR "signals" by fixed rules. The first flagged
     element is the starting hypothesis. Every figure Claude may quote is in
     the pack; core/plan_check.py fails a plan that quotes anything else.
  2. submit_plan(): checks a written plan against its pack, freezes a copy as
     outputs/plans/PLAN-nnnn.md, records its SHA-256 fingerprint in the
     hash-chained Decision Log and raises approval A3 (programme lead).
  3. decide_plan(): called by approvals.decide() for A3 and A4. A4 (the
     function lead's sign-off for messages to staff) is raised only once A3
     is approved, and nothing is approved if the frozen plan has changed.

ADKAR is used as diagnostic vocabulary only (Stouten, Rousseau and De Cremer,
2018: practitioner models such as ADKAR have not been tested directly;
design spec D9). Which pulse item counts as which element is a judgement
call (decision T11-D2), set out in SIGNAL_RULES below so it can be explained
line by line.

Nothing here sends anything. Messages are drafts; a person sends them outside
the system after A4 (design spec P2).

Standard-library Python only.
"""

import hashlib
import json
import math
import re
from datetime import date, timedelta
from pathlib import Path

from core import adoption, decision_log, guards, pathway
from core.decision_log import clean_text
from core.store import check_writable, next_id, read_rows, safe, write_rows

PROJECT_DIR = Path(__file__).resolve().parent.parent
AGENT = "Change and Enablement"
ELEMENTS = ["Awareness", "Desire", "Knowledge", "Ability", "Reinforcement"]
PACK_DIR = Path("outputs") / "packs"
PLAN_DIR = Path("outputs") / "plans"
MAX_NOTES = 1000

# How each ADKAR element is read from the data (decision T11-D2, judgement call).
SIGNAL_RULES = {
    "Awareness": "Not measured: no pulse item asks whether people understand why the firm "
                 "is using AI. Check in listening sessions.",
    "Desire": "Flagged if worry about AI and my job, feeling safe to say AI is not working, or "
              "seeing the value of AI is a shift of concern, or sits at least the sentiment "
              "gap from the rest of the firm in the unhelpful direction (personal benefit and "
              "fear shape willingness; Holt et al., 2007; Oreg et al., 2011).",
    "Knowledge": "Flagged if the capability pass rate is at least capability_gap_points below "
                 "the rest of the firm (tested capability, not attendance).",
    "Ability": "Flagged if confidence using AI is a shift of concern, or sits at least the "
               "sentiment gap below the rest of the firm.",
    "Reinforcement": "Flagged if the Adoption Analyst rates usage Stalling or Watch: people "
                     "used it before and use is now falling or low against the rest of the firm.",
}
DESIRE_MEASURES = ["worry", "feel_safe", "see_value"]


class ChangeError(Exception):
    """Raised when no pack or plan can be produced. Nothing has been written."""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _settings(config):
    sig = config.get("change_signals")
    gap = sig.get("capability_gap_points") if isinstance(sig, dict) else None
    if isinstance(gap, bool) or not isinstance(gap, (int, float)) or not 0 < gap <= 100:
        raise ChangeError("change_signals.capability_gap_points must be a number above 0 and "
                          "up to 100 in config.json (set in T11; change only through A8)")
    return {"capability_gap_points": gap}


def _data_fingerprint(config, project_dir):
    h = hashlib.sha256()
    for name in ("usage_weekly", "staff", "pulse_monthly", "capability_results"):
        try:
            h.update((Path(project_dir) / "data" / f"{name}.csv").read_bytes())
        except OSError:
            h.update(b"missing")
    h.update(json.dumps(config, sort_keys=True).encode("utf-8"))
    return h.hexdigest()[:12]


def pack_id(pack):
    body = {k: v for k, v in pack.items() if k != "pack_id"}
    return "PACK-" + hashlib.sha256(
        json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:12]


def file_fingerprint(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _unhelpful_gap(measure, m, threshold):
    """True if the latest score sits at least threshold from the rest of the
    firm in the unhelpful direction (worry: higher is worse)."""
    gap = m.get("gap_to_rest")
    if gap is None:
        return False
    return gap * adoption.UNHELPFUL_DIRECTION[measure] >= threshold - 1e-9


def _measure_line(measure, m):
    return (f"{m['label']}: {m['latest']} (was {m['earlier']}, change {m['change']:+}; "
            f"rest of firm {m['rest_of_firm_latest']}, gap {m['gap_to_rest']:+}) - {m['flag']}")


# ---------------------------------------------------------------------------
# 1. The evidence pack
# ---------------------------------------------------------------------------

def signals(usage_row, sentiment_row, capability, settings, change_settings):
    """ADKAR signals by fixed rules. Returns (list of signals, starting hypothesis)."""
    gap = settings["sentiment_threshold"]["min_gap_to_rest"]
    out = [{"element": "Awareness", "status": "Not measured", "evidence": [],
            "rule": SIGNAL_RULES["Awareness"]}]

    measures = (sentiment_row or {}).get("measures")
    if not measures:
        out.append({"element": "Desire", "status": "Insufficient data",
                    "evidence": ["pulse responses too few to report"], "rule": SIGNAL_RULES["Desire"]})
        out.append({"element": "Ability", "status": "Insufficient data",
                    "evidence": ["pulse responses too few to report"], "rule": SIGNAL_RULES["Ability"]})
    else:
        hits = [k for k in DESIRE_MEASURES
                if measures[k]["flag"] == "Shift of concern" or _unhelpful_gap(k, measures[k], gap)]
        out.append({"element": "Desire", "status": "Flagged" if hits else "Not flagged",
                    "evidence": [_measure_line(k, measures[k]) for k in DESIRE_MEASURES],
                    "flagged_by": hits, "rule": SIGNAL_RULES["Desire"]})
        c = measures["confidence"]
        hit = c["flag"] == "Shift of concern" or _unhelpful_gap("confidence", c, gap)
        out.append({"element": "Ability", "status": "Flagged" if hit else "Not flagged",
                    "evidence": [_measure_line("confidence", c)],
                    "flagged_by": ["confidence"] if hit else [], "rule": SIGNAL_RULES["Ability"]})

    if "status" in capability:
        k = {"element": "Knowledge", "status": "Insufficient data",
             "evidence": [f"capability {capability['status']}"]}
    else:
        hit = capability["gap_to_rest_points"] <= -change_settings["capability_gap_points"]
        k = {"element": "Knowledge", "status": "Flagged" if hit else "Not flagged",
             "evidence": [f"Capability pass rate {capability['pass_rate_pct']}% of "
                          f"{capability['tested']} tested at {capability['wave']} (baseline "
                          f"{capability['baseline_pass_rate_pct']}%, change "
                          f"{capability['change_points']:+} points); rest of firm "
                          f"{capability['rest_of_firm']['pass_rate_pct']}% (baseline "
                          f"{capability['rest_of_firm']['baseline_pass_rate_pct']}%, change "
                          f"{capability['rest_of_firm']['change_points']:+} points); gap "
                          f"{capability['gap_to_rest_points']:+} points"]}
    k["rule"] = SIGNAL_RULES["Knowledge"]
    out.insert(2, k)

    status = usage_row["status"]
    hit = status in ("Stalling", "Watch")
    since = (f", stalling since week {usage_row['stalling_since_week']} "
             f"({usage_row['stalling_since_date']})" if status == "Stalling" else "")
    out.append({"element": "Reinforcement", "status": "Flagged" if hit else "Not flagged",
                "evidence": [f"Usage status {status}{since}: weekly active "
                             f"{usage_row['latest_rate_pct']}% (previous "
                             f"{usage_row['previous_rate_pct']}%, change "
                             f"{usage_row['change_points']:+} points; highest 4-week block "
                             f"{max(b['rate_pct'] for b in usage_row['block_rates_pct'])}%)"],
                "rule": SIGNAL_RULES["Reinforcement"]})
    start = next((s["element"] for s in out if s["status"] == "Flagged"), None)
    return out, start


RANKED = [  # (measure, words a plan may use for it, True if higher is worse)
    ("weekly active rate", ["weekly active", "usage", "use", "adoption"], False),
    ("capability pass rate", ["capability", "pass rate", "passed", "diagnostic"], False),
    ("worry about AI and my job", ["worry", "worried"], True),
    ("feel safe to say AI is not working", ["safe"], False),
    ("see the value of AI", ["value"], False),
    ("confidence using AI", ["confidence", "confident"], False),
]
LOW_WORDS = ["lowest", "furthest behind", "worst", "weakest", "bottom", "least"]
HIGH_WORDS = ["highest", "best", "strongest", "top", "most", "leading"]


def _ranks(function, usage, sentiment, project_dir, config):
    """Where the function stands among all functions on each measure, stated
    only when it is first or last, so a plan may say 'lowest' or 'highest'
    only where the data shows it (plan_check rule 9)."""
    values = {"weekly active rate": {g["group"]: g.get("latest_rate_pct") for g in usage["groups"]}}
    values["capability pass rate"] = {
        g["group"]: pathway.capability(g["group"], None, project_dir, config).get("pass_rate_pct")
        for g in usage["groups"]}
    keys = {"worry about AI and my job": "worry", "feel safe to say AI is not working": "feel_safe",
            "see the value of AI": "see_value", "confidence using AI": "confidence"}
    for name, key in keys.items():
        values[name] = {g["group"]: g["measures"][key]["latest"]
                        for g in sentiment.get("groups", []) if "measures" in g}
    out = []
    for name, terms, higher_is_worse in RANKED:
        v = {k: x for k, x in values.get(name, {}).items() if x is not None}
        if function not in v or len(v) < 2:
            continue
        top, bottom = max(v.values()), min(v.values())
        n = len(v)
        for value, words, where in ((top, HIGH_WORDS, "highest"), (bottom, LOW_WORDS, "lowest")):
            if v[function] == value and list(v.values()).count(value) == 1:
                worse = (where == "highest") == higher_is_worse
                if name == "weekly active rate" and where == "lowest":
                    words = words + ["furthest behind"]
                out.append({"measure": name, "terms": terms, "superlatives": words,
                            "statement": f"{function} has the {where} {name} of the {n} functions"
                                         + (" (the least favourable)" if worse else "")})
    return out


def _next_block(block, weeks):
    end = date.fromisoformat(block["to"])
    return {"from": (end + timedelta(days=1)).isoformat(),
            "to": (end + timedelta(days=7 * weeks)).isoformat()}


def _month_add(month, n):
    y, m = (int(x) for x in month.split("-"))
    m += n
    y, m = y + (m - 1) // 12, (m - 1) % 12 + 1
    return f"{y:04d}-{m:02d}"


def _christmas(window_from, window_to):
    """True if a check window includes 25 December."""
    a, b = date.fromisoformat(window_from), date.fromisoformat(window_to)
    return any(date(y, 12, 25) >= a and date(y, 12, 25) <= b for y in (a.year, b.year))


def _measures_to_watch(usage_row, sentiment_row, sig, cap, settings, usage, roles=None,
                       audience_cap=None):
    """Measures and what would count as movement, fixed before the plan runs
    (Nosek et al., 2018: set the analysis before seeing the outcome)."""
    stall, sent = settings["stall_rule"], settings["sentiment_threshold"]
    first = _next_block(usage["latest_block"], stall["block_weeks"])
    second = _next_block({"to": first["to"]}, stall["block_weeks"])
    out = [{"measure": "Weekly active rate", "now": usage_row["latest_rate_pct"],
            "target": settings["adoption_target"],
            "counts_as_movement": f"a rise of at least {stall['min_fall_points']} points from one "
                                  "4-week block to the next, using the Adoption Analyst's rules",
            "first_check": f"4-week block {first['from']} to {first['to']}",
            "second_check": f"4-week block {second['from']} to {second['to']}"}]
    if _christmas(first["from"], first["to"]):
        out[0]["caution"] = ("The first check includes Christmas and New Year, when many staff are on leave, so treat "
                             "it as an early look and judge on the second check.")
    for r in roles or []:
        u = r["usage"]
        out.append({"measure": f"Weekly active rate ({r['role_level']})", "now": u["latest_rate_pct"],
                    "counts_as_movement": out[0]["counts_as_movement"],
                    "first_check": out[0]["first_check"], "second_check": out[0]["second_check"],
                    "note": "Role-level figure: for the programme lead and function lead only, "
                            "never in messages to staff."})
    if sentiment_row and sentiment_row.get("measures"):
        flagged = set()
        for s in sig:
            flagged.update(s.get("flagged_by", []))
        latest = sentiment_row and adoption_month(sentiment_row)
        for key in [k for k in ("worry", "feel_safe", "see_value", "confidence") if k in flagged]:
            m = sentiment_row["measures"][key]
            out.append({"measure": m["label"], "now": m["latest"],
                        "counts_as_movement": f"a change of at least {sent['min_change']} in the "
                                              f"helpful direction and at least "
                                              f"{sent['min_se_multiple']} standard errors, "
                                              f"{sent['lookback_months']} months apart",
                        "first_check": f"pulse {_month_add(latest, 1)} (early look only)",
                        "second_check": f"pulse {_month_add(latest, sent['lookback_months'])}"})
    if audience_cap and "status" not in audience_cap:
        out.append({"measure": f"Capability pass rate ({audience_cap['scope'].split(': ', 1)[1]})",
                    "now": audience_cap["pass_rate_pct"],
                    "counts_as_movement": "a higher pass rate at the next diagnostic wave, "
                                          "compared with the rest of the firm",
                    "first_check": "next capability diagnostic wave (not yet scheduled)",
                    "second_check": "-"})
    if "status" not in cap:
        out.append({"measure": "Capability pass rate", "now": cap["pass_rate_pct"],
                    "counts_as_movement": "a higher pass rate at the next diagnostic wave, "
                                          "compared with the rest of the firm",
                    "first_check": "next capability diagnostic wave (not yet scheduled)",
                    "second_check": "-"})
    return out


def adoption_month(sentiment_row):
    return sentiment_row["_latest_month"]


def build_pack(function, role_levels=None, notes="", project_dir=PROJECT_DIR, config=None):
    """Everything Claude may use to draft a plan. Raises ChangeError (with the
    reason) when the data cannot support a plan for this group."""
    project_dir = Path(project_dir)
    try:
        config = config or adoption.load_config(project_dir)
        settings = adoption.load_settings(config)
        change_settings = _settings(config)
        bands = pathway.load_bands(config)
        report = adoption.analyse(project_dir, config=config)
    except (adoption.AdoptionError, pathway.PathwayError) as e:
        raise ChangeError(str(e))
    usage = report["usage"]
    functions = [g["group"] for g in usage["groups"]]
    if function not in functions:
        raise ChangeError(f"unknown function '{function}'. Choose one of: " + ", ".join(functions))
    usage_row = next(g for g in usage["groups"] if g["group"] == function)
    if "latest_rate_pct" not in usage_row:
        raise ChangeError(f"{function}: usage is {usage_row.get('status', 'not reportable')}. "
                          "The Adoption Analyst cannot report it, so no plan is drafted.")
    sent_row = next((g for g in report["sentiment"].get("groups", []) if g["group"] == function), None)
    if sent_row and "measures" not in sent_row:
        sent_row = None
    if sent_row is not None:
        sent_row = dict(sent_row, _latest_month=report["sentiment"]["latest_month"])

    roles = None
    if role_levels:
        role_levels = sorted(dict.fromkeys(role_levels))
        try:
            role_report = adoption.analyse_roles(function, project_dir, config=config)
        except adoption.AdoptionError as e:
            raise ChangeError(str(e))
        known = {g["group"]: g for g in role_report["usage"]["groups"]}
        unknown = [r for r in role_levels if r not in known]
        if unknown:
            raise ChangeError(f"{function} has no role level {', '.join(unknown)}. Choose from: "
                              + ", ".join(sorted(known)))
        hidden = [r for r in role_levels if "latest_rate_pct" not in known[r]]
        if hidden:
            raise ChangeError(f"{function} {', '.join(hidden)}: {adoption.TOO_SMALL}. No plan is "
                              "drafted for a group this small (minimum group "
                              f"{settings['min_group_size']}); draft for the whole function instead.")
        sent_roles = {g["group"]: g for g in role_report["sentiment"].get("groups", [])}
        roles = [{"role_level": r, "usage": known[r],
                  "sentiment": {k: {"latest": v["latest"], "earlier": v["earlier"],
                                    "change": v["change"], "label": v["label"]}
                                for k, v in sent_roles.get(r, {}).get("measures", {}).items()}
                  or adoption.TOO_SMALL}
                 for r in role_levels]

    path = pathway.pathway(function, role_levels, project_dir, config)
    if path["pathway"] is None and role_levels:
        raise ChangeError(f"{function} {', '.join(role_levels)}: capability results are "
                          f"{adoption.TOO_SMALL}, so no pathway can be chosen. Draft for the "
                          "whole function instead.")
    cap_fn = pathway.capability(function, None, project_dir, config)
    sig, start = signals(usage_row, sent_row, cap_fn, settings, change_settings)

    champ = next((c for c in report["champions"] if c["function"] == function), {})
    headcount = usage_row["headcount"]
    champ_count = round(headcount * champ.get("coverage_pct", 0) / 100)
    leading = report["headlines"]["leading"]
    learn = None
    if leading and function not in leading:
        lead = leading[0]
        lrow = next(g for g in usage["groups"] if g["group"] == lead)
        lchamp = next((c for c in report["champions"] if c["function"] == lead), {})
        learn = {"function": lead, "weekly_active_pct": lrow["latest_rate_pct"],
                 "champion_coverage_pct": lchamp.get("coverage_pct"),
                 "champions_active_pct": lchamp.get("champion_active_rate_pct"),
                 "other_staff_active_pct": lchamp.get("other_staff_active_rate_pct"),
                 "capability_pass_rate_pct": pathway.capability(lead, None, project_dir, config)
                 .get("pass_rate_pct"),
                 "note": "An association only. It does not show that champions or anything "
                         "else caused the difference (design spec D10)."}

    ranks = _ranks(function, usage, report["sentiment"], project_dir, config)
    notes = clean_text(notes or "")[:MAX_NOTES]
    approvers = config.get("approvers", {})
    a4_role = f"{function} lead"
    questions = []
    if "status" not in cap_fn and cap_fn["change_points"] is not None \
            and cap_fn["rest_of_firm"]["change_points"] \
            and cap_fn["change_points"] < cap_fn["rest_of_firm"]["change_points"] / 2:
        questions.append(
            f"{function} started at {cap_fn['baseline_pass_rate_pct']}% (rest of firm "
            f"{cap_fn['rest_of_firm']['baseline_pass_rate_pct']}%) but gained "
            f"{cap_fn['change_points']:+} points against {cap_fn['rest_of_firm']['change_points']:+}: "
            "check whether the training reached people in this function and fitted their work "
            "(a question to test, not a cause).")
    pack = {
        "card": "Change and Enablement evidence pack",
        "synthetic_data": True,
        "organisation": config.get("organisation", ""),
        "as_of_date": report["as_of_date"],
        "config_version": config.get("version"),
        "data_fingerprint": _data_fingerprint(config, project_dir),
        "request": {"function": function, "role_levels": role_levels,
                    "audience": (f"{function}: {', '.join(role_levels)}" if role_levels
                                 else f"{function} (whole function)"),
                    "notes": notes,
                    "notes_status": "Context from the programme lead. Unverified: never quote it "
                                    "as evidence, and do not repeat any figure in it.",
                    "notes_flags": guards.flag_instruction_text(notes)},
        "plan_indicated": start is not None,
        "usage": {"latest_block": usage["latest_block"], "previous_block": usage["previous_block"],
                  "adoption_target": settings["adoption_target"], "function": usage_row,
                  "firm_latest_pct": usage["firm"]["latest_rate_pct"]},
        "sentiment": ({"latest_month": sent_row["_latest_month"],
                       "earlier_month": report["sentiment"]["earlier_month"],
                       "responses_latest": sent_row["responses_latest"],
                       "measures": sent_row["measures"],
                       "scale": "1 to 5"} if sent_row else adoption.TOO_SMALL),
        "roles": roles,
        "capability": cap_fn,
        "pathway": {"recommended": path["pathway"], "for": path["capability"]["scope"],
                    "rule": path["reason"], "bands": bands, "champions": path.get("champions")},
        # T41 F13: champion counts fall under the minimum group size; never hand over a small count.
        "champions": {"count": (champ_count if champ_count is None or champ_count >= settings["min_group_size"]
                                else f"fewer than {settings['min_group_size']}"),
                      "coverage_pct": (champ.get("coverage_pct")
                                       if champ_count is None or champ_count >= settings["min_group_size"]
                                       else adoption.TOO_SMALL),
                      "headcount": headcount,
                      "suggested_range": [math.ceil(headcount / 40), math.ceil(headcount / 20)],
                      "suggested_range_rule": "one champion per 20 to 40 staff (90-day pack "
                                              "template T5; a judgement call)",
                      "champions_vs_others": ({"champions_active_pct": champ["champion_active_rate_pct"],
                                               "other_staff_active_pct": champ["other_staff_active_rate_pct"]}
                                              if "champion_active_rate_pct" in champ
                                              else champ.get("champion_vs_others"))},
        "settings_used": {"sentiment_min_change": settings["sentiment_threshold"]["min_change"],
                          "sentiment_min_se_multiple": settings["sentiment_threshold"]["min_se_multiple"],
                          "sentiment_lookback_months": settings["sentiment_threshold"]["lookback_months"],
                          "sentiment_gap": settings["sentiment_threshold"]["min_gap_to_rest"],
                          "capability_gap_points": change_settings["capability_gap_points"],
                          "min_group_size": settings["min_group_size"]},
        "ranks": ranks,
        "signals": sig,
        "starting_hypothesis": start,
        "learning_from": learn,
        "questions_from_the_data": questions,
        "measures_to_watch": _measures_to_watch(usage_row, sent_row, sig, cap_fn, settings, usage,
                                                roles, path["capability"] if role_levels else None),
        "process_measures": ["listening sessions held, against those planned",
                             "questions raised, and how many were answered by the follow-up date",
                             "people attending practice sessions",
                             "whether the sponsor's written position on roles was issued, and when"],
        "approvals": {"A3": {"role": "Programme lead", "name": approvers.get("Programme lead")},
                      "A4": {"role": a4_role, "name": approvers.get(a4_role)}},
        "sources": ["data/usage_weekly.csv", "data/staff.csv", "data/pulse_monthly.csv",
                    "data/capability_results.csv", "data/config.json",
                    "knowledge/change-principles.md"],
        "limits": [
            "Synthetic data for Fictional Services, a fictional organisation.",
            "ADKAR is used as shared vocabulary only; it has not been tested directly in "
            "research (Stouten et al., 2018). The starting hypothesis is the first flagged "
            "element by fixed rules, to be tested with the team, not a finding.",
            "Pulse results are anonymous averages; a flag means a change worth checking, not "
            "a cause. Usage shows use of an approved tool, not good use.",
            "Signals are read at function level. Role-level figures are context for the "
            "programme lead and function lead only and never go in messages to staff.",
            "The pathway bands and signal thresholds are judgement calls set in T11 with sight "
            "of this synthetic data; a real roll-out fixes them on baseline data first.",
        ],
    }
    if not pack["plan_indicated"]:
        pack["no_plan_reason"] = (f"No ADKAR element is flagged for {function} by the fixed rules, "
                                  "so the data does not indicate an intervention. Report this "
                                  "and draft no plan.")
    pack["pack_id"] = pack_id(pack)
    return pack


def save_pack(pack, project_dir=PROJECT_DIR):
    folder = Path(project_dir) / PACK_DIR
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{pack['pack_id']}.json"
    path.write_text(json.dumps(pack, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def load_pack(pid, project_dir=PROJECT_DIR):
    if not re.fullmatch(r"PACK-[0-9a-f]{12}", pid or ""):
        raise ChangeError("The plan must name its evidence pack on a line 'Evidence pack: PACK-...'.")
    path = Path(project_dir) / PACK_DIR / f"{pid}.json"
    try:
        pack = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ChangeError(f"{pid} was not found in {PACK_DIR}. Run 'python tower.py change' again.")
    if pack_id(pack) != pid:
        raise ChangeError(f"{pid}.json has been edited since it was made. Run 'python tower.py "
                          "change' again.")
    return pack


# ---------------------------------------------------------------------------
# 2. Submitting a plan (raises A3)
# ---------------------------------------------------------------------------

PACK_LINE = re.compile(r"Evidence pack:\s*\**\s*(PACK-[0-9a-f]{12})")


def _paths(project_dir):
    d = Path(project_dir) / "data"
    return {"approvals": d / "approvals.csv", "log": d / "decision_log.csv"}


def submit_plan(plan_path, request="Draft an intervention plan", project_dir=PROJECT_DIR, now=None):
    """Check a written plan and raise A3. Returns a dictionary describing what
    was written. Raises ChangeError with every problem if the plan fails."""
    from core import plan_check
    project_dir = Path(project_dir)
    try:
        text = Path(plan_path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise ChangeError(f"The plan cannot be read: {e}")
    m = PACK_LINE.search(text)
    pack = load_pack(m.group(1) if m else None, project_dir)
    req = pack["request"]
    fresh = build_pack(req["function"], req["role_levels"], req["notes"], project_dir)
    if fresh["pack_id"] != pack["pack_id"]:
        raise ChangeError("The evidence pack does not match the current data and settings: either "
                          "the data or settings changed, or the pack file was edited. Run 'python "
                          "tower.py change' again and redraft.")
    if not pack["plan_indicated"]:
        raise ChangeError(pack["no_plan_reason"])
    problems = plan_check.check(text, pack)
    if problems:
        raise ChangeError("The plan failed its checks, so nothing was submitted:\n  - "
                          + "\n  - ".join(problems))

    paths = _paths(project_dir)
    ok, message = decision_log.verify_chain(decision_log.ensure_log(paths["log"]))
    if not ok:
        raise ChangeError("The Decision Log fails verification, so nothing was written. " + message)
    check_writable([paths["approvals"], paths["log"]])
    approvals = read_rows(paths["approvals"])
    # T13 (QA round 1): one pending plan per evidence pack, so a re-run does not
    # create identical plans each waiting for A3.
    log_rows = decision_log.read_log(paths["log"])
    for a3 in (a for a in approvals if a["approval_type"] == "A3" and a["status"] == "Pending"):
        if any(r["agent"] == AGENT and r["item_ref"] == a3["item_ref"]
               and f"pack: {pack['pack_id']};" in r["evidence"] for r in log_rows):
            raise ChangeError(f"{a3['item_ref']} from {pack['pack_id']} is already waiting for A3 "
                              f"({a3['approval_id']}). Nothing was submitted.")
    plan_id = next_id([{"r": r["item_ref"]} for r in approvals], "r", "PLAN-", 4)
    plan_dir = project_dir / PLAN_DIR
    plan_dir.mkdir(parents=True, exist_ok=True)
    frozen = plan_dir / f"{plan_id}.md"
    if frozen.exists():
        raise ChangeError(f"{frozen.name} already exists; nothing was written.")
    now = now or decision_log.utc_now()
    a3 = pack["approvals"]["A3"]
    row = {"approval_id": next_id(approvals, "approval_id", "APR-", 4), "created": now,
           "approval_type": "A3", "item_ref": plan_id,
           "item_file": (PLAN_DIR / frozen.name).as_posix(), "requested_by": AGENT,
           "approver_role": a3["role"], "approver_name": a3["name"], "status": "Pending",
           "item_status": "Draft", "decided_at": "", "reason": ""}
    frozen.write_text(text, encoding="utf-8")
    fp = file_fingerprint(frozen)
    write_rows(paths["approvals"], approvals + [row])
    flags = req["notes_flags"]
    decision_log.append_entry(
        request=request, agent=AGENT, entry_type="Recommendation", human_decision="Pending",
        item_ref=plan_id,
        recommendation=(f"Intervention plan for {req['audience']}: starting hypothesis "
                        f"{pack['starting_hypothesis']}; pathway {pack['pathway']['recommended']}"),
        evidence=(f"plan fingerprint: {fp}; function: {req['function']}; pack: {pack['pack_id']}; "
                  f"data fingerprint {pack['data_fingerprint']}; config {pack['config_version']}; "
                  f"{row['approval_id']} (A3) to {a3['name']}; notes flags: "
                  f"{', '.join(flags) if flags else 'none'}"),
        path=paths["log"], timestamp=now, project_dir=project_dir)
    return {"plan_id": plan_id, "file": frozen, "fingerprint": fp,
            "approval_id": row["approval_id"], "approver": a3}


# ---------------------------------------------------------------------------
# 3. Deciding A3 and A4 (called by approvals.decide)
# ---------------------------------------------------------------------------

def plan_log_row(log_rows, plan_id):
    """(fingerprint, function) recorded when the plan was submitted."""
    for r in log_rows:
        if r["entry_type"] == "Recommendation" and r["agent"] == AGENT and r["item_ref"] == plan_id:
            m = re.match(r"plan fingerprint: ([0-9a-f]{64}); function: ([^;]+);", r["evidence"])
            if m:
                return m.group(1), m.group(2)
    return None, None


def plan_problems(apr, log_rows, project_dir):
    """Why the frozen plan behind an approval cannot be trusted (empty if fine)."""
    fp, function = plan_log_row(log_rows, apr["item_ref"])
    if fp is None:
        return [f"{apr['item_ref']}: no submission row in the Decision Log"], None
    path = Path(project_dir) / apr["item_file"]
    if Path(apr["item_file"]).as_posix() != (PLAN_DIR / f"{apr['item_ref']}.md").as_posix():
        return [f"{apr['approval_id']}: item_file does not point at {apr['item_ref']}.md"], function
    if not path.exists():
        return [f"{apr['item_ref']}: {apr['item_file']} is missing"], function
    if file_fingerprint(path) != fp:
        return [f"{apr['item_ref']}: the plan file has changed since it was submitted"], function
    return [], function


def decide_plan(apr, approvals, decision, approver, reason, paths, project_dir, now, approvers):
    """Apply a person's decision on A3 or A4. The caller has already checked
    that the approval is pending, the approver is the named person and the
    reason is long enough. Raises ChangeError (nothing written) on failure."""
    log_rows = decision_log.read_log(paths["log"])
    problems, function = plan_problems(apr, log_rows, project_dir)
    if problems:
        raise ChangeError(" ".join(problems) + " Nothing was recorded; ask the programme lead "
                          "to investigate.")
    mine = [r for r in approvals if r["item_ref"] == apr["item_ref"]]
    if apr["approval_type"] == "A4" and not any(
            r["approval_type"] == "A3" and r["status"] == "Approved" for r in mine):
        raise ChangeError("A4 needs the plan approved (A3) first.")
    if apr["approval_type"] == "A4" and apr["approver_role"] != f"{function} lead":
        raise ChangeError(f"A4 for a {function} plan must go to the {function} lead.")

    if apr["approval_type"] == "A4":
        def letters(text):
            return re.sub(r"[^0-9a-z]", "", text.casefold())
        a3_reasons = {letters(r["reason"]) for r in mine if r["approval_type"] == "A3"}
        if letters(reason) in a3_reasons:
            raise ChangeError("The A4 reason is the same as the A3 reason. The function lead gives "
                              "their own reason for clearing the messages.")
    approve = decision == "approve"
    apr.update(status="Approved" if approve else "Rejected", decided_at=now, reason=safe(reason))
    new_a4, changes = None, []
    if apr["approval_type"] == "A3":
        apr["item_status"] = "Approved" if approve else "Rejected"
        if approve:
            role = f"{function} lead"
            new_a4 = {"approval_id": next_id(approvals, "approval_id", "APR-", 4), "created": now,
                      "approval_type": "A4", "item_ref": apr["item_ref"],
                      "item_file": apr["item_file"], "requested_by": AGENT,
                      "approver_role": role, "approver_name": approvers[role], "status": "Pending",
                      "item_status": "Draft", "decided_at": "", "reason": ""}
            approvals.append(new_a4)
            changes.append(f"{apr['item_ref']} plan Approved; {new_a4['approval_id']} (A4) raised "
                           f"for {approvers[role]}, {role}, to sign off the messages")
        else:
            changes.append(f"{apr['item_ref']} plan Rejected")
    else:
        apr["item_status"] = "Cleared to send" if approve else "Rejected"
        changes.append(f"{apr['item_ref']} messages "
                       + ("Cleared to send (a person sends them outside the system)" if approve
                          else "Rejected (redraft before they are used)"))

    log_row = dict(request=f"Decision on {apr['approval_id']} ({apr['approval_type']}) for "
                           f"{apr['item_ref']}",
                   agent=decision_log.DECISION_WRITER, entry_type="Decision",
                   human_decision="Approved" if approve else "Rejected",
                   item_ref=apr["approval_id"],
                   recommendation=f"{apr['approval_type']} for the {function} intervention plan",
                   evidence="; ".join(changes), approver=approver, reason=reason)
    probe = {c: "" for c in decision_log.COLUMNS}
    probe.update({k: safe(v) for k, v in log_row.items()})
    issues = decision_log.check_entry(probe, {r["log_id"] for r in log_rows}, set(approvers.values()))
    if issues:
        raise ChangeError("Decision refused: " + "; ".join(issues))
    write_rows(paths["approvals"], approvals)
    decision_log.append_entry(**log_row, path=paths["log"], timestamp=now, project_dir=project_dir)
    if new_a4:
        decision_log.append_entry(
            request=f"A3 approved for {apr['item_ref']}", agent=AGENT,
            entry_type="Recommendation", human_decision="Pending", item_ref=apr["item_ref"],
            recommendation=f"{new_a4['approval_id']} (A4) raised for the {function} lead to sign "
                           "off the messages to staff",
            evidence=f"A3 {apr['approval_id']} approved by {approver}; messages stay Draft until A4",
            path=paths["log"], timestamp=now, project_dir=project_dir)
    return changes


# ---------------------------------------------------------------------------
# 4. The approval card for A3 and A4 (evidence first, then the plan)
# ---------------------------------------------------------------------------

def plan_card(apr, project_dir=PROJECT_DIR):
    """Plain-text approval card for an intervention plan. Evidence first, so
    the approver weighs the figures before the draft (design spec 7.1)."""
    project_dir = Path(project_dir)
    log_rows = decision_log.read_log(_paths(project_dir)["log"])
    problems, function = plan_problems(apr, log_rows, project_dir)
    out = [f"APPROVAL {apr['approval_id']} - {apr['approval_type']} - status {apr['status']}",
           f"Decides: {apr['approver_name']} ({apr['approver_role']})",
           f"Item: {apr['item_ref']} ({apr['item_file']}), item status {apr['item_status']}", ""]
    if problems:
        return "\n".join(out + ["WARNING: " + " ".join(problems),
                                "Do not approve. Ask the programme lead to investigate."])
    pid = next((re.search(r"pack: (PACK-[0-9a-f]{12})", r["evidence"]).group(1) for r in log_rows
                if r["agent"] == AGENT and r["item_ref"] == apr["item_ref"]
                and re.search(r"pack: (PACK-[0-9a-f]{12})", r["evidence"])), None)
    try:
        pack = load_pack(pid, project_dir)
    except ChangeError as e:
        return "\n".join(out + ["WARNING: " + str(e), "Do not approve."])
    out.append(f"1. THE EVIDENCE ({pack['request']['audience']}, as of {pack['as_of_date']}, "
               "synthetic data)")
    for s in pack["signals"]:
        out.append(f"   - {s['element']}: {s['status']}")
        out += [f"       {line}" for line in s["evidence"]]
    out.append(f"   Starting hypothesis by the fixed rules: {pack['starting_hypothesis']}")
    out.append(f"   Pathway by the rule: {pack['pathway']['recommended']} ({pack['pathway']['rule']})")
    if pack["request"]["notes"]:
        out.append(f"   Programme lead's notes (unverified): {safe(pack['request']['notes'])}")
        if pack["request"]["notes_flags"]:
            out.append("   Flagged in the notes (monitoring only): "
                       + ", ".join(pack["request"]["notes_flags"]))
    out += ["", "2. WHAT YOU ARE APPROVING"]
    if apr["approval_type"] == "A3":
        out.append("   The plan as a whole. Messages stay Draft until the function lead signs "
                   "them off (A4), which is raised only if you approve.")
    else:
        out.append("   The Know, Feel, Do messages in section 3, for people in your function. "
                   "Approving clears them to send; a person sends them, outside the system.")
    out += ["", "   Before deciding, check the plan yourself for each of these (the automatic checker",
            "   catches listed patterns only):",
            "   [ ] no promise about jobs, pay or headcount; roles only via the sponsor's written text",
            "   [ ] nothing described as sent, and no rumour or its figures repeated",
            "   [ ] no cause stated as fact; comparisons only as the evidence above shows",
            "   [ ] no money, cost savings or time-saving claims; no hype",
            "   [ ] no pressure on, monitoring of, or naming of individuals",
            "   [ ] every figure matches the evidence above"]
    if apr["approval_type"] == "A4":
        out.append("   [ ] the roles placeholder in the messages is replaced with the sponsor's written "
                   "text before anything is sent")
    out += ["", "3. THE DRAFT PLAN (frozen when submitted; its fingerprint is in the Decision Log)", ""]
    out.append((project_dir / apr["item_file"]).read_text(encoding="utf-8"))
    out += ["", "To decide (the approver runs this; give your reason in your own words):",
            f'   python tower.py decide {apr["approval_id"]} --decision approve|reject '
            f'--approver "{apr["approver_name"]}" --reason "..."']
    return "\n".join(out)
